# ADR-0012 — Modelo de lenguaje local mediante Ollama en loopback

- **Estado:** aceptada
- **Fecha:** 2026-12-05

## Contexto
El copiloto (ADR-0009) necesita un LLM. `llama-cpp-python` exige compilar en Windows; Ollama ya es un servidor local habitual y acepta GGUF.

## Decisión
`ai/ollama.py` implementa el protocolo `LLM` hablando HTTP solo con `127.0.0.1`/`localhost`/`::1` (rechaza cualquier otro host en el constructor). Se añade a la lista de red permitida de la prueba de política (`ai/ollama.py`). Es opcional: `aidivid run --ollama-model NOMBRE [--ollama-port N]`; sin la opción no hay LLM (503 en el copiloto). Nunca descarga modelos ni arranca Ollama.

## Consecuencias
- El texto del usuario no sale del equipo; la salida del modelo sigue pasando por la lista cerrada de herramientas y por revisión humana (ADR-0009).
- Aviso: si Ollama se configura con `OLLAMA_HOST=0.0.0.0` queda expuesto a la red local: usa una instancia ligada a `127.0.0.1` y un puerto libre.
