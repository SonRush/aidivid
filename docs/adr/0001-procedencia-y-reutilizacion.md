# ADR-0001 — Procedencia y reutilización de material heredado

- **Estado:** aceptada
- **Fecha:** 2026-12-05
- **Decisores:** titular del proyecto

## Contexto y problema

AIDivid se inspira en una aplicación previa (Aicrag Pro Studio), generada con IA por el titular del proyecto, que no tiene repositorio fuente y solo existe como paquetes distribuidos. Hay que decidir qué se puede reutilizar y cómo se demuestra su procedencia.

## Opciones consideradas

1. **Sala limpia estricta** (reescribir todo sin mirar el original): máxima seguridad legal, mucho esfuerzo y no hay terceros con derechos identificables.
2. **Reutilización libre sin registro**: rápido, pero imposible de auditar y arriesgado si la IA reprodujo código de terceros.
3. **Reutilización con base de derechos y registro** (elegida).

## Decisión

Se permite reutilizar código, recursos, esquemas, formatos y modelos de datos de Aicrag **si** (a) no son maliciosos ni contradicen `C-01…C-04`, (b) la base de derechos está declarada (obra propia generada con IA, sin terceros identificables), y (c) cada pieza se registra en `PROVENANCE.md` con el SHA-256 del paquete de origen y pasa un escáner de licencias.

Excluidos siempre: licencias, HWID, pagos, telemetría, auto-actualización, cookies, URLs/claves de servidores, recursos de terceros y bytecode compilado. Los componentes de terceros se obtienen de su fuente oficial.

## Consecuencias

- (+) Se aprovecha el diseño ya explorado; la procedencia queda trazable.
- (−) Requiere disciplina: sin fila en `PROVENANCE.md`, el PR no se acepta.
- Verificación: revisión en PR + `reuse lint` + escáner de licencias.
