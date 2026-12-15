# Manual de Usuario – SEYSES Labor Compliance 360

## 1. Acceso y Seguridad
- Ingrese a `http://127.0.0.1:8080` con su correo y contraseña.
- Los perfiles privilegiados de SEYSES (`SUPERADMIN`, `COORDINATOR`, `AUDITOR`) requieren verificación MFA (TOTP de 6 dígitos).
- En la barra superior podrá filtrar globalmente por **Cliente**, **Proyecto**, **Contratista** y **Periodo**, alternar **Modo Claro / Oscuro**, revisar notificaciones y consultar su perfil.

## 2. Flujo por Perfil
### Equipo SEYSES (Superadministrador / Coordinador / Auditor)
1. **Administración**: Crear clientes, proyectos, contratos, contratistas, subcontratistas, usuarios y habilitar periodos de supervisión.
2. **Dashboard Operativo SEYSES**: Consultar bandeja priorizada por criticidad, vencimientos, carga por auditor y avance por contratista.
3. **Matriz Consolidada (17 Requisitos)**: Revisar semáforos y hacer clic en cualquier celda para abrir el detalle documental, controles, hallazgos y subsanaciones.
4. **Auditoría de Nómina & Cruces**: Ejecutar el motor determinístico de cálculo (`Decimal`) y los 19 cruces automáticos; revisar el Papel de Trabajo de 19 columnas y el validador de Liquidaciones (`REQ-15`).
5. **Observaciones, Contingencias y Subsanaciones**: Confirmar hallazgos, notificar al contratista, revisar evidencias de subsanación (comparando versiones) y aprobar cierres o escalamientos.
6. **Acreditación e Informes**: Emitir resultado técnico de acreditación, generar informes ejecutivos en **PDF** o **Excel (`.xlsx`)** y aprobar fotografías históricas.

### Empresa Contratista (Admin / Operativo)
1. Visualiza únicamente su empresa y proyectos asignados.
2. En **Portal del Contratista / Matriz 17 Requisitos**, revisa aplicabilidad, fechas límite, carga documentos individuales o masivos (PDF, Excel, CSV, imágenes, ZIP) y realiza la **Presentación Formal** del periodo.
3. En **Subsanaciones**, consulta observaciones notificadas, adjunta documentos corregidos y comprobantes de regularización (sin borrar versiones anteriores) y solicita reevaluación.

### Cliente Principal (Statkraft Perú)
1. Consulta el **Dashboard Ejecutivo** con indicadores calculados en vivo, gráficos interactivos con navegación drill-down, ranking de contratistas, contingencias económicas y matriz consolidada.
2. Registra decisiones contractuales en **Acreditación Laboral** y descarga informes aprobados en PDF y Excel.
