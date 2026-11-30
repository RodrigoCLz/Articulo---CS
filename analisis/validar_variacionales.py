"""Independent analytical checks for the catalog's VQE-like and QAOA circuits.

No task reference circuit is used as the expected result. VQE checks are
structural consequences of each task's stated layer schedule. QAOA checks
compare the statevector to the p=1 MaxCut objective and mixer equations.
"""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np
from qiskit.quantum_info import Statevector

from tareas.catalogo import por_id

ROOT = Path(__file__).resolve().parent
VQE_SPEC = {"I1": (1, 2), "I2": (2, 1), "I3": (3, 2), "I4": (4, 2), "I5": (6, 3)}
QAOA_SPEC = {
    "J1": (2, ((0, 1),)),
    "J2": (3, ((0, 1), (1, 2))),
    "J3": (4, ((0, 1), (1, 2), (2, 3), (3, 0))),
    "J4": (4, ((0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3))),
    "J5": (6, ((0, 1), (1, 2), (2, 3), (3, 4), (4, 5), (5, 0))),
}
SOURCE_VQE = "Peruzzo et al. 2014, doi:10.1038/ncomms5213"
SOURCE_QAOA = "Farhi et al. 2014, arXiv:1411.4028, equations (1)-(3)"
RECOMENDACION_MANUSCRITO = (
    "Las tareas QAOA siguen el signo de rotación especificado, pero este difiere del unitario de costo "
    "de MaxCut de Farhi et al.; por ello, no se presentan como implementaciones canónicas de QAOA-MaxCut."
)


def _vqe_check(task_id: str) -> tuple[str, str, str]:
    n, layers = VQE_SPEC[task_id]
    circuit = por_id(task_id).construir()
    actual = [
        (inst.operation.name, tuple(circuit.find_bit(q).index for q in inst.qubits),
         tuple(float(p) for p in inst.operation.params))
        for inst in circuit.data
    ]
    expected = []
    for layer in range(layers):
        for q in range(n):
            idx = layer * n + q + 1
            expected.extend((("ry", (q,), (0.1 * idx,)), ("rz", (q,), (0.2 * idx,))))
        if n > 1:
            expected.extend(("cx", (q, q + 1), ()) for q in range(n - 1))
    counts = {name: sum(op[0] == name for op in actual) for name in ("ry", "rz", "cx")}
    if actual != expected:
        return "FAIL", f"Gate sequence differs from task layer formula; observed counts={counts}", "exact ordered gate/angle schedule"
    return "PASS", f"Matches task-derived schedule; {layers*n} RY, {layers*n} RZ, {layers*max(n-1, 0)} CX", "exact ordered gate/angle schedule"


def _maxcut_qaoa_state(n: int, edges: tuple[tuple[int, int], ...], gamma: float, beta: float) -> np.ndarray:
    """Compute exp(-i beta sum X) exp(-i gamma C)|+> from the MaxCut formula."""
    size = 1 << n
    values = np.arange(size)
    costs = np.array([
        sum(((bits >> i) & 1) != ((bits >> j) & 1) for i, j in edges)
        for bits in values
    ], dtype=float)
    state = np.exp(-1j * gamma * costs) / np.sqrt(size)
    c, s = np.cos(beta), -1j * np.sin(beta)
    for q in range(n):
        for bits in range(size):
            if not ((bits >> q) & 1):
                other = bits | (1 << q)
                a, b = state[bits], state[other]
                state[bits], state[other] = c * a + s * b, s * a + c * b
    return state


def _task_qaoa_state(n: int, edges: tuple[tuple[int, int], ...], gamma: float, beta: float) -> np.ndarray:
    """Apply the task's literal RZZ(2 gamma), RX(2 beta) unitary via its Pauli formula."""
    size = 1 << n
    values = np.arange(size)
    zz_sum = np.array([
        sum(
            (1 if not ((bits >> i) & 1) else -1)
            * (1 if not ((bits >> j) & 1) else -1)
            for i, j in edges
        )
        for bits in values
    ], dtype=float)
    state = np.exp(-1j * gamma * zz_sum) / np.sqrt(size)
    c, s = np.cos(beta), -1j * np.sin(beta)
    for q in range(n):
        for bits in range(size):
            if not ((bits >> q) & 1):
                other = bits | (1 << q)
                a, b = state[bits], state[other]
                state[bits], state[other] = c * a + s * b, s * a + c * b
    return state


def _compare_state(actual: np.ndarray, expected: np.ndarray) -> float:
    overlap = np.vdot(expected, actual)
    phase = overlap / abs(overlap) if abs(overlap) else 1.0
    return float(np.linalg.norm(actual - phase * expected))


def _qaoa_checks(task_id: str) -> tuple[str, str, str, str, str]:
    n, edges = QAOA_SPEC[task_id]
    actual = Statevector(por_id(task_id).construir()).data
    task_distance = _compare_state(
        actual, _task_qaoa_state(n, edges, gamma=0.4, beta=0.3)
    )
    canonical_distance = _compare_state(
        actual, _maxcut_qaoa_state(n, edges, gamma=0.4, beta=0.3)
    )
    task_detail = (
        f"Matches literal task formula exp(-i*gamma*sum(ZZ)) then exp(-i*beta*sum(X)); "
        f"state distance={task_distance:.3g}"
    )
    canonical_detail = (
        f"MaxCut cost-unitary sign mismatch: Farhi exp(-i*gamma*C), "
        f"C=sum((I-ZZ)/2), implies RZZ(-gamma); observed state distance={canonical_distance:.6g}"
    )
    return (
        "PASS" if task_distance <= 1e-10 else "FAIL",
        task_detail,
        "direct computational-basis Pauli-ZZ cost plus X-mixer statevector, modulo global phase",
        "FAIL" if canonical_distance > 1e-10 else "PASS",
        canonical_detail,
    )


def generar_validaciones() -> list[dict[str, str]]:
    rows = []
    for task_id in VQE_SPEC:
        status, detail, method = _vqe_check(task_id)
        rows.append({
            "id": task_id,
            "estado_spec": status,
            "metodo_spec": method,
            "detalle_spec": detail,
            "estado_maxcut": "N/A",
            "metodo_maxcut": "not applicable to variational ansatz tasks",
            "detalle_maxcut": "",
            "fuente": SOURCE_VQE,
            "limitacion": "Peruzzo supports the variational expectation-minimization framework, not this specific hardware ansatz or its parameter schedule.",
            "recomendacion_manuscrito": "",
        })
    for task_id in QAOA_SPEC:
        spec_status, spec_detail, spec_method, canonical_status, canonical_detail = _qaoa_checks(task_id)
        rows.append({
            "id": task_id,
            "estado_spec": spec_status,
            "metodo_spec": spec_method,
            "detalle_spec": spec_detail,
            "estado_maxcut": canonical_status,
            "metodo_maxcut": "direct computational-basis MaxCut cost plus X-mixer statevector, modulo global phase",
            "detalle_maxcut": canonical_detail,
            "fuente": SOURCE_QAOA,
            "limitacion": "The canonical comparison uses C=sum((I-ZZ)/2); an explicitly negated objective reverses the cost-angle convention.",
            "recomendacion_manuscrito": RECOMENDACION_MANUSCRITO,
        })
    return rows


def main() -> None:
    output = ROOT / "validacion_variacionales_qaoa.csv"
    rows = generar_validaciones()
    with output.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print(
        "; ".join(
            f"{column}_{status}={sum(row[column] == status for row in rows)}"
            for column in ("estado_spec", "estado_maxcut")
            for status in ("PASS", "FAIL", "N/A")
        )
    )
    print(f"Resultados: {output}")


if __name__ == "__main__":
    main()
