# Cómo se publica una versión

Una versión es **código fuente + SBOM + sumas SHA-256**. No hay instalador ni `.exe`.

## Lista de comprobación (la hace una persona)

1. CI en verde en `main` y `docs/risks.md` / `BITACORA.md` revisados.
2. Subir `version` en `pyproject.toml` y mover `[Sin publicar]` del `CHANGELOG.md` a la versión.
3. Crear la etiqueta anotada **y firmada** con tu clave: `git tag -s vX.Y.Z -m "AIDivid X.Y.Z"` y `git push origin vX.Y.Z`.
4. El flujo `.github/workflows/release.yml` comprueba que etiqueta y versión coinciden, pasa las pruebas y adjunta `aidivid-vX.Y.Z.tar.gz`, `sbom.cdx.json` y `SHA256SUMS`.

La clave de firma, la etiqueta y la publicación son decisiones tuyas: el repositorio no las automatiza ni las ha hecho.

## Verificar una descarga

```powershell
git verify-tag vX.Y.Z
Get-FileHash aidivid-vX.Y.Z.tar.gz -Algorithm SHA256   # compara con SHA256SUMS
```

El archivo del código fuente se puede regenerar y comparar: `git archive --prefix=aidivid-vX.Y.Z/ vX.Y.Z | gzip -n`.
