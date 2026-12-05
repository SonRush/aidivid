# AIDivid — AI Director Video

Editor de vídeo con IA **local**, **abierto** y **sin cuentas**. Se ejecuta desde un clon de git, sin instalador `.exe`.

> **Estado: candidato a 0.1 (fases 0-9 hechas, con reservas).** Edita (cortes, efectos, color/LUT, audio, subtítulos), exporta, importa/exporta EDL/FCPXML/OTIO, tiene propuestas de IA revisables y servidor MCP. Lo que falta o necesita tu decisión está en [BITACORA.md](BITACORA.md); el plan, en [PLAN.md](PLAN.md); la documentación, en [docs/](docs/README.md).

## Principios (son requisitos verificables)

| | |
|---|---|
| Sin registro ni cuentas | No existe código de login, licencias, HWID, pagos ni marca de agua. |
| Sin telemetría | Cero envío de datos. Un informe de fallo es un archivo local que tú revisas. |
| Local | El servidor escucha solo en `127.0.0.1`, con token por arranque y comprobación de `Host`/`Origin`. |
| Red saliente desactivada por defecto | Solo por acción explícita; fuera de `server/` el código no importa bibliotecas de red y los tests bloquean toda conexión que no sea de bucle local. |
| Sin binarios versionados | Todo artefacto externo irá en un manifiesto con versión, licencia y SHA-256. |
| Auditable | Historial por git, lockfiles, SBOM y CI público. |

## Probar

Requisitos: [Git](https://git-scm.com), [uv](https://docs.astral.sh/uv/), Python 3.12 o superior y [FFmpeg](https://ffmpeg.org) en el PATH (o `AIDIVID_FFMPEG` / `AIDIVID_FFPROBE`). Para la interfaz compilada, Node 24 y pnpm (solo mientras no haya releases).

```powershell
git clone https://github.com/SonRush/aidivid.git
cd aidivid
cd apps/ui; pnpm install; pnpm build; cd ../..
./aidivid.ps1 run
```

En Linux o macOS: `./aidivid.sh run`. `run` imprime una dirección con un token de un solo uso (`http://127.0.0.1:<puerto>/#token=…`) y abre el navegador; `--no-browser` lo evita. Sin la UI compilada, el servidor muestra una página que explica cómo compilarla.

`./aidivid.ps1 doctor` diagnostica tu equipo sin red (`--json` para salida máquina; código de salida `1` si falla algo crítico).

## Desarrollo

```powershell
uv sync
uv run ruff check . ; uv run mypy ; uv run lint-imports ; uv run pytest
cd apps/ui; pnpm run lint; pnpm run typecheck; pnpm run e2e   # e2e: PW_CHANNEL=msedge usa Edge ya instalado
```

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
