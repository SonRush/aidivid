# Gobernanza

## Modelo

Proyecto de mantenedor principal (BDFL benevolente) con decisiones **por escrito**: toda decisión relevante se registra como ADR en `docs/adr/` con contexto, alternativas y consecuencias. Cualquier persona puede proponer un ADR mediante un PR.

## Roles

| Rol | Puede | Cómo se obtiene |
|---|---|---|
| Contribuidor | Abrir issues y PR | Cualquiera, aceptando DCO |
| Revisor | Aprobar PR | Contribuciones sostenidas y de calidad |
| Mantenedor | Fusionar, etiquetar versiones, gestionar seguridad | Invitación del mantenedor principal |

## Reglas

- Un PR requiere CI verde y al menos una revisión humana distinta del autor. La IA no cuenta como revisor.
- Las etiquetas de versión se **firman** y siguen SemVer.
- Los cambios en `SECURITY.md`, `GOVERNANCE.md`, licencias o políticas de red/telemetría requieren ADR.
- Conflictos: se resuelven por ADR; el mantenedor principal decide si no hay consenso.

## Continuidad

Todos los procesos están escritos (`docs/process.md`) para que otra persona pueda continuar el proyecto.
