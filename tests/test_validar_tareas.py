import csv
from pathlib import Path

from analisis.validar_tareas import generar_matriz, resumir

RAIZ = Path(__file__).resolve().parents[1]


def test_matriz_reproduce_las_comprobaciones_de_las_50_tareas():
    filas = generar_matriz()
    resumen = resumir(filas)

    assert len(filas) == 50
    assert resumen["categorias"] == 10
    assert resumen["Q_qubits"] == 50
    assert resumen["M_sin_medidas"] == 50
    assert resumen["U_unitaria"] == 15
    assert resumen["O_oraculo_pasa"] == 35
    assert resumen["P_sin_masa_nula"] == 35
    assert resumen["R_independiente"] == 5


def test_matriz_no_repite_ids_ni_inventa_representatividad():
    filas = generar_matriz()

    assert len({fila["id"] for fila in filas}) == 50
    assert {fila["id"] for fila in filas if fila["R_independiente"]} == {
        "E1", "E2", "E3", "E4", "E5"
    }


def test_csv_publicado_reproduce_la_matriz_generada():
    with (RAIZ / "analisis" / "matriz_mecanica_50.csv").open(
        newline="", encoding="utf-8"
    ) as archivo:
        publicada = list(csv.DictReader(archivo))

    generada = [
        {clave: "" if valor == "" else str(valor) for clave, valor in fila.items()}
        for fila in generar_matriz()
    ]
    assert publicada == generada
