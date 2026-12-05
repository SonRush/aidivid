# Proceso de ingeniería

## Definición de Listo (DoR)

Un trabajo puede empezar cuando:

- [ ] Está ligado a un requisito (`F-xx`, `NF-xx`, `C-xx`) con criterio de aceptación.
- [ ] Hay caso de prueba planificado (fila en `docs/traceability.csv`).
- [ ] Si cambia una interfaz pública o una decisión de arquitectura: ADR propuesto y esquema OpenAPI/JSON Schema actualizado **antes** del código.
- [ ] Si usa material heredado o de terceros: base de derechos clara (`PROVENANCE.md`).

## Definición de Hecho (DoD)

- [ ] CI verde (todas las puertas de PLAN.md §7 que apliquen a la fase).
- [ ] Pruebas nuevas; cobertura sin bajar.
- [ ] Revisión humana distinta del autor (la IA no cuenta como revisor).
- [ ] `CHANGELOG.md` y documentación actualizados.
- [ ] `traceability.csv` al día.
- [ ] Sin `TODO` sin issue; sin secretos; sin dependencias no justificadas.
- [ ] Commit(s) en Conventional Commits con `Signed-off-by` (DCO).

## Ramas y versiones

- `main` protegida; historial lineal (*squash* o *rebase*); ramas `tipo/descripcion-corta`.
- SemVer. Etiquetas anotadas y **firmadas** (`git tag -s`).
- Sin auto-actualización: actualizar es `git pull` + verificar la etiqueta.

## Lista de comprobación de revisión

1. ¿Cumple el requisito y su criterio de aceptación?
2. Seguridad: ¿nuevas entradas no confiables? ¿rutas, comandos, deserialización, red?
3. Red/telemetría: ¿añade alguna conexión saliente? (debe ser opt-in y estar en la allowlist).
4. Dependencias: licencia, mantenimiento, alternativa en la biblioteca estándar.
5. Capas respetadas (`import-linter`), tipado estricto, errores manejados.
6. Accesibilidad e i18n si toca la interfaz.
7. Procedencia: material heredado declarado.

## Cierre de fase

Demo desde un clon limpio, revisión de los criterios de salida, retrospectiva breve, actualización de `docs/risks.md` y `docs/threat-model.md`.
