# ADR-0004 — Estructura del repositorio y reglas de capas

- **Estado:** aceptada
- **Fecha:** 2026-12-05

## Contexto

El plan (§4.2) proponía `packages/*`. Para la Fase 0 basta **un único paquete Python** con subpaquetes por capa, más `apps/ui`. Es más simple de versionar, auditar y probar; se podrá dividir si hace falta.

## Decisión

```
src/aidivid/
  cli.py                # interfaz de línea de comandos (capa superior)
  doctor.py             # diagnóstico local (solo biblioteca estándar)
  server/  mcp/         # capa de aplicación (fases 2 y 8)
  render/               # timeline -> plan de render
  media/ audio/ color/ ai/ interchange/
  core/                 # dominio puro, sin E/S
apps/ui/                # TypeScript/React
tests/{unit,integration,policy}/
docs/  tools/
```

Dependencias solo **hacia abajo** (verificado por `import-linter`, contrato `layers` en `pyproject.toml`): `cli` → `mcp` → `doctor | server` → `render` → `media | audio | color | ai | interchange` → `core`. `core` no importa nada del proyecto ni hace E/S.

## Consecuencias

Los PR que violen las capas fallan en CI (`NF-14`).
