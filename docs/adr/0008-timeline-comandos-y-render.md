# ADR-0008 — Timeline inmutable, comandos y render por plan

- **Estado:** aceptada
- **Fecha:** 2026-12-05

## Decisiones
1. **Tiempo en fotogramas enteros** a la frecuencia del proyecto (sin coma flotante); `source_in` y `duration` también. Las conversiones a segundos ocurren solo al generar el filtergraph, con 6 decimales (formato estable).
2. **Timeline inmutable.** Cada comando es una función pura `Timeline -> Timeline`; deshacer es restaurar la instantánea anterior. Esto hace trivial la propiedad "aplicar y deshacer todo vuelve al inicio" (verificada con Hypothesis) y que un comando fallido no pueda dejar estado a medias.
3. **Único camino de mutación:** comandos validados (`op` + `args`, validación estricta). UI, IA y MCP solo emiten comandos; las propuestas de IA se aplican como **transacción** deshacible de un paso.
4. **Persistencia:** el timeline se guarda como **OpenTimelineIO** (`project.otio`) vía `interchange/otio.py`; los ids y la frecuencia exacta viajan en metadatos. `project.json` guarda ajustes y medios.
5. **Recuperación (NF-05):** cada comando se añade a `journal/commands.jsonl` con `fsync`; guardar vacía el diario; al abrir se reaplica (la última línea truncada por una caída se ignora). Pérdida máxima: el último comando en vuelo, muy por debajo de 30 s.
6. **Render:** `build_plan` produce una cadena de filtros **determinista** (prueba *golden*); se pasa a ffmpeg con `-filter_complex_script` (sin límite de línea de comandos). Las pistas se apilan con `overlay`; el audio de clips de vídeo se incluye, y las pistas de audio se mezclan con `amix` sobre silencio base.
7. **Límite:** una entrada de ffmpeg por clip, máximo **100 clips por exportación** (evita línea de comandos y memoria desbordadas). Superarlo da un error claro. *Pendiente:* render por tramos con concatenación (ver BITACORA).
8. **Exportación:** perfil → lista de codificadores preferidos; se usa el primero disponible y se **recurre al siguiente si falla** (p. ej. NVENC sin GPU). Se escribe en `*.part`, se verifica con `ffprobe` (duración ±2 fotogramas) y se renombra; cancelar borra el parcial.
9. **Progreso por sondeo** (`GET /v1/exports/{id}`), no SSE: más simple y suficiente para un cliente local. SSE queda como mejora.

## Consecuencias
- `render` depende de `core` y `media`; `server` orquesta. El contrato OpenAPI cubre timeline, comandos, deshacer/rehacer, exportaciones y perfiles; una prueba verifica que la app coincide con él.
