"""Generación de subtítulos ASS (Advanced SubStation) deterministas para quemar con libass."""

from __future__ import annotations

from collections.abc import Sequence
from fractions import Fraction

from aidivid.core.timeline import Caption

STYLES = {
    # nombre: (alineación ASS, tamaño relativo a la altura, negrita, margen lateral relativo)
    "subtitle": (2, 0.045, 0, 0.05),
    "title": (5, 0.10, 1, 0.05),
    "lower_third": (1, 0.06, 1, 0.06),
}


def _time(frames: int, fps: tuple[int, int]) -> str:
    centis = round(Fraction(frames * fps[1], fps[0]) * 100)
    hours, rest = divmod(centis, 360_000)
    minutes, rest = divmod(rest, 6_000)
    seconds, cs = divmod(rest, 100)
    return f"{hours}:{minutes:02d}:{seconds:02d}.{cs:02d}"


def _escape(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace("{", "(")
        .replace("}", ")")
        .replace("\r", "")
        .replace("\n", "\\N")
    )


def build_ass(captions: Sequence[Caption], fps: tuple[int, int], width: int, height: int) -> str:
    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {width}",
        f"PlayResY: {height}",
        "WrapStyle: 0",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
    ]
    for name, (align, size, bold, margin) in STYLES.items():
        lines.append(
            f"Style: {name},Arial,{round(size * height)},&H00FFFFFF,&H00FFFFFF,&H00000000,"
            f"&H80000000,{bold},0,0,0,100,100,0,0,1,{max(1, round(height * 0.004))},0,{align},"
            f"{round(width * margin)},{round(width * margin)},{round(height * 0.05)},1"
        )
    lines += [
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    for c in sorted(captions, key=lambda c: (c.start, c.id)):
        lines.append(
            f"Dialogue: 0,{_time(c.start, fps)},{_time(c.end, fps)},{c.style},,0,0,0,,"
            f"{_escape(c.text)}"
        )
    return "\n".join(lines) + "\n"
