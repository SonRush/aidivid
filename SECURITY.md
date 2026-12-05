# Política de seguridad

## Versiones con soporte

Mientras el proyecto esté en versión `0.x`, solo la última etiqueta publicada recibe correcciones de seguridad.

## Cómo informar de una vulnerabilidad

**No abras un issue público.** Usa el aviso privado de GitHub: pestaña *Security* → *Report a vulnerability* del repositorio. Incluye:

- Versión o commit afectado y sistema operativo.
- Pasos para reproducirlo y el impacto esperado.
- Si procede, una prueba de concepto mínima.

Objetivo de respuesta: acuse de recibo en 7 días y plan de corrección o mitigación en 30 días. Se publicará un aviso con crédito (si lo deseas) una vez corregido.

## Alcance

Dentro de alcance: el código del repositorio, el lanzador, la API local, el manejo de archivos de medios y proyectos, el gestor de artefactos externos y el servidor MCP.

Fuera de alcance: vulnerabilidades en FFmpeg, modelos de IA o dependencias de terceros (infórmalas a sus mantenedores; avísanos si nos afecta).

## Garantías de diseño

El [modelo de amenazas](docs/threat-model.md) describe las mitigaciones. Resumen: servidor solo en `127.0.0.1` con token por arranque, validación de `Host`/`Origin`, sin telemetría, sin auto-actualización, artefactos externos con SHA-256 fijo y red saliente desactivada por defecto.
