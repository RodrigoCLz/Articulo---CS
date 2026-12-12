"""Catálogo extendido de tareas difíciles y específicas de Qiskit 2.x (B3 y B4).

Cuatro categorías nuevas (17 tareas en total, disjuntas del catálogo base de 50 tareas):
- K (algoritmos_avanzados, 5 tareas, 5–9 qubits): Grover multimarcado, QPE no diádica,
  QAOA-MaxCut canónico p=2, sumador reversible con descomputación de ancillas, GHZ 9q con fase.
- L (circuitos_dinamicos, 4 tareas): circuitos dinámicos Qiskit 2.x con `with qc.if_test(...)`
  y `qiskit.circuit.classical.expr` (sin `c_if()`).
- M (primitivas_v2, 4 tareas): `assign_parameters(...)` con `n_local`/`ParameterVector` y
  Primitivas V2 (`StatevectorSampler` y `StatevectorEstimator` con PUBs).
- N (sintesis_transpilacion, 4 tareas): síntesis moderna (`synth_qft_full`, `n_local`) y
  transpilación con `generate_preset_pass_manager` y `GenericBackendV2`.

El catálogo base (`tareas/catalogo.py`) no se modifica.
"""

from __future__ import annotations

import math

from qiskit import QuantumCircuit
from qiskit.circuit import ParameterVector
from qiskit.circuit.classical import expr
from qiskit.circuit.library import n_local
from qiskit.providers.fake_provider import GenericBackendV2
from qiskit.synthesis.qft import synth_qft_full
from qiskit.transpiler.preset_passmanagers import generate_preset_pass_manager

from tareas.catalogo import TAREAS, Tarea, enunciado_completo

CATEGORIAS_EXTENDIDAS = [
    "algoritmos_avanzados",
    "circuitos_dinamicos",
    "primitivas_v2",
    "sintesis_transpilacion",
]


def _mcz_multi(qc: QuantumCircuit, n: int) -> None:
    t = n - 1
    qc.h(t)
    qc.mcx(list(range(t)), t)
    qc.h(t)


def _grover_multimarcado(marcadas: list[str], iteraciones: int) -> QuantumCircuit:
    n = len(marcadas[0])
    qc = QuantumCircuit(n)
    qc.h(list(range(n)))
    for _ in range(iteraciones):
        for estado in marcadas:
            ceros = [i for i, b in enumerate(estado) if b == "0"]
            if ceros:
                qc.x(ceros)
            _mcz_multi(qc, n)
            if ceros:
                qc.x(ceros)
        qc.h(list(range(n)))
        qc.x(list(range(n)))
        _mcz_multi(qc, n)
        qc.x(list(range(n)))
        qc.h(list(range(n)))
    return qc


def _qpe_fase(t: int, phi: float) -> QuantumCircuit:
    qc = QuantumCircuit(t + 1)
    qc.x(t)
    qc.h(list(range(t)))
    for j in range(t):
        qc.cp(2 * math.pi * phi * (2**j), j, t)
    qc.compose(synth_qft_full(t, do_swaps=True, inverse=True), qubits=list(range(t)), inplace=True)
    return qc


def _qaoa_maxcut_canonico(
    n: int,
    aristas: list[tuple[int, int]],
    gammas: list[float],
    betas: list[float],
) -> QuantumCircuit:
    """QAOA-MaxCut canónico de Farhi et al.: exp(-i*gamma*sum(I-ZZ)/2) ≡ RZZ(-gamma) módulo fase."""
    qc = QuantumCircuit(n)
    qc.h(list(range(n)))
    for gamma, beta in zip(gammas, betas):
        for i, j in aristas:
            qc.rzz(-gamma, i, j)
        for q in range(n):
            qc.rx(2 * beta, q)
    return qc


def _sumador_reversible_descomputado() -> QuantumCircuit:
    """Suma reversible 2 bits: a=3 (q0=1,q1=1) + b=1 (q2=1,q3=0) = 4 (s0=0,s1=0,cout=1).

    Usa q5 (acarreo intermedio c1) y q6 (a1 XOR b1) como ancillas y las descomputa a |0>.
    """
    qc = QuantumCircuit(7)
    # Inicializar a = 3 (11_2) en q0,q1 y b = 1 (01_2) en q2,q3
    qc.x([0, 1, 2])
    # c1 = a0 AND b0 en ancilla q5
    qc.ccx(0, 2, 5)
    # cout = (a1 AND b1) XOR (c1 AND (a1 XOR b1)) en q4, usando q6 temporal
    qc.ccx(1, 3, 4)
    qc.cx(1, 6)
    qc.cx(3, 6)
    qc.ccx(5, 6, 4)
    qc.cx(3, 6)
    qc.cx(1, 6)
    # s1 = a1 XOR b1 XOR c1 en q3
    qc.cx(1, 3)
    qc.cx(5, 3)
    # Descomputar q5 antes de sobrescribir q2
    qc.ccx(0, 2, 5)
    # s0 = a0 XOR b0 en q2
    qc.cx(0, 2)
    return qc


def _ghz_fase_x(n: int) -> QuantumCircuit:
    """Prepara (|0...0> - |1...1>)/sqrt(2) y rota todos los qubits a la base X."""
    qc = QuantumCircuit(n)
    qc.h(0)
    qc.z(0)
    for q in range(n - 1):
        qc.cx(q, q + 1)
    qc.h(list(range(n)))
    return qc


def _dinamico_bell() -> QuantumCircuit:
    qc = QuantumCircuit(2, 2)
    qc.h(0)
    qc.measure(0, 0)
    with qc.if_test((qc.clbits[0], 1)):
        qc.x(1)
    qc.measure(1, 1)
    return qc


def _dinamico_teleportacion() -> QuantumCircuit:
    qc = QuantumCircuit(3, 3)
    qc.ry(math.pi / 3, 0)
    qc.h(1)
    qc.cx(1, 2)
    qc.cx(0, 1)
    qc.h(0)
    qc.measure(0, 0)
    qc.measure(1, 1)
    with qc.if_test((qc.clbits[1], 1)):
        qc.x(2)
    with qc.if_test((qc.clbits[0], 1)):
        qc.z(2)
    qc.measure(2, 2)
    return qc


def _dinamico_xor() -> QuantumCircuit:
    qc = QuantumCircuit(3, 3)
    qc.h(0)
    qc.h(1)
    qc.measure([0, 1], [0, 1])
    with qc.if_test(expr.bit_xor(qc.clbits[0], qc.clbits[1])):
        qc.x(2)
    qc.measure(2, 2)
    return qc


def _dinamico_and_bell() -> QuantumCircuit:
    qc = QuantumCircuit(4, 4)
    qc.h(0)
    qc.h(1)
    qc.measure([0, 1], [0, 1])
    with qc.if_test(expr.bit_and(qc.clbits[0], qc.clbits[1])):
        qc.x(2)
        qc.cx(2, 3)
    qc.measure([2, 3], [2, 3])
    return qc


def _m1_n_local() -> QuantumCircuit:
    ansatz = n_local(3, "ry", "cx", reps=1, entanglement="linear")
    return ansatz.assign_parameters([0.2, 0.4, 0.6, 0.8, 1.0, 1.2])


def _m2_param_vector() -> QuantumCircuit:
    theta = ParameterVector("theta", 8)
    qc = QuantumCircuit(4)
    for q in range(4):
        qc.ry(theta[q], q)
        qc.rz(theta[4 + q], q)
    for q in range(4):
        qc.cx(q, (q + 1) % 4)
    return qc.assign_parameters([0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8])


def _m3_circuito_base() -> QuantumCircuit:
    qc = QuantumCircuit(2)
    qc.h(0)
    qc.cx(0, 1)
    return qc


def _m4_circuito_base() -> QuantumCircuit:
    qc = QuantumCircuit(4)
    qc.h(range(4))
    for i, j in [(0, 1), (1, 2), (2, 3), (3, 0)]:
        qc.rzz(0.8, i, j)
    for q in range(4):
        qc.rx(0.6, q)
    return qc


def _n1_qft_moderna() -> QuantumCircuit:
    qc = QuantumCircuit(4)
    qc.compose(synth_qft_full(4, do_swaps=True), inplace=True)
    return qc


def _n2_n_local_circular() -> QuantumCircuit:
    ansatz = n_local(4, ["ry", "rz"], "cx", reps=2, entanglement="circular")
    valores = [round(0.05 * (i + 1), 6) for i in range(ansatz.num_parameters)]
    return ansatz.assign_parameters(valores)


def _n3_transpilado_lineal() -> QuantumCircuit:
    qc = QuantumCircuit(4)
    qc.h(0)
    qc.cx(0, 1)
    qc.cx(1, 2)
    qc.cx(2, 3)
    backend = GenericBackendV2(
        num_qubits=4,
        coupling_map=[[0, 1], [1, 2], [2, 3]],
        basis_gates=["cx", "rz", "sx", "x"],
        seed=42,
    )
    pm = generate_preset_pass_manager(optimization_level=1, backend=backend)
    return pm.run(qc)


def _n4_transpilado_estrella() -> QuantumCircuit:
    qc = QuantumCircuit(5)
    qc.h(0)
    for q in range(1, 5):
        qc.cx(0, q)
    backend = GenericBackendV2(
        num_qubits=5,
        coupling_map=[[0, 1], [0, 2], [0, 3], [0, 4]],
        basis_gates=["cz", "rz", "sx", "x"],
        seed=42,
    )
    pm = generate_preset_pass_manager(optimization_level=2, backend=backend)
    return pm.run(qc)


_CODIGO_M3_REF = """from qiskit import QuantumCircuit
from qiskit.primitives import StatevectorSampler

def build():
    qc = QuantumCircuit(2)
    qc.h(0)
    qc.cx(0, 1)
    qc.measure_all()
    sampler = StatevectorSampler(seed=42)
    res = sampler.run([(qc,)], shots=4096).result()[0]
    counts = res.data.meas.get_counts()
    return {"counts": {str(k): int(v) for k, v in counts.items()}}
"""

_CODIGO_M4_REF = """from qiskit import QuantumCircuit
from qiskit.circuit import ParameterVector
from qiskit.primitives import StatevectorEstimator
from qiskit.quantum_info import SparsePauliOp

def build():
    p = ParameterVector("theta", 2)
    qc = QuantumCircuit(4)
    qc.h(range(4))
    for i, j in [(0, 1), (1, 2), (2, 3), (3, 0)]:
        qc.rzz(2 * p[0], i, j)
    for q in range(4):
        qc.rx(2 * p[1], q)
    obs = SparsePauliOp.from_list([("ZZII", 1.0), ("IZZI", 1.0), ("IIZZ", 1.0), ("ZIIZ", 1.0)])
    est = StatevectorEstimator()
    ev = float(est.run([(qc, obs, [0.4, 0.3])]).result()[0].data.evs)
    return {"ev": ev}
"""


TAREAS_EXTENDIDAS: list[Tarea] = [
    # Cat K: algoritmos avanzados (5–9 qubits)
    Tarea(
        "K1", "algoritmos_avanzados", "M", "distribucion",
        "Grover search over 5 qubits with TWO marked states: qubit-indexed '10101' (q0=1,q1=0,q2=1,q3=0,q4=1) "
        "and '01010' (q0=0,q1=1,q2=0,q3=1,q4=0), using 3 Grover iterations.",
        lambda: _grover_multimarcado(["10101", "01010"], 3),
    ),
    Tarea(
        "K2", "algoritmos_avanzados", "M", "distribucion",
        "Non-dyadic Quantum Phase Estimation of P(2*pi/3) (phi = 1/3) using t = 4 counting qubits (0 to 3) "
        "and target qubit 4 prepared in |1>, applying the inverse QFT with final swaps.",
        lambda: _qpe_fase(4, 1.0 / 3.0),
    ),
    Tarea(
        "K3", "algoritmos_avanzados", "M", "unitaria",
        "Canonical 2-layer QAOA (p = 2) for MaxCut on the 6-node ring with edges (0,1),(1,2),(2,3),(3,4),(4,5),(5,0). "
        "Use Farhi's canonical MaxCut cost unitary exp(-i*gamma*C) with C = sum (I - Z_i Z_j)/2 (implemented via rzz(-gamma)) "
        "and mixer exp(-i*beta*sum X_q) (implemented via rx(2*beta)), with (gamma_1=0.3, beta_1=0.2) and (gamma_2=0.5, beta_2=0.4).",
        lambda: _qaoa_maxcut_canonico(6, [(0, 1), (1, 2), (2, 3), (3, 4), (4, 5), (5, 0)], [0.3, 0.5], [0.2, 0.4]),
    ),
    Tarea(
        "K4", "algoritmos_avanzados", "L", "distribucion",
        "Reversible 2-bit ripple-carry quantum adder on 7 qubits computing a + b for a = 3 (q0=1, q1=1) and b = 1 (q2=1, q3=0). "
        "Preserve a on qubits 0-1, overwrite qubits 2-3 with the 2-bit sum (s0 on q2, s1 on q3), write carry-out on qubit 4, "
        "and cleanly uncompute ancilla qubits 5 and 6 back to |0>.",
        _sumador_reversible_descomputado,
    ),
    Tarea(
        "K5", "algoritmos_avanzados", "L", "distribucion",
        "Prepare the 9-qubit GHZ state with a relative minus phase (|000000000> - |111111111>)/sqrt(2) on qubits 0 to 8, "
        "then apply a Hadamard gate to all 9 qubits so the computational-basis measurement probes X-basis parity.",
        lambda: _ghz_fase_x(9),
    ),
    # Cat L: circuitos dinámicos Qiskit 2.x (with qc.if_test y expr)
    Tarea(
        "L1", "circuitos_dinamicos", "S", "dinamico",
        "Dynamic 2-qubit circuit with 2 classical bits: apply H to qubit 0, measure qubit 0 into clbit 0, "
        "conditionally apply X to qubit 1 using `with qc.if_test((qc.clbits[0], 1)):` (do NOT use removed `c_if`), "
        "then measure qubit 1 into clbit 1.",
        _dinamico_bell,
    ),
    Tarea(
        "L2", "circuitos_dinamicos", "M", "dinamico",
        "Dynamic quantum teleportation of ry(pi/3)|0> from qubit 0 to qubit 2 using qubit 1 as Alice's Bell half "
        "and 3 classical bits. Measure qubits 0 and 1 into clbits 0 and 1, apply conditional X on qubit 2 if clbit 1 == 1 "
        "and conditional Z on qubit 2 if clbit 0 == 1 using `with qc.if_test(...)`, then measure qubit 2 into clbit 2.",
        _dinamico_teleportacion,
    ),
    Tarea(
        "L3", "circuitos_dinamicos", "M", "dinamico",
        "Dynamic 3-qubit parity feedforward circuit with 3 classical bits: apply H to qubits 0 and 1, measure them into "
        "clbits 0 and 1, conditionally apply X to qubit 2 using `with qc.if_test(expr.bit_xor(qc.clbits[0], qc.clbits[1])):` "
        "from `qiskit.circuit.classical.expr`, then measure qubit 2 into clbit 2.",
        _dinamico_xor,
    ),
    Tarea(
        "L4", "circuitos_dinamicos", "L", "dinamico",
        "Dynamic 4-qubit circuit with 4 classical bits: apply H to qubits 0 and 1, measure them into clbits 0 and 1, "
        "conditionally execute `qc.x(2); qc.cx(2, 3)` using `with qc.if_test(expr.bit_and(qc.clbits[0], qc.clbits[1])):` "
        "from `qiskit.circuit.classical.expr`, then measure qubits 2 and 3 into clbits 2 and 3.",
        _dinamico_and_bell,
    ),
    # Cat M: Primitivas V2 y enlace de parámetros Qiskit 2.x
    Tarea(
        "M1", "primitivas_v2", "S", "unitaria",
        "Build a 3-qubit `n_local(3, 'ry', 'cx', reps=1, entanglement='linear')` circuit from `qiskit.circuit.library` "
        "and bind its 6 parameters to [0.2, 0.4, 0.6, 0.8, 1.0, 1.2] using Qiskit 2.x `assign_parameters(...)` "
        "(do NOT use removed `bind_parameters`).",
        _m1_n_local,
    ),
    Tarea(
        "M2", "primitivas_v2", "M", "unitaria",
        "Build a 4-qubit parameterized circuit using `ParameterVector('theta', 8)`: for q in 0..3 apply ry(theta[q], q) "
        "then rz(theta[4+q], q), then apply circular entangling gates cx(0,1), cx(1,2), cx(2,3), cx(3,0). "
        "Bind parameters to [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8] with `assign_parameters(...)`.",
        _m2_param_vector,
    ),
    Tarea(
        "M3", "primitivas_v2", "M", "primitiva",
        "Use Qiskit 2.x `StatevectorSampler` (`qiskit.primitives.StatevectorSampler`) with PUB format `[(qc,)]` "
        "to sample 4096 shots of the 2-qubit Bell state (|00> + |11>)/sqrt(2) (with `qc.measure_all()`). "
        "Do NOT use removed `execute()` or V1 `Sampler`. Return `{'counts': counts_dict}`.",
        _m3_circuito_base,
    ),
    Tarea(
        "M4", "primitivas_v2", "L", "primitiva",
        "Use Qiskit 2.x `StatevectorEstimator` (`qiskit.primitives.StatevectorEstimator`) with PUB format "
        "`[(qc, obs, [0.4, 0.3])]` on a 4-qubit ring circuit (`H` on all qubits, `rzz(2*p[0], i, j)` on edges "
        "(0,1),(1,2),(2,3),(3,0), `rx(2*p[1], q)` on all qubits) and observable `ZZII + IZZI + IIZZ + ZIIZ` "
        "(`SparsePauliOp`). Return `{'ev': float(expectation_value)}`.",
        _m4_circuito_base,
    ),
    # Cat N: síntesis moderna y transpilación Qiskit 2.x
    Tarea(
        "N1", "sintesis_transpilacion", "S", "unitaria",
        "Implement the 4-qubit QFT with final swaps using `synth_qft_full(4, do_swaps=True)` from "
        "`qiskit.synthesis.qft` (do NOT import the deprecated `QFT` class).",
        _n1_qft_moderna,
    ),
    Tarea(
        "N2", "sintesis_transpilacion", "M", "unitaria",
        "Build a 4-qubit circuit using `n_local(4, ['ry', 'rz'], 'cx', reps=2, entanglement='circular')` "
        "(do NOT import deprecated `TwoLocal`) and bind its 24 parameters to [0.05*i for i in range(1, 25)] "
        "using `assign_parameters(...)`.",
        _n2_n_local_circular,
    ),
    Tarea(
        "N3", "sintesis_transpilacion", "M", "transpilado",
        "Construct a 4-qubit GHZ state (|0000> + |1111>)/sqrt(2) and transpile it with "
        "`generate_preset_pass_manager(optimization_level=1, backend=backend)` for "
        "`GenericBackendV2(num_qubits=4, coupling_map=[[0,1],[1,2],[2,3]], basis_gates=['cx','rz','sx','x'], seed=42)`. "
        "Return the transpiled circuit without measurements.",
        _n3_transpilado_lineal,
    ),
    Tarea(
        "N4", "sintesis_transpilacion", "L", "transpilado",
        "Construct a 5-qubit GHZ state (|00000> + |11111>)/sqrt(2) and transpile it with "
        "`generate_preset_pass_manager(optimization_level=2, backend=backend)` for "
        "`GenericBackendV2(num_qubits=5, coupling_map=[[0,1],[0,2],[0,3],[0,4]], basis_gates=['cz','rz','sx','x'], seed=42)`. "
        "Return the transpiled circuit without measurements.",
        _n4_transpilado_estrella,
    ),
]


METADATOS_EXTENDIDAS: dict[str, dict] = {
    "K1": {"n_qubits": 5, "marcadas": ["10101", "01010"], "iteraciones": 3},
    "K2": {"n_qubits": 5, "t": 4, "phi": 1.0 / 3.0},
    "K3": {
        "n_qubits": 6,
        "aristas": [(0, 1), (1, 2), (2, 3), (3, 4), (4, 5), (5, 0)],
        "gammas": [0.3, 0.5],
        "betas": [0.2, 0.4],
    },
    "K4": {"n_qubits": 7, "bitstring_esperado": "0010011"},
    "K5": {"n_qubits": 9, "paridad_impar": True},
    "L1": {"n_qubits": 2, "requiere_if_else": True, "probs": {"00": 0.5, "11": 0.5}},
    "L2": {"n_qubits": 3, "requiere_if_else": True, "receptor_bit": 2, "theta": math.pi / 3},
    "L3": {
        "n_qubits": 3,
        "requiere_if_else": True,
        "probs": {"000": 0.25, "011": 0.25, "101": 0.25, "110": 0.25},
    },
    "L4": {
        "n_qubits": 4,
        "requiere_if_else": True,
        "probs": {"0000": 0.25, "0001": 0.25, "0010": 0.25, "1111": 0.25},
    },
    "M1": {"n_qubits": 3, "parametros": [0.2, 0.4, 0.6, 0.8, 1.0, 1.2], "prohibir_bind_parameters": True},
    "M2": {
        "n_qubits": 4,
        "parametros": [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8],
        "prohibir_bind_parameters": True,
    },
    "M3": {
        "n_qubits": 2,
        "tipo_primitiva": "sampler",
        "shots": 4096,
        "probs": {"00": 0.5, "11": 0.5},
        "requiere_simbolo": "StatevectorSampler",
        "codigo_referencia": _CODIGO_M3_REF,
    },
    "M4": {
        "n_qubits": 4,
        "tipo_primitiva": "estimator",
        "aristas": [(0, 1), (1, 2), (2, 3), (3, 0)],
        "gamma": 0.4,
        "beta": 0.3,
        "tol": 1e-6,
        "requiere_simbolo": "StatevectorEstimator",
        "codigo_referencia": _CODIGO_M4_REF,
    },
    "N1": {"n_qubits": 4, "prohibir_simbolos": ("QFT",)},
    "N2": {
        "n_qubits": 4,
        "parametros": [round(0.05 * (i + 1), 6) for i in range(24)],
        "prohibir_simbolos": ("TwoLocal",),
    },
    "N3": {
        "n_qubits": 4,
        "basis_gates": ("cx", "rz", "sx", "x"),
        "coupling_map": ((0, 1), (1, 2), (2, 3)),
    },
    "N4": {
        "n_qubits": 5,
        "basis_gates": ("cz", "rz", "sx", "x"),
        "coupling_map": ((0, 1), (0, 2), (0, 3), (0, 4)),
    },
}


def por_id_extendida(id_: str) -> Tarea:
    for t in TAREAS_EXTENDIDAS:
        if t.id == id_:
            return t
    raise KeyError(id_)


def catalogo_por_nombre(nombre: str) -> list[Tarea]:
    if nombre == "base":
        return list(TAREAS)
    if nombre == "extendido":
        return list(TAREAS_EXTENDIDAS)
    if nombre == "todos":
        return list(TAREAS) + list(TAREAS_EXTENDIDAS)
    raise ValueError(f"catálogo no reconocido: {nombre!r} (use 'base', 'extendido' o 'todos')")


def enunciado_tarea(t: Tarea) -> str:
    """Devuelve el enunciado completo adaptado al criterio de la tarea (base o extendida)."""
    if t.criterio in ("unitaria", "distribucion"):
        return enunciado_completo(t)
    if t.criterio == "dinamico":
        return (
            f"{t.enunciado}\n\n"
            f"Define `build()` that returns a qiskit.QuantumCircuit with exactly {t.n_qubits} qubits "
            f"and classical measurements using the Qiskit 2.x dynamic-circuit API (`with qc.if_test(...)`)."
        )
    if t.criterio == "primitiva":
        return (
            f"{t.enunciado}\n\n"
            f"Define `build()` for this {t.n_qubits} qubits task using the Qiskit 2.x Primitives V2 API "
            f"and return the requested JSON-serializable dict."
        )
    if t.criterio == "transpilado":
        return (
            f"{t.enunciado}\n\n"
            f"Define `build()` that returns a transpiled qiskit.QuantumCircuit with exactly {t.n_qubits} qubits "
            f"conforming to the target basis gates and coupling map. Use the Qiskit 2.x API. Do not add measurements."
        )
    raise ValueError(f"criterio desconocido: {t.criterio!r}")
