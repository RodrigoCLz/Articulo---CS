"""Transporte HTTP multi-proveedor y adaptadores CLI locales (PREREGISTRO §5, D-32, B7).

Soporta:
- `TransporteOpenCodeGo`: compatibilidad completa con los dos modelos base y modelos adicionales
  bajo `opencode-go/<modelo>` leyendo únicamente `OPENCODE_GO_API_KEY`.
- `TransportePluggable`: proveedores configurables por prefijo (`auto`) o explícitos:
  `copilot/*` (`copilot-cli`), `opencode/*` (`opencode-cli`), `codex/*` (`codex-cli`),
  `opencode-go/*`, `openai/*`, `openai-responses/*`, `anthropic/*` y `openrouter/*`.

Captura telemetría segura por llamada (`latencia_ms`, `modelo_resuelto` devuelto por la API/CLI y
cabeceras/metadatos sanitizados). Nunca registra ni imprime claves, tokens ni cookies.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass
from pathlib import Path

from arnes.cliente import MODELOS, Respuesta

BASE = "https://opencode.ai/inference/go"
USER_AGENT = "articulo-arnes/0.1"
VAR_CLAVE = "OPENCODE_GO_API_KEY"
TIMEOUT_S = 300
MAX_SALIDA = 8192

# Lista blanca estricta de cabeceras diagnósticas de pasarela (nunca auth/cookies).
CABECERAS_PASARELA_SEGURAS = (
    "x-gateway-version",
    "x-opencode-version",
    "server",
    "cf-ray",
    "x-request-id",
    "anthropic-version",
    "openai-version",
)

_ESFUERZOS_COPILOT = ("none", "minimal", "low", "medium", "high", "xhigh", "max")
_SISTEMA_COPILOT = (
    "Return only the requested Python code in a single ```python block "
    "without invoking external tools or inspecting files."
)
_DIRECTIVA_SIN_HERRAMIENTAS = (
    "IMPORTANTE: Responde directamente en un solo turno con el código Python solicitado. "
    "No ejecutes comandos, no uses herramientas ni leas/escribas archivos."
)
_FALLBACK_COPILOT = "/usr/local/bin/copilot"
_FALLBACK_CODEX = "/usr/local/bin/codex"
_PREFERIDO_OPENCODE = "/home/bunuelo/.opencode/bin/opencode"
_FALLBACK_OPENCODE = "/home/bunuelo/.gentle-ai/bin/opencode"


class ClaveAusente(RuntimeError):
    pass


class ErrorTransporte(RuntimeError):
    """Error de transporte HTTP o de ejecución de CLI local."""


class ErrorHTTP(ErrorTransporte):
    pass


def _leer_clave(var_entorno: str) -> str:
    clave = os.environ.get(var_entorno, "")
    if not clave:
        raise ClaveAusente(f"define la variable de entorno {var_entorno}")
    return clave


def _clave() -> str:
    return _leer_clave(VAR_CLAVE)


def _resolver_binario(nombre: str, fallback: str) -> str | None:
    encontrado = shutil.which(nombre)
    if encontrado:
        return encontrado
    if os.path.isfile(fallback) and os.access(fallback, os.X_OK):
        return fallback
    return None


def _resolver_opencode_binario() -> str | None:
    """Prefiere /home/bunuelo/.opencode/bin/opencode (binario directo) antes de PATH."""
    if os.path.isfile(_PREFERIDO_OPENCODE) and os.access(_PREFERIDO_OPENCODE, os.X_OK):
        return _PREFERIDO_OPENCODE
    return _resolver_binario("opencode", _FALLBACK_OPENCODE)


def _envolver_prompt_sin_herramientas(prompt: str) -> str:
    """Antepone una directiva estricta de un solo turno sin herramientas para CLIs agénticos."""
    if _DIRECTIVA_SIN_HERRAMIENTAS in prompt:
        return prompt
    return f"{_DIRECTIVA_SIN_HERRAMIENTAS}\n\n{prompt}"


def _env_opencode_aislado() -> dict[str, str]:
    """Desactiva dinámicamente los servidores MCP de ~/.config/opencode/opencode.json."""
    env = os.environ.copy()
    ruta_cfg = Path.home() / ".config" / "opencode" / "opencode.json"
    if not ruta_cfg.exists():
        return env
    try:
        datos = json.loads(ruta_cfg.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return env
    mcp = datos.get("mcp")
    if isinstance(mcp, dict) and mcp:
        env["OPENCODE_CONFIG_CONTENT"] = json.dumps(
            {"mcp": {str(k): {"enabled": False} for k in mcp.keys()}}
        )
    return env


def sanitizar_cabeceras(cabeceras) -> tuple[tuple[str, str], ...]:
    """Filtra únicamente cabeceras de diagnóstico permitidas; descarta credenciales y cookies."""
    if cabeceras is None:
        return ()
    items = cabeceras.items() if hasattr(cabeceras, "items") else []
    limpias: dict[str, str] = {}
    for k, v in items:
        kl = str(k).lower()
        if kl in CABECERAS_PASARELA_SEGURAS:
            limpias[kl] = str(v)
    return tuple(sorted(limpias.items()))


def version_copilot_cli() -> str:
    """Devuelve la versión instalada de GitHub Copilot CLI o 'desconocida' si falla."""
    bin_path = _resolver_binario("copilot", _FALLBACK_COPILOT)
    if not bin_path:
        return "desconocida"
    try:
        proc = subprocess.run(
            [bin_path, "--version"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if proc.returncode != 0:
            return "desconocida"
        lineas = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
        return lineas[0] if lineas else "desconocida"
    except (OSError, subprocess.SubprocessError):
        return "desconocida"


def version_opencode_cli() -> str | None:
    """Consulta la versión instalada del CLI local `opencode` sin realizar llamadas a modelos."""
    bin_path = _resolver_opencode_binario()
    if not bin_path:
        return None
    try:
        proc = subprocess.run(
            [bin_path, "--version"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        lineas = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
        return lineas[0] if proc.returncode == 0 and lineas else None
    except (OSError, subprocess.SubprocessError):
        return None


def version_codex_cli() -> str:
    """Devuelve la versión instalada de Codex CLI o 'desconocida' si falla."""
    bin_path = _resolver_binario("codex", _FALLBACK_CODEX)
    if not bin_path:
        return "desconocida"
    try:
        proc = subprocess.run(
            [bin_path, "--version"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if proc.returncode != 0:
            return "desconocida"
        lineas = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
        return lineas[0] if lineas else "desconocida"
    except (OSError, subprocess.SubprocessError):
        return "desconocida"


def _post_json(
    url: str,
    cabeceras: dict[str, str],
    cuerpo: dict,
    *,
    timeout: int = TIMEOUT_S,
) -> tuple[dict, tuple[tuple[str, str], ...], float]:
    datos = json.dumps(cuerpo).encode("utf-8")
    cab = {"content-type": "application/json", "user-agent": USER_AGENT}
    cab.update(cabeceras)
    req = urllib.request.Request(url, data=datos, headers=cab, method="POST")
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            lat_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            hdrs = sanitizar_cabeceras(getattr(resp, "headers", None))
            return payload, hdrs, lat_ms
    except urllib.error.HTTPError as e:
        raise ErrorHTTP(f"HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:500]}") from e
    except urllib.error.URLError as e:
        raise ErrorTransporte(f"error de red en {url}: {e.reason}") from e


def _extraer_texto_responses(d: dict) -> str:
    texto = d.get("output_text")
    if texto is not None:
        return texto
    partes = []
    for item in d.get("output", []):
        for c in item.get("content", []) or []:
            if c.get("type") == "output_text":
                partes.append(c.get("text", ""))
    return "".join(partes)


def _extraer_texto_chat(d: dict) -> str:
    choices = d.get("choices") or []
    if not choices:
        return ""
    msg = choices[0].get("message") or {}
    contenido = msg.get("content", "")
    if isinstance(contenido, list):
        return "".join(b.get("text", "") for b in contenido if isinstance(b, dict))
    return str(contenido)


def _parsear_jsonl(stdout: str) -> list[dict]:
    eventos: list[dict] = []
    for linea in stdout.splitlines():
        s = linea.strip()
        if not s or not s.startswith("{"):
            continue
        try:
            obj = json.loads(s)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            eventos.append(obj)
    return eventos


class TransporteOpenCodeGo:
    """Una instancia por episodio: comparten la misma cabecera x-opencode-session."""

    def __init__(self, sesion: str | None = None, timeout: int = TIMEOUT_S):
        self.sesion = sesion or f"ses_{uuid.uuid4().hex}"
        self.timeout = timeout

    def contar_tokens(self, modelo: str, prompt: str) -> int:
        # Estimación conservadora (≈3 caracteres por token). El conteo exacto de la API
        # se registra después de cada llamada con usage.
        return -(-len(prompt) // 3)

    def _post(self, url: str, cabeceras: dict, cuerpo: dict) -> dict:
        cab = {"x-opencode-session": self.sesion}
        cab.update(cabeceras)
        payload, _, _ = _post_json(url, cab, cuerpo, timeout=self.timeout)
        return payload

    def _post_telemetria(
        self, url: str, cabeceras: dict, cuerpo: dict
    ) -> tuple[dict, tuple[tuple[str, str], ...], float]:
        cab = {"x-opencode-session": self.sesion}
        cab.update(cabeceras)
        return _post_json(url, cab, cuerpo, timeout=self.timeout)

    def enviar(self, modelo: str, variante: str, prompt: str) -> Respuesta:
        if modelo == MODELOS[0]:
            return self._responses(modelo.split("/", 1)[1], variante, prompt)
        if modelo == MODELOS[1]:
            return self._messages(modelo.split("/", 1)[1], variante, prompt)
        if modelo.startswith("opencode-go/"):
            nombre = modelo.split("/", 1)[1]
            if nombre.startswith("claude"):
                return self._messages(nombre, variante, prompt)
            return self._responses(nombre, variante, prompt)
        raise ValueError(modelo)

    def _responses(self, nombre: str, variante: str, prompt: str) -> Respuesta:
        clave = _clave()
        cuerpo = {
            "model": nombre,
            "input": prompt,
            "reasoning": {"effort": variante},
            "max_output_tokens": MAX_SALIDA,
        }
        d, hdrs, lat_ms = self._post_telemetria(
            f"{BASE}/openai/v1/responses", {"authorization": f"Bearer {clave}"}, cuerpo
        )
        texto = _extraer_texto_responses(d)
        u = d.get("usage", {})
        det_out = u.get("output_tokens_details", {}) or {}
        det_in = u.get("input_tokens_details", {}) or {}
        return Respuesta(
            texto=texto,
            tokens_entrada=u.get("input_tokens", 0) - det_in.get("cached_tokens", 0),
            tokens_salida=u.get("output_tokens", 0),
            tokens_razonamiento=det_out.get("reasoning_tokens", 0),
            tokens_cache_lectura=det_in.get("cached_tokens", 0),
            tokens_cache_escritura=0,
            parametros_ignorados=("temperature",),
            modelo_resuelto=str(d.get("model", "")),
            latencia_ms=lat_ms,
            cabeceras_pasarela=hdrs,
        )

    def _messages(self, nombre: str, variante: str, prompt: str) -> Respuesta:
        clave = _clave()
        cuerpo = {
            "model": nombre,
            "max_tokens": MAX_SALIDA,
            "thinking": {"type": "adaptive"},
            "output_config": {"effort": variante},
            "messages": [{"role": "user", "content": prompt}],
        }
        cab = {"x-api-key": clave, "anthropic-version": "2023-06-01"}
        d, hdrs, lat_ms = self._post_telemetria(f"{BASE}/anthropic/v1/messages", cab, cuerpo)
        texto = "".join(b.get("text", "") for b in d.get("content", []) if b.get("type") == "text")
        u = d.get("usage", {})
        det = u.get("output_tokens_details", {}) or {}
        return Respuesta(
            texto=texto,
            tokens_entrada=u.get("input_tokens", 0),
            tokens_salida=u.get("output_tokens", 0),
            tokens_razonamiento=det.get("thinking_tokens", 0),
            tokens_cache_lectura=u.get("cache_read_input_tokens", 0),
            tokens_cache_escritura=u.get("cache_creation_input_tokens", 0),
            parametros_ignorados=("temperature",) if nombre == "claude-haiku-5-5" else (),
            modelo_resuelto=str(d.get("model", "")),
            latencia_ms=lat_ms,
            cabeceras_pasarela=hdrs,
        )


@dataclass(frozen=True)
class ProveedorConfig:
    nombre: str
    protocolo: str  # "opencode_go"|"openai_chat"|"openai_responses"|"anthropic"|"copilot_cli"|"opencode_cli"|"codex_cli"
    url_base: str
    var_clave: str = ""
    cabecera_auth: str = "authorization"
    prefijo_auth: str = "Bearer "


PROVEEDORES_DEFECTO: dict[str, ProveedorConfig] = {
    "opencode-go": ProveedorConfig("opencode-go", "opencode_go", BASE, "OPENCODE_GO_API_KEY"),
    "openai": ProveedorConfig(
        "openai", "openai_chat", "https://api.openai.com/v1/chat/completions", "OPENAI_API_KEY"
    ),
    "openai-responses": ProveedorConfig(
        "openai-responses", "openai_responses", "https://api.openai.com/v1/responses", "OPENAI_API_KEY"
    ),
    "anthropic": ProveedorConfig(
        "anthropic", "anthropic", "https://api.anthropic.com/v1/messages", "ANTHROPIC_API_KEY", "x-api-key", ""
    ),
    "openrouter": ProveedorConfig(
        "openrouter", "openai_chat", "https://openrouter.ai/api/v1/chat/completions", "OPENROUTER_API_KEY"
    ),
    "copilot": ProveedorConfig("copilot", "copilot_cli", "local://copilot", ""),
    "copilot-cli": ProveedorConfig("copilot-cli", "copilot_cli", "local://copilot", ""),
    "opencode": ProveedorConfig("opencode", "opencode_cli", "local://opencode", ""),
    "opencode-cli": ProveedorConfig("opencode-cli", "opencode_cli", "local://opencode", ""),
    "codex": ProveedorConfig("codex", "codex_cli", "local://codex", ""),
    "codex-cli": ProveedorConfig("codex-cli", "codex_cli", "local://codex", ""),
}


class TransportePluggable:
    """Transporte multi-proveedor y multi-CLI con enrutamiento por prefijo (`auto`) o explícito."""

    def __init__(
        self,
        proveedores: dict[str, ProveedorConfig] | None = None,
        sesion: str | None = None,
        timeout: int = TIMEOUT_S,
        proveedor_forzado: str | None = None,
    ):
        self.proveedores = dict(PROVEEDORES_DEFECTO if proveedores is None else proveedores)
        self.sesion = sesion or f"ses_{uuid.uuid4().hex}"
        self.timeout = timeout
        self.proveedor_forzado = None if proveedor_forzado in (None, "", "auto") else proveedor_forzado
        self._go = TransporteOpenCodeGo(sesion=self.sesion, timeout=timeout)

    def _resolver_proveedor(self, modelo: str) -> tuple[ProveedorConfig, str]:
        if self.proveedor_forzado is not None:
            if self.proveedor_forzado not in self.proveedores:
                raise ValueError(f"proveedor no configurado: {self.proveedor_forzado!r}")
            cfg = self.proveedores[self.proveedor_forzado]
            nombre = modelo.split("/", 1)[1] if "/" in modelo else modelo
            return cfg, nombre
        if "/" not in modelo:
            raise ValueError(f"el identificador de modelo debe incluir '<proveedor>/<modelo>': {modelo!r}")
        prefijo, nombre = modelo.split("/", 1)
        if prefijo not in self.proveedores:
            raise ValueError(f"proveedor no configurado: {prefijo!r}")
        return self.proveedores[prefijo], nombre

    def acepta_modelo(self, modelo: str) -> bool:
        if self.proveedor_forzado is not None:
            return self.proveedor_forzado in self.proveedores
        if "/" not in modelo:
            return False
        prefijo = modelo.split("/", 1)[0]
        return prefijo in self.proveedores

    def contar_tokens(self, modelo: str, prompt: str) -> int:
        return -(-len(prompt) // 3)

    def _enviar_copilot_cli(self, nombre_modelo: str, variante: str, prompt: str) -> Respuesta:
        bin_copilot = _resolver_binario("copilot", _FALLBACK_COPILOT)
        if not bin_copilot:
            raise ErrorTransporte("el binario `copilot` no está disponible en PATH ni en /usr/local/bin/copilot")

        prompt_combinado = (
            prompt if "SISTEMA:" in prompt else f"SISTEMA:\n{_SISTEMA_COPILOT}\n\nUSUARIO:\n{prompt}"
        )

        with tempfile.TemporaryDirectory(prefix="copilot_cli_") as tmp_raiz:
            raiz = Path(tmp_raiz)
            dir_trabajo = raiz / "work"
            dir_trabajo.mkdir()
            ruta_usage = raiz / "usage.json"

            cmd = [
                bin_copilot,
                "-C", str(dir_trabajo),
                "-p", prompt_combinado,
                "--model", nombre_modelo,
                "--no-custom-instructions",
                "--disable-builtin-mcps",
                "--disable-mcp-server", "codegraph",
                "--disable-mcp-server", "context7",
                "--disable-mcp-server", "engram",
                "--no-ask-user",
                "--no-auto-update",
                "--sync-session=off",
                "--available-tools", "",
                "--output-format", "json",
                "--usage-output-file", str(ruta_usage),
            ]
            if (
                variante
                and variante in _ESFUERZOS_COPILOT
                and nombre_modelo.strip().lower() not in ("auto", "copilot/auto")
            ):
                cmd.extend(["--reasoning-effort", variante])

            t0 = time.perf_counter()
            try:
                proc = subprocess.run(
                    cmd,
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                    timeout=self.timeout,
                    check=False,
                )
            except subprocess.TimeoutExpired as e:
                raise ErrorTransporte(f"copilot CLI excedió el tiempo límite de {self.timeout} s") from e
            except OSError as e:
                raise ErrorTransporte(f"error al invocar copilot CLI: {e}") from e
            wall_ms = round((time.perf_counter() - t0) * 1000.0, 3)

            if proc.returncode != 0:
                detalle = (proc.stderr or proc.stdout).strip()[:400]
                raise ErrorTransporte(f"copilot CLI terminó con código {proc.returncode}: {detalle}")

            eventos = _parsear_jsonl(proc.stdout)
            copilot_version = ""
            contenidos: list[str] = []
            modelo_msg = ""
            request_id = ""
            out_tokens_msg = 0
            premium_requests: int | float | None = None
            dur_ms: float = 0.0

            for ev in eventos:
                tipo = ev.get("type")
                data = ev.get("data") if isinstance(ev.get("data"), dict) else {}
                if tipo == "session.start" and data.get("copilotVersion"):
                    copilot_version = str(data["copilotVersion"])
                elif tipo == "assistant.message":
                    c = str(data.get("content") or "")
                    if c.strip():
                        contenidos.append(c)
                    if data.get("model"):
                        modelo_msg = str(data["model"])
                    if data.get("requestId"):
                        request_id = str(data["requestId"])
                    if data.get("outputTokens") is not None:
                        out_tokens_msg = int(data["outputTokens"])
                elif tipo == "result":
                    if ev.get("exitCode") not in (None, 0):
                        raise ErrorTransporte(f"copilot CLI devolvió result.exitCode={ev.get('exitCode')}")
                    u_res = ev.get("usage") if isinstance(ev.get("usage"), dict) else {}
                    if u_res.get("premiumRequests") is not None:
                        premium_requests = u_res["premiumRequests"]
                    if u_res.get("totalApiDurationMs"):
                        dur_ms = float(u_res["totalApiDurationMs"])

            usage_json: dict = {}
            if ruta_usage.exists():
                try:
                    usage_json = json.loads(ruta_usage.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    usage_json = {}

            modelo_resuelto = modelo_msg or str(usage_json.get("currentModel") or "") or nombre_modelo
            if usage_json.get("totalApiDurationMs"):
                dur_ms = float(usage_json["totalApiDurationMs"])
            if premium_requests is None and usage_json.get("totalPremiumRequestCost") is not None:
                premium_requests = usage_json["totalPremiumRequestCost"]

            metricas = usage_json.get("modelMetrics") if isinstance(usage_json.get("modelMetrics"), dict) else {}
            uso_mod: dict = {}
            if modelo_resuelto in metricas and isinstance(metricas[modelo_resuelto], dict):
                uso_mod = metricas[modelo_resuelto].get("usage") or {}
            elif metricas:
                primero = next(iter(metricas.values()))
                if isinstance(primero, dict):
                    uso_mod = primero.get("usage") or {}

            if uso_mod:
                tok_in = int(uso_mod.get("inputTokens", 0))
                tok_out = int(uso_mod.get("outputTokens", out_tokens_msg))
                tok_raz = int(uso_mod.get("reasoningTokens", 0))
                tok_cr = int(uso_mod.get("cacheReadTokens", 0))
                tok_cw = int(uso_mod.get("cacheWriteTokens", 0))
            else:
                tok_in = int(usage_json.get("lastCallInputTokens", 0))
                tok_out = int(usage_json.get("lastCallOutputTokens", out_tokens_msg))
                tok_raz = 0
                tok_cr = 0
                tok_cw = 0

            meta_segura: dict[str, str] = {}
            if copilot_version:
                meta_segura["copilot_version"] = copilot_version
            if request_id:
                meta_segura["request_id"] = request_id
            if premium_requests is not None:
                meta_segura["premium_requests"] = str(premium_requests)
            if tok_cr:
                meta_segura["cache_read_tokens"] = str(tok_cr)

            return Respuesta(
                texto="\n".join(contenidos),
                tokens_entrada=tok_in,
                tokens_salida=tok_out,
                tokens_razonamiento=tok_raz,
                tokens_cache_lectura=tok_cr,
                tokens_cache_escritura=tok_cw,
                modelo_resuelto=modelo_resuelto,
                latencia_ms=dur_ms if dur_ms > 0 else wall_ms,
                cabeceras_pasarela=tuple(sorted(meta_segura.items())),
            )

    def _enviar_opencode_cli(self, modelo_completo: str, variante: str, prompt: str) -> Respuesta:
        bin_opencode = _resolver_opencode_binario()
        if not bin_opencode:
            raise ErrorTransporte("el binario `opencode` no está disponible en PATH")

        modelo_cli = (
            modelo_completo.split("/", 1)[1]
            if modelo_completo.startswith("opencode-cli/")
            else modelo_completo
        )
        env = _env_opencode_aislado()

        prompt_enviado = _envolver_prompt_sin_herramientas(prompt)

        with tempfile.TemporaryDirectory(prefix="opencode_cli_") as tmp_dir:
            cmd = [
                bin_opencode,
                "run",
                "--format", "json",
                "--pure",
                "--dir", tmp_dir,
                "--model", modelo_cli,
            ]
            if variante:
                cmd.extend(["--variant", variante])
            cmd.append(prompt_enviado)

            t0 = time.perf_counter()
            try:
                proc = subprocess.run(
                    cmd,
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                    timeout=self.timeout,
                    env=env,
                    check=False,
                )
            except subprocess.TimeoutExpired as e:
                raise ErrorTransporte(f"opencode CLI excedió el tiempo límite de {self.timeout} s") from e
            except OSError as e:
                raise ErrorTransporte(f"error al invocar opencode CLI: {e}") from e
            wall_ms = round((time.perf_counter() - t0) * 1000.0, 3)

            if proc.returncode != 0:
                detalle = (proc.stderr or proc.stdout).strip()[:400]
                raise ErrorTransporte(f"opencode CLI terminó con código {proc.returncode}: {detalle}")

            eventos = _parsear_jsonl(proc.stdout)
            textos: list[str] = []
            tok_in = tok_out = tok_raz = tok_cr = tok_cw = 0
            modelo_resuelto = ""

            for ev in eventos:
                part = ev.get("part") if isinstance(ev.get("part"), dict) else {}
                data = ev.get("data") if isinstance(ev.get("data"), dict) else {}

                if ev.get("type") == "text" and isinstance(part.get("text"), str):
                    textos.append(part["text"])
                elif isinstance(ev.get("text"), str) and ev.get("type") in ("text", "assistant", "message"):
                    textos.append(ev["text"])
                elif isinstance(data.get("content"), str):
                    textos.append(data["content"])

                if part.get("modelID"):
                    modelo_resuelto = str(part["modelID"])
                elif ev.get("model"):
                    modelo_resuelto = str(ev["model"])
                elif data.get("model"):
                    modelo_resuelto = str(data["model"])

                tokens = part.get("tokens") if isinstance(part.get("tokens"), dict) else ev.get("usage")
                if isinstance(tokens, dict):
                    tok_in += int(tokens.get("input", tokens.get("input_tokens", tokens.get("inputTokens", 0))))
                    tok_out += int(tokens.get("output", tokens.get("output_tokens", tokens.get("outputTokens", 0))))
                    tok_raz += int(tokens.get("reasoning", tokens.get("reasoning_tokens", tokens.get("reasoningTokens", 0))))
                    cache = tokens.get("cache") if isinstance(tokens.get("cache"), dict) else {}
                    tok_cr += int(cache.get("read", tokens.get("cache_read_input_tokens", 0)))
                    tok_cw += int(cache.get("write", tokens.get("cache_creation_input_tokens", 0)))

            meta_segura: dict[str, str] = {}
            ver_oc = version_opencode_cli()
            if ver_oc:
                meta_segura["opencode_version"] = ver_oc

            return Respuesta(
                texto="".join(textos) if textos else proc.stdout.strip(),
                tokens_entrada=tok_in,
                tokens_salida=tok_out,
                tokens_razonamiento=tok_raz,
                tokens_cache_lectura=tok_cr,
                tokens_cache_escritura=tok_cw,
                modelo_resuelto=modelo_resuelto or modelo_cli,
                latencia_ms=wall_ms,
                cabeceras_pasarela=tuple(sorted(meta_segura.items())),
            )

    def _enviar_codex_cli(self, nombre_modelo: str, variante: str, prompt: str) -> Respuesta:
        bin_codex = _resolver_binario("codex", _FALLBACK_CODEX)
        if not bin_codex:
            raise ErrorTransporte("el binario `codex` no está disponible en PATH ni en /usr/local/bin/codex")

        prompt_enviado = _envolver_prompt_sin_herramientas(prompt)

        with tempfile.TemporaryDirectory(prefix="codex_cli_") as tmp_raiz:
            raiz = Path(tmp_raiz)
            dir_trabajo = raiz / "work"
            dir_trabajo.mkdir()
            ruta_msg = raiz / "msg.txt"

            cmd = [
                bin_codex,
                "exec",
                "-m", nombre_modelo,
                "--sandbox", "read-only",
                "-c", 'approval_policy="never"',
                "--ignore-user-config",
                "--ephemeral",
                "--skip-git-repo-check",
                "--json",
                "-C", str(dir_trabajo),
                "-o", str(ruta_msg),
                prompt_enviado,
            ]

            t0 = time.perf_counter()
            try:
                proc = subprocess.run(
                    cmd,
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                    timeout=self.timeout,
                    check=False,
                )
            except subprocess.TimeoutExpired as e:
                raise ErrorTransporte(f"codex CLI excedió el tiempo límite de {self.timeout} s") from e
            except OSError as e:
                raise ErrorTransporte(f"error al invocar codex CLI: {e}") from e
            wall_ms = round((time.perf_counter() - t0) * 1000.0, 3)

            if proc.returncode != 0:
                detalle = (proc.stderr or proc.stdout).strip()[:400]
                raise ErrorTransporte(f"codex CLI terminó con código {proc.returncode}: {detalle}")

            eventos = _parsear_jsonl(proc.stdout)
            thread_id = ""
            ultimo_agente = ""
            tok_in = tok_out = tok_raz = tok_cr = 0

            for ev in eventos:
                tipo = ev.get("type")
                if tipo == "thread.started" and ev.get("thread_id"):
                    thread_id = str(ev["thread_id"])
                elif tipo == "item.completed":
                    item = ev.get("item") if isinstance(ev.get("item"), dict) else {}
                    if item.get("type") == "agent_message" and isinstance(item.get("text"), str):
                        ultimo_agente = item["text"]
                elif tipo == "turn.completed":
                    u = ev.get("usage") if isinstance(ev.get("usage"), dict) else {}
                    tok_in += int(u.get("input_tokens", 0))
                    tok_out += int(u.get("output_tokens", 0))
                    tok_raz += int(u.get("reasoning_output_tokens", 0))
                    tok_cr += int(u.get("cached_input_tokens", 0))

            texto = ""
            if ruta_msg.exists():
                try:
                    texto = ruta_msg.read_text(encoding="utf-8")
                except OSError:
                    texto = ""
            if not texto.strip():
                texto = ultimo_agente

            meta_segura: dict[str, str] = {}
            if thread_id:
                meta_segura["thread_id"] = thread_id
            ver_codex = version_codex_cli()
            if ver_codex and ver_codex != "desconocida":
                meta_segura["codex_version"] = ver_codex

            return Respuesta(
                texto=texto,
                tokens_entrada=tok_in,
                tokens_salida=tok_out,
                tokens_razonamiento=tok_raz,
                tokens_cache_lectura=tok_cr,
                tokens_cache_escritura=0,
                modelo_resuelto=nombre_modelo,
                latencia_ms=wall_ms,
                cabeceras_pasarela=tuple(sorted(meta_segura.items())),
            )

    def enviar(self, modelo: str, variante: str, prompt: str) -> Respuesta:
        cfg, nombre = self._resolver_proveedor(modelo)

        if cfg.protocolo == "opencode_go":
            mod_go = modelo if modelo.startswith("opencode-go/") else f"opencode-go/{nombre}"
            return self._go.enviar(mod_go, variante, prompt)

        if cfg.protocolo == "copilot_cli":
            return self._enviar_copilot_cli(nombre, variante, prompt)

        if cfg.protocolo == "opencode_cli":
            return self._enviar_opencode_cli(modelo, variante, prompt)

        if cfg.protocolo == "codex_cli":
            return self._enviar_codex_cli(nombre, variante, prompt)

        clave = _leer_clave(cfg.var_clave)
        cab: dict[str, str] = {cfg.cabecera_auth: f"{cfg.prefijo_auth}{clave}"}

        if cfg.protocolo == "openai_chat":
            cuerpo = {
                "model": nombre,
                "max_tokens": MAX_SALIDA,
                "messages": [{"role": "user", "content": prompt}],
            }
            d, hdrs, lat_ms = _post_json(cfg.url_base, cab, cuerpo, timeout=self.timeout)
            u = d.get("usage", {})
            det_out = u.get("completion_tokens_details", {}) or {}
            det_in = u.get("prompt_tokens_details", {}) or {}
            return Respuesta(
                texto=_extraer_texto_chat(d),
                tokens_entrada=u.get("prompt_tokens", 0) - det_in.get("cached_tokens", 0),
                tokens_salida=u.get("completion_tokens", 0),
                tokens_razonamiento=det_out.get("reasoning_tokens", 0),
                tokens_cache_lectura=det_in.get("cached_tokens", 0),
                modelo_resuelto=str(d.get("model", "")),
                latencia_ms=lat_ms,
                cabeceras_pasarela=hdrs,
            )

        if cfg.protocolo == "openai_responses":
            cuerpo = {
                "model": nombre,
                "input": prompt,
                "reasoning": {"effort": variante},
                "max_output_tokens": MAX_SALIDA,
            }
            d, hdrs, lat_ms = _post_json(cfg.url_base, cab, cuerpo, timeout=self.timeout)
            u = d.get("usage", {})
            det_out = u.get("output_tokens_details", {}) or {}
            det_in = u.get("input_tokens_details", {}) or {}
            return Respuesta(
                texto=_extraer_texto_responses(d),
                tokens_entrada=u.get("input_tokens", 0) - det_in.get("cached_tokens", 0),
                tokens_salida=u.get("output_tokens", 0),
                tokens_razonamiento=det_out.get("reasoning_tokens", 0),
                tokens_cache_lectura=det_in.get("cached_tokens", 0),
                parametros_ignorados=("temperature",),
                modelo_resuelto=str(d.get("model", "")),
                latencia_ms=lat_ms,
                cabeceras_pasarela=hdrs,
            )

        if cfg.protocolo == "anthropic":
            cab["anthropic-version"] = "2023-06-01"
            cuerpo = {
                "model": nombre,
                "max_tokens": MAX_SALIDA,
                "messages": [{"role": "user", "content": prompt}],
            }
            d, hdrs, lat_ms = _post_json(cfg.url_base, cab, cuerpo, timeout=self.timeout)
            texto = "".join(b.get("text", "") for b in d.get("content", []) if b.get("type") == "text")
            u = d.get("usage", {})
            det = u.get("output_tokens_details", {}) or {}
            return Respuesta(
                texto=texto,
                tokens_entrada=u.get("input_tokens", 0),
                tokens_salida=u.get("output_tokens", 0),
                tokens_razonamiento=det.get("thinking_tokens", 0),
                tokens_cache_lectura=u.get("cache_read_input_tokens", 0),
                tokens_cache_escritura=u.get("cache_creation_input_tokens", 0),
                modelo_resuelto=str(d.get("model", "")),
                latencia_ms=lat_ms,
                cabeceras_pasarela=hdrs,
            )

        raise ValueError(f"protocolo no soportado: {cfg.protocolo!r}")
