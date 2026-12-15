# DATA_MODEL.md – Modelo de Datos Relacional

## Jerarquía Organizacional
`SEYSES -> clients -> projects -> service_contracts -> contractors (parent_contractor_id para subcontratistas) -> workers -> supervision_periods -> period_requirements (17) -> documents (versionados) / validation_evaluations / payroll_records / payroll_workpapers / liquidation_audits / cross_checks -> findings -> remediations -> reports`

## Entidades Clave y Restricciones
- **`requirement_catalog`**: Restringida a exactamente 17 registros (`REQ-01`..`REQ-17`, `seq_order` 1..17).
- **`period_requirements`**: 17 filas por cada periodo habilitado, registrando aplicabilidad, motivo y usuario aprobador de no aplicabilidad, periodicidad, fecha límite, documentos esperados vs presentados y estado documentario independiente.
- **`documents`**: Versionado incremental (`version_number`, `is_current_version`). Nunca elimina versiones previas. Almacena `sha256_hash` para detección de duplicados y metadatos de evidencia MARSH.
- **`payroll_workpapers`**: 19 columnas exigidas de auditoría de nómina con `calc_difference = recalculated - declared` y `pay_difference = recalculated - paid_accredited` (`NULL` si `PENDIENTE_ACREDITACION`).
- **`findings`**: 28 campos completos incluyendo `obligation_uid` para consolidación económica sin duplicación entre Boleta, PLAME y PDT 601, y `contingency_pending = contingency_confirmed - regularized_amount`.
- **`normative_parameters`**: Vigencia histórica (`valid_from`, `valid_to`), base normativa, fuente, versión y bandera `is_verified`.
- **`reports`**: Almacena `snapshot_json` con la fotografía inmutable al aprobarse.
- **`audit_logs`**: Secuencial con cadena hash (`prev_hash`, `entry_hash`) para detectar manipulaciones.
