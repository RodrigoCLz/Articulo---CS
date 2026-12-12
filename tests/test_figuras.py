"""Pruebas del generador de figuras y de la verificación H1/H2/H3 desde los datos.

Cubren dos objetivos:
  1. La figura por categoría (Figura 3) ya no trunca la escala de color: empieza en 0.
  2. Las cifras de H1, H2 y H3 se recalculan desde los artefactos y se detecta la
     diferencia entre la agregación macro y la agregada (pooled) de H3.
"""

import csv
import json
from pathlib import Path

import pytest

from analisis.analizar_experimento import CONDICIONES, SALIDA_JSON, cargar, h3_datos
from analisis.figuras import (
    CAT_VMAX,
    CAT_VMIN,
    figura_categorias,
    figura_tasas,
    h3_agregaciones,
    tabla_h3,
    tex,
)

RAIZ = Path(__file__).resolve().parent.parent
CSV_EPISODIOS = RAIZ / "resultados" / "experimento" / "episodios.csv"


@pytest.fixture(scope="module")
def filas():
    return cargar(CSV_EPISODIOS)


@pytest.fixture(scope="module")
def res():
    return json.loads(SALIDA_JSON.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def h3():
    datos = h3_datos()
    assert datos is not None, "falta analisis/resultados_h3.json"
    return datos


# --- Figura 3: escala de color no truncada ---------------------------------


def test_escala_de_categoria_empieza_en_cero(filas, tmp_path):
    info = figura_categorias(filas, salida=tmp_path / "categorias.pdf")

    assert info["vmin"] == 0.0
    assert info["vmax"] == 1.0
    assert (CAT_VMIN, CAT_VMAX) == (0.0, 1.0)
    # El límite inferior no puede quedar por encima del mínimo real de los datos.
    assert info["matriz"].min() >= info["vmin"]
    assert info["matriz"].max() <= info["vmax"]
    assert (tmp_path / "categorias.pdf").read_bytes()[:4] == b"%PDF"


def test_matriz_de_categoria_reproduce_las_tasas(filas, tmp_path):
    info = figura_categorias(filas, salida=tmp_path / "categorias.pdf")
    matriz = info["matriz"]
    categorias_box = info["categorias"]

    assert matriz.shape == (len(categorias_box), len(CONDICIONES))
    # Recalculo independiente para tres celdas concretas.
    for categoria, condicion in (("qft", "A"), ("qft", "C"), ("bell_ghz", "B")):
        if categoria not in categorias_box:
            continue
        esperado = [
            int(r["resuelta_heldout"])
            for r in filas
            if r["categoria"] == categoria and r["condicion"] == condicion
        ]
        valor = matriz[categorias_box.index(categoria), CONDICIONES.index(condicion)]
        assert valor == pytest.approx(sum(esperado) / len(esperado))


def test_figura_tasas_no_trunca_el_eje_en_replay(filas, tmp_path, monkeypatch):
    import numpy as np
    import analisis.figuras as figuras

    monkeypatch.setattr(figuras, "FIG", tmp_path)
    ylim = figura_tasas(filas, np.random.default_rng(20261123))
    assert ylim[0] == 0.0
    assert ylim[1] >= 1.0


# --- H3: agregación macro frente a agregada (pooled) -----------------------


def test_h3_distingue_macro_de_pooled(h3):
    ag = h3_agregaciones(h3)

    assert ag["detectados"] == 458
    assert ag["no_equivalentes"] == 666
    assert ag["n_tareas"] == 50
    assert ag["mutantes"] == 730
    assert ag["equivalentes"] == 64
    assert ag["indeterminados"] == 18

    assert ag["macro"] == pytest.approx(0.6961538184038184)
    assert ag["pooled"] == pytest.approx(458 / 666)  # 0,6877
    # La diferencia es real y suficiente para cambiar el segundo decimal.
    assert abs(ag["macro"] - ag["pooled"]) > 0.008


def test_h3_reportado_es_el_macro_y_no_el_pooled(h3):
    """Documenta el error: el artículo cita 69,6 %, que es la media macro."""
    ag = h3_agregaciones(h3)

    assert ag["reportado"] == pytest.approx(ag["macro"], abs=1e-12)
    assert ag["reportado"] != pytest.approx(ag["pooled"], abs=1e-3)
    assert round(100 * ag["macro"], 1) == 69.6
    assert round(100 * ag["pooled"], 1) == 68.8


def test_tabla_h3_etiqueta_la_agregacion(h3, tmp_path):
    destino = tmp_path / "h3.tex"
    ag = tabla_h3(h3, salida=destino)
    texto = destino.read_text(encoding="utf-8")

    assert ag["macro"] == pytest.approx(h3["puntuacion_C"])
    assert "media macro por tarea" in texto
    assert "incluye 18 indeterminados" in texto
    assert "agregado por mutantes" in texto
    assert "0{,}688" in texto
    assert "0{,}696" in texto
    # El rótulo antiguo, que presentaba los 666 como todos "no equivalentes".
    assert "No equivalentes evaluados & 666" not in texto


# --- H1 y H2 recalculados desde los datos ----------------------------------


def _tasa_por_tarea(filas, condicion):
    tareas = sorted({r["tarea"] for r in filas})
    return {
        t: sum(int(r["resuelta_heldout"]) for r in filas
               if r["tarea"] == t and r["condicion"] == condicion) /
        sum(1 for r in filas if r["tarea"] == t and r["condicion"] == condicion)
        for t in tareas
    }


def test_h1_coincide_con_los_datos(filas, res):
    a, b, c = (_tasa_por_tarea(filas, x) for x in CONDICIONES)
    tareas = sorted(a)

    def dif(p, q):
        return sum(p[t] - q[t] for t in tareas) / len(tareas)

    pooled = res["pooled"]
    assert dif(c, b) == pytest.approx(pooled["C-B"]["media"], abs=1e-12)
    assert dif(c, a) == pytest.approx(pooled["C-A"]["media"], abs=1e-12)
    assert dif(b, a) == pytest.approx(pooled["B-A"]["media"], abs=1e-12)

    # Valores impresos en el artículo: la tabla de H1 se reproduce exactamente
    # con tex() sobre las medias pooled (sin redondeo intermedio).
    assert tex(pooled["C-B"]["media"], 4, signo=True) == "+0{,}0375"
    assert tex(pooled["C-A"]["media"], 4, signo=True) == "+0{,}0475"
    assert tex(pooled["B-A"]["media"], 4, signo=True) == "+0{,}0100"
    # La aparente discrepancia "0,047 frente a 0,048" del informe de revisión es
    # doble redondeo: primero 0,943/0,990 se publican redondeados, y al restarlos
    # sale 0,047. Sobre las medias sin redondear el valor es 0,0475.
    assert pooled["C-A"]["media"] == pytest.approx(0.0475)
    assert pooled["H1_apoyo"] is False

    # Redondeo al porcentaje: 3,75 se imprime como 3,7 por representación binaria,
    # mientras 4,75 se imprime como 4,8. Queda documentado, no es un error de datos.
    assert round(100 * pooled["C-B"]["media"], 1) in (3.7, 3.8)


def test_h2_coincide_con_los_datos(res):
    h2 = res["H2"]["agregado"]
    assert h2["razon"] == pytest.approx(1.0395558639833449)
    assert round(h2["razon"], 2) == 1.04
    assert h2["H2_apoyo"] is True
    # El criterio preregistrado es razón <= 2.
    assert h2["razon"] <= 2.0


def test_episodios_completos_y_condiciones_balanceadas():
    with open(CSV_EPISODIOS, newline="", encoding="utf-8") as f:
        filas = list(csv.DictReader(f))

    assert len(filas) == 1200
    for condicion in CONDICIONES:
        assert sum(1 for r in filas if r["condicion"] == condicion) == 400
    # B nunca reintentó: es la desviación que el artículo declara.
    assert max(int(r["iteraciones"]) for r in filas if r["condicion"] == "B") == 1


# --- Generalización Ronda 2: B_tok, C_spec, C_ref y 3+ modelos -------------


def test_figuras_y_tablas_soportan_condiciones_extendidas_y_tres_modelos(tmp_path, monkeypatch):
    import numpy as np
    import analisis.figuras as figuras
    from analisis.analizar_experimento import analizar, complementarias

    modelos = ("opencode-go/m1", "opencode-go/m2", "openai/m3")
    condiciones = ("A", "B", "B_tok", "C_spec", "C_ref")
    categorias = ("algoritmos_avanzados", "circuitos_dinamicos", "primitivas_v2", "sintesis_transpilacion")
    filas_ext = []
    llamadas = {}
    for t_idx in range(8):
        cat = categorias[t_idx % len(categorias)]
        tarea = f"K{t_idx + 1}"
        for m in modelos:
            for c in condiciones:
                for rep in range(4):
                    ok = 1 if (c in ("C_spec", "C_ref") or (t_idx + rep) % 2 == 0) else 0
                    filas_ext.append({
                        "tarea": tarea,
                        "categoria": cat,
                        "tamano": "grande",
                        "criterio": "distribucion",
                        "condicion": c,
                        "modelo": m,
                        "repeticion": str(rep),
                        "iteraciones": "2" if c.startswith("C") else "1",
                        "resuelta_bucle": str(ok),
                        "resuelta_heldout": str(ok),
                        "truncado": "0",
                        "tokens_total": "1400",
                        "coste_usd": "0.002",
                        "detalle_heldout": "ok" if ok else "fallo",
                    })
                    llamadas[(tarea, c, str(rep), m)] = {
                        "entrada": 300,
                        "salida": 700,
                        "razonamiento": 400,
                        "llamadas": 2 if c.startswith("C") else 1,
                    }

    figdir = tmp_path / "figuras"
    tabdir = tmp_path / "tablas"
    figdir.mkdir()
    tabdir.mkdir()
    monkeypatch.setattr(figuras, "FIG", figdir)
    monkeypatch.setattr(figuras, "TAB", tabdir)

    res_ext = analizar(filas_ext)
    comp_ext = complementarias(filas_ext, llamadas)
    rng = np.random.default_rng(20261123)

    ylim = figuras.figura_tasas(filas_ext, rng)
    assert ylim[0] == 0.0 and ylim[1] >= 1.0
    assert (figdir / "tasas.pdf").read_bytes()[:4] == b"%PDF"

    figuras.figura_diferencias(res_ext)
    assert (figdir / "diferencias.pdf").read_bytes()[:4] == b"%PDF"

    info_cat = figuras.figura_categorias(filas_ext, salida=figdir / "categorias.pdf")
    assert info_cat["condiciones"] == list(condiciones)
    assert info_cat["matriz"].shape == (4, 5)
    assert (figdir / "categorias.pdf").read_bytes()[:4] == b"%PDF"

    figuras.figura_tokens(llamadas)
    assert (figdir / "tokens.pdf").read_bytes()[:4] == b"%PDF"

    figuras.tabla_h1(res_ext)
    figuras.tabla_pass(comp_ext)
    figuras.tabla_costo(comp_ext)
    assert "C\\_spec" in (tabdir / "h1.tex").read_text(encoding="utf-8")
    assert "B\\_tok" in (tabdir / "pass.tex").read_text(encoding="utf-8")
    assert "C\\_ref" in (tabdir / "costo.tex").read_text(encoding="utf-8")
