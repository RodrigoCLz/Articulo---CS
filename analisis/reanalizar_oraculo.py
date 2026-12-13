#!/usr/bin/env python3
"""Reanaliza un replay completo sin sobrescribir los artefactos históricos.

Uso: python -m analisis.reanalizar_oraculo --replay /tmp/replay-chi2/episodios_replay.csv \
    --h3 /tmp/replay-chi2/h3_replay.json --output /tmp/replay-chi2/analisis
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
from pathlib import Path

import numpy as np

from analisis import analizar_experimento as ae


CLAVE = ("tarea", "condicion", "modelo", "repeticion")


def combinar_replay(original: list[dict], replay: list[dict]) -> list[dict]:
    """Une solo el veredicto reservado, comprobando cobertura y valores previos."""
    indice = {}
    for r in replay:
        clave = tuple(r[k] for k in CLAVE)
        if clave in indice:
            raise ValueError(f"episodio duplicado en replay: {clave}")
        indice[clave] = r
    if len(original) != len(indice):
        raise ValueError(f"cobertura incompleta: {len(indice)} de {len(original)}")

    nuevas = []
    for ep in original:
        clave = tuple(ep[k] for k in CLAVE)
        r = indice.pop(clave, None)
        if r is None or r.get("viejo") != ep["resuelta_heldout"]:
            raise ValueError(f"episodio ausente o veredicto histórico discrepante: {clave}")
        if ep.get("truncado") == "1":
            if ep["resuelta_heldout"] != "0":
                raise ValueError(f"episodio truncado marcado como resuelto: {clave}")
            nuevas.append(ep.copy())
            continue
        if r.get("nuevo") not in ("0", "1") or not r.get("detalle_nuevo"):
            raise ValueError(f"veredicto de replay inválido: {clave}")
        nuevas.append({**ep, "resuelta_heldout": r["nuevo"],
                       "detalle_heldout": r["detalle_nuevo"]})
    if indice:
        raise ValueError(f"episodios ajenos al experimento: {len(indice)}")
    return nuevas


def ejecutar(replay: Path, h3: Path, output: Path) -> None:
    import analisis.exploratorio_categorias as ec
    import analisis.figuras as fig
    import analisis.sensibilidad_mixta as sm

    with replay.open(newline="", encoding="utf-8") as f:
        filas_replay = list(csv.DictReader(f))
    filas = combinar_replay(ae.cargar(), filas_replay)
    datos_h3 = json.loads(h3.read_text(encoding="utf-8"))
    ag = fig.h3_agregaciones(datos_h3)
    if ag["n_tareas"] != 50 or ag["no_equivalentes"] != datos_h3["totales"]["no_equivalentes"]:
        raise ValueError("cobertura de H3 inconsistente")
    if not np.isclose(ag["macro"], datos_h3["puntuacion_C"], atol=1e-12):
        raise ValueError("macro de H3 inconsistente")

    exp = output / "resultados" / "experimento"
    ana = output / "analisis"
    figdir = output / "paper" / "figuras"
    tabdir = output / "paper" / "tablas"
    for p in (exp, ana, figdir, tabdir):
        p.mkdir(parents=True, exist_ok=True)
    with (exp / "episodios.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]))
        w.writeheader()
        w.writerows(filas)
    shutil.copyfile(h3, ana / "resultados_h3.json")

    # Los módulos históricos usan rutas fijas: se redirigen solo en este proceso.
    ae.cargar = lambda ruta=None: filas
    ae.SALIDA_MD = exp / "analisis.md"
    ae.SALIDA_JSON = ana / "resultados_experimento.json"
    ae.SALIDA_H3 = ana / "resultados_h3.json"
    ae.main()

    fig.cargar = lambda ruta=None: filas
    fig.SALIDA_JSON = ae.SALIDA_JSON
    fig.h3_datos = ae.h3_datos
    fig.FIG, fig.TAB = figdir, tabdir
    fig.main([
        "--episodios", str(exp / "episodios.csv"),
        "--analisis-json", str(ae.SALIDA_JSON),
        "--h3-json", str(ae.SALIDA_H3),
        "--fig-dir", str(figdir),
        "--tab-dir", str(tabdir),
    ])

    ec.cargar = lambda ruta=None: filas
    ec.SALIDA = exp / "exploratorio_categorias.md"
    ec.main()

    sm.cargar = lambda ruta=None: filas
    sm.SALIDA = exp / "sensibilidad.md"
    np.random.seed(ae.SEED)
    sm.main()


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--replay", type=Path, required=True)
    p.add_argument("--h3", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    ejecutar(args.replay, args.h3, args.output)


if __name__ == "__main__":
    main()
