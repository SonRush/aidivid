"""Conversión de objetos de dominio a modelos de la API."""

from __future__ import annotations

from aidivid.core.project import MediaRef
from aidivid.server.models import MediaOut


def media_out(ref: MediaRef) -> MediaOut:
    return MediaOut(
        id=ref.id,
        kind=ref.kind,
        fingerprint=ref.fingerprint,
        duration_s=ref.duration_s,
        width=ref.width,
        height=ref.height,
        video_codec=ref.video_codec,
        audio_codec=ref.audio_codec,
    )
