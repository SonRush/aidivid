# Modelo de amenazas (STRIDE) — v0.1

Se revisa en cada cierre de fase. Estado: **M** = mitigación definida · **A** = riesgo aceptado (con razón) · **P** = pendiente de la fase indicada.

## 1. Activos

| ID | Activo | Por qué importa |
|----|--------|-----------------|
| A1 | Medios y proyectos del usuario | Contenido privado, horas de trabajo |
| A2 | Equipo del usuario (archivos, procesos) | Una vulnerabilidad podría ejecutar código |
| A3 | Claves opcionales (destino RTMP, API propia) | Suplantación o abuso |
| A4 | Integridad del código y artefactos | Cadena de suministro |
| A5 | Privacidad (no salir datos) | Principio rector del proyecto |

## 2. Límites de confianza

1. **Navegador ⇄ servidor local** (`127.0.0.1`).
2. **Servidor ⇄ procesos hijos** (ffmpeg, trabajos de IA).
3. **Aplicación ⇄ sistema de archivos** (medios, proyectos, modelos).
4. **Aplicación ⇄ red** (desactivada por defecto; solo descargas opt-in).
5. **Aplicación ⇄ agentes/MCP** (fase 8).
6. **Repositorio ⇄ CI ⇄ lanzamiento** (cadena de suministro).

## 3. Amenazas

| ID | STRIDE | Amenaza | Mitigación | Dueño | Estado | Fase |
|----|:------:|---------|------------|-------|:------:|:----:|
| T-01 | S | Una web maliciosa llama a la API en `127.0.0.1` (CSRF / DNS rebinding) | Token por arranque, validación estricta de `Host` y `Origin`, sin CORS abierto | Mantenedor | M | 2 |
| T-02 | S/E | Otro proceso local del mismo usuario usa la API | Token aleatorio de 256 bits solo en memoria y en la URL de arranque; rotación por sesión | Mantenedor | M | 2 |
| T-03 | T | Archivo de medios malicioso explota el *parser* de ffmpeg | ffmpeg como proceso aislado con límites de CPU/memoria/tiempo, sin red, entradas por ruta saneada; fuzzing de importación (límites de CPU/memoria de ffmpeg pendientes) | Mantenedor | M/P | 3 |
| T-04 | T | Proyecto importado con rutas relativas maliciosas (`../../`) | Normalización y confinamiento de rutas; validación por JSON Schema | Mantenedor | M | 2 |
| T-05 | T/E | Inyección de parámetros en la línea de comandos de ffmpeg (nombres de archivo/filtros) | Argumentos como lista (sin shell), escape de filtergraph por constructor tipado, nunca concatenar cadenas | Mantenedor | M | 3 |
| T-06 | T | Descarga de un artefacto manipulado (modelo/FFmpeg) | Manifiesto con URL fija y SHA-256; verificación obligatoria; descarga solo con confirmación | Mantenedor | M | 5 |
| T-07 | T | Dependencia comprometida (cadena de suministro) | Lockfiles con hash, Dependabot con revisión humana, SBOM, `pip-audit`, acciones de CI fijadas por SHA | Mantenedor | M | 0 |
| T-08 | T | Modificación maliciosa del repositorio o de una versión | Commits y etiquetas firmados, rama protegida, revisión obligatoria, tarball con procedencia SLSA | Mantenedor | M/P | 0, 10 |
| T-09 | R | Falta de trazabilidad de cambios en el proyecto del usuario | Diario de comandos local con marcas de tiempo | Mantenedor | M | 3 |
| T-10 | I | Exfiltración de datos por telemetría o red | Sin telemetría; sin bibliotecas de red importables (prueba de política); modo sin red verificado con bloqueo de sockets | Mantenedor | M | 0, 2 |
| T-11 | I | Rutas absolutas o nombres de usuario en el diagnóstico compartido | `doctor` no imprime rutas de usuario; informes de fallo locales y redactados | Mantenedor | M | 0 |
| T-12 | I | Claves (RTMP/API) guardadas en claro | Almacén del SO (keyring) o solo memoria; nunca en el proyecto ni en logs | Mantenedor | M | 7 |
| T-13 | D | Medio enorme o malformado agota CPU/RAM/disco | Límites de recursos, cola con cancelación, verificación de espacio libre antes de exportar | Mantenedor | M | 3 |
| T-14 | E | Una herramienta MCP o el copiloto ejecuta acciones fuera del timeline | Conjunto cerrado de comandos validados por esquema; sin ejecución de código ni de shell | Mantenedor | M | 5, 8 |
| T-15 | T | Inyección de instrucciones: texto transcrito o en metadatos manipula al LLM | Tratar medios y transcripciones como **datos**; salidas del LLM = propuestas que el usuario revisa; corpus de ataques en pruebas | Mantenedor | M | 5 |
| T-16 | E | Plugin o módulo opcional de IA carga código arbitrario | Sin plugins de terceros en 1.0; módulos opcionales solo del repositorio; modelos en formatos seguros (safetensors/ONNX), nunca `pickle` | Mantenedor | P | 5, 6 |
| T-17 | I | Clonación de voz usada contra terceros | Aviso de consentimiento, todo local, política ética documentada | Mantenedor | P | 6 |
| T-18 | S | Confundir una copia manipulada con la oficial | Verificación de etiqueta firmada y `verify-release`; sin binarios | Mantenedor | P | 10 |
| T-19 | E | Captura de pantalla/teclado abusiva | No se instalan *hooks* globales de teclado/ratón; la captura usa permisos del navegador/SO con consentimiento | Mantenedor | M | 7 |
| T-21 | T/D | FCPXML con entidades XML (bomba de expansión, XXE) | `defusedxml`, tope de tamaño, fuzzing | Mantenedor | M | 8 |
| T-22 | I | Un agente MCP lee o escribe archivos arbitrarios | Sin herramientas con rutas; solo comandos del timeline sobre el proyecto abierto | Mantenedor | M | 8 |
| T-20 | A | Riesgo aceptado: un proceso con los mismos privilegios del usuario puede leer proyectos sin API | No es amenaza evitable por la aplicación; se documenta | Mantenedor | A | — |

## 4. Revisión

| Fecha | Fase | Cambios |
|-------|:----:|---------|
| Fase 0 | 0 | Versión inicial: 20 amenazas, 3 mitigadas por proceso/CI |
| Fases 2-9 | 9 | T-01…T-02, T-04…T-06, T-09, T-12…T-15, T-19 pasan a mitigadas con prueba; se añaden T-21 y T-22; T-03 queda parcial (sin límites de CPU/memoria en ffmpeg); T-16/T-17/T-18 siguen pendientes |
