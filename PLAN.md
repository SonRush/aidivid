# Plan de proyecto — Editor de vídeo con IA, local y abierto

> Nombre del proyecto: **AIDivid** — *AI Director Video* (comando `aidivid`, paquete `aidivid`).
> Estado del documento: **v0.2 — borrador para aprobación** (v0.1 → v0.2: renombrado a AIDivid, política de procedencia reescrita y D-8 resuelta). Nada de código se escribe hasta cerrar la Fase 0 y las decisiones de la sección 9.

---

## 0. Resumen ejecutivo

**Qué se construye.** Un editor de vídeo de escritorio con IA local, de uso personal: timeline multipista, color, audio, subtítulos, auto-edición con revisión previa, voces, traducción, exportación y un servidor MCP local para agentes.

**Qué NO es** (restricciones del encargo, tratadas como requisitos):

| ID | Restricción | Cómo se garantiza (verificable) |
|----|-------------|----------------------------------|
| C-01 | Sin registro, sin cuentas, sin login | No existe código de autenticación contra terceros. Test de CI: el repo no contiene dominios de licencias/cuentas. |
| C-02 | Sin venta ni suscripciones | Sin módulo de licencias, HWID, marca de agua, ni pagos. Licencia OSS en el repo. |
| C-03 | Sin instalador `.exe` | Se ejecuta desde un clon de git con un script lanzador. Cero binarios versionados. |
| C-04 | Uso local | Servidor ligado a `127.0.0.1`. Red saliente **desactivada por defecto** y solo por acción explícita del usuario. |
| C-05 | Todo auditable por git | Historial firmado, lockfiles, SBOM, CI público, builds reproducibles desde una etiqueta. |
| C-06 | Estándares de código abierto | Licencia SPDX, REUSE, CONTRIBUTING, CoC, SECURITY, ADRs, SemVer, Conventional Commits. |
| C-07 | No "vibecoding" | Requisitos trazables → diseño → tests → código. Puertas de calidad automáticas por fase (sección 7). |

**Principio rector:** *cada fase termina con algo que funciona de extremo a extremo (corte vertical), se prueba de forma automática y se puede ejecutar desde un clon limpio.* Nunca se construye una capa entera sin usarla.

---

## 1. Lecciones del análisis previo (qué se copia como idea y qué NO)

### 1.1 Política de procedencia y reutilización — obligatoria

**Postura:** el producto analizado (Aicrag Pro Studio) **no se trata como intocable**. Se permite reutilizar o adaptar su código, recursos, esquemas de API, formatos de archivo y modelos de datos, siempre que la pieza sea **no maliciosa** y su procedencia esté **documentada y limpia**.

**Matiz legal que fija el criterio práctico:** que un programa no incluya un archivo de licencia no lo convierte en dominio público; por defecto el autor conserva todos los derechos. Por eso lo que habilita la reutilización no es "no tiene licencia", sino la **base de derechos** de cada pieza:

| Base de derechos | ¿Se puede reutilizar? | Condición |
|---|---|---|
| El titular es quien publica AIDivid (p. ej. código propio de Aicrag) | **Sí** | Declararlo en `PROVENANCE.md` y relicenciar bajo la licencia elegida en D-1 |
| **Aicrag: obra generada con IA por el propio titular del proyecto, sin repositorio original ni terceros con derechos identificables** *(caso confirmado en D-8)* | **Sí, con revisión** | Declarar en `PROVENANCE.md` que es obra propia generada con IA; pasar escáner de licencias (ScanCode/`reuse`) para detectar fragmentos de terceros que la IA haya reproducido; el titular licencia lo que le corresponda |
| Licencia abierta compatible (MIT, Apache-2.0, BSD…) | **Sí** | Conservar aviso y atribución; registrar en `PROVENANCE.md` y `REUSE.toml` |
| Permiso escrito del titular | **Sí** | Guardar el permiso en `docs/provenance/` |
| Sin titular identificable ni licencia | **No, hasta aclararlo** | Reimplementar con diseño propio |

**Qué se reutiliza como base (si se cumple la tabla):**
- Esquemas de API y modelos de datos como **punto de partida**: se revisan, se tipan y se publican como OpenAPI/JSON Schema propios del proyecto.
- Formatos de archivo y organización de módulos, ajustados a las restricciones C-01…C-07.
- Textos de interfaz y recursos **propios** del autor.

**Qué queda excluido siempre** (independientemente de la base de derechos):
- Todo lo malicioso, de evasión, o que contradiga C-01…C-04 o la sección 1.2: licencias, HWID, marca de agua, pagos, telemetría, auto-actualización, exportación de cookies, URLs y claves de servidores.
- Componentes de terceros empaquetados en el producto (FFmpeg, Electron/Chromium, yt-dlp, PyTorch, modelos de IA, `uiohook`, etc.): se obtienen de su **fuente oficial con su propia licencia** y se declaran en el manifiesto con versión y SHA-256; **no** se copian del paquete analizado.
- Recursos con copyright de terceros (música y fuentes incluidas en el instalador, marcas y logotipos).
- Credenciales, tokens o datos personales de cualquier tipo.

**Dónde vive el código reutilizable (sin repositorio original):** Aicrag no tiene repositorio fuente, así que el material heredado solo existe dentro de los paquetes distribuidos. Se trata así:

| Material | Estado | Uso permitido |
|---|---|---|
| JavaScript legible de `app.asar` (procesos principales de Electron, instalador, actualizador, preload) | Fuente legible | Se puede **tomar como base** tras revisión y limpieza (quitando licencias, telemetría, actualización, cookies) |
| Esquemas de API, nombres de rutas, estructura de módulos, *docstrings* y cadenas del motor Python | Especificación extraída | Se usan como **especificación de diseño** para reescribir con tipado, pruebas y OpenAPI |
| Bytecode de PyInstaller (`.pyc` del motor) | No es fuente mantenible ni auditable | **No entra al repositorio**; el motor se **reimplementa** guiándose por la especificación anterior |
| Interfaz React compilada (`renderer`) | Compilada | Solo referencia visual y de flujos; se reescribe |

Cada pieza heredada se registra en `PROVENANCE.md` con el **SHA-256 del paquete de origen** (instalador, `app.asar`, ejecutable del motor), para que la procedencia sea trazable aunque no exista repositorio.

**Control en el flujo de trabajo:**
- `PROVENANCE.md`: una fila por pieza reutilizada (origen, autor, ruta original, base de derechos, cambios aplicados).
- Cada PR que incorpora material externo o heredado lo declara con `Origin:` en el mensaje de commit y pasa la revisión de procedencia.
- `reuse lint` y la auditoría de licencias de dependencias bloquean el *merge* si falta información.
- Las decisiones de diseño relevantes se registran en `docs/adr/`.

### 1.2 Fallos de diseño observados que este proyecto debe evitar

| Hallazgo del análisis | Requisito derivado |
|---|---|
| Ejecutables sin firma | No se distribuyen ejecutables. Se firman **etiquetas y commits** (SSH/GPG). |
| Actualizaciones confiadas a un hash servido por el mismo servidor | **Sin auto-actualización.** La actualización es `git pull` + verificación de etiqueta firmada. |
| API local sin autenticación general | Token de sesión aleatorio por arranque, validación de `Host`/`Origin`, `127.0.0.1` solo (ASVS V13/V14). |
| Token de sesión en texto plano en disco | No hay sesiones de terceros. Los secretos opcionales (p. ej. clave de una API propia) van al almacén del SO (keyring) o no se guardan. |
| Exportación de cookies de YouTube a la interfaz | **No se incluye.** Cualquier integración con cuentas externas queda fuera del alcance de v1. |
| Telemetría y reportes de fallos con contexto amplio | **Cero telemetría.** Un "informe de fallo" es un archivo local que el usuario revisa y envía a mano si quiere. |
| IPC sin validar remitente | Contrato de IPC tipado + validación de origen en cada manejador. |
| Descargas de modelos/herramientas en tiempo de uso | Todo artefacto externo se declara en un **manifiesto con URL fija + SHA-256**, descarga opt-in y verificación obligatoria. |
| Modificación de la configuración de otras apps (Claude/Codex) | El servidor MCP **no escribe** en configs ajenas: genera un fragmento que el usuario copia. |

---

## 2. Estándares y prácticas que gobiernan el proyecto

| Área | Estándar / práctica | Aplicación |
|---|---|---|
| Ciclo de vida | ISO/IEC/IEEE 12207 (tailoring ligero) | Fases con entradas/salidas y criterios de salida |
| Requisitos | ISO/IEC/IEEE 29148 + MoSCoW | Requisitos con ID, prioridad, criterio de aceptación y trazabilidad |
| Calidad del producto | ISO/IEC 25010 | Atributos medibles: rendimiento, fiabilidad, seguridad, usabilidad, mantenibilidad |
| Arquitectura | Modelo C4 + ADRs (formato MADR) | Diagramas versionados como texto (Mermaid) |
| Seguridad (proceso) | NIST SSDF (SP 800-218) | Prácticas PO/PS/PW/RV mapeadas a tareas de CI |
| Seguridad (aplicación) | OWASP ASVS nivel 2 (parcial: API local) + modelado STRIDE | Threat model en Fase 0, revisado cada fase |
| Cadena de suministro | SLSA nivel 2–3 (procedencia de tarball), SBOM CycloneDX, lockfiles con hash | Gate de CI |
| Licencias | SPDX + especificación REUSE | `reuse lint` en CI; auditoría de licencias de dependencias |
| Versionado | SemVer 2.0 · Conventional Commits · Keep a Changelog | Changelog generado y revisado |
| Pruebas | Pirámide de pruebas; cobertura por módulo; mutación en el núcleo | Sección 7 |
| Accesibilidad | WCAG 2.2 AA (navegable por teclado, contraste) | Pruebas automáticas + revisión manual |
| Internacionalización | Mensajes externalizados (Fluent o gettext) desde el día 1 | ES/EN primero |
| Documentación | Diátaxis (tutorial / guía / referencia / explicación) | `docs/` |
| Gobernanza | Contributor Covenant, DCO (`Signed-off-by`) | Sin CLA |

---

## 3. Catálogo de funciones objetivo (fuente de requisitos)

Priorización **MoSCoW** para la versión 1.0. La columna *Fase* indica dónde se entrega.

| ID | Función | MoSCoW | Fase |
|----|---------|:--:|:--:|
| F-01 | Importar medios (vídeo, audio, imagen) con `ffprobe` | Must | 2 |
| F-02 | Proyecto: crear, abrir, guardar, autoguardado, deshacer/rehacer ilimitado | Must | 2–3 |
| F-03 | Timeline multipista (corte, recorte, mover, ripple/roll/slip/slide) | Must | 3 |
| F-04 | Previsualización con audio sincronizado, miniaturas y forma de onda | Must | 3 |
| F-05 | Proxies y caché de render para 4K fluido | Should | 3 |
| F-06 | Exportación (MP4/H.264-H.265, MOV/ProRes, WebM) con cola en segundo plano | Must | 3 |
| F-07 | Transiciones, efectos básicos, keyframes y curvas Bézier | Must | 4 |
| F-08 | Velocidad variable y *speed ramps* | Should | 4 |
| F-09 | Corrección de color: ajustes primarios, LUTs, curvas | Must | 4 |
| F-10 | Color por nodos, cualificador HSL, *scopes* (forma de onda, vectorscopio) | Should | 4 |
| F-11 | Mezclador de audio, medidores, normalización (EBU R128), *ducking* | Must | 4 |
| F-12 | Títulos, gráficos y subtítulos con estilo | Must | 4 |
| F-13 | Transcripción y subtítulos automáticos (SRT/VTT) | Must | 5 |
| F-14 | Quitar silencios y muletillas | Must | 5 |
| F-15 | **Auto-edición con IA con revisión previa** (aplicar/descartar cada propuesta) | Must | 5 |
| F-16 | Copiloto en lenguaje natural sobre el timeline (con deshacer) | Should | 5 |
| F-17 | Búsqueda visual por contenido | Should | 6 |
| F-18 | Voz sintética, clonación local, doblaje con traducción | Should | 6 |
| F-19 | Quitar fondo, recorte de sujetos | Should | 6 |
| F-20 | Separación de stems (voz/batería/bajo) | Could | 6 |
| F-21 | Reencuadre vertical 9:16 siguiendo rostro, *shorts* automáticos | Should | 6 |
| F-22 | B-roll automático desde biblioteca local | Could | 6 |
| F-23 | Multicámara sincronizada por audio | Could | 7 |
| F-24 | Captura de pantalla/cámara/micrófono y grabación | Should | 7 |
| F-25 | Transmisión en directo (RTMP) y traducción en vivo | Could | 7 |
| F-26 | Intercambio: EDL, FCPXML, AAF, OTIO | Should | 8 |
| F-27 | Servidor MCP local para agentes (stdio, sin escribir en configs ajenas) | Should | 8 |
| F-28 | Control de calidad previo a exportar (medios faltantes, saturación, fotogramas negros) | Could | 8 |
| F-29 | 3D Studio (imagen a 3D, escena, render al timeline) | Won't (v1) | — |
| F-30 | Plugins de audio VST3 | Won't (v1) | — |
| F-31 | DCP / OpenEXR / DPX (cine) | Won't (v1) | — |
| F-32 | Publicar en YouTube desde la app | Won't (v1) | — |

> **Won't (v1)** no significa "nunca": se documentan en `docs/roadmap.md` con su razón (riesgo, esfuerzo, o requiere cuentas externas, lo que choca con C-01/C-04).

---

## 4. Arquitectura propuesta (a validar con ADRs en la Fase 1)

### 4.1 Decisiones clave (con alternativa y criterio)

| Decisión | Propuesta | Alternativa descartada | Razón |
|---|---|---|---|
| Distribución | Clon de git + lanzador (`aidivid.ps1` / `aidivid.sh`) que provisiona entorno con **uv** y lockfile | Instalador `.exe`, PyInstaller, Electron empaquetado | Cumple C-03; auditable; sin binarios opacos |
| Núcleo | **Python 3.12**, FastAPI, Pydantic v2, asyncio | Rust puro, Node | Ecosistema de IA local (faster-whisper, ONNX, Demucs); tipado estático con mypy |
| Medios | **FFmpeg/ffprobe** como proceso externo, nunca embebido | Bindings nativos | Aislamiento, licencia (GPL/LGPL externa), actualizable |
| Modelo de timeline | **OpenTimelineIO** como modelo y formato de intercambio | Formato propio opaco | Estándar abierto; cubre EDL/FCPXML/AAF vía adaptadores |
| Interfaz | **Web local** (TypeScript + React + Vite) servida por el backend en `127.0.0.1`, abierta en tu navegador o en una ventana `--app` | Electron/Tauri (generan ejecutable) | Cumple C-03; superficie de ataque conocida |
| Vista previa | `<video>` + proxies de baja resolución + WebCodecs/WebAudio donde aplique | Renderizar cada fotograma en servidor | Latencia aceptable y simplicidad |
| Trabajos pesados | Cola de trabajos con procesos aislados, cancelables, con progreso por SSE | Hilos en el servidor | Robustez; evita bloquear la API |
| IA | **Capa de proveedores** (`Transcriber`, `LLM`, `TTS`, `Segmenter`…) con implementaciones locales opcionales (faster-whisper, Ollama/llama.cpp, ONNX Runtime) | Dependencia obligatoria de una API en la nube | C-04; el usuario instala solo lo que usa |
| Persistencia | Proyecto = carpeta con `project.otio` + `project.json` (esquema versionado, JSON Schema) + `media/` por referencia | Base de datos binaria | Diff legible en git, migraciones explícitas |
| Seguridad local | Token por arranque, `Host`/`Origin` estrictos, sin CORS abierto, CSP estricta | Confiar en `localhost` | Lección del análisis (sección 1.2) |

### 4.2 Módulos (límites claros, dependencias hacia adentro)

```
src/aidivid/          # único paquete Python (ADR-0004), subpaquetes por capa
  cli.py              # `aidivid` : doctor, version (luego run, project, export, models)
  doctor.py           # diagnóstico local
  server/  mcp/       # FastAPI + auth local + OpenAPI + SSE; servidor MCP local
  render/             # timeline -> plan de render -> ffmpeg; cola y progreso
  media/ audio/ color/ ai/ interchange/   # ffprobe/ffmpeg, LUFS, LUTs, proveedores IA, OTIO/EDL/FCPXML
  core/               # dominio puro: timeline, comandos, undo/redo (sin E/S)
apps/ui/              # TypeScript/React — solo habla con la API
docs/                 # Diátaxis + ADRs + modelo de amenazas
tests/                # unit, integration, policy (luego e2e, property, golden media)
tools/                # manifiesto de artefactos, scripts de CI y SBOM
```

Regla de dependencias (verificada por `import-linter`, contrato de capas): `cli` → `doctor | server | mcp` → `render` → `media | audio | color | ai | interchange` → `core`; `ui` solo conoce el contrato OpenAPI generado.

### 4.3 Patrones que sostienen la corrección

- **Comandos reversibles** (patrón Command) para toda mutación del timeline → deshacer/rehacer y auditoría gratis; el copiloto/MCP/IA solo emite comandos, nunca muta directamente.
- **Propuesta → revisión → aplicación** para toda acción de IA: la IA produce un *plan* (lista de comandos), el usuario lo revisa, se aplica como una sola transacción deshacible.
- **Render determinista**: mismo proyecto + misma versión = mismo plan de ffmpeg (se testea con *golden files* del filtergraph, no del vídeo).
- **Manifiesto de artefactos externos** (`tools/manifest.toml`): nombre, versión, URL, SHA-256, licencia, tamaño. Nada se descarga sin figurar ahí.
- **Modo sin red**: un interruptor global. Con él activo, cualquier intento de conexión saliente falla y se registra (test de integración con bloqueo de sockets).

---

## 5. Plan por fases

Convenciones: **E** = esfuerzo relativo (S ≤ 1 sem, M ≈ 2–3 sem, L ≈ 4–6 sem, XL > 6 sem, para una persona a tiempo parcial; sirve para ordenar, no para comprometer fechas). Cada fase tiene **entradas**, **entregables**, **criterios de salida** (medibles) y **riesgos**. Una fase no se cierra hasta cumplir todos sus criterios.

### Fase 0 — Gobernanza y cimientos del repositorio  · E: S

**Objetivo:** que el proyecto sea auditable desde el primer commit.

Entregables:
- [ ] `git init`, rama `main` protegida, historial lineal, commits firmados (SSH) y `Signed-off-by` (DCO).
- [ ] Licencia con identificador SPDX (propuesta: **Apache-2.0**; ver decisión D-1) y `REUSE.toml`; `reuse lint` en verde.
- [ ] `README.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md`, `GOVERNANCE.md`, `CHANGELOG.md` (Keep a Changelog), `SUPPORT.md`.
- [ ] `docs/requirements.md` con F-01…F-32 en formato ISO 29148 (ID, descripción, prioridad, criterio de aceptación, método de verificación).
- [ ] `docs/threat-model.md` (STRIDE sobre: API local, descarga de artefactos, importación de medios hostiles, plugins/MCP, proyectos importados).
- [ ] `docs/adr/0001-procedencia-y-reutilizacion.md`, `PROVENANCE.md`, `0002-distribucion-sin-exe.md`, `0003-stack.md` (plantilla MADR).
- [ ] Definición de Hecho (DoD) y de Listo (DoR) en `docs/process.md`.
- [ ] Herramientas: `uv`, `ruff` (lint + format), `mypy --strict`, `pytest`, `pre-commit`, `import-linter`, `pnpm`, `eslint`, `prettier`, `tsc --noEmit`, `commitlint`.
- [ ] CI (GitHub Actions) con permisos mínimos, acciones **fijadas por SHA**, jobs: lint, tipos, tests, `reuse`, `gitleaks`, `pip-audit`/`osv-scanner`, `bandit`, `semgrep`, SBOM CycloneDX. (Scorecard retirado: la imagen oficial falla y generaba correos; revisar de nuevo más adelante.)
- [ ] `.editorconfig`, `.gitattributes`, `.gitignore` (sin medios ni modelos).

Criterios de salida:
- CI verde en un PR de ejemplo; no se puede hacer *merge* con CI roja.
- `git clone` + un solo comando (`./aidivid doctor`) imprime un diagnóstico coherente (aunque no haga nada más).
- El modelo de amenazas tiene al menos 15 amenazas con mitigación o riesgo aceptado, cada una con dueño.

Riesgos: sobre-ingeniería de proceso → mantener plantillas mínimas; el rigor se mide por los gates, no por la cantidad de documentos.

---

### Fase 1 — Requisitos, arquitectura y contratos  · E: M

**Objetivo:** congelar lo que se construye y cómo se verifica, antes de escribir el producto.

Entregables:
- [ ] Requisitos *Must* detallados con criterios de aceptación en formato Given/When/Then.
- [ ] Atributos de calidad medibles (ISO 25010), p. ej.: abrir un proyecto de 500 clips < 2 s; latencia de acción de edición < 100 ms; exportación 1080p30 H.264 ≥ 1× tiempo real en hardware de referencia; memoria < 2 GB en edición 4K con proxies.
- [ ] Diagramas C4 (contexto, contenedores, componentes) en Mermaid.
- [ ] **Contrato OpenAPI 3.1** del servidor y JSON Schemas del proyecto (`project.json` v1) — fuente única; el cliente TypeScript se **genera**.
- [ ] Especificación del formato de proyecto y política de migraciones (cada versión de esquema → función de migración con test).
- [ ] Hardware de referencia y matriz de plataformas (Windows 10/11 x64 primero; Linux después; macOS si hay quien lo mantenga).
- [ ] Manifiesto de artefactos externos (`tools/manifest.toml`) con FFmpeg y primeros modelos candidatos, licencias revisadas.
- [ ] Auditoría de licencias de dependencias candidatas (FFmpeg GPL vs LGPL, modelos con licencias restrictivas) → decisión D-2.
- [ ] Prototipos desechables (*spikes*) con **tiempo acotado** para los 4 riesgos técnicos: (a) preview sincronizada audio/vídeo en navegador, (b) filtergraph de ffmpeg generado desde OTIO, (c) transcripción local con faster-whisper en CPU, (d) lanzador con `uv` en Windows limpio. Resultado: ADR con medidas, no código reutilizable.

Criterios de salida:
- Cada requisito *Must* tiene al menos un caso de prueba planificado (matriz de trazabilidad `docs/traceability.csv`).
- Los 4 spikes tienen ADR con datos; los riesgos "rojos" bajan o se cambia el alcance.
- Revisión cruzada del contrato OpenAPI por alguien distinto de quien lo escribió (o por una revisión asistida con checklist, registrada).

---

### Fase 2 — Esqueleto andante (*walking skeleton*)  · E: M

**Objetivo:** el camino mínimo de extremo a extremo, con toda la tubería de calidad ya encendida.

Alcance funcional: arrancar la app, importar un vídeo, verlo en pantalla, guardar y reabrir el proyecto.

Entregables:
- [ ] `./aidivid run` (PowerShell y shell): provisiona entorno con `uv sync --frozen`, verifica FFmpeg, arranca el servidor en `127.0.0.1` con token efímero y abre el navegador.
- [ ] `aidivid doctor`: comprueba Python, FFmpeg, GPU, espacio en disco, permisos; no hace red.
- [ ] Servidor FastAPI con: `/health`, autenticación local (token + `Host`/`Origin`), importación vía `ffprobe`, miniaturas, servir medios por *range requests* con rutas saneadas.
- [ ] UI mínima: biblioteca de medios, monitor de vista previa, guardar/abrir proyecto.
- [ ] Formato de proyecto v1 con validación por JSON Schema y **migración vacía probada**.
- [ ] Registro estructurado local (JSON lines) sin datos personales y con rotación.
- [ ] Pruebas: unitarias del dominio, de integración de la API (con ffmpeg real sobre medios de prueba **generados** en CI), e2e con Playwright (importar → ver → guardar → reabrir).
- [ ] Modo sin red probado: test que bloquea sockets salientes y verifica que la app funciona.

Criterios de salida:
- Desde un Windows limpio con solo Git y `uv`, `git clone` → `./aidivid run` funciona en < 5 min y sin cuentas.
- Cobertura ≥ 80 % en `core` y `server`; e2e verde en CI.
- Escaneo de CI sin secretos, sin dependencias con CVE alta/crítica sin excepción documentada.
- Se verifica que el servidor **rechaza** peticiones sin token, con `Host` ajeno o con `Origin` de otro sitio (tests de seguridad).

Riesgos: complejidad del lanzador en Windows → probado en una VM limpia como parte del criterio.

---

### Fase 3 — Núcleo de edición y exportación  · E: XL

**Objetivo:** un editor realmente usable para cortar y exportar (cubre F-02…F-06).

Entregables:
- [ ] Modelo de timeline en `core` (OTIO): pistas de vídeo/audio, clips, huecos, marcadores. **Sin E/S.**
- [ ] Sistema de comandos con deshacer/rehacer; pruebas basadas en propiedades (Hypothesis): *para toda secuencia de comandos, aplicar y deshacer todo vuelve al estado inicial*.
- [ ] Operaciones: dividir, recortar, mover, ripple/roll/slip/slide, duplicar, eliminar con cierre de hueco, imanes/*snapping*.
- [ ] Miniaturas por clip, forma de onda del audio, zoom del timeline, atajos de teclado configurables.
- [ ] Proxies y caché (generación en segundo plano, invalidación por huella del medio).
- [ ] Traductor timeline → plan de render → ffmpeg (módulo `render`); pruebas *golden* del filtergraph.
- [ ] Cola de exportación con progreso (SSE), cancelación y reanudación segura; perfiles MP4/H.264, H.265, ProRes, WebM; aceleración por hardware **opcional** detectada por `doctor`.
- [ ] Autoguardado con recuperación ante caída (diario de comandos).
- [ ] Rendimiento: pruebas de carga automatizadas con proyectos sintéticos (500 clips) frente a los umbrales de la Fase 1.
- [ ] Accesibilidad: foco, navegación por teclado, contraste AA en las vistas principales.

Criterios de salida:
- Un editor puede completar de punta a punta: importar, cortar, ordenar, exportar un MP4 verificado con `ffprobe` (duración, códecs, A/V sync ±1 fotograma) en CI.
- Cobertura ≥ 85 % en `core` y `render`; **mutation testing** (mutmut/cosmic-ray) ≥ 70 % en `core`.
- Fuzzing básico de importación (archivos truncados/corruptos) sin caídas del servidor.
- Los umbrales de rendimiento de la Fase 1 se cumplen en el hardware de referencia.

Riesgos: sincronía A/V en el preview del navegador → plan B documentado en ADR (proxy renderizado por segmentos).

---

### Fase 4 — Color, audio, efectos y gráficos  · E: L

**Objetivo:** calidad de postproducción (F-07…F-12).

Entregables:
- [ ] Efectos como **registro declarativo** (nombre, parámetros tipados, rango, plantilla de filtro) — añadir un efecto no toca el núcleo.
- [ ] Keyframes con interpolación lineal/Bézier; velocidad variable con *speed ramps*.
- [ ] Transiciones en el corte; capas de ajuste; máscaras básicas.
- [ ] Color: balance primario, curvas, LUTs `.cube` (validadas), *scopes* calculados en servidor sobre el fotograma de vista previa; luego nodos y cualificador HSL.
- [ ] Audio: ganancia por pista y máster, medidor, normalización EBU R128 (`loudnorm` de dos pasadas), *ducking* automático, *fades*.
- [ ] Títulos y subtítulos con estilo (render por ffmpeg/libass); plantillas en archivos versionados.
- [ ] Pruebas de imagen: comparación con tolerancia (SSIM/PSNR) contra fotogramas de referencia generados.

Criterios de salida:
- Cada efecto tiene: esquema, prueba de filtergraph y prueba de imagen.
- Medición LUFS del audio exportado dentro de ±0,5 LU del objetivo en CI.
- Sin regresión de rendimiento > 10 % respecto a la Fase 3 (benchmark guardado).

---

### Fase 5 — Fundación de IA local y primeras funciones de IA  · E: L

**Objetivo:** infraestructura de IA segura y las funciones de mayor valor (F-13…F-16).

Entregables:
- [ ] Interfaces de proveedor (`Transcriber`, `LLM`, `Embedder`…) y el **gestor de modelos**: lee `tools/manifest.toml`, descarga **solo con confirmación explícita del usuario**, verifica SHA-256 y licencia, guarda en una carpeta configurable, permite borrar y reportar espacio.
- [ ] Detección de dispositivo (CPU/CUDA/DirectML/ROCm) con degradación a CPU y mensajes claros.
- [ ] Transcripción local (faster-whisper) con marcas de palabra → subtítulos SRT/VTT editables.
- [ ] **Quitar silencios y muletillas**: detección → *propuesta* de cortes (en el punto más silencioso) → revisión visual → aplicación transaccional deshacible.
- [ ] **Auto-edición** (F-15): planificador que genera una lista de comandos (cortes, zooms, capítulos) a partir de transcripción y estilo; siempre pasa por la pantalla de revisión.
- [ ] Copiloto (F-16): LLM local (Ollama/llama.cpp) con **herramientas acotadas** = un subconjunto de comandos del timeline; validación estricta de argumentos; sin ejecución de código arbitrario.
- [ ] Evaluación: conjunto pequeño de medios de prueba con transcripciones de referencia → **WER** y precisión de cortes medidos y guardados como línea base; las regresiones rompen la CI de IA (job opcional, no bloquea PR gratuitos pero sí la versión).
- [ ] Defensa ante inyección de instrucciones: el texto transcrito/medios se trata como **datos**, nunca como instrucciones al copiloto; test con corpus de ataques.

Criterios de salida:
- Todo funciona **sin conexión** tras descargar los modelos; con red bloqueada, ninguna función de IA intenta salir.
- Ninguna acción de IA modifica el proyecto sin pasar por revisión y sin ser deshacible.
- Las métricas de calidad base (WER, etc.) están registradas y versionadas.

Riesgos: tamaño y licencias de modelos, hardware insuficiente → el producto sigue siendo útil sin IA (módulos opcionales, `doctor` explica qué falta).

---

### Fase 6 — IA avanzada de audio y vídeo  · E: XL

**Objetivo:** funciones diferenciales (F-17…F-22), cada una como **módulo opcional independiente**.

Orden recomendado (de mayor valor/riesgo menor a menor):
1. Búsqueda visual por contenido (embeddings locales, índice en disco).
2. Reencuadre 9:16 con seguimiento de rostro y *shorts* automáticos.
3. Quitar fondo / recorte de sujetos.
4. Voz sintética y doblaje con traducción local (sin clonación al principio).
5. Separación de stems.
6. Clonación de voz **solo con aviso de consentimiento explícito y registro local** (ver riesgos éticos).
7. B-roll automático desde biblioteca local.

Cada módulo entrega: ADR (modelo, licencia, hardware mínimo), interfaz del proveedor, pruebas con medios sintéticos, métrica de calidad base, documentación de uso y límites.

Criterios de salida (por módulo): se puede **desinstalar** sin tocar el núcleo; el núcleo sigue pasando todos sus tests sin él; manifiesto actualizado con hash y licencia.

Riesgos éticos/legales: clonación de voz y *deepfakes* → política documentada en `docs/ethics.md`, aviso de consentimiento, sin subir muestras a ningún lado.

---

### Fase 7 — Captura, multicámara y directo  · E: L

**Objetivo:** F-23…F-25. Es la fase de mayor riesgo de plataforma; se puede **diferir** a v1.1 sin romper el producto.

Entregables:
- [ ] Captura de pantalla/ventana/cámara/micrófono mediante APIs del navegador (`getDisplayMedia`) y ffmpeg; grabación a disco con segmentos recuperables.
- [ ] Sincronización multicámara por audio (correlación cruzada), con prueba de precisión sobre medios sintéticos desfasados.
- [ ] Transmisión RTMP mediante ffmpeg, **solo hacia el destino que el usuario escriba**; ninguna clave se guarda en claro (keyring o memoria).
- [ ] Traducción en vivo: transcripción + traducción local con subtítulos superpuestos; medición de latencia objetivo.

Criterios de salida: pruebas automáticas con fuentes simuladas; la captura **nunca** instala *hooks* globales de teclado/ratón (decisión de privacidad documentada en ADR).

---

### Fase 8 — Interoperabilidad, agentes y control de calidad  · E: M

**Objetivo:** F-26…F-28.

Entregables:
- [ ] Importar/exportar EDL, FCPXML, AAF y OTIO mediante adaptadores; pruebas de ida y vuelta (*round-trip*) con archivos de muestra.
- [ ] Servidor **MCP local** (stdio por defecto; HTTP solo en `127.0.0.1` con token): herramientas = el mismo conjunto de comandos validados que usa el copiloto; el proyecto **no modifica** configuraciones de otros programas, solo imprime el fragmento a copiar.
- [ ] Control de calidad previo a exportar: medios faltantes, fotogramas negros/congelados, audio saturado, desincronías; informe en pantalla.
- [ ] Modelo de amenazas actualizado (MCP = nuevo límite de confianza).

Criterios de salida: *round-trip* sin pérdida de cortes/pistas en el conjunto de prueba; prueba de que una herramienta MCP con argumentos inválidos o maliciosos es rechazada sin efectos.

---

### Fase 9 — Endurecimiento, accesibilidad, i18n y documentación  · E: M

Entregables:
- [ ] Revisión de seguridad completa contra ASVS (partes aplicables) y **pruebas de intrusión propias** de la API local (fuzzing con Schemathesis sobre el OpenAPI).
- [ ] Auditoría de accesibilidad WCAG 2.2 AA (automática con axe + recorrido manual).
- [ ] i18n completa ES/EN con extracción automática y prueba de que no quedan cadenas fijas.
- [ ] Manual (Diátaxis): tutorial de primer vídeo, guías por tarea, referencia de comandos y atajos, explicación de la arquitectura y de la política de red.
- [ ] Rendimiento: perfilado y optimización con *benchmarks* versionados.
- [ ] Prueba de instalación limpia en Windows 10, Windows 11 y Linux (VM efímeras en CI o manual documentado).

Criterios de salida: 0 hallazgos altos/críticos abiertos; insignia **OpenSSF Best Practices (passing)**.

---

### Fase 10 — Lanzamiento 1.0 y operación abierta  · E: S

Entregables:
- [ ] Etiqueta `v1.0.0` **firmada**, *tarball* fuente generado por CI con **procedencia SLSA** y SBOM adjunto; sin binarios ejecutables.
- [ ] Interfaz precompilada incluida en el *tarball* (para quien no quiera instalar Node), reproducible desde la etiqueta: checksum publicado y comando de verificación (`./aidivid verify-release`).
- [ ] Política de versiones y soporte, calendario de revisiones de dependencias (Renovate/Dependabot con revisión humana).
- [ ] Proceso de divulgación de vulnerabilidades operativo (`SECURITY.md` + aviso privado).
- [ ] Hoja de ruta pública (`docs/roadmap.md`) con los *Won't (v1)*.

Criterios de salida: un tercero puede clonar, verificar la firma de la etiqueta, reconstruir y obtener los mismos *checksums*.

---

## 6. Ciclo de trabajo dentro de cada fase

1. **Listo (DoR):** requisito con criterio de aceptación y caso de prueba planificado.
2. **Diseño breve:** si cambia una interfaz pública o una decisión de arquitectura → ADR + actualización del OpenAPI/JSON Schema **antes** del código.
3. **Prueba primero** para el dominio (`core`): escribir la prueba que falla, luego el código.
4. **PR pequeño** (< 400 líneas netas salvo generados), una intención, Conventional Commit, enlazado al ID de requisito (`Refs: F-03`).
5. **Revisión**: lista de comprobación (seguridad, red, errores, accesibilidad, licencias). Si el cambio lo escribe una IA, lo revisa un humano igual: la IA no aprueba sus propios PR.
6. **Hecho (DoD):** CI verde, cobertura sin bajar, documentación y `CHANGELOG` actualizados, matriz de trazabilidad al día, sin `TODO` sin issue.
7. **Cierre de fase:** demo desde un clon limpio + revisión de criterios de salida + retrospectiva breve + actualización del registro de riesgos.

---

## 7. Puertas de calidad (se aplican automáticamente en CI)

| Puerta | Umbral | Fase desde la que bloquea |
|---|---|:--:|
| Formato y lint (`ruff`, `eslint`, `prettier`) | 0 errores | 0 |
| Tipado (`mypy --strict`, `tsc --noEmit`) | 0 errores | 0 |
| Dependencias de módulos (`import-linter`) | 0 violaciones | 0 |
| Secretos (`gitleaks`) | 0 hallazgos | 0 |
| Licencias (`reuse lint` + auditoría de dependencias) | Conforme | 0 |
| Vulnerabilidades (`pip-audit`, `osv-scanner`) | 0 altas/críticas sin excepción documentada | 0 |
| SAST (`bandit`, `semgrep`) | 0 altos | 2 |
| Pruebas unitarias/integración | Todas verdes | 2 |
| Cobertura | `core` ≥ 85 %, resto ≥ 75 % | 3 |
| Mutación (`core`) | ≥ 70 % | 3 |
| E2E (Playwright) | Verde | 2 |
| Contrato API (Schemathesis) | Sin fallos | 2 |
| Accesibilidad (axe) | 0 graves | 3 |
| Rendimiento (benchmarks) | Sin regresión > 10 % | 3 |
| Sin red saliente (prueba de bloqueo de sockets) | Verde | 2 |
| SBOM + procedencia en lanzamientos | Generados | 10 |

---

## 8. Registro de riesgos (resumen; se mantiene vivo en `docs/risks.md`)

| ID | Riesgo | Prob. | Impacto | Mitigación | Fase |
|----|--------|:--:|:--:|---|:--:|
| R-1 | Sincronía A/V del preview en navegador | M | A | Spike en Fase 1; plan B de proxies por segmentos | 1, 3 |
| R-2 | Alcance gigantesco (producto de referencia es enorme) | A | A | MoSCoW, módulos opcionales, *Won't (v1)* explícitos, cierre por fases | todas |
| R-3 | Licencias de FFmpeg/modelos incompatibles con la licencia elegida | M | A | Auditoría en Fase 1; FFmpeg externo; manifiesto con licencias | 1 |
| R-4 | Hardware sin GPU → IA lenta | A | M | Degradar a CPU, modelos pequeños, mensajes honestos en `doctor` | 5, 6 |
| R-5 | Lanzador frágil en Windows (sin `.exe`) | M | A | Spike + prueba en VM limpia como criterio de salida | 1, 2 |
| R-6 | Superficie de ataque de la API local | M | A | Token, Host/Origin, fuzzing, modelo de amenazas | 2, 9 |
| R-7 | Medios maliciosos (parsers de ffmpeg) | M | A | Proceso aislado, límites de recursos, sin ejecutar nada del medio, fuzzing | 3 |
| R-8 | Código generado por IA sin entender (vibecoding) | A | A | Pruebas primero, PR pequeños, revisión humana, ADRs, trazabilidad | todas |
| R-9 | Uso indebido de voz clonada | M | A | Aviso de consentimiento, todo local, política ética documentada | 6 |
| R-10 | Dependencia comprometida (cadena de suministro) | B | A | Lockfiles con hash, Dependabot + revisión, SBOM, acciones fijadas por SHA | 0+ |
| R-11 | Un solo mantenedor (bus factor) | A | M | Documentación Diátaxis, ADRs, procesos escritos, contribuciones fáciles | todas |
| R-12 | Incorporar material sin base de derechos clara o con componentes de terceros copiados del paquete | M | A | Política de procedencia (1.1), `PROVENANCE.md`, `reuse lint`, componentes de terceros solo desde su fuente oficial | todas |

---

## 9. Decisiones que necesito de ti antes de la Fase 0

| ID | Decisión | Mi recomendación | Por qué importa |
|----|----------|------------------|-----------------|
| D-1 | Licencia del código | **Apache-2.0** (permisiva, con cláusula de patentes). Alternativa: **GPL-3.0-or-later** si quieres que las derivadas también sean abiertas | Condiciona dependencias y contribuciones |
| D-2 | FFmpeg: ¿build GPL o LGPL? | LGPL externo + descarga opt-in con hash | Códecs disponibles vs. obligaciones de licencia |
| D-3 | Plataformas del 1.0 | **Windows 10/11 primero**, Linux en 1.1 | Marca el alcance de pruebas y de la VM de referencia |
| D-4 | Interfaz | Web local en tu navegador (recomendado) vs. ventana propia (más trabajo, y suele implicar un `.exe`) | Cumple "sin instalador" |
| D-5 | Nombre y marca del proyecto | **Resuelta: AIDivid (AI Director Video)** | Verificar disponibilidad del nombre (repositorio, PyPI, marcas) en la Fase 0 |
| D-8 | Titularidad del material de Aicrag a reutilizar | **Resuelta (declaración del titular):** Aicrag es una app genérica generada con IA, sin repositorio original ni terceros con derechos identificables. Se registra en `PROVENANCE.md` con las huellas SHA-256 de los paquetes | Base de derechos de la sección 1.1. Nota: la protección de autor de obra generada con IA puede ser limitada según la jurisdicción, y la IA puede haber reproducido fragmentos de terceros: de ahí el escáner de licencias |
| D-6 | ¿Repositorio público desde el día 1? | Sí, con la carpeta `D:\Github Projects\REA\aicrag` como copia de trabajo | La transparencia exige historial público |
| D-7 | Hardware de referencia (CPU/GPU/RAM) | El tuyo, para fijar los umbrales de rendimiento | Hace medibles los requisitos de rendimiento |

---

## 10. Primeros pasos concretos (cuando apruebes este plan)

1. Responder D-1…D-4, D-6 y D-7 (D-5 y D-8 ya están resueltas) (basta con "ok a tus recomendaciones" o los cambios que quieras).
2. Ejecutar la **Fase 0**: `git init` en `D:\Github Projects\REA\aicrag`, estructura de carpetas, licencia, gobernanza, CI y plantillas de ADR.
3. Abrir los 4 *spikes* de la Fase 1 con tiempo acotado y registrar resultados en ADRs.
4. Revisar este plan con los datos de los spikes y publicar la **v0.2** antes de empezar la Fase 2.

---

## 11. Qué significa "terminado" para el proyecto

El 1.0 está terminado cuando se cumplen **todas** estas condiciones:

- Un tercero, desde cero, clona el repositorio, verifica la etiqueta firmada, ejecuta un comando y edita y exporta un vídeo **sin registrarse, sin instalar un `.exe` y sin conexión** (tras descargar, si quiere, los modelos).
- Todos los requisitos *Must* tienen prueba automática trazable y en verde.
- No existe código de telemetría, licencias, pagos, cuentas ni auto-actualización (verificado por pruebas y revisión).
- Cada artefacto externo está declarado con versión, licencia y hash.
- La documentación permite a un colaborador nuevo hacer su primer PR en un día.
