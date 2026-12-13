#!/usr/bin/env python3
"""Figuras y tablas del artículo, generadas desde los datos del experimento.

Entradas: resultados/experimento/episodios.csv, llamadas.jsonl, analisis/resultados_experimento.json,
          analisis/resultados_h3.json
Salidas:  paper/figuras/*.pdf  (tasas, diferencias, categorías, tokens)
          paper/tablas/*.tex   (H1, pass@k, costo, H3)

Soporta listas arbitrarias de condiciones (`A`, `B`, `B_tok`, `C_spec`, `C_ref`, `C`) y
2, 3 o más modelos (B3, B4, B7), manteniendo compatibilidad exacta con los datos históricos.

Las cifras se calculan con las mismas funciones que analisis/analizar_experimento.py.
Uso: .venv/bin/python -m analisis.figuras   (después de analizar_experimento y h3_mutantes)

Para otra ronda o suite: `--episodios`, `--llamadas`, `--analisis-json`, `--h3-json`,
`--fig-dir`, `--tab-dir` y `--prefijo` (por defecto se reproduce la Ronda 1).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from analisis.analizar_experimento import (  # noqa: E402
    CONDICIONES,
    ENTRADA,
    LLAMADAS,
    N_BOOT,
    SALIDA_H3,
    SALIDA_JSON,
    cargar,
    cargar_llamadas,
    descubrir_condiciones,
    descubrir_condiciones_desde_iterable,
    h3_datos,
)

RAIZ = Path(__file__).resolve().parent.parent
FIG = RAIZ / "paper" / "figuras"
TAB = RAIZ / "paper" / "tablas"
PREFIJO = ""
SEED_FIG = 20261123
UMBRAL = 0.10
# Escala de color de la figura por categorías. Se ancla en 0 para no exagerar
# diferencias visuales: con vmin=0.5 el contraste entre 0,70 y 0,97 se veía como
# una brecha enorme. Los valores exactos van anotados en cada celda.
CAT_VMIN = 0.0
CAT_VMAX = 1.0

PALETA_MODELOS = (
    "#4C72B0",
    "#DD8452",
    "#55A868",
    "#C44E52",
    "#8172B3",
    "#937860",
)

ETIQUETA_CONDICION = {
    "A": "A\nuna pasada",
    "B": "B\ncomprobación\nde ejecución",
    "B_tok": "B_tok\nautocrítica\nciega",
    "C_spec": "C_spec\nverificación\nespecificación",
    "C_ref": "C_ref\nverificación\nreferencia",
    "C": "C\nverificación",
}

ETIQUETA_CATEGORIA = {
    "qaoa": "QAOA-ZZ (variante)",
    "algoritmos_avanzados": "algoritmos avanzados",
    "circuitos_dinamicos": "circuitos dinámicos",
    "primitivas_v2": "primitivas V2",
    "sintesis_transpilacion": "síntesis y transpilación",
}

plt.rcParams.update({"font.size": 8, "axes.spines.top": False, "axes.spines.right": False,
                     "pdf.fonttype": 42, "figure.dpi": 150})


def _fig(nombre: str) -> Path:
    return FIG / f"{PREFIJO}{nombre}"


def _tab(nombre: str) -> Path:
    return TAB / f"{PREFIJO}{nombre}"


def tex(x: float, dec: int = 3, signo: bool = False) -> str:
    """Número para LaTeX: el signo menos en modo matemático."""
    s = f"{x:+.{dec}f}" if signo else f"{x:.{dec}f}"
    s = s.replace(".", "{,}").replace("-", "$-$").replace("+", "+")
    return s


def _tex_etiqueta(texto: str) -> str:
    return texto.replace("_", "\\_")


def h3_agregaciones(h3: dict) -> dict:
    """Separa las dos agregaciones posibles de la puntuación de mutación de H3.

    macro  = media no ponderada de las tasas por tarea (lo que reporta
             resultados_h3.json en "puntuacion_C").
    pooled = mutantes detectados / mutantes evaluados sobre el total.

    Los dos valores NO coinciden y el artículo cita solo el macro. Esta función
    existe para que la diferencia quede explícita y verificable.
    """
    filas = [f for f in h3.get("por_tarea", []) if f.get("no_equivalentes", 0) > 0]
    detectados = sum(f["detectados_C"] for f in h3.get("por_tarea", []))
    evaluados = sum(f["no_equivalentes"] for f in h3.get("por_tarea", []))
    macro = (
        sum(f["detectados_C"] / f["no_equivalentes"] for f in filas) / len(filas)
        if filas
        else float("nan")
    )
    pooled = detectados / evaluados if evaluados else float("nan")
    totales = h3.get("totales", {})
    return {
        "macro": macro,
        "pooled": pooled,
        "detectados": detectados,
        "no_equivalentes": evaluados,
        "n_tareas": len(filas),
        "reportado": h3.get("puntuacion_C"),
        "mutantes": totales.get("mutantes"),
        "equivalentes": totales.get("equivalentes"),
        "indeterminados": totales.get("indeterminados"),
    }


def tasas_por_tarea(filas: list[dict], modelo: str | None, condicion: str) -> np.ndarray:
    tareas = sorted({r["tarea"] for r in filas})
    out = []
    for t in tareas:
        s = [r for r in filas if r["tarea"] == t and r["condicion"] == condicion
             and (modelo is None or r["modelo"] == modelo)]
        if s:
            out.append(np.mean([int(r["resuelta_heldout"]) for r in s]))
    return np.array(out, dtype=float)


def ic_media(x: np.ndarray, rng: np.random.Generator) -> tuple[float, float, float]:
    idx = rng.integers(0, len(x), size=(N_BOOT, len(x)))
    boot = x[idx].mean(axis=1)
    return float(x.mean()), float(np.quantile(boot, 0.025)), float(np.quantile(boot, 0.975))


def figura_tasas(
    filas: list[dict],
    rng: np.random.Generator,
    condiciones: Sequence[str] | None = None,
) -> tuple[float, float]:
    conds = tuple(condiciones) if condiciones is not None else descubrir_condiciones(filas)
    modelos = sorted({r["modelo"] for r in filas})
    etiquetas = {m: m.replace("opencode-go/", "") for m in modelos}
    ancho_fig = 3.5 if len(conds) <= 3 else 3.5 + 0.65 * (len(conds) - 3)
    fig, ax = plt.subplots(figsize=(ancho_fig, 2.4))
    n_mod = max(1, len(modelos))
    ancho = 0.35 if n_mod <= 2 else min(0.35, 0.80 / n_mod)
    x = np.arange(len(conds))
    for i, m in enumerate(modelos):
        medias, errs_lo, errs_hi = [], [], []
        for c in conds:
            mu, lo, hi = ic_media(tasas_por_tarea(filas, m, c), rng)
            medias.append(mu)
            errs_lo.append(mu - lo)
            errs_hi.append(hi - mu)
        desplazamiento = (i - (n_mod - 1) / 2.0) * ancho
        color = PALETA_MODELOS[i % len(PALETA_MODELOS)]
        ax.bar(x + desplazamiento, medias, ancho, yerr=[errs_lo, errs_hi], capsize=2,
               label=etiquetas[m], color=color, alpha=0.9)
    ax.set_xticks(x, [ETIQUETA_CONDICION.get(c, c) for c in conds], fontsize=7)
    ax.set_ylim(0.0, 1.03)
    ax.set_ylabel("pass@1 (held-out)")
    ax.legend(
        frameon=False,
        fontsize=7,
        loc="upper center",
        bbox_to_anchor=(0.5, -0.32),
        ncol=min(n_mod, 3),
    )
    ax.set_title("Resolución por condición y modelo (IC95%)", fontsize=8)
    fig.tight_layout()
    fig.savefig(_fig("tasas.pdf"), bbox_inches="tight")
    limites = ax.get_ylim()
    plt.close(fig)
    return limites


def figura_diferencias(res: dict) -> None:
    par_prim = res.get("par_primario", "C-B")
    pares_sec = res.get("pares_secundarios", ["C-A", "B-A"])
    prim_lbl = par_prim.replace("-", " − ")
    filas = []
    p = res["pooled"]
    filas.append((f"{prim_lbl} (primaria)", p[par_prim]))
    for par in pares_sec:
        if par in p:
            filas.append((par.replace("-", " − "), p[par]))
    for m, r in res["modelos"].items():
        if par_prim in r:
            filas.append((f"{prim_lbl}, {m.replace('opencode-go/', '')}", r[par_prim]))
    alto_fig = max(2.4, 0.36 * len(filas) + 0.7)
    fig, ax = plt.subplots(figsize=(3.8, alto_fig))
    y = np.arange(len(filas))[::-1]
    for yi, (_, v) in zip(y, filas):
        ax.plot([v["ic_lo"], v["ic_hi"]], [yi, yi], color="black", lw=1)
        ax.plot(v["media"], yi, "o", color="#4C72B0")
    ax.axvline(0, color="grey", lw=0.8)
    ax.axvline(UMBRAL, color="#C44E52", lw=0.8, ls="--")
    ax.text(UMBRAL, -0.9, "umbral 10 pp", color="#C44E52", fontsize=6, ha="right", va="bottom")
    ax.set_ylim(-1.0, len(filas) - 0.5)
    ax.set_yticks(y, [f[0] for f in filas], fontsize=7)
    ax.set_xlabel("Diferencia de pass@1")
    ax.set_title("Diferencias pareadas por tarea (IC95%)", fontsize=8)
    fig.tight_layout()
    fig.savefig(_fig("diferencias.pdf"))
    plt.close(fig)


def figura_categorias(
    filas: list[dict],
    salida: Path | None = None,
    condiciones: Sequence[str] | None = None,
) -> dict:
    """Figura exploratoria por categoría con escala de color anclada en 0.

    Devuelve la matriz usada y los límites de la escala para que las pruebas
    puedan comprobar que no se trunca el eje ni se tocan los datos.
    """
    conds = list(condiciones) if condiciones is not None else list(descubrir_condiciones(filas))
    categorias = sorted({r["categoria"] for r in filas})
    M = np.zeros((len(categorias), len(conds)))
    for i, cat in enumerate(categorias):
        for j, c in enumerate(conds):
            s = [r for r in filas if r["categoria"] == cat and r["condicion"] == c]
            M[i, j] = np.mean([int(r["resuelta_heldout"]) for r in s]) if s else float("nan")
    ancho_fig = 3.5 if len(conds) <= 3 else 3.5 + 0.55 * (len(conds) - 3)
    alto_fig = max(3.3, 0.30 * len(categorias) + 0.5)
    fig, ax = plt.subplots(figsize=(ancho_fig, alto_fig))
    im = ax.imshow(M, cmap="Blues", vmin=CAT_VMIN, vmax=CAT_VMAX, aspect="auto")
    for i in range(len(categorias)):
        for j in range(len(conds)):
            val = M[i, j]
            if np.isnan(val):
                continue
            ax.text(j, i, f"{val:.2f}".replace(".", ","), ha="center", va="center", fontsize=6,
                    color="white" if val > 0.6 else "black")
    ax.set_xticks(range(len(conds)), conds, fontsize=7)
    ax.set_yticks(range(len(categorias)),
                  [ETIQUETA_CATEGORIA.get(c, c.replace("_", "-")) for c in categorias], fontsize=6)
    ax.set_title("Exploratorio: tasa por categoría (todos los modelos)", fontsize=8)
    cbar = fig.colorbar(im, ax=ax, fraction=0.04, ticks=[0.0, 0.25, 0.5, 0.75, 1.0])
    cbar.ax.set_yticklabels(["0,00", "0,25", "0,50", "0,75", "1,00"], fontsize=6)
    fig.text(0.02, 0.01, "Escala de color 0–1 (sin truncar); valor exacto anotado en cada celda.",
             fontsize=5, ha="left", va="bottom")
    fig.tight_layout()
    destino = salida if salida is not None else _fig("categorias.pdf")
    fig.savefig(destino)
    plt.close(fig)
    return {
        "categorias": categorias,
        "condiciones": conds,
        "matriz": M,
        "vmin": CAT_VMIN,
        "vmax": CAT_VMAX,
        "salida": str(destino),
    }


def figura_tokens(
    llamadas: dict[tuple, dict],
    condiciones: Sequence[str] | None = None,
) -> None:
    if condiciones is not None:
        conds = tuple(condiciones)
    else:
        conds = descubrir_condiciones_desde_iterable(k[1] for k in llamadas) or CONDICIONES
    datos = []
    for c in conds:
        tot = [v["entrada"] + v["salida"] + v["razonamiento"] for k, v in llamadas.items() if k[1] == c]
        datos.append(tot)
    ancho_fig = 3.5 if len(conds) <= 3 else 3.5 + 0.5 * (len(conds) - 3)
    fig, ax = plt.subplots(figsize=(ancho_fig, 2.2))
    ax.boxplot(datos, tick_labels=list(conds), showfliers=True, flierprops={"markersize": 2})
    ax.set_ylabel("Tokens por episodio")
    ax.set_title("Tokens por episodio (todas las llamadas, todos los modelos)", fontsize=8)
    fig.tight_layout()
    fig.savefig(_fig("tokens.pdf"))
    plt.close(fig)


def tabla_h1(res: dict) -> None:
    par_prim = res.get("par_primario", "C-B")
    pares_sec = res.get("pares_secundarios", ["C-A", "B-A"])
    p = res["pooled"]
    a_p, b_p = par_prim.split("-", 1)
    L = ["\\begin{tabular}{lccc}", "\\toprule",
         "Comparación & Diferencia & IC95\\% & p (Holm) \\\\", "\\midrule"]
    L.append(
        f"{_tex_etiqueta(a_p)} $-$ {_tex_etiqueta(b_p)} (primaria) & {tex(p[par_prim]['media'], 4, signo=True)} & "
        f"[{tex(p[par_prim]['ic_lo'], 4, signo=True)}; {tex(p[par_prim]['ic_hi'], 4, signo=True)}] & --- \\\\"
    )
    for k in pares_sec:
        if k not in p:
            continue
        a, b = k.split("-", 1)
        p_h = p[k].get("p_holm", p[k]["p"])
        L.append(
            f"{_tex_etiqueta(a)} $-$ {_tex_etiqueta(b)} & {tex(p[k]['media'], 4, signo=True)} & "
            f"[{tex(p[k]['ic_lo'], 4, signo=True)}; {tex(p[k]['ic_hi'], 4, signo=True)}] & "
            f"{tex(p_h, 3)} \\\\"
        )
    L += ["\\bottomrule", "\\end{tabular}"]
    (_tab("h1.tex")).write_text("\n".join(L) + "\n", encoding="utf-8")


def tabla_pass(comp: dict, condiciones: Sequence[str] | None = None) -> None:
    modelos = sorted({k.split("|")[0] for k in comp["pass_k"]})
    if condiciones is not None:
        conds = tuple(condiciones)
    elif "condiciones" in comp:
        conds = tuple(comp["condiciones"])
    else:
        conds = descubrir_condiciones_desde_iterable(k.split("|")[1] for k in comp["pass_k"]) or CONDICIONES
    L = ["\\begin{tabular}{llccc}", "\\toprule",
         "Modelo & Cond. & pass@1 & pass@2 & pass@4 \\\\", "\\midrule"]
    for m in modelos:
        nombre = _tex_etiqueta(m.replace("opencode-go/", ""))
        for c in conds:
            celdas = [
                tex(comp["pass_k"][f"{m}|{c}|{k}"]["media"])
                if f"{m}|{c}|{k}" in comp["pass_k"]
                else "---"
                for k in (1, 2, 4)
            ]
            L.append(f"{nombre} & {_tex_etiqueta(c)} & " + " & ".join(celdas) + " \\\\")
        if m != modelos[-1]:
            L.append("\\midrule")
    L += ["\\bottomrule", "\\end{tabular}"]
    (_tab("pass.tex")).write_text("\n".join(L) + "\n", encoding="utf-8")


def tabla_costo(comp: dict, condiciones: Sequence[str] | None = None) -> None:
    if condiciones is not None:
        conds = tuple(condiciones)
    elif "condiciones" in comp:
        conds = tuple(comp["condiciones"])
    else:
        conds = descubrir_condiciones_desde_iterable(comp["costo"].keys()) or CONDICIONES
    L = ["\\begin{tabular}{lccccc}", "\\toprule",
         "Cond. & Tokens (med.) & Razon. (med.) & Iter. (media) & Coste (USD) & USD/resuelta \\\\", "\\midrule"]
    it = comp["iteraciones"]
    for c in conds:
        iters = [v for k, v in it.items() if k.endswith("|" + c)]
        media_it = float(np.mean([v["media"] for v in iters])) if iters else float("nan")
        t = comp["tokens"]
        tok_med = f"{t[c + '|total']['mediana']:.0f}" if f"{c}|total" in t else "---"
        raz_med = f"{t[c + '|razonamiento']['mediana']:.0f}" if f"{c}|razonamiento" in t else "---"
        L.append(
            f"{_tex_etiqueta(c)} & {tok_med} & {raz_med} & "
            f"{tex(media_it, 3)} & {tex(comp['costo'][c]['coste_usd'], 3)} & "
            f"{tex(comp['costo'][c]['usd_por_resuelta'], 5)} \\\\"
        )
    L += ["\\bottomrule", "\\end{tabular}"]
    (_tab("costo.tex")).write_text("\n".join(L) + "\n", encoding="utf-8")


def tabla_h3(h3: dict, salida: Path | None = None) -> dict:
    """Tabla de H3. Etiqueta explícitamente la agregación reportada (macro).

    Devuelve las dos agregaciones para que las pruebas puedan comprobar que el
    valor impreso es el macro y que el pooled se conoce y difiere.
    """
    t = h3["totales"]
    ag = h3_agregaciones(h3)
    L = ["\\begin{tabular}{lc}", "\\toprule", "Medida & Valor \\\\", "\\midrule",
         f"Mutantes generados & {t['mutantes']} \\\\",
         f"Equivalentes excluidos & {t['equivalentes']} \\\\",
         f"Evaluados (incluye {t['indeterminados']} indeterminados) & {t['no_equivalentes']} \\\\",
         f"C (media macro por tarea) & {tex(h3['puntuacion_C'])} \\\\",
         f"C (agregado por mutantes) & {tex(ag['pooled'])} \\\\",
         f"Línea base de B (solo ejecución) & {tex(h3['puntuacion_B'])} \\\\",
         f"Diferencia C $-$ B [IC95\\%] & {tex(h3['diferencia'], signo=True)} "
         f"[{tex(h3['ic_lo'], signo=True)}; {tex(h3['ic_hi'], signo=True)}] \\\\",
         "\\bottomrule", "\\end{tabular}"]
    destino = salida if salida is not None else _tab("h3.tex")
    destino.write_text("\n".join(L) + "\n", encoding="utf-8")
    return ag


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Genera las figuras y tablas del artículo.")
    p.add_argument("--episodios", type=Path, default=ENTRADA,
                   help="CSV de episodios (por defecto, Ronda 1).")
    p.add_argument("--llamadas", type=Path, default=LLAMADAS,
                   help="JSONL de llamadas (por defecto, Ronda 1).")
    p.add_argument("--analisis-json", type=Path, default=SALIDA_JSON,
                   help="JSON del análisis confirmatorio (por defecto, Ronda 1).")
    p.add_argument("--h3-json", type=Path, default=SALIDA_H3,
                   help="JSON de H3; se omite si no existe (por defecto, Ronda 1).")
    p.add_argument("--fig-dir", type=Path, default=FIG,
                   help="Directorio de figuras (por defecto, paper/figuras).")
    p.add_argument("--tab-dir", type=Path, default=TAB,
                   help="Directorio de tablas (por defecto, paper/tablas).")
    p.add_argument("--prefijo", default="",
                   help="Prefijo de los archivos generados (p. ej. 2a_).")
    return p.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    global FIG, TAB, PREFIJO
    args = parse_args(argv)
    FIG, TAB, PREFIJO = args.fig_dir, args.tab_dir, args.prefijo
    FIG.mkdir(parents=True, exist_ok=True)
    TAB.mkdir(parents=True, exist_ok=True)
    filas = cargar(args.episodios)
    res = json.loads(args.analisis_json.read_text(encoding="utf-8"))
    comp = res["complementarias"]
    condiciones = tuple(res["condiciones"]) if res.get("condiciones") else None
    rng = np.random.default_rng(SEED_FIG)
    figura_tasas(filas, rng, condiciones)
    figura_diferencias(res)
    figura_categorias(filas, condiciones=condiciones)
    figura_tokens(cargar_llamadas(args.llamadas), condiciones)
    tabla_h1(res)
    tabla_pass(comp, condiciones)
    tabla_costo(comp, condiciones)
    h3 = h3_datos(args.h3_json)
    if h3:
        tabla_h3(h3)
    print("figuras:", sorted(p.name for p in FIG.glob(f"{PREFIJO}*.pdf")))
    print("tablas:", sorted(p.name for p in TAB.glob(f"{PREFIJO}*.tex")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
