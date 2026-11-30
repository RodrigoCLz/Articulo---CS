"""Reproduce la matriz mecánica del catálogo de 50 tareas, sin llamadas externas."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

from qiskit.quantum_info import Operator, Statevector

from arnes.evaluador import evaluar
from arnes.heldout import SEED_RESERVADA, SHOTS_RESERVADA
from tareas.catalogo import TAREAS, enunciado_completo

FUENTE = {
    "bell_ghz": "QHE/State preparation",
    "deutsch_jozsa": "QHE/Algorithm implementation",
    "bernstein_vazirani": "QHE/Algorithm implementation",
    "grover": "QHE/Algorithm implementation",
    "qft": "QHE/Algorithm implementation",
    "teleportacion": "QHE/Gate operations",
    "superdense": "QHE/Circuit generation",
    "qpe": "QHE/Algorithm implementation",
    "variacional": "VQE (Peruzzo 2014, doi:10.1038/ncomms5213)",
    "qaoa": "QAOA (Farhi 2014, arXiv:1411.4028)",
}
COLUMNAS = [
    "id", "categoria", "tamano", "criterio", "n_qubits", "Q_qubits",
    "M_sin_medidas", "U_unitaria", "O_oraculo_pasa", "P_sin_masa_nula",
    "R_independiente", "fuente_documental",
]
INDEPENDIENTES = {"E1", "E2", "E3", "E4", "E5"}


def generar_matriz() -> list[dict]:
    filas = []
    for tarea in TAREAS:
        circuito = tarea.construir()
        # El enunciado final incluye el número exacto que debe devolver build().
        enunciado = enunciado_completo(tarea)
        declarados = f"with exactly {tarea.n_qubits} qubits" in enunciado
        sin_medidas = not any(inst.operation.name == "measure" for inst in circuito.data)
        unitaria = ""
        oracle = ""
        sin_masa_nula = ""
        if tarea.criterio == "unitaria":
            unitaria = bool(Operator(circuito).is_unitary())
        else:
            probs = Statevector(circuito).probabilities_dict()
            sin_masa_nula = all(prob > 0 for prob in probs.values())
            oracle = bool(
                evaluar(tarea, circuito, seed=SEED_RESERVADA, shots=SHOTS_RESERVADA).aprobada
            )
        filas.append({
            "id": tarea.id,
            "categoria": tarea.categoria,
            "tamano": tarea.tamano,
            "criterio": tarea.criterio,
            "n_qubits": tarea.n_qubits,
            "Q_qubits": int(declarados and circuito.num_qubits == tarea.n_qubits),
            "M_sin_medidas": int(sin_medidas),
            "U_unitaria": unitaria,
            "O_oraculo_pasa": oracle,
            "P_sin_masa_nula": sin_masa_nula,
            "R_independiente": int(tarea.id in INDEPENDIENTES),
            "fuente_documental": FUENTE[tarea.categoria],
        })
    return filas


def resumir(filas: list[dict]) -> dict[str, int]:
    return {
        "tareas": len(filas),
        "categorias": len({fila["categoria"] for fila in filas}),
        **{
            campo: sum(bool(fila[campo]) for fila in filas)
            for campo in COLUMNAS[5:11]
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path,
        default=Path(__file__).with_name("matriz_mecanica_50.csv"),
        help="CSV de salida (por defecto analisis/matriz_mecanica_50.csv)",
    )
    args = parser.parse_args()
    filas = generar_matriz()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8") as archivo:
        writer = csv.DictWriter(archivo, fieldnames=COLUMNAS)
        writer.writeheader()
        writer.writerows(filas)
    resumen = resumir(filas)
    print("; ".join(f"{clave}={valor}" for clave, valor in resumen.items()))
    print(f"Matriz: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
