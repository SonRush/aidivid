#Requires -Version 5.1
<#
.SYNOPSIS
  Lanzador de AIDivid (sin instalador). Provisiona el entorno con uv y el lockfile y ejecuta el comando.
.EXAMPLE
  ./aidivid.ps1 doctor
.NOTES
  Por defecto uv NO descarga Python (no hace red sin tu permiso). Si no tienes Python 3.12+,
  define AIDIVID_ALLOW_PYTHON_DOWNLOAD=1 para permitir que uv lo descargue.
#>
$ErrorActionPreference = 'Stop'

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    [Console]::Error.WriteLine('AIDivid necesita uv (https://docs.astral.sh/uv/). Instalalo y vuelve a ejecutar este comando.')
    exit 1
}

$uvArgs = @('run', '--project', $PSScriptRoot, '--frozen')
if ($env:AIDIVID_ALLOW_PYTHON_DOWNLOAD -ne '1') { $uvArgs += '--no-python-downloads' }

& uv @uvArgs aidivid @args
exit $LASTEXITCODE
