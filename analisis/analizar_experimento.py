#!/usr/bin/env python3
"""Análisis confirmatorio del experimento (PREREGISTRO §2, §6, D-16, D-17, B3, B6).

Análisis primario declarado por protocolo: bootstrap pareado sobre tareas (D-03).
Unidad de análisis: la tarea. pass@1 por tarea = aciertos / repeticiones.

- H1 (absoluto): diferencia media del par primario (C − B en Ronda 1; C_spec − B_tok en Ronda 2).
  Apoyo si ≥ 0,10 y el límite inferior del IC95% > 0.
  Se reporta tanto el bootstrap pareado con `modelo` como efecto fijo (`delta_fe`, contrastes
  por modelo y prueba formal de interacción `modelo × condición`, B6) como el agregado histórico
  (pooled) para reproducibilidad exacta.
- H1 (relativo al margen, B3): reducción relativa de error RRR(a, b) = (tasa_a − tasa_b) / (1 − tasa_b),
  con IC95% por bootstrap pareado sobre tareas y criterio RRR ≥ 0,50 (reducir fallos a la mitad)
  e IC95% inferior > 0.
- Secundarias: resto de contrastes relevantes con corrección de Holm.
- H2: razón de medianas de tokens totales por tarea del par primario, con IC95% bootstrap sobre tareas.
  Apoyo si ≤ 2,0.
- H3: se calcula en analisis/h3_mutantes.py (D-39) y aquí se incorpora desde analisis/resultados_h3.json.
- Por modelo (D-17): soporte fuerte si se cumple H1 en todos los modelos; parcial si solo en algunos.
- Diagnóstico pass@4 frente a pass@1 (B3): descompone concentración de aciertos frente a cobertura
  por tarea y explica por qué C puede superar a A/B en pass@1 pero quedar por debajo en pass@4.
- Métricas complementarias (PREREGISTRO §7): pass@1, pass@2 y pass@4 (estimador de Chen et al.),
  iteraciones, tokens por tipo, costo por solución correcta y cumplimiento del preregistro.
  Las métricas nuevas usan semillas derivadas independientes para no alterar las cifras históricas.

Entrada:  resultados/experimento/episodios.csv y llamadas.jsonl (o --episodios/--llamadas)
Salida:   resultados/experimento/analisis.md  y  analisis/resultados_experimento.json (o --salida)

Uso:
  .venv/bin/python analisis/analizar_experimento.py
  .venv/bin/python -m analisis.analizar_experimento --episodios resultados/experimento/episodios_replay.csv --salida /tmp/out
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from math import comb
from pathlib import Path
from typing import Iterable, Sequence

import numpy as np

RAIZ = Path(__file__).resolve().parent.parent
ENTRADA = RAIZ / "resultados" / "experimento" / "episodios.csv"
SALIDA_MD = RAIZ / "resultados" / "experimento" / "analisis.md"
SALIDA_JSON = RAIZ / "analisis" / "resultados_experimento.json"
LLAMADAS = RAIZ / "resultados" / "experimento" / "llamadas.jsonl"
SALIDA_H3 = RAIZ / "analisis" / "resultados_h3.json"

SEED = 20261121
SEED_COMPLEMENTARIAS = SEED + 1
SEED_MODELO_FE = SEED + 2
SEED_RRR = SEED + 3
N_BOOT = 10_000
UMBRAL_H1 = 0.10
UMBRAL_RRR = 0.50
LIMITE_H2 = 2.0
CONDICIONES = ("A", "B", "C")
CONDICIONES_ORDEN = ("A", "B", "B_tok", "C_spec", "C_ref", "C")


def descubrir_condiciones_desde_iterable(valores: Iterable[str]) -> tuple[str, ...]:
    """Ordena condiciones en orden canónico (A, B, B_tok, C_spec, C_ref, C) + extras alfabéticos."""
    presentes = {str(v) for v in valores if v}
    if not presentes:
        return ()
    canonicas = [c for c in CONDICIONES_ORDEN if c in presentes]
    extras = sorted(presentes - set(canonicas))
    return tuple(canonicas + extras)


def descubrir_condiciones(filas: Sequence[dict]) -> tuple[str, ...]:
    """Descubre las condiciones presentes en episodios en orden canónico."""
    conds = descubrir_condiciones_desde_iterable(r["condicion"] for r in filas)
    if not conds:
        raise ValueError("no hay condiciones en los episodios suministrados")
    return conds


def seleccionar_pares(
    condiciones: Sequence[str],
    par_primario: tuple[str, str] | None = None,
    pares_secundarios: Sequence[tuple[str, str]] | None = None,
) -> tuple[tuple[str, str], list[tuple[str, str]]]:
    """Selecciona el par primario y los pares secundarios relevantes para cualquier conjunto de condiciones."""
    conds = list(condiciones)
    if len(conds) < 2:
        raise ValueError(f"se requieren al menos dos condiciones; encontradas: {conds}")
    conjunto = set(conds)

    if par_primario is not None:
        a, b = par_primario
        if a not in conjunto or b not in conjunto or a == b:
            raise ValueError(f"par primario inválido {par_primario!r} para condiciones {conds}")
        prim = (a, b)
    elif "C_spec" in conjunto and "B_tok" in conjunto:
        prim = ("C_spec", "B_tok")
    elif "C" in conjunto and "B" in conjunto:
        prim = ("C", "B")
    elif "C_spec" in conjunto and "B" in conjunto:
        prim = ("C_spec", "B")
    elif "C_ref" in conjunto and "B" in conjunto:
        prim = ("C_ref", "B")
    else:
        prim = (conds[-1], conds[0])

    if pares_secundarios is not None:
        secs: list[tuple[str, str]] = []
        for a, b in pares_secundarios:
            if a not in conjunto or b not in conjunto or a == b:
                raise ValueError(f"par secundario inválido {(a, b)!r} para condiciones {conds}")
            if (a, b) != prim and (a, b) not in secs:
                secs.append((a, b))
        return prim, secs

    # Compatibilidad exacta con el protocolo histórico A/B/C
    if tuple(conds) == ("A", "B", "C") and prim == ("C", "B"):
        return prim, [("C", "A"), ("B", "A")]

    candidatos_canonicos = [
        ("C_spec", "B"),
        ("C_spec", "A"),
        ("C_ref", "B_tok"),
        ("C_ref", "B"),
        ("C_ref", "A"),
        ("C_ref", "C_spec"),
        ("C", "B_tok"),
        ("C", "B"),
        ("C", "A"),
        ("B_tok", "B"),
        ("B_tok", "A"),
        ("B", "A"),
    ]
    secs = []
    for par in candidatos_canonicos:
        if par != prim and par[0] in conjunto and par[1] in conjunto and par not in secs:
            secs.append(par)
    # Incluir cualquier otro par ordenado para condiciones personalizadas
    for j in range(len(conds) - 1, -1, -1):
        for i in range(j):
            par = (conds[j], conds[i])
            if par != prim and par not in secs and (par[1], par[0]) != prim:
                secs.append(par)
    return prim, secs


def cargar(ruta: Path = ENTRADA) -> list[dict]:
    with open(ruta, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def pass_por_tarea(
    filas: list[dict],
    modelo: str,
    condiciones: Sequence[str] | None = None,
) -> dict[str, dict[str, float]]:
    """pass@1[tarea][condición] = aciertos / repeticiones (estimador de Chen et al. con k = 1)."""
    conds = tuple(condiciones) if condiciones is not None else descubrir_condiciones(filas)
    tareas = sorted({r["tarea"] for r in filas})
    out: dict[str, dict[str, float]] = {t: {} for t in tareas}
    for t in tareas:
        for c in conds:
            s = [r for r in filas if r["tarea"] == t and r["condicion"] == c and r["modelo"] == modelo]
            if s:
                out[t][c] = sum(int(r["resuelta_heldout"]) for r in s) / len(s)
    return out


def tokens_por_tarea(
    filas: list[dict],
    modelo: str,
    condiciones: Sequence[str] | None = None,
) -> dict[str, dict[str, int]]:
    conds = tuple(condiciones) if condiciones is not None else descubrir_condiciones(filas)
    tareas = sorted({r["tarea"] for r in filas})
    out: dict[str, dict[str, int]] = {t: {} for t in tareas}
    for t in tareas:
        for c in conds:
            s = [r for r in filas if r["tarea"] == t and r["condicion"] == c and r["modelo"] == modelo]
            if s:
                out[t][c] = sum(int(r["tokens_total"]) for r in s)
    return out


def boot_media_diferencia(
    d: np.ndarray,
    rng: np.random.Generator,
    n_boot: int = N_BOOT,
) -> tuple[float, float, float]:
    """Media de d y su IC95% por bootstrap pareado sobre tareas. Devuelve (media, lo, hi)."""
    n = len(d)
    idx = rng.integers(0, n, size=(n_boot, n))
    medias = d[idx].mean(axis=1)
    return float(d.mean()), float(np.quantile(medias, 0.025)), float(np.quantile(medias, 0.975))


def p_bootstrap(d: np.ndarray, medias: np.ndarray) -> float:
    """p bilateral aproximado: 2 × mín(P(media* ≤ 0), P(media* ≥ 0)), centrado en la media observada."""
    centradas = medias - d.mean()
    p_lo = np.mean(centradas + d.mean() <= 0)
    p_hi = np.mean(centradas + d.mean() >= 0)
    return float(min(1.0, 2 * min(p_lo, p_hi)))


def _p_bilateral_boot(muestras: np.ndarray, tol: float = 1e-12) -> float:
    """p bilateral por inversión de percentiles: 2 × mín(P(θ* ≤ 0), P(θ* ≥ 0)), robusto a ruido IEEE-754."""
    if len(muestras) == 0:
        return float("nan")
    p_lo = float(np.mean(muestras <= tol))
    p_hi = float(np.mean(muestras >= -tol))
    return float(min(1.0, 2.0 * min(p_lo, p_hi)))


def holm(pvals: dict[str, float]) -> dict[str, float]:
    orden = sorted(pvals.items(), key=lambda kv: kv[1])
    m = len(orden)
    ajustado: dict[str, float] = {}
    previo = 0.0
    for i, (nombre, p) in enumerate(orden):
        aj = min(1.0, max(previo, (m - i) * p))
        ajustado[nombre] = aj
        previo = aj
    return ajustado


def bootstrap_efecto_fijo_modelo(
    filas: list[dict],
    a: str,
    b: str,
    *,
    seed: int = SEED_MODELO_FE,
    n_boot: int = N_BOOT,
    umbral: float = UMBRAL_H1,
) -> dict:
    """Bootstrap pareado sobre tareas tratando `modelo` como factor de efecto fijo (B6).

    En lugar de colapsar todos los episodios o promediar los modelos antes de estratificar,
    cada estrato de modelo conserva su propia tasa por tarea y su diferencia pareada d_{t,m}.
    Cada réplica bootstrap remuestrea **tareas** conjuntamente para todos los modelos,
    preservando la correlación intra-tarea entre modelos y ponderando por igual los niveles
    fijos de `modelo` (invariante a tamaños de repetición desiguales entre modelos).

    Además evalúa la interacción `modelo × condición` mediante contrastes pareados
    (δ_{m_j} − δ_{m_i}) con IC95% bootstrap, ajuste Holm para ≥3 modelos y prueba ómnibus
    de heterogeneidad Q sobre las diferencias centradas.
    """
    rng = np.random.default_rng(seed)
    modelos = sorted({r["modelo"] for r in filas})
    tareas = sorted({r["tarea"] for r in filas})
    n_modelos = len(modelos)
    n_tareas = len(tareas)

    mat_a = np.full((n_modelos, n_tareas), np.nan, dtype=float)
    mat_b = np.full((n_modelos, n_tareas), np.nan, dtype=float)
    for mi, m in enumerate(modelos):
        tabla = pass_por_tarea(filas, m, condiciones=(a, b))
        for ti, t in enumerate(tareas):
            if a in tabla[t] and b in tabla[t]:
                mat_a[mi, ti] = tabla[t][a]
                mat_b[mi, ti] = tabla[t][b]

    mat_d = mat_a - mat_b
    deltas_obs = np.array([float(np.nanmean(mat_d[mi])) for mi in range(n_modelos)], dtype=float)
    tasas_a_obs = np.array([float(np.nanmean(mat_a[mi])) for mi in range(n_modelos)], dtype=float)
    tasas_b_obs = np.array([float(np.nanmean(mat_b[mi])) for mi in range(n_modelos)], dtype=float)
    delta_fe = float(np.mean(deltas_obs))
    tasa_a_fe = float(np.mean(tasas_a_obs))
    tasa_b_fe = float(np.mean(tasas_b_obs))

    idx = rng.integers(0, n_tareas, size=(n_boot, n_tareas))
    boot_m = np.empty((n_modelos, n_boot), dtype=float)
    for mi in range(n_modelos):
        boot_m[mi] = np.nanmean(mat_d[mi][idx], axis=1)
    boot_fe = np.nanmean(boot_m, axis=0)

    ic_lo = float(np.quantile(boot_fe, 0.025))
    ic_hi = float(np.quantile(boot_fe, 0.975))
    p_fe = _p_bilateral_boot(boot_fe)

    por_modelo: dict[str, dict] = {}
    for mi, m in enumerate(modelos):
        bm = boot_m[mi]
        m_lo = float(np.quantile(bm, 0.025))
        m_hi = float(np.quantile(bm, 0.975))
        por_modelo[m] = {
            "delta": float(deltas_obs[mi]),
            "ic_lo": m_lo,
            "ic_hi": m_hi,
            "p": _p_bilateral_boot(bm),
            "tasa_a": float(tasas_a_obs[mi]),
            "tasa_b": float(tasas_b_obs[mi]),
            "H1_apoyo": bool(deltas_obs[mi] >= umbral and m_lo > 0.0),
        }

    efectos_fijos_modelo = {
        m: {
            "efecto_base_vs_ref": float(tasas_b_obs[mi] - tasas_b_obs[0]),
            "tasa_base": float(tasas_b_obs[mi]),
            "tasa_tratamiento": float(tasas_a_obs[mi]),
        }
        for mi, m in enumerate(modelos)
    }

    contrastes: dict[str, dict] = {}
    p_raws: dict[str, float] = {}
    for i in range(n_modelos):
        for j in range(i + 1, n_modelos):
            clave = f"{modelos[j]} - {modelos[i]}"
            dif_obs = float(deltas_obs[j] - deltas_obs[i])
            boot_dif = boot_m[j] - boot_m[i]
            c_lo = float(np.quantile(boot_dif, 0.025))
            c_hi = float(np.quantile(boot_dif, 0.975))
            p_c = _p_bilateral_boot(boot_dif)
            p_raws[clave] = p_c
            contrastes[clave] = {
                "diferencia": dif_obs,
                "ic_lo": c_lo,
                "ic_hi": c_hi,
                "p": p_c,
                "excluye_cero": bool(c_lo > 0.0 or c_hi < 0.0),
            }

    if p_raws:
        aj = holm(p_raws)
        for clave, p_h in aj.items():
            contrastes[clave]["p_holm"] = float(p_h)

    q_obs = float(np.sum((deltas_obs - delta_fe) ** 2))
    if n_modelos < 2 or q_obs == 0.0:
        p_omnibus = 1.0
    else:
        centrados = boot_m - deltas_obs[:, None]
        centrado_fe = np.mean(centrados, axis=0)
        q_null = np.sum((centrados - centrado_fe[None, :]) ** 2, axis=0)
        p_omnibus = float(np.mean(q_null >= q_obs))

    if n_modelos < 2:
        inter_detectada = False
    elif n_modelos == 2:
        inter_detectada = next(iter(contrastes.values()))["excluye_cero"]
    else:
        inter_detectada = bool(p_omnibus < 0.05 or any(v["p_holm"] < 0.05 for v in contrastes.values()))

    return {
        "par": f"{a}-{b}",
        "modelos": modelos,
        "modelo_referencia": modelos[0],
        "n_tareas": n_tareas,
        "delta_fe": delta_fe,
        "ic_lo": ic_lo,
        "ic_hi": ic_hi,
        "p": p_fe,
        "tasa_a_fe": tasa_a_fe,
        "tasa_b_fe": tasa_b_fe,
        "H1_apoyo": bool(delta_fe >= umbral and ic_lo > 0.0),
        "por_modelo": por_modelo,
        "efectos_fijos_modelo": efectos_fijos_modelo,
        "interaccion_modelo_condicion": {
            "contrastes": contrastes,
            "dispersion_q": q_obs,
            "p_omnibus": p_omnibus,
            "interaccion_detectada": inter_detectada,
        },
    }


def rrr_puntual(tasa_a: float, tasa_b: float) -> float | None:
    """Reducción relativa de error respecto al margen de mejora: (tasa_a − tasa_b) / (1 − tasa_b)."""
    margen = 1.0 - tasa_b
    if margen <= 0.0:
        return None
    return float((tasa_a - tasa_b) / margen)


def _resumen_rrr_boot(
    tasa_a: float,
    tasa_b: float,
    ma_boot: np.ndarray,
    mb_boot: np.ndarray,
    umbral_rrr: float,
) -> dict:
    rrr = rrr_puntual(tasa_a, tasa_b)
    margen = float(1.0 - tasa_b)
    delta = float(tasa_a - tasa_b)
    denom = 1.0 - mb_boot
    valid = denom > 0.0
    n_valid = int(np.sum(valid))
    if rrr is None or n_valid == 0:
        return {
            "tasa_a": float(tasa_a),
            "tasa_b": float(tasa_b),
            "margen": margen,
            "delta": delta,
            "rrr": rrr,
            "ic_lo": None,
            "ic_hi": None,
            "p": None,
            "umbral_rrr": float(umbral_rrr),
            "evaluable": False,
            "RRR_apoyo": False,
            "boot_validos": n_valid,
        }
    boot_rrr = (ma_boot[valid] - mb_boot[valid]) / denom[valid]
    ic_lo = float(np.quantile(boot_rrr, 0.025))
    ic_hi = float(np.quantile(boot_rrr, 0.975))
    p_val = _p_bilateral_boot(boot_rrr)
    return {
        "tasa_a": float(tasa_a),
        "tasa_b": float(tasa_b),
        "margen": margen,
        "delta": delta,
        "rrr": rrr,
        "ic_lo": ic_lo,
        "ic_hi": ic_hi,
        "p": p_val,
        "umbral_rrr": float(umbral_rrr),
        "evaluable": True,
        "RRR_apoyo": bool(rrr >= umbral_rrr and ic_lo > 0.0),
        "boot_validos": n_valid,
    }


def calcular_rrr(
    filas: list[dict],
    a: str,
    b: str,
    *,
    seed: int = SEED_RRR,
    n_boot: int = N_BOOT,
    umbral_rrr: float = UMBRAL_RRR,
) -> dict:
    """Calcula RRR(a, b) con IC95% por bootstrap pareado sobre tareas (B3).

    Reporta por modelo, agregado (pooled por tarea) y estratificado por efecto fijo de modelo,
    y evalúa explícitamente el criterio relativo recomendado por revisión (RRR ≥ 0,50 e IC95% > 0).
    """
    rng = np.random.default_rng(seed)
    modelos = sorted({r["modelo"] for r in filas})
    tareas = sorted({r["tarea"] for r in filas})
    n_modelos = len(modelos)
    n_tareas = len(tareas)

    mat_a = np.full((n_modelos, n_tareas), np.nan, dtype=float)
    mat_b = np.full((n_modelos, n_tareas), np.nan, dtype=float)
    for mi, m in enumerate(modelos):
        tabla = pass_por_tarea(filas, m, condiciones=(a, b))
        for ti, t in enumerate(tareas):
            if a in tabla[t] and b in tabla[t]:
                mat_a[mi, ti] = tabla[t][a]
                mat_b[mi, ti] = tabla[t][b]

    idx = rng.integers(0, n_tareas, size=(n_boot, n_tareas))

    por_modelo: dict[str, dict] = {}
    ma_modelos = np.empty((n_modelos, n_boot), dtype=float)
    mb_modelos = np.empty((n_modelos, n_boot), dtype=float)
    for mi, m in enumerate(modelos):
        ma_m = np.nanmean(mat_a[mi][idx], axis=1)
        mb_m = np.nanmean(mat_b[mi][idx], axis=1)
        ma_modelos[mi] = ma_m
        mb_modelos[mi] = mb_m
        por_modelo[m] = _resumen_rrr_boot(
            float(np.nanmean(mat_a[mi])),
            float(np.nanmean(mat_b[mi])),
            ma_m,
            mb_m,
            umbral_rrr,
        )

    # Pooled por tarea (media intra-tarea sobre modelos, igual que `analizar`)
    ya_pooled = np.nanmean(mat_a, axis=0)
    yb_pooled = np.nanmean(mat_b, axis=0)
    pooled_res = _resumen_rrr_boot(
        float(np.nanmean(ya_pooled)),
        float(np.nanmean(yb_pooled)),
        np.nanmean(ya_pooled[idx], axis=1),
        np.nanmean(yb_pooled[idx], axis=1),
        umbral_rrr,
    )

    # Efecto fijo de modelo (promedio con igual peso entre estratos de modelo)
    tasa_a_fe = float(np.mean([np.nanmean(mat_a[mi]) for mi in range(n_modelos)]))
    tasa_b_fe = float(np.mean([np.nanmean(mat_b[mi]) for mi in range(n_modelos)]))
    fe_res = _resumen_rrr_boot(
        tasa_a_fe,
        tasa_b_fe,
        np.nanmean(ma_modelos, axis=0),
        np.nanmean(mb_modelos, axis=0),
        umbral_rrr,
    )

    apoyos_modelo = [por_modelo[m]["RRR_apoyo"] for m in modelos]
    if all(apoyos_modelo):
        soporte = "fuerte"
    elif any(apoyos_modelo):
        soporte = "parcial"
    else:
        soporte = "no apoyada"

    return {
        "par": f"{a}-{b}",
        "umbral_rrr": float(umbral_rrr),
        "pooled": pooled_res,
        "modelo_efecto_fijo": fe_res,
        "por_modelo": por_modelo,
        "RRR_soporte_por_modelo": soporte,
    }


def pass_at_k(n: int, c: int, k: int) -> float:
    """Estimador insesgado de pass@k (Chen et al., 2021) con n muestras y c aciertos."""
    if k > n:
        raise ValueError(f"k={k} no puede exceder el número de muestras n={n}")
    if n - c < k:
        return 1.0
    return 1.0 - comb(n - c, k) / comb(n, k)


def diagnostico_pass_k(
    filas: list[dict],
    *,
    condiciones: Sequence[str] | None = None,
    par_primario: tuple[str, str] | None = None,
    pares_comparacion: Sequence[tuple[str, str]] | None = None,
    k_alto: int = 4,
) -> dict:
    """Diagnóstico de concentración frente a cobertura para pass@k (Chen et al., B3).

    Descompone exactamente la diferencia Δpass@k = pass@k(trat) − pass@k(base) en cuatro
    componentes aditivos mutuamente excluyentes sobre tareas:
      1. Nueva cobertura (c_base == 0, c_trat >= 1): tareas inéditas resueltas.
      2. Concentración de aciertos (c_base >= 1, c_trat > c_base): mejoras en tareas que
         la línea base ya resolvía al menos una vez (suben pass@1, pero apenas mueven pass@k).
      3. Pérdida total de cobertura (c_base >= 1, c_trat == 0): tareas donde todos los modelos
         y repeticiones fallan sistemáticamente bajo el tratamiento (p. ej., tareas deterministas
         cegadas por un oráculo defectuoso).
      4. Regresión parcial (0 < c_trat < c_base): retrocesos parciales (p. ej., truncamientos).
    """
    conds = tuple(condiciones) if condiciones is not None else descubrir_condiciones(filas)
    modelos = sorted({r["modelo"] for r in filas})
    tareas = sorted({r["tarea"] for r in filas})
    n_tareas = len(tareas)

    if pares_comparacion is not None:
        pares = list(pares_comparacion)
    else:
        prim, _ = seleccionar_pares(conds, par_primario=par_primario)
        pares = [prim]
        for cand in [(prim[0], "A"), ("C_ref", prim[1]), ("C_ref", "A"), ("C_spec", "B")]:
            if cand[0] in conds and cand[1] in conds and cand[0] != cand[1] and cand not in pares:
                pares.append(cand)

    por_ambito: dict[str, dict] = {}
    for ambito in modelos + ["agregado"]:
        mods = set(modelos) if ambito == "agregado" else {ambito}
        conteos: dict[str, dict[str, tuple[int, int, int, float, str, str]]] = {c: {} for c in conds}
        cond_resumen: dict[str, dict] = {}

        for c in conds:
            ns = []
            for t in tareas:
                s = [r for r in filas if r["tarea"] == t and r["condicion"] == c and r["modelo"] in mods]
                n_s = len(s)
                c_s = sum(int(r["resuelta_heldout"]) for r in s)
                trunc_s = sum(int(r.get("truncado", 0)) for r in s)
                iter_med = float(np.mean([int(r.get("iteraciones", 1)) for r in s])) if s else 0.0
                cat = s[0].get("categoria", "") if s else ""
                crit = s[0].get("criterio", "") if s else ""
                conteos[c][t] = (n_s, c_s, trunc_s, iter_med, cat, crit)
                ns.append(n_s)

            n_min = min(ns) if ns else 0
            n_max = max(ns) if ns else 0
            k_eval = min(k_alto, n_min) if n_min > 0 else 0
            k2 = min(2, n_min) if n_min > 0 else 0

            p1_vals = [pass_at_k(n_s, c_s, 1) for n_s, c_s, *_ in conteos[c].values() if n_s >= 1]
            p2_vals = [pass_at_k(n_s, c_s, k2) for n_s, c_s, *_ in conteos[c].values() if k2 >= 1 and n_s >= k2]
            pk_vals = [pass_at_k(n_s, c_s, k_eval) for n_s, c_s, *_ in conteos[c].values() if k_eval >= 1 and n_s >= k_eval]

            fallo_total = sorted(t for t, (n_s, c_s, *_) in conteos[c].items() if n_s > 0 and c_s == 0)
            res_ge_1 = sum(1 for _, (n_s, c_s, *_) in conteos[c].items() if c_s >= 1)
            res_todas = sum(1 for _, (n_s, c_s, *_) in conteos[c].items() if n_s > 0 and c_s == n_s)
            parciales = sum(1 for _, (n_s, c_s, *_) in conteos[c].items() if 0 < c_s < n_s)
            tareas_trunc = sorted(t for t, (_, _, trunc_s, *_) in conteos[c].items() if trunc_s > 0)
            total_trunc = sum(trunc_s for _, (_, _, trunc_s, *_) in conteos[c].items())

            detalle_fallo = [
                {
                    "tarea": t,
                    "categoria": conteos[c][t][4],
                    "criterio": conteos[c][t][5],
                    "n_episodios": conteos[c][t][0],
                    "truncados": conteos[c][t][2],
                    "iteraciones_media": conteos[c][t][3],
                }
                for t in fallo_total
            ]

            cond_resumen[c] = {
                "n_tareas": n_tareas,
                "n_por_tarea_min": n_min,
                "n_por_tarea_max": n_max,
                "k_evaluado": k_eval,
                "pass_1": float(np.mean(p1_vals)) if p1_vals else float("nan"),
                "pass_2": float(np.mean(p2_vals)) if p2_vals else float("nan"),
                "pass_k": float(np.mean(pk_vals)) if pk_vals else float("nan"),
                "resueltas_al_menos_una": res_ge_1,
                "tasa_cobertura": res_ge_1 / n_tareas if n_tareas else float("nan"),
                "resueltas_todas": res_todas,
                "tasa_consistencia_total": res_todas / n_tareas if n_tareas else float("nan"),
                "parciales": parciales,
                "fallo_total_n": len(fallo_total),
                "tareas_fallo_total": fallo_total,
                "detalle_fallo_total": detalle_fallo,
                "episodios_truncados": total_trunc,
                "tareas_con_truncados": tareas_trunc,
            }

        comparaciones: dict[str, dict] = {}
        for trat, base in pares:
            k_comp = min(cond_resumen[trat]["k_evaluado"], cond_resumen[base]["k_evaluado"])
            tareas_conc: list[str] = []
            tareas_nueva: list[str] = []
            tareas_perdida: list[str] = []
            tareas_reg: list[str] = []
            tareas_reg_trunc: list[str] = []
            aciertos_conc = 0
            c_nueva = 0.0
            c_conc = 0.0
            c_perdida = 0.0
            c_reg = 0.0
            c_empate = 0.0
            p1_trat_sum = 0.0
            p1_base_sum = 0.0
            pk_trat_sum = 0.0
            pk_base_sum = 0.0

            for t in tareas:
                nt, ct, trunct, *_ = conteos[trat][t]
                nb, cb, *_ = conteos[base][t]
                p1_t = pass_at_k(nt, ct, 1)
                p1_b = pass_at_k(nb, cb, 1)
                pk_t = pass_at_k(nt, ct, k_comp) if k_comp >= 1 else float("nan")
                pk_b = pass_at_k(nb, cb, k_comp) if k_comp >= 1 else float("nan")
                p1_trat_sum += p1_t
                p1_base_sum += p1_b
                pk_trat_sum += pk_t
                pk_base_sum += pk_b
                diff_pk = (pk_t - pk_b) / n_tareas

                if cb == 0 and ct >= 1:
                    tareas_nueva.append(t)
                    c_nueva += diff_pk
                elif cb >= 1 and ct > cb:
                    tareas_conc.append(t)
                    aciertos_conc += ct - cb
                    c_conc += diff_pk
                elif cb >= 1 and ct == 0:
                    tareas_perdida.append(t)
                    c_perdida += diff_pk
                elif 0 < ct < cb:
                    tareas_reg.append(t)
                    if trunct > 0:
                        tareas_reg_trunc.append(t)
                    c_reg += diff_pk
                else:
                    c_empate += diff_pk

            dp1 = (p1_trat_sum - p1_base_sum) / n_tareas if n_tareas else float("nan")
            dpk = (pk_trat_sum - pk_base_sum) / n_tareas if n_tareas else float("nan")
            inversion = bool(dp1 > 0.0 and dpk < 0.0)
            comparaciones[f"{trat}-{base}"] = {
                "tratamiento": trat,
                "linea_base": base,
                "k_evaluado": k_comp,
                "delta_pass_1": float(dp1),
                "delta_pass_k": float(dpk),
                "inversion_pass_k": inversion,
                "delta_cobertura_ge_1": (
                    cond_resumen[trat]["resueltas_al_menos_una"]
                    - cond_resumen[base]["resueltas_al_menos_una"]
                ),
                "delta_resueltas_todas": (
                    cond_resumen[trat]["resueltas_todas"]
                    - cond_resumen[base]["resueltas_todas"]
                ),
                "tareas_nueva_cobertura": tareas_nueva,
                "n_tareas_nueva_cobertura": len(tareas_nueva),
                "contribucion_pass_k_nueva_cobertura": float(c_nueva),
                "tareas_concentracion": tareas_conc,
                "n_tareas_concentracion": len(tareas_conc),
                "aciertos_concentrados": int(aciertos_conc),
                "contribucion_pass_k_concentracion": float(c_conc),
                "tareas_perdida_cobertura": tareas_perdida,
                "n_tareas_perdida_cobertura": len(tareas_perdida),
                "contribucion_pass_k_perdida_cobertura": float(c_perdida),
                "tareas_regresion_parcial": tareas_reg,
                "n_tareas_regresion_parcial": len(tareas_reg),
                "tareas_regresion_con_truncados": tareas_reg_trunc,
                "contribucion_pass_k_regresion_parcial": float(c_reg),
                "contribucion_pass_k_empate": float(c_empate),
            }

        por_ambito[ambito] = {"condiciones": cond_resumen, "comparaciones": comparaciones}

    return {
        "k_objetivo": int(k_alto),
        "condiciones": list(conds),
        "pares_evaluados": [f"{a}-{b}" for a, b in pares],
        "por_ambito": por_ambito,
    }


def analizar(
    filas: list[dict],
    *,
    par_primario: tuple[str, str] | None = None,
    pares_secundarios: Sequence[tuple[str, str]] | None = None,
) -> dict:
    rng = np.random.default_rng(SEED)
    modelos = sorted({r["modelo"] for r in filas})
    condiciones = descubrir_condiciones(filas)
    prim, secs = seleccionar_pares(condiciones, par_primario=par_primario, pares_secundarios=pares_secundarios)
    todos_pares = [prim] + list(secs)
    par_prim_key = f"{prim[0]}-{prim[1]}"

    resultado: dict = {"modelos": {}, "pooled": {}, "n_episodios": len(filas)}

    tablas = {m: pass_por_tarea(filas, m, condiciones=condiciones) for m in modelos}
    tareas = sorted(tablas[modelos[0]].keys())

    def vector(modelo_list: Sequence[str], a: str, b: str) -> np.ndarray:
        return np.array([np.mean([tablas[m][t][a] - tablas[m][t][b] for m in modelo_list]) for t in tareas])

    # Secuencia RNG exacta preservada para reproducción bit a bit del histórico A/B/C
    for m in modelos:
        res: dict = {}
        for a, b in todos_pares:
            d = vector([m], a, b)
            mu, lo, hi = boot_media_diferencia(d, rng)
            res[f"{a}-{b}"] = {"media": mu, "ic_lo": lo, "ic_hi": hi}
        res["H1_apoyo"] = bool(res[par_prim_key]["media"] >= UMBRAL_H1 and res[par_prim_key]["ic_lo"] > 0)
        res["tasa"] = {c: float(np.mean([tablas[m][t][c] for t in tareas])) for c in condiciones}
        resultado["modelos"][m] = res

    pooled: dict = {}
    for a, b in todos_pares:
        d = vector(modelos, a, b)
        mu, lo, hi = boot_media_diferencia(d, rng)
        idx = rng.integers(0, len(d), size=(N_BOOT, len(d)))
        boot = d[idx].mean(axis=1)
        pooled[f"{a}-{b}"] = {"media": mu, "ic_lo": lo, "ic_hi": hi, "p": p_bootstrap(d, boot)}
    if secs:
        ajustes = holm({f"{a}-{b}": pooled[f"{a}-{b}"]["p"] for a, b in secs})
        for clave, p_h in ajustes.items():
            pooled[clave]["p_holm"] = p_h
    pooled["H1_apoyo"] = bool(pooled[par_prim_key]["media"] >= UMBRAL_H1 and pooled[par_prim_key]["ic_lo"] > 0)
    resultado["pooled"] = pooled

    # H1 por modelo: soporte fuerte o parcial (D-17)
    apoyos = [resultado["modelos"][m]["H1_apoyo"] for m in modelos]
    if all(apoyos):
        resultado["H1_soporte"] = "fuerte"
    elif any(apoyos):
        resultado["H1_soporte"] = "parcial"
    else:
        resultado["H1_soporte"] = "no apoyada"

    # H2: razón de medianas de tokens totales por tarea-condición (D-16), par primario
    h2: dict = {}
    c_trat_h2, c_base_h2 = prim
    for m in modelos + ["agregado"]:
        mods = modelos if m == "agregado" else [m]
        tok: dict[tuple[str, str], int] = {}
        for mm in mods:
            t = tokens_por_tarea(filas, mm, condiciones=(c_base_h2, c_trat_h2))
            for tarea in tareas:
                for c in (c_base_h2, c_trat_h2):
                    tok.setdefault((tarea, c), 0)
                    tok[(tarea, c)] += t[tarea][c]
        tb = np.array([tok[(t, c_base_h2)] for t in tareas], dtype=float)
        tc = np.array([tok[(t, c_trat_h2)] for t in tareas], dtype=float)
        med_b = float(np.median(tb))
        razon = float(np.median(tc) / med_b) if med_b > 0 else float("nan")
        idx = rng.integers(0, len(tareas), size=(N_BOOT, len(tareas)))
        denom = np.median(tb[idx], axis=1)
        boot = np.where(denom > 0, np.median(tc[idx], axis=1) / denom, np.nan)
        h2[m] = {
            "razon": razon,
            "ic_lo": float(np.nanquantile(boot, 0.025)),
            "ic_hi": float(np.nanquantile(boot, 0.975)),
            "H2_apoyo": bool(not np.isnan(razon) and razon <= LIMITE_H2),
        }
    resultado["H2"] = h2

    trunc: dict[str, int] = {}
    for m in modelos:
        for c in condiciones:
            s = [r for r in filas if r["modelo"] == m and r["condicion"] == c]
            trunc[f"{m}|{c}"] = sum(int(r["truncado"]) for r in s)
    resultado["truncados"] = trunc
    resultado["coste_usd"] = round(sum(float(r["coste_usd"]) for r in filas), 4)

    # Extensiones B6 y B3 (semillas independientes: nunca alteran los números históricos)
    resultado["condiciones"] = list(condiciones)
    resultado["par_primario"] = par_prim_key
    resultado["pares_secundarios"] = [f"{a}-{b}" for a, b in secs]
    resultado["analisis_primario"] = {
        "metodo": "bootstrap pareado sobre tareas",
        "variante_efecto_fijo": "bootstrap pareado sobre tareas con modelo como efecto fijo",
        "protocolo": "PREREGISTRO §6, D-03, D-17",
        "par_primario": par_prim_key,
        "umbral_absoluto_h1": UMBRAL_H1,
        "umbral_relativo_rrr": UMBRAL_RRR,
        "semilla_legacy": SEED,
        "semilla_efecto_fijo": SEED_MODELO_FE,
        "semilla_rrr": SEED_RRR,
        "n_boot": N_BOOT,
    }
    resultado["modelo_efecto_fijo"] = {
        f"{a}-{b}": bootstrap_efecto_fijo_modelo(filas, a, b, seed=SEED_MODELO_FE + i)
        for i, (a, b) in enumerate(todos_pares)
    }
    resultado["rrr"] = {
        f"{a}-{b}": calcular_rrr(filas, a, b, seed=SEED_RRR + i)
        for i, (a, b) in enumerate(todos_pares)
    }
    resultado["diagnostico_pass_k"] = diagnostico_pass_k(
        filas, condiciones=condiciones, par_primario=prim
    )
    return resultado


def cargar_llamadas(ruta: Path = LLAMADAS) -> dict[tuple, dict]:
    """Suma tokens por tipo y número de llamadas por episodio (tarea, condición, repetición, modelo)."""
    acc: dict[tuple, dict] = defaultdict(lambda: {"entrada": 0, "salida": 0, "razonamiento": 0, "llamadas": 0})
    with open(ruta, encoding="utf-8") as f:
        for linea in f:
            d = json.loads(linea)
            a = acc[(d["tarea"], d["condicion"], str(d["rep"]), d["modelo"])]
            a["entrada"] += int(d["tokens_entrada"])
            a["salida"] += int(d["tokens_salida"])
            a["razonamiento"] += int(d["tokens_razonamiento"])
            a["llamadas"] += 1
    return acc


def complementarias(filas: list[dict], llamadas: dict[tuple, dict] | None = None) -> dict:
    rng = np.random.default_rng(SEED_COMPLEMENTARIAS)
    modelos = sorted({r["modelo"] for r in filas})
    tareas = sorted({r["tarea"] for r in filas})
    condiciones = descubrir_condiciones(filas)
    out: dict = {
        "condiciones": list(condiciones),
        "pass_k": {},
        "iteraciones": {},
        "tokens": {},
        "costo": {},
        "llamadas_consistentes": None,
        "llamadas_total": 0,
    }

    for m in modelos + ["agregado"]:
        mods = modelos if m == "agregado" else [m]
        for c in condiciones:
            for k in (1, 2, 4):
                por_tarea = []
                valido = True
                for t in tareas:
                    s = [r for r in filas if r["tarea"] == t and r["condicion"] == c and r["modelo"] in mods]
                    if len(s) < k:
                        valido = False
                        break
                    cc = sum(int(r["resuelta_heldout"]) for r in s)
                    por_tarea.append(pass_at_k(len(s), cc, k))
                if not valido or not por_tarea:
                    continue
                arr = np.array(por_tarea)
                idx = rng.integers(0, len(arr), size=(N_BOOT, len(arr)))
                boot = arr[idx].mean(axis=1)
                out["pass_k"][f"{m}|{c}|{k}"] = {
                    "media": float(arr.mean()),
                    "ic_lo": float(np.quantile(boot, 0.025)),
                    "ic_hi": float(np.quantile(boot, 0.975)),
                }

    for m in modelos:
        for c in condiciones:
            s = [r for r in filas if r["modelo"] == m and r["condicion"] == c]
            if not s:
                continue
            it = np.array([int(r["iteraciones"]) for r in s])
            out["iteraciones"][f"{m}|{c}"] = {
                "media": float(it.mean()),
                "maximo": int(it.max()),
                "episodios_con_reintento": int((it > 1).sum()),
                "n": len(s),
                "llamadas": int(it.sum()),
            }

    if llamadas:
        total_llamadas = sum(v["llamadas"] for v in llamadas.values())
        total_iter = sum(int(r["iteraciones"]) for r in filas)
        out["llamadas_consistentes"] = total_llamadas == total_iter
        out["llamadas_total"] = total_llamadas

        for c in condiciones:
            ep = [(k, v) for k, v in llamadas.items() if k[1] == c]
            if not ep:
                continue
            for tipo in ("entrada", "salida", "razonamiento"):
                vals = np.array([v[tipo] for _, v in ep], dtype=float)
                out["tokens"][f"{c}|{tipo}"] = {"mediana": float(np.median(vals)), "media": float(vals.mean())}
            tot = np.array([v["entrada"] + v["salida"] + v["razonamiento"] for _, v in ep], dtype=float)
            out["tokens"][f"{c}|total"] = {"mediana": float(np.median(tot)), "media": float(tot.mean())}

    for c in condiciones:
        s = [r for r in filas if r["condicion"] == c]
        coste = sum(float(r["coste_usd"]) for r in s)
        ok = sum(int(r["resuelta_heldout"]) for r in s)
        out["costo"][c] = {
            "coste_usd": coste,
            "resueltas": ok,
            "usd_por_resuelta": coste / ok if ok else float("nan"),
        }
    return out


def h3_datos(ruta: Path | None = None) -> dict | None:
    objetivo = ruta if ruta is not None else SALIDA_H3
    if not objetivo.exists():
        return None
    return json.loads(objetivo.read_text(encoding="utf-8"))


# --- Helpers LaTeX listos para el manuscrito -------------------------------


def _tex_num(x: float | None, dec: int = 3, signo: bool = False) -> str:
    if x is None or np.isnan(x):
        return "---"
    s = f"{x:+.{dec}f}" if signo else f"{x:.{dec}f}"
    return s.replace(".", "{,}").replace("-", "$-$").replace("+", "+")


def _etiqueta_par_tex(par: str) -> str:
    a, b = par.split("-", 1)
    return f"{a.replace('_', '\\_')} $-$ {b.replace('_', '\\_')}"


def tabla_modelo_efecto_fijo_latex(res: dict, par: str | None = None) -> str:
    """Genera una tabla LaTeX con el bootstrap pareado con `modelo` como efecto fijo e interacción."""
    clave = par or res.get("par_primario", "C-B")
    fe = res["modelo_efecto_fijo"][clave]
    etiqueta = _etiqueta_par_tex(clave)
    L = [
        "\\begin{tabular}{lcccc}",
        "\\toprule",
        f"Estrato / contraste ({etiqueta}) & $\\hat{{\\Delta}}$ & IC95\\% & $p$ & H1 ($\\geq 0{{,}}10$) \\\\",
        "\\midrule",
        f"Efecto fijo por modelo ($\\hat{{\\delta}}_{{\\text{{FE}}}}$) & "
        f"{_tex_num(fe['delta_fe'], 4, signo=True)} & "
        f"[{_tex_num(fe['ic_lo'], 4, signo=True)}; {_tex_num(fe['ic_hi'], 4, signo=True)}] & "
        f"{_tex_num(fe['p'], 4)} & {'sí' if fe['H1_apoyo'] else 'no'} \\\\",
        "\\midrule",
    ]
    for m, vm in fe["por_modelo"].items():
        nombre = m.replace("opencode-go/", "").replace("_", "\\_")
        L.append(
            f"{nombre} & {_tex_num(vm['delta'], 4, signo=True)} & "
            f"[{_tex_num(vm['ic_lo'], 4, signo=True)}; {_tex_num(vm['ic_hi'], 4, signo=True)}] & "
            f"{_tex_num(vm['p'], 4)} & {'sí' if vm['H1_apoyo'] else 'no'} \\\\"
        )
    inter = fe["interaccion_modelo_condicion"]
    if inter["contrastes"]:
        L.append("\\midrule")
        for nombre_c, vc in inter["contrastes"].items():
            limpio = nombre_c.replace("opencode-go/", "").replace("_", "\\_").replace(" - ", " $-$ ")
            L.append(
                f"Interacción ({limpio}) & {_tex_num(vc['diferencia'], 4, signo=True)} & "
                f"[{_tex_num(vc['ic_lo'], 4, signo=True)}; {_tex_num(vc['ic_hi'], 4, signo=True)}] & "
                f"{_tex_num(vc['p_holm'], 4)} & --- \\\\"
            )
    L += ["\\bottomrule", "\\end{tabular}"]
    return "\n".join(L) + "\n"


def tabla_rrr_latex(res: dict, par: str | None = None) -> str:
    """Genera una tabla LaTeX de reducción relativa de error respecto al margen (RRR)."""
    clave = par or res.get("par_primario", "C-B")
    bloque = res["rrr"][clave]
    etiqueta = _etiqueta_par_tex(clave)
    L = [
        "\\begin{tabular}{lccccc}",
        "\\toprule",
        f"Ámbito ({etiqueta}) & Base & Trat. & RRR & IC95\\% & RRR $\\geq 0{{,}}50$ \\\\",
        "\\midrule",
    ]
    filas_tabla = [
        ("Agregado (pooled)", bloque["pooled"]),
        ("Efecto fijo por modelo", bloque["modelo_efecto_fijo"]),
    ] + [
        (m.replace("opencode-go/", "").replace("_", "\\_"), v)
        for m, v in bloque["por_modelo"].items()
    ]
    for nombre, v in filas_tabla:
        L.append(
            f"{nombre} & {_tex_num(v['tasa_b'], 4)} & {_tex_num(v['tasa_a'], 4)} & "
            f"{_tex_num(v['rrr'], 3)} & "
            f"[{_tex_num(v['ic_lo'], 3)}; {_tex_num(v['ic_hi'], 3)}] & "
            f"{'sí' if v['RRR_apoyo'] else 'no'} \\\\"
        )
    L += ["\\bottomrule", "\\end{tabular}"]
    return "\n".join(L) + "\n"


def tabla_diagnostico_pass_k_latex(diag: dict, par: str | None = None) -> str:
    """Genera una tabla LaTeX de cobertura, consistencia total y descomposición pass@1 vs pass@4."""
    k = diag["k_objetivo"]
    conds = diag["condiciones"]
    ag = diag["por_ambito"]["agregado"]
    L = [
        "\\begin{tabular}{lccccc}",
        "\\toprule",
        f"Cond. & pass@1 & pass@{k} & $\\geq 1$ acierto & Todas & 0 aciertos \\\\",
        "\\midrule",
    ]
    for c in conds:
        vc = ag["condiciones"][c]
        fallos = ", ".join(vc["tareas_fallo_total"]) if vc["tareas_fallo_total"] else "---"
        L.append(
            f"{c.replace('_', '\\_')} & {_tex_num(vc['pass_1'], 3)} & {_tex_num(vc['pass_k'], 3)} & "
            f"{vc['resueltas_al_menos_una']}/{vc['n_tareas']} & "
            f"{vc['resueltas_todas']}/{vc['n_tareas']} & {fallos} \\\\"
        )
    L += ["\\bottomrule", "\\end{tabular}"]
    return "\n".join(L) + "\n"


def _fmt_opt(x: float | None, spec: str = ".3f") -> str:
    if x is None or np.isnan(x):
        return "—"
    return format(x, spec)


def redactar(res: dict, comp: dict | None = None, h3: dict | None = None) -> str:
    condiciones = res.get("condiciones", list(CONDICIONES))
    par_prim = res.get("par_primario", "C-B")
    pares_sec = res.get("pares_secundarios", ["C-A", "B-A"])
    prim_a, prim_b = par_prim.split("-", 1)
    etiqueta_prim = f"{prim_a} − {prim_b}"

    L = [
        "# Análisis confirmatorio (experimento)",
        "",
        "Generado por `analisis/analizar_experimento.py`. No editar a mano.",
        "",
        f"- **Análisis primario declarado (PREREGISTRO §6, D-03, D-17):** bootstrap pareado sobre tareas "
        f"({N_BOOT} remuestreos; semilla base {SEED}; efecto fijo por modelo con semilla {SEED_MODELO_FE}).",
        f"- Episodios: {res['n_episodios']}. Coste a precio de lista: {res['coste_usd']} USD.",
        f"- Condiciones evaluadas: {', '.join(condiciones)}. Par primario: **{etiqueta_prim}**.",
        "",
        f"## H1 (corrección, análisis primario): {etiqueta_prim}",
        "",
        "| Comparación | Diferencia media (pooled) | IC95% | p (bootstrap) | p (Holm) |",
        "|---|---|---|---|---|",
    ]
    p = res["pooled"]
    L.append(
        f"| **{etiqueta_prim}** (primaria, agregada) | {p[par_prim]['media']:+.3f} | "
        f"[{p[par_prim]['ic_lo']:+.3f}, {p[par_prim]['ic_hi']:+.3f}] | {p[par_prim]['p']:.4f} | — |"
    )
    for par in pares_sec:
        if par not in p:
            continue
        a, b = par.split("-", 1)
        p_h = p[par].get("p_holm", p[par]["p"])
        L.append(
            f"| {a} − {b} (secundaria) | {p[par]['media']:+.3f} | "
            f"[{p[par]['ic_lo']:+.3f}, {p[par]['ic_hi']:+.3f}] | {p[par]['p']:.4f} | {p_h:.3f} |"
        )
    L += [
        "",
        f"**Criterio absoluto de H1 (≥ {UMBRAL_H1:+.2f} y límite inferior > 0):** "
        f"{'SE CUMPLE' if p['H1_apoyo'] else 'NO SE CUMPLE'}. "
        f"Soporte por modelo: **{res['H1_soporte']}**.",
    ]

    # B6: Efecto fijo por modelo e interacción modelo × condición
    if "modelo_efecto_fijo" in res and par_prim in res["modelo_efecto_fijo"]:
        fe = res["modelo_efecto_fijo"][par_prim]
        inter = fe["interaccion_modelo_condicion"]
        L += [
            "",
            f"### Bootstrap pareado con `modelo` como efecto fijo ({etiqueta_prim}, B6)",
            "",
            "| Estrato / contraste | Diferencia | IC95% | p (bilateral) | p (Holm) | Cumple H1 |",
            "|---|---|---|---|---|---|",
            f"| **Efecto fijo por modelo (`delta_fe`)** | {fe['delta_fe']:+.4f} | "
            f"[{fe['ic_lo']:+.4f}, {fe['ic_hi']:+.4f}] | {fe['p']:.4f} | — | "
            f"{'sí' if fe['H1_apoyo'] else 'no'} |",
        ]
        for m, vm in fe["por_modelo"].items():
            L.append(
                f"| {m} | {vm['delta']:+.4f} | [{vm['ic_lo']:+.4f}, {vm['ic_hi']:+.4f}] | "
                f"{vm['p']:.4f} | — | {'sí' if vm['H1_apoyo'] else 'no'} |"
            )
        for nombre_c, vc in inter["contrastes"].items():
            L.append(
                f"| Interacción `modelo × condición` ({nombre_c}) | {vc['diferencia']:+.4f} | "
                f"[{vc['ic_lo']:+.4f}, {vc['ic_hi']:+.4f}] | {vc['p']:.4f} | {vc['p_holm']:.4f} | — |"
            )
        L += [
            "",
            f"- Prueba ómnibus de heterogeneidad entre modelos: Q = {inter['dispersion_q']:.6f}, "
            f"p = {inter['p_omnibus']:.4f}. Interacción `modelo × condición` detectada: "
            f"**{'sí' if inter['interaccion_detectada'] else 'no'}**.",
        ]

    # B3-metrics: RRR relativo al margen de mejora
    if "rrr" in res and par_prim in res["rrr"]:
        rb = res["rrr"][par_prim]
        L += [
            "",
            f"### Reducción relativa de error respecto al margen (`RRR`, criterio ≥ {UMBRAL_RRR:.2f}, B3)",
            "",
            f"Fórmula: `RRR({prim_a}, {prim_b}) = (tasa_{prim_a} − tasa_{prim_b}) / (1 − tasa_{prim_b})` "
            f"(proporción de fallos residuales de `{prim_b}` eliminados por `{prim_a}`).",
            "",
            "| Ámbito | Tasa base | Tasa trat. | Margen (1 − base) | RRR | IC95% | p | Cumple RRR (≥ 0,50 e IC > 0) |",
            "|---|---|---|---|---|---|---|---|",
        ]
        filas_rrr = [
            ("Agregado (pooled)", rb["pooled"]),
            ("Efecto fijo por modelo", rb["modelo_efecto_fijo"]),
        ] + [(m, v) for m, v in rb["por_modelo"].items()]
        for nombre, v in filas_rrr:
            ic_txt = f"[{_fmt_opt(v['ic_lo'], '+.3f')}, {_fmt_opt(v['ic_hi'], '+.3f')}]" if v["evaluable"] else "—"
            L.append(
                f"| {nombre} | {v['tasa_b']:.4f} | {v['tasa_a']:.4f} | {v['margen']:.4f} | "
                f"{_fmt_opt(v['rrr'], '+.3f')} | {ic_txt} | {_fmt_opt(v['p'], '.4f')} | "
                f"{'sí' if v['RRR_apoyo'] else 'no'} |"
            )
        L += [
            "",
            f"- Soporte RRR por modelo: **{rb['RRR_soporte_por_modelo']}**.",
        ]

    # Tasas pass@1 por modelo y condición (generalizado)
    cols_cond = " | ".join(condiciones)
    sep_cond = "|".join(["---"] * len(condiciones))
    L += [
        "",
        "## Tasas pass@1 por modelo y condición",
        "",
        f"| Modelo | {cols_cond} | {etiqueta_prim} | IC95% | Cumple H1 |",
        f"|---|{sep_cond}|---|---|---|",
    ]
    for m, r in res["modelos"].items():
        cb = r[par_prim]
        tasas_str = " | ".join(f"{r['tasa'][c]:.3f}" for c in condiciones)
        L.append(
            f"| {m} | {tasas_str} | {cb['media']:+.3f} | "
            f"[{cb['ic_lo']:+.3f}, {cb['ic_hi']:+.3f}] | {'sí' if r['H1_apoyo'] else 'no'} |"
        )

    L += [
        "",
        f"## H2 (costo): razón de medianas de tokens {prim_a} / {prim_b}",
        "",
        "| Modelo | Razón | IC95% | Cumple H2 (≤ 2) |",
        "|---|---|---|---|",
    ]
    for m, r in res["H2"].items():
        L.append(f"| {m} | {r['razon']:.3f} | [{r['ic_lo']:.3f}, {r['ic_hi']:.3f}] | {'sí' if r['H2_apoyo'] else 'no'} |")

    L += ["", "## Truncados (tope de 20 000 tokens, D-36)", "", "| Modelo | Condición | Truncados |", "|---|---|---|"]
    for k, v in res["truncados"].items():
        m, c = k.split("|")
        L.append(f"| {m} | {c} | {v} |")

    # B3-metrics: Diagnóstico pass@4 vs pass@1
    if "diagnostico_pass_k" in res:
        diag = res["diagnostico_pass_k"]
        k_obj = diag["k_objetivo"]
        ag = diag["por_ambito"]["agregado"]
        L += [
            "",
            f"## Diagnóstico pass@{k_obj} frente a pass@1: concentración vs cobertura (B3)",
            "",
            f"| Condición (agregado) | pass@1 | pass@{k_obj} | Resueltas ≥1 rep | Resueltas todas | Parciales | 0 aciertos (tareas) | Truncados |",
            "|---|---|---|---|---|---|---|---|",
        ]
        for c in condiciones:
            vc = ag["condiciones"][c]
            ceros = ", ".join(vc["tareas_fallo_total"]) if vc["tareas_fallo_total"] else "ninguna"
            L.append(
                f"| {c} | {vc['pass_1']:.4f} | {vc['pass_k']:.4f} | "
                f"{vc['resueltas_al_menos_una']}/{vc['n_tareas']} | "
                f"{vc['resueltas_todas']}/{vc['n_tareas']} | {vc['parciales']} | "
                f"{vc['fallo_total_n']} ({ceros}) | {vc['episodios_truncados']} |"
            )
        L += [
            "",
            f"### Descomposición de Δpass@{k_obj} (agregado)",
            "",
            f"| Comparación | Δpass@1 | Δpass@{k_obj} | Inversión | Concentración (tareas / aciertos / Δpass@{k_obj}) | Pérdida cobertura (tareas / Δpass@{k_obj}) | Nueva cobertura | Regresión parcial (con trunc.) |",
            "|---|---|---|---|---|---|---|---|",
        ]
        for par_d, dc in ag["comparaciones"].items():
            t_perd = ", ".join(dc["tareas_perdida_cobertura"]) if dc["tareas_perdida_cobertura"] else "—"
            t_nueva = ", ".join(dc["tareas_nueva_cobertura"]) if dc["tareas_nueva_cobertura"] else "—"
            t_reg_tr = ", ".join(dc["tareas_regresion_con_truncados"]) if dc["tareas_regresion_con_truncados"] else "—"
            L.append(
                f"| {par_d.replace('-', ' − ')} | {dc['delta_pass_1']:+.4f} | {dc['delta_pass_k']:+.4f} | "
                f"{'SÍ' if dc['inversion_pass_k'] else 'no'} | "
                f"{dc['n_tareas_concentracion']} ({dc['aciertos_concentrados']} aciertos; {dc['contribucion_pass_k_concentracion']:+.4f}) | "
                f"{dc['n_tareas_perdida_cobertura']} ({t_perd}; {dc['contribucion_pass_k_perdida_cobertura']:+.4f}) | "
                f"{dc['n_tareas_nueva_cobertura']} ({t_nueva}; {dc['contribucion_pass_k_nueva_cobertura']:+.4f}) | "
                f"{dc['n_tareas_regresion_parcial']} (trunc.: {t_reg_tr}; {dc['contribucion_pass_k_regresion_parcial']:+.4f}) |"
            )

    h3_obj = h3 if h3 is not None else h3_datos()
    L += ["", "## H3 (detección de mutantes, D-39)", ""]
    if h3_obj:
        L += [
            f"- Puntuación de la suite de C: {h3_obj['puntuacion_C']:.3f}. Línea base de B: {h3_obj['puntuacion_B']:.3f}.",
            f"- Diferencia C − B: {h3_obj['diferencia']:+.3f} [IC95% {h3_obj['ic_lo']:+.3f}, {h3_obj['ic_hi']:+.3f}].",
            f"- Mutantes: {h3_obj['totales']['mutantes']} generados; {h3_obj['totales']['equivalentes']} equivalentes excluidos; "
            f"{h3_obj['totales']['indeterminados']} indeterminados incluidos; {h3_obj['totales']['no_equivalentes']} evaluados.",
            f"- **H3: {'SE CUMPLE' if h3_obj['H3_apoyo'] else 'NO SE CUMPLE'}** (lectura: fuerza de la suite, no efecto sobre los modelos; ver D-40).",
        ]
    else:
        L.append("**No disponible.** Ejecutar `analisis/h3_mutantes.py`.")

    if comp:
        conds_comp = comp.get("condiciones", condiciones)
        L += [
            "",
            "## Métricas complementarias (PREREGISTRO §7)",
            "",
            "### pass@1, pass@2 y pass@4",
            "",
            "| Modelo | Condición | pass@1 | pass@2 | pass@4 |",
            "|---|---|---|---|---|",
        ]
        for m in sorted({k.split("|")[0] for k in comp["pass_k"]}):
            for c in conds_comp:
                celdas = []
                for k in (1, 2, 4):
                    clave_pk = f"{m}|{c}|{k}"
                    if clave_pk in comp["pass_k"]:
                        v = comp["pass_k"][clave_pk]
                        celdas.append(f"{v['media']:.3f} [{v['ic_lo']:.3f}, {v['ic_hi']:.3f}]")
                    else:
                        celdas.append("—")
                L.append(f"| {m} | {c} | " + " | ".join(celdas) + " |")
        L += [
            "",
            "Por modelo, se usa el número de repeticiones por tarea de cada modelo; la fila *agregado* agrupa todos los modelos.",
            "",
            "### Iteraciones por episodio",
            "",
            "| Modelo | Condición | Media | Máximo | Episodios con reintento | Llamadas |",
            "|---|---|---|---|---|---|",
        ]
        for k, v in comp["iteraciones"].items():
            m, c = k.split("|")
            L.append(
                f"| {m} | {c} | {v['media']:.3f} | {v['maximo']} | "
                f"{v['episodios_con_reintento']} de {v['n']} | {v['llamadas']} |"
            )
        if comp.get("tokens"):
            L += [
                "",
                f"Llamadas en `llamadas.jsonl`: {comp['llamadas_total']}. "
                f"Coinciden con la suma de iteraciones: {'sí' if comp['llamadas_consistentes'] else 'NO'}.",
                "",
                "### Tokens por episodio (suma de todas las llamadas del episodio, todos los modelos)",
                "",
                "| Condición | Entrada (mediana) | Salida (mediana) | Razonamiento (mediana) | Total (mediana) | Total (media) |",
                "|---|---|---|---|---|---|",
            ]
            for c in conds_comp:
                t = comp["tokens"]
                if f"{c}|total" not in t:
                    continue
                L.append(
                    f"| {c} | {t[c + '|entrada']['mediana']:.0f} | {t[c + '|salida']['mediana']:.0f} | "
                    f"{t[c + '|razonamiento']['mediana']:.0f} | {t[c + '|total']['mediana']:.0f} | {t[c + '|total']['media']:.0f} |"
                )
        L += [
            "",
            "### Costo por solución correcta",
            "",
            "| Condición | Coste total (USD) | Resueltas | USD por resuelta |",
            "|---|---|---|---|",
        ]
        for c in conds_comp:
            if c not in comp["costo"]:
                continue
            v = comp["costo"][c]
            L.append(f"| {c} | {v['coste_usd']:.4f} | {v['resueltas']} | {v['usd_por_resuelta']:.5f} |")

    L += [
        "",
        "## Cumplimiento del preregistro",
        "",
        "| Elemento (PREREGISTRO) | Estado | Nota |",
        "|---|---|---|",
        "| H1 primaria y secundarias con Holm (§2, §6) | Ejecutado | Bootstrap pareado sobre tareas (primario), más variante con `modelo` como efecto fijo (B6). |",
        "| Sensibilidad con regresión mixta y GEE (D-17) | Ejecutado | Ver `sensibilidad.md`; reconciliación bootstrap/GEE/GLMM (D-41, B6). |",
        "| H1 relativa al margen (RRR ≥ 0,50) y diagnóstico pass@4 (B3) | Ejecutado | Ver secciones dedicadas arriba. |",
        "| H2 con desglose de tokens y costo por resuelta (§7) | Ejecutado | Ver arriba. |",
        "| H3 con equivalentes reportados (§7, §9) | Ejecutado | Ver `h3.md` (D-39). |",
        "| pass@2 y pass@4 (§7) | Ejecutado | Ver arriba. |",
        "| Iteraciones y tokens por episodio (§7) | Ejecutado | Ver arriba. |",
        "| Potencia de H1 (§6) | Ejecutado | `analisis/potencia.md`. |",
        "| Truncados por condición y modelo (§5, D-36) | Ejecutado | Ver tabla de truncados. |",
        "| Tiempos por llamada y episodio (§7) | **No ejecutado en Ronda 1** | `llamadas.jsonl` de Ronda 1 solo guarda la hora de inicio; Ronda 2 registra `latencia_ms`. |",
        "| Comprobaciones estáticas y aserciones dinámicas en el bucle de C (§3, §8) | **No implementado en Ronda 1** | Ronda 1 usó solo equivalencia y chi-cuadrado (D-44); Ronda 2 separa `C_spec` y `C_ref` (B2). |",
        "| Propiedades metamórficas en la suite reservada (§8) | **No implementado en Ronda 1** | Implementado en Nivel 1 (`verificacion_especificacion.py`) para Ronda 2 (B2). |",
        "| Equivalencia parcial con auxiliares (§9) | **No encontrado en Ronda 1** | Revisar cobertura de ancillas en catálogo extendido (K4). |",
        "| Régimen con ruido despolarizante (§10) | **No ejecutado en Ronda 1** | Disponible con `--ruido` en Ronda 2. |",
        "| Reintentos de B (§3, §11) | **Hallazgo Ronda 1** | En Ronda 1, B nunca reintentó (0 de 400). |",
        "| Presupuesto igualado B-tok (§3) | Excluido en Ronda 1 | D-06 en Ronda 1; incluido como `B_tok` en Ronda 2 (B4). |",
    ]
    return "\n".join(L) + "\n"


def _parsear_par(texto: str) -> tuple[str, str]:
    partes = [p.strip() for p in texto.split("-", 1)]
    if len(partes) != 2 or not partes[0] or not partes[1]:
        raise argparse.ArgumentTypeError(f"par inválido {texto!r}; use formato A-B (p. ej. C_spec-B_tok)")
    return partes[0], partes[1]


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Análisis confirmatorio y diagnósticos del experimento.")
    p.add_argument("--episodios", type=Path, default=None, help="Ruta a episodios.csv (default: resultados/experimento/episodios.csv)")
    p.add_argument("--llamadas", type=Path, default=None, help="Ruta opcional a llamadas.jsonl")
    p.add_argument("--h3", type=Path, default=None, help="Ruta opcional a resultados_h3.json")
    p.add_argument(
        "--salida",
        type=Path,
        default=None,
        help="Directorio de salida (escribe analisis.md y resultados_experimento.json) o ruta a archivo .md",
    )
    p.add_argument("--salida-json", type=Path, default=None, help="Ruta explícita para resultados_experimento.json")
    p.add_argument("--par-primario", type=_parsear_par, default=None, help="Par primario explícito, p. ej. C_spec-B_tok")
    p.add_argument(
        "--pares",
        type=str,
        default=None,
        help="Pares secundarios separados por comas, p. ej. C_spec-B,C_ref-B_tok",
    )
    return p.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    if argv is None:
        filas = cargar()
        llamadas_path = LLAMADAS
        llamadas = cargar_llamadas(llamadas_path) if llamadas_path.exists() else None
        h3 = h3_datos()
        md_path = SALIDA_MD
        json_path = SALIDA_JSON
        par_prim = None
        pares_sec = None
    else:
        args = parse_args(argv)
        ep_path = args.episodios if args.episodios is not None else ENTRADA
        filas = cargar(ep_path)
        if args.llamadas is not None:
            llamadas = cargar_llamadas(args.llamadas) if args.llamadas.exists() else None
        else:
            auto_llam = ep_path.parent / "llamadas.jsonl"
            llamadas = cargar_llamadas(auto_llam) if auto_llam.exists() else None
        h3 = h3_datos(args.h3)
        if args.salida is None:
            md_path = SALIDA_MD
            json_path = args.salida_json if args.salida_json is not None else SALIDA_JSON
        elif args.salida.suffix.lower() == ".md":
            md_path = args.salida
            json_path = args.salida_json if args.salida_json is not None else args.salida.with_suffix(".json")
        else:
            md_path = args.salida / "analisis.md"
            json_path = args.salida_json if args.salida_json is not None else args.salida / "resultados_experimento.json"
        par_prim = args.par_primario
        pares_sec = [_parsear_par(x) for x in args.pares.split(",") if x.strip()] if args.pares else None

    res = analizar(filas, par_primario=par_prim, pares_secundarios=pares_sec)
    comp = complementarias(filas, llamadas)
    res["complementarias"] = comp
    texto = redactar(res, comp, h3=h3)
    md_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text(texto, encoding="utf-8")
    json_path.write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    print(texto)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
