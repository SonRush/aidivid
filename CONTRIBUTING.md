# Cómo contribuir

Gracias por ayudar. Este proyecto prioriza la **transparencia** y la **verificabilidad**: un cambio sin prueba, sin requisito o sin procedencia clara no se acepta.

## Antes de empezar

1. Busca o abre un *issue* que describa el requisito (`F-xx` o `NF-xx` en [docs/requirements.md](docs/requirements.md)).
2. Si el cambio afecta a una interfaz pública o a una decisión de arquitectura, escribe primero un ADR en `docs/adr/`.
3. Lee [docs/process.md](docs/process.md) (Definición de Listo y de Hecho).

## Flujo

- Rama desde `main`, un cambio = una intención, PR de menos de ~400 líneas netas (salvo generados).
- **Conventional Commits**: `feat(core): …`, `fix(media): …`, `docs: …`. Enlaza el requisito: `Refs: F-03`.
- **DCO**: firma cada commit con `git commit -s` (`Signed-off-by:`). No hay CLA.
- Se recomiendan commits firmados criptográficamente (SSH/GPG).
- Prueba primero para el dominio (`aidivid.core`): escribe la prueba que falla y luego el código.
- Sin dependencias nuevas sin justificarlas en el PR (licencia, mantenimiento, tamaño) y actualizar `uv.lock`.

## Puertas locales (las mismas que ejecuta la CI)

```powershell
uv sync --frozen
uv run ruff check . ; uv run ruff format --check .
uv run mypy
uv run lint-imports
uv run pytest
uvx reuse lint
```

## Reglas de oro

- **Cero telemetría, cero cuentas, cero red por defecto.** Los tests de `tests/policy/` lo hacen cumplir.
- **Todo artefacto externo** (FFmpeg, modelos, herramientas) va en el manifiesto con URL fija, versión, licencia y SHA-256. Nada se descarga sin confirmación del usuario.
- **Material heredado o de terceros** se declara en [PROVENANCE.md](PROVENANCE.md) con su base de derechos.
- **Código generado con IA**: se revisa igual que cualquier otro; la IA no aprueba sus propios PR. Indícalo en la descripción del PR.

## Seguridad

No abras *issues* públicos para vulnerabilidades. Sigue [SECURITY.md](SECURITY.md).

## Conducta

Se aplica el [Código de Conducta](CODE_OF_CONDUCT.md).
