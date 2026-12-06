# Autorrevisión de seguridad (2026-12-05)

Hecha por el asistente, **no sustituye** la revisión humana. Alcance: servidor local, lanzador, entradas no confiables.

## Comprobado
- Servidor solo en `127.0.0.1`, puerto efímero; token de 32 bytes (`secrets.token_urlsafe`) comparado con `hmac.compare_digest`; sin CORS permisivo (Origin debe ser el propio servidor); cookie `HttpOnly` + `SameSite=Strict` solo para leer medios.
- Analizadores de entrada con fuzzing (Hypothesis): captions, EDL, FCPXML (con `defusedxml`), `.cube`, OTIO, llamadas de herramientas, registros de ffmpeg.
- Herramientas estáticas limpias: bandit, semgrep (p/python, p/security-audit), pip-audit, pnpm audit, gitleaks, ruff `S`.
- Política automatizada: sin red fuera de `server/` y `ai/artifacts.py`, sin binarios versionados, sin *hooks* globales de teclado.
- RTMP: probado de extremo a extremo **solo contra un receptor en 127.0.0.1** (`tests/ai/test_rtmp_loopback.py`); las URLs se redactan en los registros.
- Lanzador: clon limpio del repositorio con caché de uv vacía → `aidivid.sh doctor` sin fallos (único aviso: poco espacio en disco).
- Copiloto multi-paso (2026-12-05): lista cerrada de 13 herramientas con argumentos acotados; las que generan archivos (voz, locución, quitar fondo) son ofertas que no se ejecutan hasta confirmar; guarda de intención (la herramienta debe estar insinuada por la petición del usuario, no por los datos). Con Qwen3-4B: 11/11 inyecciones frenadas con la guarda (9/11 sin ella); ver `docs/ai-editing.md`. Superficie nueva (todas con token, locales, sin red): `/v1/ai/plans*`, `/v1/ai/transcript-*`, `/v1/ai/first-cut-proposals`.

## Observaciones (para la revisión humana)
1. `import_media`, `import_lut` y abrir/guardar proyecto aceptan **rutas absolutas arbitrarias** del equipo. Es inherente a un editor local protegido por token, pero cualquier proceso que obtenga el token puede leer/escribir donde el usuario pueda. Valorar una lista de carpetas permitidas.
2. El token vive en memoria y se entrega a la UI al arrancar; revisar que no llegue a registros ni a la URL (hoy: cabecera/cookie).
3. Sin pentest real del servidor ni del lanzador PowerShell, ni fuzzing de ffmpeg con medios malformados.
4. `aidivid.sh`/`.ps1` ejecutan `uv run --frozen`; la integridad depende de `uv.lock` (hashes) y de que uv sea el instalado por el usuario.
5. La suite de bandit emite avisos de comentarios `# nosec` mal formados (cosmético).
