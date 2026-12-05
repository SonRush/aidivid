# Hardware de referencia y matriz de plataformas

## Hardware de referencia (D-6)
Las mediciones de rendimiento se toman en la máquina del mantenedor:

| Componente | Valor |
|---|---|
| SO | Windows 11 Enterprise x64 |
| CPU | AMD Ryzen 7 5800X (8 núcleos / 16 hilos) |
| RAM | 80 GB |
| GPU | NVIDIA GeForce RTX 3060 Ti, 8 GB |

Es una máquina de gama media-alta: el rendimiento en equipos modestos se publicará aparte (con CPU sola) para no engañar. `aidivid doctor` informa de lo disponible en cada equipo.

## Matriz de plataformas

| Plataforma | 1.0 | CI | Notas |
|---|:---:|:---:|---|
| Windows 10/11 x64 | Soportada | `windows-latest` | Primera prioridad (D-3) |
| Linux x64 | 1.1 | `ubuntu-latest` | La CI ya la ejecuta; sin garantía hasta 1.1 |
| macOS | Sin comprometer | — | Solo con mantenedor voluntario |
| Windows/Linux ARM | No | — | Sin hardware de prueba |

## Requisitos previos del usuario
Git, [uv](https://docs.astral.sh/uv/) y Python ≥ 3.12 (uv puede obtenerlo solo con `AIDIVID_ALLOW_PYTHON_DOWNLOAD=1`). FFmpeg: el del PATH, `AIDIVID_FFMPEG`/`AIDIVID_FFPROBE`, o la compilación LGPL del [manifiesto](../tools/manifest.toml) con descarga opt-in verificada por SHA-256.
