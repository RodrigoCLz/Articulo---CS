"""Verificación Nivel 1 derivada exclusivamente de la especificación (B2).

Este módulo NUNCA invoca `tarea.construir()`. Combina:
1. Comprobación estática mediante AST (detección de APIs eliminadas de Qiskit 1.x,
   medidas no permitidas y restricciones sintácticas por tarea).
2. Oráculos analíticos, invariantes y metamórficos para las 50 tareas base (A1–J5)
   y las 17 tareas extendidas (K1–N4), aplicando `alpha_bonferroni` cuando una tarea
   ejecuta múltiples pruebas estadísticas independientes.
"""

from __future__ import annotations

import ast
import math
from collections import Counter

import numpy as np
from qiskit import QuantumCircuit, transpile
from qiskit.quantum_info import Operator
from qiskit_aer import AerSimulator

from arnes.verificacion import (
    ALPHA_PROGRAMA,
    TOL_IDEAL,
    Resultado,
    alpha_bonferroni,
    chi_cuadrado,
    equivalencia_unitarias,
)
from tareas.catalogo import Tarea
from tareas.catalogo_extendido import METADATOS_EXTENDIDAS

SHOTS_SPEC = 8192

# Especificaciones puramente declarativas de las 50 tareas base (sin circuitos de referencia).
_SPEC_BASE: dict[str, dict] = {
    # Bell / GHZ
    "A1": {"n": 2, "tipo": "bell_ghz", "psi_plus": False},
    "A2": {"n": 2, "tipo": "bell_ghz", "psi_plus": True},
    "A3": {"n": 3, "tipo": "bell_ghz", "psi_plus": False},
    "A4": {"n": 4, "tipo": "bell_ghz", "psi_plus": False},
    "A5": {"n": 7, "tipo": "bell_ghz", "psi_plus": False},
    # Deutsch-Jozsa
    "B1": {"n": 2, "tipo": "dj", "a": "1", "constante": False},
    "B2": {"n": 2, "tipo": "dj", "a": "0", "constante": True},
    "B3": {"n": 4, "tipo": "dj", "a": "101", "constante": False},
    "B4": {"n": 5, "tipo": "dj", "a": "0000", "constante": True},
    "B5": {"n": 7, "tipo": "dj", "a": "111111", "constante": False},
    # Bernstein-Vazirani
    "C1": {"n": 3, "tipo": "bv", "s": "01"},
    "C2": {"n": 2, "tipo": "bv", "s": "1"},
    "C3": {"n": 5, "tipo": "bv", "s": "1011"},
    "C4": {"n": 6, "tipo": "bv", "s": "10101"},
    "C5": {"n": 8, "tipo": "bv", "s": "1100110"},
    # Grover
    "D1": {"n": 2, "tipo": "grover", "marcadas": ["11"], "iters": 1},
    "D2": {"n": 2, "tipo": "grover", "marcadas": ["10"], "iters": 1},
    "D3": {"n": 3, "tipo": "grover", "marcadas": ["101"], "iters": 2},
    "D4": {"n": 4, "tipo": "grover", "marcadas": ["1010"], "iters": 3},
    "D5": {"n": 5, "tipo": "grover", "marcadas": ["11001"], "iters": 4},
    # QFT
    "E1": {"n": 2, "tipo": "qft", "swaps": True, "inversa": False},
    "E2": {"n": 2, "tipo": "qft", "swaps": False, "inversa": False},
    "E3": {"n": 3, "tipo": "qft", "swaps": True, "inversa": False},
    "E4": {"n": 4, "tipo": "qft", "swaps": True, "inversa": True},
    "E5": {"n": 6, "tipo": "qft", "swaps": True, "inversa": False},
    # Teleportación
    "F1": {"n": 3, "tipo": "teleport", "thetas": [math.pi / 3], "base_x": False},
    "F2": {"n": 3, "tipo": "teleport", "thetas": [2 * math.pi / 5], "base_x": False},
    "F3": {"n": 3, "tipo": "teleport", "thetas": [math.pi / 3], "base_x": True},
    "F4": {"n": 3, "tipo": "teleport", "thetas": [2 * math.pi / 5], "base_x": True},
    "F5": {"n": 9, "tipo": "teleport", "thetas": [0.4, 0.9, 1.3], "base_x": True},
    # Superdense coding
    "G1": {"n": 2, "tipo": "superdense", "msg": "00"},
    "G2": {"n": 2, "tipo": "superdense", "msg": "10"},
    "G3": {"n": 4, "tipo": "superdense", "msg": "1101"},
    "G4": {"n": 6, "tipo": "superdense", "msg": "011011"},
    "G5": {"n": 8, "tipo": "superdense", "msg": "10110100"},
    # QPE
    "H1": {"n": 3, "tipo": "qpe", "t": 2, "k": 1},
    "H2": {"n": 3, "tipo": "qpe", "t": 2, "k": 3},
    "H3": {"n": 4, "tipo": "qpe", "t": 3, "k": 5},
    "H4": {"n": 5, "tipo": "qpe", "t": 4, "k": 3},
    "H5": {"n": 7, "tipo": "qpe", "t": 6, "k": 45},
    # Variacional
    "I1": {"n": 1, "tipo": "variacional", "capas": 2},
    "I2": {"n": 2, "tipo": "variacional", "capas": 1},
    "I3": {"n": 3, "tipo": "variacional", "capas": 2},
    "I4": {"n": 4, "tipo": "variacional", "capas": 2},
    "I5": {"n": 6, "tipo": "variacional", "capas": 3},
    # QAOA-ZZ literal
    "J1": {"n": 2, "tipo": "qaoa_zz", "aristas": [(0, 1)], "gamma": 0.4, "beta": 0.3},
    "J2": {"n": 3, "tipo": "qaoa_zz", "aristas": [(0, 1), (1, 2)], "gamma": 0.4, "beta": 0.3},
    "J3": {"n": 4, "tipo": "qaoa_zz", "aristas": [(0, 1), (1, 2), (2, 3), (3, 0)], "gamma": 0.4, "beta": 0.3},
    "J4": {
        "n": 4,
        "tipo": "qaoa_zz",
        "aristas": [(0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3)],
        "gamma": 0.4,
        "beta": 0.3,
    },
    "J5": {
        "n": 6,
        "tipo": "qaoa_zz",
        "aristas": [(0, 1), (1, 2), (2, 3), (3, 4), (4, 5), (5, 0)],
        "gamma": 0.4,
        "beta": 0.3,
    },
}

_APIS_ELIMINADAS_IMPORT = {
    "execute": "API eliminada en Qiskit 2.x: `execute`",
    "Aer": "API eliminada en Qiskit 2.x: `from qiskit import Aer` (use `qiskit_aer`)",
}
_APIS_ELIMINADAS_ATTR = {
    "c_if": "API eliminada en Qiskit 2.x: `.c_if(...)` (use `with qc.if_test(...)`)",
    "bind_parameters": "API eliminada en Qiskit 2.x: `.bind_parameters(...)` (use `.assign_parameters(...)`)",
    "get_backend": "API eliminada en Qiskit 2.x: `Aer.get_backend(...)` (use `AerSimulator()`)",
}


def n_qubits_esperados(tarea: Tarea) -> int:
    """Devuelve el número de qubits desde la especificación sin llamar a construir()."""
    if tarea.id in _SPEC_BASE:
        return int(_SPEC_BASE[tarea.id]["n"])
    if tarea.id in METADATOS_EXTENDIDAS:
        return int(METADATOS_EXTENDIDAS[tarea.id]["n_qubits"])
    raise KeyError(f"sin especificación declarativa para {tarea.id}")


def verificar_estatico(
    codigo: str,
    *,
    permitir_medidas: bool = False,
    prohibir_simbolos: tuple[str, ...] = (),
    requerir_simbolo: str | None = None,
) -> Resultado:
    """Inspección estática por AST de APIs eliminadas de Qiskit 1.x y medidas."""
    try:
        arbol = ast.parse(codigo)
    except SyntaxError as e:
        return Resultado("estatica", False, f"error de sintaxis: {e.msg} (línea {e.lineno})")

    errores: list[str] = []
    simbolos_vistos: set[str] = set()

    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.ImportFrom):
            modulo = nodo.module or ""
            for alias in nodo.names:
                simbolos_vistos.add(alias.name)
                if modulo.startswith("qiskit") and alias.name in _APIS_ELIMINADAS_IMPORT:
                    errores.append(_APIS_ELIMINADAS_IMPORT[alias.name])
                if alias.name in prohibir_simbolos:
                    errores.append(f"símbolo obsoleto no permitido en esta tarea: `{alias.name}`")
        elif isinstance(nodo, ast.Import):
            for alias in nodo.names:
                simbolos_vistos.add(alias.name)
        elif isinstance(nodo, ast.Attribute):
            simbolos_vistos.add(nodo.attr)
            if nodo.attr in _APIS_ELIMINADAS_ATTR:
                if nodo.attr == "get_backend":
                    if isinstance(nodo.value, ast.Name) and nodo.value.id == "Aer":
                        errores.append(_APIS_ELIMINADAS_ATTR[nodo.attr])
                else:
                    errores.append(_APIS_ELIMINADAS_ATTR[nodo.attr])
            if not permitir_medidas and nodo.attr in ("measure", "measure_all", "measure_active"):
                errores.append(f"medida no permitida en el circuito: `.{nodo.attr}(...)`")
        elif isinstance(nodo, ast.Name):
            simbolos_vistos.add(nodo.id)
            if nodo.id == "execute":
                errores.append(_APIS_ELIMINADAS_IMPORT["execute"])
            if nodo.id in prohibir_simbolos:
                errores.append(f"símbolo obsoleto no permitido en esta tarea: `{nodo.id}`")

    if requerir_simbolo and requerir_simbolo not in simbolos_vistos:
        errores.append(f"la tarea requiere usar `{requerir_simbolo}` de Qiskit 2.x")

    if errores:
        return Resultado("estatica", False, "; ".join(dict.fromkeys(errores)))
    return Resultado("estatica", True, "comprobación estática aprobada")


# --- Utilidades matemáticas puras (sin circuitos de referencia) ---

def _dft(n: int, inversa: bool) -> np.ndarray:
    N = 2**n
    signo = -1 if inversa else 1
    j = np.arange(N)
    return np.exp(2j * np.pi * signo * np.outer(j, j) / N) / np.sqrt(N)


def _bit_reversal(n: int) -> np.ndarray:
    N = 2**n
    P = np.zeros((N, N), dtype=complex)
    for j in range(N):
        P[int(format(j, f"0{n}b")[::-1], 2), j] = 1.0
    return P


def _mat_ry(theta: float) -> np.ndarray:
    c, s = math.cos(theta / 2.0), math.sin(theta / 2.0)
    return np.array([[c, -s], [s, c]], dtype=complex)


def _mat_rz(theta: float) -> np.ndarray:
    return np.array(
        [[np.exp(-0.5j * theta), 0.0], [0.0, np.exp(0.5j * theta)]],
        dtype=complex,
    )


def _mat_rx(theta: float) -> np.ndarray:
    c, s = math.cos(theta / 2.0), -1j * math.sin(theta / 2.0)
    return np.array([[c, s], [s, c]], dtype=complex)


def _aplicar_1q(U: np.ndarray, g: np.ndarray, q: int, n: int) -> np.ndarray:
    """Multiplica a la izquierda por puerta 1-qubit `g` sobre el qubit `q` (little-endian Qiskit)."""
    dim = 1 << n
    paso = 1 << q
    out = U.copy()
    for base in range(0, dim, 2 * paso):
        for off in range(paso):
            i0 = base + off
            i1 = i0 + paso
            r0 = out[i0].copy()
            r1 = out[i1].copy()
            out[i0] = g[0, 0] * r0 + g[0, 1] * r1
            out[i1] = g[1, 0] * r0 + g[1, 1] * r1
    return out


def _aplicar_cx(U: np.ndarray, ctrl: int, tgt: int, n: int) -> np.ndarray:
    """Aplica CNOT(ctrl, tgt) a la izquierda de U en convención little-endian de Qiskit."""
    dim = 1 << n
    perm = np.arange(dim)
    for idx in range(dim):
        if (idx >> ctrl) & 1:
            perm[idx] = idx ^ (1 << tgt)
    return U[perm]


def _unitaria_variacional(n: int, capas: int) -> np.ndarray:
    U = np.eye(1 << n, dtype=complex)
    for capa in range(capas):
        for q in range(n):
            idx = capa * n + q + 1
            U = _aplicar_1q(U, _mat_ry(0.1 * idx), q, n)
            U = _aplicar_1q(U, _mat_rz(0.2 * idx), q, n)
        for q in range(n - 1):
            U = _aplicar_cx(U, q, q + 1, n)
    return U


def _unitaria_qaoa_zz(n: int, aristas: list[tuple[int, int]], gamma: float, beta: float) -> np.ndarray:
    dim = 1 << n
    H1 = np.array([[1.0, 1.0], [1.0, -1.0]], dtype=complex) / math.sqrt(2.0)
    U = np.eye(dim, dtype=complex)
    for q in range(n):
        U = _aplicar_1q(U, H1, q, n)
    zz = np.zeros(dim, dtype=float)
    for bits in range(dim):
        s = 0.0
        for i, j in aristas:
            zi = 1.0 if not ((bits >> i) & 1) else -1.0
            zj = 1.0 if not ((bits >> j) & 1) else -1.0
            s += zi * zj
        zz[bits] = s
    fase = np.exp(-1j * gamma * zz)
    U = fase[:, None] * U
    rx_m = _mat_rx(2.0 * beta)
    for q in range(n):
        U = _aplicar_1q(U, rx_m, q, n)
    return U


def _unitaria_qaoa_maxcut_canonico(
    n: int, aristas: list[tuple[int, int]], gammas: list[float], betas: list[float]
) -> np.ndarray:
    dim = 1 << n
    H1 = np.array([[1.0, 1.0], [1.0, -1.0]], dtype=complex) / math.sqrt(2.0)
    U = np.eye(dim, dtype=complex)
    for q in range(n):
        U = _aplicar_1q(U, H1, q, n)
    cortes = np.array(
        [sum(((bits >> i) & 1) != ((bits >> j) & 1) for i, j in aristas) for bits in range(dim)],
        dtype=float,
    )
    for gamma, beta in zip(gammas, betas):
        U = np.exp(-1j * gamma * cortes)[:, None] * U
        rx_m = _mat_rx(2.0 * beta)
        for q in range(n):
            U = _aplicar_1q(U, rx_m, q, n)
    return U


def _unitaria_n_local_m1(params: list[float]) -> np.ndarray:
    n = 3
    U = np.eye(1 << n, dtype=complex)
    for q in range(n):
        U = _aplicar_1q(U, _mat_ry(params[q]), q, n)
    U = _aplicar_cx(U, 0, 1, n)
    U = _aplicar_cx(U, 1, 2, n)
    for q in range(n):
        U = _aplicar_1q(U, _mat_ry(params[3 + q]), q, n)
    return U


def _unitaria_m2(params: list[float]) -> np.ndarray:
    n = 4
    U = np.eye(1 << n, dtype=complex)
    for q in range(n):
        U = _aplicar_1q(U, _mat_ry(params[q]), q, n)
        U = _aplicar_1q(U, _mat_rz(params[4 + q]), q, n)
    for q in range(n):
        U = _aplicar_cx(U, q, (q + 1) % n, n)
    return U


def _unitaria_n2_circular(params: list[float]) -> np.ndarray:
    """Unitaria analítica de n_local(4, ['ry', 'rz'], 'cx', reps=2, entanglement='circular')."""
    n = 4
    U = np.eye(1 << n, dtype=complex)
    for capa in range(3):
        base = 8 * capa
        for q in range(n):
            U = _aplicar_1q(U, _mat_ry(params[base + q]), q, n)
        for q in range(n):
            U = _aplicar_1q(U, _mat_rz(params[base + 4 + q]), q, n)
        if capa < 2:
            for ctrl, tgt in ((3, 0), (0, 1), (1, 2), (2, 3)):
                U = _aplicar_cx(U, ctrl, tgt, n)
    return U


def _ev_analitico_m4(aristas: list[tuple[int, int]], gamma: float, beta: float) -> float:
    U = _unitaria_qaoa_zz(4, aristas, gamma, beta)
    psi = U[:, 0]
    ev = 0.0
    for bits in range(16):
        prob = float(abs(psi[bits]) ** 2)
        zz = sum(
            (1.0 if not ((bits >> i) & 1) else -1.0) * (1.0 if not ((bits >> j) & 1) else -1.0)
            for i, j in aristas
        )
        ev += prob * zz
    return ev


def _simular_conteos(
    circuito: QuantumCircuit,
    *,
    seed: int,
    shots: int,
    medir_todo: bool = True,
    rotar_x: bool = False,
    noise_model=None,
) -> dict[str, int]:
    qc = circuito.copy()
    if rotar_x:
        qc.h(list(range(qc.num_qubits)))
    if medir_todo:
        qc.measure_all()
    kwargs = {"seed_simulator": seed}
    if noise_model is not None:
        kwargs["noise_model"] = noise_model
    sim = AerSimulator(**kwargs)
    if noise_model is not None or not any(i.operation.name == "if_else" for i in qc.data):
        compilado = transpile(qc, sim)
    else:
        compilado = qc
    brutos = sim.run(compilado, shots=shots).result().get_counts()
    # Normaliza separadores de múltiples registros clásicos si los hubiera.
    limpios: Counter[str] = Counter()
    for k, v in brutos.items():
        limpios[k.replace(" ", "")] += int(v)
    return dict(limpios)


def _marginalizar(conteos: dict[str, int], qubits: list[int], n_total: int) -> dict[str, int]:
    """Extrae la distribución marginal sobre `qubits` en convención little-endian (q_max ... q_min)."""
    out: Counter[str] = Counter()
    for bits, c in conteos.items():
        sub = "".join(bits[n_total - 1 - q] for q in reversed(qubits))
        out[sub] += c
    return dict(out)


def _probs_grover(n: int, marcadas_q: list[str], iters: int) -> dict[str, float]:
    """Probabilidades analíticas de Grover para k iteraciones y M estados marcados."""
    N = 1 << n
    M = len(marcadas_q)
    theta = math.asin(math.sqrt(M / N))
    p_total_marc = math.sin((2 * iters + 1) * theta) ** 2
    p_marc = p_total_marc / M
    p_otro = max(0.0, (1.0 - p_total_marc) / (N - M))
    claves_marc = {m[::-1] for m in marcadas_q}
    probs: dict[str, float] = {}
    for x in range(N):
        b = format(x, f"0{n}b")
        probs[b] = p_marc if b in claves_marc else p_otro
    return probs


def _probs_qpe_no_diadica(t: int, phi: float) -> dict[str, float]:
    N = 1 << t
    xs = np.arange(N, dtype=float)
    probs: dict[str, float] = {}
    for y in range(N):
        amp = np.sum(np.exp(2j * np.pi * xs * (phi - y / N))) / N
        probs[format(y, f"0{t}b")] = float(abs(amp) ** 2)
    s = sum(probs.values())
    return {k: v / s for k, v in probs.items()}


def _probs_paridad_x(n: int, impar: bool = False) -> dict[str, float]:
    """Distribución analítica en base X para (|0^n> ± |1^n>)/sqrt(2)."""
    N = 1 << n
    p = 1.0 / (1 << (n - 1))
    return {
        format(x, f"0{n}b"): p
        for x in range(N)
        if (x.bit_count() % 2 == (1 if impar else 0))
    }


def _verificar_bell_ghz(
    circuito: QuantumCircuit, n: int, psi_plus: bool, *, seed: int, shots: int, noise_model=None
) -> Resultado:
    alpha = alpha_bonferroni(2, ALPHA_PROGRAMA)
    if psi_plus:
        probs_z = {"01": 0.5, "10": 0.5}
    else:
        probs_z = {"0" * n: 0.5, "1" * n: 0.5}
    conteos_z = _simular_conteos(circuito, seed=seed, shots=shots, noise_model=noise_model)
    r_z = chi_cuadrado(conteos_z, probs_z, shots, alpha)
    if not r_z.aprobada:
        return Resultado("especificacion", False, f"fallo base Z (Bonferroni α={alpha:.4g}): {r_z.detalle}", r_z.valor)

    # Invariante en base X: tanto |Φ+> como |Ψ+> y |GHZ_n+> tienen soporte únicamente en paridad par.
    probs_x = _probs_paridad_x(n, impar=False)
    conteos_x = _simular_conteos(circuito, seed=seed + 101, shots=shots, rotar_x=True, noise_model=noise_model)
    r_x = chi_cuadrado(conteos_x, probs_x, shots, alpha)
    if not r_x.aprobada:
        return Resultado(
            "especificacion",
            False,
            f"fallo invariante de paridad en base X (Bonferroni α={alpha:.4g}): {r_x.detalle}",
            r_x.valor,
        )
    return Resultado(
        "especificacion",
        True,
        f"base Z y paridad base X aprobadas (Bonferroni α={alpha:.4g})",
        min(v for v in (r_z.valor, r_x.valor) if v is not None) if (r_z.valor is not None or r_x.valor is not None) else None,
    )


def _verificar_qft_con_metamorficas(
    circuito: QuantumCircuit, n: int, swaps: bool, inversa: bool
) -> Resultado:
    if any(i.operation.name == "measure" for i in circuito.data):
        return Resultado("especificacion", False, "el circuito contiene medidas")
    U_c = Operator(circuito).data
    U_spec = _dft(n, inversa)
    if not swaps:
        U_spec = _bit_reversal(n) @ U_spec

    # Propiedad metamórfica 1: QFT|0...0> = |+>^n (módulo fase global)
    col0 = U_c[:, 0]
    esperado0 = np.ones(1 << n, dtype=complex) / math.sqrt(1 << n)
    solap = np.vdot(esperado0, col0)
    fase0 = solap / abs(solap) if abs(solap) > 0 else 1.0
    dist0 = float(np.linalg.norm(col0 - fase0 * esperado0))
    if dist0 > TOL_IDEAL:
        return Resultado("especificacion", False, f"invariante metamórfico QFT|0>=|+>^n falló (dist={dist0:.3e})", dist0)

    # Propiedad metamórfica 2: U_c @ U_spec† = e^{iφ} I
    prod = U_c @ U_spec.conj().T
    r_inv = equivalencia_unitarias(prod, np.eye(1 << n, dtype=complex))
    if not r_inv.aprobada:
        return Resultado("especificacion", False, f"invariante QFT·IQFT=I falló: {r_inv.detalle}", r_inv.valor)

    r_eq = equivalencia_unitarias(U_spec, U_c)
    return Resultado("especificacion", r_eq.aprobada, f"DFT analítica + metamórficas: {r_eq.detalle}", r_eq.valor)


def verificar_especificacion(
    tarea: Tarea,
    circuito: QuantumCircuit,
    *,
    seed: int,
    shots: int = SHOTS_SPEC,
    noise_model=None,
) -> Resultado:
    """Verifica `circuito` únicamente frente a la especificación matemática de `tarea`."""
    n_esp = n_qubits_esperados(tarea)
    if circuito.num_qubits != n_esp:
        return Resultado(
            "especificacion",
            False,
            f"el circuito tiene {circuito.num_qubits} qubits; se esperaban {n_esp}",
        )

    tid = tarea.id
    try:
        # --- Tareas base A1..J5 ---
        if tid in _SPEC_BASE:
            sp = _SPEC_BASE[tid]
            tipo = sp["tipo"]
            if tipo in ("qft", "variacional", "qaoa_zz"):
                if any(i.operation.name == "measure" for i in circuito.data):
                    return Resultado("especificacion", False, "el circuito contiene medidas")
                if tipo == "qft":
                    return _verificar_qft_con_metamorficas(circuito, sp["n"], sp["swaps"], sp["inversa"])
                if tipo == "variacional":
                    U_spec = _unitaria_variacional(sp["n"], sp["capas"])
                else:
                    U_spec = _unitaria_qaoa_zz(sp["n"], sp["aristas"], sp["gamma"], sp["beta"])
                r = equivalencia_unitarias(U_spec, Operator(circuito).data)
                return Resultado("especificacion", r.aprobada, f"fórmula analítica: {r.detalle}", r.valor)

            if any(i.operation.name == "measure" for i in circuito.data):
                return Resultado("especificacion", False, "el circuito contiene medidas")

            if tipo == "bell_ghz":
                return _verificar_bell_ghz(circuito, sp["n"], sp["psi_plus"], seed=seed, shots=shots, noise_model=noise_model)

            conteos = _simular_conteos(circuito, seed=seed, shots=shots, noise_model=noise_model)

            if tipo == "dj":
                n_in = sp["n"] - 1
                marg = _marginalizar(conteos, list(range(n_in)), sp["n"])
                if sp["constante"]:
                    r = chi_cuadrado(marg, {"0" * n_in: 1.0}, shots, ALPHA_PROGRAMA)
                    return Resultado("especificacion", r.aprobada, f"DJ marginal constante: {r.detalle}", r.valor)
                if marg.get("0" * n_in, 0) > 0:
                    return Resultado(
                        "especificacion",
                        False,
                        f"DJ balanceada produjo estado prohibido {'0' * n_in} ({marg['0' * n_in]} conteos)",
                    )
                esperado = sp["a"][::-1]
                r = chi_cuadrado(marg, {esperado: 1.0}, shots, ALPHA_PROGRAMA)
                return Resultado("especificacion", r.aprobada, f"DJ marginal balanceada: {r.detalle}", r.valor)

            if tipo == "bv":
                s = sp["s"]
                n_in = len(s)
                marg = _marginalizar(conteos, list(range(n_in)), sp["n"])
                r = chi_cuadrado(marg, {s[::-1]: 1.0}, shots, ALPHA_PROGRAMA)
                return Resultado("especificacion", r.aprobada, f"BV marginal entrada: {r.detalle}", r.valor)

            if tipo == "grover":
                probs = _probs_grover(sp["n"], sp["marcadas"], sp["iters"])
                r = chi_cuadrado(conteos, probs, shots, ALPHA_PROGRAMA)
                return Resultado("especificacion", r.aprobada, f"Grover analítico: {r.detalle}", r.valor)

            if tipo == "teleport":
                thetas = sp["thetas"]
                base_x = sp["base_x"]
                k = len(thetas)
                alpha = alpha_bonferroni(k, ALPHA_PROGRAMA)
                p_min: float | None = None
                for j, th in enumerate(thetas):
                    receptor = 3 * j + 2
                    marg = _marginalizar(conteos, [receptor], sp["n"])
                    p0 = (1.0 + math.sin(th)) / 2.0 if base_x else math.cos(th / 2.0) ** 2
                    r = chi_cuadrado(marg, {"0": p0, "1": 1.0 - p0}, shots, alpha)
                    if not r.aprobada:
                        return Resultado(
                            "especificacion",
                            False,
                            f"teleportación receptor {receptor} falló (α={alpha:.4g}): {r.detalle}",
                            r.valor,
                        )
                    if r.valor is not None:
                        p_min = r.valor if p_min is None else min(p_min, r.valor)
                return Resultado(
                    "especificacion",
                    True,
                    f"teleportación marginal aprobada ({k} receptor(es), α={alpha:.4g})",
                    p_min,
                )

            if tipo == "superdense":
                msg = sp["msg"]
                k = len(msg) // 2
                # En cada pareja j: q_{2j}=b0=msg[2j+1], q_{2j+1}=b1=msg[2j].
                bits_q = []
                for j in range(k):
                    bits_q.append(msg[2 * j + 1])  # a = b0
                    bits_q.append(msg[2 * j])      # b = b1
                bitstring = "".join(reversed(bits_q))
                r = chi_cuadrado(conteos, {bitstring: 1.0}, shots, ALPHA_PROGRAMA)
                return Resultado("especificacion", r.aprobada, f"superdense analítico: {r.detalle}", r.valor)

            if tipo == "qpe":
                t_bits, k_val = sp["t"], sp["k"]
                alpha = alpha_bonferroni(2, ALPHA_PROGRAMA)
                marg_cnt = _marginalizar(conteos, list(range(t_bits)), sp["n"])
                esp_cnt = format(k_val, f"0{t_bits}b")
                r_cnt = chi_cuadrado(marg_cnt, {esp_cnt: 1.0}, shots, alpha)
                if not r_cnt.aprobada:
                    return Resultado("especificacion", False, f"QPE conteo falló: {r_cnt.detalle}", r_cnt.valor)
                marg_tgt = _marginalizar(conteos, [t_bits], sp["n"])
                r_tgt = chi_cuadrado(marg_tgt, {"1": 1.0}, shots, alpha)
                if not r_tgt.aprobada:
                    return Resultado("especificacion", False, f"QPE objetivo falló: {r_tgt.detalle}", r_tgt.valor)
                return Resultado("especificacion", True, f"QPE conteo y objetivo aprobados (α={alpha:.4g})")

        # --- Tareas extendidas K1..N4 ---
        if tid not in METADATOS_EXTENDIDAS:
            return Resultado("especificacion", False, f"sin especificación para {tid}")
        meta = METADATOS_EXTENDIDAS[tid]

        if tid == "K1":
            if any(i.operation.name == "measure" for i in circuito.data):
                return Resultado("especificacion", False, "el circuito contiene medidas")
            conteos = _simular_conteos(circuito, seed=seed, shots=shots, noise_model=noise_model)
            probs = _probs_grover(5, meta["marcadas"], meta["iteraciones"])
            r = chi_cuadrado(conteos, probs, shots, ALPHA_PROGRAMA)
            return Resultado("especificacion", r.aprobada, f"Grover multimarcado: {r.detalle}", r.valor)

        if tid == "K2":
            if any(i.operation.name == "measure" for i in circuito.data):
                return Resultado("especificacion", False, "el circuito contiene medidas")
            alpha = alpha_bonferroni(2, ALPHA_PROGRAMA)
            conteos = _simular_conteos(circuito, seed=seed, shots=shots, noise_model=noise_model)
            marg_cnt = _marginalizar(conteos, list(range(meta["t"])), 5)
            r_cnt = chi_cuadrado(marg_cnt, _probs_qpe_no_diadica(meta["t"], meta["phi"]), shots, alpha)
            if not r_cnt.aprobada:
                return Resultado("especificacion", False, f"QPE no diádica conteo falló: {r_cnt.detalle}", r_cnt.valor)
            marg_tgt = _marginalizar(conteos, [meta["t"]], 5)
            r_tgt = chi_cuadrado(marg_tgt, {"1": 1.0}, shots, alpha)
            if not r_tgt.aprobada:
                return Resultado("especificacion", False, f"QPE no diádica objetivo falló: {r_tgt.detalle}", r_tgt.valor)
            return Resultado("especificacion", True, f"QPE no diádica aprobada (Bonferroni α={alpha:.4g})", r_cnt.valor)

        if tid == "K3":
            if any(i.operation.name == "measure" for i in circuito.data):
                return Resultado("especificacion", False, "el circuito contiene medidas")
            U_spec = _unitaria_qaoa_maxcut_canonico(6, meta["aristas"], meta["gammas"], meta["betas"])
            r = equivalencia_unitarias(U_spec, Operator(circuito).data)
            return Resultado("especificacion", r.aprobada, f"QAOA-MaxCut canónico p=2: {r.detalle}", r.valor)

        if tid == "K4":
            if any(i.operation.name == "measure" for i in circuito.data):
                return Resultado("especificacion", False, "el circuito contiene medidas")
            conteos = _simular_conteos(circuito, seed=seed, shots=shots, noise_model=noise_model)
            r = chi_cuadrado(conteos, {meta["bitstring_esperado"]: 1.0}, shots, ALPHA_PROGRAMA)
            return Resultado("especificacion", r.aprobada, f"sumador reversible + descomputación: {r.detalle}", r.valor)

        if tid == "K5":
            if any(i.operation.name == "measure" for i in circuito.data):
                return Resultado("especificacion", False, "el circuito contiene medidas")
            conteos = _simular_conteos(circuito, seed=seed, shots=shots, noise_model=noise_model)
            probs = _probs_paridad_x(9, impar=True)
            r = chi_cuadrado(conteos, probs, shots, ALPHA_PROGRAMA)
            return Resultado("especificacion", r.aprobada, f"GHZ 9q paridad impar base X: {r.detalle}", r.valor)

        if tid in ("L1", "L2", "L3", "L4"):
            ops = [inst.operation.name for inst in circuito.data]
            if "if_else" not in ops:
                return Resultado("especificacion", False, "el circuito dinámico debe usar `with qc.if_test(...)` (`if_else`)")
            if "measure" not in ops or circuito.num_clbits < n_esp:
                return Resultado("especificacion", False, "el circuito dinámico requiere mediciones clásicas completas")
            conteos = _simular_conteos(circuito, seed=seed, shots=shots, medir_todo=False, noise_model=noise_model)
            if tid == "L2":
                marg = _marginalizar(conteos, [meta["receptor_bit"]], n_esp)
                p0 = math.cos(meta["theta"] / 2.0) ** 2
                r = chi_cuadrado(marg, {"0": p0, "1": 1.0 - p0}, shots, ALPHA_PROGRAMA)
                return Resultado("especificacion", r.aprobada, f"teleportación dinámica: {r.detalle}", r.valor)
            r = chi_cuadrado(conteos, meta["probs"], shots, ALPHA_PROGRAMA)
            return Resultado("especificacion", r.aprobada, f"circuito dinámico {tid}: {r.detalle}", r.valor)

        if tid == "M1":
            if any(i.operation.name == "measure" for i in circuito.data):
                return Resultado("especificacion", False, "el circuito contiene medidas")
            r = equivalencia_unitarias(_unitaria_n_local_m1(meta["parametros"]), Operator(circuito).data)
            return Resultado("especificacion", r.aprobada, f"n_local M1 analítico: {r.detalle}", r.valor)

        if tid == "M2":
            if any(i.operation.name == "measure" for i in circuito.data):
                return Resultado("especificacion", False, "el circuito contiene medidas")
            r = equivalencia_unitarias(_unitaria_m2(meta["parametros"]), Operator(circuito).data)
            return Resultado("especificacion", r.aprobada, f"ParameterVector M2 analítico: {r.detalle}", r.valor)

        if tid == "N1":
            return _verificar_qft_con_metamorficas(circuito, 4, swaps=True, inversa=False)

        if tid == "N2":
            if any(i.operation.name == "measure" for i in circuito.data):
                return Resultado("especificacion", False, "el circuito contiene medidas")
            r = equivalencia_unitarias(_unitaria_n2_circular(meta["parametros"]), Operator(circuito).data)
            return Resultado("especificacion", r.aprobada, f"n_local circular N2 analítico: {r.detalle}", r.valor)

        if tid in ("N3", "N4"):
            if any(i.operation.name == "measure" for i in circuito.data):
                return Resultado("especificacion", False, "el circuito transpilado no debe incluir medidas")
            permitidas = set(meta["basis_gates"]) | {"barrier"}
            aristas = {tuple(e) for e in meta["coupling_map"]} | {(e[1], e[0]) for e in meta["coupling_map"]}
            for inst in circuito.data:
                if inst.operation.name not in permitidas:
                    return Resultado(
                        "especificacion",
                        False,
                        f"compuerta fuera de la base objetivo {meta['basis_gates']}: {inst.operation.name}",
                    )
                if len(inst.qubits) == 2:
                    par = tuple(circuito.find_bit(q).index for q in inst.qubits)
                    if par not in aristas:
                        return Resultado(
                            "especificacion",
                            False,
                            f"compuerta de 2 qubits {par} viola el mapa de acoplamiento",
                        )
            return _verificar_bell_ghz(circuito, n_esp, False, seed=seed, shots=shots, noise_model=noise_model)

        return Resultado("especificacion", False, f"criterio no soportado para {tid}")
    except Exception as e:
        return Resultado("especificacion", False, f"error al verificar especificación: {e}")


def verificar_primitiva(tarea: Tarea, resultado_dict: dict) -> Resultado:
    """Verifica la salida JSON de tareas con Primitivas V2 (M3 y M4) sin circuito de referencia."""
    meta = METADATOS_EXTENDIDAS.get(tarea.id)
    if not meta or tarea.criterio != "primitiva":
        return Resultado("especificacion", False, f"{tarea.id} no es una tarea de primitiva V2")
    if meta["tipo_primitiva"] == "sampler":
        counts = resultado_dict.get("counts")
        if not isinstance(counts, dict) or not counts:
            return Resultado("especificacion", False, "build() debe devolver {'counts': dict}")
        norm = {str(k).replace(" ", ""): int(v) for k, v in counts.items()}
        r = chi_cuadrado(norm, meta["probs"], meta["shots"], ALPHA_PROGRAMA)
        return Resultado("especificacion", r.aprobada, f"StatevectorSampler V2: {r.detalle}", r.valor)
    if meta["tipo_primitiva"] == "estimator":
        if "ev" not in resultado_dict:
            return Resultado("especificacion", False, "build() debe devolver {'ev': float}")
        ev_obs = float(resultado_dict["ev"])
        ev_esp = _ev_analitico_m4(meta["aristas"], meta["gamma"], meta["beta"])
        err = abs(ev_obs - ev_esp)
        ok = err <= meta["tol"]
        return Resultado(
            "especificacion",
            ok,
            f"StatevectorEstimator V2: |{ev_obs:.6f} - {ev_esp:.6f}| = {err:.3e} (tol {meta['tol']:.0e})",
            err,
        )
    return Resultado("especificacion", False, f"tipo de primitiva desconocido: {meta['tipo_primitiva']}")


def verificar_codigo_especificacion(
    tarea: Tarea,
    codigo: str,
    *,
    seed: int,
    shots: int = SHOTS_SPEC,
    noise_model=None,
) -> Resultado:
    """Pipeline Nivel 1 completo: AST estático -> ejecución aislada -> oráculo de especificación."""
    from arnes.evaluador import ErrorCodigo, cargar_codigo, cargar_primitiva

    meta = METADATOS_EXTENDIDAS.get(tarea.id, {})
    permitir_medidas = tarea.criterio in ("dinamico", "primitiva")
    r_ast = verificar_estatico(
        codigo,
        permitir_medidas=permitir_medidas,
        prohibir_simbolos=tuple(meta.get("prohibir_simbolos", ())),
        requerir_simbolo=meta.get("requiere_simbolo"),
    )
    if not r_ast.aprobada:
        return r_ast

    if tarea.criterio == "primitiva":
        try:
            datos = cargar_primitiva(codigo)
        except ErrorCodigo as e:
            return Resultado("ejecucion", False, str(e))
        return verificar_primitiva(tarea, datos)

    try:
        circuito = cargar_codigo(codigo)
    except ErrorCodigo as e:
        return Resultado("ejecucion", False, str(e))
    return verificar_especificacion(tarea, circuito, seed=seed, shots=shots, noise_model=noise_model)
