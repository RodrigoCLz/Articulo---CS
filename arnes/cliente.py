"""Cliente de los modelos (PREREGISTRO §5, D-01, D-27, D-28, B7).

Registra por llamada: tokens desglosados, latencia en milisegundos, identificador de modelo
resuelto por la API y cabeceras sanitizadas de pasarela (sin credenciales).
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Iterable, Protocol

MODELOS = ("opencode-go/gpt-6-luna", "opencode-go/claude-haiku-5-5")
PREFIJOS_CLI_PERMITIDOS = ("copilot/", "copilot-cli/", "opencode/", "opencode-cli/", "codex/", "codex-cli/")
VARIANTE = "medium"
LIMITE_CONTEXTO = 100_000


class ContextoExcedido(Exception):
    pass


class ModeloNoPermitido(Exception):
    pass


@dataclass(frozen=True)
class Respuesta:
    texto: str
    tokens_entrada: int
    tokens_salida: int
    tokens_razonamiento: int = 0
    tokens_cache_lectura: int = 0
    tokens_cache_escritura: int = 0
    parametros_ignorados: tuple[str, ...] = ()
    modelo_resuelto: str = ""
    latencia_ms: float = 0.0
    cabeceras_pasarela: tuple[tuple[str, str], ...] = ()


class Transporte(Protocol):
    def contar_tokens(self, modelo: str, prompt: str) -> int: ...

    def enviar(self, modelo: str, variante: str, prompt: str) -> Respuesta: ...


class TransporteSinConfigurar:
    def contar_tokens(self, modelo: str, prompt: str) -> int:
        raise NotImplementedError("Transporte HTTP pendiente [VERIFICAR]")

    def enviar(self, modelo: str, variante: str, prompt: str) -> Respuesta:
        raise NotImplementedError("Transporte HTTP pendiente [VERIFICAR]")


@dataclass
class Registro:
    modelo: str
    variante: str
    hora_utc: str
    prompt: str
    respuesta: str
    tokens_entrada: int
    tokens_salida: int
    tokens_razonamiento: int
    tokens_cache_lectura: int
    tokens_cache_escritura: int
    parametros_ignorados: tuple[str, ...] = field(default_factory=tuple)
    modelo_resuelto: str = ""
    latencia_ms: float = 0.0
    cabeceras_pasarela: dict[str, str] = field(default_factory=dict)


def _modelo_autorizado(
    transporte: Transporte,
    modelo: str,
    modelos_permitidos: Iterable[str] | None,
) -> bool:
    if modelos_permitidos is not None:
        return modelo in set(modelos_permitidos)
    acepta = getattr(transporte, "acepta_modelo", None)
    if callable(acepta):
        return bool(acepta(modelo))
    soportados = getattr(transporte, "modelos_soportados", None)
    if soportados is not None:
        return modelo in set(soportados)
    return modelo in MODELOS or modelo.startswith(PREFIJOS_CLI_PERMITIDOS)


def llamar(
    transporte: Transporte,
    modelo: str,
    prompt: str,
    variante: str = VARIANTE,
    *,
    modelos_permitidos: Iterable[str] | None = None,
) -> Registro:
    """Envía una llamada y devuelve su registro completo con telemetría.

    Si el prompt supera LIMITE_CONTEXTO tokens, no se envía (D-27).
    """
    if not _modelo_autorizado(transporte, modelo, modelos_permitidos):
        raise ModeloNoPermitido(modelo)
    contexto = transporte.contar_tokens(modelo, prompt)
    if contexto > LIMITE_CONTEXTO:
        raise ContextoExcedido(f"{contexto} tokens > {LIMITE_CONTEXTO}")
    hora = datetime.now(timezone.utc).isoformat(timespec="seconds")
    inicio = time.perf_counter()
    r = transporte.enviar(modelo, variante, prompt)
    latencia = r.latencia_ms if r.latencia_ms > 0.0 else round((time.perf_counter() - inicio) * 1000.0, 3)
    return Registro(
        modelo=modelo,
        variante=variante,
        hora_utc=hora,
        prompt=prompt,
        respuesta=r.texto,
        tokens_entrada=r.tokens_entrada,
        tokens_salida=r.tokens_salida,
        tokens_razonamiento=r.tokens_razonamiento,
        tokens_cache_lectura=r.tokens_cache_lectura,
        tokens_cache_escritura=r.tokens_cache_escritura,
        parametros_ignorados=r.parametros_ignorados,
        modelo_resuelto=r.modelo_resuelto or modelo,
        latencia_ms=latencia,
        cabeceras_pasarela=dict(r.cabeceras_pasarela),
    )
