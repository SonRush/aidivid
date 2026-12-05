# Formato de proyecto v1 y política de migraciones

Un proyecto es una **carpeta**, legible y comparable con `git diff`:

```
MiProyecto/
  project.json     # metadatos, ajustes, registro de medios  (esquema: src/aidivid/core/project.schema.json)
  project.otio     # línea de tiempo (OpenTimelineIO)
  journal/         # diario de comandos para recuperación (NF-05)
  cache/           # miniaturas, proxies, formas de onda (se puede borrar; ignorado por git)
```

Los medios se **referencian** (ruta + huella `sha256`), no se copian. Si una huella no coincide, la app avisa de que el medio cambió o se movió y ofrece relocalizarlo.

## Reglas
1. `schema_version` es un entero. Un cambio compatible hacia atrás (campo opcional nuevo) no sube la versión; cualquier otro la sube.
2. **Cada versión nueva trae una función de migración `vN → vN+1`** y una prueba con un proyecto de ejemplo de la versión anterior (guardado en `tests/fixtures/projects/`). Sin migración probada, no se fusiona el cambio de esquema.
3. Antes de migrar se guarda una copia `project.json.bak-vN`. Una migración nunca descarta datos desconocidos sin avisar.
4. Una versión **más nueva** que la soportada se abre en solo lectura con un mensaje claro, nunca se corrompe.
5. El esquema usa `additionalProperties: false`: un campo no declarado es un error de validación, no se ignora en silencio.
6. Toda lectura valida primero contra el esquema; la ruta de `timeline_file` es fija (`project.otio`) para impedir escapes de directorio.
