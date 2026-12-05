"""AIDivid (AI Director Video): editor de vídeo con IA local, abierto y sin cuentas."""

from importlib import metadata

try:
    __version__ = metadata.version("aidivid")
except metadata.PackageNotFoundError:  # ejecutado sin instalar (p. ej. desde el árbol de fuentes)
    __version__ = "0.0.0+unknown"

__all__ = ["__version__"]
