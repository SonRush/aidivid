"""Gestor de artefactos (modelos y herramientas): descarga SOLO con confirmación explícita.

Garantías (C-04, ADR-0009): nunca descarga por sí solo; exige `confirmed=True`; solo HTTPS (o
bucle local, para pruebas); verifica tamaño máximo y SHA-256 antes de dejar el archivo en su
sitio; escribe a `.part` y renombra; no sigue redirecciones a otros esquemas.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import tomllib
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from aidivid.core.errors import AIDividError

CHUNK = 1024 * 1024
ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
SHA_RE = re.compile(r"^[0-9a-f]{64}$")
LOOPBACK = frozenset({"127.0.0.1", "localhost", "::1"})
Progress = Callable[[float], None]


class ArtifactError(AIDividError):
    """Error del gestor de artefactos."""


@dataclass(frozen=True)
class Artifact:
    id: str
    url: str
    sha256: str
    size_bytes: int
    license: str
    name: str = ""
    filename: str = ""

    def validate(self) -> None:
        if not ID_RE.match(self.id):
            raise ArtifactError("identificador de artefacto no válido")
        if not SHA_RE.match(self.sha256):
            raise ArtifactError("SHA-256 no válido en el manifiesto")
        if self.size_bytes <= 0 or not self.license:
            raise ArtifactError("el manifiesto exige tamaño y licencia")
        parsed = urllib.parse.urlparse(self.url)
        if parsed.scheme != "https" and not (
            parsed.scheme == "http" and parsed.hostname in LOOPBACK
        ):
            raise ArtifactError("solo se admiten URLs https")

    @property
    def stored_name(self) -> str:
        return self.filename or Path(urllib.parse.urlparse(self.url).path).name or self.id


def load_manifest(path: Path) -> list[Artifact]:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    if data.get("schema") != 1:
        raise ArtifactError("versión de manifiesto no soportada")
    items = []
    for raw in data.get("artifacts", []):
        item = Artifact(
            id=str(raw.get("id", "")),
            url=str(raw.get("url", "")),
            sha256=str(raw.get("sha256", "")),
            size_bytes=int(raw.get("size_bytes", 0)),
            license=str(raw.get("license", "")),
            name=str(raw.get("name", "")),
            filename=str(raw.get("filename", "")),
        )
        item.validate()
        items.append(item)
    return items


class _SameSchemeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        if urllib.parse.urlparse(newurl).scheme != urllib.parse.urlparse(req.full_url).scheme:
            raise ArtifactError("redirección a otro esquema rechazada")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class ArtifactStore:
    def __init__(self, root: Path) -> None:
        self.root = root

    def path_of(self, artifact: Artifact) -> Path:
        return self.root / artifact.id / artifact.stored_name

    def installed(self, artifact: Artifact) -> bool:
        return self.path_of(artifact).is_file()

    def disk_usage(self) -> int:
        if not self.root.is_dir():
            return 0
        return sum(f.stat().st_size for f in self.root.rglob("*") if f.is_file())

    def remove(self, artifact: Artifact) -> bool:
        target = self.root / artifact.id
        if not target.is_dir():
            return False
        shutil.rmtree(target)
        return True

    def fetch(
        self, artifact: Artifact, *, confirmed: bool, on_progress: Progress = lambda _p: None
    ) -> Path:
        """Descarga y verifica. Sin `confirmed=True` no hace nada de red."""
        if not confirmed:
            raise ArtifactError("la descarga necesita la confirmación explícita del usuario")
        artifact.validate()
        target = self.path_of(artifact)
        target.parent.mkdir(parents=True, exist_ok=True)
        part = target.with_name(target.name + ".part")
        opener = urllib.request.build_opener(_SameSchemeRedirect)
        digest = hashlib.sha256()
        received = 0
        try:
            with opener.open(artifact.url, timeout=30) as response, part.open("wb") as out:  # nosec B310 - esquema validado
                while chunk := response.read(CHUNK):
                    received += len(chunk)
                    if received > artifact.size_bytes:
                        raise ArtifactError("el archivo supera el tamaño declarado")
                    digest.update(chunk)
                    out.write(chunk)
                    on_progress(received / artifact.size_bytes)
            if received != artifact.size_bytes:
                raise ArtifactError("el tamaño descargado no coincide con el manifiesto")
            if digest.hexdigest() != artifact.sha256:
                raise ArtifactError("la huella SHA-256 no coincide: descarga rechazada")
        except (OSError, ArtifactError) as exc:
            part.unlink(missing_ok=True)
            if isinstance(exc, ArtifactError):
                raise
            raise ArtifactError(f"no se pudo descargar: {type(exc).__name__}") from exc
        os.replace(part, target)
        return target
