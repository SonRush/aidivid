<!--
SPDX-FileCopyrightText: 2026 AIDivid contributors
SPDX-License-Identifier: Apache-2.0
-->
# Quitar silencios de un clip

1. Selecciona el clip en la línea de tiempo.
2. En **Herramientas** pulsa **Proponer quitar silencios del clip**. No se cambia nada todavía: aparece una *propuesta* con los fotogramas que ahorra.
3. Pulsa **Aplicar (un solo Deshacer)**. Todos los cortes se aplican como **una sola transacción**: un Ctrl+Z los revierte.
4. Si cambias el proyecto antes de aplicar, la propuesta caduca (409) y hay que pedirla de nuevo.

Por API: `POST /v1/ai/silence-proposals` con `{"clip_id": "…", "threshold_db": -35, "min_silence_s": 0.5, "keep_s": 0.15}`, luego `POST /v1/ai/proposals/{id}/apply`. Las muletillas (`/v1/ai/filler-proposals`) necesitan un modelo de transcripción instalado.
