# Requisitos (ISO/IEC/IEEE 29148, formato resumido)

Cada requisito tiene **ID, prioridad MoSCoW, criterio de aceptación y método de verificación**. La trazabilidad hacia pruebas está en [traceability.csv](traceability.csv). Los criterios Given/When/Then de los *Must* están en [acceptance-criteria.md](acceptance-criteria.md).

Método de verificación: **T** = prueba automática · **I** = inspección/revisión · **D** = demostración · **A** = análisis/medición.

## 1. Restricciones del proyecto

| ID | Restricción | Criterio de aceptación | Ver. |
|----|-------------|------------------------|:----:|
| C-01 | Sin registro, cuentas ni login | `src/` no contiene cadenas de autenticación contra terceros ni dominios de licencias/cuentas | T (`tests/policy`) |
| C-02 | Sin venta, suscripciones, licencias, HWID ni marca de agua | `src/` no contiene código de pagos/licencias; el repo es Apache-2.0 | T + I |
| C-03 | Sin instalador `.exe` | El repo no versiona binarios ejecutables; `aidivid.ps1/.sh` es el único lanzador | T + I |
| C-04 | Uso local; red saliente desactivada por defecto | Ningún módulo importa bibliotecas de red salvo los allowlisted; servidor solo en `127.0.0.1` | T |
| C-05 | Auditable por git | CI público, lockfiles, SBOM, etiquetas firmadas | I |
| C-06 | Estándares de código abierto | `reuse lint` conforme; SECURITY, CONTRIBUTING, CoC, GOVERNANCE presentes | T |
| C-07 | Desarrollo trazable (no "vibecoding") | Cada requisito *Must* tiene fila en `traceability.csv` con prueba | I |

## 2. Requisitos no funcionales (ISO/IEC 25010)

| ID | Atributo | Requisito medible | Prio | Ver. | Fase |
|----|----------|-------------------|:----:|:----:|:----:|
| NF-01 | Seguridad | La API local rechaza peticiones sin token, con `Host` ajeno o con `Origin` de otro sitio | Must | T | 2 |
| NF-02 | Seguridad | Ningún secreto en el repositorio (`gitleaks` sin hallazgos) | Must | T | 0 |
| NF-03 | Seguridad | 0 vulnerabilidades altas/críticas sin excepción documentada | Must | T | 0 |
| NF-04 | Privacidad | Cero telemetría; ningún dato sale sin acción explícita del usuario | Must | T + I | 0 |
| NF-05 | Fiabilidad | Pérdida máxima de trabajo ante caída: 30 s (autoguardado + diario de comandos) | Must | T | 3 |
| NF-06 | Rendimiento | Abrir proyecto de 500 clips en < 2 s (hardware de referencia) | Should | A | 3 |
| NF-07 | Rendimiento | Acción de edición con respuesta visible < 100 ms | Should | A | 3 |
| NF-08 | Rendimiento | Exportación 1080p30 H.264 ≥ 1× tiempo real | Should | A | 3 |
| NF-09 | Rendimiento | Memoria < 2 GB en edición 4K con proxies | Should | A | 3 |
| NF-10 | Usabilidad | Primer vídeo exportado siguiendo el tutorial en < 15 min | Should | D | 9 |
| NF-11 | Accesibilidad | WCAG 2.2 AA en vistas principales (axe: 0 graves) | Should | T + I | 3, 9 |
| NF-12 | Portabilidad | Windows 10/11 x64 en 1.0; Linux en 1.1 | Must | T | 2 |
| NF-13 | Mantenibilidad | Cobertura `core` ≥ 85 %, resto ≥ 75 %; mutación `core` ≥ 70 % | Must | T | 3 |
| NF-14 | Mantenibilidad | 0 violaciones de capas (`import-linter`), tipado estricto sin errores | Must | T | 0 |
| NF-15 | Reproducibilidad | Mismo tag → mismo árbol y checksums verificables | Should | T | 10 |
| NF-16 | Internacionalización | ES y EN sin cadenas fijas en la UI | Should | T | 9 |
| NF-17 | Licencias | `reuse lint` conforme; licencias de dependencias auditadas | Must | T | 0 |

## 3. Requisitos funcionales

| ID | Función | Prio | Criterio de aceptación (resumen) | Ver. | Fase |
|----|---------|:----:|----------------------------------|:----:|:----:|
| F-01 | Importar medios con `ffprobe` | Must | Dado un vídeo válido, aparece en la biblioteca con duración, códecs y resolución correctos; un archivo corrupto muestra error sin caída | T | 2 |
| F-02 | Proyecto: crear, abrir, guardar, autoguardado, deshacer/rehacer | Must | Guardar y reabrir reproduce el mismo estado; deshacer todo vuelve al inicio (propiedad) | T | 2–3 |
| F-03 | Timeline multipista y operaciones de edición | Must | Cortar, mover, recortar y ripple producen el estado esperado y son reversibles | T | 3 |
| F-04 | Previsualización con audio, miniaturas y forma de onda | Must | A/V sincronizados ±1 fotograma | T + A | 3 |
| F-05 | Proxies y caché de render | Should | Edición 4K fluida con proxies; invalidación por huella | T | 3 |
| F-06 | Exportación con cola en segundo plano | Must | MP4 verificado con `ffprobe` (duración, códec, sync); cancelable | T | 3 |
| F-07 | Transiciones, efectos, keyframes y curvas Bézier | Must | Cada efecto: esquema + prueba de filtergraph + prueba de imagen | T | 4 |
| F-08 | Velocidad variable y *speed ramps* | Should | Audio e imagen sincronizados tras la rampa | T | 4 |
| F-09 | Corrección de color (primaria, LUTs, curvas) | Must | LUT `.cube` aplicada coincide con referencia (SSIM ≥ umbral) | T | 4 |
| F-10 | Color por nodos, cualificador HSL, *scopes* | Should | *Scopes* coinciden con referencia numérica | T | 4 |
| F-11 | Mezclador, medidores, normalización, *ducking* | Must | LUFS final dentro de ±0,5 LU del objetivo | T | 4 |
| F-12 | Títulos, gráficos y subtítulos con estilo | Must | Subtítulos quemados coinciden con la referencia | T | 4 |
| F-13 | Transcripción y subtítulos automáticos (SRT/VTT) | Must | WER sobre el conjunto de prueba ≤ umbral registrado | T | 5 |
| F-14 | Quitar silencios y muletillas | Must | Cortes en el punto más silencioso; propuesta revisable | T | 5 |
| F-15 | Auto-edición con IA con revisión previa | Must | Nada se aplica sin revisión; todo en una transacción deshacible | T | 5 |
| F-16 | Copiloto en lenguaje natural con herramientas acotadas | Should | Argumentos inválidos rechazados; texto de medios tratado como datos | T | 5 |
| F-17 | Búsqueda visual por contenido | Should | Recall@k ≥ umbral sobre conjunto de prueba | T | 6 |
| F-18 | Voz sintética, clonación local y doblaje | Should | Aviso de consentimiento obligatorio; todo local | T + I | 6 |
| F-19 | Quitar fondo y recorte de sujetos | Should | IoU ≥ umbral sobre conjunto de prueba | T | 6 |
| F-20 | Separación de stems | Could | Pistas resultantes suman la mezcla original ± tolerancia | T | 6 |
| F-21 | Reencuadre 9:16 y *shorts* automáticos | Should | Rostro dentro del encuadre ≥ 95 % de fotogramas | T | 6 |
| F-22 | B-roll automático desde biblioteca local | Could | Propuestas revisables, sin red | T | 6 |
| F-23 | Multicámara sincronizada por audio | Could | Desfase estimado ± 1 fotograma en medios sintéticos | T | 7 |
| F-24 | Captura de pantalla, cámara y micrófono | Should | Grabación a disco recuperable; sin *hooks* globales de teclado/ratón | T + I | 7 |
| F-25 | Transmisión RTMP y traducción en vivo | Could | Solo hacia el destino que escribe el usuario; claves no guardadas en claro | T | 7 |
| F-26 | Intercambio EDL, FCPXML, AAF, OTIO | Should | *Round-trip* sin pérdida de cortes/pistas | T | 8 |
| F-27 | Servidor MCP local para agentes | Should | Herramientas = comandos validados; no escribe configs ajenas | T | 8 |
| F-28 | Control de calidad previo a exportar | Could | Detecta medios faltantes, fotogramas negros y audio saturado | T | 8 |
| F-29 | 3D Studio | Won't (v1) | — | — | — |
| F-30 | Plugins de audio VST3 | Won't (v1) | — | — | — |
| F-31 | DCP / OpenEXR / DPX | Won't (v1) | — | — | — |
| F-32 | Publicar en YouTube desde la app | Won't (v1) | Requiere cuentas externas (choca con C-01/C-04) | — | — |
