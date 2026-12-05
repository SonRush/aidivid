# Registro de riesgos (vivo)

Prob./Impacto: B = bajo · M = medio · A = alto. Se revisa en cada cierre de fase.

| ID | Riesgo | Prob. | Imp. | Mitigación | Fase | Estado |
|----|--------|:-----:|:----:|------------|:----:|:------:|
| R-1 | Sincronía A/V del preview en navegador | M | A | *Spike* en Fase 1; plan B de proxies por segmentos | 1, 3 | abierto |
| R-2 | Alcance enorme | A | A | MoSCoW, módulos opcionales, *Won't (v1)* | todas | abierto |
| R-3 | Licencias de FFmpeg/modelos incompatibles | M | A | Auditoría en Fase 1; FFmpeg externo; manifiesto con licencias | 1 | abierto |
| R-4 | Sin GPU → IA lenta | A | M | Degradar a CPU, modelos pequeños, `doctor` honesto (spike: Whisper base int8 en CPU = 14,7× tiempo real, ADR-0006) | 5, 6 | mitigado en parte |
| R-5 | Lanzador frágil en Windows sin `.exe` | M | A | *Spike* + prueba en máquina limpia | 1, 2 | abierto |
| R-6 | Superficie de ataque de la API local | M | A | Token, Host/Origin, fuzzing, modelo de amenazas | 2, 9 | abierto |
| R-7 | Medios maliciosos (parsers) | M | A | Proceso aislado, límites, fuzzing | 3 | abierto |
| R-8 | Código generado por IA sin entenderse | A | A | Pruebas primero, PR pequeños, revisión humana, ADRs, trazabilidad | todas | abierto |
| R-9 | Uso indebido de voz clonada | M | A | Consentimiento, local, política ética | 6 | abierto |
| R-10 | Dependencia comprometida | B | A | Lockfiles, Dependabot, SBOM, acciones fijadas por SHA | 0+ | mitigado en Fase 0 |
| R-11 | Un solo mantenedor | A | M | Documentación, ADRs, procesos escritos | todas | abierto |
| R-12 | Material sin base de derechos o de terceros copiado | M | A | ADR-0001, `PROVENANCE.md`, `reuse lint`, escáner de licencias | todas | mitigado en Fase 0 |
| R-13 | `uv` o Python 3.12 ausentes en la máquina del usuario | M | M | `doctor` y lanzador explican cómo resolverlo; descarga solo bajo confirmación | 0, 2 | abierto |
| R-14 | Las compilaciones LGPL de FFmpeg no traen `libx264`: la exportación H.264 por software podría no estar disponible | M | M | Detectar codificadores en `doctor`; usar NVENC/AMF/QSV/MF, VP9/AV1 o el FFmpeg del usuario; verificar el artefacto antes de aprobarlo (ADR-0006) | 1, 5 | abierto |
