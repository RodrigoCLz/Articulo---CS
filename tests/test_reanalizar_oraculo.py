import csv
import json
from pathlib import Path

import pytest

from analisis.reanalizar_oraculo import combinar_replay
from analisis.sensibilidad_mixta import lectura_sensibilidad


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
