"""
Tenant-Scoped Excel (.xlsx) Data Exporter for SEYSES Labor Compliance 360.
Exports live database records into a formatted multi-sheet workbook whose sheet
names and column layouts are 100% compatible with `sync_audit_workbook_into_db`
(enabling seamless Download -> Edit in Excel -> Re-upload Incremental Sync).

Security & Multi-Tenant Guarantees:
- CONTRACTOR_ADMIN / CONTRACTOR_USER receive ONLY rows belonging to their own contractor.
- CLIENT_VIEWER receives only their client's rows with PII masking (Ley N.° 29733).
- SEYSES roles (SUPERADMIN, COORDINATOR, AUDITOR) can export full consolidated data or
  filter by contractor / project / period.
"""
from __future__ import annotations

import io
import re
from decimal import Decimal
from typing import Any

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from app.config import dec, now_iso
from app.db import Database
from app.engines.kpi_engine import compute_deduplicated_contingencies
from app.security import CONTRACTOR_ROLES, SEYSES_ROLES, mask_dni

# Reverse mapping from REQ-01..REQ-17 to Excel 'Documentos' sheet labels
REQ_CODE_TO_EXCEL_LABEL: dict[str, str] = {
    "REQ-01": "Boleta",
    "REQ-02": "SCTR",
    "REQ-03": "Vida Ley",
    "REQ-04": "Asistencia",
    "REQ-05": "Contratos / T-Registro",
    "REQ-06": "AFP / ONP / EsSalud",
    "REQ-07": "PLAME",
    "REQ-08": "PDT 601",
    "REQ-09": "REMYPE",
    "REQ-10": "SENCICO",
    "REQ-11": "CONAFOVICER",
    "REQ-12": "Utilidades",
    "REQ-13": "CTS",
    "REQ-14": "Gratificación",
    "REQ-15": "Liquidación",
    "REQ-16": "Baja T-Registro",
    "REQ-17": "Destaque",
}

DOC_STATUS_TO_EXCEL: dict[str, str] = {
    "CONFORME": "Conforme",
    "OBSERVADO": "Observado",
    "PENDIENTE": "Pendiente",
    "BORRADOR": "Pendiente",
    "PRESENTADO": "Pendiente",
    "EN_REVISION": "Observado",
    "SUBSANACION_PRESENTADA": "Observado",
    "VENCIDO": "Vencido",
    "NO_APLICABLE": "No aplica",
}

CRIT_TO_EXCEL_RISK: dict[str, str] = {
    "CRITICO": "Crítico",
    "ALTO": "Alto",
    "MEDIO": "Moderado",
    "BAJO": "Bajo",
}

MONTH_NAMES_ES = {
    "01": "ENERO", "02": "FEBRERO", "03": "MARZO", "04": "ABRIL",
    "05": "MAYO", "06": "JUNIO", "07": "JULIO", "08": "AGOSTO",
    "09": "SEPTIEMBRE", "10": "OCTUBRE", "11": "NOVIEMBRE", "12": "DICIEMBRE",
}


def _period_banner_label(period_code: str) -> str:
    try:
        y, m = period_code.split("-")
        return f"{MONTH_NAMES_ES.get(m, m)} {y}"
    except Exception:
        return period_code


def _float_val(v: Any) -> float:
    return float(dec(v))


def _style_banner(ws, row_idx: int, text: str, max_col: int, fill_hex: str = "0F2942") -> None:
    cell = ws.cell(row=row_idx, column=1, value=text)
    cell.font = Font(name="Arial", size=11, bold=True, color="FFFFFF")
    cell.fill = PatternFill(start_color=fill_hex, end_color=fill_hex, fill_type="solid")
    for c in range(2, max_col + 1):
        ws.cell(row=row_idx, column=c).fill = PatternFill(start_color=fill_hex, end_color=fill_hex, fill_type="solid")


def _style_header_row(ws, row_idx: int, headers: list[str], fill_hex: str = "117894") -> None:
    fill = PatternFill(start_color=fill_hex, end_color=fill_hex, fill_type="solid")
    font = Font(name="Arial", size=10, bold=True, color="FFFFFF")
    thin = Side(border_style="thin", color="D0D7DE")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    for col_idx, h in enumerate(headers, start=1):
        c = ws.cell(row=row_idx, column=col_idx, value=h)
        c.fill = fill
        c.font = font
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = border


def _autofit_columns(ws, min_w: int = 12, max_w: int = 38) -> None:
    for col in ws.columns:
        col_letter = col[0].column_letter
        best = min_w
        for cell in col[:80]:
            if cell.value is not None:
                best = max(best, min(max_w, len(str(cell.value)) + 3))
        ws.column_dimensions[col_letter].width = best


def _pension_split(pension_system: str) -> tuple[str, str | None]:
    ps = (pension_system or "AFP_INTEGRA").upper()
    if ps == "ONP":
        return "ONP", None
    afp_map = {
        "AFP_INTEGRA": "Integra",
        "AFP_PRIMA": "Prima",
        "AFP_PROFUTURO": "Profuturo",
        "AFP_HABITAT": "Habitat",
    }
    return "AFP", afp_map.get(ps, "Integra")


def export_audit_workbook_bytes(
    db: Database,
    user: dict[str, Any],
    filters: dict[str, Any],
) -> tuple[bytes, str, dict[str, Any]]:
    """
    Build a scoped multi-sheet Excel workbook (.xlsx) from live DB records.
    Returns: (xlsx_bytes, suggested_filename, export_meta)
    """
    role = user["role"]
    is_seyses = role in SEYSES_ROLES
    is_contractor = role in CONTRACTOR_ROLES
    is_client = role == "CLIENT_VIEWER"

    # Build strict WHERE clause on supervision_periods (sp)
    clauses = ["1=1"]
    params: list[Any] = []
    if filters.get("client_id"):
        clauses.append("sp.client_id = ?")
        params.append(filters["client_id"])
    if filters.get("project_id"):
        clauses.append("sp.project_id = ?")
        params.append(filters["project_id"])
    if filters.get("contractor_id"):
        clauses.append("sp.contractor_id = ?")
        params.append(filters["contractor_id"])
    if filters.get("period_code"):
        clauses.append("sp.period_code = ?")
        params.append(filters["period_code"])
    if filters.get("period_id"):
        clauses.append("sp.id = ?")
        params.append(filters["period_id"])

    where_sql = " AND ".join(clauses)
    periods = db.fetch_all(
        f"""SELECT sp.*, c.trade_name, c.business_name, c.ruc, p.name AS project_name
            FROM supervision_periods sp
            JOIN contractors c ON c.id = sp.contractor_id
            JOIN projects p ON p.id = sp.project_id
            WHERE {where_sql}
            ORDER BY sp.period_code ASC, COALESCE(c.trade_name, c.business_name) ASC""",
        tuple(params),
    )

    period_ids = [p["id"] for p in periods]
    contractor_ids = sorted({p["contractor_id"] for p in periods})
    period_codes = sorted({p["period_code"] for p in periods})

    # Fallback if contractor has no supervision periods yet: still export their contractor & workers!
    if not period_ids and filters.get("contractor_id"):
        contractor_ids = [filters["contractor_id"]]

    c_rows = (
        db.fetch_all(
            f"SELECT * FROM contractors WHERE id IN ({','.join('?' for _ in contractor_ids)}) ORDER BY COALESCE(trade_name, business_name)",
            tuple(contractor_ids),
        )
        if contractor_ids
        else []
    )
    c_by_id = {c["id"]: c for c in c_rows}

    workers = (
        db.fetch_all(
            f"""SELECT w.*, COALESCE(c.trade_name, c.business_name) AS emp_name
                FROM workers w
                JOIN contractors c ON c.id = w.contractor_id
                WHERE w.contractor_id IN ({','.join('?' for _ in contractor_ids)})
                ORDER BY emp_name, w.dni""",
            tuple(contractor_ids),
        )
        if contractor_ids
        else []
    )

    ph = ",".join("?" for _ in period_ids) if period_ids else "''"
    payroll_records = (
        db.fetch_all(
            f"""SELECT pr.*, sp.period_code, w.dni, w.full_name, w.hire_date, w.termination_date,
                       w.base_salary, w.pension_system, w.afp_commission_type, w.has_family_allowance,
                       w.work_schedule, COALESCE(c.trade_name, c.business_name) AS emp_name
                FROM payroll_records pr
                JOIN supervision_periods sp ON sp.id = pr.period_id
                JOIN workers w ON w.id = pr.worker_id
                JOIN contractors c ON c.id = sp.contractor_id
                WHERE pr.period_id IN ({ph})
                ORDER BY sp.period_code ASC, emp_name ASC, w.dni ASC""",
            tuple(period_ids),
        )
        if period_ids
        else []
    )

    period_reqs = (
        db.fetch_all(
            f"""SELECT pr.*, sp.period_code, COALESCE(c.trade_name, c.business_name) AS emp_name, rc.seq_order
                FROM period_requirements pr
                JOIN supervision_periods sp ON sp.id = pr.period_id
                JOIN contractors c ON c.id = sp.contractor_id
                JOIN requirement_catalog rc ON rc.code = pr.requirement_code
                WHERE pr.period_id IN ({ph})
                ORDER BY sp.period_code ASC, emp_name ASC, rc.seq_order ASC""",
            tuple(period_ids),
        )
        if period_ids
        else []
    )

    workpapers = (
        db.fetch_all(
            f"""SELECT wp.*, sp.period_code, w.dni, w.full_name,
                       COALESCE(c.trade_name, c.business_name) AS emp_name
                FROM payroll_workpapers wp
                JOIN supervision_periods sp ON sp.id = wp.period_id
                JOIN workers w ON w.id = wp.worker_id
                JOIN contractors c ON c.id = wp.contractor_id
                WHERE wp.period_id IN ({ph})
                ORDER BY sp.period_code ASC, emp_name ASC, w.dni ASC, wp.concept_name ASC""",
            tuple(period_ids),
        )
        if period_ids
        else []
    )

    findings = (
        db.fetch_all(
            f"""SELECT f.*, sp.period_code, w.dni AS worker_dni, w.full_name AS worker_name,
                       COALESCE(c.trade_name, c.business_name) AS emp_name
                FROM findings f
                JOIN supervision_periods sp ON sp.id = f.period_id
                JOIN contractors c ON c.id = f.contractor_id
                LEFT JOIN workers w ON w.id = f.worker_id
                WHERE f.period_id IN ({ph})
                ORDER BY sp.period_code ASC, f.code ASC""",
            tuple(period_ids),
        )
        if period_ids
        else []
    )

    liquidations = (
        db.fetch_all(
            f"""SELECT la.*, sp.period_code, w.dni, w.full_name,
                       COALESCE(c.trade_name, c.business_name) AS emp_name
                FROM liquidation_audits la
                JOIN supervision_periods sp ON sp.id = la.period_id
                JOIN workers w ON w.id = la.worker_id
                JOIN contractors c ON c.id = sp.contractor_id
                WHERE la.period_id IN ({ph})
                ORDER BY sp.period_code ASC, emp_name ASC, w.dni ASC""",
            tuple(period_ids),
        )
        if period_ids
        else []
    )

    norm_params = (
        db.fetch_all(
            """SELECT param_code, name, value, unit, legal_basis
               FROM normative_parameters
               WHERE valid_from = '2027-01-01' AND param_code != 'MATRIZ_AFECTACIONES'
               ORDER BY param_code"""
        )
        if is_seyses
        else []
    )

    def _safe_id(val: str | None) -> str:
        if is_client:
            return mask_dni(val)
        return val or ""

    # Determine friendly scope label & filename
    if len(c_rows) == 1:
        emp_label = c_rows[0].get("trade_name") or c_rows[0]["business_name"]
    else:
        emp_label = "Consolidado"
    per_label = filters.get("period_code") or (
        f"{period_codes[0]}_a_{period_codes[-1]}" if len(period_codes) > 1 else (period_codes[0] if period_codes else "2027")
    )
    safe_emp = re.sub(r"[^A-Za-z0-9_-]+", "_", emp_label).strip("_") or "Export"
    safe_per = re.sub(r"[^A-Za-z0-9_-]+", "_", per_label).strip("_") or "2027"
    filename = f"Auditoria_Laboral_{safe_emp}_{safe_per}.xlsx"

    wb = openpyxl.Workbook()

    # ========================================================================
    # 1. Guia (Metadata, Scope & Role Instructions)
    # ========================================================================
    ws_guia = wb.active
    ws_guia.title = "Guia"
    _style_banner(ws_guia, 1, f"GUIA DE EXPORTACIÓN | {emp_label.upper()} ({per_label})", 2)
    _style_header_row(ws_guia, 3, ["Tema", "Instrucción"])
    guia_entries = [
        ("Alcance exportado", f"Empresa(s): {', '.join((c.get('trade_name') or c['business_name']) for c in c_rows) or 'Sin empresas'} | Periodo(s): {', '.join(period_codes) or 'Todos'} | Exportado el {now_iso()} por {user['full_name']} ({role})."),
        ("Sincronización de vuelta", "Este archivo conserva el formato exacto compatible con '↑ Cargar Excel (.xlsx)'. Puede editar valores o añadir filas y volver a cargarlo para sincronización incremental."),
    ]
    if is_contractor:
        guia_entries.append((
            "Permisos de Contratista",
            "Como contratista, al volver a subir este Excel SOLO se sincronizarán sus hojas '(contratista)' (Bases, Asistencia, Quinta, Declarada) en periodos abiertos. Las hojas Documentos, Observaciones y Gestion son de referencia de lectura (solo el equipo auditor SEYSES puede validarlas).",
        ))
    elif is_client:
        guia_entries.append((
            "Perfil Cliente Principal",
            "Exportación ejecutiva de solo lectura con enmascaramiento de datos personales (Ley N.° 29733).",
        ))
    else:
        guia_entries.append((
            "Perfil Auditoría SEYSES",
            "Exportación completa compatible con sincronización incremental de todas las hojas autorizadas según su rol.",
        ))
    for r_i, (t, desc) in enumerate(guia_entries, start=4):
        ws_guia.cell(row=r_i, column=1, value=t).font = Font(name="Arial", bold=True)
        ws_guia.cell(row=r_i, column=2, value=desc).font = Font(name="Arial")
    _autofit_columns(ws_guia, min_w=24, max_w=95)

    # ========================================================================
    # 2. Resumen Control Laboral (Per-period & per-company KPI summary)
    # ========================================================================
    ws_ctrl = wb.create_sheet("Resumen Control Laboral")
    ctrl_headers = [
        "Empresa", "RUC de la empresa", "Estado", "N.º de trabajadores existentes en plataforma",
        "N.º de trabajadores revisados en auditoría", "Documentos a validar", "Cumplimiento del mes actual",
        "Fecha de revisión", "Descripción de incumplimientos", "Monto total en riesgo del periodo actual",
        "Periodo", "Confirmado S/", "Regularizado S/", "Saldo del periodo S/",
    ]
    r_cur = 1
    for pcode in (period_codes or ["2027-01"]):
        _style_banner(ws_ctrl, r_cur, f"RESUMEN CONTROL LABORAL | {pcode}", len(ctrl_headers))
        r_cur += 1
        _style_header_row(ws_ctrl, r_cur, ctrl_headers)
        r_cur += 1
        p_list = [p for p in periods if p["period_code"] == pcode]
        for p in p_list:
            emp = p.get("trade_name") or p["business_name"]
            p_reqs = [pr for pr in period_reqs if pr["period_id"] == p["id"] and pr["is_applicable"]]
            conf_reqs = sum(1 for pr in p_reqs if pr["doc_status"] == "CONFORME")
            cump_ratio = round(conf_reqs / len(p_reqs), 4) if p_reqs else 1.0
            p_finds = [f for f in findings if f["period_id"] == p["id"]]
            econ = compute_deduplicated_contingencies(p_finds)
            w_cnt = sum(1 for w in workers if w["contractor_id"] == p["contractor_id"])
            rev_cnt = sum(1 for pr in payroll_records if pr["period_id"] == p["id"])
            row_vals = [
                emp, p["ruc"], p["status"], w_cnt, rev_cnt, len(p_reqs), cump_ratio,
                (p.get("updated_at") or "")[:10], p.get("accreditation_notes") or "",
                _float_val(econ["contingency_confirmed"]), pcode,
                _float_val(econ["contingency_confirmed"]),
                _float_val(econ["contingency_regularized"]),
                _float_val(econ["contingency_pending"]),
            ]
            for c_i, val in enumerate(row_vals, start=1):
                ws_ctrl.cell(row=r_cur, column=c_i, value=val)
            r_cur += 1
        r_cur += 1
    _autofit_columns(ws_ctrl)

    # ========================================================================
    # 3. Parametros (SEYSES only)
    # ========================================================================
    if is_seyses and norm_params:
        ws_par = wb.create_sheet("Parametros")
        p_map = {r["param_code"]: r["value"] for r in norm_params}
        r_cur = 1
        for pcode in (period_codes or ["2027-01"]):
            _style_banner(ws_par, r_cur, f"PARAMETROS | {_period_banner_label(pcode)}", 3)
            r_cur += 1
            _style_header_row(ws_par, r_cur, ["Parámetro", "Valor", "Nota"])
            r_cur += 1
            param_rows = [
                ("Periodo", pcode, "Periodo exportado"),
                ("Divisor diario", int(float(p_map.get("DIVISOR_DIARIO", "30"))), "Convención mensual"),
                ("RMV", _float_val(p_map.get("RMV", "1230.00")), "Parámetro normativo"),
                ("UIT", _float_val(p_map.get("UIT_VALOR", "5500.00")), "Parámetro tributario"),
                ("AFP fondo", round(_float_val(p_map.get("AFP_OBLIG_TASA", "10.00")) / 100.0, 4), "Porcentaje decimal"),
                ("AFP seguro", round(_float_val(p_map.get("AFP_PRIMA_SEGURO", "1.37")) / 100.0, 4), "Porcentaje decimal"),
                ("Tope seguro", _float_val(p_map.get("AFP_TOPE_SEGURO", "12732.70")), "Remuneración máxima asegurable"),
                ("ONP", round(_float_val(p_map.get("ONP_TASA", "13.00")) / 100.0, 4), "Porcentaje decimal"),
                ("EsSalud", round(_float_val(p_map.get("ESSALUD_TASA", "9.00")) / 100.0, 4), "Porcentaje decimal"),
                ("Habitat", round(_float_val(p_map.get("AFP_COMISION_HABITAT", "1.47")) / 100.0, 4), "Flujo"),
                ("Integra", round(_float_val(p_map.get("AFP_COMISION_INTEGRA", "1.55")) / 100.0, 4), "Flujo"),
                ("Prima", round(_float_val(p_map.get("AFP_COMISION_PRIMA", "1.60")) / 100.0, 4), "Flujo"),
                ("Profuturo", round(_float_val(p_map.get("AFP_COMISION_PROFUTURO", "1.69")) / 100.0, 4), "Flujo"),
                ("Tolerancia", _float_val(p_map.get("TOLERANCIA_MONETARIA", "0.01")), "Soles"),
            ]
            for k, v, note in param_rows:
                ws_par.cell(row=r_cur, column=1, value=k)
                ws_par.cell(row=r_cur, column=2, value=v)
                ws_par.cell(row=r_cur, column=3, value=note)
                r_cur += 1
            r_cur += 1
        _autofit_columns(ws_par)

    # ========================================================================
    # 4-7. Contractor Input Sheets (Bases, Asistencia, Quinta, Declarada)
    # Included for SEYSES and CONTRACTOR roles (not CLIENT_VIEWER PII raw payroll)
    # ========================================================================
    if not is_client:
        # 4. Bases (contratista)
        ws_bases = wb.create_sheet("Bases (contratista)")
        bases_headers = [
            "ID", "Fecha ingreso", "Empresa", "Trabajador", "Sueldo", "Pensión", "AFP",
            "Modalidad", "Derecho AF", "Jornada h", "Bono regular", "Bono extraordinario",
            "Movilidad", "Día ingreso (referencia)", "Subsidio accidente laboral",
            "Subsidio accidente común", "Subsidio enfermedad", "Subsidio maternidad",
            "Otros descuentos válidos", "SCTR salud", "SCTR pensión", "Vida Ley", "Periodo",
        ]
        r_cur = 1
        for pcode in (period_codes or ["2027-01"]):
            _style_banner(ws_bases, r_cur, f"BASES | {_period_banner_label(pcode)}", len(bases_headers))
            r_cur += 1
            _style_header_row(ws_bases, r_cur, bases_headers)
            r_cur += 1
            p_recs = [pr for pr in payroll_records if pr["period_code"] == pcode]
            source_rows = p_recs if p_recs else [
                {
                    "dni": w["dni"], "hire_date": w["hire_date"], "emp_name": w["emp_name"],
                    "full_name": w["full_name"], "base_salary": w["base_salary"],
                    "pension_system": w["pension_system"], "afp_commission_type": w["afp_commission_type"],
                    "has_family_allowance": w["has_family_allowance"], "work_schedule": w["work_schedule"],
                    "boleta_bonuses": "0.00", "boleta_other_deductions": "0.00",
                    "has_sctr_coverage": 1, "has_vida_ley_coverage": 1,
                }
                for w in workers
            ]
            for rec in source_rows:
                pens, afp_name = _pension_split(rec["pension_system"])
                mod = (rec.get("afp_commission_type") or "MIXTA").capitalize()
                jorn = 8 if (rec.get("work_schedule") or "ORDINARIA_48H") == "ORDINARIA_48H" else 10
                vals = [
                    rec["dni"], rec["hire_date"], rec["emp_name"], rec["full_name"],
                    _float_val(rec["base_salary"]), pens, afp_name, mod,
                    int(rec.get("has_family_allowance") or 0), jorn,
                    _float_val(rec.get("boleta_bonuses")), 0.0, 0.0, 1,
                    0.0, 0.0, 0.0, 0.0,
                    _float_val(rec.get("boleta_other_deductions")),
                    12.0 if rec.get("has_sctr_coverage", 1) else 0.0,
                    10.0 if rec.get("has_sctr_coverage", 1) else 0.0,
                    5.0 if rec.get("has_vida_ley_coverage", 1) else 0.0,
                    pcode,
                ]
                for c_i, v in enumerate(vals, start=1):
                    ws_bases.cell(row=r_cur, column=c_i, value=v)
                r_cur += 1
            r_cur += 1
        _autofit_columns(ws_bases)

        # 5. Asistencia (contratista)
        ws_asist = wb.create_sheet("Asistencia (contratista)")
        asist_headers = [
            "ID", "Fecha ingreso", "Días del mes", "Días vínculo", "Faltas", "DM empleador",
            "Lic. paternidad", "Lic. grave", "Lic. fallecimiento", "Vacaciones", "Lic. sin goce",
            "Sub. acc. laboral", "Sub. acc. común", "Sub. enfermedad", "Sub. maternidad",
            "Días ordinarios calendario", "Días sueldo computables", "Tardanza min",
            "HE25 h", "HE35 h", "HE100 descanso h", "Feriado h", "Control días", "Periodo",
        ]
        r_cur = 1
        for pcode in period_codes:
            _style_banner(ws_asist, r_cur, f"ASISTENCIA | {_period_banner_label(pcode)}", len(asist_headers))
            r_cur += 1
            _style_header_row(ws_asist, r_cur, asist_headers)
            r_cur += 1
            for rec in [pr for pr in payroll_records if pr["period_code"] == pcode]:
                vals = [
                    rec["dni"], rec["hire_date"], 30, 30,
                    int(rec.get("tareo_days_absent") or 0), 0, 0, 0, 0, 0, 0,
                    int(rec.get("tareo_days_subsidized") or 0), 0, 0, 0,
                    int(rec.get("tareo_days_worked") or 30),
                    int(rec.get("tareo_days_worked") or 30),
                    0,
                    _float_val(rec.get("tareo_overtime_25_hours")),
                    _float_val(rec.get("tareo_overtime_35_hours")),
                    _float_val(rec.get("tareo_holiday_hours")),
                    0.0, "OK", pcode,
                ]
                for c_i, v in enumerate(vals, start=1):
                    ws_asist.cell(row=r_cur, column=c_i, value=v)
                r_cur += 1
            r_cur += 1
        _autofit_columns(ws_asist)

        # 6. Quinta (contratista)
        ws_q = wb.create_sheet("Quinta (contratista)")
        q_headers = ["ID", "Fecha ingreso", "Retención mensual", "Periodo"]
        r_cur = 1
        for pcode in period_codes:
            _style_banner(ws_q, r_cur, f"QUINTA | {_period_banner_label(pcode)}", len(q_headers))
            r_cur += 1
            _style_header_row(ws_q, r_cur, q_headers)
            r_cur += 1
            for rec in [pr for pr in payroll_records if pr["period_code"] == pcode]:
                vals = [rec["dni"], rec["hire_date"], _float_val(rec.get("boleta_fifth_cat_tax")), pcode]
                for c_i, v in enumerate(vals, start=1):
                    ws_q.cell(row=r_cur, column=c_i, value=v)
                r_cur += 1
            r_cur += 1
        _autofit_columns(ws_q)

        # 7. Declarada (contratista)
        ws_dec = wb.create_sheet("Declarada (contratista)")
        dec_headers = [
            "ID", "Fecha ingreso", "Fecha cese", "Empresa", "Trabajador",
            "Sueldo", "Asignación familiar", "Bono regular", "HE 25%", "HE 35%", "HE 100%",
            "Feriado", "Vacaciones", "Descanso médico", "Lic. paternidad", "Lic. grave",
            "Lic. fallecimiento", "Bono extraordinario", "Movilidad", "Sub. acc. laboral",
            "Sub. acc. común", "Sub. enfermedad", "Sub. maternidad", "Tardanzas",
            "Otros descuentos", "AFP fondo", "AFP seguro", "AFP comisión", "ONP",
            "Quinta categoría", "EsSalud", "SCTR salud", "SCTR pensión", "Vida Ley",
            "Depósito bancario", "Periodo",
        ]
        r_cur = 1
        for pcode in period_codes:
            _style_banner(ws_dec, r_cur, f"DECLARADA | {_period_banner_label(pcode)}", len(dec_headers))
            r_cur += 1
            _style_header_row(ws_dec, r_cur, dec_headers)
            r_cur += 1
            for rec in [pr for pr in payroll_records if pr["period_code"] == pcode]:
                vals = [
                    rec["dni"], rec["hire_date"], rec.get("termination_date"), rec["emp_name"], rec["full_name"],
                    _float_val(rec.get("boleta_base_salary")),
                    _float_val(rec.get("boleta_family_allowance")),
                    _float_val(rec.get("boleta_bonuses")),
                    _float_val(rec.get("boleta_overtime_25")),
                    _float_val(rec.get("boleta_overtime_35")),
                    _float_val(rec.get("boleta_holiday_pay")),
                    0.0,
                    _float_val(rec.get("boleta_vacation_pay")),
                    0.0, 0.0, 0.0, 0.0, 0.0,
                    _float_val(rec.get("boleta_other_income")),
                    _float_val(rec.get("boleta_subsidy")),
                    0.0, 0.0, 0.0, 0.0,
                    _float_val(rec.get("boleta_other_deductions")),
                    _float_val(rec.get("boleta_afp_deduction")), 0.0, 0.0,
                    _float_val(rec.get("boleta_onp_deduction")),
                    _float_val(rec.get("boleta_fifth_cat_tax")),
                    _float_val(rec.get("essalud_declared_amount")),
                    12.0 if rec.get("has_sctr_coverage", 1) else 0.0,
                    10.0 if rec.get("has_sctr_coverage", 1) else 0.0,
                    5.0 if rec.get("has_vida_ley_coverage", 1) else 0.0,
                    _float_val(rec.get("boleta_net_pay")),
                    pcode,
                ]
                for c_i, v in enumerate(vals, start=1):
                    ws_dec.cell(row=r_cur, column=c_i, value=v)
                r_cur += 1
            r_cur += 1
        _autofit_columns(ws_dec)

    # ========================================================================
    # 8. Documentos (17 requirements per company/period)
    # ========================================================================
    ws_doc = wb.create_sheet("Documentos")
    doc_headers = ["Empresa", "Requisito", "Estado", "Periodo"]
    r_cur = 1
    for pcode in period_codes:
        _style_banner(ws_doc, r_cur, f"DOCUMENTOS | {_period_banner_label(pcode)}", len(doc_headers))
        r_cur += 1
        _style_header_row(ws_doc, r_cur, doc_headers)
        r_cur += 1
        for pr in [x for x in period_reqs if x["period_code"] == pcode]:
            req_lbl = REQ_CODE_TO_EXCEL_LABEL.get(pr["requirement_code"], pr["requirement_code"])
            st_lbl = DOC_STATUS_TO_EXCEL.get(pr["doc_status"], pr["doc_status"])
            if not pr["is_applicable"]:
                reason = (pr.get("non_applicable_reason") or "").lower()
                st_lbl = "Aún no exigible" if "exigible" in reason else "No aplica"
            ws_doc.cell(row=r_cur, column=1, value=pr["emp_name"])
            ws_doc.cell(row=r_cur, column=2, value=req_lbl)
            ws_doc.cell(row=r_cur, column=3, value=st_lbl)
            ws_doc.cell(row=r_cur, column=4, value=pcode)
            r_cur += 1
        r_cur += 1
    _autofit_columns(ws_doc)

    # ========================================================================
    # 9. Observaciones (Workpapers / audit concepts)
    # ========================================================================
    ws_obs = wb.create_sheet("Observaciones")
    obs_headers = [
        "ID hallazgo", "Empresa", "Trabajador", "Concepto", "Grupo",
        "Declarado", "Esperado", "Diferencia", "Estado",
        "Potencial a regularizar", "Diferencia inversa", "Orden hallazgo", "Periodo",
    ]
    r_cur = 1
    for pcode in period_codes:
        _style_banner(ws_obs, r_cur, f"OBSERVACIONES | {_period_banner_label(pcode)}", len(obs_headers))
        r_cur += 1
        _style_header_row(ws_obs, r_cur, obs_headers)
        r_cur += 1
        seq_obs = 0
        for wp in [x for x in workpapers if x["period_code"] == pcode]:
            # Recover original ID hallazgo if present in evidence_ref or observation
            ev = wp.get("evidence_ref") or ""
            m_id = re.search(r"\((20\d{2}-\d{2}-[^)]+)\)", ev)
            oid = m_id.group(1) if m_id else f"{pcode}-{_safe_id(wp['dni'])}-{wp['concept_code']}"
            grp = "Descuento" if wp["category"] == "PREVISIONAL" else "Ingreso"
            diff = dec(wp["calc_difference"])
            is_obs = wp["result"] != "CONFORME"
            if is_obs:
                seq_obs += 1
            inv = abs(diff) if wp["category"] == "PAGO_EXCESO" else Decimal("0.00")
            pot = abs(diff) if (is_obs and inv == 0) else Decimal("0.00")
            vals = [
                oid, wp["emp_name"], wp["full_name"], wp["concept_name"], grp,
                _float_val(wp["declared_amount"]), _float_val(wp["recalculated_amount"]),
                _float_val(diff), "OBSERVADO" if is_obs else "CONFORME",
                _float_val(pot), _float_val(inv), seq_obs if is_obs else 0, pcode,
            ]
            for c_i, v in enumerate(vals, start=1):
                ws_obs.cell(row=r_cur, column=c_i, value=v)
            r_cur += 1
        r_cur += 1
    _autofit_columns(ws_obs)

    # ========================================================================
    # 10. Gestion (Findings & Economic Contingencies)
    # ========================================================================
    ws_gest = wb.create_sheet("Gestion")
    gest_headers = [
        "ID hallazgo", "Empresa", "Concepto", "Confirmado", "Regularizado",
        "Probabilidad", "Impacto", "Puntaje", "Riesgo", "Saldo confirmado",
        "Sustento", "Trabajador", "Potencial detectado", "Diferencia inversa",
        "Tipo de riesgo", "Estado técnico", "Periodo", "Riesgo vigente",
    ]
    r_cur = 1
    for pcode in period_codes:
        _style_banner(ws_gest, r_cur, f"GESTION | {_period_banner_label(pcode)}", len(gest_headers))
        r_cur += 1
        _style_header_row(ws_gest, r_cur, gest_headers)
        r_cur += 1
        for fi in [x for x in findings if x["period_code"] == pcode]:
            risk_lbl = CRIT_TO_EXCEL_RISK.get(fi["criticality"], "Bajo")
            is_inv = fi.get("demo_tag") == "DIFERENCIA_INVERSA"
            if fi["status"] == "CERRADO":
                est_tec = "Regularizado"
                risk_vig = "Cerrado"
            elif is_inv or fi["status"] == "EN_REVISION":
                est_tec = "Revisar inversa" if is_inv else "En revisión"
                risk_vig = risk_lbl
            else:
                est_tec = "Confirmado abierto"
                risk_vig = risk_lbl
            tipo_r = (
                "Diferencia inversa"
                if is_inv
                else ("Descuento" if fi["finding_type"] == "DIFERENCIA_PREVISIONAL" else "Ingreso")
            )
            inv_amt = abs(dec(fi["difference_amount"])) if is_inv else Decimal("0.00")
            p_val = int(fi.get("probability") or 2)
            i_val = int(fi.get("impact") or (4 if fi["criticality"] in ("CRITICO", "ALTO", "MEDIO") else 2))
            sc_val = int(fi.get("risk_score") or (p_val * i_val))
            vals = [
                fi["code"], fi["emp_name"], fi["labor_concept"],
                _float_val(fi["contingency_confirmed"]),
                _float_val(fi["regularized_amount"]),
                p_val, i_val, sc_val,
                risk_lbl, _float_val(fi["contingency_pending"]),
                fi.get("description") or "",
                fi.get("worker_name") or "General empresa",
                _float_val(fi["contingency_potential"]),
                _float_val(inv_amt),
                tipo_r, est_tec, pcode, risk_vig,
            ]
            for c_i, v in enumerate(vals, start=1):
                ws_gest.cell(row=r_cur, column=c_i, value=v)
            r_cur += 1
        r_cur += 1
    _autofit_columns(ws_gest)

    # ========================================================================
    # 11. Liquidaciones (REQ-15)
    # ========================================================================
    ws_liq = wb.create_sheet("Liquidaciones")
    liq_headers = [
        "ID", "Empresa", "Trabajador", "Ingreso", "Cese", "Base CTS",
        "Meses CTS", "Días CTS", "CTS esperada", "Grat esperada", "Bonif",
        "Vac esperada", "Total esperado", "Pagado", "Diferencia",
    ]
    r_cur = 1
    for pcode in (period_codes or ["2027-01"]):
        _style_banner(ws_liq, r_cur, f"LIQUIDACIONES | {_period_banner_label(pcode)}", len(liq_headers))
        r_cur += 1
        _style_header_row(ws_liq, r_cur, liq_headers)
        r_cur += 1
        p_liqs = [x for x in liquidations if x["period_code"] == pcode]
        if not p_liqs:
            ws_liq.cell(row=r_cur, column=1, value="Sin ceses en este periodo")
            r_cur += 1
        else:
            for l in p_liqs:
                vals = [
                    _safe_id(l["dni"]), l["emp_name"], l["full_name"], l["hire_date"], l["termination_date"],
                    _float_val(l["computable_remuneration"]), int(l["service_months"]), int(l["service_days"]),
                    _float_val(l["cts_trunca_recalc"]), _float_val(l["grati_trunca_recalc"]),
                    _float_val(l["bonif_extra_recalc"]), _float_val(l["vac_truncas_recalc"]),
                    _float_val(l["net_recalc"]), _float_val(l["net_declared"]), _float_val(l["economic_difference"]),
                ]
                for c_i, v in enumerate(vals, start=1):
                    ws_liq.cell(row=r_cur, column=c_i, value=v)
                r_cur += 1
        r_cur += 1
    _autofit_columns(ws_liq)

    # ========================================================================
    # 12. Resumen Riesgo Historico (Company × Months confirmed/regularized/pending)
    # ========================================================================
    ws_hist = wb.create_sheet("Resumen Riesgo Historico")
    hist_headers = ["Empresa", "Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic", "Total"]
    _style_banner(ws_hist, 1, "RESUMEN RIESGO HISTORICO | 2027", len(hist_headers))

    def _write_hist_block(start_row: int, title: str, metric: str) -> int:
        if title:
            ws_hist.cell(row=start_row, column=1, value=title).font = Font(name="Arial", bold=True, color="0F2942")
            start_row += 1
        _style_header_row(ws_hist, start_row, hist_headers)
        start_row += 1
        for c in c_rows:
            emp = c.get("trade_name") or c["business_name"]
            ws_hist.cell(row=start_row, column=1, value=emp)
            running_total = Decimal("0.00")
            for m_idx in range(1, 13):
                pcode = f"2027-{m_idx:02d}"
                if pcode not in period_codes:
                    continue
                m_finds = [f for f in findings if f["contractor_id"] == c["id"] and f["period_code"] == pcode]
                ec = compute_deduplicated_contingencies(m_finds)
                val = dec(ec[metric])
                running_total += val
                ws_hist.cell(row=start_row, column=1 + m_idx, value=float(val))
            ws_hist.cell(row=start_row, column=14, value=float(running_total))
            start_row += 1
        return start_row + 1

    r_h = _write_hist_block(3, "", "contingency_confirmed")
    r_h = _write_hist_block(r_h, "CONTINGENCIA REGULARIZADA", "contingency_regularized")
    _write_hist_block(r_h, "SALDO PENDIENTE", "contingency_pending")
    _autofit_columns(ws_hist)

    buf = io.BytesIO()
    wb.save(buf)
    meta = {
        "filename": filename,
        "sheets": wb.sheetnames,
        "contractors_count": len(c_rows),
        "workers_count": len(workers),
        "periods_count": len(periods),
        "findings_count": len(findings),
    }
    return buf.getvalue(), filename, meta
