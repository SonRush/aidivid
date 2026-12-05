"""Sincronización multicámara por correlación cruzada de audio (F-23)."""

from __future__ import annotations

import subprocess  # nosec B404 - solo ffmpeg con argumentos fijos
from collections.abc import Callable

import numpy as np

from aidivid.core.errors import AIDividError

RATE = 8000
MAX_SECONDS = 120
Decoder = Callable[[str], "np.ndarray[tuple[int], np.dtype[np.float32]]"]


class SyncError(AIDividError):
    """No se pudo estimar el desfase."""


def decode_mono(ffmpeg: str, path: str) -> np.ndarray[tuple[int], np.dtype[np.float32]]:
    """Audio mono de 8 kHz como float32 (máximo 2 minutos)."""
    done = subprocess.run(  # noqa: S603  # nosec B603 - lista fija, sin shell
        [ffmpeg, "-v", "error", "-nostdin", "-protocol_whitelist", "file", "-i", path, "-vn",
         "-ac", "1", "-ar", str(RATE), "-t", str(MAX_SECONDS), "-f", "f32le", "-"],
        capture_output=True, timeout=300, check=False, stdin=subprocess.DEVNULL,
    )  # fmt: skip
    if done.returncode != 0 or len(done.stdout) < 4 * RATE // 4:
        raise SyncError("no se pudo leer el audio (¿el medio no tiene audio?)")
    return np.frombuffer(done.stdout, dtype=np.float32).copy()


def estimate_offset(
    reference: np.ndarray[tuple[int], np.dtype[np.float32]],
    other: np.ndarray[tuple[int], np.dtype[np.float32]],
) -> tuple[float, float]:
    """Segundos que `other` va RETRASADO respecto a `reference`, y la confianza (0..1).

    Positivo: el mismo sonido aparece más tarde en `other`.
    """
    a = reference - reference.mean()
    b = other - other.mean()
    if not a.any() or not b.any():
        raise SyncError("el audio es silencioso: no hay nada que correlacionar")
    size = 1 << (len(a) + len(b) - 1).bit_length()
    corr = np.fft.irfft(np.fft.rfft(b, size) * np.conj(np.fft.rfft(a, size)), size)
    lags = np.concatenate([corr[: len(b)], corr[size - len(a) + 1 :]])
    offsets = np.concatenate([np.arange(len(b)), np.arange(-len(a) + 1, 0)])
    best = int(np.argmax(lags))
    norm = float(np.sqrt(float((a * a).sum()) * float((b * b).sum())))
    return float(offsets[best]) / RATE, min(max(float(lags[best]) / norm, 0.0), 1.0)
