# Diccionario de Indicadores (KPIs) – SEYSES Labor Compliance 360

Todos los indicadores se calculan en tiempo real desde la base de datos relacional (`app/engines/kpi_engine.py`). Cuando un denominador resulta `0`, la plataforma devuelve `"No aplicable"` (`null` numérico con etiqueta `No aplicable`).

| Código | Indicador | Fórmula Oficial | Reglas Especiales |
|---|---|---|---|
| `KPI-01` | Avance documental (%) | `(Requisitos presentados / Requisitos exigibles) × 100` | Excluye requisitos `NO_APLICABLE` del denominador. |
| `KPI-02` | Cumplimiento documental (%) | `(Requisitos conformes / Requisitos exigibles) × 100` | Un documento presentado no implica conformidad automática. |
| `KPI-03` | Cumplimiento laboral (%) | `(Conceptos económicos conformes / Conceptos económicos exigibles) × 100` | Base oficial de **30 conceptos económicos de nómina** (`ECON-01..ECON-30`: Ingresos, Descuentos, Aportes y Depósito Bancario). Los conceptos sin movimiento (`NO_APLICABLE`) se excluyen del denominador. |
| `KPI-04` | Cobertura de evaluación (%) | `(Controles evaluados con resultado concluyente / Controles exigibles) × 100` | Controles pendientes e `INFORMACION_INSUFICIENTE` se muestran por separado. |
| `KPI-05` | Cobertura de trabajadores (%) | `(Trabajadores evaluados / Trabajadores sujetos a supervisión) × 100` | Mide el alcance efectivo de la auditoría de nómina y padrón. |
| `KPI-06` | Tasa de subsanación (%) | `(Hallazgos cerrados por subsanación / Hallazgos notificados de la misma cohorte) × 100` | Calculada sobre la cohorte filtrada. |
| `KPI-07` | Cumplimiento de plazos (%) | `(Actividades completadas oportunamente / Actividades exigibles vencidas o completadas) × 100` | Evalúa entregas y subsanaciones dentro de fecha límite. |
| `KPI-08` | Contingencia pendiente (PEN) | `Contingencia confirmada - Importe regularizado acreditado` | Deduplicada por `obligation_uid`. Separada de multas administrativas. |
