# Arquitectura (modelo C4)

Los diagramas son Mermaid para que se versionen y revisen como código. Las decisiones están en [docs/adr](adr/).

## Nivel 1 — Contexto

```mermaid
C4Context
  title AIDivid - contexto
  Person(user, "Persona editora", "Edita vídeo en su propio equipo")
  System(aidivid, "AIDivid", "Editor de vídeo con IA local; sin cuentas ni telemetría")
  System_Ext(ffmpeg, "FFmpeg / ffprobe", "Proceso externo para sondeo y render")
  System_Ext(models, "Modelos de IA locales", "Opcionales; descarga opt-in con SHA-256")
  System_Ext(agent, "Agente MCP local", "Opcional; controla AIDivid con comandos validados")
  Rel(user, aidivid, "Usa desde el navegador en 127.0.0.1")
  Rel(aidivid, ffmpeg, "Lanza con argumentos fijos, sin shell")
  Rel(aidivid, models, "Carga desde disco")
  Rel(agent, aidivid, "Herramientas MCP (Fase 8)")
```

Frontera de confianza: todo lo que el usuario importa (medios, proyectos, subtítulos) es **hostil por defecto** (ver [threat-model.md](threat-model.md)).

## Nivel 2 — Contenedores

```mermaid
flowchart LR
  subgraph PC["Equipo de la persona usuaria (127.0.0.1)"]
    UI["UI web<br/>TypeScript / React"]
    API["Servidor local<br/>FastAPI + token efímero"]
    CORE["Núcleo de edición<br/>Python puro"]
    RENDER["Planificador de render"]
    FF["ffmpeg / ffprobe<br/>proceso externo"]
    DISK[("Carpeta de proyecto<br/>project.json + project.otio")]
  end
  UI -- "HTTP + Bearer (OpenAPI)" --> API
  API --> CORE
  CORE --> DISK
  API --> RENDER
  RENDER -- "argumentos fijos" --> FF
  API -- "ffprobe / miniaturas" --> FF
```

## Nivel 3 — Componentes del paquete `aidivid`

```mermaid
flowchart TB
  cli["cli"] --> doctor["doctor"]
  cli --> server["server"]
  cli --> mcp["mcp"]
  server --> render["render"]
  mcp --> render
  render --> media["media"]
  render --> audio["audio"]
  render --> color["color"]
  server --> ai["ai"]
  render --> interchange["interchange"]
  media --> core["core"]
  audio --> core
  color --> core
  ai --> core
  interchange --> core
```

La dirección de las flechas es la única permitida y la comprueba `import-linter` en CI ([ADR-0004](adr/0004-estructura-del-repositorio.md)). `core` es dominio puro: sin E/S ni red.

## Flujos clave
- **Mutación del timeline:** UI → `POST` → comando validado → `core` aplica y registra en el diario → respuesta. La IA y MCP solo *proponen* listas de comandos; se aplican tras revisión como una transacción deshacible.
- **Exportación:** `core` → plan de render determinista → `render` genera el filtergraph → `ffmpeg` como proceso hijo, con progreso y cancelación.
