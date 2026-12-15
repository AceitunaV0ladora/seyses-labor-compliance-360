"""Deterministic Decimal Payroll, Benefits & Liquidation (REQ-15) Audit Engine."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from app.config import dec, dec_raw, money_str, now_iso
from app.db import Database, new_id


def get_normative_map(db: Database, period_code: str) -> dict[str, Decimal]:
    """Load verified historical normative parameters effective for the evaluated period (YYYY-MM)."""
    ref_date = f"{period_code}-15" if len(period_code) == 7 else period_code[:10]
    rows = db.fetch_all(
        """SELECT param_code, value, is_verified
           FROM normative_parameters
           WHERE valid_from <= ? AND (valid_to IS NULL OR valid_to >= ?)
             AND is_verified = 1
           ORDER BY valid_from DESC""",
        (ref_date, ref_date),
    )
    params: dict[str, Decimal] = {}
    for r in rows:
        if r["param_code"] not in params:
            try:
                params[r["param_code"]] = dec_raw(r["value"])
            except Exception:
                continue
    # Safe statutory fallbacks if a numeric parameter was missing
    defaults = {
        "RMV": Decimal("1230.00"),
        "ASIG_FAM_PCT": Decimal("10.00"),
        "HE_25_FACTOR": Decimal("25.00"),
        "HE_35_FACTOR": Decimal("35.00"),
        "NOCTURNA_PCT": Decimal("35.00"),
        "ONP_TASA": Decimal("13.00"),
        "ESSALUD_TASA": Decimal("9.00"),
        "AFP_OBLIG_TASA": Decimal("10.00"),
        "AFP_PRIMA_SEGURO": Decimal("1.37"),
        "AFP_TOPE_SEGURO": Decimal("12732.70"),
        "AFP_COMISION_FLUJO": Decimal("1.55"),
        "AFP_COMISION_HABITAT": Decimal("1.47"),
        "AFP_COMISION_INTEGRA": Decimal("1.55"),
        "AFP_COMISION_PRIMA": Decimal("1.60"),
        "AFP_COMISION_PROFUTURO": Decimal("1.69"),
        "BONIF_EXTRA_ESSALUD": Decimal("9.00"),
        "CONAFOVICER_TASA": Decimal("2.00"),
        "TOLERANCIA_MONETARIA": Decimal("0.01"),
    }
    for k, v in defaults.items():
        params.setdefault(k, v)
    return params


def resolve_effective_worker_regime(worker: dict[str, Any], contractor: dict[str, Any]) -> str:
    """
    Determine individual worker labor regime.
    REMYPE registration NEVER retroactively strips acquired rights of workers hired BEFORE registration!
    """
    w_regime = worker.get("labor_regime") or contractor.get("default_labor_regime") or "REGIMEN_GENERAL"
    if w_regime in ("REMYPE_PEQUENA", "REMYPE_MICRO"):
        remype_date = contractor.get("remype_reg_date")
        if not contractor.get("is_remype") or not worker.get("is_remype_applicable", 0):
            return "REGIMEN_GENERAL"
        if remype_date and worker.get("hire_date") and worker["hire_date"] < remype_date:
            # Rights previously acquired under General Regime
            return "REGIMEN_GENERAL"
    return w_regime


def _q(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def recalculate_worker_payroll(
    worker: dict[str, Any],
    record: dict[str, Any],
    contractor: dict[str, Any],
    params: dict[str, Decimal],
) -> list[dict[str, Any]]:
    """
    Deterministic Decimal calculation for one worker in one period.
    Produces itemized workpaper rows separating:
    - calc_difference = recalculated - declared
    - pay_difference = recalculated - paid_accredited (None if Pendiente de acreditación)
    - category (FAVOR_TRABAJADOR | PAGO_EXCESO | PREVISIONAL | BENEFICIOS_SOCIALES | PENDIENTE_CONFIRMACION)
    NEVER auto-offsets overpayments against underpayments!
    """
    tol = params["TOLERANCIA_MONETARIA"]
    rmv = params["RMV"]
    eff_regime = resolve_effective_worker_regime(worker, contractor)
    base_contract = dec(worker["base_salary"])
    days_tareo = int(record["tareo_days_worked"])
    h25 = dec(record["tareo_overtime_25_hours"])
    h35 = dec(record["tareo_overtime_35_hours"])
    h_night = dec(record["tareo_night_hours"])
    h_holiday = dec(record.get("tareo_holiday_hours"))

    rows: list[dict[str, Any]] = []

    def add_wp(
        concept_code: str,
        concept_name: str,
        req_code: str,
        calc_base: Decimal,
        qty: str,
        rate: str,
        declared: Decimal,
        recalc: Decimal,
        paid_raw: str | None,
        base_category: str,
        default_crit: str,
        evidence_ref: str,
        custom_obs: str = "",
    ):
        calc_diff = _q(recalc - declared)
        if paid_raw is None or paid_raw == "":
            paid_acc = None
            pay_diff = None
            pay_status = "PENDIENTE_ACREDITACION"
        else:
            paid_acc = dec(paid_raw)
            pay_diff = _q(recalc - paid_acc)
            pay_status = "ACREDITADO"

        # Category classification without auto-offsetting
        category = base_category
        if base_category == "FAVOR_TRABAJADOR" and calc_diff < -tol:
            category = "PAGO_EXCESO"
        elif pay_status == "PENDIENTE_ACREDITACION" and abs(calc_diff) <= tol:
            category = "PENDIENTE_CONFIRMACION"

        # Result determination
        if pay_status == "PENDIENTE_ACREDITACION":
            result = "NO_CONFORME" if calc_diff > tol else "INFORMACION_INSUFICIENTE"
            obs = custom_obs or (
                f"Diferencia de cálculo S/ {calc_diff:.2f} y pago pendiente de acreditación."
                if calc_diff > tol
                else "Sin evidencia suficiente de pago efectivo (Pendiente de acreditación; no se asume pago cero)."
            )
            crit = default_crit if calc_diff > tol else "MEDIO"
        elif calc_diff > tol or (pay_diff is not None and pay_diff > tol):
            result = "NO_CONFORME"
            crit = default_crit
            obs = custom_obs or f"Diferencia determinada: cálculo S/ {calc_diff:.2f}, pago acreditado S/ {(pay_diff or Decimal('0')):.2f}."
        elif calc_diff < -tol:
            result = "CONFORME"
            crit = "BAJO"
            obs = custom_obs or f"Pago en exceso de S/ {abs(calc_diff):.2f} registrado por separado (sin compensación automática)."
        else:
            result = "CONFORME"
            crit = "BAJO"
            obs = custom_obs or "Cálculo y pago acreditado conformes dentro de tolerancia normativa."

        rows.append({
            "concept_code": concept_code,
            "concept_name": concept_name,
            "category": category,
            "requirement_code": req_code,
            "calculation_base": money_str(calc_base),
            "quantity": qty,
            "rate": rate,
            "declared_amount": money_str(declared),
            "recalculated_amount": money_str(recalc),
            "paid_accredited_amount": money_str(paid_acc) if paid_acc is not None else None,
            "calc_difference": money_str(calc_diff),
            "pay_difference": money_str(pay_diff) if pay_diff is not None else None,
            "payment_accreditation_status": pay_status,
            "evidence_ref": evidence_ref,
            "result": result,
            "criticality": crit,
            "observation": obs,
        })

    # 1. Haber Básico proporcional a días laborados en tareo
    expected_basic = _q(base_contract * Decimal(days_tareo) / Decimal(30))
    rmv_prop = _q(rmv * Decimal(days_tareo) / Decimal(30))
    if expected_basic < rmv_prop and days_tareo > 0:
        expected_basic = rmv_prop
    decl_basic = dec(record["boleta_base_salary"])
    paid_basic = record["boleta_base_salary"] if record["boleta_payment_accredited"] else None
    add_wp(
        "REM_BASICA", "Remuneración Básica", "REQ-01",
        base_contract, f"{days_tareo} días", "1/30 diario",
        decl_basic, expected_basic, paid_basic,
        "FAVOR_TRABAJADOR", "ALTO", "REQ-01 Boleta / REQ-04 Tareo / REQ-05 Contrato",
    )

    # 2. Asignación Familiar (10% RMV si aplica carga familiar y régimen general / CC)
    asig_applicable = bool(worker["has_family_allowance"]) and eff_regime in ("REGIMEN_GENERAL", "CONSTRUCCION_CIVIL")
    expected_asig = _q(rmv * params["ASIG_FAM_PCT"] / Decimal(100)) if asig_applicable else Decimal("0.00")
    decl_asig = dec(record["boleta_family_allowance"])
    if asig_applicable or decl_asig > 0:
        paid_asig = record["boleta_family_allowance"] if record["boleta_payment_accredited"] else None
        add_wp(
            "ASIG_FAM", "Asignación Familiar (10% RMV)", "REQ-01",
            rmv, "1 mes" if asig_applicable else "0", f"{params['ASIG_FAM_PCT']:.0f}%",
            decl_asig, expected_asig, paid_asig,
            "FAVOR_TRABAJADOR", "ALTO", "REQ-01 Boleta / REQ-05 Contrato",
        )

    # 3. Horas Extras 25% y 35% (Remuneración ordinaria / 240h)
    rem_ord = expected_basic + expected_asig
    valor_hora = rem_ord / Decimal(240)
    if h25 > 0 or dec(record["boleta_overtime_25"]) > 0:
        recalc_he25 = _q(valor_hora * (Decimal(1) + params["HE_25_FACTOR"] / Decimal(100)) * h25)
        decl_he25 = dec(record["boleta_overtime_25"])
        paid_he25 = record["boleta_overtime_25"] if record["boleta_payment_accredited"] else None
        add_wp(
            "HE_25", "Horas Extras al 25%", "REQ-01",
            rem_ord, f"{h25:.2f} h", "1.25x valor hora",
            decl_he25, recalc_he25, paid_he25,
            "FAVOR_TRABAJADOR", "ALTO", "REQ-04 Tareo / REQ-01 Boleta",
        )

    if h35 > 0 or dec(record["boleta_overtime_35"]) > 0:
        recalc_he35 = _q(valor_hora * (Decimal(1) + params["HE_35_FACTOR"] / Decimal(100)) * h35)
        decl_he35 = dec(record["boleta_overtime_35"])
        paid_he35 = record["boleta_overtime_35"] if record["boleta_payment_accredited"] else None
        add_wp(
            "HE_35", "Horas Extras al 35%", "REQ-01",
            rem_ord, f"{h35:.2f} h", "1.35x valor hora",
            decl_he35, recalc_he35, paid_he35,
            "FAVOR_TRABAJADOR", "ALTO", "REQ-04 Tareo / REQ-01 Boleta",
        )

    if h_holiday > 0 or dec(record.get("boleta_holiday_pay")) > 0:
        recalc_he100 = _q(valor_hora * Decimal("2.00") * h_holiday)
        decl_he100 = dec(record.get("boleta_holiday_pay"))
        paid_he100 = record.get("boleta_holiday_pay") if record["boleta_payment_accredited"] else None
        add_wp(
            "HE_100", "HE 100% / Feriado Laborado", "REQ-01",
            rem_ord, f"{h_holiday:.2f} h", "2.00x valor hora",
            decl_he100, recalc_he100, paid_he100,
            "FAVOR_TRABAJADOR", "ALTO", "REQ-04 Tareo / REQ-01 Boleta",
        )

    # 4. Remuneración Mínima Nocturna si trabajó horario nocturno
    if h_night > 0 or dec(record["boleta_night_bonus"]) > 0:
        min_nocturna = _q(rmv * (Decimal(1) + params["NOCTURNA_PCT"] / Decimal(100)))
        recalc_noct = max(Decimal("0.00"), _q(min_nocturna - base_contract)) if worker["work_schedule"] == "NOCTURNA" else Decimal("0.00")
        decl_noct = dec(record["boleta_night_bonus"])
        paid_noct = record["boleta_night_bonus"] if record["boleta_payment_accredited"] else None
        add_wp(
            "NOCTURNA", "Sobretasa Jornada Nocturna", "REQ-01",
            rmv, f"{h_night:.2f} h", f"+{params['NOCTURNA_PCT']:.0f}% RMV",
            decl_noct, recalc_noct, paid_noct,
            "FAVOR_TRABAJADOR", "MEDIO", "REQ-04 Tareo / REQ-01 Boleta",
        )

    # Remuneración computable recalculada para aportes previsionales y EsSalud
    recalc_total_rem = (
        expected_basic
        + expected_asig
        + _q(valor_hora * Decimal("1.25") * h25)
        + _q(valor_hora * Decimal("1.35") * h35)
        + _q(valor_hora * Decimal("2.00") * h_holiday)
        + dec(record["boleta_bonuses"])
        + dec(record["boleta_commissions"])
        + dec(record["boleta_vacation_pay"])
    )

    # 5. Aportes Previsionales: AFP o ONP (REQ-06)
    pension_sys = worker["pension_system"]
    if pension_sys == "ONP":
        recalc_onp = _q(recalc_total_rem * params["ONP_TASA"] / Decimal(100))
        decl_onp = dec(record["onp_declared_amount"])
        add_wp(
            "ONP_13", "Retención y Pago ONP (SNP)", "REQ-06",
            recalc_total_rem, "1 mes", f"{params['ONP_TASA']:.2f}%",
            decl_onp, recalc_onp, record["onp_paid_amount"],
            "PREVISIONAL", "ALTO", "REQ-06 ONP / REQ-07 PLAME / REQ-01 Boleta",
        )
    else:
        afp_comm_map = {
            "AFP_HABITAT": params["AFP_COMISION_HABITAT"],
            "AFP_INTEGRA": params["AFP_COMISION_INTEGRA"],
            "AFP_PRIMA": params["AFP_COMISION_PRIMA"],
            "AFP_PROFUTURO": params["AFP_COMISION_PROFUTURO"],
        }
        comm_pct = afp_comm_map.get(pension_sys, params["AFP_COMISION_FLUJO"]) if (worker.get("afp_commission_type") or "MIXTA").upper() == "FLUJO" else Decimal("0.00")
        afp_fondo = _q(recalc_total_rem * params["AFP_OBLIG_TASA"] / Decimal(100))
        seguro_base = min(recalc_total_rem, params["AFP_TOPE_SEGURO"])
        afp_seguro = _q(seguro_base * params["AFP_PRIMA_SEGURO"] / Decimal(100))
        afp_comm = _q(recalc_total_rem * comm_pct / Decimal(100))
        recalc_afp = _q(afp_fondo + afp_seguro + afp_comm)
        afp_rate = params["AFP_OBLIG_TASA"] + params["AFP_PRIMA_SEGURO"] + comm_pct
        decl_afp = dec(record["afp_declared_amount"])
        custom_afp_obs = ""
        if record.get("is_omitted_in_afp"):
            custom_afp_obs = "Trabajador omitido en declaración previsional AFPnet."
        add_wp(
            "AFP_APORTE", f"Aportes {pension_sys} (Oblig+Prima+Com)", "REQ-06",
            recalc_total_rem, "1 mes", f"{afp_rate:.2f}%",
            decl_afp, recalc_afp, record["afp_paid_amount"],
            "PREVISIONAL", "ALTO", "REQ-06 AFPnet / REQ-01 Boleta",
            custom_obs=custom_afp_obs,
        )

    # 6. EsSalud 9% (base mínima RMV para jornada completa)
    base_essalud = max(recalc_total_rem, rmv) if days_tareo >= 25 else recalc_total_rem
    recalc_essalud = _q(base_essalud * params["ESSALUD_TASA"] / Decimal(100))
    decl_essalud = dec(record["essalud_declared_amount"])
    add_wp(
        "ESSALUD_9", "Aporte Empleador EsSalud (9%)", "REQ-06",
        base_essalud, "1 mes", f"{params['ESSALUD_TASA']:.2f}%",
        decl_essalud, recalc_essalud, record["essalud_paid_amount"],
        "PREVISIONAL", "ALTO", "REQ-06 EsSalud / REQ-07 PLAME / REQ-08 PDT601",
    )

    # 7. CONAFOVICER (solo si trabajador pertenece a Construcción Civil)
    if eff_regime == "CONSTRUCCION_CIVIL":
        recalc_cona = _q(expected_basic * params["CONAFOVICER_TASA"] / Decimal(100))
        decl_cona = dec(record["boleta_conafovicer"])
        paid_cona = record["boleta_conafovicer"] if record["boleta_payment_accredited"] else None
        add_wp(
            "CONAFOVICER", "Retención CONAFOVICER (Construcción Civil)", "REQ-11",
            expected_basic, "1 mes", f"{params['CONAFOVICER_TASA']:.2f}%",
            decl_cona, recalc_cona, paid_cona,
            "PREVISIONAL", "ALTO", "REQ-11 CONAFOVICER / REQ-01 Boleta",
        )

    # 8. Beneficios Sociales (CTS, Gratificación, Utilidades) cuando existan montos en el periodo
    if record.get("cts_declared") is not None:
        # Remuneración computable CTS = Remuneración fija + 1/6 gratificación (Reg. General)
        grati_sexto = _q(rem_ord / Decimal(6)) if eff_regime != "REMYPE_MICRO" else Decimal("0.00")
        factor_cts = Decimal("0.50") if eff_regime == "REMYPE_PEQUENA" else Decimal("1.00")
        recalc_cts = _q((rem_ord + grati_sexto) * Decimal(6) / Decimal(12) * factor_cts)
        add_wp(
            "CTS_SEM", "CTS Semestral (Base Computable + 1/6 Grat.)", "REQ-13",
            rem_ord + grati_sexto, "6 meses", f"{factor_cts:.2f}x",
            dec(record["cts_declared"]), recalc_cts, record.get("cts_paid"),
            "BENEFICIOS_SOCIALES", "ALTO", "REQ-13 Cálculo/Carta/Comprobante CTS / REQ-09 REMYPE",
        )

    if record.get("grati_declared") is not None:
        factor_gr = Decimal("0.50") if eff_regime == "REMYPE_PEQUENA" else Decimal("1.00")
        recalc_gr = _q(rem_ord * factor_gr)
        recalc_bonif = _q(recalc_gr * params["BONIF_EXTRA_ESSALUD"] / Decimal(100))
        recalc_total_gr = _q(recalc_gr + recalc_bonif)
        decl_total_gr = _q(dec(record["grati_declared"]) + dec(record.get("grati_bonif_declared")))
        add_wp(
            "GRATI_SEM", "Gratificación + Bonificación Extraordinaria 9%", "REQ-14",
            rem_ord, "6 meses", f"{factor_gr:.2f}x + 9%",
            decl_total_gr, recalc_total_gr, record.get("grati_paid"),
            "BENEFICIOS_SOCIALES", "ALTO", "REQ-14 Cálculo/Depósito Gratificación / REQ-09 REMYPE",
        )

    return rows


def run_period_payroll_audit(db: Database, period_id: str, auditor_id: str | None = None) -> dict[str, Any]:
    """Run deterministic payroll audit across all workers of a supervision period and persist workpapers."""
    period = db.fetch_one("SELECT * FROM supervision_periods WHERE id = ?", (period_id,))
    if not period:
        raise ValueError("Periodo de supervisión no encontrado.")
    contractor = db.fetch_one("SELECT * FROM contractors WHERE id = ?", (period["contractor_id"],))
    params = get_normative_map(db, period["period_code"])
    records = db.fetch_all(
        """SELECT pr.*, w.dni, w.full_name, w.hire_date, w.labor_regime, w.pension_system,
                  w.afp_commission_type, w.base_salary, w.has_family_allowance, w.work_schedule,
                  w.is_remype_applicable
           FROM payroll_records pr
           JOIN workers w ON w.id = pr.worker_id
           WHERE pr.period_id = ?""",
        (period_id,),
    )

    now = now_iso()
    total_rows = 0
    non_conform = 0
    total_calc_diff = Decimal("0.00")

    with db.session() as conn:
        conn.execute("DELETE FROM payroll_workpapers WHERE period_id = ?", (period_id,))
        for rec in records:
            wp_items = recalculate_worker_payroll(rec, rec, contractor, params)
            for item in wp_items:
                wp_id = new_id()
                conn.execute(
                    """INSERT INTO payroll_workpapers
                       (id, period_id, contractor_id, project_id, worker_id, concept_code, concept_name,
                        category, requirement_code, calculation_base, quantity, rate, declared_amount,
                        recalculated_amount, paid_accredited_amount, calc_difference, pay_difference,
                        payment_accreditation_status, evidence_ref, result, criticality, observation,
                        auditor_confirmed, confirmed_by, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)""",
                    (
                        wp_id, period_id, period["contractor_id"], period["project_id"], rec["worker_id"],
                        item["concept_code"], item["concept_name"], item["category"], item["requirement_code"],
                        item["calculation_base"], item["quantity"], item["rate"], item["declared_amount"],
                        item["recalculated_amount"], item["paid_accredited_amount"], item["calc_difference"],
                        item["pay_difference"], item["payment_accreditation_status"], item["evidence_ref"],
                        item["result"], item["criticality"], item["observation"], auditor_id, now,
                    ),
                )
                total_rows += 1
                if item["result"] == "NO_CONFORME":
                    non_conform += 1
                    cd = dec(item["calc_difference"])
                    if cd > 0:
                        total_calc_diff += cd

    return {
        "period_id": period_id,
        "workers_audited": len(records),
        "workpaper_rows": total_rows,
        "non_conform_rows": non_conform,
        "total_positive_difference": money_str(total_calc_diff),
    }


def calculate_liquidation_recalc(
    computable_remuneration: Decimal,
    labor_regime: str,
    cts_months: int,
    cts_days: int,
    grati_full_months: int,
    vac_months: int,
    vac_days: int,
    pending_rem: Decimal = Decimal("0.00"),
    vac_pending_days: int = 0,
    bonif_rate: Decimal = Decimal("9.00"),
    deductions: Decimal = Decimal("0.00"),
) -> dict[str, Decimal]:
    """
    Deterministic REQ-15 Liquidation of Social Benefits recalculation (Peruvian Labor Law):
    - CTS trunca: (Rem_comp + 1/6 Grati) / 12 * meses + /360 * dias (*0.5 if REMYPE Pequeña)
    - Gratificación trunca: Rem_comp / 6 * meses_calendario_completos (*0.5 if REMYPE Pequeña)
    - Bonificación extraordinaria: Gratificación trunca * 9% (Ley 30334)
    - Vacaciones truncas: Rem_comp / 12 * meses + /360 * dias (*0.5 if REMYPE)
    """
    factor = Decimal("0.50") if labor_regime == "REMYPE_PEQUENA" else (Decimal("0.00") if labor_regime == "REMYPE_MICRO" else Decimal("1.00"))
    vac_factor = Decimal("0.50") if labor_regime in ("REMYPE_PEQUENA", "REMYPE_MICRO") else Decimal("1.00")

    grati_sexto = _q(computable_remuneration / Decimal(6)) if factor > 0 else Decimal("0.00")
    cts_base = computable_remuneration + grati_sexto
    cts_trunca = _q((cts_base * Decimal(cts_months) / Decimal(12) + cts_base * Decimal(cts_days) / Decimal(360)) * factor)
    grati_trunca = _q((computable_remuneration * Decimal(grati_full_months) / Decimal(6)) * factor)
    bonif_extra = _q(grati_trunca * bonif_rate / Decimal(100))
    vac_truncas = _q((computable_remuneration * Decimal(vac_months) / Decimal(12) + computable_remuneration * Decimal(vac_days) / Decimal(360)) * vac_factor)
    vac_pendientes = _q(computable_remuneration * Decimal(vac_pending_days) / Decimal(30))
    net_recalc = _q(pending_rem + cts_trunca + grati_trunca + bonif_extra + vac_truncas + vac_pendientes - deductions)

    return {
        "cts_trunca_recalc": cts_trunca,
        "grati_trunca_recalc": grati_trunca,
        "bonif_extra_recalc": bonif_extra,
        "vac_truncas_recalc": vac_truncas,
        "vac_pendientes_recalc": vac_pendientes,
        "net_recalc": net_recalc,
    }
