# ARCHITECTURE.md – Arquitectura Empresarial

## 1. Decisiones Técnicas y Análisis de Entorno
Tras inspeccionar el entorno de ejecución local (Windows sin Node.js, Docker ni PostgreSQL instalados, con Python 3.13.1, `aiohttp`, `openpyxl`, `XlsxWriter` y `pandas` operativos), se adoptó una arquitectura full-stack inmediatamente ejecutable y lista para contenedores en producción:

- **Backend Modular (`app/`)**: Servidor HTTP asíncrono `aiohttp` estructurado por dominios funcionales (equivalente modular a NestJS): autenticación/MFA, organizaciones, trabajadores, periodos, requisitos, documentos/versiones, criterios de validación, auditoría de nómina, cruces, hallazgos, contingencias, subsanaciones, acreditación, dashboards, reportes, normativa, trazabilidad y extracción documental.
- **Persistencia Relacional (`app/db.py` + `migrations/`)**:
  - Entorno local inmediato: SQLite 3 en modo WAL con claves foráneas estrictas y almacenamiento exacto de montos `Decimal`.
  - Producción Docker: PostgreSQL 16 (`migrations/001_initial_postgres.sql`) + MinIO S3 + Redis (`docker-compose.yml`).
- **Frontend SPA Corporativo (`static/`)**: Aplicación web modular sin dependencias externas de CDN (100% operativa offline/intranet), con sistema de diseño corporativo SEYSES (Azul Corporativo `#0F2942`, Verde Petróleo `#0D6E6E`, modo claro/oscuro), gráficos SVG interactivos con navegación drill-down y vistas dedicadas para los 19 módulos.
- **Configuración Regional**: Idioma `es-PE`, Moneda `PEN` (`S/ 0,000.00`), Fechas `DD/MM/AAAA`, Zona horaria `America/Lima`.

## 2. Capas del Sistema
1. **Capa de Seguridad y Acceso**: PBKDF2-HMAC-SHA256, tokens de sesión firmados con expiración, TOTP RFC 6238 para MFA en perfiles privilegiados, RBAC granular por endpoint, aislamiento multi-tenant estricto, URLs de descarga firmadas con TTL y registro de auditoría inmutable encadenado por SHA-256.
2. **Capa de Motores Especializados (`app/engines/`)**:
   - `payroll_engine.py`: Recálculo determinístico de remuneraciones, horas extras 25%/35%, asignación familiar, trabajo nocturno, AFP/ONP/EsSalud, CTS, Gratificación + Bonificación Extraordinaria, CONAFOVICER, Utilidades y Liquidación (`REQ-15`).
   - `crosscheck_engine.py`: Matriz de 19 cruces automáticos entre los 17 requisitos.
   - `kpi_engine.py`: Fórmulas oficiales de avance, cumplimiento documental, cumplimiento laboral, cobertura, tasa de subsanación, plazos, criticidad, contingencias sin duplicidad y reglas de acreditación.
   - `ocr_extractor.py`: Lectura de CSV, Excel, PDF y texto plano; detección de duplicados por SHA-256; extracción de RUC, DNI, periodos y montos con trazabilidad de origen y nivel de confianza.
   - `report_generator.py`: Generación real de libros Excel multi-hoja (`.xlsx`) e informes ejecutivos binarios `.pdf` con fotografía histórica inmutable.
3. **Capa de Almacenamiento Documental (`storage/`)**: Adaptador S3-compatible con particionamiento por contratista/periodo/requisito, validación de MIME/extensión, inspección segura de archivos ZIP (anti zip-slip y tamaño máximo) y preservación inmutable de versiones.
