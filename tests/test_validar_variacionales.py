import csv
import re
from pathlib import Path

from analisis.validar_variacionales import generar_validaciones


ROOT = Path(__file__).resolve().parents[1]


def sin_ruido_numerico(fila: dict) -> dict:
    """Ignora la distancia de estado (ruido de punto flotante, ~1e-16), que varía entre plataformas."""
    return {k: re.sub(r"state distance=[0-9.eE+-]+", "state distance=<ε>", v) for k, v in fila.items()}


def test_validaciones_independientes_cubren_i1_a_j5():
    filas = generar_validaciones()
    assert [fila["id"] for fila in filas] == [
        "I1", "I2", "I3", "I4", "I5", "J1", "J2", "J3", "J4", "J5"
    ]
    assert all(fila["metodo_spec"] and fila["fuente"] for fila in filas)
    assert [fila["estado_spec"] for fila in filas] == ["PASS"] * 10
    assert [fila["estado_maxcut"] for fila in filas[:5]] == ["N/A"] * 5
    assert [fila["estado_maxcut"] for fila in filas[5:]] == ["FAIL"] * 5
    assert all("literal task" in fila["detalle_spec"].lower() for fila in filas[5:])
    assert all("sign" in fila["detalle_maxcut"].lower() for fila in filas[5:])
    assert all(fila["recomendacion_manuscrito"] for fila in filas[5:])


def test_csv_publicado_reproduce_las_validaciones():
    filas = generar_validaciones()
    with (ROOT / "analisis" / "validacion_variacionales_qaoa.csv").open(
        newline="", encoding="utf-8"
    ) as archivo:
        publicadas = list(csv.DictReader(archivo))
    assert [sin_ruido_numerico(f) for f in publicadas] == [sin_ruido_numerico(f) for f in filas]
