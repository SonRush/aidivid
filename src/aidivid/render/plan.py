"""Del timeline a un plan de render determinista (filtergraph de ffmpeg).

Mismo timeline + mismos ajustes + mismos medios => exactamente la misma cadena de filtros
(se prueba con archivos *golden*). El plan no ejecuta nada: es solo datos.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction

from aidivid.core.project import MediaRef, Settings
from aidivid.core.timeline import Clip, Timeline
from aidivid.render.errors import RenderError


@dataclass(frozen=True)
class PlanInput:
    path: str
    is_image: bool
    seconds: float  # duración mínima que debe producir la entrada (imágenes en bucle)


@dataclass(frozen=True)
class RenderPlan:
    inputs: tuple[PlanInput, ...]
    filtergraph: str
    video_label: str
    audio_label: str
    duration_frames: int
    fps: tuple[int, int]
    width: int
    height: int
    sample_rate: int

    @property
    def duration_s(self) -> float:
        return self.duration_frames * self.fps[1] / self.fps[0]


MAX_INPUTS = (
    100  # una entrada de ffmpeg por clip; más allá, la línea de comandos y la memoria se disparan
)


def _sec(frames: int, fps: tuple[int, int]) -> str:
    """Fotogramas -> segundos con 6 decimales (formato estable)."""
    return f"{float(Fraction(frames * fps[1], fps[0])):.6f}"


def _video_chain(index: int, clip: Clip, s: Settings, fps: tuple[int, int], image: bool) -> str:
    num, den = fps
    w, h = s.resolution
    trim = (
        ""
        if image
        else f"trim=start_frame={clip.source_in}:end_frame={clip.source_in + clip.duration},"
    )
    return (
        f"[{index}:v:0]fps={num}/{den},{trim}setpts=PTS-STARTPTS,"
        f"scale={w}:{h}:force_original_aspect_ratio=decrease,"
        f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black,setsar=1,format=yuv420p,"
        f"setpts=PTS+{_sec(clip.start, fps)}/TB[v{index}]"
    )


def _audio_chain(index: int, clip: Clip, s: Settings, fps: tuple[int, int]) -> str:
    start = _sec(clip.source_in, fps)
    dur = _sec(clip.duration, fps)
    delay = round(Fraction(clip.start * fps[1], fps[0]) * s.audio_sample_rate)
    return (
        f"[{index}:a:0]atrim=start={start}:duration={dur},asetpts=PTS-STARTPTS,"
        f"aresample={s.audio_sample_rate},aformat=sample_fmts=fltp:channel_layouts=stereo,"
        f"adelay=delays={delay}S:all=1[a{index}]"
    )


def build_plan(timeline: Timeline, settings: Settings, media: Mapping[str, MediaRef]) -> RenderPlan:
    """Construye el plan de render; lanza `RenderError` si no hay nada que renderizar."""
    total = timeline.duration
    if total < 1:
        raise RenderError("la línea de tiempo está vacía")
    fps = timeline.fps
    width, height = settings.resolution
    inputs: list[PlanInput] = []
    parts: list[str] = []
    overlays: list[tuple[int, Clip]] = []
    audio_indices: list[int] = []

    for track in timeline.tracks:  # el orden de las pistas es el orden de apilado
        for clip in track.sorted_clips():
            ref = media.get(clip.media_id)
            if ref is None:
                raise RenderError(f"falta el medio {clip.media_id!r} del clip {clip.id!r}")
            index = len(inputs)
            if index >= MAX_INPUTS:
                raise RenderError(
                    f"hay más de {MAX_INPUTS} clips en una exportación; "
                    "divide la edición en secciones"
                )
            is_image = ref.kind == "image"
            inputs.append(PlanInput(ref.path, is_image, float(_sec(clip.duration, fps))))
            if track.kind == "video" and ref.kind in ("video", "image"):
                parts.append(_video_chain(index, clip, settings, fps, is_image))
                overlays.append((index, clip))
            if ref.audio_codec and (track.kind == "audio" or ref.kind == "video"):
                parts.append(_audio_chain(index, clip, settings, fps))
                audio_indices.append(index)

    num, den = fps
    parts.insert(
        0,
        f"color=c=black:s={width}x{height}:r={num}/{den}:d={_sec(total, fps)},format=yuv420p[base]",
    )
    current = "base"
    for n, (index, clip) in enumerate(overlays):
        out = f"o{n}"
        window = f"between(t,{_sec(clip.start, fps)},{_sec(clip.end, fps)})"
        parts.append(f"[{current}][v{index}]overlay=eof_action=pass:enable='{window}'[{out}]")
        current = out
    video_label = current

    parts.append(
        f"anullsrc=r={settings.audio_sample_rate}:cl=stereo,atrim=duration={_sec(total, fps)},"
        f"aformat=sample_fmts=fltp[abase]"
    )
    mix_inputs = "".join(["[abase]", *(f"[a{i}]" for i in audio_indices)])
    parts.append(
        f"{mix_inputs}amix=inputs={1 + len(audio_indices)}:normalize=0:duration=first[outa]"
    )
    return RenderPlan(
        inputs=tuple(inputs),
        filtergraph=";\n".join(parts),
        video_label=video_label,
        audio_label="outa",
        duration_frames=total,
        fps=fps,
        width=width,
        height=height,
        sample_rate=settings.audio_sample_rate,
    )
