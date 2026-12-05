<!--
SPDX-FileCopyrightText: 2026 AIDivid contributors
SPDX-License-Identifier: Apache-2.0
-->
# ADR-0010 — Intercambio de formatos, servidor MCP y control de calidad

- **Estado:** aceptada
- **Fecha:** 2026-12-05

## Decisión
1. **Formatos.** OTIO (completo, ya existente), **EDL CMX3600** (cortes `C`, no drop-frame; la pista viaja en un comentario `* AIDIVID TRACK`) y **FCPXML 1.10** (clips conectados a un hueco, carriles 1…n para vídeo y -1…-n para audio). AAF queda fuera: no hay biblioteca Apache/MIT mantenida y auditada (ver `BITACORA.md`).
2. **Importar = proponer.** Importar EDL/FCPXML no modifica el proyecto: produce una `Proposal` (ADR-0009) que el usuario revisa y aplica en una transacción. Los medios se enlazan por nombre de archivo o ruta; los que no existan hacen fallar la importación con un mensaje claro.
3. **XML seguro.** La lectura de FCPXML usa `defusedxml` (sin entidades/DTD), con tope de tamaño.
4. **MCP por stdio** (`aidivid mcp --project <carpeta>`): cada herramienta es un comando validado del timeline o una lectura; sin herramientas que escriban rutas arbitrarias, sin acceso a red y sin escribir configuraciones de otras aplicaciones. Los argumentos se validan con los mismos tipos estrictos que el copiloto y los identificadores con un patrón cerrado.
5. **Capas.** `mcp` pasa a estar por encima de `server` (reutiliza `ProjectService`): `cli → mcp → doctor | server → …`.
6. **QC** (`POST /v1/qc`): medios que faltan (error), fotogramas negros ≥ 0,5 s y audio saturado (avisos), calculados con `blackdetect`/`volumedetect` sobre el rango de cada clip.

## Consecuencias
- El MCP no puede exportar ni importar archivos: eso se hace desde la UI/API, con rutas elegidas por el usuario.
- Los tiempos de EDL usan base entera (fps fraccionarios se redondean); el drop-frame no se soporta.
