# ADR-0005 — Licencia Apache-2.0 y FFmpeg externo

- **Estado:** aceptada
- **Fecha:** 2026-12-05

## Decisión

- Código bajo **Apache-2.0** (permisiva, con concesión de patentes y atribución). Texto del Código de Conducta bajo CC BY 4.0.
- Cumplimiento con la especificación **REUSE** (`REUSE.toml`, `LICENSES/`).
- **FFmpeg** se usa como **ejecutable externo**, build **LGPL** preferente, obtenido de su fuente oficial mediante el manifiesto (versión, licencia, SHA-256) y con descarga solo bajo confirmación. Nunca se redistribuye dentro del repositorio.

## Alternativas

GPL-3.0-or-later: obligaría a derivadas abiertas pero limita a quienes quieran integrar el código. Se revisará si se incorpora código GPL.

## Consecuencias

Toda dependencia con licencia incompatible con Apache-2.0 se rechaza o se mantiene como proceso externo. Verificación: `reuse lint` y auditoría de licencias en CI (`NF-17`).
