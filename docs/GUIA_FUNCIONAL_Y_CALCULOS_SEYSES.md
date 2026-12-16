# Guía Funcional y Metodología de Cálculos — SEYSES Labor Compliance 360

Este documento explica **qué hace cada módulo de la plataforma** y **cómo se calcula exactamente cada indicador, recálculo laboral, contingencia económica, evaluación de riesgo y estado de acreditación**, alineado 100% con el código en ejecución y la normativa laboral peruana (moneda `PEN S/`).

> [!IMPORTANT]
> Todos los indicadores se calculan **en tiempo real** desde la base de datos relacional (alimentada y sincronizable mediante el libro `Auditoria_Laboral_2027_Revision_Integral.xlsx`). Cuando un denominador es `0`, la plataforma devuelve **`No aplicable`** en lugar de forzar un `0%` o `100%` engañoso.

---

## 1. Indicadores Clave (KPIs) y Fórmulas Exactas

### `KPI-01` — Avance Documental (%)
Mide qué porcentaje de los requisitos documentales exigibles ya fueron presentados por la contratista (independientemente de si están conformes u observados).

$$\text{Avance Documental (\%)} = \left(\frac{\text{Requisitos Presentados}}{\text{Requisitos Exigibles}}\right) \times 100$$

- **Numerador (`Requisitos Presentados`)**: requisitos exigibles cuyo estado documental es `PRESENTADO`, `EN_REVISION`, `OBSERVADO`, `SUBSANACION_PRESENTADA` o `CONFORME`.
- **Denominador (`Requisitos Exigibles`)**: requisitos del periodo marcados como aplicables (`is_applicable = 1`).
- **Exclusión**: los requisitos marcados como `NO_APLICABLE` (por ejemplo, `REQ-11 CONAFOVICER` para una empresa que no es de construcción civil, o `REQ-15 Liquidación` si no hubo ceses en el mes) **se excluyen** del denominador.
- **Ejemplo**: Si de los 17 requisitos, 8 no aplican este mes (`9 exigibles`) y la contratista subió 9 (aunque 1 esté observado), el Avance Documental es $(9 / 9) \times 100 = 100.0\%$.

---

### `KPI-02` — Cumplimiento Documental (%)
Mide qué porcentaje de los requisitos exigibles fueron **aprobados como conformes** tras la revisión técnica de SEYSES.

$$\text{Cumplimiento Documental (\%)} = \left(\frac{\text{Requisitos Conformes}}{\text{Requisitos Exigibles}}\right) \times 100$$

- **Numerador (`Requisitos Conformes`)**: únicamente los requisitos exigibles en estado `CONFORME`.
- **Denominador (`Requisitos Exigibles`)**: todos los requisitos aplicables (`is_applicable = 1`).
- **Regla clave**: Presentar un documento **no equivale a conformidad**. Si una empresa sube el 100% de sus documentos (Avance = 100%), pero 1 de 9 tiene observaciones, su Cumplimiento Documental será $(8 / 9) \times 100 = 88.9\%$.

---

### `KPI-03` — Cumplimiento Laboral (%)
Mide el cumplimiento económico especializado de la auditoría de nóminas sobre la base oficial de **30 conceptos económicos de validación laboral** (`ECON-01` a `ECON-30`: 18 Ingresos, 7 Descuentos, 4 Aportes y Depósito Bancario).

$$\text{Cumplimiento Laboral (\%)} = \left(\frac{\text{Conceptos Económicos Conformes}}{\text{Conceptos Económicos Exigibles}}\right) \times 100$$

- **Numerador (`Conceptos Económicos Conformes`)**: conceptos económicos exigibles en los que todos los trabajadores evaluados del periodo cumplen sin observaciones (`CONFORME`).
- **Denominador (`Conceptos Económicos Exigibles`)**: conceptos económicos con movimiento, importe declarado/recalculado o diferencia en el periodo (`CONFORME` + `NO_CONFORME`).
- **Qué NO entra al denominador**: los conceptos sin movimiento económico en el mes (`NO_APLICABLE`, por ejemplo, subsidio de maternidad o licencia de paternidad cuando ningún trabajador registró el concepto en ese periodo).
- **Los 30 conceptos económicos base**: (1) Sueldo, (2) Asignación familiar, (3) Bono regular, (4) HE 25%, (5) HE 35%, (6) HE 100%, (7) Feriado, (8) Vacaciones, (9) Descanso médico, (10) Licencia de paternidad, (11) Licencia por enfermedad grave, (12) Licencia por fallecimiento, (13) Bono extraordinario, (14) Movilidad, (15) Subsidio accidente laboral, (16) Subsidio accidente común, (17) Subsidio enfermedad, (18) Subsidio maternidad, (19) Tardanzas, (20) Otros descuentos, (21) AFP fondo, (22) AFP seguro, (23) AFP comisión, (24) ONP, (25) Quinta categoría, (26) EsSalud, (27) SCTR salud, (28) SCTR pensión, (29) Vida Ley, (30) Depósito bancario.

---

### `KPI-04` — Cobertura de Evaluación (%)
Mide cuánto del alcance exigible de controles ya pudo ser evaluado de forma concluyente por el equipo auditor.

$$\text{Cobertura de Evaluación (\%)} = \left(\frac{\text{Controles Concluyentes}}{\text{Controles Exigibles}}\right) \times 100$$

- **Regla de Advertencia (`< 80%`)**: Si la Cobertura de Evaluación es **menor al 80%**, el Dashboard muestra una alerta amarilla indicando que el cumplimiento es **preliminar** y que **no debe emitirse acreditación definitiva**.

---

### `KPI-05` — Cobertura de Trabajadores (%)
Mide qué proporción del padrón de trabajadores de las contratistas del alcance fue efectivamente auditada en nómina.

$$\text{Cobertura de Trabajadores (\%)} = \left(\frac{\text{Trabajadores Evaluados en Nómina}}{\text{Trabajadores Registrados en Padrón}}\right) \times 100$$

- **Trabajadores Afectados**: conteo único (`DISTINCT`) de trabajadores que tienen al menos un hallazgo registrado en el filtro activo.

---

### `KPI-06` — Tasa de Subsanación (%)
Mide la capacidad real de cierre de observaciones notificadas a las contratistas.

$$\text{Tasa de Subsanación (\%)} = \left(\frac{\text{Hallazgos Notificados Cerrados}}{\text{Total de Hallazgos Notificados}}\right) \times 100$$

- Se calcula estrictamente sobre los hallazgos que ya fueron formalmente notificados (`notified_at` registrado) dentro de la cohorte filtrada.

---

### `KPI-07` — Cumplimiento de Plazos (%)
Mide la puntualidad tanto en entregas documentales mensuales como en el cierre de subsanaciones.

$$\text{Cumplimiento de Plazos (\%)} = \left(\frac{\text{Actividades Completadas a Tiempo}}{\text{Actividades Vencidas o Completadas}}\right) \times 100$$

- Evalúa dos tipos de hitos:
  1. **Presentación del periodo**: `fecha_envío <= fecha_límite_presentación`.
  2. **Cierre de hallazgos notificados**: `fecha_cierre <= fecha_límite_subsanación`.

---

### `KPI-08` — Contingencias Económicas Deduplicadas (PEN S/)
Cuantifica la exposición económica laboral evitando **estrictamente la doble contabilización**.

$$\text{Contingencia Pendiente} = \max\left(0,\ \text{Contingencia Confirmada} - \text{Importe Regularizado Acreditado}\right)$$

> [!TIP]
> **¿Cómo funciona la deduplicación (`obligation_uid`)?**
> Si una misma omisión (por ejemplo, un aporte AFP mal calculado de un trabajador en marzo) se observa simultáneamente en Boleta (`REQ-01`), AFPnet (`REQ-06`) y PLAME (`REQ-07`), todos esos registros comparten el mismo identificador único `obligation_uid`. El motor agrupa por `obligation_uid` y toma el mayor importe sustentado, garantizando que **nunca se sume dos veces la misma deuda**.

Además, el motor separa y presenta las contingencias en cuatro métricas y tres rubros:
- **Contingencia Potencial**: importe inicialmente estimado cuando aún falta acreditar o confirmar evidencia.
- **Contingencia Confirmada**: deuda laboral técnicamente determinada por recálculo o cruce.
- **Importe Regularizado Acreditado**: monto efectivamente reintegrado/pagado por la contratista con sustento validado por SEYSES.
- **Contingencia Pendiente**: saldo aún expuesto (`Confirmada − Regularizada`).
- **Desglose por naturaleza**:
  - **Diferencias Remunerativas**: sueldos, asignación familiar, horas extras, bonos, pagos incompletos/no acreditados.
  - **Diferencias Previsionales**: AFP, ONP, EsSalud (`REQ-06`), CONAFOVICER (`REQ-11`).
  - **Diferencias Beneficios Sociales**: Utilidades (`REQ-12`), CTS (`REQ-13`), Gratificaciones (`REQ-14`) y Liquidaciones (`REQ-15`).

---

## 2. Metodología Oficial de Evaluación de Riesgo Laboral ($P \times I$)

Cada hallazgo se evalúa mediante dos variables técnicas en escala del **1 al 5**:

$$\text{Nivel de Riesgo (Puntaje)} = \text{Probabilidad }(P) \times \text{Impacto }(I) \qquad (1 \text{ a } 25)$$

### A. Escala de Probabilidad ($P$)
No mide si ocurrió el hecho (que ya fue detectado), sino la **posibilidad de que vuelva a presentarse o se extienda** a otros trabajadores o periodos.

| Valor | Probabilidad | Criterio de evaluación | Ejemplo laboral 1 | Ejemplo laboral 2 |
|:---:|---|---|---|---|
| **1** | **Muy baja** | Caso aislado, sin antecedentes y con controles eficaces. | Error puntual de redondeo en el cálculo de horas extras. | Error involuntario en el cálculo de una tardanza. |
| **2** | **Baja** | Incidencia ocasional, con controles mayormente eficaces. | Omisión ocasional del pago de horas extras de un trabajador. | Descuento incorrecto de una inasistencia por error de digitación. |
| **3** | **Media** | Deficiencia en el proceso con posibilidad de extensión. | Fórmula incorrecta para determinar el valor hora de las HHEE. | Exclusión de un concepto remunerativo computable en el cálculo de CTS. |
| **4** | **Alta** | Incumplimiento recurrente o que afecta a varios trabajadores. | Pago incompleto de HHEE durante varios meses. | Aplicación incorrecta de las tasas de descuento AFP a varios trabajadores. |
| **5** | **Muy alta** | Deficiencia sistémica o ausencia generalizada de controles. | Omisión generalizada del pago de HHEE por falta de control de asistencia. | Exclusión sistemática de conceptos remunerativos de la base de beneficios sociales y aportes. |

### B. Escala de Impacto ($I$)
Mide la **gravedad de las consecuencias** económicas, laborales, previsionales, legales o contractuales derivadas del hallazgo.

| Valor | Impacto | Criterio de evaluación | Ejemplo laboral 1 | Ejemplo laboral 2 |
|:---:|---|---|---|---|
| **1** | **Insignificante** | Incidencia formal sin afectación acreditada de derechos. | Error en la descripción de un concepto de la boleta, sin afectar el pago. | Diferencia de presentación entre la planilla y la boleta, sin afectar los importes. |
| **2** | **Menor** | Deficiencia documental o afectación limitada. | Falta del comprobante de depósito de CTS, cuyo pago oportuno se acredita por otro medio válido. | Diferencia en el reporte de asistencia que no afecta la remuneración. |
| **3** | **Moderado** | Afectación económica individual. | Pago incompleto de horas extras de un trabajador. | Descuento previsional superior al importe que corresponde legalmente. |
| **4** | **Significativo** | Afectación económica significativa o colectiva. | Pago incorrecto de gratificaciones a varios trabajadores. | Omisión del pago de horas extras en diferentes periodos y trabajadores. |
| **5** | **Grave** | Vulneración grave de derechos laborales o falta de cobertura obligatoria. | Incumplimiento generalizado y prolongado del pago de remuneraciones. | Ausencia acreditada de cobertura SCTR en trabajadores expuestos a actividades de riesgo. |

### C. Matriz de Niveles y Acciones de Supervisión

| Nivel | Puntaje ($P \times I$) | Acción obligatoria de supervisión laboral |
|---|:---:|---|
| **Bajo** | `1–4` | Solicitar corrección ordinaria. |
| **Moderado** | `5–9` | Solicitar evidencia de subsanación y verificar su cumplimiento. |
| **Alto** | `10–15` | Notificar el incumplimiento, solicitar un plan correctivo y realizar seguimiento prioritario. |
| **Crítico** | `16–25` | Escalar inmediatamente a Statkraft y realizar seguimiento prioritario hasta acreditar la subsanación. |

### D. Casos de Referencia Incorporados en la Plataforma
- **Caso 01 (Riesgo Moderado)**: Un trabajador con pago incompleto de horas extras (`S/ 250.00` recalculado vs. `S/ 211.24` pagado → contingencia `S/ 38.76`). Evaluación: $P = 2 \times I = 3 = 6$ (**Moderado**). Acción: solicitar reintegro y verificar evidencia de pago.
- **Caso 02 (Riesgo Alto)**: Fórmula incorrecta de horas extras afectando a 5 trabajadores (`S/ 1,855.00` vs. `S/ 1,484.00` → diferencia total `S/ 371.00`). Evaluación: $P = 3 \times I = 4 = 12$ (**Alto**). Acción: ampliar revisión, corregir fórmula, verificar reintegros y requerir plan preventivo.

> [!NOTE]
> En el **Dashboard Ejecutivo**, el mapa de calor $5 \times 5$ agrupa únicamente los **hallazgos abiertos** (excluyendo los `CERRADO`) según su celda $(P, I)$ exacta y permite hacer clic en cualquier celda para filtrar esos hallazgos.

---

## 3. Motor de Auditoría de Nómina (19 Columnas) y Liquidaciones (`REQ-15`)

El motor opera con **aritmética `Decimal` exacta** (redondeo `ROUND_HALF_UP` a 2 decimales y tolerancia normativa parametrizable) bajo **4 reglas técnicas inviolables**:
1. **No compensación automática**: Si la contratista pagó de más en un concepto (`PAGO_EXCESO`), el sistema **nunca** lo compensa contra una deuda en otro concepto (`FAVOR_TRABAJADOR`).
2. **Separación entre Cálculo y Pago**:
   - $\text{Diferencia de Cálculo} = \text{Recalculado} - \text{Declarado}$
   - $\text{Diferencia de Pago} = \text{Recalculado} - \text{Pagado Acreditado}$
3. **No asumir pago cero sin evidencia**: Si falta constancia de pago, el estado queda en `PENDIENTE_ACREDITACION` / `INFORMACION_INSUFICIENTE`, nunca se asume que se pagó `S/ 0.00`.
4. **Respeto a derechos adquiridos REMYPE**: Si un trabajador ingresó **antes** de la fecha de inscripción REMYPE de su empresa, el motor lo recalcula automáticamente bajo **Régimen General**.

### Fórmulas de Recálculo por Concepto (Perú)

| Concepto | Fórmula aplicada por el motor (`payroll_engine.py`) |
|---|---|
| **Remuneración Básica** | $\max\left(\text{Básico Contractual} \times \frac{\text{Días Tareo}}{30},\ \text{RMV} \times \frac{\text{Días Tareo}}{30}\right)$ |
| **Asignación Familiar** | $\text{RMV} \times 10\%$ (si tiene carga familiar y pertenece a Régimen General o Construcción Civil) |
| **Valor Hora Ordinario** | $\text{Valor Hora} = \frac{\text{Remuneración Básica} + \text{Asignación Familiar}}{240}$ |
| **Horas Extras 25%** | $\text{Valor Hora} \times 1.25 \times \text{Horas}_{25\%}$ |
| **Horas Extras 35%** | $\text{Valor Hora} \times 1.35 \times \text{Horas}_{35\%}$ |
| **HE 100% / Feriado** | $\text{Valor Hora} \times 2.00 \times \text{Horas}_{\text{feriado}}$ |
| **Sobretasa Nocturna** | $\max(0,\ \text{RMV} \times 1.35 - \text{Básico Contractual})$ cuando el trabajador labora en horario nocturno |
| **ONP (SNP)** | $\text{Remuneración Computable} \times 13\%$ |
| **AFP (Fondo + Prima + Com.)** | $\text{Fondo } (10\%) + \min(\text{Rem.}, \text{Tope Seguro}) \times \text{Prima } (1.37\%) + \text{Comisión Flujo (0\% si Mixta)}$ |
| **EsSalud Empleador** | $\max(\text{Remuneración Computable},\ \text{RMV si días} \ge 25) \times 9\%$ |
| **CONAFOVICER** | $\text{Remuneración Básica} \times 2\%$ (solo Régimen Construcción Civil) |
| **CTS Semestral (`REQ-13`)** | $\left(\text{Rem. Ordinaria} + \frac{1}{6}\text{Gratificación}\right) \times \frac{6}{12} \times \text{Factor Régimen}$ (`1.0` General, `0.5` Pequeña Empresa) |
| **Gratificación (`REQ-14`)** | $\text{Rem. Ordinaria} \times \text{Factor Régimen} + \text{Bonif. Extraordinaria } (9\%\text{ Ley 30334})$ |
| **Liquidación (`REQ-15`)** | $\text{Rem. Pendiente} + \text{CTS Trunca} + \text{Gratificación Trunca} + \text{Bonif. 9\%} + \text{Vacaciones Truncas/Pendientes} - \text{Descuentos}$ |

---

## 4. Los 17 Requisitos Documentales y 19 Cruces Automáticos

### Catálogo Oficial de 17 Requisitos (`REQ-01` a `REQ-17`)
| Código | Requisito | Periodicidad típica |
|---|---|---|
| `REQ-01` | Boleta de Pago | Mensual |
| `REQ-02` | SCTR pensión y salud + Comprobante de pago o MARSH | Según cobertura contractual |
| `REQ-03` | Seguro Vida Ley + Comprobante y Liquidación mes anterior o MARSH | Según cobertura contractual |
| `REQ-04` | Registro de asistencia (tareo) | Mensual |
| `REQ-05` | Contratos, Adendas y alta T-Registro | Inicial, ingresos y modificaciones |
| `REQ-06` | Declaración y Pago AFP-ONP-ESSALUD | Mensual |
| `REQ-07` | PLAME: reportes del R1 al R7, R15 y R17 | Mensual |
| `REQ-08` | PDT 601 | Mensual, según contrato |
| `REQ-09` | Constancia REMYPE | Inicial y actualización |
| `REQ-10` | Copia de pago de SENCICO | Según actividad económica |
| `REQ-11` | Copia de pago de CONAFOVICER | Solo Construcción Civil |
| `REQ-12` | Cálculo y comprobante de pago de Utilidades | Anual, cuando corresponda |
| `REQ-13` | Cálculo, carta de depósito y comprobante de pago de CTS | Semestral (mayo / noviembre) |
| `REQ-14` | Cálculo de Gratificación + comprobante de depósito | Semestral (julio / diciembre) |
| `REQ-15` | Liquidación de Beneficios Sociales | Por cese |
| `REQ-16` | Baja T-Registro | Por cese |
| `REQ-17` | Destaque o Correo emitido por la Empresa | Inicial y modificaciones |

### Matriz de 19 Cruces de Información (`CRU-01` a `CRU-19`)
El motor contrasta automáticamente coherencia entre documentos para detectar omisiones o inconsistencias:

| Cruce | Documentos Contrastados | Qué verifica |
|---|---|---|
| `CRU-01` | `REQ-01` ↔ `REQ-04` | Días pagados y horas extras (Boleta vs. Tareo) |
| `CRU-02` | `REQ-01` ↔ `REQ-05` | Remuneración pactada (Boleta vs. Contrato) |
| `CRU-03` | `REQ-01` ↔ `REQ-07` | Consistencia de ingresos y descuentos (Boleta vs. PLAME) |
| `CRU-04` | `REQ-01` ↔ `REQ-06` | Validación previsional (Boleta vs. AFP / ONP / EsSalud) |
| `CRU-05` | `REQ-04` ↔ `REQ-07` | Días laborados y subsidiados (Tareo vs. PLAME) |
| `CRU-06` | `REQ-05` ↔ `REQ-07` | Trabajadores declarados (Alta T-Registro vs. PLAME) |
| `CRU-07` | `REQ-17` ↔ `REQ-05` | Personal destacado vs. registrado en Alta T-Registro |
| `CRU-08` | `REQ-17` ↔ `REQ-02` | Cobertura SCTR del personal destacado |
| `CRU-09` | `REQ-17` ↔ `REQ-03` | Cobertura Seguro Vida Ley del personal destacado |
| `CRU-10` | `REQ-07` ↔ `REQ-08` | Consistencia declarativa (PLAME vs. PDT 601) |
| `CRU-11` | `REQ-09` ↔ `REQ-13` | Régimen REMYPE aplicado al cálculo de CTS |
| `CRU-12` | `REQ-09` ↔ `REQ-14` | Régimen REMYPE aplicado a Gratificación |
| `CRU-13` | `REQ-01` ↔ `REQ-13` | Remuneración computable (Boleta vs. CTS) |
| `CRU-14` | `REQ-01` ↔ `REQ-14` | Remuneración computable (Boleta vs. Gratificación) |
| `CRU-15` | `REQ-01` ↔ `REQ-15` | Base de beneficios sociales (Boleta vs. Liquidación) |
| `CRU-16` | `REQ-15` ↔ `REQ-16` | Fecha de cese (Liquidación vs. Baja T-Registro) |
| `CRU-17` | `REQ-01` ↔ `REQ-11` | Retención CONAFOVICER (Boleta vs. pago) |
| `CRU-18` | `REQ-04` ↔ `REQ-12` | Días computables (Tareo vs. Utilidades) |
| `CRU-19` | `REQ-01` ↔ `REQ-12` | Remuneraciones computables (Boleta vs. Utilidades) |

---

## 5. Cómo se Determina la Acreditación Laboral del Periodo

El motor (`evaluate_period_accreditation`) evalúa el estado sugerido en estricto **orden de prioridad**. Nunca emite `CONFORME` si existen hallazgos críticos abiertos, controles obligatorios pendientes o cobertura menor al 80%:

| Orden | Condición evaluada | Estado sugerido |
|:---:|---|---|
| 1 | Periodo en estado `HABILITADO` y `0` requisitos presentados | `PENDIENTE_PRESENTACION` |
| 2 | Cobertura de evaluación = `0%` o `No aplicable` | `PENDIENTE_EVALUACION` |
| 3 | Controles obligatorios pendientes `> 0` **o** Cobertura de evaluación `< 80%` | `EN_EVALUACION` |
| 4 | Hallazgos abiertos de criticidad **Crítica** `> 0` | `NO_CONFORME` |
| 5 | Hallazgos **Altos** `≥ 2` | `NO_CONFORME` |
| 6 | Hallazgos **Altos** `= 1` **o** Contingencia pendiente `> S/ 0.00` | `PENDIENTE_DECISION_CLIENTE` |
| 7 | Sin críticos ni altos ni saldo pendiente, pero con observaciones **Moderadas** o **Bajas** | `CONFORME_CON_OBSERVACIONES_PERMITIDAS` |
| 8 | Cumplimiento íntegro sin hallazgos ni contingencias abiertas | `CONFORME` |

---

## 6. Qué Hace Cada Módulo de la Barra Lateral

### Dashboards y Matriz
- **Dashboard Ejecutivo**: Vista principal gerencial (Statkraft y SEYSES). Muestra los 6 KPIs superiores, tabla de indicadores económicos deduplicados, gráfico de hallazgos por criticidad, evolución mensual (documental vs. laboral), ranking de contratistas (clic para filtrar), distribución por requisito, contingencias por concepto y la **Matriz de Evaluación de Riesgo Laboral $5 \times 5$**.
- **Dashboard SEYSES**: Panel operativo del equipo auditor. Muestra documentos pendientes por revisar, subsanaciones en cola, casos críticos abiertos, cumplimiento de plazos, tiempo promedio de revisión, bandeja priorizada por vencimiento y carga de trabajo por auditor.
- **Portal Contratista (17 Req.)**: Vista enfocada en la empresa contratista para ver su avance documental, sus 17 requisitos del periodo (cuáles aplican y cuáles son `NA`), cargar archivos por requisito y revisar sus observaciones pendientes.
- **Matriz Consolidada 17**: Cuadrícula semafórica Contratista × Periodo × 17 Requisitos (`REQ-01..REQ-17`). Al hacer clic en cualquier celda se abre el detalle documental y de control.

### Auditoría Laboral
- **Gestión Documental & OCR**: Repositorio versionado con hash SHA-256 de evidencias cargadas por requisito y extracción estructurada (OCR/metadatos) para validación del auditor.
- **Matriz Interna Controles**: Lista de controles técnicos (`VAL-*`) asociados a cada requisito donde el auditor dicta `CONFORME`, `NO_CONFORME`, `INFORMACION_INSUFICIENTE`, `NO_APLICABLE` o `REQUIERE_REVISION_ESPECIALIZADA` (esta tabla alimenta directamente el **Cumplimiento Laboral** y la **Cobertura de Evaluación**).
- **Auditoría Nómina (19 cols)**: Papel de trabajo completo trabajador por trabajador y concepto por concepto (base, cantidad, tasa, declarado, recalculado, pagado acreditado, diferencia de cálculo, diferencia de pago, evidencia, resultado y criticidad). Permite ejecutar el motor determinístico con un clic.
- **Liquidaciones (`REQ-15`)**: Comparativo detallado de ceses entre la hoja de liquidación presentada por la contratista y el recálculo SEYSES (CTS trunca, gratificación trunca, bonificación 9%, vacaciones truncas y cruce con fecha de Baja T-Registro `REQ-16`).
- **Cruce Información (19)**: Ejecuta y muestra el resultado de los 19 cruces (`CRU-01..CRU-19`) con valores origen, valores destino, diferencia y evidencia.

### Riesgos y Acreditación
- **Observaciones y Hallazgos**: Gestión integral de hallazgos con filtros rápidos (Ingresos, Descuentos, Diferencias Inversas, Regularizados), puntaje **$P \times I$**, acción de supervisión, botón **P×I** para reevaluar riesgo, modal de **📘 Metodología Riesgo**, notificación, cierre y registro de subsanaciones.
- **Contingencias Económicas**: Consolidado deduplicado por `obligation_uid` separando potencial, confirmada, regularizada y pendiente, desglosado por contratista, trabajador y concepto.
- **Subsanaciones**: Flujo donde la contratista presenta evidencias de corrección/reintegro y el auditor SEYSES las aprueba o rechaza (al aprobar, descuenta automáticamente el importe regularizado de la contingencia pendiente).
- **Acreditación Laboral**: Emisión del dictamen formal del periodo combinando la recomendación automática del motor con la decisión técnica del coordinador/cliente.
- **Informes (PDF / Excel)**: Generación de reportes ejecutivos y técnicos descargables con resumen de KPIs, hallazgos y contingencias del alcance filtrado.

### Administración y Seguridad
- **Clientes y Proyectos**: Gestión de empresas titulares (ej. Statkraft Perú), proyectos y contratos de servicio.
- **Contratistas y Subcontr.**: Padrón de contratistas y subcontratistas, RUC, régimen laboral predeterminado y condición REMYPE.
- **Trabajadores**: Padrón de personal con ficha/expediente individual (historial de nómina, hallazgos, liquidaciones y protección de PII con opción de desenmascaramiento auditado según Ley N.º 29733).
- **Periodos Supervisión**: Apertura, fechas límite y control de estado de cada mes de auditoría por contratista.
- **Configuración Normativa**: Parámetros vigentes por fecha histórica (RMV, tasas AFP/ONP/EsSalud, tope seguro, horas extras, tolerancia monetaria).
- **Seguridad y Trazabilidad**: Cadena de auditoría inmutable con encadenamiento criptográfico **SHA-256** que registra cada acción sensible (inicios de sesión, cambios de hallazgos, sincronizaciones Excel, aprobaciones y accesos a datos personales).

---

## 7. Carga y Descarga de Excel (`.xlsx`) y Permisos por Rol

En la barra superior existen dos botones principales vinculados al libro integral:
- **`↓ Descargar Excel`**: Genera un archivo `.xlsx` con las hojas y registros **filtrados estrictamente al alcance del usuario** (por ejemplo, Contratista Gamma solo descarga sus propios trabajadores, documentos, nómina y hallazgos; nunca los de Alfa o Beta).
- **`↑ Cargar Excel (.xlsx)`**: Detecta automáticamente qué registros cambiaron respecto a la base de datos y crea cualquier registro nuevo (nuevos meses, trabajadores, hallazgos o ceses), respetando la separación de funciones por rol:

| Rol | Descargar Excel | Cargar Excel (`.xlsx`) | Qué puede modificar al subir Excel | Restricciones de seguridad |
|---|:---:|:---:|---|---|
| **SUPERADMIN** | Todo | Sí (incremental o reemplazo total) | Todas las hojas (parámetros, empresas, periodos, documentos, nómina y hallazgos) | Acceso total auditado con MFA |
| **COORDINATOR** | Todo | Sí (solo incremental) | Parámetros, empresas, periodos abiertos, documentos, nómina y hallazgos | No puede hacer reemplazo total ni editar periodos cerrados |
| **AUDITOR** | Todo | Sí (solo incremental) | Trabajadores, nómina, documentos, recálculos y hallazgos en empresas/periodos existentes | No edita normativa global ni crea nuevas empresas/periodos |
| **CONTRACTOR_ADMIN** | Solo su empresa | Sí (solo hojas de contratista) | Solo hojas `(contratista)`: `Bases`, `Asistencia`, `Quinta`, `Declarada` de **su propia empresa** en **periodos abiertos** | **Nunca** puede autoaprobar documentos, cerrar hallazgos, alterar contingencias ni editar periodos cerrados o requisitos `NA` |
| **CONTRACTOR_USER** | Solo su empresa | No | Carga individual de evidencias documentales en su portal | Sin carga masiva de Excel |
| **CLIENT_VIEWER** (Statkraft) | Todo (lectura) | No | Ninguna (perfil de solo lectura y supervisión ejecutiva) | Sin permisos de modificación ni carga |
