"""Voz y quitar fondo: pruebas unitarias siempre; con modelos reales solo si están descargados."""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from aidivid.ai.matting import SIZE, BackgroundRemover, postprocess, preprocess
from aidivid.ai.providers import AIUnavailableError
from aidivid.ai.tts import PiperSynthesizer

ROOT = Path(__file__).resolve().parents[2]
VOICE = ROOT / "models/piper/es/es_ES/davefx/medium/es_ES-davefx-medium.onnx"
U2NET = ROOT / "models/rembg/u2net.onnx"
FFMPEG = shutil.which("ffmpeg")


def test_preprocess_and_postprocess_shapes() -> None:
    tensor = preprocess(bytes(SIZE * SIZE * 3))
    assert tensor.shape == (1, 3, SIZE, SIZE)
    assert tensor.dtype == np.float32
    with pytest.raises(AIUnavailableError):
        preprocess(b"corto")
    flat = postprocess(np.zeros((1, SIZE, SIZE), dtype=np.float32))
    assert flat == bytes(SIZE * SIZE)
    ramp = postprocess(np.linspace(0, 5, SIZE * SIZE, dtype=np.float32).reshape(SIZE, SIZE))
    assert ramp[0] == 0
    assert ramp[-1] == 255


def test_missing_models_are_domain_errors(tmp_path: Path) -> None:
    with pytest.raises(AIUnavailableError):
        BackgroundRemover("ffmpeg", tmp_path / "no.onnx")
    with pytest.raises(AIUnavailableError):
        PiperSynthesizer(tmp_path / "no.onnx")


@pytest.mark.skipif(
    not VOICE.is_file() or importlib.util.find_spec("piper") is None,
    reason="sin voz/piper (GPL, externo)",
)
def test_piper_synthesizes_playable_wav(tmp_path: Path) -> None:
    synth = PiperSynthesizer(VOICE)
    out = synth.synthesize("Hola, prueba de voz local.", tmp_path / "v.wav")
    assert out.stat().st_size > 10_000
    for bad in ("", "x" * 6000):
        with pytest.raises(AIUnavailableError):
            synth.synthesize(bad, tmp_path / "v.wav")
    with pytest.raises(AIUnavailableError):
        synth.synthesize("hola", tmp_path / "v.mp3")


@pytest.mark.skipif(
    FFMPEG is None or not U2NET.is_file() or importlib.util.find_spec("onnxruntime") is None,
    reason="sin ffmpeg/u2net/onnxruntime",
)
def test_background_removal_makes_transparent_png(tmp_path: Path) -> None:
    assert FFMPEG
    src = tmp_path / "in.png"
    subprocess.run(
        [FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i",
         "color=c=0x3060c0:s=320x240,drawbox=x=100:y=60:w=120:h=130:color=orange:t=fill",
         "-frames:v", "1", str(src)],
        check=True,
    )  # fmt: skip
    out = BackgroundRemover(FFMPEG, U2NET).remove(src, tmp_path / "out.png")
    probe = subprocess.run(
        [FFMPEG.replace("ffmpeg", "ffprobe"), "-v", "error", "-show_entries", "stream=pix_fmt",
         "-of", "csv=p=0", str(out)],
        capture_output=True, text=True, check=True,
    )  # fmt: skip
    assert probe.stdout.strip() == "rgba"
    assert not list(tmp_path.glob("*.gray"))
