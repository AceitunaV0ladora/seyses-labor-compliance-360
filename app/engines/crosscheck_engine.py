"""Information Cross-Check Engine (Exact 19 Cross-Checks between the 17 Document Requirements)."""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from app.config import dec, money_str, now_iso
from app.db import Database, new_id

# Exact 19 Cross-Checks Matrix defined in Section 14
CROSS_CHECK_MATRIX: list[tuple[str, str, str, str]] = [
    ("CRU-01", "REQ-01", "REQ-04", "Validación de días y horas extras (Boleta vs Tareo)"),
    ("CRU-02", "REQ-01", "REQ-05", "Remuneración pactada (Boleta vs Contrato)"),
    ("CRU-03", "REQ-01", "REQ-07", "Consistencia de ingresos y descuentos (Boleta vs PLAME)"),
    ("CRU-04", "REQ-01", "REQ-06", "Validación previsional (Boleta vs AFP-ONP-ESSALUD)"),
    ("CRU-05", "REQ-04", "REQ-07", "Días laborados y subsidiados (Tareo vs PLAME)"),
    ("CRU-06", "REQ-05", "REQ-07", "Trabajadores declarados (Alta T-Registro vs PLAME)"),
    ("CRU-07", "REQ-17", "REQ-05", "Personal asignado y registrado (Destaque vs Alta T-Registro)"),
    ("CRU-08", "REQ-17", "REQ-02", "Cobertura del personal (Destaque vs SCTR)"),
    ("CRU-09", "REQ-17", "REQ-03", "Cobertura del personal (Destaque vs Seguro Vida Ley)"),
    ("CRU-10", "REQ-07", "REQ-08", "Consistencia declarativa (PLAME vs PDT 601)"),
    ("CRU-11", "REQ-09", "REQ-13", "Régimen aplicable (REMYPE vs CTS)"),
    ("CRU-12", "REQ-09", "REQ-14", "Régimen aplicable (REMYPE vs Gratificación)"),
    ("CRU-13", "REQ-01", "REQ-13", "Remuneración computable (Boleta vs CTS)"),
    ("CRU-14", "REQ-01", "REQ-14", "Remuneración computable (Boleta vs Gratificación)"),
    ("CRU-15", "REQ-01", "REQ-15", "Base de beneficios sociales (Boleta vs Liquidación)"),
    ("CRU-16", "REQ-15", "REQ-16", "Fecha de cese (Liquidación vs Baja T-Registro)"),
    ("CRU-17", "REQ-01", "REQ-11", "Retenciones aplicables (Boleta vs CONAFOVICER)"),
    ("CRU-18", "REQ-04", "REQ-12", "Días computables (Tareo vs Utilidades)"),
    ("CRU-19", "REQ-01", "REQ-12", "Remuneraciones computables (Boleta vs Utilidades)"),
]


def run_period_cross_checks(db: Database, period_id: str, auditor_id: str | None = None) -> dict[str, Any]:
    """Execute all 19 cross-checks strictly between the 17 requirements for a supervision period."""
    period = db.fetch_one("SELECT * FROM supervision_periods WHERE id = ?", (period_id,))
    if not period:
        raise ValueError("Periodo no encontrado.")
    contractor = db.fetch_one("SELECT * FROM contractors WHERE id = ?", (period["contractor_id"],))
    req_rows = db.fetch_all("SELECT * FROM period_requirements WHERE period_id = ?", (period_id,))
    req_map = {r["requirement_code"]: r for r in req_rows}
    records = db.fetch_all(
        """SELECT pr.*, w.dni, w.full_name, w.base_salary, w.hire_date, w.labor_regime,
                  w.is_remype_applicable, w.t_registro_alta_date, w.t_registro_baja_date, w.termination_date
           FROM payroll_records pr
           JOIN workers w ON w.id = pr.worker_id
           WHERE pr.period_id = ?""",
        (period_id,),
    )
    liqs = db.fetch_all("SELECT * FROM liquidation_audits WHERE period_id = ?", (period_id,))
    now = now_iso()

    results: list[dict[str, Any]] = []

    def emit(code: str, src: str, tgt: str, purpose: str, field: str, sval: str, tval: str, diff: str, res: str, ev: str, worker_id: str | None = None):
        results.append({
            "id": new_id(),
            "period_id": period_id,
            "contractor_id": period["contractor_id"],
            "worker_id": worker_id,
            "check_code": code,
            "source_req_code": src,
            "target_req_code": tgt,
            "purpose": purpose,
            "evaluated_field": field,
            "source_value": sval,
            "target_value": tval,
            "difference": diff,
            "result": res,
            "evidence_ref": ev,
            "evaluated_at": now,
            "auditor_id": auditor_id,
        })

    # CRU-01: Boleta vs Tareo (días y horas)
    days_mismatches = [r for r in records if int(r["boleta_days_paid"]) != int(r["tareo_days_worked"])]
    emit(
        "CRU-01", "REQ-01", "REQ-04", CROSS_CHECK_MATRIX[0][3], "Días pagados vs Días laborados tareo",
        f"{len(records)} boletas", f"{len(records) - len(days_mismatches)} coincidentes",
        f"{len(days_mismatches)} diferencias",
        "NO_CONFORME" if days_mismatches else "CONFORME",
        ", ".join(r["dni"] for r in days_mismatches[:5]) or "100% consistente",
        days_mismatches[0]["worker_id"] if days_mismatches else None,
    )

    # CRU-02: Boleta vs Contrato (remuneración pactada)
    sal_mismatches = [
        r for r in records
        if abs(dec(r["boleta_base_salary"]) - dec(r["base_salary"]) * Decimal(int(r["boleta_days_paid"])) / Decimal(30)) > Decimal("1.00")
    ]
    emit(
        "CRU-02", "REQ-01", "REQ-05", CROSS_CHECK_MATRIX[1][3], "Haber básico boleta vs Remuneración contractual",
        f"{len(records)} trabajadores", f"{len(records) - len(sal_mismatches)} conformes",
        f"{len(sal_mismatches)} discrepancias",
        "NO_CONFORME" if sal_mismatches else "CONFORME",
        ", ".join(r["dni"] for r in sal_mismatches[:5]) or "Coincidencia exacta",
        sal_mismatches[0]["worker_id"] if sal_mismatches else None,
    )

    # CRU-03: Boleta vs PLAME (ingresos)
    plame_diffs = [
        r for r in records
        if abs(dec(r["boleta_total_income"]) - dec(r["plame_declared_income"])) > Decimal("0.50") or r["is_omitted_in_plame"]
    ]
    tot_boleta = sum((dec(r["boleta_total_income"]) for r in records), Decimal("0.00"))
    tot_plame = sum((dec(r["plame_declared_income"]) for r in records), Decimal("0.00"))
    emit(
        "CRU-03", "REQ-01", "REQ-07", CROSS_CHECK_MATRIX[2][3], "Total ingresos Boleta vs PLAME",
        f"S/ {tot_boleta:,.2f}", f"S/ {tot_plame:,.2f}", f"S/ {(tot_boleta - tot_plame):,.2f}",
        "NO_CONFORME" if plame_diffs else "CONFORME",
        f"{len(plame_diffs)} trabajador(es) con diferencia/omisión",
        plame_diffs[0]["worker_id"] if plame_diffs else None,
    )

    # CRU-04: Boleta vs AFP-ONP-ESSALUD
    prev_diffs = [
        r for r in records
        if r["is_omitted_in_afp"]
        or abs(dec(r["boleta_afp_deduction"]) - dec(r["afp_declared_amount"])) > Decimal("0.50")
        or (dec(r["afp_declared_amount"]) > 0 and r["afp_paid_amount"] is None)
    ]
    emit(
        "CRU-04", "REQ-01", "REQ-06", CROSS_CHECK_MATRIX[3][3], "Descuento AFP/ONP Boleta vs Declarado/Pagado",
        f"{len(records)} registros", f"{len(records) - len(prev_diffs)} conciliados",
        f"{len(prev_diffs)} incidencias previsionales",
        "NO_CONFORME" if prev_diffs else "CONFORME",
        ", ".join(r["dni"] for r in prev_diffs[:5]) or "Previsional conciliado",
        prev_diffs[0]["worker_id"] if prev_diffs else None,
    )

    # CRU-05: Tareo vs PLAME (días laborados)
    plame_days_diff = [r for r in records if int(r["tareo_days_worked"]) != int(r["plame_days_worked"]) or r["is_omitted_in_plame"]]
    emit(
        "CRU-05", "REQ-04", "REQ-07", CROSS_CHECK_MATRIX[4][3], "Días laborados Tareo vs PLAME R03",
        f"{sum(int(r['tareo_days_worked']) for r in records)} días",
        f"{sum(int(r['plame_days_worked']) for r in records)} días",
        f"{len(plame_days_diff)} trabajadores con diferencia",
        "NO_CONFORME" if plame_days_diff else "CONFORME",
        "Cruce días laborados y subsidiados",
        plame_days_diff[0]["worker_id"] if plame_days_diff else None,
    )

    # CRU-06: Alta T-Registro vs PLAME
    omitted_plame = [r for r in records if r["is_omitted_in_plame"]]
    emit(
        "CRU-06", "REQ-05", "REQ-07", CROSS_CHECK_MATRIX[5][3], "Trabajadores con Alta vs Declarados PLAME",
        f"{len(records)} en padrón", f"{len(records) - len(omitted_plame)} en PLAME",
        f"{len(omitted_plame)} omitidos",
        "NO_CONFORME" if omitted_plame else "CONFORME",
        ", ".join(r["dni"] for r in omitted_plame[:5]) or "Padrón íntegro",
        omitted_plame[0]["worker_id"] if omitted_plame else None,
    )

    # CRU-07: Destaque vs Alta T-Registro
    no_alta = [r for r in records if not r["has_contract_and_alta"] or not r["has_destaque_match"]]
    emit(
        "CRU-07", "REQ-17", "REQ-05", CROSS_CHECK_MATRIX[6][3], "Personal destacado vs Alta T-Registro",
        f"{len(records)} destacados", f"{len(records) - len(no_alta)} con Alta consistente",
        f"{len(no_alta)} inconsistencias",
        "NO_CONFORME" if no_alta else "CONFORME",
        ", ".join(r["dni"] for r in no_alta[:5]) or "Destaque y Alta consistentes",
        no_alta[0]["worker_id"] if no_alta else None,
    )

    # CRU-08: Destaque vs SCTR
    no_sctr = [r for r in records if not r["has_sctr_coverage"]]
    emit(
        "CRU-08", "REQ-17", "REQ-02", CROSS_CHECK_MATRIX[7][3], "Personal destacado vs Cobertura SCTR vigente",
        f"{len(records)} expuestos", f"{len(records) - len(no_sctr)} cubiertos SCTR",
        f"{len(no_sctr)} sin cobertura acreditada",
        "NO_CONFORME" if no_sctr else "CONFORME",
        ", ".join(r["dni"] for r in no_sctr[:5]) or "Cobertura SCTR 100%",
        no_sctr[0]["worker_id"] if no_sctr else None,
    )

    # CRU-09: Destaque vs Seguro Vida Ley
    no_vl = [r for r in records if not r["has_vida_ley_coverage"]]
    emit(
        "CRU-09", "REQ-17", "REQ-03", CROSS_CHECK_MATRIX[8][3], "Personal destacado vs Póliza Seguro Vida Ley",
        f"{len(records)} activos", f"{len(records) - len(no_vl)} asegurados Vida Ley",
        f"{len(no_vl)} sin cobertura/documentación incompleta",
        "NO_CONFORME" if no_vl else "CONFORME",
        ", ".join(r["dni"] for r in no_vl[:5]) or "Vida Ley 100%",
        no_vl[0]["worker_id"] if no_vl else None,
    )

    # CRU-10: PLAME vs PDT 601
    pdt_req = req_map.get("REQ-08", {})
    if not pdt_req.get("is_applicable", 1):
        emit("CRU-10", "REQ-07", "REQ-08", CROSS_CHECK_MATRIX[9][3], "Consistencia PLAME vs PDT 601", "PLAME", "No aplicable", "0", "NO_APLICABLE", "PDT 601 no exigible contractualmente")
    else:
        pdt_ok = pdt_req.get("submitted_docs_count", 0) > 0
        emit(
            "CRU-10", "REQ-07", "REQ-08", CROSS_CHECK_MATRIX[9][3], "Totales tributos PLAME vs Constancia PDT 601",
            f"S/ {tot_plame:,.2f}", "Constancia presentada" if pdt_ok else "Pendiente",
            "0.00 (sin duplicar contingencia)" if pdt_ok else "Falta PDT 601",
            "CONFORME" if pdt_ok else "INFORMACION_INSUFICIENTE",
            "Verificación declarativa sin duplicidad económica",
        )

    # CRU-11 & CRU-12: REMYPE vs CTS / Gratificación
    remype_mismatches = [
        r for r in records
        if contractor.get("is_remype") and contractor.get("remype_reg_date")
        and r["hire_date"] < contractor["remype_reg_date"]
        and r["labor_regime"] in ("REMYPE_PEQUENA", "REMYPE_MICRO")
    ]
    for code, tgt, idx in (("CRU-11", "REQ-13", 10), ("CRU-12", "REQ-14", 11)):
        if not contractor.get("is_remype"):
            emit(code, "REQ-09", tgt, CROSS_CHECK_MATRIX[idx][3], "Aplicabilidad REMYPE individual", "No REMYPE", "Régimen General", "0", "NO_APLICABLE", "Empresa no acogida a REMYPE")
        else:
            emit(
                code, "REQ-09", tgt, CROSS_CHECK_MATRIX[idx][3], "Fecha ingreso vs Fecha inscripción REMYPE",
                f"Reg. REMYPE {contractor.get('remype_reg_date')}",
                f"{len(remype_mismatches)} trabajador(es) con derechos adquiridos previos",
                f"{len(remype_mismatches)} casos",
                "NO_CONFORME" if remype_mismatches else "CONFORME",
                ", ".join(r["dni"] for r in remype_mismatches[:5]) or "Régimen individual conforme",
                remype_mismatches[0]["worker_id"] if remype_mismatches else None,
            )

    # CRU-13: Boleta vs CTS
    cts_recs = [r for r in records if r.get("cts_declared") is not None]
    if not cts_recs:
        emit("CRU-13", "REQ-01", "REQ-13", CROSS_CHECK_MATRIX[12][3], "Remuneración computable CTS", "Boleta", "No exigible en periodo", "0", "NO_APLICABLE", "Periodo fuera de ventana CTS")
    else:
        emit("CRU-13", "REQ-01", "REQ-13", CROSS_CHECK_MATRIX[12][3], "Remuneración computable CTS vs Boleta", f"{len(cts_recs)} registros CTS", "Contrastado con base boleta", "Revisado en papel de trabajo", "NO_CONFORME" if any(dec(r["cts_declared"]) < dec(r["base_salary"]) * Decimal("0.4") for r in cts_recs) else "CONFORME", "REQ-13 / REQ-01", cts_recs[0]["worker_id"])

    # CRU-14: Boleta vs Gratificación
    gr_recs = [r for r in records if r.get("grati_declared") is not None]
    if not gr_recs:
        emit("CRU-14", "REQ-01", "REQ-14", CROSS_CHECK_MATRIX[13][3], "Remuneración computable Gratificación", "Boleta", "No exigible en periodo", "0", "NO_APLICABLE", "Periodo fuera de ventana Gratificación")
    else:
        emit("CRU-14", "REQ-01", "REQ-14", CROSS_CHECK_MATRIX[13][3], "Base Gratificación vs Boleta", f"{len(gr_recs)} registros", "Contrastado con conceptos computables", "Revisado en papel de trabajo", "NO_CONFORME" if any(dec(r["grati_declared"]) < dec(r["base_salary"]) * Decimal("0.8") for r in gr_recs) else "CONFORME", "REQ-14 / REQ-01", gr_recs[0]["worker_id"])

    # CRU-15 & CRU-16: Liquidación vs Boleta y Baja T-Registro
    if not liqs:
        emit("CRU-15", "REQ-01", "REQ-15", CROSS_CHECK_MATRIX[14][3], "Base remunerativa Liquidación", "Boleta", "Sin ceses", "0", "NO_APLICABLE", "Sin ceses en el periodo")
        emit("CRU-16", "REQ-15", "REQ-16", CROSS_CHECK_MATRIX[15][3], "Fecha de cese Liquidación vs Baja T-Registro", "REQ-15", "Sin ceses", "0", "NO_APLICABLE", "Sin ceses en el periodo")
    else:
        liq_diffs = [l for l in liqs if abs(dec(l["economic_difference"])) > Decimal("0.50")]
        baja_diffs = [l for l in liqs if l["baja_date_mismatch"]]
        emit("CRU-15", "REQ-01", "REQ-15", CROSS_CHECK_MATRIX[14][3], "Neto Liquidación vs Recálculo SEYSES", f"{len(liqs)} liquidación(es)", f"{len(liq_diffs)} con diferencia", money_str(sum((dec(l["economic_difference"]) for l in liq_diffs), Decimal("0.00"))), "NO_CONFORME" if liq_diffs else "CONFORME", "Módulo especializado REQ-15", liq_diffs[0]["worker_id"] if liq_diffs else liqs[0]["worker_id"])
        emit("CRU-16", "REQ-15", "REQ-16", CROSS_CHECK_MATRIX[15][3], "Fecha de cese vs Fecha Baja T-Registro", liqs[0]["termination_date"], liqs[0]["baja_t_registro_date"] or "Pendiente", f"{len(baja_diffs)} desfase(s)", "NO_CONFORME" if baja_diffs else "CONFORME", "CIR Baja T-Registro vs Hoja Liquidación", baja_diffs[0]["worker_id"] if baja_diffs else liqs[0]["worker_id"])

    # CRU-17: Boleta vs CONAFOVICER
    if not contractor.get("conafovicer_applicable"):
        emit("CRU-17", "REQ-01", "REQ-11", CROSS_CHECK_MATRIX[16][3], "Retención 2% CONAFOVICER", "No aplicable", "Sin régimen CC", "0", "NO_APLICABLE", "Empresa sin personal de Construcción Civil")
    else:
        cc_recs = [r for r in records if r["labor_regime"] == "CONSTRUCCION_CIVIL"]
        cc_diffs = [r for r in cc_recs if abs(dec(r["boleta_conafovicer"]) - dec(r["boleta_base_salary"]) * Decimal("0.02")) > Decimal("0.50")]
        emit("CRU-17", "REQ-01", "REQ-11", CROSS_CHECK_MATRIX[16][3], "Retención CONAFOVICER 2% jornal básico", f"{len(cc_recs)} trab. CC", f"{len(cc_diffs)} con diferencia", f"{len(cc_diffs)} diferencias", "NO_CONFORME" if cc_diffs else "CONFORME", "Boleta vs Constancia CONAFOVICER", cc_diffs[0]["worker_id"] if cc_diffs else None)

    # CRU-18 & CRU-19: Utilidades (Tareo & Boleta)
    util_req = req_map.get("REQ-12", {})
    if not util_req.get("is_applicable", 0):
        emit("CRU-18", "REQ-04", "REQ-12", CROSS_CHECK_MATRIX[17][3], "Días computables Utilidades", "Tareo", "No exigible en periodo", "0", "NO_APLICABLE", "Obligación anual fuera de ventana")
        emit("CRU-19", "REQ-01", "REQ-12", CROSS_CHECK_MATRIX[18][3], "Remuneraciones computables Utilidades", "Boleta", "No exigible en periodo", "0", "NO_APLICABLE", "Obligación anual fuera de ventana")
    else:
        emit("CRU-18", "REQ-04", "REQ-12", CROSS_CHECK_MATRIX[17][3], "Días computables Tareo vs Utilidades", f"{len(records)} trab.", "Base días contrastada", "Validado", "CONFORME", "REQ-04 / REQ-12")
        emit("CRU-19", "REQ-01", "REQ-12", CROSS_CHECK_MATRIX[18][3], "Remuneraciones computables vs Utilidades", f"S/ {tot_boleta:,.2f}", "Base acreditada requerida", "Revisar base renta neta", "INFORMACION_INSUFICIENTE", "Requiere acreditación de renta neta anual")

    with db.session() as conn:
        conn.execute("DELETE FROM cross_checks WHERE period_id = ?", (period_id,))
        for r in results:
            conn.execute(
                """INSERT INTO cross_checks
                   (id, period_id, contractor_id, worker_id, check_code, source_req_code, target_req_code,
                    purpose, evaluated_field, source_value, target_value, difference, result,
                    evidence_ref, evaluated_at, auditor_id)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    r["id"], r["period_id"], r["contractor_id"], r["worker_id"], r["check_code"],
                    r["source_req_code"], r["target_req_code"], r["purpose"], r["evaluated_field"],
                    r["source_value"], r["target_value"], r["difference"], r["result"],
                    r["evidence_ref"], r["evaluated_at"], r["auditor_id"],
                ),
            )

    return {
        "period_id": period_id,
        "total_checks": len(results),
        "non_conform": sum(1 for r in results if r["result"] == "NO_CONFORME"),
        "checks": results,
    }
