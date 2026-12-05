<!--
SPDX-FileCopyrightText: 2026 AIDivid contributors
SPDX-License-Identifier: Apache-2.0
-->
# ADR-0009 — IA local, gestor de artefactos y propuestas revisables

- **Estado:** aceptada
- **Fecha:** 2026-12-05

## Contexto
Las funciones de IA (transcripción, quitar silencios, auto-edición, copiloto) necesitan modelos grandes y, a veces, una descarga. El producto debe seguir funcionando sin ellos y sin red (C-04), y la IA nunca debe modificar el proyecto por su cuenta.

## Decisión
1. **Proveedores opcionales.** `ai/providers.py` define `Transcriber` y `LLM` (protocolos). El adaptador real (`ai/whisper.py`, faster-whisper) vive en el extra opcional `ai` y solo usa modelos ya descargados (`local_files_only=True`). Sin proveedor, la API responde **503** y `GET /v1/ai/status` lo indica.
2. **Descargas solo con confirmación.** `ai/artifacts.py` es el **único** módulo fuera de `server/` con permiso de red (lista blanca en `tests/policy`). Exige `confirmed=True`, URL `https` (o bucle local en pruebas), tamaño y SHA-256 del manifiesto, escritura a `.part` y renombrado, y rechaza redirecciones a otro esquema. Ninguna ruta de la API lo invoca todavía: la descarga desde la UI queda como `[AUTORIZACIÓN]`/pendiente.
3. **Propuesta → revisión → aplicación.** Toda salida de IA es una `Proposal`: una lista de comandos del timeline validada sobre una copia, con la huella del estado base. `POST …/apply` la ejecuta como **una sola transacción** (un Ctrl+Z) y la rechaza (409) si el proyecto cambió.
4. **Copiloto acotado.** Lista cerrada de herramientas con tipos estrictos; el texto de los medios va escapado dentro de `<datos>`; los identificadores los asigna el sistema; máximo 50 llamadas; el resultado es una propuesta, nunca una ejecución.
5. **Capas.** `ai` no importa `media` (mismo nivel): las herramientas externas se inyectan (`detect_silences(ffmpeg, …)`).

## Consecuencias
- La CI no necesita modelos ni red; la evaluación de calidad con modelos reales (WER en un conjunto de prueba) queda como trabajo pendiente y opcional.
- Añadir un proveedor nuevo no toca el núcleo ni la API de propuestas.
