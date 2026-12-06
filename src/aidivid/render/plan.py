"""Del timeline a un plan de render determinista (filtergraph de ffmpeg).

Mismo timeline + mismos ajustes + mismos medios => exactamente la misma cadena de filtros
(se prueba con archivos *golden*). El plan no ejecuta nada: es solo datos.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from fractions import Fraction
from itertools import pairwise
from pathlib import Path

from aidivid.core.effects import Animated, Effect
from aidivid.core.project import MediaRef, Settings
from aidivid.core.timeline import Clip, Timeline, Track
from aidivid.render.ass import build_ass
from aidivid.render.errors import RenderError
from aidivid.render.expr import expression

# Una entrada de ffmpeg por clip; más allá se disparan la línea de comandos y la memoria.
MAX_INPUTS = 100
ASS_PLACEHOLDER = "@@ASS@@"
DUCK = "threshold=0.03:ratio=8:attack=20:release=300:makeup=1"


@dataclass(frozen=True)
class PlanInput:
    path: str
    is_image: bool
    seconds: float  # duración mínima que debe producir la entrada (imágenes en bucle)


@dataclass(frozen=True)
class RenderPlan:
    inputs: tuple[PlanInput, ...]
    filtergraph: str
    audio_filtergraph: str  # solo la parte de audio (medición de sonoridad)
    video_label: str
    audio_label: str
    duration_frames: int
    fps: tuple[int, int]
    width: int
    height: int
    sample_rate: int
    ass_content: str | None = None

    @property
    def duration_s(self) -> float:
        return self.duration_frames * self.fps[1] / self.fps[0]


def _frames(effect: Effect) -> int:
    value = effect.params["frames"]
    return int(value) if isinstance(value, int | float) else 0


def _sec(frames: int, fps: tuple[int, int]) -> str:
    """Fotogramas -> segundos con 6 decimales (formato estable)."""
    return f"{float(Fraction(frames * fps[1], fps[0])):.6f}"


def quote_path(path: Path) -> str:
    """Ruta como valor de opción de filtro (comillas simples y `:` escapado)."""
    return "'" + path.as_posix().replace(":", "\\:").replace("'", "") + "'"


_BANDS = ("a", "r", "y", "g", "c", "b", "m")


def _num(effect: Effect, name: str) -> float:
    value = effect.params[name]
    return float(value) if isinstance(value, int | float) else 0.0


def _hsl_filter(effect: Effect) -> str | None:
    hue, sat, inten = (_num(effect, n) for n in ("hue", "saturation", "intensity"))
    if hue == sat == inten == 0.0:
        return None
    band = _BANDS[int(_num(effect, "band"))]
    return f"huesaturation=hue={hue:.3f}:saturation={sat:.3f}:intensity={inten:.3f}:colors={band}"


def _balance_filter(effect: Effect) -> str | None:
    keys = {"shadows": "s", "mids": "m", "highs": "h"}
    parts = [
        f"{ch}{short}={_num(effect, f'{zone}_{ch}'):.3f}"
        for zone, short in keys.items()
        for ch in ("r", "g", "b")
    ]
    if all(_num(effect, f"{z}_{c}") == 0.0 for z in keys for c in "rgb"):
        return None
    return "colorbalance=" + ":".join(parts)


def _color_effect(effect: Effect, fps: tuple[int, int]) -> str | None:
    p = effect.params
    if effect.type == "brightness_contrast":
        b, c = expression(p["brightness"], fps), expression(p["contrast"], fps)
        animated = isinstance(p["brightness"], Animated) or isinstance(p["contrast"], Animated)
        return f"eq=brightness='{b}':contrast='{c}'" + (":eval=frame" if animated else "")
    if effect.type == "saturation":
        animated = isinstance(p["amount"], Animated)
        return f"eq=saturation='{expression(p['amount'], fps)}'" + (
            ":eval=frame" if animated else ""
        )
    if effect.type == "hsl":
        return _hsl_filter(effect)
    if effect.type == "color_balance":
        return _balance_filter(effect)
    if effect.type == "blur":
        sigma = p["sigma"]
        if isinstance(sigma, Animated):  # pragma: no cover - el esquema no permite animar blur
            raise RenderError("el desenfoque no admite animación")
        return f"gblur=sigma={sigma:.3f}" if sigma > 0 else None
    return None


def _reframe_filters(clip: Clip, fps: tuple[int, int]) -> list[str]:
    """Recorte con relación de aspecto fija y centro animable (antes de escalar)."""
    out: list[str] = []
    for effect in clip.effects:
        if effect.type != "reframe":
            continue
        aw, ah = _int_param(effect, "aspect_w"), _int_param(effect, "aspect_h")
        center = expression(effect.params["center_x"], fps)
        out.append(
            f"crop=w='min(iw,ih*{aw}/{ah})':h='min(ih,iw*{ah}/{aw})':"
            f"x='(iw-ow)*clip({center},0,1)':y='(ih-oh)/2'"
        )
    return out


def _int_param(effect: Effect, name: str) -> int:
    value = effect.params[name]
    return int(value) if isinstance(value, int | float) else 1


def _video_effects(clip: Clip, fps: tuple[int, int], assets_dir: Path | None) -> list[str]:
    filters: list[str] = []
    for effect in clip.effects:
        color = _color_effect(effect, fps)
        if color:
            filters.append(color)
        elif effect.type == "lut":
            if assets_dir is None:
                raise RenderError("el clip usa una LUT pero el proyecto no tiene carpeta de LUTs")
            lut = assets_dir / str(effect.params["file"])
            if not lut.is_file():
                raise RenderError(f"falta la LUT {effect.params['file']!r}")
            filters.append(f"lut3d=file={quote_path(lut)}")
        elif effect.type == "fade_in":
            filters.append(f"fade=t=in:st=0:d={_sec(_frames(effect), fps)}")
        elif effect.type == "crossfade":  # entra con transparencia sobre el clip anterior
            filters.append(f"format=yuva420p,fade=t=in:st=0:d={_sec(_frames(effect), fps)}:alpha=1")
        elif effect.type == "fade_out":
            frames = _frames(effect)
            start = max(clip.duration - frames, 0)
            filters.append(f"fade=t=out:st={_sec(start, fps)}:d={_sec(frames, fps)}")
    return filters


def _retime(clip: Clip) -> str:
    """Expresión `setpts`: igual que antes a 1x; con otra velocidad divide el tiempo."""
    return "PTS-STARTPTS" if clip.speed == 1.0 else f"(PTS-STARTPTS)/{clip.speed:.6f}"


def _span(clip: Clip, ext: int) -> int:
    """Fotogramas del medio que se leen: el clip más su cola de fundido, a su velocidad."""
    return round((clip.duration + ext) * clip.speed)


def _atempo(speed: float) -> str:
    """`atempo` solo admite de 0.5 a 2 por etapa: se encadenan para cubrir de 0.25 a 4."""
    if speed == 1.0:
        return ""
    stages: list[float] = []
    left = speed
    while left > 2.0:
        stages.append(2.0)
        left /= 2.0
    while left < 0.5:
        stages.append(0.5)
        left /= 0.5
    stages.append(left)
    return "".join(f"atempo={x:.6f}," for x in stages)


def _video_chain(
    index: int,
    clip: Clip,
    s: Settings,
    fps: tuple[int, int],
    image: bool,
    assets_dir: Path | None,
    ext: int = 0,
) -> str:
    num, den = fps
    w, h = s.resolution
    trim = (
        ""
        if image
        else f"trim=start_frame={clip.source_in}:end_frame={clip.source_in + _span(clip, ext)},"
    )
    effects = "".join(f"{f}," for f in _video_effects(clip, fps, assets_dir))
    reframe = "".join(f"{f}," for f in _reframe_filters(clip, fps))
    return (
        f"[{index}:v:0]fps={num}/{den},{trim}setpts={_retime(clip)},{reframe}"
        f"scale={w}:{h}:force_original_aspect_ratio=decrease,"
        f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black,setsar=1,format=yuv420p,{effects}"
        f"setpts=PTS+{_sec(clip.start, fps)}/TB[v{index}]"
    )


def _audio_chain(index: int, clip: Clip, s: Settings, fps: tuple[int, int], ext: int = 0) -> str:
    start = _sec(clip.source_in, fps)
    dur = _sec(_span(clip, ext), fps)
    delay = round(Fraction(clip.start * fps[1], fps[0]) * s.audio_sample_rate)
    extra = ""
    if clip.gain_db:
        extra += f"volume={clip.gain_db:.3f}dB,"
    if ext:  # su cola se funde mientras entra el clip siguiente
        extra += f"afade=t=out:st={_sec(clip.duration, fps)}:d={_sec(ext, fps)},"
    for effect in clip.effects:
        if effect.type in ("fade_in", "crossfade"):
            extra += f"afade=t=in:st=0:d={_sec(_frames(effect), fps)},"
        elif effect.type == "fade_out":
            frames = _frames(effect)
            extra += (
                f"afade=t=out:st={_sec(max(clip.duration - frames, 0), fps)}:d={_sec(frames, fps)},"
            )
    return (
        f"[{index}:a:0]atrim=start={start}:duration={dur},asetpts=PTS-STARTPTS,"
        f"aresample={s.audio_sample_rate},aformat=sample_fmts=fltp:channel_layouts=stereo,"
        f"{_atempo(clip.speed)}{extra}adelay=delays={delay}S:all=1[a{index}]"
    )


def _mix_audio(
    timeline: Timeline, groups: dict[str, list[int]], total: int, s: Settings, fps: tuple[int, int]
) -> tuple[list[str], str]:
    """Submezcla por pista, volumen, silencio, *ducking* y mezcla final."""
    parts: list[str] = []
    active: list[Track] = [t for t in timeline.tracks if t.id in groups and not t.muted]
    keys = {t.duck_under for t in active if t.duck_under}
    final: list[str] = []
    for n, track in enumerate(active):
        ins = "".join(f"[a{i}]" for i in groups[track.id])
        count = len(groups[track.id])
        mix = (
            f"{ins}amix=inputs={count}:normalize=0:duration=longest" if count > 1 else f"{ins}anull"
        )
        vol = f",volume={track.volume_db:.3f}dB" if track.volume_db else ""
        parts.append(f"{mix}{vol}[s{n}]")
    index = {t.id: n for n, t in enumerate(active)}
    sub = {n: f"s{n}" for n in range(len(active))}
    for key in sorted(k for k in keys if k in index):
        n = index[key]
        users = [t for t in active if t.duck_under == key]
        outs = "".join(f"[k{n}_{u}]" for u in range(len(users)))
        parts.append(f"[s{n}]asplit={1 + len(users)}[m{n}]{outs}")
        sub[n] = f"m{n}"
        for u, track in enumerate(users):
            ti = index[track.id]
            parts.append(f"[s{ti}][k{n}_{u}]sidechaincompress={DUCK}[d{ti}]")
            sub[ti] = f"d{ti}"
    final = [f"[{sub[n]}]" for n in range(len(active))]
    parts.append(
        f"anullsrc=r={s.audio_sample_rate}:cl=stereo,atrim=duration={_sec(total, fps)},"
        "aformat=sample_fmts=fltp[abase]"
    )
    parts.append(
        f"[abase]{''.join(final)}amix=inputs={1 + len(final)}:normalize=0:duration=first[outa]"
    )
    return parts, "outa"


def _canvas(timeline: Timeline, resolution: tuple[int, int]) -> tuple[int, int]:
    """Lienzo vertical (p. ej. 1080x1920) si TODOS los clips de video son reencuadres 9:16.

    Sin esto el recorte vertical saldría como una franja con barras negras en un lienzo 16:9.
    """
    videos = [c for t in timeline.tracks if t.kind == "video" for c in t.clips]
    if not videos:
        return resolution

    def portrait(clip: Clip) -> bool:
        return any(
            e.type == "reframe" and _int_param(e, "aspect_w") < _int_param(e, "aspect_h")
            for e in clip.effects
        )

    width, height = resolution
    return (min(width, height), max(width, height)) if all(map(portrait, videos)) else resolution


def _crossfade_tails(timeline: Timeline) -> dict[str, int]:
    """Fotogramas que se prolonga cada clip porque el siguiente, pegado a él, se funde encima."""
    tails: dict[str, int] = {}
    for track in timeline.tracks:
        for clip, following in pairwise(track.sorted_clips()):
            fade = next((e for e in following.effects if e.type == "crossfade"), None)
            if fade is not None and following.start == clip.end:
                tails[clip.id] = min(_frames(fade), following.duration)
    return tails


def build_plan(
    timeline: Timeline,
    settings: Settings,
    media: Mapping[str, MediaRef],
    *,
    assets_dir: Path | None = None,
) -> RenderPlan:
    """Construye el plan de render; lanza `RenderError` si no hay nada que renderizar."""
    settings = replace(settings, resolution=_canvas(timeline, settings.resolution))
    total = timeline.duration
    if total < 1:
        raise RenderError("la línea de tiempo está vacía")
    fps = timeline.fps
    width, height = settings.resolution
    inputs: list[PlanInput] = []
    video_parts: list[str] = []
    audio_parts: list[str] = []
    overlays: list[tuple[int, Clip]] = []
    groups: dict[str, list[int]] = {}
    tails = _crossfade_tails(timeline)

    for track in timeline.tracks:  # el orden de las pistas es el orden de apilado
        for clip in track.sorted_clips():
            ref = media.get(clip.media_id)
            if ref is None:
                raise RenderError(f"falta el medio {clip.media_id!r} del clip {clip.id!r}")
            index = len(inputs)
            if index >= MAX_INPUTS:
                raise RenderError(
                    f"se superan {MAX_INPUTS} clips en una exportación; "
                    "divide la edición en secciones"
                )
            is_image = ref.kind == "image"
            ext = tails.get(clip.id, 0)
            inputs.append(PlanInput(ref.path, is_image, float(_sec(clip.duration + ext, fps))))
            if track.kind == "video" and ref.kind in ("video", "image"):
                video_parts.append(
                    _video_chain(index, clip, settings, fps, is_image, assets_dir, ext)
                )
                overlays.append((index, clip))
            if (
                not track.muted
                and ref.audio_codec
                and (track.kind == "audio" or ref.kind == "video")
            ):
                audio_parts.append(_audio_chain(index, clip, settings, fps, ext))
                groups.setdefault(track.id, []).append(index)

    num, den = fps
    base = (
        f"color=c=black:s={width}x{height}:r={num}/{den}:d={_sec(total, fps)},format=yuv420p[base]"
    )
    video_parts.insert(0, base)
    current = "base"
    for n, (index, clip) in enumerate(overlays):
        out = f"o{n}"
        window = f"between(t,{_sec(clip.start, fps)},{_sec(clip.end + tails.get(clip.id, 0), fps)})"
        video_parts.append(f"[{current}][v{index}]overlay=eof_action=pass:enable='{window}'[{out}]")
        current = out
    ass = None
    if timeline.captions:
        ass = build_ass(timeline.captions, fps, width, height)
        video_parts.append(f"[{current}]ass=filename={ASS_PLACEHOLDER}[vcap]")
        current = "vcap"

    mix, audio_label = _mix_audio(timeline, groups, total, settings, fps)
    audio_parts += mix
    return RenderPlan(
        inputs=tuple(inputs),
        filtergraph=";\n".join(video_parts + audio_parts),
        audio_filtergraph=";\n".join(audio_parts),
        video_label=current,
        audio_label=audio_label,
        duration_frames=total,
        fps=fps,
        width=width,
        height=height,
        sample_rate=settings.audio_sample_rate,
        ass_content=ass,
    )
