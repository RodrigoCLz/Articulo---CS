"""Evaluador de circuitos candidatos (PREREGISTRO §8, B2).

El código del modelo se ejecuta en un subproceso con tiempo límite, para que un error o un
bucle infinito no afecte al arnés. Soporta:
- Nivel 2 (cota superior): comparación frente al circuito de referencia (`evaluar` /
  `evaluar_codigo` / `evaluar_codigo_referencia`).
- Nivel 1 (especificación): delegación a `arnes/verificacion_especificacion.py` sin invocar
  `tarea.construir()` (`evaluar_codigo_especificacion`).
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from qiskit import QuantumCircuit, qpy, transpile
from qiskit.quantum_info import Operator, Statevector
from qiskit_aer import AerSimulator

from arnes.verificacion import (
    ALPHA_PROGRAMA,
    Resultado,
    chi_cuadrado,
    equivalencia_unitarias,
)
from tareas.catalogo import Tarea

SHOTS = 8192
TIMEOUT_S = 60

_RUNNER = """
import sys
from qiskit import qpy
ns = {}
exec(sys.stdin.read(), ns)
with open(sys.argv[1], "wb") as f:
    qpy.dump(ns["build"](), f)
"""

_RUNNER_PRIMITIVA = """
import json, sys
ns = {}
exec(sys.stdin.read(), ns)
res = ns["build"]()
if not isinstance(res, dict):
    raise TypeError("build() debe devolver un dict serializable en JSON")
with open(sys.argv[1], "w", encoding="utf-8") as f:
    json.dump(res, f)
"""


class ErrorCodigo(Exception):
    pass


def cargar_codigo(codigo: str, timeout: int = TIMEOUT_S) -> QuantumCircuit:
    """Ejecuta `codigo` en un subproceso, llama a build() y devuelve el circuito."""
    with tempfile.TemporaryDirectory() as tmp:
        salida = Path(tmp) / "circuito.qpy"
        try:
            proc = subprocess.run(
                [sys.executable, "-c", _RUNNER, str(salida)],
                input=codigo,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as e:
            raise ErrorCodigo(f"tiempo límite de {timeout} s") from e
        if proc.returncode != 0:
            raise ErrorCodigo(proc.stderr.strip().splitlines()[-1] if proc.stderr.strip() else "error")
        with open(salida, "rb") as f:
            cargados = qpy.load(f)
    if len(cargados) != 1 or not isinstance(cargados[0], QuantumCircuit):
        raise ErrorCodigo("build() debe devolver un único QuantumCircuit")
    return cargados[0]


def cargar_primitiva(codigo: str, timeout: int = TIMEOUT_S) -> dict:
    """Ejecuta `codigo` de una tarea de Primitiva V2 en un subproceso y devuelve su dict JSON."""
    with tempfile.TemporaryDirectory() as tmp:
        salida = Path(tmp) / "primitiva.json"
        try:
            proc = subprocess.run(
                [sys.executable, "-c", _RUNNER_PRIMITIVA, str(salida)],
                input=codigo,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as e:
            raise ErrorCodigo(f"tiempo límite de {timeout} s") from e
        if proc.returncode != 0:
            raise ErrorCodigo(proc.stderr.strip().splitlines()[-1] if proc.stderr.strip() else "error")
        return json.loads(salida.read_text(encoding="utf-8"))


def _tiene_medidas(qc: QuantumCircuit) -> bool:
    return any(inst.operation.name == "measure" for inst in qc.data)


def _simulador(seed: int, noise_model=None) -> AerSimulator:
    if noise_model is None:
        return AerSimulator(seed_simulator=seed)
    return AerSimulator(seed_simulator=seed, noise_model=noise_model)


def evaluar(
    tarea: Tarea,
    circuito: QuantumCircuit,
    *,
    seed: int,
    shots: int = SHOTS,
    noise_model=None,
) -> Resultado:
    """Compara un circuito con la referencia de la tarea (Nivel 2 / cota superior).

    Criterio "unitaria": equivalencia de unitarias módulo fase global (tolerancia 1e-8).
    Criterio "distribucion": chi-cuadrado sobre conteos con AerSimulator y semilla `seed`.
    Criterios extendidos "dinamico" y "transpilado": comparación frente a referencia con
    comprobaciones estructurales requeridas.
    """
    ref = tarea.construir()
    if circuito.num_qubits != ref.num_qubits:
        return Resultado(
            "evaluacion", False,
            f"el circuito tiene {circuito.num_qubits} qubits; se esperaban {ref.num_qubits}",
        )
    try:
        if tarea.criterio == "unitaria":
            if _tiene_medidas(circuito):
                return Resultado("evaluacion", False, "el circuito contiene medidas")
            return equivalencia_unitarias(Operator(ref).data, Operator(circuito).data)

        if tarea.criterio == "dinamico":
            from arnes.verificacion_especificacion import verificar_especificacion

            return verificar_especificacion(tarea, circuito, seed=seed, shots=shots, noise_model=noise_model)

        if tarea.criterio == "transpilado":
            from tareas.catalogo_extendido import METADATOS_EXTENDIDAS

            if _tiene_medidas(circuito):
                return Resultado("evaluacion", False, "el circuito contiene medidas")
            meta = METADATOS_EXTENDIDAS[tarea.id]
            permitidas = set(meta["basis_gates"]) | {"barrier"}
            aristas = {tuple(e) for e in meta["coupling_map"]} | {(e[1], e[0]) for e in meta["coupling_map"]}
            for inst in circuito.data:
                if inst.operation.name not in permitidas:
                    return Resultado("evaluacion", False, f"compuerta fuera de base: {inst.operation.name}")
                if len(inst.qubits) == 2:
                    par = tuple(circuito.find_bit(q).index for q in inst.qubits)
                    if par not in aristas:
                        return Resultado("evaluacion", False, f"acoplamiento inválido: {par}")
            probs = Statevector(ref).probabilities_dict()
            medido = circuito.copy()
            medido.measure_all()
            sim = _simulador(seed, noise_model=noise_model)
            conteos = sim.run(transpile(medido, sim), shots=shots).result().get_counts()
            return chi_cuadrado(conteos, probs, shots, ALPHA_PROGRAMA)

        probs = Statevector(ref).probabilities_dict()
        medido = circuito.copy()
        medido.measure_all()
        sim = _simulador(seed, noise_model=noise_model)
        conteos = sim.run(transpile(medido, sim), shots=shots).result().get_counts()
        return chi_cuadrado(conteos, probs, shots, ALPHA_PROGRAMA)
    except Exception as e:
        return Resultado("evaluacion", False, f"error al evaluar: {e}")


def evaluar_codigo(
    tarea: Tarea,
    codigo: str,
    *,
    seed: int,
    shots: int = SHOTS,
    noise_model=None,
) -> Resultado:
    if tarea.criterio == "primitiva":
        from arnes.verificacion_especificacion import verificar_primitiva

        try:
            datos = cargar_primitiva(codigo)
        except ErrorCodigo as e:
            return Resultado("ejecucion", False, str(e))
        return verificar_primitiva(tarea, datos)
    try:
        circuito = cargar_codigo(codigo)
    except ErrorCodigo as e:
        return Resultado("ejecucion", False, str(e))
    return evaluar(tarea, circuito, seed=seed, shots=shots, noise_model=noise_model)


def evaluar_codigo_referencia(
    tarea: Tarea,
    codigo: str,
    *,
    seed: int,
    shots: int = SHOTS,
    noise_model=None,
) -> Resultado:
    """Verificación Nivel 2 explícitamente etiquetada como cota superior por referencia."""
    r = evaluar_codigo(tarea, codigo, seed=seed, shots=shots, noise_model=noise_model)
    return Resultado(r.nombre, r.aprobada, f"cota superior (referencia): {r.detalle}", r.valor)


def evaluar_codigo_especificacion(
    tarea: Tarea,
    codigo: str,
    *,
    seed: int,
    shots: int = SHOTS,
    noise_model=None,
) -> Resultado:
    """Verificación Nivel 1 derivada únicamente de la especificación (sin circuito de referencia)."""
    from arnes.verificacion_especificacion import verificar_codigo_especificacion

    return verificar_codigo_especificacion(tarea, codigo, seed=seed, shots=shots, noise_model=noise_model)


def mata_mutante(tarea: Tarea, mutante: QuantumCircuit, *, seed: int) -> bool:
    """Un mutante cuenta como detectado si la suite lo rechaza."""
    return not evaluar(tarea, mutante, seed=seed).aprobada
