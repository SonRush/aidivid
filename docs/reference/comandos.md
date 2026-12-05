<!--
SPDX-FileCopyrightText: 2026 AIDivid contributors
SPDX-License-Identifier: Apache-2.0
-->
# Comandos del timeline

Cada edición es un comando `{"op": "...", "args": {...}}` (`POST /v1/commands`; varios en `POST /v1/transactions` = un solo Deshacer). Tiempos en **fotogramas enteros**.

| op | args |
|---|---|
| `add_track` | `id`, `kind` (video\|audio) |
| `insert_clip` | `id`, `track_id`, `media_id`, `start`, `source_in`, `duration` |
| `split_clip` | `clip_id`, `at`, `new_id` |
| `move_clip` | `clip_id`, `start`, `track_id`? |
| `trim_clip` | `clip_id`, `edge`, `delta` |
| `slip_clip` | `clip_id`, `delta` |
| `roll_edit` | `clip_id`, `delta` |
| `delete_clip` | `clip_id`, `ripple`? |
| `duplicate_clip` | `clip_id`, `new_id`… |
| `add_marker` | `id`, `frame`, `label`? |
| `set_clip_effects` | `clip_id`, `effects` (hasta 20; ver [efectos](efectos.md)) |
| `set_clip_gain` | `clip_id`, `gain_db` (-60…24) |
| `set_track_audio` | `track_id`, `volume_db`?, `muted`?, `duck_under`? |
| `add_caption` | `id`, `text`, `start`, `duration`, `style`? (subtitle\|title\|lower_third) |
| `remove_caption` | `caption_id` |
| `import_captions` | `text` (SRT/VTT), `prefix` |
