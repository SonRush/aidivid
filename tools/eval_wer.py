# SPDX-FileCopyrightText: 2026 AIDivid contributors
# SPDX-License-Identifier: Apache-2.0
"""Mide el WER base de un modelo Whisper local con un audio y su texto de referencia.

Uso: uv run --extra ai python tools/eval_wer.py MODELO_DIR AUDIO.wav "texto de referencia" [idioma]
No usa red (modelo local) y no escribe archivos.
"""

import sys
import time
from pathlib import Path

from aidivid.ai.eval import wer
from aidivid.ai.whisper import WhisperTranscriber


def main() -> None:
    model, audio, ref = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
    lang = sys.argv[4] if len(sys.argv) > 4 else None
    start = time.time()
    segments = WhisperTranscriber(model).transcribe(audio, language=lang)
    hyp = " ".join(s.text.strip() for s in segments)
    print(f"WER={wer(ref, hyp):.3f} segundos={time.time() - start:.1f}\n{hyp}")  # noqa: T201


if __name__ == "__main__":
    main()
