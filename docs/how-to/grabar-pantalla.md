<!--
SPDX-FileCopyrightText: 2026 AIDivid contributors
SPDX-License-Identifier: Apache-2.0
-->
# Grabar la pantalla (Windows)

`POST /v1/captures` con `{"fps": 30, "microphone": "Microphone (USB)"}` empieza a grabar el escritorio con ffmpeg (`gdigrab`) a un `.mkv` dentro de `captures/` del proyecto; `POST /v1/captures/{id}/stop` lo cierra y lo importa como medio. Solo hay una grabación a la vez.

Si el programa se cae durante la grabación, el `.mkv` queda legible; `aidivid.capture.screen.recover` lo re-empaqueta sin recodificar. AIDivid **no** instala *hooks* globales de teclado ni ratón.
