<!--
SPDX-FileCopyrightText: 2026 AIDivid contributors
SPDX-License-Identifier: Apache-2.0
-->
# Intercambiar con otros editores

- **Exportar:** botones *Descargar EDL / FCPXML / OTIO* en **Herramientas** (`GET /v1/interchange/{edl|fcpxml|otio}`).
- **Importar:** `POST /v1/interchange/import` con `{"format": "edl" | "fcpxml", "text": "…"}`. Los medios se enlazan **por nombre de archivo**: impórtalos antes en el proyecto. El resultado es una propuesta revisable.
- **Límites:** la EDL solo lleva cortes (sin transiciones ni velocidad variable); el FCPXML exportado es un subconjunto sin efectos ni subtítulos; AAF no está soportado.
