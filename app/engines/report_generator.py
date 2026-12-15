"""Real Excel (.xlsx via openpyxl) and Binary PDF Report Generator with Historical Snapshots."""
from __future__ import annotations

import io
import json
from typing import Any

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

from app.config import fmt_date_pe, fmt_pen, now_iso
from app.db import Database, new_id
from app.engines.kpi_engine import compute_dashboard_kpis

REPORT_TYPES = {
    "SUPERVISION_INICIAL": "Informe de Supervisión Inicial",
    "MENSUAL_CONSOLIDADO": "Informe Mensual Consolidado",
    "MENSUAL_CONTRATISTA": "Informe Mensual por Contratista",
    "MATRIZ_17_REQUISITOS": "Matriz de los 17 Requisitos Documentarios",
    "MATRIZ_VALIDACIONES": "Matriz Detallada de Validaciones Laborales",
    "OBSERVACIONES": "Informe de Observaciones y Hallazgos",
    "RIESGOS": "Informe de Riesgos y Criticidad",
    "CONTINGENCIAS": "Informe de Contingencias Económicas",
    "TRABAJADORES_AFECTADOS": "Informe de Trabajadores Afectados",
    "SUBSANACIONES": "Informe de Subsanaciones",
    "REINCIDENCIAS": "Informe de Reincidencias",
    "PAPEL_TRABAJO_NOMINA": "Papel de Trabajo de Auditoría de Nómina",
    "CIERRE_CONTRACTUAL": "Informe de Cierre Contractual",
    "RESUMEN_EJECUTIVO": "Resumen Ejecutivo de Cumplimiento Laboral",
}


def build_report_snapshot(db: Database, filters: dict[str, Any]) -> dict[str, Any]:
    """Capture a complete immutable historical snapshot of KPIs, 17-req matrix, findings, and workpapers."""
    kpis = compute_dashboard_kpis(db, filters)
    where = ["1=1"]
    params: list[Any] = []
    if filters.get("client_id"):
        where.append("sp.client_id = ?")
        params.append(filters["client_id"])
    if filters.get("project_id"):
        where.append("sp.project_id = ?")
        params.append(filters["project_id"])
    if filters.get("contractor_id"):
        where.append("sp.contractor_id = ?")
        params.append(filters["contractor_id"])
    if filters.get("period_code"):
        where.append("sp.period_code = ?")
        params.append(filters["period_code"])
    if filters.get("period_id"):
        where.append("sp.id = ?")
        params.append(filters["period_id"])

    w_sql = " AND ".join(where)
    findings = db.fetch_all(
        f"""SELECT f.*, c.business_name AS contractor_name, w.dni AS worker_dni, w.full_name AS worker_name
            FROM findings f
            JOIN supervision_periods sp ON sp.id = f.period_id
            JOIN contractors c ON c.id = f.contractor_id
            LEFT JOIN workers w ON w.id = f.worker_id
            WHERE {w_sql}
            ORDER BY CASE f.criticality WHEN 'CRITICO' THEN 1 WHEN 'ALTO' THEN 2 WHEN 'MEDIO' THEN 3 ELSE 4 END, f.code""",
        tuple(params),
    )
    reqs = db.fetch_all(
        f"""SELECT pr.*, rc.name AS requirement_name, c.business_name AS contractor_name, sp.period_code
            FROM period_requirements pr
            JOIN requirement_catalog rc ON rc.code = pr.requirement_code
            JOIN supervision_periods sp ON sp.id = pr.period_id
            JOIN contractors c ON c.id = sp.contractor_id
            WHERE {w_sql}
            ORDER BY c.business_name, rc.seq_order""",
        tuple(params),
    )
    workpapers = db.fetch_all(
        f"""SELECT wp.*, c.business_name AS contractor_name, p.name AS project_name,
                   sp.period_code, w.dni AS worker_dni, w.full_name AS worker_name, w.labor_regime
            FROM payroll_workpapers wp
            JOIN supervision_periods sp ON sp.id = wp.period_id
            JOIN contractors c ON c.id = wp.contractor_id
            JOIN projects p ON p.id = wp.project_id
            JOIN workers w ON w.id = wp.worker_id
            WHERE {w_sql}
            ORDER BY c.business_name, w.full_name, wp.concept_code""",
        tuple(params),
    )

    return {
        "captured_at": now_iso(),
        "kpis": kpis,
        "findings": findings,
        "requirements": reqs,
        "workpapers": workpapers,
    }


def create_report_record(
    db: Database,
    report_type: str,
    client_id: str,
    period_code: str,
    prepared_by: str,
    project_id: str | None = None,
    contractor_id: str | None = None,
    period_id: str | None = None,
    title: str | None = None,
) -> dict[str, Any]:
    if report_type not in REPORT_TYPES:
        raise ValueError(f"Tipo de informe inválido: {report_type}")
    filters = {
        "client_id": client_id,
        "project_id": project_id,
        "contractor_id": contractor_id,
        "period_code": period_code,
        "period_id": period_id,
    }
    snapshot = build_report_snapshot(db, filters)
    rep_id = new_id()
    now = now_iso()
    seq = db.fetch_one("SELECT COUNT(*) AS cnt FROM reports")["cnt"] + 1
    rep_code = f"INF-{period_code.replace('-', '')}-{seq:04d}"
    full_title = title or f"{REPORT_TYPES[report_type]} – Periodo {period_code}"

    scope = f"Supervisión laboral integral sobre los 17 requisitos documentarios autorizados (REQ-01 a REQ-17) para el periodo {period_code}."
    methodology = (
        "Metodología SEYSES Labor Compliance 360: revisión documental versionada, recálculo determinístico Decimal de nóminas "
        "y beneficios sociales, 19 cruces inter-requisitos, clasificación de riesgos en 4 niveles y cuantificación de contingencias "
        "deduplicadas mediante identificador único de obligación."
    )
    limitations = (
        "El resultado técnico de SEYSES se basa en la documentación presentada por las contratistas hasta la fecha de corte. "
        "Los montos sin evidencia de abono se consignan como Pendiente de Acreditación y las decisiones contractuales corresponden al cliente principal."
    )
    recommendations = (
        "1) Priorizar el cierre inmediato de hallazgos críticos de cobertura (SCTR/Alta T-Registro). "
        "2) Acreditar pagos previsionales y reintegros remunerativos observados. "
        "3) Ejecutar seguimiento de reincidencias en el periodo siguiente."
    )

    db.execute(
        """INSERT INTO reports
           (id, report_code, report_type, client_id, project_id, contractor_id, period_id, period_code,
            title, scope_text, methodology_text, limitations_text, recommendations_text, snapshot_json,
            status, version, prepared_by, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'BORRADOR', 1, ?, ?)""",
        (
            rep_id, rep_code, report_type, client_id, project_id, contractor_id, period_id, period_code,
            full_title, scope, methodology, limitations, recommendations,
            json.dumps(snapshot, ensure_ascii=False), prepared_by, now,
        ),
    )
    return db.fetch_one("SELECT * FROM reports WHERE id = ?", (rep_id,))


def export_report_xlsx(report: dict[str, Any]) -> bytes:
    """Generate a real formatted multi-sheet Excel (.xlsx) workbook from the report's immutable snapshot."""
    snap = json.loads(report["snapshot_json"])
    kpis = snap["kpis"]
    gen = kpis["general"]
    econ = kpis["economic"]
    risks = kpis["risks"]

    wb = openpyxl.Workbook()
    # SEYSES Brandbook 2024 official colors & Arial typography
    navy_fill = PatternFill(start_color="3B414E", end_color="3B414E", fill_type="solid")
    teal_fill = PatternFill(start_color="117894", end_color="117894", fill_type="solid")
    header_font = Font(name="Arial", color="FFFFFF", bold=True, size=10)
    title_font = Font(name="Arial", color="3B414E", bold=True, size=14)

    # Sheet 1: Resumen Ejecutivo
    ws = wb.active
    ws.title = "Resumen Ejecutivo"
    ws["A1"] = "SEYSES LABOR COMPLIANCE 360 – INFORME TÉCNICO DE SUPERVISIÓN LABORAL"
    ws["A1"].font = title_font
    meta_rows = [
        ("Código Informe", report["report_code"]),
        ("Título", report["title"]),
        ("Tipo", REPORT_TYPES.get(report["report_type"], report["report_type"])),
        ("Periodo", report["period_code"]),
        ("Estado", report["status"]),
        ("Fecha de Corte (Fotografía)", fmt_date_pe(snap.get("captured_at"))),
        ("Alcance", report["scope_text"]),
        ("Metodología", report["methodology_text"]),
        ("Limitaciones", report["limitations_text"]),
        ("Recomendaciones", report["recommendations_text"]),
    ]
    for idx, (k, v) in enumerate(meta_rows, start=3):
        ws.cell(row=idx, column=1, value=k).font = Font(name="Arial", bold=True, color="3B414E")
        ws.cell(row=idx, column=2, value=v).font = Font(name="Arial")

    ws["A15"] = "INDICADORES CLAVE (KPIs)"
    ws["A15"].font = Font(name="Arial", bold=True, size=11, color="117894")
    kpi_rows = [
        ("Contratistas Supervisadas", gen["contractors_supervised"]),
        ("Trabajadores Registrados / Evaluados / Afectados", f"{gen['workers_registered']} / {gen['workers_evaluated']} / {gen['workers_affected']}"),
        ("Avance Documental", gen["avance_documental"]["display"]),
        ("Cumplimiento Documental", gen["cumplimiento_documental"]["display"]),
        ("Cumplimiento Laboral", gen["cumplimiento_laboral"]["display"]),
        ("Cobertura de Evaluación", gen["cobertura_evaluacion"]["display"]),
        ("Tasa de Subsanación", gen["tasa_subsanacion"]["display"]),
        ("Cumplimiento de Plazos", gen["cumplimiento_plazos"]["display"]),
        ("Contingencia Potencial (PEN)", fmt_pen(econ["contingency_potential"])),
        ("Contingencia Confirmada (PEN)", fmt_pen(econ["contingency_confirmed"])),
        ("Importe Regularizado Acreditado (PEN)", fmt_pen(econ["contingency_regularized"])),
        ("Contingencia Pendiente (PEN)", fmt_pen(econ["contingency_pending"])),
        ("Hallazgos Críticos / Altos / Medios / Bajos", f"{risks['critico']} / {risks['alto']} / {risks['medio']} / {risks['bajo']}"),
    ]
    for idx, (k, v) in enumerate(kpi_rows, start=16):
        ws.cell(row=idx, column=1, value=k).font = Font(bold=True)
        ws.cell(row=idx, column=2, value=v)
    ws.column_dimensions["A"].width = 42
    ws.column_dimensions["B"].width = 85

    # Sheet 2: Matriz 17 Requisitos
    ws_req = wb.create_sheet("Matriz 17 Requisitos")
    req_headers = ["Contratista", "Periodo", "Código", "Requisito Documentario", "Aplicable", "Periodicidad", "Fecha Límite", "Esperados", "Presentados", "Estado Documentario", "Motivo No Aplicabilidad"]
    ws_req.append(req_headers)
    for col_i in range(1, len(req_headers) + 1):
        c = ws_req.cell(row=1, column=col_i)
        c.fill = navy_fill
        c.font = header_font
    for r in snap.get("requirements", []):
        ws_req.append([
            r.get("contractor_name", ""), r.get("period_code", ""), r.get("requirement_code", ""),
            r.get("requirement_name", ""), "Sí" if r.get("is_applicable") else "No",
            r.get("periodicity", ""), fmt_date_pe(r.get("due_date")),
            r.get("expected_docs_count", 0), r.get("submitted_docs_count", 0),
            r.get("doc_status", ""), r.get("non_applicable_reason") or "",
        ])

    # Sheet 3: Hallazgos y Contingencias
    ws_f = wb.create_sheet("Hallazgos y Contingencias")
    f_headers = ["Código", "ID Obligación", "Contratista", "Requisito", "DNI", "Trabajador", "Tipo Observación", "Concepto", "Criticidad", "Estado", "Declarado", "Recalculado", "Diferencia", "Cont. Potencial", "Cont. Confirmada", "Regularizado", "Cont. Pendiente", "Reincidencia", "Base Normativa"]
    ws_f.append(f_headers)
    for col_i in range(1, len(f_headers) + 1):
        c = ws_f.cell(row=1, column=col_i)
        c.fill = teal_fill
        c.font = header_font
    for f in snap.get("findings", []):
        ws_f.append([
            f.get("code"), f.get("obligation_uid"), f.get("contractor_name"), f.get("requirement_code"),
            f.get("worker_dni") or "—", f.get("worker_name") or "General empresa",
            f.get("finding_type"), f.get("labor_concept"), f.get("criticality"), f.get("status"),
            fmt_pen(f.get("declared_amount")), fmt_pen(f.get("recalculated_amount")), fmt_pen(f.get("difference_amount")),
            fmt_pen(f.get("contingency_potential")), fmt_pen(f.get("contingency_confirmed")),
            fmt_pen(f.get("regularized_amount")), fmt_pen(f.get("contingency_pending")),
            "Sí" if f.get("is_recidivist") else "No", f.get("legal_basis"),
        ])

    # Sheet 4: Papel de Trabajo de Auditoría de Nómina (19 columnas)
    ws_wp = wb.create_sheet("Papel Trabajo Nómina")
    wp_headers = [
        "Empresa", "Proyecto", "Periodo", "DNI", "Trabajador", "Régimen Laboral", "Concepto",
        "Base de Cálculo", "Cantidad", "Tasa", "Importe Declarado", "Importe Recalculado",
        "Importe Pagado Acreditado", "Diferencia Cálculo", "Diferencia Pago", "Evidencia",
        "Resultado", "Criticidad", "Observación",
    ]
    ws_wp.append(wp_headers)
    for col_i in range(1, len(wp_headers) + 1):
        c = ws_wp.cell(row=1, column=col_i)
        c.fill = navy_fill
        c.font = header_font
    for wp in snap.get("workpapers", []):
        paid_disp = fmt_pen(wp["paid_accredited_amount"]) if wp.get("paid_accredited_amount") is not None else "Pendiente de acreditación"
        pdiff_disp = fmt_pen(wp["pay_difference"]) if wp.get("pay_difference") is not None else "Pendiente de acreditación"
        ws_wp.append([
            wp.get("contractor_name"), wp.get("project_name"), wp.get("period_code"),
            wp.get("worker_dni"), wp.get("worker_name"), wp.get("labor_regime"),
            wp.get("concept_name"), fmt_pen(wp.get("calculation_base")), wp.get("quantity"), wp.get("rate"),
            fmt_pen(wp.get("declared_amount")), fmt_pen(wp.get("recalculated_amount")),
            paid_disp, fmt_pen(wp.get("calc_difference")), pdiff_disp,
            wp.get("evidence_ref"), wp.get("result"), wp.get("criticality"), wp.get("observation"),
        ])

    for sheet in (ws_req, ws_f, ws_wp):
        for col in sheet.columns:
            max_len = max((len(str(cell.value or "")) for cell in col[:60]), default=10)
            sheet.column_dimensions[col[0].column_letter].width = min(max(max_len + 3, 12), 48)
            sheet.cell(row=1, column=col[0].column).alignment = Alignment(horizontal="center", vertical="center")

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _pdf_escape(text: str) -> str:
    """Encode text cleanly for PDF WinAnsiEncoding (Latin-1) escaping parentheses and backslashes."""
    safe = (
        str(text)
        .replace("\u2013", "-")
        .replace("\u2014", "-")
        .replace("\u2022", "*")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("\u00b0", "o")
    )
    safe = safe.encode("latin-1", errors="replace").decode("latin-1")
    return safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def export_report_pdf(report: dict[str, Any]) -> bytes:
    """
    Generate a genuine standards-compliant multi-page binary PDF (PDF 1.4) corporate report
    directly from the report's immutable snapshot without external dependencies.
    """
    snap = json.loads(report["snapshot_json"])
    kpis = snap["kpis"]
    gen = kpis["general"]
    econ = kpis["economic"]
    risks = kpis["risks"]

    lines: list[tuple[str, int, bool]] = [
        ("SEYSES PERU - LABOR COMPLIANCE 360", 16, True),
        (report["title"], 12, True),
        (f"Codigo: {report['report_code']} | Periodo: {report['period_code']} | Estado: {report['status']} | Corte: {fmt_date_pe(snap.get('captured_at'))}", 9, False),
        ("-" * 96, 9, False),
        ("1. RESUMEN EJECUTIVO E INDICADORES (KPIs)", 11, True),
        (f"   Contratistas supervisadas: {gen['contractors_supervised']}  |  Trabajadores evaluados: {gen['workers_evaluated']} / {gen['workers_registered']}  |  Afectados: {gen['workers_affected']}", 9, False),
        (f"   Avance documental: {gen['avance_documental']['display']}  |  Cumplimiento documental: {gen['cumplimiento_documental']['display']}", 9, False),
        (f"   Cumplimiento laboral: {gen['cumplimiento_laboral']['display']}  |  Cobertura de evaluacion: {gen['cobertura_evaluacion']['display']}", 9, False),
        (f"   Tasa de subsanacion: {gen['tasa_subsanacion']['display']}  |  Cumplimiento de plazos: {gen['cumplimiento_plazos']['display']}", 9, False),
        ("", 8, False),
        ("2. CONTINGENCIAS ECONOMICAS DEDUPLICADAS (PEN - SOLES)", 11, True),
        (f"   Contingencia Potencial:    {fmt_pen(econ['contingency_potential'])}", 9, False),
        (f"   Contingencia Confirmada:   {fmt_pen(econ['contingency_confirmed'])}", 9, False),
        (f"   Importe Regularizado:      {fmt_pen(econ['contingency_regularized'])}", 9, False),
        (f"   Contingencia Pendiente:    {fmt_pen(econ['contingency_pending'])}  (Obligaciones unicas: {econ['unique_obligations_count']})", 9, True),
        ("", 8, False),
        ("3. RIESGOS Y HALLAZGOS ABIERTOS", 11, True),
        (f"   Criticos: {risks['critico']}  |  Altos: {risks['alto']}  |  Medios: {risks['medio']}  |  Bajos: {risks['bajo']}  |  Reincidencias: {risks['recidivists']}", 9, False),
        ("", 8, False),
        ("4. DETALLE DE HALLAZGOS PRINCIPALES", 11, True),
    ]

    for f in snap.get("findings", [])[:22]:
        row_txt = (
            f"   [{f['criticality'][:4]}] {f['code']} | {f['requirement_code']} | "
            f"{(f.get('contractor_name') or '')[:22]} | {f['labor_concept'][:26]} | "
            f"Pend: {fmt_pen(f['contingency_pending'])} | {f['status']}"
        )
        lines.append((row_txt, 8, False))

    lines.extend([
        ("", 8, False),
        ("5. ALCANCE, METODOLOGIA Y LIMITACIONES", 11, True),
        (f"   Alcance: {report['scope_text'][:110]}", 8, False),
        (f"   Metodologia: {report['methodology_text'][:110]}", 8, False),
        (f"   Limitaciones: {report['limitations_text'][:110]}", 8, False),
        (f"   Recomendaciones: {report['recommendations_text'][:110]}", 8, False),
    ])

    # Paginate lines (52 lines per A4 page)
    pages_lines = [lines[i:i + 48] for i in range(0, len(lines), 48)] or [lines]

    objects: list[bytes] = []
    # Obj 1: Catalog, Obj 2: Pages, Obj 3: Font Regular, Obj 4: Font Bold
    font_reg_id = 3
    font_bold_id = 4
    first_page_obj = 5

    page_ids: list[int] = []
    content_objs: list[tuple[int, bytes]] = []
    next_id = first_page_obj
    for p_idx, plines in enumerate(pages_lines):
        page_id = next_id
        content_id = next_id + 1
        next_id += 2
        page_ids.append(page_id)

        stream_cmds = [
            "0.231 0.255 0.306 rg",
            "0 810 595 32 re f",
            "0.067 0.471 0.580 rg",
            "0 806 595 4 re f",
            "BT /F2 10 Tf 1 1 1 rg 36 822 Td (SEYSES PERU - LABOR COMPLIANCE 360 | CONFIDENCIAL) Tj ET",
            "0.133 0.149 0.180 rg",
        ]
        y = 785
        for text, size, bold in plines:
            font_tag = "/F2" if bold else "/F1"
            stream_cmds.append(f"BT {font_tag} {size} Tf 36 {y} Td ({_pdf_escape(text)}) Tj ET")
            y -= (size + 5)
        stream_cmds.append(
            f"BT /F1 8 Tf 0.4 0.4 0.4 rg 36 28 Td (Pagina {p_idx + 1} de {len(pages_lines)} - Generado desde fotografia historica inmutable SEYSES) Tj ET"
        )
        stream_bytes = "\n".join(stream_cmds).encode("latin-1")
        content_objs.append((page_id, content_id, stream_bytes))

    # Build PDF objects in order
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: dict[int, int] = {}

    def write_obj(obj_num: int, body: bytes):
        offsets[obj_num] = out.tell()
        out.write(f"{obj_num} 0 obj\n".encode("ascii"))
        out.write(body)
        out.write(b"\nendobj\n")

    kids_str = " ".join(f"{pid} 0 R" for pid in page_ids)
    write_obj(1, b"<< /Type /Catalog /Pages 2 0 R >>")
    write_obj(2, f"<< /Type /Pages /Kids [{kids_str}] /Count {len(page_ids)} >>".encode("ascii"))
    write_obj(font_reg_id, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    write_obj(font_bold_id, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")

    for page_id, content_id, stream_bytes in content_objs:
        write_obj(
            page_id,
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {content_id} 0 R >>".encode("ascii"),
        )
        write_obj(
            content_id,
            f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii") + stream_bytes + b"\nendstream",
        )

    xref_pos = out.tell()
    total_objs = next_id
    out.write(f"xref\n0 {total_objs}\n".encode("ascii"))
    out.write(b"0000000000 65535 f \n")
    for obj_i in range(1, total_objs):
        out.write(f"{offsets[obj_i]:010d} 00000 n \n".encode("ascii"))
    out.write(f"trailer\n<< /Size {total_objs} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii"))
    return out.getvalue()
