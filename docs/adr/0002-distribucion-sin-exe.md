# ADR-0002 — Distribución sin instalador `.exe`

- **Estado:** aceptada
- **Fecha:** 2026-12-05

## Contexto y problema

`C-03` prohíbe el instalador `.exe`; `C-05` exige auditar todo con git. El análisis previo mostró los riesgos de ejecutables sin firma y de la auto-actualización confiada a un servidor.

## Opciones consideradas

1. Instalador NSIS / Electron empaquetado / PyInstaller — incumple `C-03`.
2. **Clon de git + lanzador que provisiona el entorno con `uv` y un lockfile** (elegida).
3. Paquete en PyPI — viable más adelante, pero añade una cadena de distribución adicional.

## Decisión

El programa se ejecuta desde un clon con `aidivid.ps1` / `aidivid.sh`, que invocan `uv run --frozen aidivid …`. No se versionan binarios. **No hay auto-actualización**: actualizar es `git pull` + verificar la etiqueta firmada. La interfaz será web local servida en `127.0.0.1` (fases siguientes).

## Consecuencias

- (+) Todo es texto auditable y reproducible desde el `uv.lock`.
- (−) Requiere Git, `uv` y Python 3.12+ (o permitir a `uv` descargarlo, lo cual es una descarga de red explícita).
- Verificación: `tests/policy::test_no_binaries_tracked`; prueba de arranque en una máquina limpia (Fase 2).
