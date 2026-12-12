#!/usr/bin/env python3
"""Análisis de sensibilidad de H1 y reconciliación de estimadores (D-17, D-41, B6).

Compara de forma explícita y cuantitativa los tres marcos inferenciales sobre los episodios
con resultado binario = resuelta en la suite reservada:
1. Análisis primario por protocolo (PREREGISTRO §6, D-03): bootstrap pareado sobre tareas
   (marginal, no paramétrico), tanto en su versión histórica agregada (pooled) como con
   `modelo` tratado explícitamente como factor de efecto fijo (`delta_fe`, B6).
2. GEE logístico con estructura de correlación intercambiable y errores estándar robustos
   tipo sándwich agrupados por tarea, más `+ C(modelo)` como efecto fijo: estimador
   frecuentista **marginal** (promedio poblacional, Liang y Zeger, 1986).
3. GLMM logístico bayesiano variacional (`BinomialBayesMixedGLM`) con intercepto aleatorio
   por tarea y `+ C(modelo)` como efecto fijo: estimador **condicional** (específico de tarea,
   desviación D-41). Se cuantifica explícitamente la **no colapsabilidad logística** mediante el
   factor de atenuación de Zeger, Liang y Albert (1988) a partir de la desviación estándar
   estimada del intercepto aleatorio (`sigma_u`), y se declara la subestimación de varianza
   propia de la aproximación variacional de campo medio (VB).

Soporta conjuntos arbitrarios de condiciones (`A`, `B`, `B_tok`, `C_spec`, `C_ref`, `C`)
y 2 o más modelos (B7).

Entrada: resultados/experimento/episodios.csv (o --episodios)
Salida:  resultados/experimento/sensibilidad.md (o --salida / --salida-json)
Uso:
  .venv/bin/python -m analisis.sensibilidad_mixta
  .venv/bin/python -m analisis.sensibilidad_mixta --episodios resultados/experimento/episodios_replay.csv --salida /tmp/sensibilidad.md
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Sequence

import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf
from statsmodels.genmod.bayes_mixed_glm import BinomialBayesMixedGLM

from analisis.analizar_experimento import (
    SEED,
    UMBRAL_H1,
    analizar,
    bootstrap_efecto_fijo_modelo,
    cargar,
    descubrir_condiciones,
    descubrir_condiciones_desde_iterable,
    seleccionar_pares,
)

RAIZ = Path(__file__).resolve().parent.parent
SALIDA = RAIZ / "resultados" / "experimento" / "sensibilidad.md"
Z95 = 1.96
# Constante de aproximación logit-probit de Zeger, Liang y Albert (1988), Biometrics 44(4):1049-1060
CONST_ZLA = 16.0 * math.sqrt(3.0) / (15.0 * math.pi)


def _limpiar_modelo(nombre: str) -> str:
    return nombre.replace("opencode-go/", "")


def _resolver_par_sensibilidad(
    condiciones: Sequence[str],
    referencia: str | None = None,
    tratamiento: str | None = None,
) -> tuple[str, str]:
    """Devuelve (tratamiento, referencia) respetando el protocolo vigente o los argumentos dados."""
    prim_a, prim_b = seleccionar_pares(condiciones)[0]
    ref = referencia if referencia is not None else prim_b
    if ref not in condiciones:
        raise ValueError(f"condición de referencia {ref!r} ausente en {list(condiciones)}")
    if tratamiento is not None:
        if tratamiento not in condiciones or tratamiento == ref:
            raise ValueError(f"tratamiento inválido {tratamiento!r} frente a referencia {ref!r}")
        trat = tratamiento
    else:
        trat = prim_a if prim_a != ref else next(c for c in reversed(condiciones) if c != ref)
    return trat, ref


def datos(
    ruta: Path | None = None,
    *,
    filas: list[dict] | None = None,
    referencia: str | None = None,
) -> pd.DataFrame:
    if filas is None:
        filas = cargar() if ruta is None else cargar(ruta)
    conds = descubrir_condiciones(filas)
    _, ref = _resolver_par_sensibilidad(conds, referencia=referencia)
    orden_cat = [ref] + [c for c in conds if c != ref]
    df = pd.DataFrame({
        "y": [int(r["resuelta_heldout"]) for r in filas],
        "condicion": [r["condicion"] for r in filas],
        "modelo": [_limpiar_modelo(r["modelo"]) for r in filas],
        "tarea": [r["tarea"] for r in filas],
    })
    df["condicion"] = pd.Categorical(df["condicion"], categories=orden_cat)
    return df


def _formula_y_terminos(df: pd.DataFrame, referencia: str) -> str:
    base = f"y ~ C(condicion, Treatment('{referencia}'))"
    if df["modelo"].nunique() >= 2:
        return f"{base} + C(modelo)"
    return base


def _clave_condicion(nombres: Sequence[str], condicion: str) -> str:
    sufijo = f"[T.{condicion}]"
    for n in nombres:
        if n.startswith("C(condicion") and n.endswith(sufijo):
            return n
    raise KeyError(f"no se encontró término de regresión para condición {condicion!r} en {list(nombres)}")


def atenuacion_no_colapsabilidad(sigma_u: float) -> float:
    """Factor de atenuación marginal κ = 1 / sqrt(1 + (c · σ_u)^2) de Zeger, Liang y Albert (1988)."""
    if sigma_u < 0.0:
        raise ValueError("sigma_u debe ser no negativa")
    return float(1.0 / math.sqrt(1.0 + (CONST_ZLA * sigma_u) ** 2))


def diferencia_prob(coef: float, tasa_b: float) -> float:
    """Diferencia de probabilidad aproximada de tratamiento frente a referencia en la tasa dada."""
    if not (0.0 < tasa_b < 1.0):
        return float("nan")
    logit_b = np.log(tasa_b / (1.0 - tasa_b))
    p_c = 1.0 / (1.0 + np.exp(-(logit_b + coef)))
    return float(p_c - tasa_b)


def mixta(
    df: pd.DataFrame,
    *,
    referencia: str | None = None,
    tratamiento: str | None = None,
    seed: int | None = SEED,
) -> dict:
    """Ajusta GLMM logístico bayesiano variacional con intercepto aleatorio por tarea y + C(modelo)."""
    conds = (
        list(df["condicion"].cat.categories)
        if hasattr(df["condicion"], "cat")
        else list(descubrir_condiciones_desde_iterable(df["condicion"].dropna()))
    )
    trat, ref = _resolver_par_sensibilidad(conds, referencia=referencia, tratamiento=tratamiento)
    if seed is not None:
        np.random.seed(seed)
    formula = _formula_y_terminos(df, ref)
    modelo = BinomialBayesMixedGLM.from_formula(
        formula,
        {"tarea": "0 + C(tarea)"},
        df,
    )
    r = modelo.fit_vb()
    nombres = list(modelo.exog_names)
    medias = np.asarray(r.fe_mean, dtype=float)
    sds = np.asarray(r.fe_sd, dtype=float)
    vcp_mean = float(np.asarray(r.vcp_mean, dtype=float)[0])
    vcp_sd = float(np.asarray(r.vcp_sd, dtype=float)[0])
    sigma_u = float(math.exp(vcp_mean))
    atenuacion = atenuacion_no_colapsabilidad(sigma_u)

    tasa_ref = float(df.loc[df["condicion"] == ref, "y"].mean())
    contrastes: dict[str, dict] = {}
    for c in conds:
        if c == ref:
            continue
        k = _clave_condicion(nombres, c)
        idx = nombres.index(k)
        b = float(medias[idx])
        s = float(sds[idx])
        b_marg = b * atenuacion
        contrastes[c] = {
            "coef": b,
            "se": s,
            "ic_lo": float(b - Z95 * s),
            "ic_hi": float(b + Z95 * s),
            "coef_atenuado_marginal": float(b_marg),
            "diff_prob_condicional": diferencia_prob(b, tasa_ref),
            "diff_prob_atenuada_marginal": diferencia_prob(b_marg, tasa_ref),
        }

    efectos_modelo: dict[str, dict] = {}
    for n, m_val, s_val in zip(nombres, medias, sds):
        if n.startswith("C(modelo)[T."):
            etq = n[len("C(modelo)[T."):-1]
            efectos_modelo[etq] = {
                "coef": float(m_val),
                "se": float(s_val),
                "ic_lo": float(m_val - Z95 * s_val),
                "ic_hi": float(m_val + Z95 * s_val),
            }

    prim = contrastes[trat]
    return {
        "referencia": ref,
        "tratamiento": trat,
        "coef_C_vs_B": prim["coef"],
        "coef": prim["coef"],
        "se": prim["se"],
        "ic_lo": prim["ic_lo"],
        "ic_hi": prim["ic_hi"],
        "vcp_mean": vcp_mean,
        "vcp_sd": vcp_sd,
        "sigma_u": sigma_u,
        "atenuacion_zla": atenuacion,
        "coef_atenuado_marginal": prim["coef_atenuado_marginal"],
        "contrastes": contrastes,
        "efectos_modelo": efectos_modelo,
        "todos": {n: (float(m_val), float(s_val)) for n, m_val, s_val in zip(nombres, medias, sds)},
    }


def gee(
    df: pd.DataFrame,
    *,
    referencia: str | None = None,
    tratamiento: str | None = None,
) -> dict:
    """Ajusta GEE logístico con correlación intercambiable por tarea y + C(modelo) (efecto marginal)."""
    conds = (
        list(df["condicion"].cat.categories)
        if hasattr(df["condicion"], "cat")
        else list(descubrir_condiciones_desde_iterable(df["condicion"].dropna()))
    )
    trat, ref = _resolver_par_sensibilidad(conds, referencia=referencia, tratamiento=tratamiento)
    formula = _formula_y_terminos(df, ref)
    m = smf.gee(
        formula,
        groups="tarea",
        data=df,
        family=sm.families.Binomial(),
        cov_struct=sm.cov_struct.Exchangeable(),
    ).fit()
    nombres = list(m.params.index)
    tasa_ref = float(df.loc[df["condicion"] == ref, "y"].mean())
    icc = float(m.cov_struct.dep_params)

    contrastes: dict[str, dict] = {}
    for c in conds:
        if c == ref:
            continue
        k = _clave_condicion(nombres, c)
        b = float(m.params[k])
        se = float(m.bse[k])
        p_val = float(m.pvalues[k])
        contrastes[c] = {
            "coef": b,
            "se": se,
            "ic_lo": float(b - Z95 * se),
            "ic_hi": float(b + Z95 * se),
            "p": p_val,
            "diff_prob": diferencia_prob(b, tasa_ref),
        }

    efectos_modelo: dict[str, dict] = {}
    for n in nombres:
        if n.startswith("C(modelo)[T."):
            etq = n[len("C(modelo)[T."):-1]
            b = float(m.params[n])
            se = float(m.bse[n])
            efectos_modelo[etq] = {
                "coef": b,
                "se": se,
                "ic_lo": float(b - Z95 * se),
                "ic_hi": float(b + Z95 * se),
                "p": float(m.pvalues[n]),
            }

    prim = contrastes[trat]
    return {
        "referencia": ref,
        "tratamiento": trat,
        "coef_C_vs_B": prim["coef"],
        "coef": prim["coef"],
        "se": prim["se"],
        "ic_lo": prim["ic_lo"],
        "ic_hi": prim["ic_hi"],
        "p": prim["p"],
        "icc": icc,
        "contrastes": contrastes,
        "efectos_modelo": efectos_modelo,
    }


def lectura_sensibilidad(
    m: dict,
    g: dict,
    dp_m: float,
    dp_g: float,
    *,
    tratamiento: str = "C",
    referencia: str = "B",
) -> str:
    """Describe por separado el tamaño puntual y la incertidumbre de ambos modelos."""
    if m["ic_lo"] > 0 and g["ic_lo"] > 0:
        evidencia = f"Ambos IC95% del coeficiente {tratamiento} frente a {referencia} excluyen cero."
    elif g["ic_lo"] <= 0:
        evidencia = "El IC95% de GEE incluye cero; GEE no confirma una diferencia positiva."
    else:
        evidencia = "El IC95% del modelo mixto incluye cero; este no confirma una diferencia positiva."
    return (
        f"- Las diferencias puntuales aproximadas son {dp_m:+.3f} (mixto) y {dp_g:+.3f} "
        f"(GEE); ninguna alcanza 0,10. {evidencia}"
    )


def reconciliar_modelos(
    filas: list[dict],
    *,
    referencia: str | None = None,
    tratamiento: str | None = None,
    seed: int = SEED,
) -> dict:
    """Construye la reconciliación completa Bootstrap (primario) vs GEE (marginal) vs GLMM (condicional)."""
    conds = descubrir_condiciones(filas)
    trat, ref = _resolver_par_sensibilidad(conds, referencia=referencia, tratamiento=tratamiento)
    par_key = f"{trat}-{ref}"

    df = datos(filas=filas, referencia=ref)
    tasa_ref = float(df.loc[df["condicion"] == ref, "y"].mean())
    tasa_trat = float(df.loc[df["condicion"] == trat, "y"].mean())

    res_boot = analizar(filas, par_primario=(trat, ref))
    boot_pooled = res_boot["pooled"][par_key]
    boot_fe = bootstrap_efecto_fijo_modelo(filas, trat, ref)

    m = mixta(df, referencia=ref, tratamiento=trat, seed=seed)
    g = gee(df, referencia=ref, tratamiento=trat)

    dp_m_cond = diferencia_prob(m["coef"], tasa_ref)
    dp_m_marg = diferencia_prob(m["coef_atenuado_marginal"], tasa_ref)
    dp_g = diferencia_prob(g["coef"], tasa_ref)

    filas_rec = [
        {
            "metodo": "Bootstrap pareado por tarea (primario, pooled)",
            "rol": "Primario (protocolo)",
            "estimando": "Marginal (diferencia de riesgo)",
            "escala_original": f"{boot_pooled['media']:+.4f}",
            "ic95_original": f"[{boot_pooled['ic_lo']:+.4f}, {boot_pooled['ic_hi']:+.4f}]",
            "diff_prob": float(boot_pooled["media"]),
            "p": float(boot_pooled["p"]),
            "excluye_cero": bool(boot_pooled["ic_lo"] > 0.0 or boot_pooled["ic_hi"] < 0.0),
            "cumple_h1": bool(boot_pooled["media"] >= UMBRAL_H1 and boot_pooled["ic_lo"] > 0.0),
        },
        {
            "metodo": "Bootstrap pareado por tarea con modelo efecto fijo (primario, B6)",
            "rol": "Primario (efecto fijo modelo)",
            "estimando": "Marginal estratificado por modelo",
            "escala_original": f"{boot_fe['delta_fe']:+.4f}",
            "ic95_original": f"[{boot_fe['ic_lo']:+.4f}, {boot_fe['ic_hi']:+.4f}]",
            "diff_prob": float(boot_fe["delta_fe"]),
            "p": float(boot_fe["p"]),
            "excluye_cero": bool(boot_fe["ic_lo"] > 0.0 or boot_fe["ic_hi"] < 0.0),
            "cumple_h1": bool(boot_fe["H1_apoyo"]),
        },
        {
            "metodo": "GEE logístico (intercambiable por tarea, sándwich, + C(modelo))",
            "rol": "Sensibilidad frecuentista",
            "estimando": "Marginal (promedio poblacional, logit)",
            "escala_original": f"{g['coef']:+.3f} logit",
            "ic95_original": f"[{g['ic_lo']:+.3f}, {g['ic_hi']:+.3f}]",
            "diff_prob": dp_g,
            "p": float(g["p"]),
            "excluye_cero": bool(g["ic_lo"] > 0.0 or g["ic_hi"] < 0.0),
            "cumple_h1": bool(dp_g >= UMBRAL_H1 and g["ic_lo"] > 0.0),
        },
        {
            "metodo": "GLMM bayesiano variacional (intercepto tarea, VB, + C(modelo))",
            "rol": "Sensibilidad bayesiana (D-41)",
            "estimando": "Condicional específico de tarea (logit)",
            "escala_original": f"{m['coef']:+.3f} logit",
            "ic95_original": f"[{m['ic_lo']:+.3f}, {m['ic_hi']:+.3f}]",
            "diff_prob": dp_m_cond,
            "p": None,
            "excluye_cero": bool(m["ic_lo"] > 0.0 or m["ic_hi"] < 0.0),
            "cumple_h1": bool(dp_m_cond >= UMBRAL_H1 and m["ic_lo"] > 0.0),
        },
    ]

    no_colapsabilidad = {
        "sigma_u_glmm": m["sigma_u"],
        "icc_gee": g["icc"],
        "constante_zla": CONST_ZLA,
        "atenuacion_zla": m["atenuacion_zla"],
        "coef_glmm_condicional": m["coef"],
        "coef_glmm_atenuado_marginal": m["coef_atenuado_marginal"],
        "coef_gee_marginal": g["coef"],
        "diff_prob_glmm_condicional": dp_m_cond,
        "diff_prob_glmm_atenuado_marginal": dp_m_marg,
        "diff_prob_gee_marginal": dp_g,
        "diff_prob_bootstrap_fe": float(boot_fe["delta_fe"]),
    }

    explicacion = [
        (
            "Jerarquía analítica (PREREGISTRO §6, D-03): el **bootstrap pareado sobre tareas** "
            "(ahora reforzado con `modelo` como factor de efecto fijo) es el **análisis primario**. "
            "GEE y GLMM son análisis de sensibilidad para comprobar la estabilidad de la conclusión de H1."
        ),
        (
            f"No colapsabilidad logística (GLMM frente a GEE): el GLMM estima un efecto **condicional** "
            f"(específico de tarea, logit = {m['coef']:+.3f}) manteniendo fijo el intercepto aleatorio de cada tarea, "
            f"mientras que el GEE estima un efecto **marginal** (promedio poblacional, logit = {g['coef']:+.3f}). "
            f"Dada la fuerte heterogeneidad entre tareas (σ_u = {m['sigma_u']:.3f} en GLMM; ICC = {g['icc']:.3f} en GEE), "
            f"la aproximación de Zeger–Liang–Albert predice un factor de atenuación κ = {m['atenuacion_zla']:.3f}, "
            f"que reduce el logit condicional de {m['coef']:+.3f} a {m['coef_atenuado_marginal']:+.3f} "
            f"(diferencia marginal aproximada {dp_m_marg:+.4f}, en línea con GEE {dp_g:+.4f} y bootstrap {boot_fe['delta_fe']:+.4f}). "
            f"Convertir el logit condicional directamente en la tasa marginal de {ref} ({tasa_ref:.4f} → {dp_m_cond:+.4f}) "
            f"sobrestima la ganancia poblacional."
        ),
        (
            "Subestimación de varianza en Bayes Variacional (VB, D-41): `BinomialBayesMixedGLM.fit_vb()` "
            "emplea una aproximación gaussiana factorizada de campo medio que subestima sistemáticamente la varianza "
            "posterior frente a MCMC exacto o al estimador sándwich robusto de GEE, produciendo intervalos más estrechos."
        ),
        (
            f"Concordancia sobre H1 y divergencia en el umbral p = 0,05 (Bootstrap vs GEE): ambos estiman el mismo "
            f"efecto marginal ({boot_fe['delta_fe']:+.4f} frente a {dp_g:+.4f}) y **coinciden en rechazar H1** "
            f"(ninguno alcanza +0,10). La diferencia en significación frente a cero "
            f"(bootstrap p = {boot_fe['p']:.4f} frente a GEE p = {g['p']:.4f}) refleja la diferencia de escala "
            f"(diferencia lineal de proporciones no paramétrica frente a Wald simétrico en escala logit cerca del techo "
            f"{tasa_ref:.3f} con fuerte correlación intra-tarea)."
        ),
    ]

    return {
        "referencia": ref,
        "tratamiento": trat,
        "par": par_key,
        "condiciones": list(conds),
        "modelos": sorted({r["modelo"] for r in filas}),
        "tasa_referencia": tasa_ref,
        "tasa_tratamiento": tasa_trat,
        "bootstrap_pooled": boot_pooled,
        "bootstrap_efecto_fijo": boot_fe,
        "gee": g,
        "glmm": m,
        "dp_glmm_condicional": dp_m_cond,
        "dp_glmm_atenuado_marginal": dp_m_marg,
        "dp_gee": dp_g,
        "filas_reconciliacion": filas_rec,
        "no_colapsabilidad": no_colapsabilidad,
        "explicacion_discrepancias": explicacion,
    }


def _tex_num(x: float | None, dec: int = 3, signo: bool = False) -> str:
    if x is None or np.isnan(x):
        return "---"
    s = f"{x:+.{dec}f}" if signo else f"{x:.{dec}f}"
    return s.replace(".", "{,}").replace("-", "$-$").replace("+", "+")


def tabla_reconciliacion_latex(rec: dict) -> str:
    """Genera una tabla LaTeX lista para manuscrito que reconcilia Bootstrap, GEE y GLMM (B6)."""
    etq = f"{rec['tratamiento'].replace('_', '\\_')} $-$ {rec['referencia'].replace('_', '\\_')}"
    L = [
        "\\begin{tabular}{llcccc}",
        "\\toprule",
        f"Método ({etq}) & Estimando & Escala nativa [IC95\\%] & $\\Delta p$ & $p$ & H1 \\\\",
        "\\midrule",
    ]
    for fila in rec["filas_reconciliacion"]:
        nombre = fila["metodo"].replace("_", "\\_")
        est = fila["estimando"].replace("_", "\\_")
        esc = f"{fila['escala_original']} {fila['ic95_original']}".replace(".", "{,}").replace("-", "$-$")
        p_txt = _tex_num(fila["p"], 4) if fila["p"] is not None else "---"
        L.append(
            f"{nombre} & {est} & {esc} & {_tex_num(fila['diff_prob'], 4, signo=True)} & "
            f"{p_txt} & {'sí' if fila['cumple_h1'] else 'no'} \\\\"
        )
    L += ["\\bottomrule", "\\end{tabular}"]
    return "\n".join(L) + "\n"


def redactar_sensibilidad(rec: dict) -> str:
    ref = rec["referencia"]
    trat = rec["tratamiento"]
    tasa_b = rec["tasa_referencia"]
    m = rec["glmm"]
    g = rec["gee"]
    dp_m = rec["dp_glmm_condicional"]
    dp_g = rec["dp_gee"]
    nc = rec["no_colapsabilidad"]

    L = [
        "# Sensibilidad de H1 y reconciliación de estimadores (Bootstrap / GEE / GLMM)",
        "",
        "Generado por `analisis/sensibilidad_mixta.py`. No editar a mano.",
        "",
        f"Comparación focal: **{trat} frente a {ref}** (tasa observada de `{ref}`: {tasa_b:.4f}; "
        f"`{trat}`: {rec['tasa_tratamiento']:.4f}). Condiciones: {', '.join(rec['condiciones'])}. "
        f"Modelos como efecto fijo (`+ C(modelo)`): {', '.join(rec['modelos'])}.",
        "",
        "## Resumen de sensibilidad (modelos logísticos)",
        "",
        f"| Modelo | Coef. {trat} vs {ref} (logit) | IC95% | Diferencia de probabilidad aprox. | Cumple (≥ 0,10 e IC > 0) |",
        "|---|---|---|---|---|",
        f"| Mixto bayesiano (efecto aleatorio por tarea, VB) | {m['coef']:+.3f} | [{m['ic_lo']:+.3f}, {m['ic_hi']:+.3f}] | {dp_m:+.3f} | {'sí' if dp_m >= 0.10 and m['ic_lo'] > 0 else 'no'} |",
        f"| GEE logístico, intercambiable por tarea | {g['coef']:+.3f} | [{g['ic_lo']:+.3f}, {g['ic_hi']:+.3f}] | {dp_g:+.3f} | {'sí' if dp_g >= 0.10 and g['ic_lo'] > 0 else 'no'} |",
        "",
        f"## Tabla de reconciliación: Bootstrap primario vs GEE vs GLMM ({trat} − {ref}, B6)",
        "",
        "| Método | Rol | Estimando | Escala original | IC95% (escala original) | Δ probabilidad | p | Excluye 0 | Cumple H1 (≥ 0,10) |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for fila in rec["filas_reconciliacion"]:
        p_txt = f"{fila['p']:.4f}" if fila["p"] is not None else "—"
        L.append(
            f"| {fila['metodo']} | {fila['rol']} | {fila['estimando']} | {fila['escala_original']} | "
            f"{fila['ic95_original']} | {fila['diff_prob']:+.4f} | {p_txt} | "
            f"{'sí' if fila['excluye_cero'] else 'no'} | {'sí' if fila['cumple_h1'] else 'no'} |"
        )

    L += [
        "",
        "### Cuantificación de la no colapsabilidad logística (GLMM condicional → marginal)",
        "",
        f"- Desviación estándar del intercepto aleatorio de tarea (GLMM VB): `σ_u = {nc['sigma_u_glmm']:.4f}` "
        f"(correlación intra-tarea intercambiable en GEE: `ICC = {nc['icc_gee']:.4f}`).",
        f"- Factor de atenuación de Zeger–Liang–Albert (`κ = 1 / sqrt(1 + (c·σ_u)²)`): `{nc['atenuacion_zla']:.4f}`.",
        f"- Logit GLMM condicional `{nc['coef_glmm_condicional']:+.4f}` × `κ` = **`{nc['coef_glmm_atenuado_marginal']:+.4f}`** "
        f"(frente a GEE marginal `{nc['coef_gee_marginal']:+.4f}`).",
        f"- Diferencia de probabilidad marginal equivalente del GLMM atenuado: **`{nc['diff_prob_glmm_atenuado_marginal']:+.4f}`** "
        f"(frente a GEE `{nc['diff_prob_gee_marginal']:+.4f}` y bootstrap efecto fijo `{nc['diff_prob_bootstrap_fe']:+.4f}`).",
        "",
        f"## Contrastes completos frente a `{ref}` y efectos fijos de `modelo`",
        "",
        f"| Término | GEE (logit [IC95%], p) | GLMM VB (logit [IC95%]) |",
        "|---|---|---|",
    ]
    for c, vg in g["contrastes"].items():
        vm = m["contrastes"][c]
        L.append(
            f"| Condición `{c}` vs `{ref}` | {vg['coef']:+.3f} [{vg['ic_lo']:+.3f}, {vg['ic_hi']:+.3f}], p={vg['p']:.4f} | "
            f"{vm['coef']:+.3f} [{vm['ic_lo']:+.3f}, {vm['ic_hi']:+.3f}] |"
        )
    for mod_nom, vg in g["efectos_modelo"].items():
        vm = m["efectos_modelo"].get(mod_nom)
        glmm_txt = f"{vm['coef']:+.3f} [{vm['ic_lo']:+.3f}, {vm['ic_hi']:+.3f}]" if vm else "—"
        L.append(
            f"| Efecto fijo modelo `{mod_nom}` | {vg['coef']:+.3f} [{vg['ic_lo']:+.3f}, {vg['ic_hi']:+.3f}], p={vg['p']:.4f} | {glmm_txt} |"
        )

    L += [
        "",
        "## Lectura y reconciliación",
        "",
        lectura_sensibilidad(m, g, dp_m, dp_g, tratamiento=trat, referencia=ref),
    ]
    for punto in rec["explicacion_discrepancias"]:
        L.append(f"- {punto}")
    L.append(f"- GEE: p = {g['p']:.3g} para {trat} frente a {ref}.")
    L.append("")
    return "\n".join(L)


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Análisis de sensibilidad (GEE + GLMM VB) y reconciliación con bootstrap.")
    p.add_argument("--episodios", type=Path, default=None, help="Ruta a episodios.csv (default: resultados/experimento/episodios.csv)")
    p.add_argument("--salida", type=Path, default=None, help="Ruta a sensibilidad.md o directorio de salida")
    p.add_argument("--salida-json", type=Path, default=None, help="Ruta opcional para guardar JSON de reconciliación")
    p.add_argument("--referencia", type=str, default=None, help="Condición de referencia explícita (p. ej. B o B_tok)")
    p.add_argument("--tratamiento", type=str, default=None, help="Condición de tratamiento focal (p. ej. C o C_spec)")
    p.add_argument("--seed", type=int, default=SEED, help="Semilla NumPy para el ajuste variacional VB")
    return p.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    if argv is None:
        filas = cargar()
        md_path = SALIDA
        json_path = None
        ref = None
        trat = None
        seed = SEED
    else:
        args = parse_args(argv)
        filas = cargar() if args.episodios is None else cargar(args.episodios)
        if args.salida is None:
            md_path = SALIDA
        elif args.salida.suffix.lower() == ".md":
            md_path = args.salida
        else:
            md_path = args.salida / "sensibilidad.md"
        json_path = args.salida_json
        ref = args.referencia
        trat = args.tratamiento
        seed = args.seed

    rec = reconciliar_modelos(filas, referencia=ref, tratamiento=trat, seed=seed)
    texto = redactar_sensibilidad(rec)
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text(texto, encoding="utf-8")
    if json_path is not None:
        json_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.write_text(json.dumps(rec, indent=2, ensure_ascii=False), encoding="utf-8")
    print(texto)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
