<!--
SPDX-FileCopyrightText: 2026 AIDivid contributors
SPDX-License-Identifier: Apache-2.0
-->
# Usar AIDivid desde un agente (MCP)

```powershell
./aidivid.ps1 mcp --project D:\proyectos\mi-proyecto
```

Habla MCP por **stdio**. Añade ese comando a la configuración de tu cliente MCP **a mano** (AIDivid nunca escribe configuraciones de otras aplicaciones). Herramientas: `get_timeline`, `list_media`, `undo`, `redo`, `save_project`, `add_track`, `insert_clip`, `split_clip`, `move_clip`, `delete_clip`, `add_marker`, `add_caption`, `set_clip_gain`.

No hay herramientas para exportar ni para leer/escribir rutas arbitrarias. Cada llamada se valida con tipos estrictos y es deshacible.
