<!--
SPDX-FileCopyrightText: 2026 AIDivid contributors
SPDX-License-Identifier: Apache-2.0
-->
# Bitácora del trabajo autónomo

Registro de lo hecho sin supervisión, para revisarlo después. Cada entrada dice **qué se decidió**, **qué queda pendiente** y **qué necesita tu autorización** (nunca se hizo sin ella).

Convenciones: `[DECISIÓN]` tomada por el agente (revisable) · `[PENDIENTE]` trabajo por revisar o terminar · `[AUTORIZACIÓN]` acción que no se puede hacer sin tu permiso · `[BLOQUEO]` impedimento técnico.

## Reglas que me puse para trabajar sin supervisión
1. Solo se toca el repositorio `SonRush/aidivid` y archivos temporales de la sesión. Nada fuera de eso.
2. Sin descargas de binarios o modelos (se registran como `[AUTORIZACIÓN]`); sí se instalan dependencias de Python/npm declaradas y auditadas en `docs/license-audit.md`.
3. Sin publicar releases, etiquetas firmadas ni cambiar ajustes del repositorio en GitHub.
4. Cada fase termina con puertas locales en verde (ruff, mypy, import-linter, pytest, reuse, pip-audit) y CI en verde antes de pasar a la siguiente; si el CI falla, se arregla antes de seguir.
5. Los objetivos que no se cumplan se anotan como tales; nada se marca "hecho" sin su prueba.

## Entradas

### Fase 3 — Núcleo de edición y exportación (completada con reservas)
- **Hecho:** timeline inmutable + comandos (dividir, mover, recortar, slip, roll, eliminar con/sin cierre de hueco, duplicar, marcadores) + deshacer/rehacer + transacciones; propiedad Hypothesis (aplicar y deshacer todo = estado inicial); *snapping*; OTIO; diario de recuperación; plan de render determinista con *golden*; exportación con cola, progreso, cancelación, verificación con ffprobe y fallback de codificadores; perfiles MP4 H.264/H.265, WebM VP9, MOV ProRes; forma de onda; UI de timeline con atajos (Ctrl+Z / Ctrl+Y / Supr); e2e con edición y exportación; fuzzing básico de importación; `doctor` informa del codificador H.264.
- **[DECISIÓN]** Progreso por sondeo en vez de SSE; tiempos en fotogramas enteros; el audio de los clips de vídeo se mezcla automáticamente (ver ADR-0008).
- **[PENDIENTE]** Render por tramos: hoy hay un tope de **100 clips por exportación** (una entrada de ffmpeg por clip). Para 500 clips hay que renderizar por segmentos y concatenar.
- **[PENDIENTE]** *Slide edit*, ripple/roll multipista, atajos configurables, zoom de timeline, proxies en segundo plano y reanudación de exportaciones (no hechos; tampoco SSE).
- **[PENDIENTE]** Mutation testing ≥ 70 % en `core`: el workflow `mutation.yml` existe pero **no se ha ejecutado** (mutmut no corre en Windows); lanzarlo manualmente desde GitHub Actions y revisar.
- **[PENDIENTE]** Rendimiento NF-06/07/08/09: medido solo en el dominio puro (edición < 100 ms con 500 clips); no hay *benchmark* de apertura de 500 clips ni de memoria 4K con proxies.
- **[PENDIENTE]** Spike (a): sincronía A/V del preview en el navegador; el e2e solo comprueba que `<video>` reproduce y reporta duración.
- **[PENDIENTE]** Accesibilidad: foco visible, roles ARIA y atajos básicos añadidos; falta auditoría `axe` (Fase 9).
- **[BLOQUEO resuelto]** La línea de comandos de Windows (32 k) rompía con muchos clips: se resolvió con `-filter_complex_script` y el tope de clips.
