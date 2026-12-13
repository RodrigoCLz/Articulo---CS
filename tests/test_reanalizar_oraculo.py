import csv
import json
import subprocess
import sys
from pathlib import Path

import pytest

from analisis.reanalizar_oraculo import combinar_replay
from analisis.sensibilidad_mixta import (
    atenuacion_no_colapsabilidad,
    datos as sensibilidad_datos,
    gee as sensibilidad_gee,
    lectura_sensibilidad,
    main as sensibilidad_main,
    mixta as sensibilidad_mixta,
    reconciliar_modelos,
    tabla_reconciliacion_latex,
)


def test_combinar_replay_conserva_metadatos_y_actualiza_veredicto():
    original = [{"tarea": "A1", "condicion": "A", "modelo": "m", "repeticion": "0",
                 "resuelta_heldout": "1", "detalle_heldout": "anterior", "tokens_total": "10"}]
    replay = [{"tarea": "A1", "condicion": "A", "modelo": "m", "repeticion": "0",
               "viejo": "1", "nuevo": "0", "detalle_nuevo": "rechazado"}]

    nuevas = combinar_replay(original, replay)

    assert nuevas == [{**original[0], "resuelta_heldout": "0", "detalle_heldout": "rechazado"}]
    assert original[0]["resuelta_heldout"] == "1"


def test_combinar_replay_conserva_truncados_como_no_resueltos():
    original = [{"tarea": "E4", "condicion": "C", "modelo": "m", "repeticion": "1",
                 "resuelta_heldout": "0", "detalle_heldout": "episodio truncado; no resuelto",
                 "truncado": "1"}]
    replay = [{"tarea": "E4", "condicion": "C", "modelo": "m", "repeticion": "1",
               "viejo": "0", "nuevo": "1", "detalle_nuevo": "aprobado"}]

    assert combinar_replay(original, replay) == original


@pytest.mark.parametrize("replay", [
    [],
    [{"tarea": "A1", "condicion": "A", "modelo": "m", "repeticion": "0",
      "viejo": "0", "nuevo": "1", "detalle_nuevo": "x"}],
])
def test_combinar_replay_rechaza_entradas_incompletas_o_inconsistentes(replay):
    original = [{"tarea": "A1", "condicion": "A", "modelo": "m", "repeticion": "0",
                 "resuelta_heldout": "1", "detalle_heldout": "anterior"}]
    with pytest.raises(ValueError):
        combinar_replay(original, replay)


def test_lectura_sensibilidad_no_afirma_confirmacion_con_ic_gee_cruzando_cero():
    lectura = lectura_sensibilidad(
        {"ic_lo": 0.645}, {"ic_lo": -0.047}, 0.073, 0.045,
    )
    assert "no confirma" in lectura
    assert "Ambos modelos confirman" not in lectura


def test_resultados_replay_integrados_respetan_truncamiento_y_tasas():
    raiz = Path(__file__).resolve().parent.parent
    exp = raiz / "resultados" / "experimento"
    with (exp / "episodios.csv").open(newline="", encoding="utf-8") as f:
        original = list(csv.DictReader(f))
    with (exp / "episodios_replay_veredictos.csv").open(newline="", encoding="utf-8") as f:
        veredictos = list(csv.DictReader(f))
    with (exp / "episodios_replay.csv").open(newline="", encoding="utf-8") as f:
        integrado = list(csv.DictReader(f))

    assert len(original) == len(veredictos) == len(integrado) == 1200
    assert combinar_replay(original, veredictos) == integrado
    tasas = {
        c: sum(int(r["resuelta_heldout"]) for r in integrado if r["condicion"] == c) / 400
        for c in ("A", "B", "C")
    }
    assert tasas == {"A": 0.8875, "B": 0.8925, "C": 0.93}
    assert sum(a["resuelta_heldout"] != b["resuelta_heldout"]
               for a, b in zip(original, integrado)) == 70

    resultados = json.loads((raiz / "analisis" / "resultados_experimento_replay.json").read_text())
    assert resultados["pooled"]["C-B"]["media"] == pytest.approx(tasas["C"] - tasas["B"])
    assert resultados["pooled"]["C-B"]["ic_lo"] > 0
    assert resultados["pooled"]["H1_apoyo"] is False


# --- B6: Sensibilidad generalizada y reconciliación Bootstrap/GEE/GLMM -----


def test_atenuacion_no_colapsabilidad_zeger_liang_albert():
    assert atenuacion_no_colapsabilidad(0.0) == pytest.approx(1.0)
    # Con sigma_u > 0 la atenuación marginal es estrictamente < 1
    att = atenuacion_no_colapsabilidad(2.5)
    assert 0.50 < att < 0.65


def test_sensibilidad_reproduce_replay_y_genera_reconciliacion_cli(tmp_path):
    raiz = Path(__file__).resolve().parent.parent
    csv_replay = raiz / "resultados" / "experimento" / "episodios_replay.csv"
    salida_md = tmp_path / "sensibilidad_replay_check.md"
    salida_json = tmp_path / "sensibilidad_replay_check.json"

    rc = sensibilidad_main([
        "--episodios", str(csv_replay),
        "--salida", str(salida_md),
        "--salida-json", str(salida_json),
    ])
    assert rc == 0
    assert salida_md.exists() and salida_json.exists()

    rec = json.loads(salida_json.read_text(encoding="utf-8"))
    # Reproducción exacta de las cifras históricas de sensibilidad_replay.md
    assert rec["glmm"]["coef_C_vs_B"] == pytest.approx(0.941, abs=0.002)
    assert rec["gee"]["coef_C_vs_B"] == pytest.approx(0.470, abs=0.002)
    assert rec["gee"]["p"] == pytest.approx(0.104, abs=0.002)
    assert rec["glmm"]["sigma_u"] > 1.0
    assert rec["no_colapsabilidad"]["atenuacion_zla"] < 0.7
    # El logit GLMM atenuado se acerca al logit marginal GEE
    assert abs(rec["no_colapsabilidad"]["coef_glmm_atenuado_marginal"] - rec["gee"]["coef_C_vs_B"]) < 0.15

    # La tabla de reconciliación compara los 4 estimadores
    metodos = [f["metodo"] for f in rec["filas_reconciliacion"]]
    assert any("pooled" in m.lower() for m in metodos)
    assert any("efecto fijo" in m.lower() for m in metodos)
    assert any("gee" in m.lower() for m in metodos)
    assert any("glmm" in m.lower() for m in metodos)

    texto_md = salida_md.read_text(encoding="utf-8")
    assert "no colapsabilidad" in texto_md.lower()
    assert "variacional" in texto_md.lower()
    tex_rec = tabla_reconciliacion_latex(rec)
    assert "\\begin{tabular}" in tex_rec and "GEE" in tex_rec and "GLMM" in tex_rec


def test_sensibilidad_soporta_condiciones_ronda2_y_tres_modelos():
    # 12 tareas × 3 modelos × 5 condiciones (A, B, B_tok, C_spec, C_ref) × 2 reps
    modelos = ("opencode-go/m1", "opencode-go/m2", "anthropic/m_grande")
    condiciones = ("A", "B", "B_tok", "C_spec", "C_ref")
    filas = []
    for t_idx in range(12):
        # Dificultad heterogénea entre tareas para asegurar convergencia del efecto aleatorio
        base_facil = t_idx < 6
        for m_idx, m in enumerate(modelos):
            for c in condiciones:
                for rep in range(2):
                    if c in ("C_spec", "C_ref"):
                        ok = 1 if (base_facil or (t_idx + m_idx + rep) % 3 != 0) else 0
                    elif c == "B_tok":
                        ok = 1 if (base_facil and rep == 0) or (t_idx % 4 == 0) else 0
                    else:
                        ok = 1 if (base_facil and (m_idx + rep) % 2 == 0) else 0
                    filas.append({
                        "tarea": f"K{t_idx + 1:02d}",
                        "categoria": "algoritmos_avanzados",
                        "tamano": "grande",
                        "criterio": "distribucion",
                        "condicion": c,
                        "modelo": m,
                        "repeticion": str(rep),
                        "iteraciones": "2" if c.startswith("C") else "1",
                        "resuelta_bucle": str(ok),
                        "resuelta_heldout": str(ok),
                        "truncado": "0",
                        "tokens_total": "1500",
                        "coste_usd": "0.002",
                        "detalle_heldout": "ok" if ok else "fallo",
                    })

    df = sensibilidad_datos(filas=filas)
    assert list(df["condicion"].cat.categories)[0] == "B_tok"
    assert set(df["condicion"].cat.categories) == set(condiciones)

    rec = reconciliar_modelos(filas)
    assert rec["referencia"] == "B_tok"
    assert rec["tratamiento"] == "C_spec"
    assert set(rec["gee"]["contrastes"].keys()) == {"A", "B", "C_spec", "C_ref"}
    assert set(rec["glmm"]["contrastes"].keys()) == {"A", "B", "C_spec", "C_ref"}
    assert len(rec["gee"]["efectos_modelo"]) == 2  # 3 modelos -> 2 contrastes de efecto fijo
    assert len(rec["glmm"]["efectos_modelo"]) == 2


def test_reanalizar_oraculo_cli_genera_artefactos_sin_colision_de_argumentos(tmp_path):
    raiz = Path(__file__).resolve().parent.parent
    salida = tmp_path / "replay_cli"
    proc = subprocess.run(
        [
            sys.executable, "-m", "analisis.reanalizar_oraculo",
            "--replay", str(raiz / "resultados" / "experimento" / "episodios_replay_veredictos.csv"),
            "--h3", str(raiz / "analisis" / "resultados_h3_replay.json"),
            "--output", str(salida),
        ],
        cwd=raiz,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert (salida / "resultados" / "experimento" / "episodios.csv").exists()
    assert (salida / "resultados" / "experimento" / "analisis.md").exists()
    assert (salida / "resultados" / "experimento" / "sensibilidad.md").exists()
    assert (salida / "analisis" / "resultados_experimento.json").exists()
    assert (salida / "paper" / "figuras" / "tasas.pdf").exists()
    h3_tex = (salida / "paper" / "tablas" / "h3.tex").read_text(encoding="utf-8")
    assert "0{,}915" in h3_tex
