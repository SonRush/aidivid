"""Seguimiento de rostros (F-21): decodificación de YuNet, planificador y modelo real."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from aidivid.ai.copilot import CopilotError, parse_plan_calls
from aidivid.ai.faces import SIZE, FaceTracker, decode, main_face, nms
from aidivid.ai.planner import PlanServices, build_plan
from aidivid.ai.providers import Segment
from aidivid.ai.reframe import Detection
from aidivid.core.commands import Command
from aidivid.core.project import MediaRef
from aidivid.core.timeline import Clip, Timeline, Track
from tests.ai.test_planner import calls
from tests.conftest import requires_ffmpeg

MODEL = Path(__file__).parents[2] / "models" / "face" / "face_detection_yunet_2023mar.onnx"


def _outputs(face_at: tuple[int, int, float]) -> list[np.ndarray]:
    """Salidas sintéticas con un solo rostro en la rejilla de paso 8: (columna, fila, ancho/8)."""
    col, row, size = face_at
    cls = [np.zeros((1, n, 1), np.float32) for n in (6400, 1600, 400)]
    obj = [np.zeros((1, n, 1), np.float32) for n in (6400, 1600, 400)]
    box = [np.zeros((1, n, 4), np.float32) for n in (6400, 1600, 400)]
    kps = [np.zeros((1, n, 10), np.float32) for n in (6400, 1600, 400)]
    idx = row * 80 + col
    cls[0][0, idx, 0] = obj[0][0, idx, 0] = 0.9
    box[0][0, idx, 2:] = np.log(size)
    return [*cls, *obj, *box, *kps]


def test_decode_places_the_face_in_pixels() -> None:
    faces = decode(_outputs((40, 20, 8.0)))
    assert len(faces) == 1
    x, y, w, h, score = faces[0]
    assert (x + w / 2, y + h / 2) == (40 * 8, 20 * 8)  # centro de la celda
    assert w == h == 64
    assert score == pytest.approx(0.9)


def test_nms_keeps_the_best_of_overlapping_faces() -> None:
    kept = nms([(0, 0, 10, 10, 0.7), (1, 1, 10, 10, 0.9), (50, 50, 10, 10, 0.8)])
    assert [f[4] for f in kept] == [0.9, 0.8]


def test_main_face_is_the_biggest_one() -> None:
    assert main_face([]) is None
    assert main_face([(0, 0, 10, 10, 0.9), (0, 0, 40, 40, 0.7)]) == 1


def _plan(request_center: dict[str, object], track: object) -> object:
    refs = {"m1": MediaRef("m1", "a.mp4", "video", "f1", 10.0, 1920, 1080)}
    tl = Timeline(fps=(30, 1), tracks=(Track("v1", "video", (Clip("c1", "m1", 0, 0, 300),)),))
    svc = PlanServices(media=refs.__getitem__, silences=lambda *_: [], track=track)  # type: ignore[arg-type]
    return build_plan("vertical", __import__("aidivid.ai.copilot", fromlist=["x"]).parse_plan_calls(
        calls(("reframe_vertical", {"clip_id": "c1", **request_center}))), tl, svc)  # fmt: skip


def _keyframes(plan: object) -> list[dict[str, object]]:
    command: Command = plan.steps[0].commands[0]  # type: ignore[attr-defined]
    effect = command.args["effects"][-1]
    return list(effect["params"]["center_x"]["keyframes"])


def test_planner_follows_the_face_when_center_is_omitted() -> None:
    path = [Detection(float(t), 0.2 + 0.1 * t) for t in range(10)]
    plan = _plan({}, lambda media_id: path)
    keys = _keyframes(plan)
    assert keys[0]["value"] < keys[-1]["value"]  # type: ignore[operator]
    assert "siguiendo el rostro" in plan.steps[0].summary  # type: ignore[attr-defined]


def test_planner_keeps_a_fixed_center_when_given() -> None:
    plan = _plan({"center_x": 0.3}, lambda media_id: pytest.fail("no debe detectar"))
    effect = plan.steps[0].commands[0].args["effects"][-1]  # type: ignore[attr-defined]
    assert effect["params"]["center_x"] == 0.3
    assert "fijo" in plan.steps[0].summary  # type: ignore[attr-defined]


def test_planner_centers_when_no_face_is_found() -> None:
    plan = _plan({}, lambda media_id: [])
    assert "no se detectó" in plan.steps[0].summary  # type: ignore[attr-defined]


@requires_ffmpeg
@pytest.mark.skipif(not MODEL.is_file(), reason="falta el modelo YuNet (models/face)")
def test_real_model_runs_and_finds_no_face_in_a_plain_clip(sample_video: Path) -> None:
    tracker = FaceTracker("ffmpeg", MODEL)
    assert tracker.track(str(sample_video), 320, 240, every_s=1.0) == []
    assert SIZE == 640


def _broll_services(scores: dict[str, float]) -> tuple[Timeline, PlanServices]:
    refs = {
        "m1": MediaRef("m1", "main.mp4", "video", "f1", 20.0),
        "m2": MediaRef("m2", "city.mp4", "video", "f2", 30.0),
        "m3": MediaRef("m3", "sea.mp4", "video", "f3", 30.0),
    }
    tl = Timeline(fps=(30, 1), tracks=(Track("V1", "video", (Clip("c1", "m1", 0, 0, 600),)),))
    segments = [Segment("la ciudad de noche", 1.0, 5.0), Segment("ok", 6.0, 6.5),
                Segment("el mar en calma", 8.0, 12.0)]  # fmt: skip

    def find(media_id: str, query: str, k: int) -> list[tuple[float, float]]:
        return [(4.0, scores.get(f"{media_id}:{query}", 0.05))]

    svc = PlanServices(
        media=refs.__getitem__,
        silences=lambda *_: [],
        segments=lambda media_id, lang: segments,
        find=find,
        library=lambda: list(refs.values()),
    )
    return tl, svc


def test_broll_picks_the_best_library_shot_for_each_sentence() -> None:
    tl, svc = _broll_services({"m2:la ciudad de noche": 0.3, "m3:el mar en calma": 0.28})
    plan = build_plan(
        "b-roll", parse_plan_calls(calls(("suggest_broll", {"clip_id": "c1"}))), tl, svc
    )
    step = plan.steps[0]
    inserts = [c for c in step.commands if c.op == "insert_clip"]
    assert [c.args["media_id"] for c in inserts] == ["m2", "m3"]  # la frase corta «ok» se omite
    assert inserts[0].args["start"] == 30  # empieza donde empieza la frase (1 s)
    assert step.commands[0].op == "add_track"
    assert step.commands[1].args["muted"] is True  # el B-roll no mezcla su audio


def test_broll_skips_weak_matches() -> None:
    tl, svc = _broll_services({})
    with pytest.raises(CopilotError, match="ilustra"):
        build_plan("b-roll", parse_plan_calls(calls(("suggest_broll", {"clip_id": "c1"}))), tl, svc)
