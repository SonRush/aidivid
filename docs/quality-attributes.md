# Atributos de calidad medibles (ISO/IEC 25010)

Complementa los requisitos `NF-*` de [requirements.md](requirements.md) con **cómo se mide cada uno**. Las cifras de rendimiento se miden en el hardware de referencia de [platforms.md](platforms.md) y se publican en cada versión; un objetivo no cumplido se registra en `docs/risks.md`, no se oculta.

| Atributo | ID | Objetivo | Método de medida | Cuándo |
|---|---|---|---|---|
| Rendimiento | NF-06 | Abrir proyecto de 500 clips < 2 s | Proyecto sintético; mediana de 10 aperturas en frío | Fase 3 |
| Rendimiento | NF-07 | Acción de edición visible < 100 ms | Medición en el cliente (percentil 95 de 100 acciones) | Fase 3 |
| Rendimiento | NF-08 | Exportación 1080p30 H.264 ≥ 1× tiempo real | Medio sintético de 60 s; razón duración/tiempo | Fase 3 |
| Rendimiento | NF-09 | Memoria < 2 GB en 4K con proxies | Pico de memoria residente en el guion de prueba | Fase 3 |
| Fiabilidad | NF-05 | Pérdida máx. 30 s tras caída | Prueba que mata el proceso a mitad de edición | Fase 3 |
| Usabilidad | NF-10 | Primer vídeo en < 15 min | Prueba con una persona nueva, cronometrada | Fase 9 |
| Accesibilidad | NF-11 | WCAG 2.2 AA, 0 graves en `axe` | `axe-core` en Playwright + revisión manual de teclado | Fases 3, 9 |
| Mantenibilidad | NF-13 | Cobertura `core` ≥ 85 %, resto ≥ 75 %; mutación `core` ≥ 70 % | `pytest-cov` y `mutmut` | Fase 3 |
| Arranque | — | `git clone` → `./aidivid run` < 5 min sin cuentas | Cronometrado en un Windows limpio | Fase 2 |
| Seguridad | NF-01 | 0 peticiones sin token/Host/Origin válidos aceptadas | Pruebas de seguridad + *fuzzing* de cabeceras | Fase 2 |
| Seguridad | NF-03 | 0 CVE alta/crítica sin excepción | `pip-audit`, `pnpm audit` en CI | continuo |

## Reglas
- Un objetivo de rendimiento es un **presupuesto**: la prueba de referencia falla el CI si se supera en más de un 20 % (cuando haya *benchmarks*, Fase 3).
- Los umbrales de calidad de IA (WER, IoU, Recall@k) se fijan al elegir cada modelo y se guardan junto al conjunto de prueba, con su versión.
