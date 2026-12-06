"""Osciloscopios de color (F-10): forma de onda, vectorscopio e histograma de un fotograma.

Se calculan sobre el fotograma RENDERIZADO de la línea de tiempo (con LUT, correcciones y capas),
con los filtros nativos de ffmpeg; el resultado es un PNG.
"""

from __future__ import annotations

import subprocess  # nosec B404 - solo ffmpeg con argumentos fijos
import tempfile
from pathlib import Path

from aidivid.media.tools import find_tool
from aidivid.render.errors import RenderError
from aidivid.render.plan import ASS_PLACEHOLDER, RenderPlan, quote_path
from aidivid.render.profiles import ffmpeg_major

SCOPE_TIMEOUT_S = 120.0
SCOPE_FILTERS = {
    "waveform": "waveform=filter=lowpass:scale=digital:graticule=green:intensity=0.25",
    "vectorscope": "vectorscope=mode=color3:graticule=green:envelope=peak",
    "histogram": "histogram=display_mode=overlay:levels_mode=logarithmic",
}


def render_scope(
    plan: RenderPlan, kind: str, frame: int, output: Path, ffmpeg: str | None = None
) -> Path:
    """Escribe en `output` (PNG) el osciloscopio `kind` del fotograma `frame` del plan."""
    if kind not in SCOPE_FILTERS:
        raise RenderError(f"osciloscopio desconocido: {kind!r}")
    if not 0 <= frame < plan.duration_frames:
        raise RenderError("el fotograma está fuera de la línea de tiempo")
    exe = ffmpeg or find_tool("ffmpeg")
    with tempfile.TemporaryDirectory(prefix="aidivid-scope-") as tmp:
        graph = plan.filtergraph
        # Solo vídeo: se quita la parte de audio (sus salidas no se usan aquí).
        if plan.audio_filtergraph:
            graph = graph[: len(graph) - len(plan.audio_filtergraph)].rstrip(";\n")
        if plan.ass_content is not None:
            ass_file = Path(tmp) / "captions.ass"
            ass_file.write_text(plan.ass_content, encoding="utf-8")
            graph = graph.replace(ASS_PLACEHOLDER, quote_path(ass_file))
        graph += (
            f";\n[{plan.video_label}]trim=start_frame={frame}:end_frame={frame + 1},"
            f"setpts=PTS-STARTPTS,{SCOPE_FILTERS[kind]},format=rgb24[scope]"
        )
        script = Path(tmp) / "graph.txt"
        script.write_text(graph, encoding="utf-8")
        option = (
            "-/filter_complex" if ffmpeg_major(exe) == 0 or ffmpeg_major(exe) >= 7
            else "-filter_complex_script"
        )  # fmt: skip
        args = [exe, "-hide_banner", "-nostdin", "-v", "error"]
        for item in plan.inputs:
            args += ["-protocol_whitelist", "file"]
            if item.is_image:
                args += ["-loop", "1", "-framerate", f"{plan.fps[0]}/{plan.fps[1]}"]
                args += ["-t", f"{item.seconds:.6f}"]
            args += ["-i", item.path]
        args += [option, str(script), "-map", "[scope]", "-frames:v", "1", "-y", str(output)]
        try:
            done = subprocess.run(  # noqa: S603  # nosec B603 - lista fija, sin shell
                args, capture_output=True, text=True, timeout=SCOPE_TIMEOUT_S, check=False,
                stdin=subprocess.DEVNULL,
            )  # fmt: skip
        except subprocess.TimeoutExpired:
            output.unlink(missing_ok=True)
            raise RenderError("el osciloscopio tardó demasiado") from None
    if done.returncode != 0 or not output.is_file():
        output.unlink(missing_ok=True)
        tail = done.stderr.strip().splitlines()[-1:] or ["sin detalle"]
        raise RenderError(f"no se pudo calcular el osciloscopio ({tail[0]})")
    return output
