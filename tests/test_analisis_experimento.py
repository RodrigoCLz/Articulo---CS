import csv
import json
from pathlib import Path

import numpy as np
import pytest

from analisis.analizar_experimento import (
    CONDICIONES,
    UMBRAL_RRR,
    analizar,
    bootstrap_efecto_fijo_modelo,
    calcular_rrr,
    cargar,
    diagnostico_pass_k,
    holm,
    main as analizar_main,
    p_bootstrap,
    redactar,
    rrr_puntual,
    tabla_diagnostico_pass_k_latex,
    tabla_modelo_efecto_fijo_latex,
    tabla_rrr_latex,
)

RAIZ = Path(__file__).resolve().parent.parent
CSV_REPLAY = RAIZ / "resultados" / "experimento" / "episodios_replay.csv"
JSON_REPLAY = RAIZ / "analisis" / "resultados_experimento_replay.json"


def _construir_filas_sinteticas(
    *,
    modelos: tuple[str, ...],
    condiciones: tuple[str, ...],
    tasas_por_modelo_cond: dict[tuple[str, str], list[list[int]]],
    truncados: set[tuple[str, str, int, int]] | None = None,
) -> list[dict]:
    """Genera filas tipo episodios.csv con control exacto por tarea, modelo, condición y rep."""
    truncados = truncados or set()
    filas = []
    primera = next(iter(tasas_por_modelo_cond.values()))
    n_tareas = len(primera)
    for m in modelos:
        for c in condiciones:
            matriz = tasas_por_modelo_cond[(m, c)]
            for t_idx in range(n_tareas):
                tarea_id = f"T{t_idx + 1:02d}"
                for rep_idx, ok in enumerate(matriz[t_idx]):
                    es_trunc = (m, c, t_idx, rep_idx) in truncados
                    filas.append({
                        "tarea": tarea_id,
                        "categoria": "cat_a" if t_idx < n_tareas // 2 else "cat_b",
                        "tamano": "pequena",
                        "criterio": "distribucion" if t_idx % 2 == 0 else "equivalencia",
                        "condicion": c,
                        "modelo": m,
                        "repeticion": str(rep_idx),
                        "iteraciones": "2" if c.startswith("C") else "1",
                        "resuelta_bucle": str(ok),
                        "resuelta_heldout": "0" if es_trunc else str(ok),
                        "truncado": "1" if es_trunc else "0",
                        "tokens_total": str(1200 if c.startswith("C") else 1000),
                        "coste_usd": "0.001",
                        "detalle_heldout": "truncado" if es_trunc else ("ok" if ok else "fallo"),
                    })
    return filas


def test_holm_ajusta_en_orden_creciente():
    aj = holm({"a": 0.01, "b": 0.04})
    assert aj["a"] == pytest.approx(0.02)
    assert aj["b"] == pytest.approx(0.04)


def test_holm_no_supera_uno():
    assert holm({"a": 0.9, "b": 0.8})["a"] == 1.0


def test_p_bootstrap_centrado_en_cero_da_p_grande():
    d = np.array([-1.0, 1.0, -1.0, 1.0])
    boot = np.array([-0.5, 0.5, -0.2, 0.2])
    assert p_bootstrap(d, boot) == pytest.approx(1.0)


# --- B6: Modelo como efecto fijo e interacción modelo × condición ----------


def test_bootstrap_efecto_fijo_modelo_detecta_interaccion_y_conserva_pesos_iguales():
    # M1 mejora +0.50 en las 8 tareas; M2 no mejora (0.00).
    # Además M1 tiene 2 reps/tarea y M2 tiene 4 reps/tarea: el efecto fijo por modelo
    # debe promediar los estratos de modelo por igual (+0.25), sin sesgarse hacia M2.
    m1_b = [[0, 0] for _ in range(8)]
    m1_c = [[1, 0] for _ in range(8)]  # delta = +0.50 en todas las tareas
    m2_b = [[1, 0, 0, 0] for _ in range(8)]
    m2_c = [[1, 0, 0, 0] for _ in range(8)]  # delta = 0.00 en todas las tareas
    filas = _construir_filas_sinteticas(
        modelos=("m1", "m2"),
        condiciones=("B", "C"),
        tasas_por_modelo_cond={("m1", "B"): m1_b, ("m1", "C"): m1_c, ("m2", "B"): m2_b, ("m2", "C"): m2_c},
    )

    fe = bootstrap_efecto_fijo_modelo(filas, "C", "B", n_boot=2000)

    assert fe["delta_fe"] == pytest.approx(0.25)
    assert fe["ic_lo"] == pytest.approx(0.25)
    assert fe["ic_hi"] == pytest.approx(0.25)
    assert fe["p"] == pytest.approx(0.0)
    assert fe["por_modelo"]["m1"]["delta"] == pytest.approx(0.50)
    assert fe["por_modelo"]["m2"]["delta"] == pytest.approx(0.00)
    inter = fe["interaccion_modelo_condicion"]
    assert inter["interaccion_detectada"] is True
    contraste = inter["contrastes"]["m2 - m1"]
    assert contraste["diferencia"] == pytest.approx(-0.50)
    assert contraste["excluye_cero"] is True


def test_analizar_soporta_condiciones_ronda2_y_tres_modelos():
    # 6 tareas × 3 modelos × 5 condiciones (A, B, B_tok, C_spec, C_ref) × 2 reps
    modelos = ("m_peq1", "m_peq2", "m_grande")
    condiciones = ("A", "B", "B_tok", "C_spec", "C_ref")
    matriz_por_cond = {
        "A": [[1, 0], [0, 0], [1, 0], [0, 0], [1, 1], [0, 0]],
        "B": [[1, 0], [0, 0], [1, 0], [0, 0], [1, 1], [1, 0]],
        "B_tok": [[1, 0], [1, 0], [1, 0], [0, 0], [1, 1], [1, 0]],
        "C_spec": [[1, 1], [1, 1], [1, 1], [1, 0], [1, 1], [1, 1]],
        "C_ref": [[1, 1], [1, 1], [1, 1], [1, 1], [1, 1], [1, 1]],
    }
    datos = {(m, c): matriz_por_cond[c] for m in modelos for c in condiciones}
    filas = _construir_filas_sinteticas(
        modelos=modelos,
        condiciones=condiciones,
        tasas_por_modelo_cond=datos,
    )

    res = analizar(filas)

    assert res["condiciones"] == ["A", "B", "B_tok", "C_spec", "C_ref"]
    assert res["par_primario"] == "C_spec-B_tok"
    assert len(res["modelos"]) == 3
    assert res["analisis_primario"]["metodo"] == "bootstrap pareado sobre tareas"
    assert "C_spec-B_tok" in res["modelo_efecto_fijo"]
    assert "C_ref-B_tok" in res["modelo_efecto_fijo"]
    assert "C_spec-B_tok" in res["rrr"]
    assert len(res["modelo_efecto_fijo"]["C_spec-B_tok"]["interaccion_modelo_condicion"]["contrastes"]) == 3
    texto = redactar(res)
    assert "análisis primario" in texto.lower()
    assert "C_spec" in texto and "B_tok" in texto and "C_ref" in texto


# --- B3-metrics: RRR (headroom-relative error reduction) -------------------


def test_rrr_puntual_calcula_proporcion_y_maneja_techo_perfecto():
    assert rrr_puntual(0.95, 0.90) == pytest.approx(0.50)
    assert rrr_puntual(0.93, 0.8925) == pytest.approx(0.0375 / 0.1075)
    assert rrr_puntual(1.0, 1.0) is None
    assert rrr_puntual(0.9, 1.0) is None


def test_calcular_rrr_evalua_umbral_relativo_050():
    # B = 0.50 (4 de 8), C = 0.875 (7 de 8) => RRR = 0.375 / 0.50 = 0.75 >= 0.50
    b_mat = [[1, 0], [1, 0], [1, 0], [1, 0], [1, 0], [1, 0], [1, 0], [1, 0]]
    c_mat = [[1, 1], [1, 1], [1, 1], [1, 1], [1, 1], [1, 1], [1, 0], [1, 1]]
    filas = _construir_filas_sinteticas(
        modelos=("m1", "m2"),
        condiciones=("B", "C"),
        tasas_por_modelo_cond={("m1", "B"): b_mat, ("m1", "C"): c_mat, ("m2", "B"): b_mat, ("m2", "C"): c_mat},
    )

    rrr = calcular_rrr(filas, "C", "B", n_boot=2000)

    assert UMBRAL_RRR == pytest.approx(0.50)
    assert rrr["pooled"]["rrr"] == pytest.approx((15 / 16 - 0.50) / 0.50)
    assert rrr["pooled"]["ic_lo"] > 0
    assert rrr["pooled"]["RRR_apoyo"] is True
    assert rrr["modelo_efecto_fijo"]["rrr"] == pytest.approx(rrr["pooled"]["rrr"])
    assert rrr["modelo_efecto_fijo"]["RRR_apoyo"] is True


# --- B3-metrics: Diagnóstico pass@4 vs pass@1 ------------------------------


def test_diagnostico_pass_k_descompone_inversion_concentracion_vs_cobertura():
    # 4 tareas, 2 modelos, 2 reps/modelo => n=4 pooled.
    # T01: B=2/4, C=4/4 (concentración: ya resuelta en B, C sube pass@1 sin cambiar pass@4)
    # T02: B=2/4, C=4/4 (concentración)
    # T03: B=1/4, C=0/4 (pérdida total de cobertura bajo C: pass@4 cae de 1.0 a 0.0)
    # T04: B=4/4, C=4/4 (empate perfecto)
    # Resultado pooled: B pass@1 = 9/16 = 0.5625, C pass@1 = 12/16 = 0.75 (+0.1875),
    # pero B pass@4 = 4/4 = 1.000 mientras C pass@4 = 3/4 = 0.750 (-0.250)!
    m1_b = [[1, 0], [1, 0], [1, 0], [1, 1]]
    m2_b = [[1, 0], [1, 0], [0, 0], [1, 1]]
    m1_c = [[1, 1], [1, 1], [0, 0], [1, 1]]
    m2_c = [[1, 1], [1, 1], [0, 0], [1, 1]]
    filas = _construir_filas_sinteticas(
        modelos=("m1", "m2"),
        condiciones=("B", "C"),
        tasas_por_modelo_cond={("m1", "B"): m1_b, ("m2", "B"): m2_b, ("m1", "C"): m1_c, ("m2", "C"): m2_c},
    )

    diag = diagnostico_pass_k(filas, par_primario=("C", "B"), k_alto=4)
    ag = diag["por_ambito"]["agregado"]
    comp = ag["comparaciones"]["C-B"]

    assert ag["condiciones"]["B"]["resueltas_al_menos_una"] == 4
    assert ag["condiciones"]["C"]["resueltas_al_menos_una"] == 3
    assert ag["condiciones"]["C"]["tareas_fallo_total"] == ["T03"]
    assert ag["condiciones"]["B"]["resueltas_todas"] == 1
    assert ag["condiciones"]["C"]["resueltas_todas"] == 3

    assert comp["delta_pass_1"] == pytest.approx(0.75 - 0.5625)
    assert comp["delta_pass_k"] == pytest.approx(-0.25)
    assert comp["inversion_pass_k"] is True
    assert comp["tareas_concentracion"] == ["T01", "T02"]
    assert comp["aciertos_concentrados"] == 4
    assert comp["tareas_perdida_cobertura"] == ["T03"]

    # Identidad aditiva exacta de la descomposición de delta_pass_k
    suma = (
        comp["contribucion_pass_k_nueva_cobertura"]
        + comp["contribucion_pass_k_concentracion"]
        + comp["contribucion_pass_k_perdida_cobertura"]
        + comp["contribucion_pass_k_regresion_parcial"]
    )
    assert suma == pytest.approx(comp["delta_pass_k"], abs=1e-12)


# --- Reproducción exacta histórica + CLI + helpers LaTeX -------------------


def test_reproduccion_exacta_replay_y_nuevas_metricas_cli(tmp_path):
    historico = json.loads(JSON_REPLAY.read_text(encoding="utf-8"))
    salida_dir = tmp_path / "out_replay"
    rc = analizar_main([
        "--episodios", str(CSV_REPLAY),
        "--salida", str(salida_dir),
    ])
    assert rc == 0
    md_path = salida_dir / "analisis.md"
    json_path = salida_dir / "resultados_experimento.json"
    assert md_path.exists() and json_path.exists()

    nuevo = json.loads(json_path.read_text(encoding="utf-8"))
    # Reproducción exacta de las cifras históricas de replay
    for par in ("C-B", "C-A", "B-A"):
        for k, v in historico["pooled"][par].items():
            assert nuevo["pooled"][par][k] == pytest.approx(v, abs=1e-12)
    for m in historico["modelos"]:
        for par in ("C-B", "C-A", "B-A"):
            for k, v in historico["modelos"][m][par].items():
                assert nuevo["modelos"][m][par][k] == pytest.approx(v, abs=1e-12)
    assert nuevo["H2"]["agregado"]["razon"] == pytest.approx(historico["H2"]["agregado"]["razon"], abs=1e-12)

    # Nuevas métricas sobre replay
    fe = nuevo["modelo_efecto_fijo"]["C-B"]
    assert fe["delta_fe"] == pytest.approx(0.0375, abs=1e-12)
    assert fe["interaccion_modelo_condicion"]["interaccion_detectada"] is False

    rrr_cb = nuevo["rrr"]["C-B"]["pooled"]
    assert rrr_cb["rrr"] == pytest.approx(0.0375 / 0.1075, abs=1e-12)
    assert rrr_cb["RRR_apoyo"] is False

    comp_cb = nuevo["diagnostico_pass_k"]["por_ambito"]["agregado"]["comparaciones"]["C-B"]
    assert comp_cb["inversion_pass_k"] is True
    assert comp_cb["tareas_perdida_cobertura"] == ["G3"]
    assert nuevo["diagnostico_pass_k"]["por_ambito"]["agregado"]["condiciones"]["C"]["tareas_fallo_total"] == ["G3", "G5"]

    # Helpers LaTeX listos para incluir en manuscrito
    tex_fe = tabla_modelo_efecto_fijo_latex(nuevo)
    tex_rrr = tabla_rrr_latex(nuevo)
    tex_pk = tabla_diagnostico_pass_k_latex(nuevo["diagnostico_pass_k"])
    assert "\\begin{tabular}" in tex_fe and "Efecto fijo" in tex_fe
    assert "\\begin{tabular}" in tex_rrr and "RRR" in tex_rrr
    assert "\\begin{tabular}" in tex_pk and "pass@4" in tex_pk
