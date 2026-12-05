"""Detección del dispositivo de cómputo para IA, con degradación a CPU y mensajes claros."""

from __future__ import annotations

import shutil
from collections.abc import Callable
from dataclasses import dataclass

Which = Callable[[str], str | None]


@dataclass(frozen=True)
class Device:
    kind: str  # "cuda" | "cpu"
    detail: str


def detect_device(which: Which = shutil.which) -> Device:
    if which("nvidia-smi"):
        return Device("cuda", "GPU NVIDIA detectada")
    return Device("cpu", "Sin GPU compatible: la IA usará CPU (más lenta)")
