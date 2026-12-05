# AIDivid — AI Director Video

Editor de vídeo con IA **local**, **abierto** y **sin cuentas**. Se ejecuta desde un clon de git, sin instalador `.exe`.

> **Estado: Fase 0 (cimientos).** Todavía no es un editor. Hoy existe el repositorio, la gobernanza, las puertas de calidad y el comando de diagnóstico `aidivid doctor`. El plan completo está en [PLAN.md](PLAN.md).

## Principios (son requisitos verificables)

| | |
|---|---|
| Sin registro ni cuentas | No existe código de login, licencias, HWID, pagos ni marca de agua. |
| Sin telemetría | Cero envío de datos. Un informe de fallo es un archivo local que tú revisas. |
| Local | El servidor (fases siguientes) escucha solo en `127.0.0.1` con token por arranque. |
| Red saliente desactivada por defecto | Solo por acción explícita; hoy el código no importa ninguna biblioteca de red (lo comprueba un test). |
| Sin binarios versionados | Todo artefacto externo irá en un manifiesto con versión, licencia y SHA-256. |
| Auditable | Historial por git, lockfiles, SBOM y CI público. |

## Probar la Fase 0

Requisitos: [Git](https://git-scm.com), [uv](https://docs.astral.sh/uv/) y Python 3.12 o superior. FFmpeg es opcional por ahora (`doctor` te dice si lo ve).

```powershell
git clone <url-del-repositorio> aidivid
cd aidivid
./aidivid.ps1 doctor
```

En Linux o macOS: `./aidivid.sh doctor`.

`doctor` no hace ninguna llamada de red. Con `--json` devuelve el diagnóstico en JSON; el código de salida es `1` si algún chequeo crítico falla.

## Desarrollo

```powershell
uv sync --frozen        # entorno de desarrollo desde uv.lock
uv run ruff check . ; uv run ruff format --check .
uv run mypy
uv run lint-imports
uv run pytest
uvx reuse lint
```

Lee [CONTRIBUTING.md](CONTRIBUTING.md) y [docs/process.md](docs/process.md) antes de abrir un PR.

## Documentación

- [PLAN.md](PLAN.md) — plan por fases.
- [docs/requirements.md](docs/requirements.md) — requisitos con criterios de aceptación.
- [docs/threat-model.md](docs/threat-model.md) — modelo de amenazas.
- [docs/adr/](docs/adr/) — decisiones de arquitectura.
- [PROVENANCE.md](PROVENANCE.md) — procedencia del material heredado.

## Licencia

Código bajo [Apache-2.0](LICENSE). El texto del Código de Conducta es CC BY 4.0. Cumple la especificación [REUSE](https://reuse.software).
