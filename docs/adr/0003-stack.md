# ADR-0003 — Pila tecnológica

- **Estado:** aceptada (revisable con los *spikes* de la Fase 1)
- **Fecha:** 2026-12-05

## Decisión

| Capa | Elección | Motivo |
|---|---|---|
| Núcleo y servidor | Python ≥ 3.12, FastAPI, Pydantic v2 | Ecosistema de IA local; tipado estático (`mypy --strict`) |
| Medios | FFmpeg/ffprobe como **proceso externo** | Aislamiento, licencia, actualizable |
| Modelo de timeline | OpenTimelineIO | Estándar abierto con adaptadores EDL/FCPXML/AAF |
| Interfaz | Web local (TypeScript, React, Vite), sin Electron | Cumple `C-03` |
| IA | Interfaces de proveedor + implementaciones locales opcionales | `C-04` |
| Gestión de entorno | `uv` con `uv.lock` | Reproducibilidad |

En la Fase 0 el paquete **no tiene dependencias de ejecución** (solo la biblioteca estándar); las de desarrollo son `ruff`, `mypy`, `pytest`, `import-linter`, `bandit`, `pip-audit` y `cyclonedx-bom`.

## Consecuencias

La red solo se permite en módulos *allowlisted* (servidor local, gestor de artefactos). Lo hace cumplir `tests/policy::test_no_network_imports`.
