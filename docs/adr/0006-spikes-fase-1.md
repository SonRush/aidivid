# ADR-0006 — Resultados de los *spikes* de la Fase 1

- **Estado:** aceptada (parcial: 2 de 4 spikes medidos; 2 pendientes con motivo)
- **Fecha:** 2026-12-05

## Contexto
La Fase 1 exige un *spike* acotado por cada riesgo técnico alto. El código de los spikes es desechable y **no** se versiona; este ADR conserva las medidas.

## Resultados

### (b) Filtergraph de ffmpeg generado desde una línea de tiempo — **medido, viable**
Prueba: 3 clips 1080p30 (recortes + 2 fundidos cruzados de 1 s con `xfade`/`acrossfade`), plan generado por una función pura desde una estructura mínima equivalente a OTIO.
- El filtergraph es **determinista**: dos generaciones dan la misma cadena (base de las pruebas *golden*).
- Salida correcta: duración 16,00 s (esperada 16,00 s), H.264 + AAC.
- Velocidad en el hardware de referencia: **libx264 `medium` crf 20: 3,0×** tiempo real; **h264_nvenc p5: 5,8×**. Ambas superan el objetivo NF-08 (≥ 1×).
- **Hallazgo:** las compilaciones **LGPL** de FFmpeg no incluyen `libx264` (es GPL). Con ellas, la exportación H.264 dependerá de codificadores por hardware (`h264_nvenc`, `h264_amf`, `h264_qsv`, `h264_mf`) o de `libopenh264`. **Decisión provisional:** `doctor` y el gestor de artefactos (Fase 5) detectan los codificadores disponibles; si solo hay LGPL y ningún codificador H.264, se ofrece VP9/AV1 por software o usar el FFmpeg del usuario. Verificar la lista real de codificadores de la compilación LGPL antes de aprobar el artefacto (el manifiesto lo mantiene en estado `candidate`).

### (d) Lanzador con `uv` — **medido en parcial**
Prueba: `git clone` del repositorio público y `./aidivid.ps1 doctor` con `uv run --frozen --no-python-downloads`.
- Clonado: ~1 s. Primer arranque (entorno creado, caché de uv ya existente): **~4 s**. Segundas ejecuciones: **~0,8 s**.
- **No cubre** un Windows realmente limpio (sin caché de uv, sin Python): sigue pendiente la prueba en una máquina virtual limpia como exige la Fase 2 (R-5). Con estos datos no se espera superar los 5 min del criterio de salida.

### (a) Previsualización A/V sincronizada en el navegador — **pendiente**
Motivo: requiere un servidor con *range requests* y medición en el navegador; se diseña y mide al comienzo de la Fase 2 (servidor ya disponible) en vez de improvisar uno desechable. R-1 sigue **abierto**; plan B: proxies por segmentos.

### (c) Transcripción local con faster-whisper en CPU — **pendiente**
Motivo: requiere instalar `faster-whisper` y **descargar pesos de modelo** (red, cientos de MB). No se hace sin tu aprobación explícita. Se mide en la Fase 5 con el artefacto en el manifiesto; mientras tanto R-4 sigue **abierto**.

## Consecuencias
- El criterio "los 4 spikes tienen ADR con datos" **no está cumplido**: (a) y (c) se aplazan de forma explícita, con motivo y fase.
- Se actualiza `docs/risks.md` con el hallazgo del codificador H.264 (R-14).
