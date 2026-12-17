"""Master Catalog of the EXACT 17 Document Requirements, PLAME Reports, Validation Criteria, and Applicability Rules."""
from __future__ import annotations

import json
from typing import Any

from app.config import now_iso
from app.db import Database, new_id

# ============================================================================
# EXACT 17 AUTHORIZED DOCUMENT REQUIREMENTS (NEVER ADD MORE WITHOUT SEYSES AUTH)
# ============================================================================
REQUIREMENTS_17: list[dict[str, Any]] = [
    {
        "code": "REQ-01",
        "seq_order": 1,
        "name": "Boleta de Pago",
        "default_periodicity": "Mensual",
        "description": "Boletas de pago individuales o consolidadas con ingresos, descuentos, neto y evidencia complementaria de pago cuando se requiera.",
        "components": ["BOLETA_CONSOLIDADA", "BOLETA_INDIVIDUAL", "EVIDENCIA_PAGO_COMPLEMENTARIA"],
        "cross_refs": ["REQ-04", "REQ-05", "REQ-06", "REQ-07", "REQ-08", "REQ-09"],
    },
    {
        "code": "REQ-02",
        "seq_order": 2,
        "name": "SCTR pensión y salud + Comprobante de pago o MARSH",
        "default_periodicity": "Según cobertura y exigencia contractual",
        "description": "Pólizas SCTR Salud y Pensión, padrón de asegurados, comprobante de pago o evidencia MARSH sujeta a validación contractual.",
        "components": ["SCTR_SALUD", "SCTR_PENSION", "COMPROBANTE_PAGO", "EVIDENCIA_MARSH"],
        "cross_refs": ["REQ-05", "REQ-17"],
    },
    {
        "code": "REQ-03",
        "seq_order": 3,
        "name": "Seguro Vida Ley + Comprobante de pago del mes anterior + Liquidación del mes anterior o MARSH",
        "default_periodicity": "Según cobertura y exigencia contractual",
        "description": "Póliza Seguro Vida Ley vigente, relación de trabajadores, comprobante de pago del mes anterior y liquidación de prima del mes anterior (o evidencia MARSH autorizada).",
        "components": ["POLIZA_VIDA_LEY", "COMPROBANTE_MES_ANTERIOR", "LIQUIDACION_PRIMA_MES_ANTERIOR", "EVIDENCIA_MARSH"],
        "cross_refs": ["REQ-01", "REQ-05", "REQ-07", "REQ-17"],
    },
    {
        "code": "REQ-04",
        "seq_order": 4,
        "name": "Registro de asistencia (tareo)",
        "default_periodicity": "Mensual",
        "description": "Control diario o consolidado de asistencia: jornadas, horas ordinarias, horas extras 25%/35%, nocturnas, faltas, descansos, feriados, vacaciones y subsidios.",
        "components": ["TAREO_MENSUAL_EXCEL", "TAREO_FIRMADO_PDF"],
        "cross_refs": ["REQ-01", "REQ-05", "REQ-07"],
    },
    {
        "code": "REQ-05",
        "seq_order": 5,
        "name": "Contratos, Adendas y alta T-Registro",
        "default_periodicity": "Inicial, ingresos y modificaciones",
        "description": "Contratos laborales según modalidad exigible, adendas de renovación/modificación y constancias de Alta T-Registro (CIR).",
        "components": ["CONTRATO_TRABAJO", "ADENDAS", "ALTA_T_REGISTRO"],
        "cross_refs": ["REQ-01", "REQ-04", "REQ-07", "REQ-09", "REQ-17"],
    },
    {
        "code": "REQ-06",
        "seq_order": 6,
        "name": "Declaración y Pago AFP-ONP-ESSALUD",
        "default_periodicity": "Mensual",
        "description": "Declaraciones previsionales y constancias de pago separadas en grupos AFP, ONP y EsSalud diferenciando obligación calculada, declarada y pagada.",
        "components": ["AFP_DECLARACION", "AFP_PAGO", "ONP_DECLARACION_PAGO", "ESSALUD_DECLARACION_PAGO"],
        "cross_refs": ["REQ-01", "REQ-05", "REQ-07", "REQ-08"],
    },
    {
        "code": "REQ-07",
        "seq_order": 7,
        "name": "PLAME: reportes del R1 al R7, R15 y R17",
        "default_periodicity": "Mensual",
        "description": "Reportes oficiales PLAME R1, R2, R3, R4, R5, R6, R7, R15 y R17 (individuales o consolidado identificable). La declaración no acredita pago.",
        "components": ["R1", "R2", "R3", "R4", "R5", "R6", "R7", "R15", "R17"],
        "cross_refs": ["REQ-01", "REQ-04", "REQ-05", "REQ-06", "REQ-08", "REQ-16"],
    },
    {
        "code": "REQ-08",
        "seq_order": 8,
        "name": "PDT 601",
        "default_periodicity": "Mensual, según definición contractual",
        "description": "Declaración PDT 601, constancia de presentación (número de orden, original/sustitutoria/rectificatoria) y constancia de pago asociada cuando corresponda.",
        "components": ["DECLARACION_PDT601", "CONSTANCIA_PRESENTACION", "CONSTANCIA_PAGO_PDT601"],
        "cross_refs": ["REQ-07", "REQ-06", "REQ-01"],
    },
    {
        "code": "REQ-09",
        "seq_order": 9,
        "name": "Constancia REMYPE",
        "default_periodicity": "Inicial y actualización",
        "description": "Constancia registral REMYPE (micro/pequeña empresa). El régimen laboral especial se evalúa individualmente por trabajador y fecha de ingreso.",
        "components": ["CONSTANCIA_REMYPE"],
        "cross_refs": ["REQ-01", "REQ-05", "REQ-12", "REQ-13", "REQ-14", "REQ-15"],
    },
    {
        "code": "REQ-10",
        "seq_order": 10,
        "name": "Copia de pago de SENCICO",
        "default_periodicity": "Según aplicabilidad y periodo exigible",
        "description": "Declaración y comprobante de pago de la contribución SENCICO cuando aplique por actividad económica (no se calcula automáticamente sobre la nómina).",
        "components": ["DECLARACION_SENCICO", "CONSTANCIA_PAGO_SENCICO"],
        "cross_refs": [],
    },
    {
        "code": "REQ-11",
        "seq_order": 11,
        "name": "Copia de pago de CONAFOVICER",
        "default_periodicity": "Según aplicabilidad y periodo exigible",
        "description": "Detalle de trabajadores comprendidos en construcción civil, retención efectuada y constancia de pago CONAFOVICER.",
        "components": ["DETALLE_RETENCION_CONAFOVICER", "CONSTANCIA_PAGO_CONAFOVICER"],
        "cross_refs": ["REQ-01", "REQ-04", "REQ-05"],
    },
    {
        "code": "REQ-12",
        "seq_order": 12,
        "name": "Cálculo y comprobante de pago de Utilidades",
        "default_periodicity": "Anual, cuando corresponda",
        "description": "Hoja de distribución de utilidades (incluyendo cesados con derecho) y comprobantes de pago. Requiere base económica acreditada.",
        "components": ["CALCULO_UTILIDADES", "COMPROBANTE_PAGO_UTILIDADES"],
        "cross_refs": ["REQ-01", "REQ-04", "REQ-05", "REQ-07", "REQ-09", "REQ-15"],
    },
    {
        "code": "REQ-13",
        "seq_order": 13,
        "name": "Cálculo, carta de depósito y comprobante de pago de CTS",
        "default_periodicity": "Semestral, cuando corresponda",
        "description": "Hoja de cálculo CTS, carta de depósito entregada al trabajador y constancia bancaria de depósito.",
        "components": ["CALCULO_CTS", "CARTA_DEPOSITO_CTS", "COMPROBANTE_PAGO_CTS"],
        "cross_refs": ["REQ-01", "REQ-04", "REQ-05", "REQ-07", "REQ-09", "REQ-14"],
    },
    {
        "code": "REQ-14",
        "seq_order": 14,
        "name": "Cálculo de Gratificación + comprobante de depósito",
        "default_periodicity": "Semestral, cuando corresponda",
        "description": "Cálculo de gratificación legal, bonificación extraordinaria aplicable y comprobante de abono.",
        "components": ["CALCULO_GRATIFICACION", "COMPROBANTE_DEPOSITO_GRATIFICACION"],
        "cross_refs": ["REQ-01", "REQ-04", "REQ-05", "REQ-07", "REQ-09"],
    },
    {
        "code": "REQ-15",
        "seq_order": 15,
        "name": "Liquidación",
        "default_periodicity": "Por cese",
        "description": "Liquidación de Beneficios Sociales (CTS trunca, gratificación trunca, vacaciones truncas/pendientes, bonificación extraordinaria) y evidencia de pago.",
        "components": ["HOJA_LIQUIDACION_BS", "COMPROBANTE_PAGO_LIQUIDACION"],
        "cross_refs": ["REQ-01", "REQ-04", "REQ-05", "REQ-07", "REQ-09", "REQ-13", "REQ-14", "REQ-16"],
    },
    {
        "code": "REQ-16",
        "seq_order": 16,
        "name": "Baja T-Registro",
        "default_periodicity": "Por cese",
        "description": "Constancia de Baja en T-Registro (CIR) con fecha de cese, motivo y verificación de oportunidad.",
        "components": ["CONSTANCIA_BAJA_T_REGISTRO"],
        "cross_refs": ["REQ-05", "REQ-07", "REQ-15", "REQ-17"],
    },
    {
        "code": "REQ-17",
        "seq_order": 17,
        "name": "Destaque o Correo emitido por la Empresa",
        "default_periodicity": "Inicial y modificaciones",
        "description": "Comunicación formal o carta de destaque de personal asignado al proyecto/centro de trabajo (no sustituye contrato ni alta T-Registro).",
        "components": ["CARTA_DESTAQUE", "CORREO_ASIGNACION_RETIRO"],
        "cross_refs": ["REQ-02", "REQ-03", "REQ-04", "REQ-05", "REQ-16"],
    },
]

# Configurable PLAME Reports Catalog (sub-components of REQ-07, pending verification against official SEYSES samples)
PLAME_REPORTS_CATALOG: list[dict[str, Any]] = [
    {"code": "R1", "official_name": "Reporte PLAME R01 – Datos de Ingresos, Tributos y Aportes (Configurable)", "version": "PDT PLAME Ref.", "purpose": "Verificación de información consolidada declarada (sujeto a contraste con plantilla oficial SEYSES).", "available_fields": ["ruc", "periodo", "trabajadores_declarados", "ingresos", "tributos"], "info_type": "CONSOLIDADO", "associated_controls": ["VAL-07-01"], "official_source": "SUNAT PDT PLAME (verificar contra muestra SEYSES)"},
    {"code": "R2", "official_name": "Reporte PLAME R02 – Relación de Trabajadores y Prestadores (Configurable)", "version": "PDT PLAME Ref.", "purpose": "Identificación de trabajadores declarados en el periodo tributario.", "available_fields": ["dni", "apellidos_nombres", "situacion", "regimen"], "info_type": "NOMINA", "associated_controls": ["VAL-07-01", "VAL-07-02"], "official_source": "SUNAT PDT PLAME (verificar contra muestra SEYSES)"},
    {"code": "R3", "official_name": "Reporte PLAME R03 – Detalle de Declaración por Trabajador (Configurable)", "version": "PDT PLAME Ref.", "purpose": "Detalle de días laborados, no laborados, subsidiados e ingresos/descuentos.", "available_fields": ["dni", "dias_laborados", "dias_no_laborados", "dias_subsidiados", "ingresos", "descuentos"], "info_type": "DETALLE_TRABAJADOR", "associated_controls": ["VAL-07-02"], "official_source": "SUNAT PDT PLAME (verificar contra muestra SEYSES)"},
    {"code": "R4", "official_name": "Reporte PLAME R04 – Bases Imponibles y Tributos (Configurable)", "version": "PDT PLAME Ref.", "purpose": "Contraste de bases imponibles de EsSalud, ONP y Quinta Categoría.", "available_fields": ["base_essalud", "base_onp", "retencion_5ta"], "info_type": "TRIBUTARIO", "associated_controls": ["VAL-07-03"], "official_source": "SUNAT PDT PLAME (verificar contra muestra SEYSES)"},
    {"code": "R5", "official_name": "Reporte PLAME R05 – Aportes y Contribuciones Declaradas (Configurable)", "version": "PDT PLAME Ref.", "purpose": "Verificación de aportes de seguridad social y contribuciones declaradas.", "available_fields": ["essalud_declarado", "onp_declarado", "sctr_essalud"], "info_type": "APORTES", "associated_controls": ["VAL-07-03"], "official_source": "SUNAT PDT PLAME (verificar contra muestra SEYSES)"},
    {"code": "R6", "official_name": "Reporte PLAME R06 – Jornada y Horas Declaradas (Configurable)", "version": "PDT PLAME Ref.", "purpose": "Cruce de jornadas ordinarias y sobretiempo frente al tareo.", "available_fields": ["dni", "horas_ordinarias", "horas_sobretiempo"], "info_type": "JORNADA", "associated_controls": ["VAL-07-02"], "official_source": "SUNAT PDT PLAME (verificar contra muestra SEYSES)"},
    {"code": "R7", "official_name": "Reporte PLAME R07 – Suspensión de Labores y Subsidios (Configurable)", "version": "PDT PLAME Ref.", "purpose": "Verificación de licencias, descansos médicos y días subsidiados.", "available_fields": ["dni", "tipo_suspension", "dias_subsidiados"], "info_type": "SUSPENSIONES", "associated_controls": ["VAL-07-02"], "official_source": "SUNAT PDT PLAME (verificar contra muestra SEYSES)"},
    {"code": "R15", "official_name": "Reporte PLAME R15 – Resumen de Conceptos Remunerativos (Configurable)", "version": "PDT PLAME Ref.", "purpose": "Validación de codificación de conceptos remunerativos y no remunerativos.", "available_fields": ["codigo_concepto", "descripcion", "monto_total"], "info_type": "CONCEPTOS", "associated_controls": ["VAL-07-03"], "official_source": "SUNAT PDT PLAME (verificar contra muestra SEYSES)"},
    {"code": "R17", "official_name": "Reporte PLAME R17 – Reporte Complementario de Control (Configurable)", "version": "PDT PLAME Ref.", "purpose": "Control complementario según estructura oficial suministrada por SEYSES.", "available_fields": ["ruc", "periodo", "detalle_control"], "info_type": "CONTROL", "associated_controls": ["VAL-07-01"], "official_source": "SUNAT PDT PLAME (verificar contra muestra SEYSES)"},
]

# Initial SEYSES Internal Validation Matrix (strictly attached to REQ-01..REQ-17)
INITIAL_VALIDATION_CRITERIA: list[dict[str, Any]] = [
    ("REQ-01", "VAL-01-01", "Remuneraciones", "Remuneración Mínima Vital", "Remuneración básica >= RMV", "Verificar que el haber básico mensual no sea inferior a la RMV vigente proporcional a los días laborados.", "REQ-01 Boleta", "REQ-05 Contrato", "D.S. N.° 006-2024-TR / Art. 24 Const.", "TODOS", "MENSUAL", "CALCULO", "Comparación haber básico vs RMV proporcional", "basico >= RMV * (dias/30)", "Boleta de pago", "ALTO", 1),
    ("REQ-01", "VAL-01-02", "Remuneraciones", "Asignación Familiar", "Pago del 10% de la RMV", "Validar pago completo de asignación familiar a trabajadores con carga familiar acreditada.", "REQ-01 Boleta", "REQ-05 Contrato", "Ley N.° 25129 y D.S. N.° 035-90-TR", "REGIMEN_GENERAL", "MENSUAL", "CALCULO", "10% de la RMV vigente", "asig_fam = RMV * 0.10", "Boleta de pago", "ALTO", 1),
    ("REQ-01", "VAL-01-03", "Remuneraciones", "Horas Extras 25% y 35%", "Recálculo de sobretiempo", "Recalcular horas extras al 25% (2 primeras horas) y 35% (siguientes) cruzando con tareo.", "REQ-01 Boleta", "REQ-04 Tareo", "D.S. N.° 007-2002-TR Art. 10", "TODOS", "MENSUAL", "CRUCE", "Valor hora * 1.25 / 1.35 * horas", "HE25 = (Rem/240)*1.25*h25; HE35 = (Rem/240)*1.35*h35", "Boleta + Tareo", "ALTO", 1),
    ("REQ-01", "VAL-01-04", "Remuneraciones", "Acreditación de Pago de Nómina", "Evidencia de abono efectivo", "La boleta sola no acredita pago efectivo; validar evidencia bancaria/abono cuando sea exigible.", "REQ-01 Boleta", "Constancia abono", "D.S. N.° 001-98-TR", "TODOS", "MENSUAL", "DOCUMENTAL", "Verificación de abono acreditado", "pago_acreditado == True", "Boleta + constancia bancaria", "MEDIO", 0),
    ("REQ-02", "VAL-02-01", "Seguridad Social / Seguros", "SCTR Salud y Pensión Vigente", "Cobertura SCTR activa para actividades de riesgo", "Verificar póliza SCTR Salud y Pensión vigente, padrón completo de trabajadores expuestos y comprobante de pago o MARSH validado.", "REQ-02 SCTR", "REQ-17 Destaque / REQ-05 Alta", "Ley N.° 26790 / D.S. N.° 003-98-SA", "TODOS", "MENSUAL", "CRUCE", "Cruce padrón SCTR vs personal destacado", "cobertura_sctr == 100% personal riesgo", "Póliza Salud + Pensión + Pago / MARSH", "CRITICO", 1),
    ("REQ-02", "VAL-02-02", "Seguridad Social / Seguros", "Validación Evidencia MARSH", "Revisión contractual de constancia MARSH", "Confirmar que el documento MARSH cumple criterios contractuales aprobados antes de aceptar sustitución.", "REQ-02 MARSH", "Contrato de servicio", "Condiciones contractuales Statkraft/SEYSES", "TODOS", "MENSUAL", "DOCUMENTAL", "Revisión técnica de alcance MARSH", "marsh_validated == True", "Certificado MARSH completo", "MEDIO", 0),
    ("REQ-03", "VAL-03-01", "Seguros Obligatorios", "Seguro Vida Ley y Continuidad", "Póliza vigente + pago y liquidación prima mes anterior", "Verificar póliza Vida Ley desde el primer día, liquidación de prima mes anterior (distinta a REQ-15) y pago.", "REQ-03 Vida Ley", "REQ-05 Alta / REQ-17 Destaque", "D.L. N.° 688 / D.U. N.° 044-2019", "TODOS", "MENSUAL", "CRUCE", "Cruce asegurados Vida Ley vs padrón activo", "trabajadores_activos subset asegurados", "Póliza + Liquidación prima + Pago", "ALTO", 1),
    ("REQ-04", "VAL-04-01", "Jornada y Asistencia", "Integridad del Registro de Asistencia", "Consistencia tareo vs boleta y PLAME", "Contrastar días laborados, faltas, subsidios y horas extras registradas en tareo frente a boleta y PLAME.", "REQ-04 Tareo", "REQ-01 Boleta / REQ-07 PLAME", "D.S. N.° 004-2006-TR", "TODOS", "MENSUAL", "CRUCE", "Diferencia días y horas tareo vs boleta", "dias_tareo == dias_boleta", "Tareo consolidado", "ALTO", 1),
    ("REQ-05", "VAL-05-01", "Formalización Laboral", "Contratos, Adendas y Alta T-Registro", "Registro oportuno y consistencia salarial", "Validar existencia de Alta T-Registro, vigencia contractual y coincidencia entre sueldo pactado y boleta.", "REQ-05 Contrato/Alta", "REQ-01 Boleta / REQ-17 Destaque", "D.S. N.° 003-97-TR / D.S. N.° 018-2007-TR", "TODOS", "INICIAL", "CRUCE", "Cruce padrón activo vs Alta T-Registro", "trabajador_sin_alta == 0", "Contrato + CIR Alta T-Registro", "CRITICO", 1),
    ("REQ-06", "VAL-06-01", "Obligaciones Previsionales", "Aportes AFP (Calculado vs Declarado vs Pagado)", "Integridad de declaración y pago AFP", "Separar obligación calculada, declarada y pagada AFP (obligatorio, comisión y prima) sin duplicar contingencia.", "REQ-06 AFP", "REQ-01 Boleta / REQ-07 PLAME", "D.S. N.° 054-97-EF", "TODOS", "MENSUAL", "CALCULO", "Recálculo AFP vs AFPnet declarado vs ticket pago", "diff_calc = recalc - decl; diff_pago = recalc - pagado", "Planilla AFPnet + Ticket de pago", "ALTO", 1),
    ("REQ-06", "VAL-06-02", "Obligaciones Previsionales", "Retención y Pago ONP (13%)", "Consistencia ONP declarada y pagada", "Validar retención del 13% a afiliados SNP, declaración en PLAME/PDT y constancia de pago.", "REQ-06 ONP", "REQ-01 Boleta / REQ-07 PLAME", "D.L. N.° 19990", "TODOS", "MENSUAL", "CALCULO", "Base imponible * 13%", "onp = base * 0.13", "Constancia declaración + pago SUNAT", "ALTO", 1),
    ("REQ-06", "VAL-06-03", "Seguridad Social", "Aporte Empleador EsSalud (9%)", "Cálculo, declaración y pago EsSalud", "Validar aporte del 9% sobre remuneración asegurable (mínimo RMV) y pago acreditado.", "REQ-06 EsSalud", "REQ-01 Boleta / REQ-07 PLAME", "Ley N.° 26790", "TODOS", "MENSUAL", "CALCULO", "max(base, RMV) * 9%", "essalud = max(base, RMV) * 0.09", "PLAME + NPS/Constancia pago", "ALTO", 1),
    ("REQ-07", "VAL-07-01", "Declaración Tributario-Laboral", "Completitud Reportes PLAME (R1-R7, R15, R17)", "Verificación de los 9 reportes requeridos", "Comprobar presentación íntegra de reportes R1 a R7, R15 y R17 para el periodo tributario.", "REQ-07 PLAME", "REQ-08 PDT 601", "R.S. N.° 183-2011/SUNAT", "TODOS", "MENSUAL", "DOCUMENTAL", "Conteo de componentes R1-R7, R15, R17", "componentes_presentados == 9", "Reportes PLAME PDF/ZIP", "MEDIO", 1),
    ("REQ-07", "VAL-07-02", "Declaración Tributario-Laboral", "Cruce PLAME vs Boletas y Padrón", "Consistencia de trabajadores, días e ingresos", "Identificar trabajadores omitidos en PLAME y diferencias de ingresos o días frente a boletas y tareo.", "REQ-07 PLAME", "REQ-01 Boleta / REQ-04 Tareo", "D.S. N.° 018-2007-TR", "TODOS", "MENSUAL", "CRUCE", "Comparación DNI, días e ingresos", "ingresos_plame == ingresos_boleta", "R02 / R03 PLAME + Boletas", "ALTO", 1),
    ("REQ-08", "VAL-08-01", "Declaración Tributario-Laboral", "Consistencia PDT 601 con PLAME", "Validación sin duplicidad de contingencias", "Verificar RUC, periodo, número de orden, original/rectificatoria y consistencia con PLAME sin duplicar hallazgos.", "REQ-08 PDT 601", "REQ-07 PLAME", "Normativa SUNAT PDT 601", "TODOS", "MENSUAL", "CRUCE", "Cruce totales tributos PDT 601 vs PLAME", "totales_pdt601 == totales_plame", "Constancia PDT 601", "MEDIO", 0),
    ("REQ-09", "VAL-09-01", "Régimen Laboral Especial", "Aplicabilidad Individual REMYPE", "Evaluación por trabajador y derechos adquiridos", "Verificar vigencia REMYPE y que no se recorten beneficios a trabajadores ingresados antes de la inscripción o excluidos.", "REQ-09 REMYPE", "REQ-05 Contrato / REQ-13 / REQ-14", "D.S. N.° 013-2013-PRODUCE", "REMYPE", "INICIAL", "CRUCE", "Fecha ingreso trabajador vs fecha registro REMYPE", "hire_date >= remype_reg_date", "Constancia REMYPE + Alta T-Registro", "ALTO", 0),
    ("REQ-10", "VAL-10-01", "Contribuciones Sectoriales", "Verificación de Aplicabilidad y Pago SENCICO", "Contribución por actividad de construcción", "Evaluar aplicabilidad según CIIU/actividad; validar base acreditada y pago (no calcular sobre nómina).", "REQ-10 SENCICO", "Ficha RUC / Facturación acreditada", "D.L. N.° 147 / Ley N.° 26485", "CONSTRUCCION", "MENSUAL", "DOCUMENTAL", "Revisión base acreditada * 0.2%", "pago_sencico == base_acreditada * 0.002", "Declaración y constancia SENCICO", "MEDIO", 0),
    ("REQ-11", "VAL-11-01", "Contribuciones Sectoriales", "Retención y Pago CONAFOVICER (2%)", "Aporte construcción civil", "Verificar retención del 2% sobre jornal básico de trabajadores comprendidos en construcción civil y pago.", "REQ-11 CONAFOVICER", "REQ-01 Boleta / REQ-04 Tareo", "R.S. N.° 001-95-MTC", "CONSTRUCCION_CIVIL", "MENSUAL", "CALCULO", "Jornal básico * 2%", "conafovicer = basico_cc * 0.02", "Boletas + Voucher CONAFOVICER", "ALTO", 0),
    ("REQ-12", "VAL-12-01", "Beneficios Sociales", "Distribución y Pago de Utilidades", "Cálculo 50% días / 50% remuneraciones", "Verificar aplicabilidad anual, base acreditada de renta neta, inclusión de cesados y comprobantes de pago.", "REQ-12 Utilidades", "REQ-01 / REQ-04 / REQ-15", "D.L. N.° 892", "REGIMEN_GENERAL", "ANUAL", "CALCULO", "Distribución proporcional con base acreditada", "pago_util == calculo_acreditado", "Hoja de liquidación + Comprobante", "ALTO", 0),
    ("REQ-13", "VAL-13-01", "Beneficios Sociales", "Cálculo y Depósito CTS", "Remuneración computable + 1/6 gratificación", "Recalcular CTS semestral (incluyendo asignación familiar y 1/6 gratificación), validar carta de depósito y plazo.", "REQ-13 CTS", "REQ-01 / REQ-09 / REQ-14", "D.S. N.° 001-97-TR", "TODOS", "SEMESTRAL", "CALCULO", "(Rem_comp + 1/6 Grati) / 12 * meses", "cts = (rem_comp + grati/6) * meses / 12", "Cálculo + Carta + Constancia bancaria", "ALTO", 1),
    ("REQ-14", "VAL-14-01", "Beneficios Sociales", "Cálculo Gratificación + Bonificación Extraordinaria", "Conceptos computables y pago oportuno", "Recalcular gratificación semestral y bonificación extraordinaria (9% EsSalud / 6.75% EPS) verificando plazo legal.", "REQ-14 Gratificación", "REQ-01 / REQ-04 / REQ-09", "Ley N.° 27735 / Ley N.° 30334", "TODOS", "SEMESTRAL", "CALCULO", "(Rem_comp / 6 * meses) * (1 + bonif)", "total = grati + (grati * 0.09)", "Cálculo + Comprobante de abono", "ALTO", 1),
    ("REQ-15", "VAL-15-01", "Beneficios Sociales (Cese)", "Recálculo Integral de Liquidación de Beneficios Sociales", "CTS trunca, gratificación trunca, vacaciones truncas/pendientes", "Comparar hoja de liquidación presentada contra recálculo SEYSES y verificar acreditación de pago dentro de 48h.", "REQ-15 Liquidación", "REQ-01 / REQ-05 / REQ-09 / REQ-16", "D.S. N.° 001-97-TR / D.L. N.° 713 / Ley 27735", "TODOS", "POR_CESE", "CALCULO", "Suma truncos + pendientes - descuentos", "neto_recalc - neto_decl", "Hoja de liquidación + Constancia pago", "ALTO", 1),
    ("REQ-16", "VAL-16-01", "Formalización Laboral (Cese)", "Oportunidad y Consistencia de Baja T-Registro", "Cruce fecha de cese vs Liquidación y PLAME", "Verificar registro de baja T-Registro dentro del plazo legal y coincidencia exacta de fecha de cese con REQ-15.", "REQ-16 Baja T-Registro", "REQ-15 Liquidación / REQ-07 PLAME", "D.S. N.° 018-2007-TR", "TODOS", "POR_CESE", "CRUCE", "Comparación fecha cese liquidación vs CIR baja", "fecha_baja == fecha_cese", "CIR Baja T-Registro", "ALTO", 1),
    ("REQ-17", "VAL-17-01", "Control de Personal Destacado", "Consistencia de Destaque vs Padrón y Coberturas", "Personal destacado con Alta T-Registro, SCTR y Vida Ley", "Cruzar lista de trabajadores destacados contra REQ-02, REQ-03 y REQ-05; detectar personal no registrado.", "REQ-17 Destaque", "REQ-02 / REQ-03 / REQ-05 / REQ-16", "Ley N.° 29245 / Estándar Statkraft", "TODOS", "MENSUAL", "CRUCE", "Cruce DNI destacado vs Alta/SCTR/Vida Ley", "destacados subset (alta ∩ sctr ∩ vidaley)", "Carta/Correo de destaque", "CRITICO", 1),
]

# ============================================================================
# EXACT 27 ECONOMIC PAYROLL VALIDATION CONCEPTS (BASE FOR % CUMPLIMIENTO LABORAL)
# Note: Insurance policies (SCTR salud, SCTR pensión, Vida Ley) are audited under REQ-02/REQ-03
# and intentionally excluded from the payroll calculation matrix.
# Formula: % Cumplimiento Laboral = (Evaluaciones conformes / (Trabajadores × 27 conceptos)) × 100
# ============================================================================
EXCLUDED_POLICY_CONCEPTS: set[str] = {"sctr salud", "sctr pensión", "sctr pension", "vida ley"}

ECONOMIC_CONCEPTS_PAYROLL: list[dict[str, Any]] = [
    {"seq": 1,  "code": "ECON-01", "excel_name": "Sueldo",              "name": "Sueldo",                         "nature": "Ingreso",      "kpi_flag": "Sí", "req": "REQ-01", "legal": "D.S. N.° 003-97-TR / D.S. N.° 006-2024-TR", "crit": "ALTO"},
    {"seq": 2,  "code": "ECON-02", "excel_name": "Asignación familiar", "name": "Asignación familiar",            "nature": "Ingreso",      "kpi_flag": "Sí", "req": "REQ-01", "legal": "Ley N.° 25129 y D.S. N.° 035-90-TR",         "crit": "ALTO"},
    {"seq": 3,  "code": "ECON-03", "excel_name": "Bono regular",        "name": "Bono regular",                   "nature": "Ingreso",      "kpi_flag": "Sí", "req": "REQ-01", "legal": "D.S. N.° 003-97-TR Art. 6",                  "crit": "MEDIO"},
    {"seq": 4,  "code": "ECON-04", "excel_name": "HE 25%",              "name": "HE 25%",                         "nature": "Ingreso",      "kpi_flag": "Sí", "req": "REQ-01", "legal": "D.S. N.° 007-2002-TR Art. 10",               "crit": "ALTO"},
    {"seq": 5,  "code": "ECON-05", "excel_name": "HE 35%",              "name": "HE 35%",                         "nature": "Ingreso",      "kpi_flag": "Sí", "req": "REQ-01", "legal": "D.S. N.° 007-2002-TR Art. 10",               "crit": "ALTO"},
    {"seq": 6,  "code": "ECON-06", "excel_name": "HE 100%",             "name": "HE 100%",                        "nature": "Ingreso",      "kpi_flag": "Sí", "req": "REQ-01", "legal": "D.L. N.° 713 Art. 3 / D.S. N.° 007-2002-TR", "crit": "ALTO"},
    {"seq": 7,  "code": "ECON-07", "excel_name": "Feriado",             "name": "Feriado",                        "nature": "Ingreso",      "kpi_flag": "Sí", "req": "REQ-01", "legal": "D.L. N.° 713 Art. 9",                        "crit": "ALTO"},
    {"seq": 8,  "code": "ECON-08", "excel_name": "Vacaciones",          "name": "Vacaciones",                     "nature": "Ingreso",      "kpi_flag": "Sí", "req": "REQ-01", "legal": "D.L. N.° 713",                               "crit": "ALTO"},
    {"seq": 9,  "code": "ECON-09", "excel_name": "Descanso médico",     "name": "Descanso médico",                "nature": "Ingreso",      "kpi_flag": "Sí", "req": "REQ-01", "legal": "Ley N.° 26790 Art. 12",                      "crit": "MEDIO"},
    {"seq": 10, "code": "ECON-10", "excel_name": "Lic. paternidad",     "name": "Licencia de paternidad",         "nature": "Ingreso",      "kpi_flag": "Sí", "req": "REQ-01", "legal": "Ley N.° 29409 / Ley N.° 30807",              "crit": "MEDIO"},
    {"seq": 11, "code": "ECON-11", "excel_name": "Lic. grave",          "name": "Licencia por enfermedad grave",  "nature": "Ingreso",      "kpi_flag": "Sí", "req": "REQ-01", "legal": "Ley N.° 30012",                              "crit": "MEDIO"},
    {"seq": 12, "code": "ECON-12", "excel_name": "Lic. fallecimiento",  "name": "Licencia por fallecimiento",     "nature": "Ingreso",      "kpi_flag": "Sí", "req": "REQ-01", "legal": "Ley N.° 31602",                              "crit": "MEDIO"},
    {"seq": 13, "code": "ECON-13", "excel_name": "Bono extraordinario", "name": "Bono extraordinario",            "nature": "Ingreso",      "kpi_flag": "Sí", "req": "REQ-01", "legal": "D.S. N.° 001-97-TR Art. 19",                 "crit": "BAJO"},
    {"seq": 14, "code": "ECON-14", "excel_name": "Movilidad",           "name": "Movilidad",                      "nature": "Ingreso",      "kpi_flag": "Sí", "req": "REQ-01", "legal": "D.S. N.° 001-97-TR Art. 19 inc. e)",         "crit": "BAJO"},
    {"seq": 15, "code": "ECON-15", "excel_name": "Sub. acc. laboral",   "name": "Subsidio accidente laboral",     "nature": "Ingreso",      "kpi_flag": "Sí", "req": "REQ-01", "legal": "Ley N.° 26790 / D.S. N.° 003-98-SA",         "crit": "ALTO"},
    {"seq": 16, "code": "ECON-16", "excel_name": "Sub. acc. común",     "name": "Subsidio accidente común",       "nature": "Ingreso",      "kpi_flag": "Sí", "req": "REQ-01", "legal": "Ley N.° 26790",                              "crit": "ALTO"},
    {"seq": 17, "code": "ECON-17", "excel_name": "Sub. enfermedad",     "name": "Subsidio enfermedad",            "nature": "Ingreso",      "kpi_flag": "Sí", "req": "REQ-01", "legal": "Ley N.° 26790 Art. 12",                      "crit": "ALTO"},
    {"seq": 18, "code": "ECON-18", "excel_name": "Sub. maternidad",     "name": "Subsidio maternidad",            "nature": "Ingreso",      "kpi_flag": "Sí", "req": "REQ-01", "legal": "Ley N.° 26790 / Ley N.° 26644",              "crit": "ALTO"},
    {"seq": 19, "code": "ECON-19", "excel_name": "Tardanzas",           "name": "Tardanzas",                      "nature": "Descuento",    "kpi_flag": "Sí", "req": "REQ-04", "legal": "D.S. N.° 004-2006-TR",                       "crit": "MEDIO"},
    {"seq": 20, "code": "ECON-20", "excel_name": "Otros descuentos",    "name": "Otros descuentos",               "nature": "Descuento",    "kpi_flag": "Sí", "req": "REQ-01", "legal": "D.S. N.° 001-98-TR",                         "crit": "MEDIO"},
    {"seq": 21, "code": "ECON-21", "excel_name": "AFP fondo",           "name": "AFP fondo",                      "nature": "Descuento",    "kpi_flag": "Sí", "req": "REQ-06", "legal": "D.S. N.° 054-97-EF",                         "crit": "ALTO"},
    {"seq": 22, "code": "ECON-22", "excel_name": "AFP seguro",          "name": "AFP seguro",                     "nature": "Descuento",    "kpi_flag": "Sí", "req": "REQ-06", "legal": "D.S. N.° 054-97-EF",                         "crit": "ALTO"},
    {"seq": 23, "code": "ECON-23", "excel_name": "AFP comisión",        "name": "AFP comisión",                   "nature": "Descuento",    "kpi_flag": "Sí", "req": "REQ-06", "legal": "D.S. N.° 054-97-EF",                         "crit": "ALTO"},
    {"seq": 24, "code": "ECON-24", "excel_name": "ONP",                 "name": "ONP",                            "nature": "Descuento",    "kpi_flag": "Sí", "req": "REQ-06", "legal": "D.L. N.° 19990 / Ley N.° 26504",             "crit": "ALTO"},
    {"seq": 25, "code": "ECON-25", "excel_name": "Quinta categoría",    "name": "Quinta categoría",               "nature": "Descuento",    "kpi_flag": "Sí", "req": "REQ-07", "legal": "D.S. N.° 179-2004-EF Art. 34",               "crit": "MEDIO"},
    {"seq": 26, "code": "ECON-26", "excel_name": "EsSalud",             "name": "EsSalud",                        "nature": "Aporte",       "kpi_flag": "Sí", "req": "REQ-06", "legal": "Ley N.° 26790 Art. 6",                       "crit": "ALTO"},
    {"seq": 27, "code": "ECON-27", "excel_name": "Depósito bancario",   "name": "Depósito bancario",              "nature": "Conciliación", "kpi_flag": "Sí", "req": "REQ-01", "legal": "D.S. N.° 001-98-TR (Conciliación bancaria)", "crit": "CRITICO"},
]
# Backwards-compatible alias
ECONOMIC_CONCEPTS_30 = ECONOMIC_CONCEPTS_PAYROLL

ECONOMIC_CONCEPT_BY_CODE: dict[str, dict[str, Any]] = {c["code"]: c for c in ECONOMIC_CONCEPTS_PAYROLL}
ECONOMIC_CONCEPT_BY_NAME: dict[str, dict[str, Any]] = {}
for _ec in ECONOMIC_CONCEPTS_PAYROLL:
    ECONOMIC_CONCEPT_BY_NAME[_ec["excel_name"].strip().lower()] = _ec
    ECONOMIC_CONCEPT_BY_NAME[_ec["name"].strip().lower()] = _ec

# Initial Normative Parameters (Peruvian Labor Law — verified statutory bases + demo flags where applicable for 2027)
INITIAL_NORMATIVE_PARAMETERS: list[dict[str, Any]] = [
    ("RMV", "Remuneración Mínima Vital (RMV)", "Remuneraciones", "1130.00", "PEN", "D.S. N.° 006-2024-TR (vigente desde 01/01/2025; referencial para demo 2027)", "MTPE / El Peruano", "2025-01-01", None, "2.0", 1, 0),
    ("ASIG_FAM_PCT", "Asignación Familiar (% sobre RMV)", "Remuneraciones", "10.00", "PORCENTAJE", "Ley N.° 25129 y D.S. N.° 035-90-TR", "MTPE", "1990-06-07", None, "1.0", 1, 0),
    ("HE_25_FACTOR", "Recargo Horas Extras (2 primeras horas)", "Jornada", "25.00", "PORCENTAJE", "D.S. N.° 007-2002-TR Art. 10", "TUO Ley de Jornada de Trabajo", "2002-07-04", None, "1.0", 1, 0),
    ("HE_35_FACTOR", "Recargo Horas Extras (a partir de la 3ra hora)", "Jornada", "35.00", "PORCENTAJE", "D.S. N.° 007-2002-TR Art. 10", "TUO Ley de Jornada de Trabajo", "2002-07-04", None, "1.0", 1, 0),
    ("NOCTURNA_PCT", "Sobretasa Remuneración Mínima Nocturna", "Jornada", "35.00", "PORCENTAJE", "D.S. N.° 007-2002-TR Art. 8", "TUO Ley de Jornada de Trabajo", "2002-07-04", None, "1.0", 1, 0),
    ("ONP_TASA", "Tasa Aporte Obligatorio ONP (SNP)", "Previsional", "13.00", "PORCENTAJE", "D.L. N.° 19990 / Ley N.° 26504", "ONP / SUNAT", "1995-07-18", None, "1.0", 1, 0),
    ("ESSALUD_TASA", "Tasa Aporte Empleador EsSalud", "Seguridad Social", "9.00", "PORCENTAJE", "Ley N.° 26790 Art. 6", "EsSalud / SUNAT", "1997-05-17", None, "1.0", 1, 0),
    ("AFP_OBLIG_TASA", "Aporte Obligatorio Fondo AFP", "Previsional", "10.00", "PORCENTAJE", "D.S. N.° 054-97-EF", "SBS", "1997-05-14", None, "1.0", 1, 0),
    ("AFP_PRIMA_SEGURO", "Prima de Seguro AFP (Referencial Demo 2027)", "Previsional", "1.70", "PORCENTAJE", "Parámetro referencial SBS para simulación demo 2027 (verificar prima vigente)", "SBS (Demo 2027)", "2027-01-01", "2027-12-31", "1.0-demo", 1, 1),
    ("AFP_COMISION_FLUJO", "Comisión AFP sobre Flujo (Referencial Demo 2027)", "Previsional", "1.55", "PORCENTAJE", "Parámetro referencial SBS para simulación demo 2027 (verificar comisión vigente)", "SBS (Demo 2027)", "2027-01-01", "2027-12-31", "1.0-demo", 1, 1),
    ("UIT_VALOR", "Unidad Impositiva Tributaria (Referencial Demo 2027)", "Tributario", "5350.00", "PEN", "Valor referencial D.S. N.° 260-2024-EF (S/ 5,350 en 2025; actualizar con D.S. 2027 oficial)", "MEF (Referencial)", "2025-01-01", None, "1.0-ref", 1, 1),
    ("BONIF_EXTRA_ESSALUD", "Bonificación Extraordinaria Gratificación (EsSalud)", "Beneficios Sociales", "9.00", "PORCENTAJE", "Ley N.° 30334", "MTPE", "2015-06-24", None, "1.0", 1, 0),
    ("VACACIONES_GRAL_DIAS", "Días de Vacaciones Anuales – Régimen General", "Beneficios Sociales", "30", "DIAS", "D.L. N.° 713", "MTPE", "1991-11-08", None, "1.0", 1, 0),
    ("VACACIONES_REMYPE_DIAS", "Días de Vacaciones Anuales – REMYPE", "Beneficios Sociales", "15", "DIAS", "D.S. N.° 013-2013-PRODUCE", "MTPE / PRODUCE", "2013-12-28", None, "1.0", 1, 0),
    ("CTS_REMYPE_PEQ_FACTOR", "Factor CTS – Pequeña Empresa REMYPE (15 remuneraciones diarias/año)", "Beneficios Sociales", "0.50", "FACTOR", "D.S. N.° 013-2013-PRODUCE Art. 50", "MTPE / PRODUCE", "2013-12-28", None, "1.0", 1, 0),
    ("GRATI_REMYPE_PEQ_FACTOR", "Factor Gratificación – Pequeña Empresa REMYPE (Media remuneración)", "Beneficios Sociales", "0.50", "FACTOR", "D.S. N.° 013-2013-PRODUCE Art. 50", "MTPE / PRODUCE", "2013-12-28", None, "1.0", 1, 0),
    ("SENCICO_TASA", "Contribución SENCICO (sobre ingresos facturados de construcción)", "Contribuciones", "0.20", "PORCENTAJE", "D.L. N.° 147 / Ley N.° 26485 (no aplica sobre nómina)", "SUNAT / SENCICO", "1995-06-19", None, "1.0", 1, 0),
    ("CONAFOVICER_TASA", "Retención CONAFOVICER (sobre jornal básico construcción civil)", "Contribuciones", "2.00", "PORCENTAJE", "R.S. N.° 001-95-MTC", "CONAFOVICER", "1995-01-06", None, "1.0", 1, 0),
    ("UTILIDADES_ENERGIA_PCT", "Porcentaje Legal Utilidades – Sector Energía / Industria", "Beneficios Sociales", "5.00", "PORCENTAJE", "D.L. N.° 892 Art. 2 (5% otras actividades / 10% industrial según CIIU)", "MTPE", "1996-11-11", None, "1.0", 1, 0),
    ("TOLERANCIA_MONETARIA", "Tolerancia de Redondeo Monetario en Auditoría", "Auditoría", "0.50", "PEN", "Política interna de auditoría laboral SEYSES", "SEYSES Perú", "2026-01-01", None, "1.0", 1, 0),
    ("COBERTURA_MIN_ACRED", "Cobertura Mínima de Evaluación para Acreditación Conforme", "Acreditación", "80.00", "PORCENTAJE", "Metodología de Acreditación Laboral SEYSES", "SEYSES Perú", "2026-01-01", None, "1.0", 1, 0),
    ("FERIADOS_ENERO_FEBRERO_2027", "Feriados Nacionales Ene-Feb 2027 (01/01 Año Nuevo)", "Feriados", "2027-01-01", "TEXTO", "D.L. N.° 713 Art. 6", "Calendario Oficial Perú", "2027-01-01", "2027-02-28", "1.0", 1, 0),
]


def seed_master_catalogs(db: Database) -> None:
    """Populate the exact 17 requirements, PLAME catalog, validation criteria, and normative parameters."""
    now = now_iso()
    with db.session() as conn:
        for req in REQUIREMENTS_17:
            conn.execute(
                """INSERT OR IGNORE INTO requirement_catalog
                   (code, seq_order, name, default_periodicity, description, components_json, cross_refs_json, is_core_17)
                   VALUES (?, ?, ?, ?, ?, ?, ?, 1)""",
                (
                    req["code"],
                    req["seq_order"],
                    req["name"],
                    req["default_periodicity"],
                    req["description"],
                    json.dumps(req["components"], ensure_ascii=False),
                    json.dumps(req["cross_refs"], ensure_ascii=False),
                ),
            )
        for rep in PLAME_REPORTS_CATALOG:
            conn.execute(
                """INSERT OR IGNORE INTO plame_report_catalog
                   (code, official_name, version, purpose, available_fields_json, info_type, associated_controls_json, official_source)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    rep["code"],
                    rep["official_name"],
                    rep["version"],
                    rep["purpose"],
                    json.dumps(rep["available_fields"], ensure_ascii=False),
                    rep["info_type"],
                    json.dumps(rep["associated_controls"], ensure_ascii=False),
                    rep["official_source"],
                ),
            )
        for item in INITIAL_VALIDATION_CRITERIA:
            (
                req_code, crit_code, cat, oblig, concept, desc, doc_src, comp_src,
                legal, regime, per, vtype, calc_m, formula, ev, crit, mand,
            ) = item
            conn.execute(
                """INSERT OR IGNORE INTO validation_criteria
                   (id, requirement_code, criterion_code, labor_category, labor_obligation, evaluated_concept,
                    control_description, doc_source, complementary_source, legal_basis, applicable_regime,
                    periodicity, validation_type, calculation_method, formula, expected_evidence,
                    default_criticality, version, is_mandatory_for_accreditation, active)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '1.0', ?, 1)""",
                (
                    new_id(), req_code, crit_code, cat, oblig, concept, desc, doc_src, comp_src,
                    legal, regime, per, vtype, calc_m, formula, ev, crit, mand,
                ),
            )
        # Deactivate deprecated insurance-policy ECON rows on upgraded DBs
        conn.execute(
            """UPDATE validation_criteria SET active = 0
               WHERE validation_type = 'NOMINA_ECONOMICA'
                 AND criterion_code NOT IN ({})""".format(",".join("?" for _ in ECONOMIC_CONCEPTS_PAYROLL)),
            tuple(ec["code"] for ec in ECONOMIC_CONCEPTS_PAYROLL),
        )
        for ec in ECONOMIC_CONCEPTS_PAYROLL:
            conn.execute(
                """INSERT INTO validation_criteria
                   (id, requirement_code, criterion_code, labor_category, labor_obligation, evaluated_concept,
                    control_description, doc_source, complementary_source, legal_basis, applicable_regime,
                    periodicity, validation_type, calculation_method, formula, expected_evidence,
                    default_criticality, version, is_mandatory_for_accreditation, active)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'TODOS', 'MENSUAL', 'NOMINA_ECONOMICA', ?, ?, ?, ?, '2.1', 1, 1)
                   ON CONFLICT(criterion_code) DO UPDATE SET
                    requirement_code=excluded.requirement_code,
                    labor_category=excluded.labor_category,
                    labor_obligation=excluded.labor_obligation,
                    evaluated_concept=excluded.evaluated_concept,
                    control_description=excluded.control_description,
                    legal_basis=excluded.legal_basis,
                    default_criticality=excluded.default_criticality,
                    active=1""",
                (
                    new_id(),
                    ec["req"],
                    ec["code"],
                    f"Nómina Económica – {ec['nature']}",
                    f"{ec['seq']:02d}. {ec['name']}",
                    ec["excel_name"],
                    f"Validación de auditoría de nómina para el concepto económico #{ec['seq']:02d} ({ec['name']} – {ec['nature']}).",
                    "Declarada (contratista) vs Recalculo",
                    "Comparativo / Observaciones / Gestión",
                    ec["legal"],
                    "Recálculo determinístico vs Declarado por contratista",
                    "abs(Esperado - Declarado) <= tolerancia",
                    f"Boleta / Planilla / Recálculo ({ec['excel_name']})",
                    ec["crit"],
                ),
            )
        for p in INITIAL_NORMATIVE_PARAMETERS:
            code, name, cat, val, unit, legal, source, vfrom, vto, ver, verified, is_demo = p
            exists = conn.execute(
                "SELECT 1 FROM normative_parameters WHERE param_code = ? AND valid_from = ?",
                (code, vfrom),
            ).fetchone()
            if not exists:
                conn.execute(
                    """INSERT INTO normative_parameters
                       (id, param_code, name, category, value, unit, legal_basis, source,
                        valid_from, valid_to, version, is_verified, is_fictitious_demo, approved_by, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Superadministrador SEYSES', ?)""",
                    (new_id(), code, name, cat, val, unit, legal, source, vfrom, vto, ver, verified, is_demo, now),
                )


def evaluate_requirement_applicability(
    requirement_code: str,
    contractor: dict[str, Any],
    contract: dict[str, Any],
    period_code: str,
    supervision_type: str,
    has_ceased_workers: bool = False,
) -> tuple[bool, str | None, int]:
    """
    Determine whether one of the 17 requirements applies to a given contractor/contract/period.
    Returns: (is_applicable, non_applicable_reason, expected_docs_count)
    """
    month = int(period_code.split("-")[1]) if "-" in period_code else 1

    if requirement_code == "REQ-01":
        return True, None, 1
    if requirement_code == "REQ-02":
        if not contract.get("risk_activity", 1):
            return False, "Actividad contractual declarada sin exposición de riesgo SCTR.", 0
        return True, None, 3  # SCTR Salud + SCTR Pensión + Pago (o MARSH)
    if requirement_code == "REQ-03":
        return True, None, 3  # Póliza + Comprobante mes anterior + Liquidación prima mes anterior
    if requirement_code == "REQ-04":
        return True, None, 1
    if requirement_code == "REQ-05":
        return True, None, 2  # Contratos/Adendas + Alta T-Registro
    if requirement_code == "REQ-06":
        return True, None, 3  # AFP + ONP + EsSalud
    if requirement_code == "REQ-07":
        return True, None, 9  # Reportes R1..R7, R15, R17
    if requirement_code == "REQ-08":
        if not contract.get("pdt601_required", 1):
            return False, "PDT 601 no exigido de manera separada en las condiciones contractuales del servicio.", 0
        return True, None, 1
    if requirement_code == "REQ-09":
        if not contractor.get("is_remype", 0):
            return False, "Empresa contratista no acogida al régimen especial REMYPE (opera bajo régimen general/especial).", 0
        return True, None, 1
    if requirement_code == "REQ-10":
        if not contractor.get("sencico_applicable", 0):
            return False, "Actividad económica del contratista no comprendida en el ámbito obligatorio de contribución SENCICO.", 0
        return True, None, 1
    if requirement_code == "REQ-11":
        if not contractor.get("conafovicer_applicable", 0):
            return False, "Contratista sin trabajadores sujetos al régimen especial de Construcción Civil (CONAFOVICER no aplicable).", 0
        return True, None, 1
    if requirement_code == "REQ-12":
        if not contractor.get("utilidades_applicable", 1):
            return False, "Contratista excluido de reparto legal de utilidades según evaluación anual.", 0
        if month not in (3, 4) and supervision_type != "CIERRE":
            # In Jan/Feb we allow optional verification only if expressly triggered; default NA unless annual window
            return False, f"Obligación anual exigible en periodo de distribución de utilidades (no exigible en {period_code}).", 0
        return True, None, 2
    if requirement_code == "REQ-13":
        if month not in (5, 11) and supervision_type != "CIERRE":
            return False, f"Depósito semestral de CTS exigible en mayo y noviembre (no corresponde a {period_code}).", 0
        return True, None, 3  # Cálculo + Carta depósito + Comprobante
    if requirement_code == "REQ-14":
        if month not in (7, 12) and supervision_type != "CIERRE":
            return False, f"Gratificación legal semestral exigible en julio y diciembre (no corresponde a {period_code}).", 0
        return True, None, 2
    if requirement_code == "REQ-15":
        if not has_ceased_workers and supervision_type != "CIERRE":
            return False, "No se registran trabajadores cesados en el periodo supervisado.", 0
        return True, None, 2
    if requirement_code == "REQ-16":
        if not has_ceased_workers and supervision_type != "CIERRE":
            return False, "No se registran ceses que requieran Baja T-Registro en el periodo supervisado.", 0
        return True, None, 1
    if requirement_code == "REQ-17":
        return True, None, 1
    return True, None, 1


def initialize_period_requirements(
    db: Database,
    period_id: str,
    contractor: dict[str, Any],
    contract: dict[str, Any],
    period_code: str,
    supervision_type: str,
    due_date: str,
    actor_user_id: str | None = None,
    has_ceased_workers: bool = False,
) -> list[dict[str, Any]]:
    """Create the exact 17 period_requirements rows for a newly enabled supervision period."""
    now = now_iso()
    created: list[dict[str, Any]] = []
    with db.session() as conn:
        for req in REQUIREMENTS_17:
            is_app, reason, exp_cnt = evaluate_requirement_applicability(
                req["code"], contractor, contract, period_code, supervision_type, has_ceased_workers
            )
            pr_id = new_id()
            doc_status = "PENDIENTE" if is_app else "NO_APLICABLE"
            conn.execute(
                """INSERT OR IGNORE INTO period_requirements
                   (id, period_id, requirement_code, is_applicable, non_applicable_reason,
                    non_applicable_by, non_applicable_at, periodicity, due_date,
                    expected_docs_count, submitted_docs_count, doc_status, last_updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)""",
                (
                    pr_id, period_id, req["code"], 1 if is_app else 0, reason,
                    actor_user_id if not is_app else None,
                    now if not is_app else None,
                    req["default_periodicity"], due_date, exp_cnt, doc_status, now,
                ),
            )
            created.append({"id": pr_id, "requirement_code": req["code"], "is_applicable": is_app})
    return created
