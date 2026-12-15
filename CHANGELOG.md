# CHANGELOG.md

## [1.0.0] - 2026-12-10
### Implementado (Fases 1 a 7)
- Arquitectura SaaS empresarial multiempresa y multiproyecto `SEYSES Labor Compliance 360`.
- Migraciones SQL (SQLite local + PostgreSQL 16 producción) y `docker-compose.yml` con PostgreSQL, MinIO y Redis.
- Autenticación segura PBKDF2-SHA256, MFA TOTP para perfiles privilegiados, RBAC de 6 roles y aislamiento estricto multiempresa.
- Matriz exacta de los 17 requisitos documentarios (`REQ-01`..`REQ-17`), catálogo PLAME (`R1`..`R7`, `R15`, `R17`), reglas de aplicabilidad configurables y portal del contratista con carga versionada inmutable.
- Matriz interna de validaciones laborales importable desde Excel.
- Motor determinístico `Decimal` de auditoría de nómina (papel de trabajo de 19 columnas), validador especializado de Liquidaciones (`REQ-15`) y motor de 19 cruces automáticos.
- Módulo de hallazgos/observaciones (28 campos, 16 tipos), matriz de criticidad (4 niveles), contingencias económicas deduplicadas (`obligation_uid`), subsanaciones con reevaluación y acreditación laboral.
- Dashboards Ejecutivo (Statkraft), Operativo (SEYSES) y Contratista + Matriz Consolidada 17×N con semáforos y drill-down.
- Generador real de reportes exportables en `.xlsx` (openpyxl) y `.pdf` con fotografía histórica inmutable.
- Extractor documental/OCR local con detección de duplicados SHA-256.
- Datos semilla completos Enero/Febrero 2027 (Statkraft Perú, 2 proyectos, 3 contratistas, 1 subcontratista, 75 trabajadores, 4 casos DEMO obligatorios y 12 casos secundarios) + suite automatizada de pruebas.
