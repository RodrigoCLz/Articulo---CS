"""Pruebas TDD del verificador Nivel 1 derivado de la especificación (B2)."""

from __future__ import annotations

import pytest
from qiskit import QuantumCircuit

from arnes.heldout import evaluar_heldout_niveles
from arnes.verificacion_especificacion import (
    verificar_codigo_especificacion,
    verificar_especificacion,
    verificar_estatico,
)
from tareas.catalogo import TAREAS, Tarea, por_id


def _tarea_sin_referencia(t: Tarea) -> Tarea:
    """Clona metadatos de una tarea bloqueando cualquier llamada a construir()."""

    def _prohibido():
        raise AssertionError(f"Tier 1 no puede invocar tarea.construir() en {t.id}")

    return Tarea(
        id=t.id,
        categoria=t.categoria,
        tamano=t.tamano,
        criterio=t.criterio,
        enunciado=t.enunciado,
        construir=_prohibido,
    )


@pytest.mark.parametrize(
    "codigo,esperado",
    [
        ("from qiskit import execute\ndef build(): pass\n", "execute"),
        ("from qiskit import Aer\ndef build(): return Aer.get_backend('qasm_simulator')\n", "Aer"),
        ("def build():\n    qc.x(0).c_if(0, 1)\n    return qc\n", "c_if"),
        ("def build():\n    return qc.bind_parameters([0.1])\n", "bind_parameters"),
    ],
)
def test_verificacion_estatica_rechaza_apis_eliminadas_qiskit_1x(codigo, esperado):
    r = verificar_estatico(codigo)
    assert not r.aprobada
    assert esperado in r.detalle


def test_verificacion_estatica_rechaza_medidas_cuando_no_permitidas():
    codigo = (
        "from qiskit import QuantumCircuit\n"
        "def build():\n"
        "    qc = QuantumCircuit(2)\n"
        "    qc.h(0)\n"
        "    qc.measure_all()\n"
        "    return qc\n"
    )
    r = verificar_estatico(codigo, permitir_medidas=False)
    assert not r.aprobada
    assert "medida" in r.detalle.lower() or "measure" in r.detalle.lower()
    assert verificar_estatico(codigo, permitir_medidas=True).aprobada


@pytest.mark.parametrize("tarea", TAREAS, ids=lambda t: t.id)
def test_todas_las_50_tareas_base_pasan_tier1_sin_invocar_construir(tarea):
    qc_valido = tarea.construir()
    tarea_ciega = _tarea_sin_referencia(tarea)
    r = verificar_especificacion(tarea_ciega, qc_valido, seed=424242, shots=16384)
    assert r.aprobada, f"{tarea.id}: {r.detalle}"


def test_tier1_bell_detecta_error_de_fase_por_invariante_base_x_con_bonferroni():
    # (|00> - |11>)/sqrt(2) tiene misma distribución Z que (|00> + |11>)/sqrt(2),
    # pero falla el invariante de paridad en base X.
    t = _tarea_sin_referencia(por_id("A1"))
    qc_fase_mal = QuantumCircuit(2)
    qc_fase_mal.h(0)
    qc_fase_mal.z(0)
    qc_fase_mal.cx(0, 1)
    r = verificar_especificacion(t, qc_fase_mal, seed=7)
    assert not r.aprobada
    assert "X" in r.detalle or "paridad" in r.detalle.lower() or "probabilidad" in r.detalle.lower()


def test_tier1_deutsch_jozsa_usa_marginal_sin_dilucion_de_ancilla():
    # Constante f(x)=0 (B4) con ancilla en estado distinto sigue pasando si el registro de entrada es |0000>.
    t = _tarea_sin_referencia(por_id("B4"))
    qc_mal = QuantumCircuit(5)
    qc_mal.x(0)  # registro de entrada en |0001> != |0000>
    r_mal = verificar_especificacion(t, qc_mal, seed=7)
    assert not r_mal.aprobada

    qc_ok = QuantumCircuit(5)  # entrada |0000>, ancilla |0> (distinta de |->)
    r_ok = verificar_especificacion(t, qc_ok, seed=7)
    assert r_ok.aprobada, r_ok.detalle


def test_tier1_superdense_rechaza_bitstring_incorrecto_sin_referencia():
    t = _tarea_sin_referencia(por_id("G3"))
    qc_vacio = QuantumCircuit(4)
    r = verificar_especificacion(t, qc_vacio, seed=7)
    assert not r.aprobada
    assert "probabilidad esperada nula" in r.detalle


def test_tier1_teleportacion_comprueba_marginal_receptor_y_rechaza_angulo_malo():
    t = _tarea_sin_referencia(por_id("F3"))
    qc_mal = QuantumCircuit(3)  # receptor queda en |0>, P_X(0)=1 != (1+sin(pi/3))/2
    r = verificar_especificacion(t, qc_mal, seed=7)
    assert not r.aprobada


def test_tier1_qft_rechaza_sin_swaps_y_verifica_invariante_metamorfico():
    t_e1 = _tarea_sin_referencia(por_id("E1"))
    qc_e2 = por_id("E2").construir()
    r = verificar_especificacion(t_e1, qc_e2, seed=7)
    assert not r.aprobada


def test_tier1_variacional_y_qaoa_rechazan_parametro_erroneo():
    t_i2 = _tarea_sin_referencia(por_id("I2"))
    qc_i2_mal = QuantumCircuit(2)
    qc_i2_mal.ry(0.5, 0)
    assert not verificar_especificacion(t_i2, qc_i2_mal, seed=7).aprobada

    t_j2 = _tarea_sin_referencia(por_id("J2"))
    qc_j2_mal = QuantumCircuit(3)
    qc_j2_mal.h([0, 1, 2])
    assert not verificar_especificacion(t_j2, qc_j2_mal, seed=7).aprobada


def test_verificar_codigo_especificacion_bloquea_api_obsoleta_antes_de_ejecutar():
    t = _tarea_sin_referencia(por_id("A1"))
    codigo_viejo = (
        "from qiskit import QuantumCircuit, execute\n"
        "def build():\n"
        "    qc = QuantumCircuit(2)\n"
        "    qc.h(0); qc.cx(0, 1)\n"
        "    return qc\n"
    )
    r = verificar_codigo_especificacion(t, codigo_viejo, seed=7)
    assert not r.aprobada
    assert r.nombre == "estatica"
    assert "execute" in r.detalle


def test_heldout_niveles_reporta_spec_y_referencia_separados():
    codigo_ok = (
        "from qiskit import QuantumCircuit\n"
        "def build():\n"
        "    qc = QuantumCircuit(2)\n"
        "    qc.h(0)\n"
        "    qc.cx(0, 1)\n"
        "    return qc\n"
    )
    res = evaluar_heldout_niveles(por_id("A1"), codigo_ok)
    assert set(res.keys()) == {"spec", "referencia"}
    assert res["spec"].aprobada and res["referencia"].aprobada
    assert "cota superior" in res["referencia"].detalle.lower() or res["referencia"].nombre == "reservada"
