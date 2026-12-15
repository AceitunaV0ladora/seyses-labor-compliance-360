# TRACEABILITY.md – Matriz de Trazabilidad Metodológica SEYSES

| Entregable Metodológico SEYSES | Módulo / Funcionalidad Implementada | Endpoint / Motor | Cumplimiento |
|---|---|---|---|
| 1. Matriz maestra de obligaciones laborales | `requirement_catalog` (17 reqs exactos) + `validation_criteria` + Importador Excel | `/api/validation-criteria`, `/api/validation-criteria/import-excel` | 100% |
| 2. Metodología y flujos de supervisión (Inicial, Mensual, Cierre) | `supervision_periods` + máquina de estados separada (Documentario / Validación / Hallazgo / Acreditación) | `/api/periods`, `/api/periods/{id}/submit`, `/api/periods/{id}/close` | 100% |
| 3. Procedimientos de validación de nóminas y beneficios sociales | Motor determinístico `Decimal` (`payroll_engine.py`), Papel de Trabajo 19 cols, Validador Liquidación REQ-15, 19 Cruces | `/api/payroll-audit/run`, `/api/cross-checks/run`, `/api/liquidations` | 100% |
| 4. Matriz de criticidad | 4 niveles configurables (`CRITICO`, `ALTO`, `MEDIO`, `BAJO`) + reglas en Normativa + heatmap | `/api/normative`, `/api/dashboards/executive` | 100% |
| 5. Informes mensuales e indicadores KPI | 8 fórmulas oficiales (Sección 24), 14 tipos de informes PDF/Excel con fotografía histórica | `/api/reports`, `/api/reports/{id}/export` | 100% |
| 6. Cuatro casos DEMO + 12 casos secundarios | Semilla real en BD para Enero/Febrero 2027 (Statkraft Perú, 75 trabajadores, flujos interactivos) | `app/seed.py`, `/api/findings`, `/api/remediations` | 100% |
| 7. Carta Gantt / Seguimiento de plazos | Control de vencimientos, `submission_deadline`, `remediation_due_date`, KPI cumplimiento de plazos | `/api/dashboards/seyses`, `/api/periods` | 100% |
| 8. Presentación ejecutiva | Dashboard Ejecutivo Statkraft + Matriz Consolidada 17×N + Resumen Ejecutivo PDF | `/api/dashboards/executive`, `/api/matrix/consolidated` | 100% |
