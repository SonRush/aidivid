# Auditoría de licencias de candidatos (decisión D-2)

Criterio: AIDivid es Apache-2.0 ([ADR-0005](adr/0005-licencia-apache-2.md)). Solo se **enlaza o importa** código compatible; lo demás se ejecuta como **proceso externo** o se descarga opt-in sin redistribuirlo.

| Componente | Licencia | Uso | Compatible | Decisión |
|---|---|---|:---:|---|
| FFmpeg (compilación LGPL) | LGPL-2.1+ | Proceso externo | Sí | Candidato del manifiesto; descarga opt-in con SHA-256 |
| FFmpeg (compilación GPL / `--enable-gpl`, `nonfree`) | GPL-2.0+ / no redistribuible | Proceso externo del usuario | Sí si lo instala el usuario | **No** se distribuye ni se descarga desde AIDivid; se usa si ya está en el PATH |
| OpenTimelineIO | Apache-2.0 | Dependencia Python | Sí | Aprobada (Fase 3) |
| FastAPI / Pydantic / Uvicorn | MIT | Dependencias Python | Sí | Aprobadas (Fase 2) |
| React / Vite | MIT | UI | Sí | Aprobadas |
| NumPy | BSD-3-Clause | Dependencia Python (correlación de audio, Fase 7) | Sí | Aprobada (Fase 7) |
| defusedxml | PSF-2.0 | Dependencia Python (lectura segura de FCPXML, Fase 8) | Sí | Aprobada (Fase 8) |
| @axe-core/playwright (axe-core) | MPL-2.0 | Solo desarrollo/CI (pruebas de accesibilidad); no se distribuye | Sí | Aprobada (Fase 9) |
| faster-whisper | MIT | Transcripción opcional | Sí | Candidata (Fase 5, requiere spike) |
| Modelos Whisper (pesos) | MIT | Datos opcionales | Sí | Candidatos; licencia del modelo anotada en el manifiesto |
| torch / torchvision | BSD-3 / Apache-2.0 y otras permisivas | Extras opcionales `vision`/`stems` (Fase 10+) | Sí | Aprobadas como extra |
| open_clip_torch, timm, ftfy | MIT / Apache-2.0 | Extra `vision` (búsqueda visual) | Sí | Aprobadas como extra |
| demucs, julius, einops | MIT | Extra `stems` | Sí | Aprobadas como extra |
| lameenc (dependencia de demucs) | LGPL-3.0+ | Enlace dinámico vía rueda, solo extra `stems` | Sí (LGPL) | Aprobada como extra; no se redistribuye |
| onnxruntime | MIT | Extra `ai` (quitar fondo, faster-whisper) | Sí | Aprobada como extra |
| **piper-tts** | **GPL-3.0-or-later** | **Proceso externo** del usuario (voz sintética) | Solo como proceso externo | **No** es dependencia ni se importa (regla 1); `ai/tts.py` lo invoca por subprocess si el usuario lo instaló |
| Pesos: CLIP laion2B, Demucs htdemucs, U²-Net, Qwen3-4B, voz Piper davefx | MIT / MIT / Apache-2.0 / Apache-2.0 / CC0 | Datos opcionales | Sí | En `tools/manifest.toml` con SHA-256 |
| Modelos con licencias restringidas (uso no comercial, RAIL) | Variadas | — | A decidir | Solo con ADR y aviso al usuario; nunca por defecto |
| AAF / FCPXML bibliotecas | Variadas | Fase 8 | A auditar | Pendiente |

## Reglas
1. Nada con licencia copyleft fuerte se importa en el proceso de la app.
2. Los pesos de modelos se tratan como artefactos externos: licencia, origen y hash en `tools/manifest.toml`.
3. Cada dependencia nueva se audita con `reuse lint`, `pip-audit`/`pnpm audit` y se anota aquí en el PR que la añade.
4. **Estado de D-2:** resuelta como FFmpeg externo LGPL opt-in; sin FFmpeg GPL redistribuido.
