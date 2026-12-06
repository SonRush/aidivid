"""Modelos de la API (deben coincidir con contracts/openapi.yaml)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Health(_Strict):
    status: Literal["ok"] = "ok"
    version: str


FPS_CHOICES: dict[str, tuple[int, int]] = {
    "23.976": (24000, 1001),
    "24": (24, 1),
    "25": (25, 1),
    "29.97": (30000, 1001),
    "30": (30, 1),
    "50": (50, 1),
    "59.94": (60000, 1001),
    "60": (60, 1),
}


class CreateProject(_Strict):
    folder: str = Field(min_length=1)
    name: str = Field(min_length=1, max_length=200)
    fps: Literal["23.976", "24", "25", "29.97", "30", "50", "59.94", "60"] = "30"


class OpenProject(_Strict):
    folder: str = Field(min_length=1)


class ImportMedia(_Strict):
    path: str = Field(min_length=1)


class LutOut(_Strict):
    name: str


class ProjectOut(_Strict):
    id: str
    name: str
    schema_version: int
    recovered_commands: int = 0


class MediaOut(_Strict):
    id: str
    kind: Literal["video", "audio", "image"]
    fingerprint: str
    duration_s: float | None = None
    width: int | None = None
    height: int | None = None
    video_codec: str | None = None
    audio_codec: str | None = None


class FrameRate(_Strict):
    num: int
    den: int


class EffectOut(_Strict):
    type: str
    params: dict[str, Any]


class ClipOut(_Strict):
    id: str
    media_id: str
    start: int
    source_in: int
    duration: int
    gain_db: float = 0.0
    speed: float = 1.0
    effects: list[EffectOut] = Field(default_factory=list)


class TrackOut(_Strict):
    id: str
    kind: Literal["video", "audio"]
    clips: list[ClipOut]
    volume_db: float = 0.0
    muted: bool = False
    duck_under: str | None = None


class MarkerOut(_Strict):
    id: str
    frame: int
    label: str


class CaptionOut(_Strict):
    id: str
    start: int
    duration: int
    text: str
    style: str


class TimelineOut(_Strict):
    fps: FrameRate
    duration: int
    tracks: list[TrackOut]
    markers: list[MarkerOut]
    captions: list[CaptionOut] = Field(default_factory=list)
    can_undo: bool
    can_redo: bool


class CommandIn(_Strict):
    op: str
    args: dict[str, Any] = Field(default_factory=dict)


class TransactionIn(_Strict):
    commands: list[CommandIn] = Field(min_length=1, max_length=500)


class ProfileOut(_Strict):
    id: str
    label: str
    container: str
    extension: str
    available: bool


class CreateExport(_Strict):
    profile: str
    output: str = Field(min_length=1)
    overwrite: bool = False
    loudness_lufs: float | None = Field(default=None, ge=-70, le=-5)


class ProxyOut(_Strict):
    status: Literal["unneeded", "missing", "running", "ready"]


class ExportOut(_Strict):
    id: str
    profile: str
    status: Literal["queued", "running", "done", "failed", "cancelled"]
    progress: float
    error: str | None = None
    encoder: str | None = None
    duration_s: float | None = None
    output: str | None = None


class SilenceProposalIn(_Strict):
    clip_id: str = Field(min_length=1)
    threshold_db: float = Field(default=-35.0, ge=-90, le=-10)
    min_silence_s: float = Field(default=0.5, ge=0.1, le=30)
    keep_s: float = Field(default=0.15, ge=0, le=2)


class FillerProposalIn(_Strict):
    clip_id: str = Field(min_length=1)
    language: str | None = Field(default=None, max_length=10)


class TranscribeIn(_Strict):
    media_id: str = Field(min_length=1)
    language: str | None = Field(default=None, max_length=10)


class CopilotIn(_Strict):
    request: str = Field(min_length=1, max_length=1000)


class SegmentOut(_Strict):
    text: str
    start: float
    end: float


class TranscriptOut(_Strict):
    segments: list[SegmentOut]
    srt: str
    vtt: str


class ProposalOut(_Strict):
    id: str
    kind: str
    title: str
    commands: list[CommandIn]
    duration_before: int
    duration_after: int
    saved_frames: int


class PlanIn(_Strict):
    request: str = Field(min_length=1, max_length=1000)


class PlanApplyIn(_Strict):
    through: int | None = Field(default=None, ge=1)


class PlanOfferOut(_Strict):
    action: Literal["separate_voice", "synthesize_speech", "remove_background"]
    media_id: str | None = None
    text: str | None = None


class PlanStepOut(_Strict):
    tool: str
    title: str
    summary: str
    kind: Literal["edit", "offer"]
    commands: list[CommandIn]
    duration_before: int
    duration_after: int
    offer: PlanOfferOut | None = None


class SkippedStepOut(_Strict):
    tool: str
    reason: str


class PlanOut(_Strict):
    id: str
    request: str
    steps: list[PlanStepOut]
    skipped: list[SkippedStepOut]
    warnings: list[str]
    duration_before: int
    duration_after: int
    saved_frames: int


class TranscriptWordOut(_Strict):
    index: int
    text: str
    start: float
    end: float


class TranscriptWordsOut(_Strict):
    media_id: str
    word_count: int
    words: list[TranscriptWordOut]


class WordRangeIn(_Strict):
    first: int = Field(ge=0)
    last: int = Field(ge=0)


class TranscriptEditIn(_Strict):
    clip_id: str = Field(min_length=1)
    language: str | None = Field(default=None, max_length=10)
    word_count: int = Field(ge=1)
    ranges: list[WordRangeIn] = Field(min_length=1, max_length=200)


class FirstCutIn(_Strict):
    media_ids: list[str] = Field(min_length=1, max_length=20)
    target_duration_s: float = Field(ge=1, le=3600)
    order: Literal["given", "auto"] = "given"
    threshold_db: float = Field(default=-35.0, ge=-90, le=-10)
    min_silence_s: float = Field(default=0.5, ge=0.1, le=30)


class AIStatus(_Strict):
    transcriber: bool
    llm: bool
    device: str
    detail: str
    visual_search: bool = False
    stems: bool = False
    background_removal: bool = False
    face_tracking: bool = False
    speech: bool = False


class VisualSearchIn(_Strict):
    media_id: str = Field(min_length=1)
    query: str = Field(min_length=1, max_length=200)
    k: int = Field(default=5, ge=1, le=20)
    every_s: float = Field(default=2.0, ge=0.5, le=60)


class VisualHit(_Strict):
    seconds: float
    score: float


class VisualSearchOut(_Strict):
    hits: list[VisualHit]


class MediaIdIn(_Strict):
    media_id: str = Field(min_length=1)


class SpeechIn(_Strict):
    text: str = Field(min_length=1, max_length=5000)


class GeneratedFiles(_Strict):
    files: list[str]


class SyncProposalIn(_Strict):
    reference_clip_id: str = Field(min_length=1)
    clip_ids: list[str] = Field(min_length=1, max_length=16)


class RegionIn(_Strict):
    x: int = Field(ge=0, le=100_000)
    y: int = Field(ge=0, le=100_000)
    width: int = Field(ge=16, le=16384)
    height: int = Field(ge=16, le=16384)


class CaptureStartIn(_Strict):
    fps: int = Field(default=30, ge=1, le=120)
    microphone: str | None = Field(default=None, max_length=200)
    region: RegionIn | None = None


class CaptureOut(_Strict):
    id: str
    status: Literal["recording", "stopped"]


class InterchangeOut(_Strict):
    format: Literal["edl", "fcpxml", "otio"]
    filename: str
    text: str


class InterchangeImportIn(_Strict):
    format: Literal["edl", "fcpxml"]
    text: str = Field(min_length=1, max_length=20_000_000)


class QCIssueOut(_Strict):
    severity: Literal["error", "warning"]
    code: str
    message: str
    clip_id: str | None = None


class QCReport(_Strict):
    ok: bool
    issues: list[QCIssueOut]
