"""Modelo de lenguaje local a través de una instancia de Ollama en este mismo equipo.

Solo se habla con `127.0.0.1`/`localhost`/`::1` (ADR-0012): ningún texto del usuario sale del
equipo. Nunca descarga modelos; el modelo debe existir ya en la instancia.
"""

from __future__ import annotations

import http.client
import json
import re

from aidivid.ai.providers import AIUnavailableError

LOOPBACK = frozenset({"127.0.0.1", "localhost", "::1"})
DEFAULT_PORT = 11434
_THINK = re.compile(r"<think>.*?</think>", re.DOTALL)


class OllamaLLM:
    """Implementa el protocolo `LLM` con `POST /api/chat` (sin streaming, temperatura 0)."""

    def __init__(
        self,
        model: str,
        port: int = DEFAULT_PORT,
        host: str = "127.0.0.1",
        timeout: float = 120.0,
    ) -> None:
        if host not in LOOPBACK:
            raise AIUnavailableError("el modelo de lenguaje debe estar en este equipo (127.0.0.1)")
        if not 1 <= port <= 65535 or not model.strip():
            raise AIUnavailableError("puerto o modelo no válidos")
        self.model, self.port, self.host, self.timeout = model, port, host, timeout

    def _request(self, method: str, path: str, body: dict[str, object] | None = None) -> bytes:
        conn = http.client.HTTPConnection(self.host, self.port, timeout=self.timeout)
        try:
            payload = json.dumps(body) if body is not None else None
            conn.request(method, path, payload, {"Content-Type": "application/json"})
            response = conn.getresponse()
            data = response.read(8_000_000)
            if response.status != 200:
                raise AIUnavailableError(f"el servidor de modelos respondió {response.status}")
            return data
        except (OSError, http.client.HTTPException) as exc:
            raise AIUnavailableError("no se pudo contactar con el modelo local") from exc
        finally:
            conn.close()

    def available(self) -> bool:
        """`True` si la instancia responde y el modelo existe en ella."""
        try:
            tags = json.loads(self._request("GET", "/api/tags"))
        except (AIUnavailableError, ValueError):
            return False
        names = {str(m.get("name", "")) for m in tags.get("models", []) if isinstance(m, dict)}
        return self.model in names or f"{self.model}:latest" in names

    def complete(self, system: str, user: str) -> str:
        body: dict[str, object] = {
            "model": self.model,
            "stream": False,
            "think": False,
            "format": "json",
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "options": {"temperature": 0, "num_predict": 1024},
        }
        try:
            data = json.loads(self._request("POST", "/api/chat", body))
            return _THINK.sub("", str(data["message"]["content"])).strip()
        except (ValueError, KeyError, TypeError) as exc:
            raise AIUnavailableError("respuesta inesperada del modelo local") from exc
