# SECURITY.md – Seguridad, Ciberseguridad y Ley N.º 29733

## 1. Autenticación y Control de Acceso
- Contraseñas almacenadas con `PBKDF2-HMAC-SHA256` (200,000 iteraciones) + salt criptográfico individual de 16 bytes.
- Autenticación multifactor (MFA TOTP RFC 6238) habilitada para perfiles privilegiados (`SUPERADMIN`, `COORDINATOR`, `AUDITOR`).
- Sesiones almacenadas mediante hash SHA-256 con expiración configurable (`SESSION_TTL_HOURS=12`) y revocación inmediata en logout.
- Control de acceso basado en roles (RBAC) aplicado en cada endpoint de API.

## 2. Aislamiento Multi-Empresa (Multi-Tenant)
- Todo usuario `CONTRACTOR_ADMIN` o `CONTRACTOR_USER` queda estrictamente restringido a su `contractor_id`.
- Las consultas SQL de trabajadores, periodos, documentos, papeles de trabajo, hallazgos, contingencias, subsanaciones e informes inyectan obligatoriamente el predicado de tenant del usuario autenticado.
- Todo usuario `CLIENT_VIEWER` (Statkraft) queda restringido a su `client_id` y no accede a datos de otros clientes.

## 3. Protección de Datos Personales (Ley N.º 29733 – Perú)
- Enmascaramiento de DNI (ej. `****5678`) y salarios según rol y preferencia de privacidad en vistas ejecutivas.
- Descarga de documentos únicamente mediante URLs firmadas temporales (`HMAC-SHA256` con TTL de 300 segundos) con registro obligatorio de cada descarga en `audit_logs`.
- Validación estricta de extensiones permitidas (`.pdf`, `.xlsx`, `.xls`, `.csv`, `.png`, `.jpg`, `.jpeg`, `.txt`, `.zip`), tamaño máximo (`25 MB`) y protección anti Zip-Slip en archivos comprimidos.
- Los documentos laborales jamás se envían a APIs de IA de terceros: la extracción/OCR opera 100% en entorno local controlado.

## 4. Trazabilidad Inmutable
- `audit_logs` registra usuario, fecha/hora `America/Lima`, acción, entidad afectada, valor anterior, valor nuevo, motivo e IP.
- Cada registro se encadena criptográficamente con `entry_hash = SHA256(prev_hash || seq_num || payload)` permitiendo verificación de integridad en cualquier momento (`/api/audit-logs/verify`).
