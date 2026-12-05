# Procedencia del material heredado

Política completa: [PLAN.md §1.1](PLAN.md) y [ADR-0001](docs/adr/0001-procedencia-y-reutilizacion.md).

## Declaración del titular (D-8)

El producto de referencia **Aicrag Pro Studio** es una aplicación genérica **generada con IA** por quien publica este proyecto. No existe repositorio fuente original ni terceros con derechos identificables sobre ella. Quien publica AIDivid reutiliza el material bajo la licencia Apache-2.0 del proyecto.

Salvedades registradas:

- La protección de autor de obra generada con IA puede ser limitada según la jurisdicción.
- La IA pudo reproducir fragmentos de terceros: todo material heredado debe pasar un escáner de licencias (ScanCode o equivalente) **antes** de incorporarse.
- Los componentes de terceros empaquetados en el producto (FFmpeg, Electron/Chromium, yt-dlp, PyTorch, modelos de IA, etc.) **no se copian del paquete**: se obtienen de su fuente oficial con su propia licencia, mediante el manifiesto de artefactos.

## Paquetes de origen (huellas SHA-256)

El material se analizó a partir de los binarios distribuidos de la versión 1.0.1:

| Artefacto | SHA-256 |
|---|---|
| `Aicrag-Pro-Studio-Instalador-1.0.1.exe` (envoltorio NSIS) | `fb6313171b933d88e37bda2e751e032321ac4c08138881411fa7fae1fd353edc` |
| `Aicrag-Pro-Studio-Setup.exe` (instalador interno) | `39e35f4274551edc31d08788ce3d827d5984bbb8b17583d8c7adda7e93166453` |
| `app.asar` del programa | `2badcea69291f2b15ac6365a437bb8e0d13c940a116e1c2afca17390d5e8d17a` |
| `violetcut-backend.exe` (motor) | `068818fce30762e5ddb898eb97b69902e076d7f5a199e141466312fef013a668` |

## Registro de piezas incorporadas

Una fila por pieza. Sin fila, no se incorpora.

| Pieza en este repo | Origen (artefacto y ruta interna) | Base de derechos | Cambios aplicados | Escáner de licencias | PR |
|---|---|---|---|---|---|
| *(ninguna todavía)* | | | | | |

## Qué no se incorpora nunca

Licencias, HWID, marca de agua, pagos, telemetría, auto-actualización, exportación de cookies, URLs y claves de servidores, recursos con copyright de terceros (música, fuentes, marcas) y bytecode compilado.
