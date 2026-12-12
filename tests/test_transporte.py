import io
import json

import pytest

from arnes import transporte as T
from arnes.cliente import MODELOS, Registro
from arnes.piloto import PRECIOS, coste_llamada
from tareas.piloto import PILOTO
from tareas.catalogo import TAREAS


class Respuesta_fake(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def fake_urlopen(capturas, cuerpo):
    def _open(req, timeout=None):
        capturas.append({"url": req.full_url, "headers": {k.lower(): v for k, v in req.header_items()},
                         "body": json.loads(req.data.decode("utf-8"))})
        return Respuesta_fake(json.dumps(cuerpo).encode("utf-8"))
    return _open


def test_sin_clave_no_envia_nada(monkeypatch):
    monkeypatch.delenv(T.VAR_CLAVE, raising=False)
    with pytest.raises(T.ClaveAusente):
        T.TransporteOpenCodeGo().enviar(MODELOS[0], "medium", "hola")


def test_responses_envia_ruta_y_esfuerzo_medium(monkeypatch):
    monkeypatch.setenv(T.VAR_CLAVE, "clave-de-prueba")
    capturas = []
    cuerpo = {"output_text": "OK", "usage": {"input_tokens": 12, "output_tokens": 5,
              "output_tokens_details": {"reasoning_tokens": 3}, "input_tokens_details": {"cached_tokens": 0}}}
    monkeypatch.setattr(T.urllib.request, "urlopen", fake_urlopen(capturas, cuerpo))
    r = T.TransporteOpenCodeGo(sesion="ses_x").enviar(MODELOS[0], "medium", "hola")
    c = capturas[0]
    assert c["url"] == "https://opencode.ai/inference/go/openai/v1/responses"
    assert c["body"]["model"] == "gpt-6-luna"
    assert c["body"]["reasoning"] == {"effort": "medium"}
    assert "temperature" not in c["body"]
    assert c["headers"]["authorization"] == "Bearer clave-de-prueba"
    assert c["headers"]["x-opencode-session"] == "ses_x"
    assert c["headers"]["user-agent"] == T.USER_AGENT
    assert r.texto == "OK" and r.tokens_razonamiento == 3 and r.tokens_salida == 5
    assert r.parametros_ignorados == ("temperature",)


def test_messages_usa_adaptive_y_sin_temperature(monkeypatch):
    monkeypatch.setenv(T.VAR_CLAVE, "clave-de-prueba")
    capturas = []
    cuerpo = {"content": [{"type": "thinking", "thinking": "..."}, {"type": "text", "text": "OK"}],
              "usage": {"input_tokens": 7, "output_tokens": 9, "cache_read_input_tokens": 100,
                        "cache_creation_input_tokens": 4}}
    monkeypatch.setattr(T.urllib.request, "urlopen", fake_urlopen(capturas, cuerpo))
    r = T.TransporteOpenCodeGo().enviar(MODELOS[1], "medium", "hola")
    c = capturas[0]
    assert c["url"] == "https://opencode.ai/inference/go/anthropic/v1/messages"
    assert c["body"]["thinking"] == {"type": "adaptive"}
    assert c["body"]["output_config"] == {"effort": "medium"}
    assert "temperature" not in c["body"]
    assert c["headers"]["x-api-key"] == "clave-de-prueba"
    assert r.texto == "OK"
    assert r.tokens_cache_lectura == 100 and r.tokens_cache_escritura == 4
    assert r.parametros_ignorados == ("temperature",)


def test_error_http_se_reporta(monkeypatch):
    monkeypatch.setenv(T.VAR_CLAVE, "clave-de-prueba")

    def _falla(req, timeout=None):
        import urllib.error
        raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, io.BytesIO(b'{"error":"no"}'))
    monkeypatch.setattr(T.urllib.request, "urlopen", _falla)
    with pytest.raises(T.ErrorHTTP, match="HTTP 401"):
        T.TransporteOpenCodeGo().enviar(MODELOS[0], "medium", "hola")


def test_contar_tokens_es_conservador():
    t = T.TransporteOpenCodeGo()
    assert t.contar_tokens(MODELOS[0], "a" * 300) == 100


def _reg(modelo, ent, sal, lec=0, esc=0):
    return Registro(modelo, "medium", "t", "p", "r", ent, sal, 0, lec, esc)


def test_coste_tramo_base_y_alto_de_haiku():
    base = coste_llamada(_reg(MODELOS[1], 3000, 1500))
    assert base == pytest.approx((3000 * 0.10 + 1500 * 0.50) / 1e6)
    # Caso del registro de la sesión: 301 059 caché lectura, 334 escritura, 575 salida, 2 entrada.
    alto = coste_llamada(_reg(MODELOS[1], 2, 575, 301059, 334))
    assert alto == pytest.approx(0.0167, abs=0.0001)


def test_piloto_tiene_cinco_tareas_fuera_del_catalogo():
    ids_piloto = {t.id for t in PILOTO}
    ids_catalogo = {t.id for t in TAREAS}
    assert len(PILOTO) == 5
    assert ids_piloto.isdisjoint(ids_catalogo)


def test_version_copilot_cli_extrae_primera_linea_y_fallback(monkeypatch):
    class _Proc:
        def __init__(self, rc, out):
            self.returncode = rc
            self.stdout = out

    monkeypatch.setattr(T.shutil, "which", lambda name: "/usr/local/bin/copilot" if name == "copilot" else None)
    monkeypatch.setattr(
        T.subprocess,
        "run",
        lambda *a, **kw: _Proc(0, "GitHub Copilot CLI 1.0.121.\nRun 'copilot update' to check for updates.\n"),
    )
    assert T.version_copilot_cli() == "GitHub Copilot CLI 1.0.121."

    monkeypatch.setattr(T.subprocess, "run", lambda *a, **kw: (_ for _ in ()).throw(OSError("no bin")))
    assert T.version_copilot_cli() == "desconocida"


def test_copilot_cli_invocacion_aislada_y_parseo_jsonl_y_usage(monkeypatch):
    captura = {}

    class _Proc:
        returncode = 0
        stderr = ""
        stdout = "\n".join([
            json.dumps({"type": "session.start", "data": {"copilotVersion": "1.0.121"}}),
            json.dumps({
                "type": "assistant.message",
                "data": {
                    "model": "mai-code-2-flash",
                    "content": "```python\ndef build():\n    return None\n```",
                    "outputTokens": 5,
                    "requestId": "req_cop_99",
                },
            }),
            json.dumps({
                "type": "result",
                "exitCode": 0,
                "usage": {"premiumRequests": 1, "totalApiDurationMs": 852},
            }),
        ])

    def _fake_run(cmd, **kw):
        captura["cmd"] = list(cmd)
        captura["stdin"] = kw.get("stdin")
        idx_usage = cmd.index("--usage-output-file") + 1
        usage_path = cmd[idx_usage]
        usage_payload = {
            "currentModel": "mai-code-2-flash",
            "totalApiDurationMs": 852,
            "totalPremiumRequestCost": 1,
            "modelMetrics": {
                "mai-code-2-flash": {
                    "usage": {
                        "inputTokens": 3320,
                        "outputTokens": 5,
                        "cacheReadTokens": 120,
                        "cacheWriteTokens": 0,
                        "reasoningTokens": 14,
                    }
                }
            },
        }
        with open(usage_path, "w", encoding="utf-8") as f:
            json.dump(usage_payload, f)
        return _Proc()

    monkeypatch.setattr(T.shutil, "which", lambda name: "/usr/local/bin/copilot" if name == "copilot" else None)
    monkeypatch.setattr(T.subprocess, "run", _fake_run)

    tr = T.TransportePluggable()
    r = tr.enviar("copilot/auto", "medium", "Prepare Bell state")
    cmd = captura["cmd"]
    assert cmd[0] == "/usr/local/bin/copilot"
    assert captura["stdin"] == T.subprocess.DEVNULL
    assert "-C" in cmd
    assert cmd[cmd.index("--model") + 1] == "auto"
    assert "--no-custom-instructions" in cmd
    assert "--disable-builtin-mcps" in cmd
    assert "--no-ask-user" in cmd
    assert "--no-auto-update" in cmd
    assert "--sync-session=off" in cmd
    assert cmd[cmd.index("--available-tools") + 1] == ""
    assert cmd[cmd.index("--output-format") + 1] == "json"
    assert "--reasoning-effort" not in cmd
    for srv in ("codegraph", "context7", "engram"):
        pares = [(cmd[i], cmd[i + 1]) for i in range(len(cmd) - 1) if cmd[i] == "--disable-mcp-server"]
        assert ("--disable-mcp-server", srv) in pares
    prompt_arg = cmd[cmd.index("-p") + 1]
    assert "SISTEMA:" in prompt_arg and "USUARIO:" in prompt_arg and "Prepare Bell state" in prompt_arg

    assert "def build()" in r.texto
    assert r.modelo_resuelto == "mai-code-2-flash"
    assert r.tokens_entrada == 3320
    assert r.tokens_salida == 5
    assert r.tokens_razonamiento == 14
    assert r.tokens_cache_lectura == 120
    assert r.latencia_ms == 852
    hdrs = dict(r.cabeceras_pasarela)
    assert hdrs["copilot_version"] == "1.0.121"
    assert hdrs["request_id"] == "req_cop_99"
    assert hdrs["premium_requests"] == "1"


def test_copilot_cli_error_salida_no_cero_lanza_error_transporte(monkeypatch):
    class _ProcFail:
        returncode = 1
        stdout = ""
        stderr = "auth failure"

    monkeypatch.setattr(T.shutil, "which", lambda name: "/usr/local/bin/copilot" if name == "copilot" else None)
    monkeypatch.setattr(T.subprocess, "run", lambda *a, **kw: _ProcFail())
    tr = T.TransportePluggable()
    with pytest.raises(T.ErrorTransporte, match="copilot"):
        tr.enviar("copilot/auto", "medium", "hola")


def test_copilot_cli_incluye_reasoning_effort_solo_en_modelos_no_auto(monkeypatch):
    comandos = []

    class _Proc:
        returncode = 0
        stderr = ""
        stdout = "\n".join([
            json.dumps({"type": "assistant.message", "data": {"model": "gpt-5", "content": "ok"}}),
            json.dumps({"type": "result", "exitCode": 0}),
        ])

    def _fake_run(cmd, **kw):
        comandos.append(list(cmd))
        return _Proc()

    monkeypatch.setattr(T.shutil, "which", lambda name: "/usr/local/bin/copilot" if name == "copilot" else None)
    monkeypatch.setattr(T.subprocess, "run", _fake_run)

    tr = T.TransportePluggable()
    tr.enviar("copilot/auto", "medium", "p1")
    tr.enviar("copilot/gpt-5", "medium", "p2")

    assert "--reasoning-effort" not in comandos[0]
    assert comandos[1][comandos[1].index("--reasoning-effort") + 1] == "medium"


def test_opencode_cli_parsea_eventos_json_y_tokens(monkeypatch):
    captura = {}

    class _Proc:
        returncode = 0
        stderr = ""
        stdout = "\n".join([
            json.dumps({"type": "text", "part": {"text": "```python\ndef build():\n    return 1\n```"}}),
            json.dumps({
                "type": "step_finish",
                "part": {
                    "modelID": "big-pickle-2026",
                    "tokens": {
                        "input": 420,
                        "output": 35,
                        "reasoning": 12,
                        "cache": {"read": 10, "write": 0},
                    },
                },
            }),
        ])

    def _fake_run(cmd, **kw):
        captura["cmd"] = list(cmd)
        return _Proc()

    monkeypatch.setattr(T, "_resolver_opencode_binario", lambda: "/home/bunuelo/.opencode/bin/opencode")
    monkeypatch.setattr(T.subprocess, "run", _fake_run)
    monkeypatch.setattr(T, "version_opencode_cli", lambda: "1.19.6")

    tr = T.TransportePluggable()
    r = tr.enviar("opencode/big-pickle", "medium", "Prepare Bell")
    cmd = captura["cmd"]
    assert cmd[0] == "/home/bunuelo/.opencode/bin/opencode"
    assert cmd[1] == "run"
    assert "--format" in cmd and cmd[cmd.index("--format") + 1] == "json"
    assert "--pure" in cmd
    assert cmd[cmd.index("--model") + 1] == "opencode/big-pickle"
    assert cmd[-1].startswith(T._DIRECTIVA_SIN_HERRAMIENTAS)
    assert "Prepare Bell" in cmd[-1]
    assert "def build()" in r.texto
    assert r.tokens_entrada == 420
    assert r.tokens_salida == 35
    assert r.tokens_razonamiento == 12
    assert r.tokens_cache_lectura == 10
    assert r.modelo_resuelto == "big-pickle-2026"
    assert dict(r.cabeceras_pasarela)["opencode_version"] == "1.19.6"


def test_enrutamiento_multi_cli_por_prefijo(monkeypatch):
    llamados = []

    def _fake_copilot(self, nombre, variante, prompt):
        llamados.append(("copilot", nombre))
        return T.Respuesta(texto="OK-COP", tokens_entrada=10, tokens_salida=2, modelo_resuelto="mai-code-2-flash")

    def _fake_opencode(self, modelo, variante, prompt):
        llamados.append(("opencode", modelo))
        return T.Respuesta(texto="OK-OC", tokens_entrada=10, tokens_salida=2, modelo_resuelto="big-pickle")

    def _fake_go(self, modelo, variante, prompt):
        llamados.append(("opencode-go", modelo))
        return T.Respuesta(texto="OK-GO", tokens_entrada=10, tokens_salida=2, modelo_resuelto="gpt-6-luna")

    monkeypatch.setattr(T.TransportePluggable, "_enviar_copilot_cli", _fake_copilot)
    monkeypatch.setattr(T.TransportePluggable, "_enviar_opencode_cli", _fake_opencode)
    monkeypatch.setattr(T.TransporteOpenCodeGo, "enviar", _fake_go)

    tr = T.TransportePluggable()
    assert tr.acepta_modelo("copilot/auto")
    assert tr.acepta_modelo("opencode/big-pickle")
    assert tr.acepta_modelo("opencode-go/gpt-6-luna")
    assert tr.enviar("copilot/auto", "medium", "p").texto == "OK-COP"
    assert tr.enviar("opencode/big-pickle", "medium", "p").texto == "OK-OC"
    assert tr.enviar("opencode-go/gpt-6-luna", "medium", "p").texto == "OK-GO"
    assert llamados == [
        ("copilot", "auto"),
        ("opencode", "opencode/big-pickle"),
        ("opencode-go", "opencode-go/gpt-6-luna"),
    ]


def test_opencode_cli_desactiva_mcps_y_usa_devnull_y_suma_steps(monkeypatch, tmp_path):
    cfg_dir = tmp_path / ".config" / "opencode"
    cfg_dir.mkdir(parents=True)
    (cfg_dir / "opencode.json").write_text(
        json.dumps({"mcp": {"engram": {}, "context7": {}, "stitch": {}}}),
        encoding="utf-8",
    )
    monkeypatch.setattr(T.Path, "home", staticmethod(lambda: tmp_path))
    monkeypatch.setattr(T, "_resolver_opencode_binario", lambda: "/home/bunuelo/.opencode/bin/opencode")
    monkeypatch.setattr(T, "version_opencode_cli", lambda: "1.19.6")

    captura = {}

    class _Proc:
        returncode = 0
        stderr = ""
        stdout = "\n".join([
            json.dumps({"type": "text", "part": {"text": "```python\n"}}),
            json.dumps({
                "type": "step_finish",
                "part": {"modelID": "deepseek-v4.1-flash-free", "tokens": {"input": 1000, "output": 20, "reasoning": 5}},
            }),
            json.dumps({"type": "text", "part": {"text": "def build():\n    return None\n```"}}),
            json.dumps({
                "type": "step_finish",
                "part": {"modelID": "deepseek-v4.1-flash-free", "tokens": {"input": 500, "output": 15, "reasoning": 3}},
            }),
        ])

    def _fake_run(cmd, **kw):
        captura["cmd"] = list(cmd)
        captura["stdin"] = kw.get("stdin")
        captura["env"] = dict(kw.get("env") or {})
        return _Proc()

    monkeypatch.setattr(T.subprocess, "run", _fake_run)
    tr = T.TransportePluggable()
    r = tr.enviar("opencode/deepseek-v4.1-flash-free", "medium", "Prepare Bell")

    assert captura["cmd"][0] == "/home/bunuelo/.opencode/bin/opencode"
    assert captura["stdin"] == T.subprocess.DEVNULL
    env_cfg = json.loads(captura["env"]["OPENCODE_CONFIG_CONTENT"])
    assert env_cfg == {"mcp": {"engram": {"enabled": False}, "context7": {"enabled": False}, "stitch": {"enabled": False}}}
    assert "permission" not in env_cfg
    assert "XDG_CONFIG_HOME" not in captura["env"] or captura["env"]["XDG_CONFIG_HOME"] == T.os.environ.get("XDG_CONFIG_HOME")
    assert "def build():" in r.texto
    assert r.tokens_entrada == 1500
    assert r.tokens_salida == 35
    assert r.tokens_razonamiento == 8


def test_version_codex_cli_y_codex_exec_aislado(monkeypatch):
    class _VerProc:
        returncode = 0
        stdout = "codex-cli 0.174.0\n"

    monkeypatch.setattr(T.shutil, "which", lambda name: "/usr/local/bin/codex" if name == "codex" else None)
    monkeypatch.setattr(T.subprocess, "run", lambda *a, **kw: _VerProc())
    assert T.version_codex_cli() == "codex-cli 0.174.0"

    captura = {}

    class _ExecProc:
        returncode = 0
        stderr = ""
        stdout = "\n".join([
            json.dumps({"type": "thread.started", "thread_id": "thr_abc123"}),
            json.dumps({
                "type": "item.completed",
                "item": {"type": "agent_message", "text": "fallback_text"},
            }),
            json.dumps({
                "type": "turn.completed",
                "usage": {
                    "input_tokens": 2100,
                    "output_tokens": 95,
                    "reasoning_output_tokens": 40,
                    "cached_input_tokens": 300,
                },
            }),
        ])

    def _fake_exec(cmd, **kw):
        captura["cmd"] = list(cmd)
        captura["stdin"] = kw.get("stdin")
        msg_path = cmd[cmd.index("-o") + 1]
        with open(msg_path, "w", encoding="utf-8") as f:
            f.write("```python\ndef build():\n    return 'ok'\n```")
        return _ExecProc()

    monkeypatch.setattr(T.subprocess, "run", _fake_exec)
    monkeypatch.setattr(T, "version_codex_cli", lambda: "codex-cli 0.174.0")

    tr = T.TransportePluggable()
    assert tr.acepta_modelo("codex/gpt-6-luna")
    r = tr.enviar("codex/gpt-6-luna", "medium", "Build Bell")
    cmd = captura["cmd"]
    assert cmd[:4] == ["/usr/local/bin/codex", "exec", "-m", "gpt-6-luna"]
    assert cmd[cmd.index("--sandbox") + 1] == "read-only"
    assert cmd[cmd.index("-c") + 1] == 'approval_policy="never"'
    assert "--ignore-user-config" in cmd
    assert "--ephemeral" in cmd
    assert "--skip-git-repo-check" in cmd
    assert "--json" in cmd
    assert "-C" in cmd and "-o" in cmd
    assert cmd[-1].startswith(T._DIRECTIVA_SIN_HERRAMIENTAS)
    assert "Build Bell" in cmd[-1]
    assert captura["stdin"] == T.subprocess.DEVNULL
    assert "return 'ok'" in r.texto
    assert r.modelo_resuelto == "gpt-6-luna"
    assert r.tokens_entrada == 2100
    assert r.tokens_salida == 95
    assert r.tokens_razonamiento == 40
    assert r.tokens_cache_lectura == 300
    hdrs = dict(r.cabeceras_pasarela)
    assert hdrs["thread_id"] == "thr_abc123"
    assert hdrs["codex_version"] == "codex-cli 0.174.0"


def test_codex_cli_fallback_jsonl_y_error_no_cero(monkeypatch):
    monkeypatch.setattr(T.shutil, "which", lambda name: "/usr/local/bin/codex" if name == "codex" else None)

    class _ProcFallback:
        returncode = 0
        stderr = ""
        stdout = "\n".join([
            json.dumps({"type": "item.completed", "item": {"type": "agent_message", "text": "desde_jsonl"}}),
            json.dumps({"type": "turn.completed", "usage": {"input_tokens": 10, "output_tokens": 5}}),
        ])

    monkeypatch.setattr(T.subprocess, "run", lambda *a, **kw: _ProcFallback())
    tr = T.TransportePluggable()
    r = tr.enviar("codex/gpt-6-luna", "medium", "hola")
    assert r.texto == "desde_jsonl"

    class _ProcErr:
        returncode = 2
        stdout = ""
        stderr = "codex failed"

    monkeypatch.setattr(T.subprocess, "run", lambda *a, **kw: _ProcErr())
    with pytest.raises(T.ErrorTransporte, match="codex"):
        tr.enviar("codex/gpt-6-luna", "medium", "hola")
