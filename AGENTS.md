# AGENTS.md – Lineamientos de Ingeniería y Cumplimiento

1. **Invariante de 17 Requisitos**: Nunca agregar requisitos documentarios fuera de `REQ-01`..`REQ-17`. Cualquier control metodológico adicional se modela como `validation_criteria` asociado a un requisito existente.
2. **Aritmética Determinística**: Todas las operaciones monetarias en Soles (`PEN`) deben usar `decimal.Decimal` con redondeo bancario/estándar (`ROUND_HALF_UP`). La IA/OCR asiste en extracción, jamás reemplaza el recálculo determinístico ni decide incumplimientos legales.
3. **Aislamiento Multi-tenant**: Todo endpoint debe validar sesión, rol y alcance (`client_id` / `contractor_id`). Un usuario de contratista nunca puede leer, descargar ni mutar datos de otra empresa.
4. **Inmutabilidad y Trazabilidad**:
   - Las versiones anteriores de documentos nunca se eliminan al subir subsanaciones.
   - Los informes aprobados conservan una fotografía histórica (`snapshot_json`).
   - Los registros de `audit_logs` son append-only y encadenados por hash SHA-256.
5. **Separación de Estados y Contingencias**:
   - Mantener separados: estado documentario, resultado de validación laboral y estado del hallazgo.
   - Distinguir siempre obligación calculada, declarada y pagada acreditada (`NULL` = Pendiente de acreditación, nunca asumir `0.00`).
   - Usar `obligation_uid` único para evitar duplicación de contingencias entre Boleta, PLAME y PDT 601.
6. **Protección de Datos (Ley N.º 29733)**: Aplicar enmascaramiento de DNI y datos salariales según perfil, URLs firmadas temporales para descargas y prohibición de envío de documentos a servicios externos de IA.
