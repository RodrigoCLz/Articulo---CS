"""Ejecutor del experimento completo y rondas aisladas (Fase 6, B1-infra, B7).

- Muestra progreso por episodio y guarda incrementalmente `episodios.csv` y `llamadas.jsonl`.
- Se puede reanudar por clave `(tarea, condicion, modelo, rep)` dentro del directorio `--salida`.
- Protege el directorio histórico `resultados/experimento` contra sobrescrituras o mezclas
  cuando se ejecutan condiciones, catálogos, modelos, filtros o configuraciones nuevos.
- Soporta selección de condiciones (`A`, `B`, `B_tok`, `C_spec`, `C_ref`, alias `C` → `C_ref`),
  catálogos (`base`, `extendido`, `todos`), filtro `--tareas`, tope `--tope-tokens`, ejecución
  paralela segura en hilos (`--workers`), enrutamiento multi-CLI (`--proveedor auto` mezclando
  `codex/*`, `copilot/*`, `opencode/*`, `opencode-go/*`) y ruido despolarizante.

Uso:
  .venv/bin/python -m arnes.experimento --salida resultados/experimento_v2 \
      --proveedor auto --modelos codex/gpt-6-luna,copilot/auto \
      --condiciones A,B,B_tok,C_spec,C_ref --catalogo todos --workers 4 --tope-tokens 250000
"""

from __future__ import annotations

import argparse
import concurrent.futures
import csv
import json
import os
import platform
import subprocess
import sys
import threading
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

from arnes.cliente import MODELOS
from arnes.episodio import CONDICIONES, CONDICIONES_VALIDAS, ejecutar_episodio
from arnes.piloto import SEED_BUCLE, TOPE_CONTROL_USD, coste_llamada
from arnes.transporte import (
    VAR_CLAVE,
    ClaveAusente,
    ErrorTransporte,
    TransporteOpenCodeGo,
    TransportePluggable,
    version_codex_cli,
    version_copilot_cli,
    version_opencode_cli,
)
from arnes.verificacion import construir_modelo_ruido
from tareas.catalogo import TAREAS
from tareas.catalogo_extendido import catalogo_por_nombre

REPETICIONES = 4
TOPE_TOKENS = 20_000
SALIDA = Path(__file__).resolve().parent.parent / "resultados" / "experimento"
CAMPOS = [
    "tarea", "categoria", "tamano", "criterio", "condicion", "modelo", "repeticion",
    "iteraciones", "resuelta_bucle", "resuelta_heldout", "truncado", "tokens_total",
    "coste_usd", "detalle_heldout", "resuelta_spec", "resuelta_ref", "latencia_ms_total",
]
PROVEEDORES_CLI = (
    "auto",
    "opencode-go",
    "copilot-cli",
    "opencode-cli",
    "codex-cli",
    "openai",
    "openai-responses",
    "anthropic",
    "openrouter",
)
_IDS_BASE = {t.id for t in TAREAS}


def _commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "desconocido"


def _normalizar_condiciones_cli(texto: str) -> tuple[str, ...]:
    out: list[str] = []
    for raw in texto.split(","):
        c = raw.strip()
        if not c:
            continue
        if c == "C":
            c = "C_ref"
        if c not in CONDICIONES_VALIDAS:
            raise argparse.ArgumentTypeError(f"condición no válida: {c!r}")
        if c not in out:
            out.append(c)
    if not out:
        raise argparse.ArgumentTypeError("debe especificar al menos una condición")
    return tuple(out)


def _parsear_tareas_cli(texto: str) -> tuple[str, ...]:
    ids = tuple(t.strip() for t in texto.split(",") if t.strip())
    if not ids:
        raise argparse.ArgumentTypeError("especifique al menos un identificador de tarea")
    return ids


def _entero_positivo(texto: str) -> int:
    val = int(texto)
    if val < 1:
        raise argparse.ArgumentTypeError("debe ser un entero >= 1")
    return val


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Ejecutor reproducible del experimento de circuitos cuánticos.")
    p.add_argument("--salida", type=Path, default=SALIDA, help="Directorio de salida (use uno aislado para nuevas rondas)")
    p.add_argument(
        "--proveedor",
        choices=PROVEEDORES_CLI,
        default="auto",
        help="Proveedor de transporte ('auto' enruta por prefijo: codex/*, copilot/*, opencode/*, opencode-go/*, etc.)",
    )
    p.add_argument(
        "--condiciones",
        type=_normalizar_condiciones_cli,
        default=CONDICIONES,
        help="Subconjunto separado por comas de A,B,B_tok,C_spec,C_ref (alias C -> C_ref)",
    )
    p.add_argument(
        "--catalogo",
        choices=("base", "extendido", "todos"),
        default="base",
        help="Catálogo de tareas a ejecutar",
    )
    p.add_argument(
        "--tareas",
        type=_parsear_tareas_cli,
        default=None,
        help="Filtro opcional de IDs exactos separados por comas (p. ej. K1,K2,L1,L2)",
    )
    p.add_argument(
        "--modelos",
        type=lambda s: tuple(m.strip() for m in s.split(",") if m.strip()),
        default=MODELOS,
        help="Lista de modelos separados por comas (admite mezcla codex/*, copilot/* y opencode/*)",
    )
    p.add_argument("--reps", type=int, default=REPETICIONES, help="Repeticiones por tarea y condición")
    p.add_argument("--workers", type=_entero_positivo, default=1, help="Número de hilos concurrentes (por defecto 1)")
    p.add_argument(
        "--tope-tokens",
        type=_entero_positivo,
        default=TOPE_TOKENS,
        help=f"Tope de tokens acumulados por episodio (por defecto {TOPE_TOKENS})",
    )
    p.add_argument("--ruido", action="store_true", help="Activa simulación con ruido despolarizante")
    p.add_argument("--p1-ruido", type=float, default=0.001, help="Tasa de error despolarizante 1-qubit")
    p.add_argument("--p2-ruido", type=float, default=0.01, help="Tasa de error despolarizante 2-qubit")
    return p.parse_args(argv)


def _verificar_salida_aislada(
    salida: Path,
    *,
    condiciones: Sequence[str],
    catalogo: str,
    modelos: Sequence[str],
    ruido: bool,
    tareas,
    tareas_ids: Sequence[str] | None,
    tope_tokens: int,
) -> None:
    """Rechaza mezclar o sobrescribir el directorio histórico con configuraciones nuevas."""
    if salida.resolve() != SALIDA.resolve():
        return
    tareas_ajenas = any(t.id not in _IDS_BASE for t in tareas)
    es_nueva_config = (
        tuple(condiciones) != CONDICIONES
        or catalogo != "base"
        or tuple(modelos) != MODELOS
        or ruido
        or tareas_ajenas
        or tareas_ids is not None
        or tope_tokens != TOPE_TOKENS
    )
    if es_nueva_config:
        raise ValueError(
            "Se prohíbe mezclar configuraciones nuevas en el directorio histórico "
            f"{SALIDA}; indique un directorio aislado con --salida (p. ej. resultados/experimento_v2)."
        )


def _escribir_metadatos(
    salida: Path,
    *,
    modelos: Sequence[str],
    condiciones: Sequence[str],
    catalogo: str,
    reps: int,
    tope_tokens: int,
    ruido: bool,
    p1_ruido: float,
    p2_ruido: float,
    modelos_resueltos: dict[str, str] | None = None,
    pasarela_cabeceras: dict[str, dict[str, str]] | None = None,
) -> None:
    import qiskit
    import qiskit_aer

    ruta = salida / "metadatos.json"
    previo = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}
    ver_opencode = version_opencode_cli()
    ver_copilot = version_copilot_cli()
    ver_codex = version_codex_cli()
    datos = {
        "fecha_inicio_utc": previo.get("fecha_inicio_utc") or datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "commit_arnes": _commit(),
        "python": platform.python_version(),
        "qiskit": qiskit.__version__,
        "qiskit_aer": qiskit_aer.__version__,
        "modelos": list(modelos),
        "condiciones": list(condiciones),
        "catalogo": catalogo,
        "variante": "medium",
        "repeticiones": reps,
        "tope_tokens": tope_tokens,
        "tope_control_usd": TOPE_CONTROL_USD,
        "seed_bucle_base": SEED_BUCLE,
        "ruido": ruido,
        "p1_ruido": p1_ruido if ruido else 0.0,
        "p2_ruido": p2_ruido if ruido else 0.0,
        "copilot_cli_version": ver_copilot,
        "codex_cli_version": ver_codex,
        "opencode_cli_version": ver_opencode,
        "version_opencode_cli": ver_opencode,
        "modelos_resueltos": modelos_resueltos if modelos_resueltos is not None else previo.get("modelos_resueltos", {}),
        "pasarela_cabeceras": pasarela_cabeceras if pasarela_cabeceras is not None else previo.get("pasarela_cabeceras", {}),
    }
    ruta.write_text(json.dumps(datos, indent=2, ensure_ascii=False), encoding="utf-8")


def _clave_de(fila: dict) -> tuple:
    return (fila["tarea"], fila["condicion"], fila["modelo"], int(fila["repeticion"]))


def _filtrar_tareas(tareas: list, tareas_ids: Sequence[str] | None) -> list:
    if tareas_ids is None:
        return tareas
    por_id = {t.id: t for t in tareas}
    desconocidas = [tid for tid in tareas_ids if tid not in por_id]
    if desconocidas:
        raise ValueError(f"tareas no encontradas en el catálogo seleccionado: {', '.join(desconocidas)}")
    elegidas: list = []
    vistas: set[str] = set()
    for tid in tareas_ids:
        if tid not in vistas:
            elegidas.append(por_id[tid])
            vistas.add(tid)
    return elegidas


def correr_experimento(
    tareas=None,
    modelos: Sequence[str] = MODELOS,
    reps: int = REPETICIONES,
    salida: Path = SALIDA,
    transporte_factory=TransporteOpenCodeGo,
    log=print,
    *,
    condiciones: Sequence[str] = CONDICIONES,
    catalogo: str = "base",
    tareas_ids: Sequence[str] | None = None,
    workers: int = 1,
    tope_tokens: int = TOPE_TOKENS,
    ruido: bool = False,
    p1_ruido: float = 0.001,
    p2_ruido: float = 0.01,
) -> dict:
    if workers < 1:
        raise ValueError("workers debe ser >= 1")
    if tope_tokens < 1:
        raise ValueError("tope_tokens debe ser >= 1")
    for c in condiciones:
        if c not in CONDICIONES_VALIDAS:
            raise ValueError(f"condición no válida: {c!r}")

    tareas_lista = catalogo_por_nombre(catalogo) if tareas is None else list(tareas)
    tareas_lista = _filtrar_tareas(tareas_lista, tareas_ids)
    _verificar_salida_aislada(
        Path(salida),
        condiciones=condiciones,
        catalogo=catalogo,
        modelos=modelos,
        ruido=ruido,
        tareas=tareas_lista,
        tareas_ids=tareas_ids,
        tope_tokens=tope_tokens,
    )
    noise_model = construir_modelo_ruido(p1_ruido, p2_ruido) if ruido else None
    modelos_permitidos = tuple(modelos)

    salida = Path(salida)
    salida.mkdir(parents=True, exist_ok=True)
    ruta_ep = salida / "episodios.csv"
    ruta_ll = salida / "llamadas.jsonl"

    hechos = set()
    if ruta_ep.exists():
        with open(ruta_ep, encoding="utf-8") as f:
            hechos = {_clave_de(r) for r in csv.DictReader(f)}
    else:
        with open(ruta_ep, "w", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, fieldnames=CAMPOS).writeheader()
        _escribir_metadatos(
            salida,
            modelos=modelos,
            condiciones=condiciones,
            catalogo=catalogo,
            reps=reps,
            tope_tokens=tope_tokens,
            ruido=ruido,
            p1_ruido=p1_ruido,
            p2_ruido=p2_ruido,
        )

    total = len(tareas_lista) * len(modelos) * len(condiciones) * reps
    coste = 0.0
    hecho_nuevos = 0
    errores_transporte = 0
    ya = len(hechos)
    log(f"Episodios totales: {total}. Ya guardados: {ya}. Pendientes: {total - ya}.")
    parado = False
    modelos_resueltos: dict[str, str] = {}
    pasarela_cabeceras: dict[str, dict[str, str]] = {}

    pendientes = [
        (tarea, modelo, condicion, rep)
        for tarea in tareas_lista
        for modelo in modelos
        for condicion in condiciones
        for rep in range(reps)
        if (tarea.id, condicion, modelo, rep) not in hechos
    ]

    lock = threading.Lock()
    evento_parada = threading.Event()

    with open(ruta_ep, "a", newline="", encoding="utf-8") as fep, open(ruta_ll, "a", encoding="utf-8") as fll:
        escritor = csv.DictWriter(fep, fieldnames=CAMPOS)

        def _registrar_resultado(tarea, modelo: str, condicion: str, rep: int, ep) -> None:
            nonlocal coste, hecho_nuevos, parado
            clave = (tarea.id, condicion, modelo, rep)
            with lock:
                if clave in hechos or parado:
                    return
                c_ep = 0.0
                for reg in ep.registros:
                    c = coste_llamada(reg)
                    c_ep += c
                    if reg.modelo_resuelto:
                        modelos_resueltos[modelo] = reg.modelo_resuelto
                    if reg.cabeceras_pasarela:
                        pasarela_cabeceras.setdefault(modelo, {}).update(reg.cabeceras_pasarela)
                    fll.write(
                        json.dumps(
                            {"tarea": tarea.id, "condicion": condicion, "rep": rep, **asdict(reg), "coste_usd": c},
                            ensure_ascii=False,
                        )
                        + "\n"
                    )
                fll.flush()
                coste += c_ep
                escritor.writerow({
                    "tarea": tarea.id, "categoria": tarea.categoria, "tamano": tarea.tamano,
                    "criterio": tarea.criterio, "condicion": condicion, "modelo": modelo,
                    "repeticion": rep, "iteraciones": ep.iteraciones,
                    "resuelta_bucle": int(ep.resuelta_bucle), "resuelta_heldout": int(ep.resuelta_heldout),
                    "truncado": int(ep.truncado), "tokens_total": ep.tokens_total,
                    "coste_usd": round(c_ep, 6), "detalle_heldout": ep.detalle_heldout,
                    "resuelta_spec": int(ep.resuelta_spec), "resuelta_ref": int(ep.resuelta_ref),
                    "latencia_ms_total": ep.latencia_ms_total,
                })
                fep.flush()
                hechos.add(clave)
                hecho_nuevos += 1
                log(
                    f"[{ya + hecho_nuevos}/{total}] {tarea.id} {condicion} {modelo} rep={rep} "
                    f"it={ep.iteraciones} bucle={int(ep.resuelta_bucle)} "
                    f"heldout={int(ep.resuelta_heldout)} trunc={int(ep.truncado)} "
                    f"coste_acum={coste:.4f}"
                )
                if coste > TOPE_CONTROL_USD:
                    parado = True
                    evento_parada.set()
                    log(f"DETENIDO: coste acumulado {coste:.2f} USD supera el control de {TOPE_CONTROL_USD} USD.")

        def _ejecutar_unidad(item) -> None:
            nonlocal errores_transporte
            tarea, modelo, condicion, rep = item
            if evento_parada.is_set():
                return
            t = transporte_factory()
            try:
                ep = ejecutar_episodio(
                    tarea, condicion, t, modelo,
                    tope_tokens=tope_tokens, seed_bucle=SEED_BUCLE + rep,
                    noise_model=noise_model,
                    modelos_permitidos=modelos_permitidos,
                )
            except ErrorTransporte as e:
                with lock:
                    errores_transporte += 1
                    log(f"ERROR transporte en {tarea.id} {condicion} {modelo} rep={rep}: {e}")
                return
            _registrar_resultado(tarea, modelo, condicion, rep, ep)

        if workers == 1:
            for item in pendientes:
                if evento_parada.is_set():
                    break
                _ejecutar_unidad(item)
        else:
            with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
                futuros = [pool.submit(_ejecutar_unidad, item) for item in pendientes]
                for fut in concurrent.futures.as_completed(futuros):
                    fut.result()

    if modelos_resueltos or pasarela_cabeceras:
        _escribir_metadatos(
            salida,
            modelos=modelos,
            condiciones=condiciones,
            catalogo=catalogo,
            reps=reps,
            tope_tokens=tope_tokens,
            ruido=ruido,
            p1_ruido=p1_ruido,
            p2_ruido=p2_ruido,
            modelos_resueltos=modelos_resueltos,
            pasarela_cabeceras=pasarela_cabeceras,
        )
    return {
        "nuevos": hecho_nuevos,
        "previos": ya,
        "total": total,
        "errores_transporte": errores_transporte,
        "coste_usd": round(coste, 4),
        "detenido": parado,
    }


def _fabrica_transporte_cli(proveedor: str, modelos: Sequence[str]):
    if proveedor == "opencode-go":
        return TransporteOpenCodeGo
    if proveedor == "auto" and all(m.startswith("opencode-go/") for m in modelos):
        return TransporteOpenCodeGo
    return lambda: TransportePluggable(proveedor_forzado=proveedor)


if __name__ == "__main__":
    args = parse_args()
    requiere_go = args.proveedor == "opencode-go" or (
        args.proveedor == "auto" and any(m.startswith("opencode-go/") for m in args.modelos)
    )
    if requiere_go and not os.environ.get(VAR_CLAVE):
        raise SystemExit(f"Falta la variable {VAR_CLAVE}. No se ejecuta el experimento.")
    factory = _fabrica_transporte_cli(args.proveedor, args.modelos)
    try:
        resumen = correr_experimento(
            modelos=args.modelos,
            reps=args.reps,
            salida=args.salida,
            transporte_factory=factory,
            condiciones=args.condiciones,
            catalogo=args.catalogo,
            tareas_ids=args.tareas,
            workers=args.workers,
            tope_tokens=args.tope_tokens,
            ruido=args.ruido,
            p1_ruido=args.p1_ruido,
            p2_ruido=args.p2_ruido,
            log=lambda m: print(m, flush=True),
        )
    except (ClaveAusente, ErrorTransporte, ValueError) as e:
        raise SystemExit(str(e))
    print(resumen, flush=True)
    sys.exit(0)
