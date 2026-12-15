# TEST_PLAN.md – Plan de Pruebas y Aseguramiento de Calidad

## Niveles de Prueba Automatizada (`tests/test_suite.py`)
1. **Pruebas de Invariante Documentario**: Verificar que `requirement_catalog` y cada `supervision_period` posean exactamente los 17 requisitos `REQ-01`..`REQ-17` y que la plataforma rechace cualquier intento de crear un requisito 18.
2. **Pruebas de Motor Determinístico de Cálculo Laboral (`Decimal`)**:
   - Remuneración básica, RMV, Asignación Familiar (10% RMV), Horas Extras 25% y 35%, recargo nocturno.
   - Aportes previsionales AFP (aporte obligatorio, comisión, prima), ONP (13%), EsSalud (9%).
   - Separación entre `calc_difference` y `pay_difference`, preservación de `PENDIENTE_ACREDITACION` cuando no hay comprobante de pago (sin asumir `0.00`), y no compensación automática de pagos en exceso.
   - Validador de Liquidación (`REQ-15`): CTS trunca, Gratificación trunca, Bonificación Extraordinaria 9%, Vacaciones truncas.
3. **Pruebas de Fórmulas KPI y Deduplicación de Contingencias**:
   - Exclusión de `NO_APLICABLE` de los denominadores, retorno de `"No aplicable"` si denominador es 0.
   - Deduplicación por `obligation_uid` para no sumar dos veces hallazgos cruzados entre Boleta, PLAME y PDT 601.
   - `contingency_pending == contingency_confirmed - regularized_amount`.
4. **Pruebas de Seguridad y Aislamiento Multi-Empresa**:
   - Un contratista intentando leer trabajadores, documentos, hallazgos o descargar archivos de otro contratista recibe `403 Forbidden`.
   - Verificación de cadena hash inmutable en `audit_logs`.
   - Preservación de versiones anteriores de documentos al presentar subsanaciones.
5. **Prueba de Aceptación End-to-End (24 pasos – Sección 36)**:
   - Ejecución completa vía API HTTP real desde creación de cliente, proyecto, contratista, usuario, trabajador, periodo, carga documental, presentación formal, auditoría, recálculo, hallazgo, notificación, subsanación, reevaluación, cierre, actualización de dashboard, exportación PDF/Excel, consulta cliente y verificación de trazabilidad.
