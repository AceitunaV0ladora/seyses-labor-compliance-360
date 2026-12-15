# SEYSES Labor Compliance 360

Plataforma SaaS empresarial multiempresa y multiproyecto desarrollada para **SEYSES Perú** (cliente inicial: **Statkraft Perú**) para la supervisión, auditoría de nóminas, gestión documental, control de riesgos, cuantificación de contingencias económicas y acreditación de obligaciones laborales de empresas contratistas y subcontratistas bajo legislación laboral peruana.

## Regla de Oro Documentaria
La matriz documental visible para las empresas contratistas contiene **exclusivamente los 17 requisitos documentarios obligatorios (`REQ-01` a `REQ-17`)**. Todos los controles laborales internos, cruces, papeles de trabajo y evidencias complementarias se vinculan a uno de estos 17 requisitos sin incrementar nunca la matriz contractual.

## Inicio Rápido (Entorno Local)

### Requisitos
- Python 3.13+ (`aiohttp`, `openpyxl`, `XlsxWriter`, `pandas`, `tzdata`) — ya disponibles en el entorno local.
- Para despliegue productivo contenedorizado: Docker y Docker Compose (PostgreSQL 16 + MinIO + Redis).

### Ejecución
```powershell
cd C:\Users\josem\.gemini\antigravity\scratch\seyses-labor-compliance-360
python -m app.server
```
El servidor iniciará automáticamente las migraciones, cargará los datos semilla de demostración (Statkraft Perú, 2 proyectos, 3 contratistas, 1 subcontratista, 75 trabajadores, periodos Enero y Febrero 2027, los 4 casos DEMO obligatorios y los 12 casos secundarios) y expondrá la aplicación en:
- **Aplicación Web**: `http://127.0.0.1:8080`
- **Documentación API REST (OpenAPI JSON)**: `http://127.0.0.1:8080/api/docs`

### Credenciales de Demostración
| Perfil | Correo | Contraseña | MFA (TOTP / Demo) |
|---|---|---|---|
| Superadministrador SEYSES | `admin@seyses.pe` | `Seyses2027!` | Habilitado (código dinámico visible en modo demo) |
| Coordinador de Supervisión | `coordinador@seyses.pe` | `Seyses2027!` | Habilitado |
| Auditor Laboral SEYSES | `auditor@seyses.pe` | `Seyses2027!` | Habilitado |
| Admin Contratista 1 (Andinos) | `admin@andinos.pe` | `Contratista2027!` | Opcional |
| Usuario Operativo (Andinos) | `operativo@andinos.pe` | `Contratista2027!` | Opcional |
| Admin Contratista 2 (Mantaro) | `admin@mantaro.pe` | `Contratista2027!` | Opcional |
| Admin Contratista 3 (Huallaga) | `admin@huallaga.pe` | `Contratista2027!` | Opcional |
| Cliente Principal (Statkraft) | `ejecutivo@statkraft.pe` | `Statkraft2027!` | Opcional |

### Ejecución de Pruebas Automatizadas
```powershell
python -m unittest discover -s tests -v
```

## Estructura del Proyecto
- `app/`: Backend modular REST API, seguridad RBAC/MFA, motor determinístico de auditoría de nómina (`Decimal`), motor de cruces, motor de KPIs y acreditación, extractor documental/OCR y generador de informes reales en PDF y Excel (`.xlsx`).
- `static/`: Interfaz corporativa SPA responsiva (modo claro y oscuro, gráficos SVG interactivos con drill-down, matriz consolidada 17 requisitos, portales por rol).
- `migrations/`: Scripts SQL para SQLite (ejecución local inmediata) y PostgreSQL 16 (producción).
- `docs/`: Diccionario de indicadores, diccionario de los 17 requisitos y controles, manual de usuario.
- `tests/`: Suite de pruebas unitarias, cálculo laboral, invariante de 17 requisitos, aislamiento multiempresa y aceptación E2E de los 24 pasos.
