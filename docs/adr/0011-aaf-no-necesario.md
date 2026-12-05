# ADR-0011 — AAF (F-26): no necesario para la versión 0.1

- **Estado:** propuesta (decide la persona responsable)
- **Fecha:** 2026-12-05

## Contexto
AAF sirve para pasar proyectos a Pro Tools/Avid. El objetivo del proyecto es un editor local con IA, abierto y auditable; el intercambio ya cubre EDL CMX3600, FCPXML 1.10 y OTIO (que a su vez tiene adaptadores).

## Evaluación
`pyaaf2` (MIT) está poco mantenida; AAF es un formato binario complejo cuyo analizador sería superficie de ataque nueva, y no tenemos pruebas de apertura en Avid/Pro Tools. Ningún requisito «debe» depende de AAF.

## Decisión propuesta
No implementar AAF en 0.1. Reabrir solo si aparece una necesidad real (flujo con Avid/Pro Tools) y una biblioteca auditada o el adaptador de OTIO. F-26 pasa a «aplazada».
