"""Exact KPI Formulas (Section 24), Deduplicated Contingencies (Section 18), and Accreditation Engine (Section 28)."""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from app.catalog import ECONOMIC_CONCEPT_BY_NAME, ECONOMIC_CONCEPTS_PAYROLL
from app.config import dec, money_str, now_iso
from app.db import Database
from app.engines.risk_engine import RISK_LEVEL_BY_CODE, build_risk_matrix_5x5


def _safe_pct(numerator: int | Decimal, denominator: int | Decimal) -> dict[str, Any]:
    """Return exact percentage or 'No aplicable' when denominator is zero."""
    if not denominator or Decimal(str(denominator)) == 0:
        return {"value": None, "display": "No aplicable", "numerator": int(numerator), "denominator": 0}
    pct = (Decimal(str(numerator)) / Decimal(str(denominator)) * Decimal(100)).quantize(Decimal("0.1"))
    return {"value": float(pct), "display": f"{pct:.1f}%", "numerator": int(numerator), "denominator": int(denominator)}


def compute_deduplicated_contingencies(findings: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Deduplicate economic contingencies using `obligation_uid` so an obligation observed across
    Boleta, PLAME, and PDT 601 is NEVER double-counted!
    Formula: contingency_pending = contingency_confirmed - regularized_amount.
    """
    by_uid: dict[str, dict[str, Decimal | str]] = {}
    for f in findings:
        uid = f["obligation_uid"]
        pot = dec(f["contingency_potential"])
        conf = dec(f["contingency_confirmed"])
        reg = dec(f["regularized_amount"])
        pend = max(Decimal("0.00"), conf - reg)

        if uid not in by_uid:
            by_uid[uid] = {
                "potential": pot,
                "confirmed": conf,
                "regularized": reg,
                "pending": pend,
                "finding_type": f["finding_type"],
                "labor_concept": f["labor_concept"],
                "requirement_code": f["requirement_code"],
                "criticality": f["criticality"],
            }
        else:
            # Keep the highest substantiated obligation for the same obligation_uid (no double-counting)
            cur = by_uid[uid]
            cur["potential"] = max(cur["potential"], pot)
            cur["confirmed"] = max(cur["confirmed"], conf)
            cur["regularized"] = max(cur["regularized"], reg)
            cur["pending"] = max(Decimal("0.00"), cur["confirmed"] - cur["regularized"])

    tot_pot = sum((v["potential"] for v in by_uid.values()), Decimal("0.00"))
    tot_conf = sum((v["confirmed"] for v in by_uid.values()), Decimal("0.00"))
    tot_reg = sum((v["regularized"] for v in by_uid.values()), Decimal("0.00"))
    tot_pend = max(Decimal("0.00"), tot_conf - tot_reg)

    rem_diff = Decimal("0.00")
    prev_diff = Decimal("0.00")
    ben_diff = Decimal("0.00")
    pol_diff = Decimal("0.00")
    for v in by_uid.values():
        ft = str(v["finding_type"])
        req = str(v["requirement_code"])
        concept_low = str(v["labor_concept"] or "").strip().lower()
        amt = v["confirmed"]
        if amt <= Decimal("0.00"):
            continue
        if ft == "FALTA_COBERTURA_ACREDITADA" or req in ("REQ-02", "REQ-03") or concept_low in ("sctr salud", "sctr pensión", "sctr pension", "vida ley"):
            pol_diff += amt
        elif ft == "DIFERENCIA_BENEFICIOS_SOCIALES" or req in ("REQ-12", "REQ-13", "REQ-14", "REQ-15"):
            ben_diff += amt
        elif ft == "DIFERENCIA_PREVISIONAL" or req in ("REQ-06", "REQ-07", "REQ-11") or concept_low in ("afp fondo", "afp seguro", "afp comisión", "afp comision", "onp", "essalud", "quinta categoría", "quinta categoria"):
            prev_diff += amt
        else:
            rem_diff += amt

    return {
        "unique_obligations_count": len(by_uid),
        "contingency_potential": money_str(tot_pot),
        "contingency_confirmed": money_str(tot_conf),
        "contingency_regularized": money_str(tot_reg),
        "contingency_pending": money_str(tot_pend),
        "diff_remunerativas": money_str(rem_diff),
        "diff_previsionales": money_str(prev_diff),
        "diff_beneficios_sociales": money_str(ben_diff),
        "diff_seguros_polizas": money_str(pol_diff),
    }


def _compute_payroll_concepts_compliance(
    db: Database,
    period_ids: list[str],
    findings: list[dict[str, Any]],
    worker_id: str | None = None,
) -> dict[str, Any]:
    """
    Single-source-of-truth calculation for % Cumplimiento Laboral over Worker × 27 Economic Payroll Concepts:
      Total Evaluaciones Auditadas = (Trabajadores × Periodos auditados) × 27 conceptos económicos
      Evaluaciones Observadas      = hallazgos abiertos (status != CERRADO) en esos 27 conceptos
      Evaluaciones Conformes       = Total Auditadas − Observadas
      % Cumplimiento Laboral       = (Conformes / Total Auditadas) × 100
    Excludes insurance policies (SCTR salud, SCTR pensión, Vida Ley) and never mixes confusing 'NA'.
    """
    n_concepts = len(ECONOMIC_CONCEPTS_PAYROLL)
    if not period_ids:
        return {
            "worker_period_slots": 0,
            "concepts_count": n_concepts,
            "total_audited": 0,
            "conform": 0,
            "observed": 0,
            "cumplimiento_laboral": _safe_pct(0, 0),
            "matrix": [],
        }

    ph = ",".join("?" for _ in period_ids)
    if worker_id:
        slots_row = db.fetch_one(
            f"SELECT COUNT(*) AS cnt FROM payroll_records WHERE period_id IN ({ph}) AND worker_id = ?",
            (*period_ids, worker_id),
        )
        slots = int(slots_row["cnt"] or 0)
        if slots == 0:
            slots = len(period_ids)
    else:
        slots_row = db.fetch_one(
            f"SELECT COUNT(*) AS cnt FROM payroll_records WHERE period_id IN ({ph})",
            tuple(period_ids),
        )
        slots = int(slots_row["cnt"] or 0)
        if slots == 0:
            # Fallback to registered workers of those periods' contractors
            fb_row = db.fetch_one(
                f"""SELECT COUNT(*) AS cnt
                    FROM supervision_periods sp
                    JOIN workers w ON w.contractor_id = sp.contractor_id
                    WHERE sp.id IN ({ph})""",
                tuple(period_ids),
            )
            slots = int(fb_row["cnt"] or 0)

    total_audited = slots * n_concepts

    # Map open findings onto the 27 economic concepts (deduplicated per period+worker+concept)
    obs_by_code: dict[str, dict[tuple[str, str], dict[str, Any]]] = {}
    for f in findings:
        if f.get("status") == "CERRADO":
            continue
        if worker_id and f.get("worker_id") != worker_id:
            continue
        cname = str(f.get("labor_concept") or "").strip().lower()
        ec = ECONOMIC_CONCEPT_BY_NAME.get(cname)
        if not ec:
            continue
        key = (str(f.get("period_id") or ""), str(f.get("worker_id") or f.get("id") or ""))
        bucket = obs_by_code.setdefault(ec["code"], {})
        if key not in bucket:
            bucket[key] = f

    total_observed = 0
    matrix: list[dict[str, Any]] = []
    for ec in ECONOMIC_CONCEPTS_PAYROLL:
        obs_map = obs_by_code.get(ec["code"], {})
        obs_cnt = len(obs_map)
        conf_cnt = max(0, slots - obs_cnt)
        total_observed += obs_cnt
        pend_sum = sum((dec(f.get("contingency_pending")) for f in obs_map.values()), Decimal("0.00"))
        pct = _safe_pct(conf_cnt, slots)
        first_f = next(iter(obs_map.values()), None)
        matrix.append({
            "seq": ec["seq"],
            "code": ec["code"],
            "name": ec["name"],
            "excel_name": ec["excel_name"],
            "nature": ec["nature"],
            "kpi_flag": ec["kpi_flag"],
            "req": ec["req"],
            "evaluated_count": slots,
            "exigible_count": slots,
            "conform_count": conf_cnt,
            "non_conform_count": obs_cnt,
            "na_count": 0,
            "compliance_pct": pct["value"],
            "compliance_display": pct["display"],
            "economic_difference": money_str(pend_sum),
            "sample_finding_id": first_f["id"] if first_f else None,
            "sample_finding_code": first_f["code"] if first_f else None,
        })

    total_conform = max(0, total_audited - total_observed)
    return {
        "worker_period_slots": slots,
        "concepts_count": n_concepts,
        "total_audited": total_audited,
        "conform": total_conform,
        "observed": total_observed,
        "cumplimiento_laboral": _safe_pct(total_conform, total_audited),
        "matrix": matrix,
    }


def _compute_gross_payroll(db: Database, period_ids: list[str], worker_id: str | None = None) -> Decimal:
    """Compute exact total gross payroll (planilla bruta) from payroll_records for the selected periods."""
    if not period_ids:
        return Decimal("0.00")
    ph = ",".join("?" for _ in period_ids)
    sql = f"SELECT boleta_total_income, plame_declared_income, boleta_base_salary FROM payroll_records WHERE period_id IN ({ph})"
    params: list[Any] = list(period_ids)
    if worker_id:
        sql += " AND worker_id = ?"
        params.append(worker_id)
    rows = db.fetch_all(sql, tuple(params))
    total = Decimal("0.00")
    for r in rows:
        gross = dec(r.get("boleta_total_income"))
        if gross <= 0:
            gross = dec(r.get("plame_declared_income"))
        if gross <= 0:
            gross = dec(r.get("boleta_base_salary"))
        total += gross
    return total


def _compute_economic_risk_ratio(pending: Decimal, gross_payroll: Decimal) -> dict[str, Any]:
    """
    Compute % Economic Risk = (Pending Contingency / Gross Payroll) * 100.
    Explicitly separate from % Cumplimiento Laboral and % Cumplimiento Documental.
    """
    if gross_payroll <= 0:
        return {
            "gross_payroll_total": money_str(Decimal("0.00")),
            "economic_risk_pct": None,
            "economic_risk_display": "Sin planilla",
            "economic_risk_level": "SIN_DATOS",
        }
    pct = (pending / gross_payroll * Decimal(100)).quantize(Decimal("0.01"))
    pct_val = float(pct)
    if pct_val <= 0:
        lvl = "SIN_RIESGO"
    elif pct_val < 2.0:
        lvl = "BAJO"
    elif pct_val < 5.0:
        lvl = "MODERADO"
    elif pct_val < 10.0:
        lvl = "ALTO"
    else:
        lvl = "CRITICO"
    return {
        "gross_payroll_total": money_str(gross_payroll),
        "economic_risk_pct": pct_val,
        "economic_risk_display": f"{pct:.2f}%",
        "economic_risk_level": lvl,
    }


def _build_period_filter(filters: dict[str, Any], alias: str = "sp") -> tuple[str, list[Any]]:
    clauses: list[str] = ["1=1"]
    params: list[Any] = []
    if filters.get("client_id"):
        clauses.append(f"{alias}.client_id = ?")
        params.append(filters["client_id"])
    if filters.get("project_id"):
        clauses.append(f"{alias}.project_id = ?")
        params.append(filters["project_id"])
    if filters.get("service_contract_id"):
        clauses.append(f"{alias}.service_contract_id = ?")
        params.append(filters["service_contract_id"])
    if filters.get("contractor_id"):
        clauses.append(f"{alias}.contractor_id = ?")
        params.append(filters["contractor_id"])
    if filters.get("period_code"):
        clauses.append(f"{alias}.period_code = ?")
        params.append(filters["period_code"])
    if filters.get("period_id"):
        clauses.append(f"{alias}.id = ?")
        params.append(filters["period_id"])
    return " AND ".join(clauses), params


def compute_dashboard_kpis(db: Database, filters: dict[str, Any]) -> dict[str, Any]:
    """Compute all real-time KPIs, risk distributions, rankings, and monthly trends directly from DB."""
    where_sp, params_sp = _build_period_filter(filters, "sp")
    periods = db.fetch_all(
        f"""SELECT sp.*, c.business_name AS contractor_name, c.company_type, p.name AS project_name,
                   cl.business_name AS client_name
            FROM supervision_periods sp
            JOIN contractors c ON c.id = sp.contractor_id
            JOIN projects p ON p.id = sp.project_id
            JOIN clients cl ON cl.id = sp.client_id
            WHERE {where_sp}""",
        tuple(params_sp),
    )
    period_ids = [p["id"] for p in periods]
    contractor_ids = list({p["contractor_id"] for p in periods})

    if not period_ids:
        empty_pct = _safe_pct(0, 0)
        return {
            "general": {
                "contractors_registered": 0, "contractors_supervised": 0,
                "workers_registered": 0, "workers_evaluated": 0, "workers_affected": 0,
                "reqs_applicable": 0, "reqs_submitted": 0, "reqs_pending": 0,
                "reqs_observed": 0, "reqs_conform": 0, "reqs_not_applicable": 0,
                "econ_concepts_total": 0, "econ_concepts_applicable": 0,
                "econ_concepts_conform": 0, "econ_concepts_non_conform": 0, "econ_concepts_na": 0,
                "avance_documental": empty_pct, "cumplimiento_documental": empty_pct,
                "cumplimiento_laboral": empty_pct, "cobertura_evaluacion": empty_pct,
                "cobertura_trabajadores": empty_pct, "tasa_subsanacion": empty_pct,
                "cumplimiento_plazos": empty_pct,
                "controls_pending": 0, "controls_insufficient": 0,
                "coverage_warning": True,
            },
            "economic": {
                **compute_deduplicated_contingencies([]),
                **_compute_economic_risk_ratio(Decimal("0.00"), Decimal("0.00")),
            },
            "risks": {
                "critico": 0, "alto": 0, "medio": 0, "bajo": 0,
                "overdue_findings": 0, "recidivists": 0, "total_findings": 0,
            },
            "charts": {
                "contractor_ranking": [], "monthly_evolution": [],
                "findings_by_requirement": [], "findings_by_criticality": [],
                "contingencies_by_concept": [], "remediation_status": [],
                "affected_workers_by_type": [], "risk_matrix": [],
                "risk_matrix_5x5": build_risk_matrix_5x5([]),
                "economic_concepts_matrix": [],
                "risk_history_by_company": {"periods": [], "companies": []},
            },
        }

    ph = ",".join("?" for _ in period_ids)
    c_ph = ",".join("?" for _ in contractor_ids)

    # Contractors count
    reg_contractors_sql = "SELECT COUNT(*) AS cnt FROM contractors WHERE 1=1"
    reg_params: list[Any] = []
    if filters.get("client_id"):
        reg_contractors_sql += " AND client_id = ?"
        reg_params.append(filters["client_id"])
    if filters.get("contractor_id"):
        reg_contractors_sql += " AND id = ?"
        reg_params.append(filters["contractor_id"])
    contractors_registered = db.fetch_one(reg_contractors_sql, tuple(reg_params))["cnt"]

    # Workers count
    workers_registered = db.fetch_one(
        f"SELECT COUNT(*) AS cnt FROM workers WHERE contractor_id IN ({c_ph})",
        tuple(contractor_ids),
    )["cnt"]
    workers_evaluated = db.fetch_one(
        f"SELECT COUNT(DISTINCT worker_id) AS cnt FROM payroll_records WHERE period_id IN ({ph})",
        tuple(period_ids),
    )["cnt"]

    # Period Requirements (17 per period)
    pr_rows = db.fetch_all(
        f"SELECT * FROM period_requirements WHERE period_id IN ({ph})",
        tuple(period_ids),
    )
    applicable_prs = [r for r in pr_rows if r["is_applicable"]]
    na_prs = [r for r in pr_rows if not r["is_applicable"]]
    reqs_applicable = len(applicable_prs)
    reqs_submitted = sum(
        1 for r in applicable_prs
        if r["doc_status"] in ("PRESENTADO", "EN_REVISION", "OBSERVADO", "SUBSANACION_PRESENTADA", "CONFORME")
    )
    reqs_pending = sum(1 for r in applicable_prs if r["doc_status"] in ("PENDIENTE", "BORRADOR", "VENCIDO"))
    reqs_observed = sum(1 for r in applicable_prs if r["doc_status"] in ("OBSERVADO", "SUBSANACION_PRESENTADA"))
    reqs_conform = sum(1 for r in applicable_prs if r["doc_status"] == "CONFORME")

    # Validation Controls (for coverage monitoring)
    eval_rows = db.fetch_all(
        f"""SELECT ve.*, vc.criterion_code, vc.validation_type, vc.evaluated_concept, vc.labor_category
            FROM validation_evaluations ve
            JOIN validation_criteria vc ON vc.id = ve.criterion_id
            WHERE ve.period_id IN ({ph})""",
        tuple(period_ids),
    )
    app_evals = [e for e in eval_rows if e["result"] != "NO_APLICABLE"]
    conclusive_evals = [e for e in app_evals if e["result"] in ("CONFORME", "NO_CONFORME")]
    controls_pending = sum(1 for e in app_evals if e["result"] in ("PENDIENTE_EVALUACION", "REQUIERE_REVISION_ESPECIALIZADA"))
    controls_insufficient = sum(1 for e in app_evals if e["result"] == "INFORMACION_INSUFICIENTE")

    # Findings
    f_where = f"period_id IN ({ph})"
    f_params: list[Any] = list(period_ids)
    if filters.get("requirement_code"):
        f_where += " AND requirement_code = ?"
        f_params.append(filters["requirement_code"])
    if filters.get("criticality"):
        f_where += " AND criticality = ?"
        f_params.append(filters["criticality"])
    if filters.get("status"):
        f_where += " AND status = ?"
        f_params.append(filters["status"])
    if filters.get("worker_id"):
        f_where += " AND worker_id = ?"
        f_params.append(filters["worker_id"])

    findings = db.fetch_all(f"SELECT * FROM findings WHERE {f_where}", tuple(f_params))
    workers_affected = len({f["worker_id"] for f in findings if f.get("worker_id") and f.get("status") != "CERRADO"})

    # Official % Cumplimiento Laboral = Conformes / (Trabajadores × 27 conceptos económicos) × 100
    payroll_comp = _compute_payroll_concepts_compliance(
        db, period_ids, findings, worker_id=filters.get("worker_id")
    )

    notified_findings = [f for f in findings if f["notified_at"] is not None]
    closed_remediated = [f for f in notified_findings if f["status"] == "CERRADO"]
    today_iso = now_iso()[:10]
    overdue_findings = sum(
        1 for f in findings
        if f["status"] != "CERRADO" and f.get("remediation_due_date") and f["remediation_due_date"] < today_iso
    )
    recidivists = sum(1 for f in findings if f["is_recidivist"])

    # Deadline compliance (periods submitted on time + remediated findings closed on time)
    activities_total = 0
    activities_on_time = 0
    for p in periods:
        if p["submitted_at"] or p["submission_deadline"] < today_iso:
            activities_total += 1
            if p["submitted_at"] and p["submitted_at"][:10] <= p["submission_deadline"]:
                activities_on_time += 1
    for f in notified_findings:
        if f["closed_at"] or (f.get("remediation_due_date") and f["remediation_due_date"] < today_iso):
            activities_total += 1
            if f["closed_at"] and f.get("remediation_due_date") and f["closed_at"][:10] <= f["remediation_due_date"]:
                activities_on_time += 1

    avance_doc = _safe_pct(reqs_submitted, reqs_applicable)
    cump_doc = _safe_pct(reqs_conform, reqs_applicable)
    cump_lab = payroll_comp["cumplimiento_laboral"]
    cob_eval = _safe_pct(len(conclusive_evals), len(app_evals)) if app_evals else _safe_pct(payroll_comp["total_audited"], payroll_comp["total_audited"])
    cob_trab = _safe_pct(workers_evaluated, workers_registered)
    tasa_sub = _safe_pct(len(closed_remediated), len(notified_findings))
    cump_plazos = _safe_pct(activities_on_time, activities_total)

    economic = compute_deduplicated_contingencies(findings)
    gross_payroll_total = _compute_gross_payroll(db, period_ids, worker_id=filters.get("worker_id"))
    economic.update(_compute_economic_risk_ratio(dec(economic["contingency_pending"]), gross_payroll_total))

    # Risk breakdown
    crit_counts = {"CRITICO": 0, "ALTO": 0, "MEDIO": 0, "BAJO": 0}
    for f in findings:
        if f["criticality"] in crit_counts and f["status"] != "CERRADO":
            crit_counts[f["criticality"]] += 1

    # Charts Data
    # 1. Ranking by contractor
    contractor_ranking = []
    for cid in contractor_ids:
        c_periods = [p for p in periods if p["contractor_id"] == cid]
        c_pids = [p["id"] for p in c_periods]
        c_pids_set = set(c_pids)
        c_prs = [r for r in applicable_prs if r["period_id"] in c_pids_set]
        c_finds = [f for f in findings if f["contractor_id"] == cid]
        c_econ = compute_deduplicated_contingencies(c_finds)
        c_doc_pct = _safe_pct(sum(1 for r in c_prs if r["doc_status"] == "CONFORME"), len(c_prs))
        c_lab_comp = _compute_payroll_concepts_compliance(db, c_pids, c_finds)
        c_lab_pct = c_lab_comp["cumplimiento_laboral"]
        c_gross = _compute_gross_payroll(db, c_pids)
        c_risk_ratio = _compute_economic_risk_ratio(dec(c_econ["contingency_pending"]), c_gross)
        contractor_ranking.append({
            "contractor_id": cid,
            "contractor_name": c_periods[0]["contractor_name"],
            "company_type": c_periods[0]["company_type"],
            "cumplimiento_documental": c_doc_pct["value"] or 0.0,
            "cumplimiento_laboral": c_lab_pct["value"] or 0.0,
            "open_findings": sum(1 for f in c_finds if f["status"] != "CERRADO"),
            "critical_findings": sum(1 for f in c_finds if f["criticality"] == "CRITICO" and f["status"] != "CERRADO"),
            "gross_payroll_total": float(c_gross),
            "contingency_pending": float(dec(c_econ["contingency_pending"])),
            "economic_risk_pct": c_risk_ratio["economic_risk_pct"],
            "economic_risk_display": c_risk_ratio["economic_risk_display"],
            "economic_risk_level": c_risk_ratio["economic_risk_level"],
            "accreditation_status": c_periods[-1]["accreditation_status"],
        })
    contractor_ranking.sort(key=lambda x: (-x["cumplimiento_laboral"], x["contingency_pending"]))

    # 2. Monthly Evolution (using all matching periods ignoring single period_code filter if desired, or filtered periods)
    evo_filters = {k: v for k, v in filters.items() if k not in ("period_code", "period_id")}
    evo_where, evo_params = _build_period_filter(evo_filters, "sp")
    all_evo_periods = db.fetch_all(
        f"SELECT id, period_code FROM supervision_periods sp WHERE {evo_where} ORDER BY period_code ASC",
        tuple(evo_params),
    )
    by_month: dict[str, list[str]] = {}
    for p in all_evo_periods:
        by_month.setdefault(p["period_code"], []).append(p["id"])
    monthly_evolution = []
    for pcode, pids in sorted(by_month.items()):
        mph = ",".join("?" for _ in pids)
        m_prs = db.fetch_all(f"SELECT * FROM period_requirements WHERE period_id IN ({mph}) AND is_applicable = 1", tuple(pids))
        m_finds = db.fetch_all(f"SELECT * FROM findings WHERE period_id IN ({mph})", tuple(pids))
        m_econ = compute_deduplicated_contingencies(m_finds)
        m_doc = _safe_pct(sum(1 for r in m_prs if r["doc_status"] == "CONFORME"), len(m_prs))
        m_lab = _compute_payroll_concepts_compliance(db, pids, m_finds)["cumplimiento_laboral"]
        monthly_evolution.append({
            "period_code": pcode,
            "cumplimiento_documental": m_doc["value"] or 0.0,
            "cumplimiento_laboral": m_lab["value"] or 0.0,
            "contingency_confirmed": float(dec(m_econ["contingency_confirmed"])),
            "contingency_pending": float(dec(m_econ["contingency_pending"])),
            "findings_count": len(m_finds),
        })

    # 3. Findings by Requirement (clearly distinguishing Identified, Pending, and Remediated)
    req_names = {
        r["code"]: r["name"]
        for r in db.fetch_all("SELECT code, name FROM requirement_catalog")
    }
    by_req: dict[str, dict[str, Any]] = {}
    for f in findings:
        rc = f["requirement_code"]
        bucket = by_req.setdefault(rc, {
            "code": rc,
            "name": req_names.get(rc, rc),
            "count": 0,
            "identified": 0,
            "pending": 0,
            "partial": 0,
            "remediated": 0,
            "pending_amount": Decimal("0.00"),
        })
        bucket["count"] += 1
        bucket["identified"] += 1
        if f["status"] == "CERRADO":
            bucket["remediated"] += 1
        else:
            bucket["pending"] += 1
            if f["status"] == "SUBSANADO_PARCIALMENTE":
                bucket["partial"] += 1
            bucket["pending_amount"] += dec(f["contingency_pending"])
    findings_by_requirement = [
        {
            **v,
            "pending_amount": float(v["pending_amount"]),
        }
        for v in sorted(by_req.values(), key=lambda x: (-x["pending"], -x["count"], x["code"]))
    ]

    # 4. Contingencies by Concept (with exact % share of total concept contingency)
    by_concept: dict[str, Decimal] = {}
    seen_uids: set[str] = set()
    for f in findings:
        if f["obligation_uid"] in seen_uids:
            continue
        seen_uids.add(f["obligation_uid"])
        amt = dec(f["contingency_confirmed"]) if dec(f["contingency_confirmed"]) > 0 else dec(f["contingency_potential"])
        if amt > 0:
            by_concept[f["labor_concept"]] = by_concept.get(f["labor_concept"], Decimal("0.00")) + amt
    total_concept_amt = sum(by_concept.values(), Decimal("0.00"))
    contingencies_by_concept = [
        {
            "concept": k,
            "amount": float(v),
            "pct": float((v / total_concept_amt * Decimal(100)).quantize(Decimal("0.1"))) if total_concept_amt > 0 else 0.0,
        }
        for k, v in sorted(by_concept.items(), key=lambda x: -x[1])
    ]

    # 5. Remediation status
    rem_status_counts: dict[str, int] = {}
    for f in findings:
        rem_status_counts[f["status"]] = rem_status_counts.get(f["status"], 0) + 1
    remediation_status = [{"status": k, "count": v} for k, v in rem_status_counts.items()]

    # 6. Affected workers by obligation type
    by_type_workers: dict[str, set[str]] = {}
    for f in findings:
        if f.get("worker_id"):
            by_type_workers.setdefault(f["finding_type"], set()).add(f["worker_id"])
    affected_workers_by_type = [
        {"finding_type": k, "workers": len(v)}
        for k, v in sorted(by_type_workers.items(), key=lambda x: -len(x[1]))
    ]

    # 7. Risk Matrix (Criticality summary + official 5x5 P × I Heatmap)
    risk_matrix = []
    for crit in ("CRITICO", "ALTO", "MEDIO", "BAJO"):
        open_c = [f for f in findings if f["criticality"] == crit and f["status"] != "CERRADO"]
        rmeta = RISK_LEVEL_BY_CODE[crit]
        risk_matrix.append({
            "criticality": crit,
            "label": rmeta["label"],
            "range_text": rmeta["range_text"],
            "action": rmeta["action"],
            "open_count": len(open_c),
            "recidivist_count": sum(1 for f in open_c if f["is_recidivist"]),
            "workers_affected": len({f["worker_id"] for f in open_c if f.get("worker_id")}),
            "contingency_pending": float(dec(compute_deduplicated_contingencies(open_c)["contingency_pending"])),
        })
    risk_matrix_5x5 = build_risk_matrix_5x5(findings)

    # 8. Matrix of the 27 Economic Payroll Concepts (Worker × 27 concepts, excluding insurance policies)
    economic_concepts_matrix = payroll_comp["matrix"]

    # 9. Historical Risk Summary by Company (multi-company dot/line chart across all months)
    hist_filters = {k: v for k, v in filters.items() if k not in ("period_code", "period_id")}
    hist_where, hist_params = _build_period_filter(hist_filters, "sp")
    hist_periods = db.fetch_all(
        f"""SELECT sp.id, sp.period_code, sp.contractor_id,
                   COALESCE(NULLIF(c.trade_name, ''), c.business_name) AS short_name,
                   c.business_name AS full_name
            FROM supervision_periods sp
            JOIN contractors c ON c.id = sp.contractor_id
            WHERE {hist_where}
            ORDER BY sp.period_code ASC, c.business_name ASC""",
        tuple(hist_params),
    )
    hist_months = sorted({p["period_code"] for p in hist_periods})
    hist_by_comp: dict[str, dict[str, Any]] = {}
    for p in hist_periods:
        cid_h = p["contractor_id"]
        if cid_h not in hist_by_comp:
            hist_by_comp[cid_h] = {
                "contractor_id": cid_h,
                "name": p["short_name"],
                "full_name": p["full_name"],
                "by_month_pids": {},
            }
        hist_by_comp[cid_h]["by_month_pids"].setdefault(p["period_code"], []).append(p["id"])

    hist_companies = []
    for cid_h, cinfo in sorted(hist_by_comp.items(), key=lambda x: x[1]["name"]):
        acc_pend = Decimal("0.00")
        pts = []
        for pm in hist_months:
            pids_m = cinfo["by_month_pids"].get(pm, [])
            if pids_m:
                mph_h = ",".join("?" for _ in pids_m)
                f_m = db.fetch_all(f"SELECT * FROM findings WHERE period_id IN ({mph_h})", tuple(pids_m))
                ec_m = compute_deduplicated_contingencies(f_m)
                m_conf = dec(ec_m["contingency_confirmed"])
                m_reg = dec(ec_m["contingency_regularized"])
                m_pend = dec(ec_m["contingency_pending"])
                acc_pend = max(Decimal("0.00"), acc_pend + m_pend)
                open_cnt = sum(1 for f in f_m if f["status"] != "CERRADO")
                max_sc = max((int(f.get("risk_score") or 0) for f in f_m if f["status"] != "CERRADO"), default=0)
            else:
                m_conf = Decimal("0.00")
                m_reg = Decimal("0.00")
                m_pend = Decimal("0.00")
                open_cnt = 0
                max_sc = 0
            pts.append({
                "period_code": pm,
                "confirmed": float(m_conf),
                "regularized": float(m_reg),
                "pending": float(m_pend),
                "accumulated_pending": float(acc_pend),
                "open_findings": open_cnt,
                "max_risk_score": max_sc,
            })
        hist_companies.append({
            "contractor_id": cid_h,
            "name": cinfo["name"],
            "full_name": cinfo["full_name"],
            "points": pts,
        })
    risk_history_by_company = {"periods": hist_months, "companies": hist_companies}

    return {
        "general": {
            "contractors_registered": contractors_registered,
            "contractors_supervised": len(contractor_ids),
            "workers_registered": workers_registered,
            "workers_evaluated": workers_evaluated,
            "workers_affected": workers_affected,
            "reqs_applicable": reqs_applicable,
            "reqs_submitted": reqs_submitted,
            "reqs_pending": reqs_pending,
            "reqs_observed": reqs_observed,
            "reqs_conform": reqs_conform,
            "reqs_not_applicable": len(na_prs),
            "econ_concepts_total": payroll_comp["total_audited"],
            "econ_concepts_applicable": payroll_comp["total_audited"],
            "econ_concepts_conform": payroll_comp["conform"],
            "econ_concepts_non_conform": payroll_comp["observed"],
            "econ_concepts_na": 0,
            "econ_concepts_base_count": payroll_comp["concepts_count"],
            "econ_worker_period_slots": payroll_comp["worker_period_slots"],
            "avance_documental": avance_doc,
            "cumplimiento_documental": cump_doc,
            "cumplimiento_laboral": cump_lab,
            "cobertura_evaluacion": cob_eval,
            "cobertura_trabajadores": cob_trab,
            "tasa_subsanacion": tasa_sub,
            "cumplimiento_plazos": cump_plazos,
            "controls_pending": controls_pending,
            "controls_insufficient": controls_insufficient,
            "coverage_warning": (cob_eval["value"] is None or cob_eval["value"] < 80.0),
        },
        "economic": economic,
        "risks": {
            "critico": crit_counts["CRITICO"],
            "alto": crit_counts["ALTO"],
            "medio": crit_counts["MEDIO"],
            "bajo": crit_counts["BAJO"],
            "overdue_findings": overdue_findings,
            "recidivists": recidivists,
            "total_findings": len(findings),
            "open_findings": sum(1 for f in findings if f["status"] != "CERRADO"),
        },
        "charts": {
            "contractor_ranking": contractor_ranking,
            "monthly_evolution": monthly_evolution,
            "findings_by_requirement": findings_by_requirement,
            "findings_by_criticality": [
                {"criticality": k, "count": crit_counts[k]} for k in ("CRITICO", "ALTO", "MEDIO", "BAJO")
            ],
            "contingencies_by_concept": contingencies_by_concept,
            "remediation_status": remediation_status,
            "affected_workers_by_type": affected_workers_by_type,
            "risk_matrix": risk_matrix,
            "risk_matrix_5x5": risk_matrix_5x5,
            "economic_concepts_matrix": economic_concepts_matrix,
            "risk_history_by_company": risk_history_by_company,
        },
    }


def evaluate_period_accreditation(db: Database, period_id: str) -> dict[str, Any]:
    """
    Evaluate technical accreditation status (Section 28) based on real DB metrics.
    Rule: NEVER emit CONFORME when critical findings are open or mandatory controls are pending / coverage < 80%.
    """
    period = db.fetch_one("SELECT * FROM supervision_periods WHERE id = ?", (period_id,))
    if not period:
        raise ValueError("Periodo no encontrado.")

    kpis = compute_dashboard_kpis(db, {"period_id": period_id})
    gen = kpis["general"]
    risks = kpis["risks"]
    econ = kpis["economic"]

    mandatory_pending = db.fetch_one(
        """SELECT COUNT(*) AS cnt
           FROM validation_evaluations ve
           JOIN validation_criteria vc ON vc.id = ve.criterion_id
           WHERE ve.period_id = ? AND vc.is_mandatory_for_accreditation = 1
             AND ve.result IN ('PENDIENTE_EVALUACION', 'INFORMACION_INSUFICIENTE', 'REQUIERE_REVISION_ESPECIALIZADA')""",
        (period_id,),
    )["cnt"]

    reasons: list[str] = []
    if period["status"] == "HABILITADO" and gen["reqs_submitted"] == 0:
        suggested = "PENDIENTE_PRESENTACION"
        reasons.append("El contratista aún no ha presentado documentación formal del periodo.")
    elif gen["cobertura_evaluacion"]["value"] is None or gen["cobertura_evaluacion"]["value"] == 0:
        suggested = "PENDIENTE_EVALUACION"
        reasons.append("Controles de evaluación laboral aún pendientes de ejecución.")
    elif mandatory_pending > 0 or (gen["cobertura_evaluacion"]["value"] or 0) < 80.0:
        suggested = "EN_EVALUACION"
        reasons.append(
            f"Cobertura de evaluación insuficiente ({gen['cobertura_evaluacion']['display']}) o {mandatory_pending} control(es) indispensable(s) pendiente(s)."
        )
    elif risks["critico"] > 0:
        suggested = "NO_CONFORME"
        reasons.append(f"Existen {risks['critico']} hallazgo(s) de criticidad CRÍTICA abiertos. No procede conformidad.")
    elif risks["alto"] > 0 or dec(econ["contingency_pending"]) > Decimal("0.00"):
        suggested = "NO_CONFORME" if risks["alto"] >= 2 else "PENDIENTE_DECISION_CLIENTE"
        reasons.append(
            f"Existen {risks['alto']} hallazgo(s) ALTO(s) y contingencia pendiente de S/ {econ['contingency_pending']}."
        )
    elif risks["medio"] > 0 or risks["bajo"] > 0:
        suggested = "CONFORME_CON_OBSERVACIONES_PERMITIDAS"
        reasons.append("Sin hallazgos críticos ni altos; observaciones menores permitidas bajo seguimiento.")
    else:
        suggested = "CONFORME"
        reasons.append("Cumplimiento documental y laboral conforme, sin hallazgos críticos ni contingencias abiertas.")

    return {
        "period_id": period_id,
        "suggested_status": suggested,
        "current_status": period["accreditation_status"],
        "reasons": reasons,
        "metrics": {
            "cumplimiento_documental": gen["cumplimiento_documental"]["display"],
            "cumplimiento_laboral": gen["cumplimiento_laboral"]["display"],
            "cobertura_evaluacion": gen["cobertura_evaluacion"]["display"],
            "critical_open": risks["critico"],
            "high_open": risks["alto"],
            "mandatory_pending": mandatory_pending,
            "contingency_pending": econ["contingency_pending"],
        },
    }


def compute_economic_concepts_compliance(
    db: Database,
    filters: dict[str, Any],
    worker_id: str | None = None,
) -> dict[str, Any]:
    """
    Compute the 30 Economic Payroll Concepts compliance matrix (`ECON-01..ECON-30`),
    either consolidated for the filtered scope OR drilled down to a specific worker!
    Formula: % Cumplimiento Laboral = Conceptos económicos conformes / Conceptos económicos exigibles × 100.
    """
    where_sp, params_sp = _build_period_filter(filters, "sp")
    periods = db.fetch_all(
        f"""SELECT sp.id, sp.period_code, sp.contractor_id, c.business_name AS contractor_name
            FROM supervision_periods sp
            JOIN contractors c ON c.id = sp.contractor_id
            WHERE {where_sp}""",
        tuple(params_sp),
    )
    period_ids = [p["id"] for p in periods]
    contractor_ids = list({p["contractor_id"] for p in periods})

    if not period_ids:
        return {
            "mode": "worker" if worker_id else "consolidated",
            "worker": None,
            "workers": [],
            "summary": {
                "cumplimiento_laboral": _safe_pct(0, 0),
                "conform": 0,
                "applicable": 0,
                "non_conform": 0,
                "na": 30,
                "total_difference": "0.00",
            },
            "concepts": [],
        }

    ph = ",".join("?" for _ in period_ids)
    c_ph = ",".join("?" for _ in contractor_ids)
    workers = db.fetch_all(
        f"""SELECT w.id, w.dni, w.full_name, w.position, w.contractor_id,
                   COALESCE(NULLIF(c.trade_name, ''), c.business_name) AS contractor_short,
                   c.business_name AS contractor_name
            FROM workers w
            JOIN contractors c ON c.id = w.contractor_id
            WHERE w.contractor_id IN ({c_ph})
            ORDER BY c.business_name ASC, w.full_name ASC""",
        tuple(contractor_ids),
    )

    if not worker_id:
        kpis = compute_dashboard_kpis(db, filters)
        g = kpis["general"]
        concepts = kpis["charts"]["economic_concepts_matrix"]
        tot_diff = sum((dec(c["economic_difference"]) for c in concepts), Decimal("0.00"))
        return {
            "mode": "consolidated",
            "worker": None,
            "workers": workers,
            "summary": {
                "cumplimiento_laboral": g["cumplimiento_laboral"],
                "conform": g["econ_concepts_conform"],
                "applicable": g["econ_concepts_applicable"],
                "non_conform": g["econ_concepts_non_conform"],
                "na": 0,
                "concepts_count": g.get("econ_concepts_base_count", len(ECONOMIC_CONCEPTS_PAYROLL)),
                "worker_period_slots": g.get("econ_worker_period_slots", 0),
                "total_difference": money_str(tot_diff),
            },
            "concepts": concepts,
        }

    worker_row = db.fetch_one(
        """SELECT w.id, w.dni, w.full_name, w.position, w.labor_regime, w.pension_system,
                  w.contractor_id, c.business_name AS contractor_name
           FROM workers w
           JOIN contractors c ON c.id = w.contractor_id
           WHERE w.id = ?""",
        (worker_id,),
    )
    if not worker_row:
        raise ValueError("Trabajador no encontrado.")

    wp_rows = db.fetch_all(
        f"""SELECT wp.*, sp.period_code
            FROM payroll_workpapers wp
            JOIN supervision_periods sp ON sp.id = wp.period_id
            WHERE wp.period_id IN ({ph}) AND wp.worker_id = ?""",
        (*period_ids, worker_id),
    )
    finding_rows = db.fetch_all(
        f"""SELECT f.*, sp.period_code
            FROM findings f
            JOIN supervision_periods sp ON sp.id = f.period_id
            WHERE f.period_id IN ({ph}) AND f.worker_id = ?""",
        (*period_ids, worker_id),
    )
    by_econ_wp: dict[str, list[dict[str, Any]]] = {}
    for wp in wp_rows:
        cname = str(wp.get("concept_name") or "").strip().lower()
        ec_meta = ECONOMIC_CONCEPT_BY_NAME.get(cname)
        if ec_meta:
            by_econ_wp.setdefault(ec_meta["code"], []).append(wp)

    by_econ_open_f: dict[str, list[dict[str, Any]]] = {}
    for fi in finding_rows:
        if fi.get("status") == "CERRADO":
            continue
        cname = str(fi.get("labor_concept") or "").strip().lower()
        ec_meta = ECONOMIC_CONCEPT_BY_NAME.get(cname)
        if ec_meta:
            by_econ_open_f.setdefault(ec_meta["code"], []).append(fi)

    w_slots_row = db.fetch_one(
        f"SELECT COUNT(*) AS cnt FROM payroll_records WHERE period_id IN ({ph}) AND worker_id = ?",
        (*period_ids, worker_id),
    )
    w_slots = int(w_slots_row["cnt"] or 0) or len(period_ids)

    concepts_out: list[dict[str, Any]] = []
    tot_conf = 0
    tot_nc = 0
    tot_diff = Decimal("0.00")

    for ec in ECONOMIC_CONCEPTS_PAYROLL:
        rows_wp = by_econ_wp.get(ec["code"], [])
        open_fs = by_econ_open_f.get(ec["code"], [])
        c_nc = len({(f["period_id"], f["worker_id"]) for f in open_fs})
        c_conf = max(0, w_slots - c_nc)
        tot_conf += c_conf
        tot_nc += c_nc

        decl_sum = sum((dec(r["declared_amount"]) for r in rows_wp), Decimal("0.00"))
        recalc_sum = sum((dec(r["recalculated_amount"]) for r in rows_wp), Decimal("0.00"))
        pend_sum = sum((dec(f["contingency_pending"]) for f in open_fs), Decimal("0.00"))
        tot_diff += pend_sum
        pct = _safe_pct(c_conf, w_slots)
        st_lbl = "CONFORME" if c_nc == 0 else "NO_CONFORME"
        first_f = open_fs[0] if open_fs else None
        concepts_out.append({
            "seq": ec["seq"],
            "code": ec["code"],
            "name": ec["name"],
            "excel_name": ec["excel_name"],
            "nature": ec["nature"],
            "kpi_flag": ec["kpi_flag"],
            "req": ec["req"],
            "evaluated_count": w_slots,
            "exigible_count": w_slots,
            "conform_count": c_conf,
            "non_conform_count": c_nc,
            "na_count": 0,
            "status": st_lbl,
            "compliance_pct": pct["value"],
            "compliance_display": pct["display"],
            "declared_amount": money_str(decl_sum),
            "recalculated_amount": money_str(recalc_sum),
            "economic_difference": money_str(pend_sum),
            "sample_finding_id": first_f["id"] if first_f else None,
            "sample_finding_code": first_f["code"] if first_f else None,
            "observation": first_f["description"] if first_f else "Conforme sin observaciones abiertas.",
        })

    tot_audited = w_slots * len(ECONOMIC_CONCEPTS_PAYROLL)
    return {
        "mode": "worker",
        "worker": worker_row,
        "workers": workers,
        "summary": {
            "cumplimiento_laboral": _safe_pct(tot_conf, tot_audited),
            "conform": tot_conf,
            "applicable": tot_audited,
            "non_conform": tot_nc,
            "na": 0,
            "concepts_count": len(ECONOMIC_CONCEPTS_PAYROLL),
            "worker_period_slots": w_slots,
            "total_difference": money_str(tot_diff),
        },
        "concepts": concepts_out,
    }
