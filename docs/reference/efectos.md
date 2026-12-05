<!--
SPDX-FileCopyrightText: 2026 AIDivid contributors
SPDX-License-Identifier: Apache-2.0
-->
# Efectos de clip

| tipo | parámetros (rango) | animable |
|---|---|:--:|
| `brightness_contrast` | `brightness` (-1…1), `contrast` (0…4) | sí |
| `saturation` | `amount` (0…3) | sí |
| `blur` | `sigma` (0…50) | no |
| `fade_in` / `fade_out` | `frames` (1…600) | no |
| `lut` | `file` (nombre de un `.cube` importado con `POST /v1/luts`) | no |
| `reframe` | `center_x` (0…1), `aspect_w`, `aspect_h` (1…32) | `center_x` |

Un parámetro animable acepta `{"keyframes": [{"frame": 0, "value": 0, "easing": [x1, y1, x2, y2]?}, …]}`; `easing` es una curva Bézier cúbica (estilo CSS) del tramo que **sale** de ese fotograma clave. La exportación admite `loudness_lufs` (-70…-5) para normalizar la sonoridad en dos pasadas.
