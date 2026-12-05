#!/bin/sh
# Lanzador de AIDivid (sin instalador). Provisiona el entorno con uv y el lockfile y ejecuta el comando.
# Por defecto uv NO descarga Python (no hace red sin tu permiso). Define AIDIVID_ALLOW_PYTHON_DOWNLOAD=1
# para permitir que uv lo descargue si no tienes Python 3.12+.
set -eu

if ! command -v uv >/dev/null 2>&1; then
  echo "AIDivid necesita uv (https://docs.astral.sh/uv/). Instalalo y vuelve a ejecutar este comando." >&2
  exit 1
fi

here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
if [ "${AIDIVID_ALLOW_PYTHON_DOWNLOAD:-0}" = "1" ]; then
  exec uv run --project "$here" --frozen aidivid "$@"
fi
exec uv run --project "$here" --frozen --no-python-downloads aidivid "$@"
