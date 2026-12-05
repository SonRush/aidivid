"""Métricas de evaluación de IA: tasa de error de palabras (WER) y precisión de cortes."""

from __future__ import annotations

import re
from collections.abc import Sequence

_TOKEN = re.compile(r"[\w']+", re.UNICODE)


def tokens(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


def wer(reference: str, hypothesis: str) -> float:
    """Distancia de Levenshtein entre palabras dividida por las palabras de la referencia."""
    ref, hyp = tokens(reference), tokens(hypothesis)
    if not ref:
        return 0.0 if not hyp else 1.0
    previous = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        row = [i]
        for j, h in enumerate(hyp, 1):
            row.append(min(previous[j] + 1, row[j - 1] + 1, previous[j - 1] + (r != h)))
        previous = row
    return previous[-1] / len(ref)


def cut_precision(
    expected: Sequence[tuple[float, float]],
    found: Sequence[tuple[float, float]],
    tolerance_s: float = 0.2,
) -> tuple[float, float]:
    """(precisión, exhaustividad) de intervalos hallados frente a los esperados."""

    def near(a: tuple[float, float], b: tuple[float, float]) -> bool:
        return abs(a[0] - b[0]) <= tolerance_s and abs(a[1] - b[1]) <= tolerance_s

    hits = sum(any(near(f, e) for e in expected) for f in found)
    covered = sum(any(near(f, e) for f in found) for e in expected)
    return (hits / len(found) if found else 1.0, covered / len(expected) if expected else 1.0)
