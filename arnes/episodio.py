"""Episodio de una tarea en una condición (PREREGISTRO §3, §11, D-02, D-14, D-14b, B2, B4).

Condiciones soportadas:
- A: una pasada, sin retroalimentación.
- B: reintentos solo con error de ejecución; para al ejecutar con qubits correctos.
- B_tok: línea base de presupuesto igualado (B4); si falla la ejecución devuelve el error como B,
  y si ejecuta realiza autocrítica ciega sin ningún veredicto de pruebas ni oráculo.
- C_spec: reintentos con verificación Nivel 1 derivada de la especificación (sin referencia).
- C_ref: reintentos con verificación Nivel 2 por circuito de referencia (cota superior).
- C: alias retrocompatible de C_ref para el protocolo original.

Al terminar, todas las condiciones se evalúan con la suite reservada (`arnes/heldout.py`),
registrando tanto Nivel 1 (`spec`) como Nivel 2 (`referencia`).
Un episodio truncado (tope de tokens o contexto excedido) cuenta como no resuelto.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable

from arnes.cliente import ContextoExcedido, Registro, Transporte, llamar
from arnes.evaluador import (
    ErrorCodigo,
    cargar_codigo,
    cargar_primitiva,
    evaluar_codigo,
    evaluar_codigo_especificacion,
    evaluar_codigo_referencia,
)
from arnes.heldout import evaluar_heldout, evaluar_heldout_niveles
from arnes.verificacion import Resultado
from tareas.catalogo import Tarea
from tareas.catalogo_extendido import enunciado_tarea

CONDICIONES = ("A", "B", "C")
CONDICIONES_EXTENDIDAS = ("A", "B", "B_tok", "C_spec", "C_ref")
CONDICIONES_VALIDAS = ("A", "B", "B_tok", "C", "C_spec", "C_ref")
MAX_ITER = 5
_BLOQUE = re.compile(r"```(?:python)?\s*\n(.*?)```", re.S)


def extraer_codigo(texto: str) -> str:
    bloques = _BLOQUE.findall(texto)
    return bloques[-1] if bloques else texto


def _tiene_bloque_codigo(texto: str) -> bool:
    return bool(_BLOQUE.search(texto))


def _es_confirmacion_b_tok(texto: str) -> bool:
    return (not _tiene_bloque_codigo(texto)) and ("CONFIRMED" in texto.strip().upper())


@dataclass
class Episodio:
    tarea_id: str
    condicion: str
    modelo: str
    iteraciones: int = 0
    resuelta_bucle: bool = False
    truncado: bool = False
    resuelta_heldout: bool = False
    tokens_total: int = 0
    codigo_final: str = ""
    detalle_heldout: str = ""
    registros: list[Registro] = field(default_factory=list)
    resuelta_spec: bool = False
    detalle_spec: str = ""
    resuelta_ref: bool = False
    detalle_ref: str = ""
    latencia_ms_total: float = 0.0


def _retroalimentacion_b(tarea: Tarea, codigo: str) -> Resultado:
    if tarea.criterio == "primitiva":
        try:
            cargar_primitiva(codigo)
        except ErrorCodigo as e:
            return Resultado("ejecucion", False, f"el código falló al ejecutarse: {e}")
        return Resultado("ejecucion", True, "ejecución correcta")
    try:
        qc = cargar_codigo(codigo)
    except ErrorCodigo as e:
        return Resultado("ejecucion", False, f"el código falló al ejecutarse: {e}")
    if qc.num_qubits != tarea.n_qubits:
        return Resultado("ejecucion", False, f"el circuito tiene {qc.num_qubits} qubits; se esperaban {tarea.n_qubits}")
    return Resultado("ejecucion", True, "ejecución correcta")


def _prompt_autocritica_b_tok(base: str, codigo: str) -> str:
    return (
        f"{base}\n\nYour previous code executed without runtime errors. "
        "Independently inspect your own quantum circuit against the problem statement "
        "(gates, phases, qubit ordering, ancilla uncomputation, and Qiskit 2.x API). "
        f"Previous code:\n```python\n{codigo}\n```\n"
        "If you find any flaw, return the full revised build() in a single ```python block. "
        "If you are confident your circuit already meets every requirement, reply with the single word CONFIRMED."
    )


def ejecutar_episodio(
    tarea: Tarea,
    condicion: str,
    transporte: Transporte,
    modelo: str,
    *,
    tope_tokens: int,
    seed_bucle: int,
    max_iter: int = MAX_ITER,
    noise_model=None,
    modelos_permitidos: Iterable[str] | None = None,
) -> Episodio:
    if condicion not in CONDICIONES_VALIDAS:
        raise ValueError(condicion)
    ep = Episodio(tarea_id=tarea.id, condicion=condicion, modelo=modelo)
    base = enunciado_tarea(tarea)
    prompt = base
    limite = 1 if condicion == "A" else max_iter
    codigo_previo: str | None = None

    for it in range(limite):
        try:
            reg = llamar(transporte, modelo, prompt, modelos_permitidos=modelos_permitidos)
        except ContextoExcedido:
            ep.truncado = True
            break
        ep.registros.append(reg)
        ep.iteraciones += 1
        ep.tokens_total += reg.tokens_entrada + reg.tokens_salida + reg.tokens_razonamiento
        ep.latencia_ms_total = round(ep.latencia_ms_total + reg.latencia_ms, 3)

        if condicion == "B_tok" and it > 0 and ep.codigo_final and _es_confirmacion_b_tok(reg.respuesta):
            if ep.tokens_total > tope_tokens:
                ep.truncado = True
                break
            ep.resuelta_bucle = True
            break

        codigo = extraer_codigo(reg.respuesta)
        ep.codigo_final = codigo
        if ep.tokens_total > tope_tokens:
            ep.truncado = True
            break
        if condicion == "A":
            break

        if condicion == "B":
            r = _retroalimentacion_b(tarea, codigo)
            if r.aprobada:
                ep.resuelta_bucle = True
                break
        elif condicion == "B_tok":
            r = _retroalimentacion_b(tarea, codigo)
            if r.aprobada:
                if it == limite - 1 or (codigo_previo is not None and codigo.strip() == codigo_previo.strip()):
                    ep.resuelta_bucle = True
                    break
                codigo_previo = codigo
                prompt = _prompt_autocritica_b_tok(base, codigo)
                continue
        elif condicion == "C_spec":
            r = evaluar_codigo_especificacion(tarea, codigo, seed=seed_bucle, noise_model=noise_model)
            if r.aprobada:
                ep.resuelta_bucle = True
                break
        elif condicion == "C_ref":
            r = evaluar_codigo_referencia(tarea, codigo, seed=seed_bucle, noise_model=noise_model)
            if r.aprobada:
                ep.resuelta_bucle = True
                break
        else:  # "C" (alias retrocompatible de C_ref)
            r = evaluar_codigo(tarea, codigo, seed=seed_bucle, noise_model=noise_model)
            if r.aprobada:
                ep.resuelta_bucle = True
                break

        codigo_previo = codigo
        prompt = (
            f"{base}\n\nYour previous attempt failed this check: {r.detalle}\n"
            f"Previous code:\n```python\n{codigo}\n```\n"
            "Return the full corrected build() in a single ```python block."
        )

    if ep.truncado:
        ep.detalle_heldout = "episodio truncado; no resuelto"
        ep.detalle_spec = ep.detalle_heldout
        ep.detalle_ref = ep.detalle_heldout
        return ep
    if not ep.codigo_final:
        ep.detalle_heldout = "sin código"
        ep.detalle_spec = ep.detalle_heldout
        ep.detalle_ref = ep.detalle_heldout
        return ep

    niveles = evaluar_heldout_niveles(tarea, ep.codigo_final, noise_model=noise_model)
    final = evaluar_heldout(tarea, ep.codigo_final, noise_model=noise_model)
    ep.resuelta_heldout = final.aprobada
    ep.detalle_heldout = final.detalle
    ep.resuelta_spec = niveles["spec"].aprobada
    ep.detalle_spec = niveles["spec"].detalle
    ep.resuelta_ref = niveles["referencia"].aprobada
    ep.detalle_ref = niveles["referencia"].detalle
    return ep
