# ADR-0007 — Servidor local, token y sesión de navegador

- **Estado:** aceptada
- **Fecha:** 2026-12-05

## Contexto
La UI es una web local (D-4, sin Electron). Un servidor en `127.0.0.1` es una superficie de ataque real: otras páginas del navegador o procesos locales podrían intentar hablarle (amenazas T-01…T-04, R-6). Además `<video>` e `<img>` no pueden enviar cabeceras `Authorization`.

## Decisión
1. **Escucha solo en `127.0.0.1`**, puerto libre elegido por el sistema; el socket se abre en `bind_local_socket` y se pasa a uvicorn.
2. **Token efímero de 256 bits** generado en cada arranque, en memoria; nunca en disco ni en el registro. Se entrega a la UI en el **fragmento de la URL** (`#token=…`), que el navegador no envía al servidor; la UI lo guarda solo en memoria y lo borra de la barra de direcciones.
3. **Host y Origin estrictos en todas las rutas:** `Host` debe ser `127.0.0.1`, `localhost` o `[::1]`; si hay `Origin`, debe ser exactamente `http://<Host>`. No hay CORS.
4. **Auth por `Authorization: Bearer`** para toda ruta salvo `/health`. Para que `<video>`/`<img>` funcionen, `POST /v1/session` establece una cookie `HttpOnly; SameSite=Strict` **derivada** del token (HMAC), válida **solo** para las lecturas de medios (miniatura y flujo); nunca para operaciones que cambian estado.
5. **Cabeceras:** CSP restrictiva, `nosniff`, `no-referrer`, `no-store`; sin `/docs` ni `/openapi.json` públicos.
6. **Medios por identificador**, nunca por ruta recibida: el servidor solo sirve archivos registrados en el proyecto. Rutas de importación absolutas, existentes y regulares; `ffprobe`/`ffmpeg` con `-protocol_whitelist file`, argumentos fijos, sin shell y con tiempo máximo.
7. **UI:** `aidivid run` sirve `apps/ui/dist` si existe. Compilarla requiere Node/pnpm (solo para desarrollar); las versiones publicadas incluirán la UI ya compilada como artefacto de la release (Fase 10), sin versionar `dist/` en git.

## Consecuencias
- Las pruebas de seguridad (`tests/security`) verifican token, Host, Origin, cookie y cabeceras; la integración comprueba que la app coincide con `contracts/openapi.yaml`.
- Riesgo residual: otro proceso local del mismo usuario puede leer la salida del terminal con el token; el modelo de amenazas lo acepta (mismo usuario = mismo nivel de confianza).
- FastAPI incluye una API opcional de OpenTelemetry (`opentelemetry-api`, solo interfaz, sin SDK ni exportadores): no emite nada. La prueba de modo sin red lo respalda.
