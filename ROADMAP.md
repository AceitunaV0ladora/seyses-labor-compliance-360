# ROADMAP.md – Plan de Implementación por Fases

| Fase | Nombre | Alcance Principal | Estado |
|---|---|---|---|
| Fase 1 | Núcleo funcional | Arquitectura, BD, Auth+MFA, RBAC, Clientes, Proyectos, Contratos, Contratistas, Subcontratistas, Trabajadores, Periodos | Completado |
| Fase 2 | Gestión documental | Matriz exacta de 17 requisitos (`REQ-01`..`REQ-17`), componentes internos, catálogo PLAME, reglas de aplicabilidad, portal del contratista, carga individual/masiva y versiones inmutables | Completado |
| Fase 3 | Auditoría laboral | Matriz interna de validaciones (importable desde Excel), motor determinístico de nómina (`Decimal`), 19 cruces documentales, papel de trabajo de 19 columnas, validador especializado de Liquidación (`REQ-15`) | Completado |
| Fase 4 | Riesgos y subsanaciones | Observaciones y hallazgos (28 campos, 16 tipos), matriz de criticidad (4 niveles), contingencias económicas deduplicadas (`obligation_uid`), notificaciones, flujo completo de subsanaciones y cierre | Completado |
| Fase 5 | Dashboard e informes | Dashboard Ejecutivo (Statkraft), Dashboard Operativo (SEYSES), Dashboard del Contratista, Matriz Consolidada 17×N con semáforos y drill-down, 14 tipos de informes PDF/Excel con fotografía histórica, acreditación laboral | Completado |
| Fase 6 | Automatización documental | Extractor documental/OCR local para CSV/XLSX/PDF/TXT, detección de duplicados SHA-256, trazabilidad de página/celda y confianza, escalamiento a revisión humana | Completado |
| Fase 7 | Calidad y despliegue | Suite de pruebas unitarias, cálculo laboral, aislamiento multiempresa, invariante 17 requisitos, prueba de aceptación E2E de 24 pasos, Docker Compose y documentación completa | Completado |

## Supuestos y Bloqueos Documentados
- **Parámetros legales 2027**: Los periodos de demostración (Enero y Febrero 2027) utilizan parámetros referenciales marcados explícitamente (`is_fictitious_demo=1` o verificados vigentes a 2025/2026) y configurables en el módulo Normativa. Ningún parámetro no verificado confirma incumplimientos automáticamente.
- **Matriz Maestra Excel Oficial SEYSES**: El sistema incluye un catálogo inicial completo de controles laborales y cuenta con importador Excel (`.xlsx`) para reemplazar o versionar los criterios cuando SEYSES cargue su matriz definitiva.
- **OCR de imágenes escaneadas**: El motor local extrae texto de PDFs digitales, Excel, CSV y texto plano; para imágenes rasterizadas sin capa de texto marca `REVISION_HUMANA_REQUERIDA` (sin inventar datos) y deja el adaptador listo para acoplar Tesseract OCR local sin enviar datos a terceros.
