<!--
SPDX-FileCopyrightText: 2026 AIDivid contributors
SPDX-License-Identifier: Apache-2.0
-->
# Seguridad y privacidad

AIDivid no tiene cuentas, licencias ni telemetría. El servidor solo escucha en `127.0.0.1`; exige un token efímero, comprueba `Host` y `Origin` y no habilita CORS. Los medios se sirven por identificador, nunca por ruta. ffmpeg se invoca con listas de argumentos (sin shell) y `-protocol_whitelist file`.

El código fuera de `server/` no puede importar bibliotecas de red (lo verifica una prueba de política), con una única excepción documentada: el gestor de artefactos, que descarga **solo con confirmación explícita**, por https, y verifica tamaño y SHA-256. El modelo de amenazas completo está en [threat-model.md](../threat-model.md).
