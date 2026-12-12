"""Pruebas TDD del catálogo extendido (B3/B4: categorías K, L, M y N)."""

from __future__ import annotations

from collections import Counter

import pytest
from qiskit import QuantumCircuit

from arnes.evaluador import evaluar, evaluar_codigo
from arnes.verificacion_especificacion import (
    verificar_codigo_especificacion,
    verificar_especificacion,
)
from tareas.catalogo import TAREAS
from tareas.catalogo_extendido import (
    CATEGORIAS_EXTENDIDAS,
    METADATOS_EXTENDIDAS,
    TAREAS_EXTENDIDAS,
    catalogo_por_nombre,
    enunciado_tarea,
    por_id_extendida,
)


def test_catalogo_extendido_estructura_e_ids_disjuntos():
    assert 16 <= len(TAREAS_EXTENDIDAS) <= 20
    ids_ext = [t.id for t in TAREAS_EXTENDIDAS]
    assert len(ids_ext) == len(set(ids_ext))
    ids_base = {t.id for t in TAREAS}
    assert ids_base.isdisjoint(ids_ext)
    por_cat = Counter(t.categoria for t in TAREAS_EXTENDIDAS)
    assert set(por_cat) == set(CATEGORIAS_EXTENDIDAS)
    assert len(CATEGORIAS_EXTENDIDAS) == 4
    assert all(4 <= n <= 5 for n in por_cat.values())


def test_selector_de_catalogos_base_extendido_y_todos():
    assert len(catalogo_por_nombre("base")) == 50
    assert len(catalogo_por_nombre("extendido")) == len(TAREAS_EXTENDIDAS)
    assert len(catalogo_por_nombre("todos")) == 50 + len(TAREAS_EXTENDIDAS)
    with pytest.raises(ValueError):
        catalogo_por_nombre("inexistente")


def test_tareas_cat_k_son_mas_grandes_entre_5_y_9_qubits():
    cat_k = [t for t in TAREAS_EXTENDIDAS if t.id.startswith("K")]
    assert len(cat_k) >= 4
    for t in cat_k:
        assert 5 <= t.n_qubits <= 9, t.id


def test_tareas_cat_l_contienen_operaciones_dinamicas_if_else():
    cat_l = [t for t in TAREAS_EXTENDIDAS if t.id.startswith("L")]
    assert len(cat_l) >= 4
    for t in cat_l:
        assert t.criterio == "dinamico", t.id
        qc = t.construir()
        nombres = [inst.operation.name for inst in qc.data]
        assert "if_else" in nombres, f"{t.id} debe usar with qc.if_test(...)"
        assert "measure" in nombres, f"{t.id} debe incluir mediciones"


def test_tareas_cat_m_cubren_primitivas_v2_y_assign_parameters():
    cat_m = [t for t in TAREAS_EXTENDIDAS if t.id.startswith("M")]
    assert len(cat_m) >= 4
    criterios = {t.criterio for t in cat_m}
    assert "primitiva" in criterios
    for t in cat_m:
        assert t.id in METADATOS_EXTENDIDAS
        if t.criterio == "primitiva":
            codigo_ref = METADATOS_EXTENDIDAS[t.id]["codigo_referencia"]
            assert "StatevectorSampler" in codigo_ref or "StatevectorEstimator" in codigo_ref
            r = verificar_codigo_especificacion(t, codigo_ref, seed=42)
            assert r.aprobada, f"{t.id}: {r.detalle}"


def test_tareas_cat_n_cubren_sintesis_y_transpilacion_qiskit_2():
    cat_n = [t for t in TAREAS_EXTENDIDAS if t.id.startswith("N")]
    assert len(cat_n) >= 4
    transpiladas = [t for t in cat_n if t.criterio == "transpilado"]
    assert len(transpiladas) >= 2
    for t in transpiladas:
        meta = METADATOS_EXTENDIDAS[t.id]
        qc = t.construir()
        permitidas = set(meta["basis_gates"]) | {"barrier"}
        for inst in qc.data:
            assert inst.operation.name in permitidas, (t.id, inst.operation.name)
            if len(inst.qubits) == 2:
                par = tuple(qc.find_bit(q).index for q in inst.qubits)
                aristas = {tuple(e) for e in meta["coupling_map"]} | {
                    (e[1], e[0]) for e in meta["coupling_map"]
                }
                assert par in aristas, (t.id, par)


@pytest.mark.parametrize("tarea", TAREAS_EXTENDIDAS, ids=lambda t: t.id)
def test_todas_las_tareas_extendidas_pasan_verificacion_especificacion_y_referencia(tarea):
    assert f"{tarea.n_qubits} qubits" in enunciado_tarea(tarea)
    if tarea.criterio == "primitiva":
        codigo_ref = METADATOS_EXTENDIDAS[tarea.id]["codigo_referencia"]
        r_spec = verificar_codigo_especificacion(tarea, codigo_ref, seed=12345)
        r_ref = evaluar_codigo(tarea, codigo_ref, seed=12345)
        assert r_spec.aprobada, f"{tarea.id} spec: {r_spec.detalle}"
        assert r_ref.aprobada, f"{tarea.id} ref: {r_ref.detalle}"
    else:
        qc = tarea.construir()
        assert isinstance(qc, QuantumCircuit)
        r_spec = verificar_especificacion(tarea, qc, seed=12345)
        r_ref = evaluar(tarea, qc, seed=12345)
        assert r_spec.aprobada, f"{tarea.id} spec: {r_spec.detalle}"
        assert r_ref.aprobada, f"{tarea.id} ref: {r_ref.detalle}"


def test_por_id_extendida_resuelve_y_rechaza_desconocido():
    assert por_id_extendida("K1").id == "K1"
    with pytest.raises(KeyError):
        por_id_extendida("Z99")
