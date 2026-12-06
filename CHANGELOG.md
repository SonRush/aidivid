# Changelog

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y versionado [SemVer 2.0](https://semver.org/lang/es/).

## [Sin publicar]

Versión del paquete: 0.1.0 (sin etiquetar: falta tu clave de firma).

### Añadido
- UI rediseñada como pantalla única de programa de edición: inicio simple (carpeta, nombre, fps) y, con proyecto abierto, biblioteca de medios (miniaturas, arrastrar archivos del explorador, arrastrar un medio a la línea de tiempo), monitor con reproducción y barra espaciadora, línea de tiempo visual (pistas de video/audio, miniaturas, forma de onda, regla con zoom, cabezal arrastrable, mover/recortar clips con el ratón o el teclado, cortar con C), panel de propiedades (volumen y fundidos del clip, volumen/silencio de pista, duplicar) y hueco `AssistantDock` para el chat de IA. Exportar es un diálogo en la barra superior; QC, EDL/FCPXML/OTIO e IA local están en el menú «Herramientas».
- Copiloto multi-paso: `POST /v1/ai/plans` (+ `apply`, `get`, `delete`) planea varias herramientas (silencios, muletillas, subtítulos, recorte vertical, planos CLIP) como pasos revisables aplicados en UNA transacción; separar voz, locución y quitar fondo son ofertas con confirmación. Guarda de intención contra inyección. Edición por transcripción (`/v1/ai/transcript-words`, `/v1/ai/transcript-edit-proposals`) y primer corte automático (`/v1/ai/first-cut-proposals`). Componentes `AssistantPanel` y `TranscriptEditor` (sin montar). Evaluación real ampliada a 22 peticiones y 11 inyecciones; ver `docs/ai-editing.md`.
- UI más clara: elegir archivos del equipo (se copian a `media/`), fps al crear proyecto, exportar con solo un nombre (`exports/`), textos de ayuda, motivos visibles cuando una herramienta no está lista, pista automática al añadir un medio y corte por segundos.
- API: `/v1/ai/visual-search`, `/v1/ai/stems`, `/v1/ai/background-removal` y `/v1/ai/speech`; `aidivid run --models-dir models` carga lo que haya (503 si falta). Salidas solo en `<proyecto>/ai-output/`; estado en `/v1/ai/status`. Panel «IA local» en la UI (buscar plano, separar voz y música, quitar fondo, texto a voz, importar resultado); botones desactivados con la razón si falta el modelo.
- IA local: LLM vía Ollama en loopback (ADR-0012), búsqueda visual con CLIP, quitar fondo con U²-Net, separación de pistas con Demucs y voz con Piper (proceso externo); evaluación del copiloto con modelo real.
- Prueba de emisión RTMP de extremo a extremo contra un receptor local; autorrevisión de seguridad (`docs/security-review-ia.md`); ADR-0011 (AAF aplazada).
- Fase 10: flujo de release por etiqueta (fuente, SBOM, SHA256SUMS) y guía `docs/release.md`; sin publicar nada.
- Fase 9: UI bilingüe (ES/EN) con panel de herramientas (QC, exportar EDL/FCPXML/OTIO, propuesta de silencios con revisión), auditoría de accesibilidad `axe` en e2e, fuzzing de todos los analizadores de entrada, documentación Diátaxis y modelo de amenazas actualizado.
- Fase 8: EDL CMX3600 y FCPXML 1.10 (ida y vuelta sin perder cortes ni pistas, importación como propuesta revisable), servidor MCP por stdio (`aidivid mcp`), control de calidad previo a exportar (`/v1/qc`).
- Fases 6-7: efecto `reframe` (9:16) con recorrido suavizado, sincronía multicámara por correlación de audio (`/v1/multicam/sync-proposals`), grabación de pantalla/micrófono a `.mkv` recuperable (`/v1/captures`), recuperación de grabaciones cortadas y constructor de comando RTMP con claves redactadas.
- Fase 5: base de IA local (proveedores opcionales, gestor de artefactos con SHA-256 y confirmación, detección de dispositivo), quitar silencios y muletillas como propuestas revisables aplicadas en una transacción deshacible, copiloto con herramientas acotadas y defensa ante inyección, métricas WER/precisión de cortes, rutas `/v1/ai/*`.
- Fase 4: efectos de clip validados (brillo/contraste, saturación, desenfoque, fundidos, LUT `.cube`), fotogramas clave con interpolación lineal o Bézier, ganancia por clip, volumen/silencio/*ducking* por pista, normalización de sonoridad en dos pasadas (`loudness_lufs`), subtítulos y títulos (SRT/VTT, estilos) grabados con ASS, endpoint `POST /v1/luts`.
- Fase 2: `aidivid run` (servidor FastAPI en 127.0.0.1 con token efímero, Host/Origin estrictos y cookie de sesión solo para lectura de medios), importación con `ffprobe`, miniaturas, flujo con *range requests*, proyecto v1 con validación por esquema y migraciones, registro JSON rotativo, UI mínima (React) con cliente tipado generado del OpenAPI y prueba e2e con Playwright.
- Fase 0: repositorio, gobernanza, licencia Apache-2.0 (REUSE), requisitos, modelo de amenazas, ADRs, configuración de calidad y CI.
- Comando `aidivid doctor` (diagnóstico local sin red) y lanzadores `aidivid.ps1` / `aidivid.sh`.
- Pruebas de política que hacen cumplir: sin telemetría, sin código de licencias/pagos y sin bibliotecas de red.
- Fase 1: criterios Given/When/Then, atributos de calidad, arquitectura C4, contrato OpenAPI 3.1, esquema `project.json` v1 con pruebas, formato de proyecto y migraciones, plataformas, auditoría de licencias, manifiesto de FFmpeg LGPL y ADR-0006 (spikes).
