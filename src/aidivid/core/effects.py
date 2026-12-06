"""Efectos de clip con esquema (tipo, parámetros validados y rangos) y animación por fotogramas."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from aidivid.core.errors import AIDividError
from aidivid.core.keyframes import Easing, Keyframe, KeyframeError, validate


class EffectError(AIDividError):
    """Efecto o parámetros inválidos."""


@dataclass(frozen=True)
class Animated:
    """Parámetro animado: lista de fotogramas clave (frames relativos al inicio del clip)."""

    keyframes: tuple[Keyframe, ...]


ParamValue = float | Animated


@dataclass(frozen=True)
class ParamSpec:
    minimum: float
    maximum: float
    default: float
    animatable: bool = False
    integer: bool = False


@dataclass(frozen=True)
class Effect:
    type: str
    params: Mapping[str, ParamValue]

    def get(self, name: str) -> ParamValue:
        return self.params[name]


SPECS: Mapping[str, Mapping[str, ParamSpec]] = {
    "brightness_contrast": {
        "brightness": ParamSpec(-1.0, 1.0, 0.0, animatable=True),
        "contrast": ParamSpec(0.0, 4.0, 1.0, animatable=True),
    },
    "saturation": {"amount": ParamSpec(0.0, 3.0, 1.0, animatable=True)},
    # Cualificador por color: `band` 0=todos, 1=rojos, 2=amarillos, 3=verdes, 4=cianes, 5=azules,
    # 6=magentas; ajusta solo esa banda de color.
    "hsl": {
        "band": ParamSpec(0, 6, 0, integer=True),
        "hue": ParamSpec(-180.0, 180.0, 0.0),
        "saturation": ParamSpec(-1.0, 1.0, 0.0),
        "intensity": ParamSpec(-1.0, 1.0, 0.0),
    },
    # Rueda de color por zonas (sombras, medios, luces), cada canal de -1 a 1.
    "color_balance": {
        f"{zone}_{ch}": ParamSpec(-1.0, 1.0, 0.0)
        for zone in ("shadows", "mids", "highs")
        for ch in ("r", "g", "b")
    },
    "blur": {"sigma": ParamSpec(0.0, 50.0, 2.0)},
    "fade_in": {"frames": ParamSpec(1, 600, 15, integer=True)},
    "fade_out": {"frames": ParamSpec(1, 600, 15, integer=True)},
    # Fundido cruzado con el clip anterior de la pista (si termina justo donde empieza este).
    "crossfade": {"frames": ParamSpec(1, 300, 15, integer=True)},
    "reframe": {
        "center_x": ParamSpec(0.0, 1.0, 0.5, animatable=True),
        "aspect_w": ParamSpec(1, 32, 9, integer=True),
        "aspect_h": ParamSpec(1, 32, 16, integer=True),
    },
    "lut": {},  # el nombre del archivo viaja en `params["file"]` (texto), ver parse_effect
}
TEXT_PARAMS: Mapping[str, tuple[str, ...]] = {"lut": ("file",)}


def _number(name: str, raw: Any, spec: ParamSpec) -> float:
    if isinstance(raw, bool) or not isinstance(raw, int | float):
        raise EffectError(f"el parámetro {name!r} debe ser un número")
    value = float(raw)
    if spec.integer and value != int(value):
        raise EffectError(f"el parámetro {name!r} debe ser entero")
    if not spec.minimum <= value <= spec.maximum:
        raise EffectError(f"{name!r} fuera de rango [{spec.minimum}, {spec.maximum}]")
    return value


def _animated(name: str, raw: Mapping[str, Any], spec: ParamSpec) -> Animated:
    if not spec.animatable:
        raise EffectError(f"el parámetro {name!r} no admite animación")
    items = raw.get("keyframes")
    if set(raw) != {"keyframes"} or not isinstance(items, list):
        raise EffectError("la animación debe ser {'keyframes': [...]}")
    frames: list[Keyframe] = []
    for item in items:
        if not isinstance(item, dict) or not {"frame", "value"} <= set(item) <= {
            "frame",
            "value",
            "easing",
        }:
            raise EffectError("cada fotograma clave necesita frame y value (y opcional easing)")
        frame = item["frame"]
        if isinstance(frame, bool) or not isinstance(frame, int):
            raise EffectError("frame debe ser entero")
        easing: Easing = None
        if item.get("easing") is not None:
            raw_easing = item["easing"]
            if not (isinstance(raw_easing, list) and len(raw_easing) == 4):
                raise EffectError("easing debe ser [x1, y1, x2, y2]")
            x1, y1, x2, y2 = (float(v) for v in raw_easing)
            easing = (x1, y1, x2, y2)
        frames.append(Keyframe(frame, _number(name, item["value"], spec), easing))
    try:
        validate(frames)
    except KeyframeError as exc:
        raise EffectError(str(exc)) from exc
    return Animated(tuple(frames))


def parse_effect(data: Mapping[str, Any]) -> Effect:
    """Valida un efecto descrito como `{type, params}`; rellena los valores por defecto."""
    if set(data) - {"type", "params"}:
        raise EffectError("un efecto solo tiene 'type' y 'params'")
    kind = data.get("type")
    if not isinstance(kind, str) or kind not in SPECS:
        raise EffectError(f"efecto desconocido: {kind!r}")
    raw_params = data.get("params", {})
    if not isinstance(raw_params, dict):
        raise EffectError("'params' debe ser un objeto")
    specs = SPECS[kind]
    texts = TEXT_PARAMS.get(kind, ())
    unknown = set(raw_params) - set(specs) - set(texts)
    if unknown:
        raise EffectError(f"parámetros desconocidos: {sorted(unknown)}")
    params: dict[str, ParamValue | str] = {}
    for name, spec in specs.items():
        raw = raw_params.get(name, spec.default)
        params[name] = (
            _animated(name, raw, spec) if isinstance(raw, dict) else _number(name, raw, spec)
        )
    for name in texts:
        value = raw_params.get(name)
        if (
            not isinstance(value, str)
            or not value
            or "/" in value
            or "\\" in value
            or value.startswith(".")
        ):
            raise EffectError(f"{name!r} debe ser un nombre de archivo simple")
        params[name] = value
    return Effect(kind, params)  # type: ignore[arg-type]


def effect_to_dict(effect: Effect) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name, value in effect.params.items():
        if isinstance(value, Animated):
            out[name] = {
                "keyframes": [
                    {
                        "frame": k.frame,
                        "value": k.value,
                        **({"easing": list(k.easing)} if k.easing else {}),
                    }
                    for k in value.keyframes
                ]
            }
        else:
            out[name] = value
    return {"type": effect.type, "params": out}


def shift_effects(effects: tuple[Effect, ...], removed: int) -> tuple[Effect, ...]:
    """Reubica los fotogramas clave cuando se quitan `removed` fotogramas del inicio del clip.

    `removed` negativo (el clip se alarga por delante) desplaza los fotogramas hacia delante.
    """
    from aidivid.core.keyframes import evaluate  # noqa: PLC0415

    if removed == 0:
        return effects
    shifted: list[Effect] = []
    for effect in effects:
        params: dict[str, ParamValue] = {}
        for name, value in effect.params.items():
            if isinstance(value, Animated):
                if removed > 0:
                    kept = [k for k in value.keyframes if k.frame > removed]
                    head = Keyframe(0, evaluate(value.keyframes, removed))
                    moved = [Keyframe(k.frame - removed, k.value, k.easing) for k in kept]
                    keyframes = (head, *moved)
                else:
                    keyframes = tuple(
                        Keyframe(k.frame - removed, k.value, k.easing) for k in value.keyframes
                    )
                params[name] = Animated(keyframes)
            else:
                params[name] = value
        shifted.append(Effect(effect.type, params))
    return tuple(shifted)
