"""Pruebas TDD para B4 (B_tok), B1-infra (aislamiento, CLI, ruido) y B7 (telemetría/proveedores)."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path

import pytest

from arnes import transporte as T
from arnes.cliente import MODELOS, Registro, Respuesta, llamar
from arnes.episodio import CONDICIONES_EXTENDIDAS, CONDICIONES_VALIDAS, ejecutar_episodio
from arnes.experimento import SALIDA, correr_experimento, parse_args
from arnes.piloto import coste_llamada
from arnes.verificacion import construir_modelo_ruido
from tareas.catalogo import por_id
from tareas.catalogo_extendido import por_id_extendida

CODIGO_A1_OK = (
    "from qiskit import QuantumCircuit\n"
    "def build():\n"
    "    qc = QuantumCircuit(2)\n"
    "    qc.h(0)\n"
    "    qc.cx(0, 1)\n"
    "    return qc\n"
)
CODIGO_A1_MAL = (
    "from qiskit import QuantumCircuit\n"
    "def build():\n"
    "    qc = QuantumCircuit(2)\n"
    "    qc.h(0)\n"
    "    return qc\n"
)
CODIGO_A1_FASE_MAL = (
    "from qiskit import QuantumCircuit\n"
    "def build():\n"
    "    qc = QuantumCircuit(2)\n"
    "    qc.h(0)\n"
    "    qc.z(0)\n"
    "    qc.cx(0, 1)\n"
    "    return qc\n"
)
CODIGO_ROTO = "def build(:\n"


def _bloque(codigo: str) -> str:
    return f"```python\n{codigo}```\n"


class _FakeTransporte:
    def __init__(self, respuestas, tokens_entrada=200, tokens_salida=100, modelos_soportados=None):
        self.respuestas = list(respuestas)
        self.tokens_entrada = tokens_entrada
        self.tokens_salida = tokens_salida
        self.modelos_soportados = modelos_soportados
        self.envios = []

    def contar_tokens(self, modelo, prompt):
        return self.tokens_entrada

    def enviar(self, modelo, variante, prompt):
        self.envios.append((modelo, variante, prompt))
        texto = self.respuestas.pop(0) if len(self.respuestas) > 1 else self.respuestas[0]
        return Respuesta(
            texto=texto,
            tokens_entrada=self.tokens_entrada,
            tokens_salida=self.tokens_salida,
            modelo_resuelto=f"{modelo}-2026-12",
            latencia_ms=12.5,
            cabeceras_pasarela=(("x-gateway-version", "2.4.0"), ("server", "opencode-edge")),
        )


def test_condiciones_incluyen_b_tok_c_spec_y_c_ref():
    for c in ("A", "B", "B_tok", "C", "C_spec", "C_ref"):
        assert c in CONDICIONES_VALIDAS
    assert set(CONDICIONES_EXTENDIDAS) == {"A", "B", "B_tok", "C_spec", "C_ref"}


def test_b_tok_ejecuta_autocrítica_ciega_sin_veredicto_de_oraculo():
    # Intento 1: código ejecutable pero incorrecto; Intento 2: el modelo lo corrige sin veredicto;
    # Intento 3: el modelo responde CONFIRMED y se detiene sin sobrescribir el código válido.
    t = _FakeTransporte([_bloque(CODIGO_A1_MAL), _bloque(CODIGO_A1_OK), "CONFIRMED"])
    ep = ejecutar_episodio(
        por_id("A1"), "B_tok", t, MODELOS[0], tope_tokens=10**9, seed_bucle=7, max_iter=4
    )
    assert ep.iteraciones == 3
    assert ep.resuelta_heldout
    assert "CONFIRMED" not in ep.codigo_final
    # El sufijo de autocrítica no filtra veredicto del oráculo ni referencia.
    sufijo_critica = t.envios[1][2][len(t.envios[0][2]):].lower()
    assert "failed" not in sufijo_critica
    assert "chi2" not in sufijo_critica
    assert "reference" not in sufijo_critica
    assert "oracle" not in sufijo_critica


def test_b_tok_detiene_si_devuelve_codigo_identico_en_revision():
    t = _FakeTransporte([_bloque(CODIGO_A1_OK), _bloque(CODIGO_A1_OK)])
    ep = ejecutar_episodio(
        por_id("A1"), "B_tok", t, MODELOS[0], tope_tokens=10**9, seed_bucle=7, max_iter=4
    )
    assert ep.iteraciones == 2
    assert ep.resuelta_bucle and ep.resuelta_heldout


def test_cli_alias_c_se_mapea_a_c_ref_y_reanudacion_aislada(tmp_path: Path):
    args = parse_args(["--salida", str(tmp_path), "--condiciones", "A,C,C_spec"])
    assert args.condiciones == ("A", "C_ref", "C_spec")
    r1 = correr_experimento(
        tareas=[por_id("A1")],
        modelos=(MODELOS[0],),
        condiciones=args.condiciones,
        reps=1,
        salida=tmp_path,
        transporte_factory=lambda: _FakeTransporte([_bloque(CODIGO_A1_OK)]),
        log=lambda _: None,
    )
    assert r1["nuevos"] == 3 and r1["previos"] == 0
    r2 = correr_experimento(
        tareas=[por_id("A1")],
        modelos=(MODELOS[0],),
        condiciones=args.condiciones,
        reps=1,
        salida=tmp_path,
        transporte_factory=lambda: _FakeTransporte([_bloque(CODIGO_A1_OK)]),
        log=lambda _: None,
    )
    assert r2["nuevos"] == 0 and r2["previos"] == 3


def test_transporte_pluggable_anthropic_openrouter_y_clave_ausente(monkeypatch):
    class _Resp(io.BytesIO):
        def __init__(self, body: bytes, headers: dict[str, str]):
            super().__init__(body)
            self.headers = headers

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    tr = T.TransportePluggable()
    with pytest.raises(T.ClaveAusente):
        llamar(tr, "anthropic/claude-sonnet-4-6", "hola")

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-anth-key")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-or-key")
    monkeypatch.setenv("OPENCODE_GO_API_KEY", "test-go-key")

    def _open(req, timeout=None):
        if "anthropic" in req.full_url:
            body = {
                "model": "claude-sonnet-4-6-20261001",
                "content": [{"type": "text", "text": "OK-A"}],
                "usage": {"input_tokens": 10, "output_tokens": 4},
            }
            hdrs = {"anthropic-version": "2023-06-01", "x-request-id": "req_a"}
        elif "openrouter" in req.full_url:
            body = {
                "model": "anthropic/claude-opus-4",
                "choices": [{"message": {"content": "OK-OR"}}],
                "usage": {"prompt_tokens": 11, "completion_tokens": 5},
            }
            hdrs = {"server": "cloudflare", "cf-ray": "abc-123"}
        else:
            body = {
                "model": "gpt-6-pro-202612",
                "output_text": "OK-GO",
                "usage": {"input_tokens": 9, "output_tokens": 3},
            }
            hdrs = {"x-opencode-version": "go-3.1"}
        return _Resp(json.dumps(body).encode("utf-8"), hdrs)

    monkeypatch.setattr(T.urllib.request, "urlopen", _open)
    r_a = llamar(tr, "anthropic/claude-sonnet-4-6", "hola")
    assert r_a.respuesta == "OK-A" and r_a.modelo_resuelto == "claude-sonnet-4-6-20261001"
    assert r_a.cabeceras_pasarela["anthropic-version"] == "2023-06-01"

    r_or = llamar(tr, "openrouter/anthropic/claude-opus-4", "hola")
    assert r_or.respuesta == "OK-OR" and r_or.cabeceras_pasarela["cf-ray"] == "abc-123"

    r_go = llamar(tr, "opencode-go/gpt-6-pro", "hola")
    assert r_go.respuesta == "OK-GO" and r_go.cabeceras_pasarela["x-opencode-version"] == "go-3.1"


def test_b_tok_envia_error_de_ejecucion_si_falla_y_respeta_tope_de_tokens():
    t = _FakeTransporte([_bloque(CODIGO_ROTO), _bloque(CODIGO_A1_OK), "CONFIRMED"])
    ep = ejecutar_episodio(
        por_id("A1"), "B_tok", t, MODELOS[0], tope_tokens=10**9, seed_bucle=7, max_iter=4
    )
    assert ep.iteraciones == 3
    assert "previous attempt failed" in t.envios[1][2]
    assert ep.resuelta_heldout

    t_trunc = _FakeTransporte([_bloque(CODIGO_A1_MAL), _bloque(CODIGO_A1_OK)], tokens_entrada=3000, tokens_salida=2000)
    ep_trunc = ejecutar_episodio(
        por_id("A1"), "B_tok", t_trunc, MODELOS[0], tope_tokens=4000, seed_bucle=7, max_iter=4
    )
    assert ep_trunc.truncado and not ep_trunc.resuelta_heldout


def test_c_spec_usa_solo_especificacion_y_c_ref_etiqueta_cota_superior():
    # A1 con error de fase: C_spec lo rechaza en el bucle por invariante X y permite corregirlo.
    t_spec = _FakeTransporte([_bloque(CODIGO_A1_FASE_MAL), _bloque(CODIGO_A1_OK)])
    ep_spec = ejecutar_episodio(
        por_id("A1"), "C_spec", t_spec, MODELOS[0], tope_tokens=10**9, seed_bucle=7, max_iter=3
    )
    assert ep_spec.iteraciones == 2
    assert ep_spec.resuelta_bucle and ep_spec.resuelta_heldout and ep_spec.resuelta_spec

    t_ref = _FakeTransporte([_bloque(CODIGO_A1_MAL), _bloque(CODIGO_A1_OK)])
    ep_ref = ejecutar_episodio(
        por_id("A1"), "C_ref", t_ref, MODELOS[0], tope_tokens=10**9, seed_bucle=7, max_iter=3
    )
    assert ep_ref.iteraciones == 2
    assert "cota superior" in t_ref.envios[1][2].lower()
    assert ep_ref.resuelta_bucle and ep_ref.resuelta_heldout


def test_experimento_protege_directorio_historico_contra_mezcla():
    with pytest.raises(ValueError, match="históric|aislad"):
        correr_experimento(
            tareas=[por_id("A1")],
            condiciones=("A", "B_tok", "C_spec"),
            reps=1,
            salida=SALIDA,
            transporte_factory=lambda: _FakeTransporte([_bloque(CODIGO_A1_OK)]),
            log=lambda _: None,
        )


def test_experimento_cli_y_ejecucion_aislada_con_ruido_y_telemetria(tmp_path: Path):
    args = parse_args([
        "--salida", str(tmp_path),
        "--condiciones", "A,B_tok,C_spec",
        "--catalogo", "extendido",
        "--modelos", f"{MODELOS[0]},openai/gpt-5-large",
        "--reps", "1",
        "--ruido",
        "--p1-ruido", "0.001",
        "--p2-ruido", "0.01",
    ])
    assert args.condiciones == ("A", "B_tok", "C_spec")
    assert args.catalogo == "extendido"
    assert args.ruido is True
    assert args.p1_ruido == pytest.approx(0.001)
    assert args.p2_ruido == pytest.approx(0.01)

    res = correr_experimento(
        tareas=[por_id("A1"), por_id_extendida("K4")],
        modelos=(MODELOS[0],),
        condiciones=("A", "B_tok", "C_spec"),
        reps=1,
        salida=tmp_path,
        ruido=True,
        p1_ruido=0.0005,
        p2_ruido=0.005,
        transporte_factory=lambda: _FakeTransporte([_bloque(CODIGO_A1_OK), "CONFIRMED"]),
        log=lambda _: None,
    )
    assert res["nuevos"] == 6
    meta = json.loads((tmp_path / "metadatos.json").read_text(encoding="utf-8"))
    assert meta["ruido"] is True
    assert meta["condiciones"] == ["A", "B_tok", "C_spec"]
    assert "pasarela_cabeceras" in meta
    assert "modelos_resueltos" in meta

    llamadas = [json.loads(l) for l in (tmp_path / "llamadas.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(llamadas) >= 6
    assert llamadas[0]["modelo_resuelto"].startswith(MODELOS[0])
    assert llamadas[0]["latencia_ms"] > 0
    assert llamadas[0]["cabeceras_pasarela"]["x-gateway-version"] == "2.4.0"

    with open(tmp_path / "episodios.csv", encoding="utf-8") as f:
        filas = list(csv.DictReader(f))
    assert len(filas) == 6
    assert "resuelta_spec" in filas[0] and "resuelta_ref" in filas[0]


def test_transporte_pluggable_sanitiza_cabeceras_y_soporta_multiples_proveedores(monkeypatch):
    class _RespHeaders(io.BytesIO):
        def __init__(self, body: bytes, headers: dict[str, str]):
            super().__init__(body)
            self.headers = headers

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    capturas = []

    def _fake_open(req, timeout=None):
        capturas.append({
            "url": req.full_url,
            "headers": {k.lower(): v for k, v in req.header_items()},
            "body": json.loads(req.data.decode("utf-8")),
        })
        cuerpo = {
            "model": "gpt-5-large-2026-11",
            "choices": [{"message": {"content": "OK"}}],
            "usage": {"prompt_tokens": 15, "completion_tokens": 8},
        }
        resp_headers = {
            "x-gateway-version": "gw-1.2",
            "server": "cloudflare",
            "x-request-id": "req_123",
            "set-cookie": "session=SECRETO",
            "authorization": "Bearer SECRETO",
        }
        return _RespHeaders(json.dumps(cuerpo).encode("utf-8"), resp_headers)

    monkeypatch.setenv("OPENAI_API_KEY", "test-openai-key")
    monkeypatch.setattr(T.urllib.request, "urlopen", _fake_open)
    tr = T.TransportePluggable()
    reg = llamar(tr, "openai/gpt-5-large", "Reply OK")
    assert reg.modelo_resuelto == "gpt-5-large-2026-11"
    assert reg.latencia_ms >= 0.0
    assert reg.cabeceras_pasarela["x-gateway-version"] == "gw-1.2"
    assert reg.cabeceras_pasarela["x-request-id"] == "req_123"
    assert "set-cookie" not in reg.cabeceras_pasarela
    assert "authorization" not in reg.cabeceras_pasarela
    assert coste_llamada(reg) >= 0.0


def test_modelo_de_ruido_valida_rangos():
    nm = construir_modelo_ruido(0.001, 0.01)
    assert nm is not None
    with pytest.raises(ValueError):
        construir_modelo_ruido(-0.1, 0.01)


def test_experimento_mezcla_modelos_multi_cli_y_maneja_error_transporte(tmp_path: Path, monkeypatch):
    args = parse_args([
        "--salida", str(tmp_path),
        "--proveedor", "auto",
        "--condiciones", "A",
        "--modelos", "copilot/auto,opencode/deepseek-v4.1-flash-free",
        "--reps", "1",
    ])
    assert args.proveedor == "auto"
    assert args.modelos == ("copilot/auto", "opencode/deepseek-v4.1-flash-free")

    monkeypatch.setattr("arnes.experimento.version_copilot_cli", lambda: "GitHub Copilot CLI 1.0.121.")
    monkeypatch.setattr("arnes.experimento.version_opencode_cli", lambda: "1.19.6")

    class _MixtoTransporte:
        def acepta_modelo(self, modelo):
            return modelo.startswith(("copilot/", "opencode/"))

        def contar_tokens(self, modelo, prompt):
            return 100

        def enviar(self, modelo, variante, prompt):
            if modelo.startswith("opencode/"):
                raise T.ErrorTransporte("timeout transitorio opencode")
            return Respuesta(
                texto=_bloque(CODIGO_A1_OK),
                tokens_entrada=120,
                tokens_salida=40,
                modelo_resuelto="mai-code-2-flash",
                latencia_ms=500.0,
                cabeceras_pasarela=(("copilot_version", "1.0.121"),),
            )

    res = correr_experimento(
        tareas=[por_id("A1")],
        modelos=("copilot/auto", "opencode/deepseek-v4.1-flash-free"),
        condiciones=("A",),
        reps=1,
        salida=tmp_path,
        transporte_factory=_MixtoTransporte,
        log=lambda _: None,
    )
    # No aborta el lote: copilot/auto completa y el fallo transitorio de opencode queda contabilizado.
    assert res["nuevos"] == 1
    assert res["errores_transporte"] == 1
    meta = json.loads((tmp_path / "metadatos.json").read_text(encoding="utf-8"))
    assert meta["copilot_cli_version"] == "GitHub Copilot CLI 1.0.121."
    assert meta["opencode_cli_version"] == "1.19.6"
    assert meta["modelos_resueltos"]["copilot/auto"] == "mai-code-2-flash"
    with open(tmp_path / "episodios.csv", encoding="utf-8") as f:
        filas = list(csv.DictReader(f))
    assert len(filas) == 1 and filas[0]["modelo"] == "copilot/auto"


def test_experimento_paralelo_workers_tareas_y_tope_tokens(tmp_path: Path, monkeypatch):
    args = parse_args([
        "--salida", str(tmp_path),
        "--proveedor", "auto",
        "--catalogo", "base",
        "--tareas", "A1,A2",
        "--condiciones", "A,B",
        "--modelos", "codex/gpt-6-luna,copilot/auto",
        "--reps", "2",
        "--workers", "2",
        "--tope-tokens", "250000",
    ])
    assert args.workers == 2
    assert args.tareas == ("A1", "A2")
    assert args.tope_tokens == 250000

    monkeypatch.setattr("arnes.experimento.version_codex_cli", lambda: "codex-cli 0.174.0")
    monkeypatch.setattr("arnes.experimento.version_copilot_cli", lambda: "GitHub Copilot CLI 1.0.121.")
    monkeypatch.setattr("arnes.experimento.version_opencode_cli", lambda: "1.19.6")

    codigo_a2 = (
        "from qiskit import QuantumCircuit\n"
        "def build():\n"
        "    qc = QuantumCircuit(2)\n"
        "    qc.h(0)\n"
        "    qc.cx(0, 1)\n"
        "    qc.x(1)\n"
        "    return qc\n"
    )

    class _HighTokenTransporte:
        def acepta_modelo(self, modelo):
            return modelo.startswith(("codex/", "copilot/"))

        def contar_tokens(self, modelo, prompt):
            return 100

        def enviar(self, modelo, variante, prompt):
            # Simula sobrecarga de CLI (~40k tokens) que truncaría con 20k pero pasa con 250k.
            cod = codigo_a2 if "|01>" in prompt else CODIGO_A1_OK
            return Respuesta(
                texto=_bloque(cod),
                tokens_entrada=40_000,
                tokens_salida=200,
                modelo_resuelto=modelo.split("/", 1)[1],
                latencia_ms=25.0,
            )

    res = correr_experimento(
        catalogo="base",
        tareas_ids=args.tareas,
        modelos=args.modelos,
        condiciones=args.condiciones,
        reps=args.reps,
        salida=tmp_path,
        transporte_factory=_HighTokenTransporte,
        workers=args.workers,
        tope_tokens=args.tope_tokens,
        log=lambda _: None,
    )
    # 2 tareas × 2 modelos × 2 condiciones × 2 reps = 16 episodios sin truncar ni duplicar.
    assert res["nuevos"] == 16 and res["total"] == 16 and res["errores_transporte"] == 0
    meta = json.loads((tmp_path / "metadatos.json").read_text(encoding="utf-8"))
    assert meta["tope_tokens"] == 250000
    assert meta["codex_cli_version"] == "codex-cli 0.174.0"

    with open(tmp_path / "episodios.csv", encoding="utf-8") as f:
        filas = list(csv.DictReader(f))
    assert len(filas) == 16
    claves = {(r["tarea"], r["condicion"], r["modelo"], r["repeticion"]) for r in filas}
    assert len(claves) == 16
    assert all(r["truncado"] == "0" for r in filas)
    assert all(r["resuelta_heldout"] == "1" for r in filas)

    lineas_ll = (tmp_path / "llamadas.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lineas_ll) == 16
    for ln in lineas_ll:
        obj = json.loads(ln)
        assert obj["tokens_entrada"] == 40_000
