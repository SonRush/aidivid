"""Registro estructurado local (JSON lines) con rotación. Sin datos personales.

No se registran rutas de medios ni nombres de proyecto: solo identificadores y eventos.
"""

from __future__ import annotations

import json
import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

LOGGER_NAME = "aidivid"
MAX_BYTES = 1_000_000
BACKUPS = 3


class JsonFormatter(logging.Formatter):
    """Una línea JSON por evento."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "event": record.getMessage(),
        }
        extra = getattr(record, "fields", None)
        if isinstance(extra, dict):
            payload.update(extra)
        return json.dumps(payload, ensure_ascii=False)


def setup_logging(log_dir: Path, level: int = logging.INFO) -> logging.Logger:
    """Configura el registrador `aidivid` con un archivo rotativo en `log_dir`."""
    log_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(level)
    logger.propagate = False
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
    handler = RotatingFileHandler(
        log_dir / "aidivid.log", maxBytes=MAX_BYTES, backupCount=BACKUPS, encoding="utf-8"
    )
    handler.setFormatter(JsonFormatter())
    logger.addHandler(handler)
    return logger


def log_event(event: str, **fields: Any) -> None:
    """Registra un evento con campos estructurados."""
    logging.getLogger(LOGGER_NAME).info(event, extra={"fields": fields})


def default_log_dir() -> Path:
    """Directorio de registros: AIDIVID_LOG_DIR, LOCALAPPDATA (Windows) o XDG state."""
    override = os.environ.get("AIDIVID_LOG_DIR")
    if override:
        return Path(override)
    local = os.environ.get("LOCALAPPDATA")
    if local:
        return Path(local) / "AIDivid" / "logs"
    state = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    return Path(state) / "aidivid"
