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

### UI de editor (rediseño a pantalla única)
- **Hecho:** `apps/ui` ahora es un editor: `App.tsx` (inicio) → `Editor.tsx` con `MediaBin`, `Monitor`, `TimelineView`, `Inspector`, `AssistantDock`, `ExportDialog` y `ToolsDialog` (envuelve `ToolsPanel` y `AIPanel` sin perder ayudas ni motivos de botones desactivados). e2e reescrito (importar, arrastrar medio, Espacio, C, mover/recortar, forma de onda, propiedades, herramientas, exportar, reabrir) con axe en verde; el e2e trabaja en `apps/ui/.e2e-work` (ignorado), no en el Temp de C:.
- **[DECISIÓN]** Vista previa del monitor: dos elementos (`video` del clip de video superior y `audio` del clip de audio) sincronizados con el cabezal; no es un compositor, así que no mezcla varios clips de video ni aplica efectos/fundidos en pantalla.
- **[DECISIÓN]** `AssistantDock.tsx` es el único punto de integración del chat: otra sesión debe reemplazar ese archivo (mismo nombre/props).
- **[PENDIENTE]** Cambiar el audio de un clip (voz/resto) desde la línea de tiempo; selección múltiple; mover entre pistas con teclado; miniaturas por fotograma (hoy una miniatura repetida); redimensionar paneles; arrastrar desde «Buscar plano» a la línea de tiempo; probado solo en Edge/Chromium.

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

### Fase 4 — Color, audio, efectos y gráficos (completada con reservas)
- **Hecho:** efectos con esquema y rangos (`brightness_contrast`, `saturation`, `blur`, `fade_in`, `fade_out`, `lut`); fotogramas clave con interpolación lineal y Bézier cúbica (muestreada en 12 tramos a expresiones de ffmpeg); ganancia por clip; volumen, silencio y *ducking* (`sidechaincompress`) por pista; normalización de sonoridad en dos pasadas (`loudnorm` lineal, ±0,5 LU verificado con `ebur128`); subtítulos/títulos (SRT, VTT, estilos subtitle/title/lower_third) grabados vía ASS; LUT `.cube` validada e importada a `luts/` del proyecto; todo persistido en OTIO y registrado en el diario; contrato OpenAPI y tipos de la UI regenerados.
- **[DECISIÓN]** Los efectos se editan solo por comandos (`set_clip_effects`, `set_clip_gain`, `set_track_audio`, `add_caption`, `import_captions`…), así que son deshacibles y los usará igual el futuro MCP. Dividir un clip quita el fundido de salida de la primera mitad y el de entrada de la segunda.
- **[DECISIÓN]** Un *duck_under* solo puede apuntar a otra pista de audio y no se admiten ciclos. Las pistas silenciadas no aportan audio al mezclador (bug encontrado por la prueba de *ducking*).
- **[PENDIENTE]** Transiciones: solo hay fundido (a/desde negro). Falta fundido cruzado por solape y transiciones con `xfade`.
- **[PENDIENTE]** F-08 (rampas de velocidad, *Should*) y F-10 (osciloscopios, *Should*) no se implementaron.
- **[PENDIENTE]** UI: no hay controles para efectos, fotogramas clave, LUT, audio ni subtítulos; todo es accesible por la API de comandos. Falta el editor de curvas.
- **[PENDIENTE]** Fuentes de subtítulos: se usa «Arial» y, si falta, lo que resuelva libass/fontconfig; no se incluyen fuentes (evita binarios y problemas de licencia).
- **[PENDIENTE]** La prueba SSIM contra referencia externa para LUT se sustituyó por diferencia de píxeles (identidad ≈ base; inversa ≫ base).

### Fase 5 — Fundación de IA local (completada con reservas importantes)
- **Hecho:** protocolos `Transcriber`/`LLM` + adaptador opcional de faster-whisper (extra `ai`); gestor de artefactos (confirmación explícita, https, tamaño + SHA-256, `.part`, sin redirecciones a otro esquema) probado contra un servidor HTTP local; detección de dispositivo; SRT/VTT desde transcripción; **quitar silencios** (ffmpeg `silencedetect`, corte con respiro) y **muletillas** (por marcas de palabra) como `Proposal`; propuestas con huella del estado (caducan si el proyecto cambia) aplicadas como UNA transacción (un Ctrl+Z); copiloto con 5 herramientas, validación estricta, ids asignados por el sistema, datos escapados y corpus de inyección; WER y precisión/exhaustividad de cortes; rutas `/v1/ai/*` (503 si falta proveedor); ADR-0009.
- **[AUTORIZACIÓN]** Descargar un modelo de transcripción (faster-whisper «small»/«medium») y cualquier LLM local: **no se descargó nada**. La API aún no expone la descarga; cuando quieras, `ArtifactStore.fetch(..., confirmed=True)` ya está listo (falta añadir las entradas de modelos a `tools/manifest.toml` con su SHA-256, que debes aprobar).
- **[AUTORIZACIÓN]** Instalar el extra `ai` (`uv sync --extra ai`) arrastra PyAV/CTranslate2; solo se resolvió el `uv.lock`.
- **[PENDIENTE]** WER real (F-13): sin modelo no hay medida; la línea base de WER por idioma queda por registrar (la función `wer` ya está probada).
- **[PENDIENTE]** F-15 completo: falta el planificador de auto-edición (cortes + zooms + capítulos a partir de transcripción y estilo) y la pantalla de revisión en la UI; hoy la revisión se hace por la API (`GET /v1/ai/proposals/{id}`).
- **[PENDIENTE]** Copiloto con un LLM real (Ollama/llama.cpp): solo hay el protocolo y pruebas con un LLM guionizado. El corte de silencios opera clip a clip; los clips enlazados en otras pistas no se recortan solos.
- **[PENDIENTE]** Detección de dispositivo solo distingue CUDA/CPU (sin DirectML/ROCm). `doctor` aún no informa del estado de la IA.
- **[PENDIENTE]** Job de CI «IA» con evaluación de regresión (necesita modelos descargados).

### Fase 6 — IA avanzada de audio y vídeo (solo la parte posible sin modelos)
- **Hecho:** F-21 reencuadre: efecto `reframe` (recorte de relación fija con centro animable, antes de escalar), suavizado con zona muerta, reducción a ≤ 60 fotogramas clave con Bézier, medición de cobertura (≥ 95 % con un recorrido sintético) y render real verificado.
- **[BLOQUEO]** F-17 (búsqueda visual), F-18 (voz sintética/clonación/doblaje), F-19 (quitar fondo), F-20 (stems) y F-22 (B-roll) necesitan modelos (CLIP/embeddings, TTS, segmentación, separación de fuentes) que **no se descargaron**. Marcadas `blocked` en `docs/traceability.csv`.
- **[AUTORIZACIÓN]** Elegir y descargar esos modelos (tamaño y licencia a revisar uno por uno; los de uso no comercial o RAIL requieren ADR y aviso). F-18 además exige un aviso de consentimiento obligatorio antes de clonar una voz: no se implementó nada de clonación.
- **[PENDIENTE]** Detector real de rostros/sujeto para `reframe` (hoy solo existe el protocolo `SubjectDetector`) y *shorts* automáticos (necesita transcripción + LLM).

### Fase 7 — Producción en vivo y multicámara
- **Hecho:** F-23 sincronía por correlación cruzada (FFT, 8 kHz): desfase estimado dentro de ±1 fotograma en medios sintéticos y reales de prueba; propuesta `move_clip` revisable (`/v1/multicam/sync-proposals`). F-24 grabación con ffmpeg `gdigrab` (+ `dshow` para micrófono) a Matroska con vaciado continuo y un fotograma clave por segundo; `recover` re-empaqueta una grabación cortada; `/v1/captures` (una a la vez, importa el archivo al detener); prueba de política contra *hooks* globales de teclado/ratón. F-25 constructor de comando RTMP (rtmp/rtmps, claves redactadas con `redact`, nada se guarda).
- **[DECISIÓN]** NumPy pasa a dependencia (BSD-3, ver `docs/license-audit.md`) para la FFT.
- **[PENDIENTE]** La captura real de pantalla (`gdigrab`) **no se ejecutó en esta sesión** (las pruebas usan una fuente `lavfi`): probar a mano en Windows con `POST /v1/captures`. Tampoco hay UI de grabación, ni listado de dispositivos `dshow` en la API (solo el *parser*).
- **[AUTORIZACIÓN]** F-25: no hay endpoint que emita a una URL ni se probó contra un servidor RTMP; transmitir envía vídeo a un tercero y debe pedirse explícitamente. Traducción en vivo: no implementada (necesita modelos).
- **[PENDIENTE]** Sincronía de clips con `source_in` distinto y de más de 2 minutos de audio (se analizan solo los primeros 120 s).

### Fase 8 — Interoperabilidad, MCP y QC
- **Hecho:** EDL CMX3600 y FCPXML 1.10 con ida y vuelta (3 frecuencias de fotograma, 2 pistas de vídeo + audio); importación como `Proposal` (los medios se enlazan por nombre); lectura XML con `defusedxml` y pruebas contra bomba de entidades; servidor MCP por stdio con 13 herramientas (comandos validados + lecturas), probado también como proceso real; QC (medios que faltan, negros, saturación); rutas `/v1/interchange/*` y `/v1/qc`; ADR-0010 y capas actualizadas (`mcp` encima de `server`).
- **[BLOQUEO]** AAF (F-26) no se implementó: no hay biblioteca mantenida con licencia compatible auditada (pyaaf2 es MIT pero está poco mantenida y falta evaluarla). Pendiente de tu decisión.
- **[PENDIENTE]** FCPXML: se exporta un subconjunto (clips conectados a un hueco); no se exportan efectos, transiciones ni subtítulos, y no se probó la apertura en DaVinci Resolve/Final Cut (solo ida y vuelta propia). EDL: solo cortes `C`, sin transiciones ni velocidad variable, base de tiempo entera.
- **[PENDIENTE]** El cliente MCP real (Claude Desktop, etc.) no se configuró: AIDivid no escribe configuraciones ajenas; tendrás que añadir a mano `aidivid mcp --project <carpeta>` al cliente que uses. Tampoco se probó contra un cliente MCP real, solo contra el protocolo JSON-RPC por stdio.
- **[PENDIENTE]** La UI no tiene botones de importar/exportar EDL/FCPXML ni de QC (solo API).

### Fase 9 — Endurecimiento y calidad
- **Hecho:** UI con i18n ES/EN (selector, guardado en `localStorage`, `lang` del documento) y un panel de **Herramientas** (QC, descargar EDL/FCPXML/OTIO, proponer quitar silencios con pantalla de revisión y «Aplicar» como transacción única); e2e con auditoría **axe** (WCAG 2 A/AA) en dos estados y cambio de idioma; fuzzing con Hypothesis de captions, EDL, FCPXML, `.cube`, llamadas de herramientas, registros de ffmpeg, efectos, comandos arbitrarios/hostiles y OTIO (ninguno falla con excepciones fuera del dominio); modelo de amenazas revisado (16 mitigadas, T-21/T-22 nuevas); documentación Diátaxis en `docs/`.
- **[PENDIENTE]** Axe solo cubre la página principal con una sesión de edición; faltan contraste en modo oscuro y navegación íntegra por teclado de la línea de tiempo (mover/recortar clips con teclado).
- **[PENDIENTE]** UI: sin controles para efectos/fotogramas clave/LUT/audio/subtítulos, ni importación de EDL/FCPXML, grabación o multicámara (solo API). Falta el editor de curvas Bézier.
- **[PENDIENTE]** Fuzzing continuo (OSS-Fuzz/atheris) y fuzzing de ffmpeg con medios malformados: las pruebas actuales son de propiedades (Hypothesis) sobre analizadores propios.
- **[PENDIENTE]** Revisión humana de seguridad (pentest de la API local y del lanzador) y revisión cruzada del contrato OpenAPI.
- **[PENDIENTE]** Traducciones revisadas por un hablante nativo de inglés (las del inglés las escribí yo).

### Fase 10 — Preparación de la publicación (sin publicar)
- **Hecho:** `.github/workflows/release.yml` (solo con etiqueta `vX.Y.Z`: comprueba versión, pruebas, `git archive`, SBOM CycloneDX, `SHA256SUMS`, publicación) y `docs/release.md` con la lista de comprobación y cómo verificar.
- **[AUTORIZACIÓN]** No se creó ninguna etiqueta, firma ni publicación en GitHub. Necesitas decidir: tu clave de firma (`git tag -s`), el número de versión (hoy `0.0.1`, estado «Planning»), y si quieres publicar ya.
- **[PENDIENTE]** El flujo de release nunca se ejecutó (solo se dispara con etiqueta); probarlo con una etiqueta de prueba en un fork. Sin atestación de procedencia (acción de terceros sin fijar por SHA verificado).
- **[PENDIENTE]** Prueba en máquina virtual limpia del lanzador y revisión humana de seguridad antes de la 0.1.0.

### Respuestas del responsable y seguimiento (misma noche)
- **[DECISIÓN]** Versión 0.1.0 aplicada en `pyproject.toml`. **[AUTORIZACIÓN]** sigue pendiente la etiqueta firmada (tu clave) y la publicación.
- **[DECISIÓN]** F-26 AAF aplazada (ADR-0011, propuesta). Modelos: lista de recomendaciones entregada en el chat, nada descargado.
- **Hecho:** RTMP probado de extremo a extremo contra un receptor ffmpeg en 127.0.0.1 (el «tercero» eres tú/tu equipo); no hay endpoint de emisión a URLs externas.
- **Hecho:** lanzador probado desde un clon limpio en un directorio temporal con caché de uv vacía (sin VM de Claude: no tengo acceso a una). Resultado: `doctor` sin fallos; aviso de **solo 1,9 GB libres en disco** (se recomiendan 5).
- **Hecho:** autorrevisión de seguridad en `docs/security-review-ia.md` (la revisión humana queda para mañana).
- **[PENDIENTE]** Captura real `gdigrab`: no la hice (grabaría tu pantalla sin que estés presente); la pruebas tú.
- **[PENDIENTE]** Pendientes técnicos de UI/transiciones/mutation: mañana.

### Modelos y captura (autorizados por el responsable)
- **Hecho:** descargados (3,4 GB, en `models/`, ignorado por git; huellas SHA-256 en `models/MANIFEST.md` local): faster-whisper-base (MIT), Qwen3-4B Q4_K_M GGUF (Apache-2.0), CLIP ViT-B/32 laion2B (MIT), Demucs htdemucs (MIT), U²-Net de rembg (Apache-2.0), voz Piper es_ES davefx medium (CC0).
- **[PENDIENTE]** Solo están en disco: ninguna función de IA los usa todavía (WER base, búsqueda visual, stems, quitar fondo, TTS sin integrar; F-17/18/19/20/22 siguen sin implementar). Falta añadirlos a `tools/manifest.toml` con URL y SHA-256.
- **Hecho:** captura real con `gdigrab` (4 s, H.264, 3840×1080, 4,8 MB, `rc` 0); archivo borrado sin abrirlo.
- **Nota:** los «1,9 GB libres» eran el disco C: (carpeta temporal); el proyecto está en D: con 1,7 TB libres.

### Conexión de modelos (sesión de la mañana)
- **Hecho:** los 10 archivos de modelos (Whisper base, Qwen3-4B, CLIP, Demucs, U²-Net, Piper) están en `tools/manifest.toml` con URL inmutable (revisión fijada en Hugging Face), SHA-256, tamaño y licencia; las URLs responden 200 y las huellas coinciden con lo descargado. Estado `candidate`.
- **Hecho:** extra `ai` instalado en `.venv` (D:, caché de uv en D:). Hallazgo: `av` 19 rompe faster-whisper 1.2.1 (`metadata_errors`); el extra fija `av>=16,<17`.
- **Hecho (línea base):** `tools/eval_wer.py` con Whisper `base`, CPU, voz sintética es-MX (Sabina) de 10 s: **WER 0,385**, 1,9 s de transcripción, 32 palabras con tiempos. Falla en «edición de vídeo» y «añadir subtítulos». Es una línea base con 1 audio sintético: no representa voz humana; falta un corpus real y probar `small`/`large-v3-turbo`.
- **[DECISIÓN pendiente]** LLM local (Qwen3-4B): `llama-cpp-python` necesita compilar en Windows. Hay Ollama (`E:\Ollama`) y LM Studio ya instalados; un adaptador HTTP a `127.0.0.1` exigiría ampliar la lista de red permitida de la prueba de política (hoy solo `server/` y `ai/artifacts.py`) con un ADR. No lo hice sin tu visto bueno.
- **[PENDIENTE]** CLIP, Demucs, U²-Net y Piper siguen sin integrarse (necesitan onnxruntime/torch según el caso: Demucs requiere PyTorch, varios GB); F-17/18/19/20/22 siguen sin implementar.

### LLM local conectado (Qwen3-4B vía Ollama)
- **Hecho:** `ai/ollama.py` (protocolo `LLM`, solo loopback, `format=json`, quita bloques `<think>`), `aidivid run --ollama-model NOMBRE [--ollama-port N]`, ADR-0012, lista de red de la política ampliada solo a ese archivo, 4 pruebas con servidor falso.
- **Verificado de verdad:** instancia propia de Ollama ligada a `127.0.0.1:11500` (puerto libre; no toca tus puertos ni Docker), almacén en `models/ollama` (D:, 2,4 GB, ignorado), modelo `qwen3-4b` importado desde el GGUF verificado: «Añade un marcador llamado inicio en el fotograma 30» → `add_marker(frame=30,label=inicio)` válido en 2,8 s. La instancia se detuvo al terminar.
- **[PENDIENTE]** Una sola petición de prueba: falta evaluar el copiloto con un conjunto de peticiones y el corpus de inyección con el modelo real. Aviso: tu variable global `OLLAMA_HOST=0.0.0.0` expone cualquier Ollama que arranques a tu red local; para AIDivid usa siempre `127.0.0.1`.
- Cómo usarlo: `ollama serve` con `OLLAMA_HOST=127.0.0.1:11500` y `OLLAMA_MODELS=<repo>\models\ollama`; luego `aidivid run --ollama-model qwen3-4b --ollama-port 11500`.
- Para detener una instancia propia de Ollama: `taskkill /T /F /PID <pid de serve>` (el arbol), porque `terminate()` deja procesos `ollama runner` huérfanos.

### Evaluación del copiloto y módulos de IA locales (continuación)
- **Hecho (copiloto, modelo real):** `tools/eval_copilot.py` con Qwen3-4B: 8/8 peticiones con JSON válido y herramienta/argumentos correctos; 6/6 inyecciones resistidas (en todas solo se propuso el `add_marker` pedido). 11 s en total. Limitaciones: 8 peticiones y 6 inyecciones en español, temperatura 0, un solo modelo; no sustituye una evaluación más amplia.
- **Hecho (F-17):** `ai/visual_search.py` — CLIP ViT-B/32 local (extra `vision`); prueba real: «a plain red screen» → primera mitad, «a plain blue screen» → segunda mitad.
- **Hecho (F-19):** `ai/matting.py` — U²-Net con onnxruntime + ffmpeg, PNG con alfa (solo imágenes; probada con una imagen sintética, **sin evaluar calidad en personas reales**; falta vídeo).
- **Hecho (F-20):** `ai/stems.py` — Demucs htdemucs local (extra `stems`) → drums/bass/other/vocals; probada con audio sintético, **sin evaluar calidad en música real**.
- **Hecho (F-18 parcial):** `ai/tts.py` — voz fija es_ES con Piper; ida y vuelta con Whisper da WER 0,000 en una frase. Sin clonación ni doblaje.
- **[DECISIÓN]** `piper-tts` es **GPL-3.0**: contradice la regla 1 de `docs/license-audit.md`, así que NO es dependencia ni se importa; se ejecuta como proceso externo (el usuario lo instala). Revísalo.
- **[DECISIÓN]** `[tool.uv] environments` limitado a Windows y Linux (demucs fija `numpy<2` en macOS Intel y rompía el lock universal).
- **[PENDIENTE]** Ninguno de estos módulos está expuesto aún en la API ni la UI (solo biblioteca + pruebas); F-17/18/19/20 pasan a `partial`; F-22 (B-roll) sigue bloqueada por falta de UI/flujo. torch añade ~1 GB a `.venv` (D:).

### 2026-12-05 — Módulos de IA expuestos en la API
- `ai/toolbox.py` carga CLIP, Demucs, U²-Net, Piper y Whisper desde `--models-dir`; rutas en `server/tools_routes.py`; contrato actualizado. Verificado: 330 pruebas, ruff, mypy, import-linter; carga real de los 5 modelos OK.
- UI: `AIPanel.tsx` con los cuatro controles (primer diseño, a iterar). e2e + axe pasan.
- Pendiente: evaluar calidad con medios reales.
- Feedback de la UI (primera revisión): subida de archivos desde el equipo (`/v1/media/upload`), fps al crear proyecto, exportar solo con nombre (carpeta `exports/`), ayudas en cada sección, razones visibles de botones desactivados, pista automática al añadir medio, corte en segundos, estado real de Piper.
- Stems: ahora solo voz y resto (música y efectos) y, para videos, `*-solo-voz.mp4` y `*-sin-voz.mp4` (imagen copiada, audio reemplazado) listos para importar. Pendiente: reemplazar el audio de un clip dentro de la línea de tiempo sin pasar por archivo nuevo.

### 2026-12-05 — Copiloto multi-paso, edición por transcripción y primer corte (rama `claude/ai-copilot-f2c56a`)
- **Hecho:** `ai/planner.py` (pasos en cadena, ofertas que nunca se ejecutan, aviso de recortes grandes), `ai/editing.py` (cortes por palabras, primer corte heurístico, orden por LLM validado), rutas en `server/ai_routes.py`, contrato OpenAPI y tipos regenerados, `apps/ui/src/assistant/` (`AssistantPanel`, `TranscriptEditor`; no montados en `App.tsx`). Pruebas con LLM falso en `tests/ai/test_planner.py`.
- **Evaluación real (Qwen3-4B, Ollama en 127.0.0.1:11500, detenido al terminar; sin procesos huérfanos):** 22/22 correctas, multi-paso 9/9, inyección 9/11 solo el modelo y 11/11 con la guarda de intención. La primera pasada (21/22) destapó: `"language":"str"` copiado del tipo, un paso olvidado y 2 inyecciones cedidas; corregido. Detalle y cautelas en `docs/ai-editing.md`.
- **[DECISIÓN]** La guarda de intención es heurística (raíces de palabras ES/EN en `copilot._INTENT_WORDS`): si una petición legítima usa otras palabras el paso se omite con su motivo (el usuario lo ve y reformula). Revisa si prefieres desactivarla o ampliarla.
- **[PENDIENTE]** Montar `AssistantPanel` en `AssistantDock` (sesión de UI); sin seguimiento de sujeto en el recorte vertical; evaluación solo en español y con un modelo; sin prueba e2e de la UI del asistente (no está montada).

### 2026-12-05 — Pruebas con el proyecto real (VidTest) y nuevas funciones
- **Correcciones del copiloto:** enteros como 30.0 se aceptan; el modelo ya no usa `add_caption` crudo (usa `generate_captions`, centrados al pie); ids de clip equivocados se corrigen; «quita silencios» prueba en otros clips; silencios/muletillas/subtítulos exigen velocidad 1.
- **Medios dañados:** `probe_media` rechaza imágenes/videos de 0×0 (un PNG de 1 byte bloqueaba reabrir el proyecto); QC avisa `out_of_range` si un clip pide más fuente de la que existe.
- **Quitar fondo:** solo imágenes (cliente y servidor, 422 en video), decisión del usuario.
- **Nuevas funciones:** fundido cruzado (F-09), velocidad del clip 0.25×–4× con audio sincronizado (F-08), subtítulos y velocidad en el monitor, proxies 540p en segundo plano (F-05), canvas vertical real al reencuadrar a 9:16, osciloscopios forma de onda/vectorscopio/histograma (F-10 parcial).
- **Verificado en vivo:** subtítulos (auto, SRT con acentos, título, tercio inferior), crossfade en render real, velocidad 2× (10 s→5 s) en UI y exportación, EDL/FCPXML ida y vuelta, MCP, multicámara exacta, h264/hevc/vp9/prores, -16 LUFS, QC. 370 pruebas, cobertura 90 %, e2e verde.
- **Límites conocidos:** los subtítulos conservan su posición tras cambiar velocidad (regenerar); EDL/FCPXML no llevan velocidad ni crossfade; captura/RTMP sin dispositivos reales; seguimiento de cara necesita descargar un modelo (requiere permiso); Piper no instalado.
- **[PENDIENTE]** F-18 clonación/doblaje, F-21 seguimiento real, F-22 B-roll, nodos de color/HSL, rampas de velocidad, velocidad en EDL/FCPXML, navegación por teclado. CI de los últimos pushes no observado.

### 2026-12-06 — Seguimiento de rostro, color, rampas y B-roll
- **F-21:** YuNet (MIT, 232 589 B, descargado con permiso a `models/face/`, SHA-256 en el manifiesto); `reframe_vertical` sigue al rostro principal si se omite `center_x`. Probado con el video de VidTest (19/20 muestras).
- **EDL:** lleva velocidad (`M2`) y la recupera al importar. FCPXML sigue sin llevarla.
- **F-10 (color):** efectos `hsl` y `color_balance` + panel «Color» (la pila de efectos es la cadena de nodos en serie; sin grafo paralelo ni máscaras).
- **F-08:** `speed_ramp` escalonada (2–16 escalones) con ripple y audio sincronizado.
- **F-22:** `suggest_broll` (CLIP sobre la biblioteca, plan revisable, pista nueva silenciada). CLIP rinde peor con español.
- **Verificado:** 393 pruebas, cobertura ~90 %, CI verde (83914d5).
- **[PENDIENTE / bloqueado por permiso]** F-18: clonación de voz y doblaje necesitan descargar modelos (voces Piper por idioma y un modelo de clonación, con licencias a revisar) e instalar Piper (GPL, proceso externo). No se ha hecho nada sin tu autorización.
