"""
Excel Workbook Incremental Sync & Data Loader for SEYSES Labor Compliance 360.
Loads and incrementally synchronizes operational audit data from
Auditoria_Laboral_2027_Revision_Integral.xlsx (19 sheets, multi-month blocks)
into the relational SQLite/Postgres schema:
- Detects changes on existing records (parameters, contractors, workers, periods,
  17 requirements, payroll records, workpapers, liquidations, findings, remediations)
- Creates any newly added records (new companies, workers, months, findings, cessations)
- Preserves existing IDs, user sessions, document version history, and audit chain
- Enforces multi-tenant scoping when invoked by a contractor admin
"""
from __future__ import annotations

import calendar
import datetime as dt
import json
import re
from decimal import Decimal
from pathlib import Path
from typing import Any

import openpyxl

from app.catalog import (
    ECONOMIC_CONCEPT_BY_CODE,
    ECONOMIC_CONCEPT_BY_NAME,
    initialize_period_requirements,
    seed_master_catalogs,
)
from app.config import AUDIT_EXCEL_PATH, dec, dec_raw, money_str, now_iso
from app.db import Database, new_id
from app.engines.crosscheck_engine import run_period_cross_checks
from app.engines.kpi_engine import evaluate_period_accreditation
from app.engines.ocr_extractor import save_versioned_document
from app.engines.report_generator import create_report_record
from app.engines.risk_engine import default_pi_for_criticality, evaluate_risk
from app.security import generate_totp_secret, hash_password, log_audit

# Exact 1-to-1 mapping from Excel 'Documentos' sheet (17 requirements) to REQ-01..REQ-17
EXCEL_DOC_REQ_MAP: dict[str, str] = {
    "boleta": "REQ-01",
    "sctr": "REQ-02",
    "vida ley": "REQ-03",
    "asistencia": "REQ-04",
    "contratos / t-registro": "REQ-05",
    "afp / onp / essalud": "REQ-06",
    "plame": "REQ-07",
    "pdt 601": "REQ-08",
    "remype": "REQ-09",
    "sencico": "REQ-10",
    "conafovicer": "REQ-11",
    "utilidades": "REQ-12",
    "cts": "REQ-13",
    "gratificación": "REQ-14",
    "gratificacion": "REQ-14",
    "liquidación": "REQ-15",
    "liquidacion": "REQ-15",
    "baja t-registro": "REQ-16",
    "destaque": "REQ-17",
}

# Mapping from Excel payroll/audit concept to (requirement_code, criterion_code, legal_basis)
CONCEPT_META_MAP: dict[str, tuple[str, str, str]] = {
    "sueldo": ("REQ-01", "VAL-01-01", "D.S. N.° 003-97-TR / D.S. N.° 006-2024-TR"),
    "asignación familiar": ("REQ-01", "VAL-01-02", "Ley N.° 25129 y D.S. N.° 035-90-TR"),
    "bono regular": ("REQ-01", "VAL-01-01", "D.S. N.° 003-97-TR Art. 6"),
    "he 25%": ("REQ-01", "VAL-01-03", "D.S. N.° 007-2002-TR Art. 10"),
    "he 35%": ("REQ-01", "VAL-01-03", "D.S. N.° 007-2002-TR Art. 10"),
    "he 100%": ("REQ-01", "VAL-01-03", "D.L. N.° 713 Art. 3 y D.S. N.° 007-2002-TR"),
    "feriado": ("REQ-01", "VAL-01-03", "D.L. N.° 713 Art. 9"),
    "vacaciones": ("REQ-01", "VAL-01-01", "D.L. N.° 713"),
    "descanso médico": ("REQ-01", "VAL-04-01", "Ley N.° 26790 Art. 12"),
    "lic. paternidad": ("REQ-01", "VAL-04-01", "Ley N.° 29409 / Ley N.° 30807"),
    "lic. grave": ("REQ-01", "VAL-04-01", "Ley N.° 30012"),
    "lic. fallecimiento": ("REQ-01", "VAL-04-01", "Ley N.° 31602"),
    "bono extraordinario": ("REQ-01", "VAL-01-01", "D.S. N.° 001-97-TR Art. 19"),
    "movilidad": ("REQ-01", "VAL-01-01", "D.S. N.° 001-97-TR Art. 19 inc. e)"),
    "sub. acc. laboral": ("REQ-01", "VAL-04-01", "Ley N.° 26790 / D.S. N.° 003-98-SA"),
    "sub. acc. común": ("REQ-01", "VAL-04-01", "Ley N.° 26790"),
    "sub. enfermedad": ("REQ-01", "VAL-04-01", "Ley N.° 26790 Art. 12"),
    "sub. maternidad": ("REQ-01", "VAL-04-01", "Ley N.° 26790 / Ley N.° 26644"),
    "tardanzas": ("REQ-04", "VAL-04-01", "D.S. N.° 004-2006-TR"),
    "otros descuentos": ("REQ-01", "VAL-01-04", "D.S. N.° 001-98-TR"),
    "afp fondo": ("REQ-06", "VAL-06-01", "D.S. N.° 054-97-EF"),
    "afp seguro": ("REQ-06", "VAL-06-01", "D.S. N.° 054-97-EF"),
    "afp comisión": ("REQ-06", "VAL-06-01", "D.S. N.° 054-97-EF"),
    "onp": ("REQ-06", "VAL-06-02", "D.L. N.° 19990 / Ley N.° 26504"),
    "quinta categoría": ("REQ-07", "VAL-07-02", "D.S. N.° 179-2004-EF Art. 34"),
    "essalud": ("REQ-06", "VAL-06-03", "Ley N.° 26790 Art. 6"),
    "sctr salud": ("REQ-02", "VAL-02-01", "Ley N.° 26790 / D.S. N.° 003-98-SA"),
    "sctr pensión": ("REQ-02", "VAL-02-01", "Ley N.° 26790 / D.S. N.° 003-98-SA"),
    "vida ley": ("REQ-03", "VAL-03-01", "D.L. N.° 688 / D.U. N.° 044-2019"),
    "depósito bancario": ("REQ-01", "VAL-01-04", "D.S. N.° 001-98-TR"),
    "liquidación": ("REQ-15", "VAL-15-01", "D.S. N.° 001-97-TR / D.L. N.° 713 / Ley N.° 27735"),
}


# Granular Role-Based Permissions for Incremental Excel Synchronization
# Ensures strict separation of duties (SEYSES auditors vs. contractors vs. client):
# - Contractors can ONLY sync contractor-input sheets ('Bases', 'Asistencia', 'Quinta', 'Declarada')
#   for their own company and ONLY on open (non-approved/non-closed) supervision periods.
# - Contractors can NEVER self-approve documents, close findings, edit contingencies, or change parameters.
# - Auditors can sync audit results/findings/workpapers/documents, but NOT global normative parameters or new companies.
# - Coordinators can sync all operational & normative data incrementally, but NOT full DB replace.
# - Superadmin has full sync + optional replace permissions.
ROLE_SYNC_PERMISSIONS: dict[str, dict[str, Any]] = {
    "SUPERADMIN": {
        "can_sync": True,
        "can_replace": True,
        "can_sync_parameters": True,
        "can_create_contractors": True,
        "can_create_periods": True,
        "can_sync_documents": True,
        "can_sync_contractor_inputs": True,
        "can_sync_audit_results": True,
        "scope_to_own_contractor": False,
        "allow_closed_periods": True,
        "label": "Control total (todas las hojas: normativa, empresas, nómina, documentos y hallazgos)",
    },
    "COORDINATOR": {
        "can_sync": True,
        "can_replace": False,
        "can_sync_parameters": True,
        "can_create_contractors": True,
        "can_create_periods": True,
        "can_sync_documents": True,
        "can_sync_contractor_inputs": True,
        "can_sync_audit_results": True,
        "scope_to_own_contractor": False,
        "allow_closed_periods": False,
        "label": "Sincronización incremental completa (normativa, empresas, periodos, documentos y hallazgos; sin reemplazo total)",
    },
    "AUDITOR": {
        "can_sync": True,
        "can_replace": False,
        "can_sync_parameters": False,
        "can_create_contractors": False,
        "can_create_periods": False,
        "can_sync_documents": True,
        "can_sync_contractor_inputs": True,
        "can_sync_audit_results": True,
        "scope_to_own_contractor": False,
        "allow_closed_periods": False,
        "label": "Auditoría operativa (trabajadores, nómina, documentos, recálculos y hallazgos en empresas/periodos existentes; sin editar normativa ni crear empresas)",
    },
    "CONTRACTOR_ADMIN": {
        "can_sync": True,
        "can_replace": False,
        "can_sync_parameters": False,
        "can_create_contractors": False,
        "can_create_periods": False,
        "can_sync_documents": False,
        "can_sync_contractor_inputs": True,
        "can_sync_audit_results": False,
        "scope_to_own_contractor": True,
        "allow_closed_periods": False,
        "label": "Solo hojas (contratista) de su propia empresa en periodos abiertos (Bases, Asistencia, Quinta, Declarada); no modifica validación documental ni hallazgos SEYSES",
    },
    "CONTRACTOR_USER": {
        "can_sync": False,
        "can_replace": False,
        "can_sync_parameters": False,
        "can_create_contractors": False,
        "can_create_periods": False,
        "can_sync_documents": False,
        "can_sync_contractor_inputs": False,
        "can_sync_audit_results": False,
        "scope_to_own_contractor": True,
        "allow_closed_periods": False,
        "label": "Sin permiso de carga masiva Excel (solo carga individual de archivos documentales de su empresa)",
    },
    "CLIENT_VIEWER": {
        "can_sync": False,
        "can_replace": False,
        "can_sync_parameters": False,
        "can_create_contractors": False,
        "can_create_periods": False,
        "can_sync_documents": False,
        "can_sync_contractor_inputs": False,
        "can_sync_audit_results": False,
        "scope_to_own_contractor": False,
        "allow_closed_periods": False,
        "label": "Solo lectura (sin permisos de carga de datos ni archivos)",
    },
}


def get_role_sync_permissions(role: str | None) -> dict[str, Any]:
    if not role:
        return ROLE_SYNC_PERMISSIONS["SUPERADMIN"]
    return ROLE_SYNC_PERMISSIONS.get(role, ROLE_SYNC_PERMISSIONS["CLIENT_VIEWER"])


class _SyncTracker:
    """Tracks created, updated, unchanged, and permission-skipped counts plus itemized change logs."""

    ENTITIES = (
        "normative_parameters",
        "contractors",
        "workers",
        "supervision_periods",
        "period_requirements",
        "payroll_records",
        "payroll_workpapers",
        "liquidations",
        "findings",
        "remediations",
    )

    def __init__(self, max_details: int = 200):
        self.stats: dict[str, dict[str, int]] = {
            e: {"created": 0, "updated": 0, "unchanged": 0} for e in self.ENTITIES
        }
        self.changes: list[dict[str, Any]] = []
        self.skipped_notices: list[str] = []
        self.max_details = max_details

    def skip_notice(self, message: str) -> None:
        if message not in self.skipped_notices:
            self.skipped_notices.append(message)

    def created(self, entity: str, key: str, detail: str) -> None:
        self.stats[entity]["created"] += 1
        if len(self.changes) < self.max_details:
            self.changes.append({"action": "CREADO", "entity": entity, "key": key, "detail": detail})

    def updated(self, entity: str, key: str, diffs: list[str]) -> None:
        self.stats[entity]["updated"] += 1
        if len(self.changes) < self.max_details:
            self.changes.append({"action": "ACTUALIZADO", "entity": entity, "key": key, "detail": "; ".join(diffs)})

    def unchanged(self, entity: str) -> None:
        self.stats[entity]["unchanged"] += 1

    def totals(self) -> dict[str, int]:
        return {
            "created": sum(v["created"] for v in self.stats.values()),
            "updated": sum(v["updated"] for v in self.stats.values()),
            "unchanged": sum(v["unchanged"] for v in self.stats.values()),
        }


def _clean_str(val: Any) -> str:
    if val is None:
        return ""
    return str(val).strip()


def _to_iso_date(val: Any) -> str | None:
    if val is None or val == "":
        return None
    if isinstance(val, (dt.datetime, dt.date)):
        return val.strftime("%Y-%m-%d")
    s = str(val).strip()
    if len(s) >= 10 and s[4] == "-" and s[7] == "-":
        return s[:10]
    return s


def _num_dec(val: Any) -> Decimal:
    if val is None or val == "":
        return Decimal("0.00")
    try:
        return dec(val)
    except Exception:
        return Decimal("0.00")


def _slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "", name.lower())
    return s or "empresa"


def _get_sheet(wb: openpyxl.Workbook, target_name: str, required: bool = True):
    """Find worksheet ignoring leading/trailing whitespace and case differences."""
    if target_name in wb.sheetnames:
        return wb[target_name]
    norm = target_name.strip().lower()
    for name in wb.sheetnames:
        if name.strip().lower() == norm:
            return wb[name]
    if required:
        raise KeyError(f"Hoja '{target_name}' no encontrada en el libro Excel.")
    return None


def _parse_repeated_table_blocks(ws, first_header_token: str) -> list[dict[str, Any]]:
    """
    Parse worksheets that contain multiple stacked monthly blocks with repeated header rows
    (e.g., ENERO 2027, FEBRERO 2027, MARZO 2027, ABRIL 2027...).
    """
    if ws is None:
        return []
    rows_out: list[dict[str, Any]] = []
    headers: list[str] | None = None
    first_tok_lower = first_header_token.strip().lower()

    for r in range(1, ws.max_row + 1):
        vals = [ws.cell(r, c).value for c in range(1, ws.max_column + 1)]
        if not any(v is not None and str(v).strip() != "" for v in vals):
            continue
        c0 = _clean_str(vals[0])
        c0_low = c0.lower()

        if c0_low == first_tok_lower:
            headers = [_clean_str(v) for v in vals]
            continue

        if "|" in c0 and all(v is None for v in vals[1:4]):
            headers = None
            continue

        if (
            c0_low in ("datos", "")
            or c0_low.startswith("simulación")
            or c0_low.startswith("estimación")
            or c0_low.startswith("liquidación bruta")
            or c0_low.startswith("sin ceses")
        ):
            continue

        if headers:
            rec: dict[str, Any] = {}
            for idx, h in enumerate(headers):
                if h:
                    rec[h] = vals[idx] if idx < len(vals) else None
            rows_out.append(rec)

    return rows_out


def _parse_parametros(wb: openpyxl.Workbook) -> dict[str, dict[str, Any]]:
    ws = _get_sheet(wb, "Parametros", required=False)
    if ws is None:
        return {}
    blocks: dict[str, dict[str, Any]] = {}
    current_period: str | None = None
    in_table = False

    for r in range(1, ws.max_row + 1):
        k = _clean_str(ws.cell(r, 1).value)
        v = ws.cell(r, 2).value
        note = _clean_str(ws.cell(r, 3).value)
        if not k:
            continue
        if k.upper().startswith("PARAMETROS |"):
            in_table = False
            current_period = None
            continue
        if k.lower() in ("parámetro", "parametro"):
            in_table = True
            continue
        if in_table:
            if k.lower() == "periodo":
                current_period = _clean_str(v)
                blocks.setdefault(current_period, {})
            elif current_period:
                blocks[current_period][k] = {"value": v, "note": note}
    return blocks


def _parse_afectaciones(wb: openpyxl.Workbook) -> dict[str, dict[str, Any]]:
    ws = _get_sheet(wb, "Afectaciones", required=False)
    rows = _parse_repeated_table_blocks(ws, "Concepto")
    out: dict[str, dict[str, Any]] = {}
    for row in rows:
        c = _clean_str(row.get("Concepto"))
        if c:
            out[c.lower()] = {
                "concepto": c,
                "naturaleza": _clean_str(row.get("Naturaleza")),
                "afp": int(row.get("AFP") or 0),
                "onp": int(row.get("ONP") or 0),
                "essalud": int(row.get("EsSalud") or 0),
            }
    return out


def _parse_guia(wb: openpyxl.Workbook) -> list[tuple[str, str]]:
    ws = _get_sheet(wb, "Guia", required=False)
    if ws is None:
        return []
    notes: list[tuple[str, str]] = []
    for r in range(4, ws.max_row + 1):
        t = _clean_str(ws.cell(r, 1).value)
        inst = _clean_str(ws.cell(r, 2).value)
        if t and inst:
            notes.append((t, inst))
    return notes


def _parse_registro_gestion(wb: openpyxl.Workbook) -> dict[str, dict[str, Any]]:
    ws = _get_sheet(wb, "Registro gestión", required=False)
    if ws is None:
        return {}
    headers = [_clean_str(ws.cell(1, c).value) for c in range(1, ws.max_column + 1)]
    out: dict[str, dict[str, Any]] = {}
    for r in range(2, ws.max_row + 1):
        vals = [ws.cell(r, c).value for c in range(1, ws.max_column + 1)]
        fid = _clean_str(vals[0])
        if not fid:
            continue
        rec = {headers[i]: vals[i] for i in range(len(headers)) if headers[i]}
        out[fid] = rec
    return out


def _parse_resumen_historico(wb: openpyxl.Workbook) -> dict[str, dict[str, Decimal]]:
    ws = _get_sheet(wb, "Resumen Riesgo Historico", required=False)
    if ws is None:
        return {}
    summary: dict[str, dict[str, Decimal]] = {}
    section = "confirmed"
    for r in range(1, ws.max_row + 1):
        c0 = _clean_str(ws.cell(r, 1).value)
        if not c0:
            continue
        u = c0.upper()
        if "REGULARIZADA" in u:
            section = "regularized"
            continue
        if "SALDO PENDIENTE" in u:
            section = "pending"
            continue
        if c0.lower() == "empresa" or "RESUMEN RIESGO HISTORICO" in u:
            continue
        total_val = ws.cell(r, 14).value
        if total_val is not None:
            summary.setdefault(c0, {})[section] = _num_dec(total_val)
    return summary


def _map_pension_system(pension: str, afp: str) -> str:
    p = pension.strip().upper()
    if p == "ONP":
        return "ONP"
    a = afp.strip().upper()
    if "PRIMA" in a:
        return "AFP_PRIMA"
    if "PROFUTURO" in a:
        return "AFP_PROFUTURO"
    if "HABITAT" in a:
        return "AFP_HABITAT"
    return "AFP_INTEGRA"


def _map_criticality(excel_risk: str) -> str:
    r = excel_risk.strip().lower()
    if "crít" in r or "crit" in r:
        return "CRITICO"
    if "alto" in r:
        return "ALTO"
    if "mod" in r or "med" in r:
        return "MEDIO"
    return "BAJO"


# Realistic Peruvian names replacing "Trabajador ficticio A01..G05" for clear demo readability
REALISTIC_WORKER_NAMES: dict[str, str] = {
    "A01": "Carlos Mendoza Quispe",
    "A02": "Lucía Paredes Torres",
    "A03": "Jorge Ramírez Silva",
    "A04": "María Castro López",
    "A05": "Diego Huamán Flores",
    "B01": "Andrea Morales Vega",
    "B02": "Luis Herrera Campos",
    "B03": "Sofía Navarro Ríos",
    "B04": "Miguel Salazar Cruz",
    "B05": "Camila Rojas Peña",
    "G01": "Ricardo Vargas León",
    "G02": "Valeria Soto Chávez",
    "G03": "Fernando Aguilar Díaz",
    "G04": "Paola Delgado Mendoza",
    "G05": "Andrés Castillo Romero",
}


def _normalize_worker_name(wcode: str, raw_name: str) -> str:
    clean = _clean_str(raw_name)
    code_up = _clean_str(wcode).upper()
    if not clean or "ficticio" in clean.lower():
        return REALISTIC_WORKER_NAMES.get(code_up, clean or f"Colaborador {code_up}")
    return clean


def _clean_excel_sustento(raw: str) -> str:
    txt = _clean_str(raw)
    if not txt:
        return ""
    if txt.upper().startswith("DEMO:"):
        return ""
    # Strip trailing Excel risk annotations like "P=4, I=5" or "Matriz riesgo Excel..."
    txt = re.sub(r"\s*Matriz riesgo Excel:.*$", "", txt, flags=re.IGNORECASE).strip()
    txt = re.sub(r"\s*;?\s*P\s*=\s*\d+\s*,\s*I\s*=\s*\d+\.?$", "", txt, flags=re.IGNORECASE).strip()
    return txt


def _map_finding_status(estado_tecnico: str, riesgo_vigente: str, conf_amt: Decimal = Decimal("0.00"), reg_amt: Decimal = Decimal("0.00")) -> str:
    et = estado_tecnico.strip().lower()
    rv = riesgo_vigente.strip().lower()
    if "regularizado" in et or "cerrado" in rv or (conf_amt > Decimal("0.00") and reg_amt >= conf_amt):
        return "CERRADO"
    if conf_amt > Decimal("0.00") and Decimal("0.00") < reg_amt < conf_amt:
        return "SUBSANADO_PARCIALMENTE"
    if "revisar inversa" in et:
        return "EN_REVISION"
    if "confirmado" in et:
        return "CONFIRMADO"
    return "NOTIFICADO"


def _map_finding_type(concepto: str, grupo: str, tipo_riesgo: str) -> str:
    tr = tipo_riesgo.strip().lower()
    grp = grupo.strip().lower()
    c = concepto.strip().lower()
    if "inversa" in tr:
        return "ERROR_CALCULO"
    if c in ("afp fondo", "afp seguro", "afp comisión", "afp comision", "onp", "essalud", "quinta categoría", "quinta categoria"):
        return "DIFERENCIA_PREVISIONAL"
    if c in ("sctr salud", "sctr pensión", "sctr pension", "vida ley"):
        return "FALTA_COBERTURA_ACREDITADA"
    if c in ("liquidación", "liquidacion", "cts", "gratificación", "gratificacion", "utilidades"):
        return "DIFERENCIA_BENEFICIOS_SOCIALES"
    if c in ("tardanzas", "otros descuentos", "depósito bancario", "deposito bancario") or grp in ("ingreso", "banco") or "ingreso" in tr:
        return "DIFERENCIA_REMUNERATIVA"
    if grp == "descuento":
        return "DIFERENCIA_PREVISIONAL"
    return "DIFERENCIA_REMUNERATIVA"


def _map_demo_tag(tipo_riesgo: str, estado_tecnico: str) -> str:
    et = estado_tecnico.strip().lower()
    tr = tipo_riesgo.strip().lower()
    if "regularizado" in et:
        return "REGULARIZADO"
    if "inversa" in tr:
        return "DIFERENCIA_INVERSA"
    if "ingreso" in tr:
        return "INGRESO"
    if "descuento" in tr:
        return "DESCUENTO"
    return "AUDITORIA_EXCEL"


def _period_end_date(period_code: str) -> str:
    y, m = [int(x) for x in period_code.split("-")]
    last_day = calendar.monthrange(y, m)[1]
    return f"{y:04d}-{m:02d}-{last_day:02d}"


def _diff_fields(existing: dict[str, Any], new_vals: dict[str, Any], labels: dict[str, str] | None = None) -> list[str]:
    """Compare selected fields between DB row and incoming Excel values; return human-readable diffs."""
    diffs: list[str] = []
    for k, nv in new_vals.items():
        ov = existing.get(k)
        ov_norm = "" if ov is None else str(ov)
        nv_norm = "" if nv is None else str(nv)
        if ov_norm != nv_norm:
            lbl = (labels or {}).get(k, k)
            diffs.append(f"{lbl}: {ov_norm or '—'} → {nv_norm or '—'}")
    return diffs


def _sync_normative_parameters_from_excel(
    db: Database,
    param_blocks: dict[str, dict[str, Any]],
    afectaciones: dict[str, dict[str, Any]],
    tracker: _SyncTracker,
) -> None:
    """Upsert normative parameters from the Excel 'Parametros' & 'Afectaciones' sheets with change detection."""
    if not param_blocks:
        return
    latest_period = sorted(param_blocks.keys())[-1]
    p0 = param_blocks[latest_period]
    now = now_iso()

    def _p_dec(key: str, default: str) -> Decimal:
        item = p0.get(key)
        if not item or item["value"] is None:
            return dec_raw(default)
        return dec_raw(item["value"])

    rmv = _p_dec("RMV", "1230")
    uit = _p_dec("UIT", "5500")
    afp_fondo = _p_dec("AFP fondo", "0.10") * Decimal(100)
    afp_seguro = _p_dec("AFP seguro", "0.0137") * Decimal(100)
    tope_seguro = _p_dec("Tope seguro", "12732.70")
    onp = _p_dec("ONP", "0.13") * Decimal(100)
    essalud = _p_dec("EsSalud", "0.09") * Decimal(100)
    com_habitat = _p_dec("Habitat", "0.0147") * Decimal(100)
    com_integra = _p_dec("Integra", "0.0155") * Decimal(100)
    com_prima = _p_dec("Prima", "0.0160") * Decimal(100)
    com_profuturo = _p_dec("Profuturo", "0.0169") * Decimal(100)
    tolerancia = _p_dec("Tolerancia", "0.01")
    divisor = _p_dec("Divisor diario", "30")

    excel_params = [
        ("RMV", "Remuneración Mínima Vital (Excel Auditoría 2027)", "Remuneraciones", money_str(rmv), "PEN", "Parámetro hoja Parametros (referencial 2027)", "Excel Auditoria_Laboral_2027"),
        ("UIT_VALOR", "Unidad Impositiva Tributaria (Excel Auditoría 2027)", "Tributario", money_str(uit), "PEN", "Parámetro hoja Parametros (simulada 2027)", "Excel Auditoria_Laboral_2027"),
        ("AFP_OBLIG_TASA", "Aporte Obligatorio Fondo AFP", "Previsional", f"{afp_fondo:.2f}", "PORCENTAJE", "SBS dic 2026 (hoja Parametros)", "Excel Auditoria_Laboral_2027"),
        ("AFP_PRIMA_SEGURO", "Prima de Seguro AFP (Excel 2027)", "Previsional", f"{afp_seguro:.2f}", "PORCENTAJE", "SBS dic 2026 (hoja Parametros)", "Excel Auditoria_Laboral_2027"),
        ("AFP_TOPE_SEGURO", "Remuneración Máxima Asegurable Seguro AFP", "Previsional", money_str(tope_seguro), "PEN", "SBS dic 2026 (hoja Parametros)", "Excel Auditoria_Laboral_2027"),
        ("ONP_TASA", "Tasa Aporte Obligatorio ONP (SNP)", "Previsional", f"{onp:.2f}", "PORCENTAJE", "Régimen general (hoja Parametros)", "Excel Auditoria_Laboral_2027"),
        ("ESSALUD_TASA", "Tasa Aporte Empleador EsSalud", "Seguridad Social", f"{essalud:.2f}", "PORCENTAJE", "Régimen general (hoja Parametros)", "Excel Auditoria_Laboral_2027"),
        ("AFP_COMISION_FLUJO", "Comisión AFP Flujo Base (Integra)", "Previsional", f"{com_integra:.2f}", "PORCENTAJE", "Comisión flujo Integra (hoja Parametros)", "Excel Auditoria_Laboral_2027"),
        ("AFP_COMISION_HABITAT", "Comisión AFP Flujo – Habitat", "Previsional", f"{com_habitat:.2f}", "PORCENTAJE", "Comisión flujo Habitat (hoja Parametros)", "Excel Auditoria_Laboral_2027"),
        ("AFP_COMISION_INTEGRA", "Comisión AFP Flujo – Integra", "Previsional", f"{com_integra:.2f}", "PORCENTAJE", "Comisión flujo Integra (hoja Parametros)", "Excel Auditoria_Laboral_2027"),
        ("AFP_COMISION_PRIMA", "Comisión AFP Flujo – Prima", "Previsional", f"{com_prima:.2f}", "PORCENTAJE", "Comisión flujo Prima (hoja Parametros)", "Excel Auditoria_Laboral_2027"),
        ("AFP_COMISION_PROFUTURO", "Comisión AFP Flujo – Profuturo", "Previsional", f"{com_profuturo:.2f}", "PORCENTAJE", "Comisión flujo Profuturo (hoja Parametros)", "Excel Auditoria_Laboral_2027"),
        ("TOLERANCIA_MONETARIA", "Tolerancia de Redondeo Monetario (Excel 2027)", "Auditoría", money_str(tolerancia), "PEN", "Parámetro hoja Parametros (S/ 0.01)", "Excel Auditoria_Laboral_2027"),
        ("DIVISOR_DIARIO", "Divisor Diario de Nómina", "Remuneraciones", f"{divisor:.0f}", "DIAS", "Convención de cálculo mensual (30 días)", "Excel Auditoria_Laboral_2027"),
        ("MATRIZ_AFECTACIONES", "Matriz de Afectaciones AFP/ONP/EsSalud (18 conceptos)", "Auditoría", json.dumps(afectaciones, ensure_ascii=False), "TEXTO", "Hoja Afectaciones del libro Excel", "Excel Auditoria_Laboral_2027"),
    ]

    with db.session() as conn:
        for code, name, cat, val, unit, legal, src in excel_params:
            row = conn.execute(
                "SELECT id, value FROM normative_parameters WHERE param_code = ? AND valid_from = '2027-01-01'",
                (code,),
            ).fetchone()
            if row:
                if str(row["value"]) != str(val):
                    conn.execute(
                        """UPDATE normative_parameters
                           SET name = ?, category = ?, value = ?, unit = ?, legal_basis = ?, source = ?,
                               version = '2027-excel', is_verified = 1, is_fictitious_demo = 1
                           WHERE id = ?""",
                        (name, cat, val, unit, legal, src, row["id"]),
                    )
                    detail_val = f"valor: {row['value']} → {val}" if code != "MATRIZ_AFECTACIONES" else "matriz actualizada"
                    tracker.updated("normative_parameters", code, [detail_val])
                else:
                    tracker.unchanged("normative_parameters")
            else:
                conn.execute(
                    """INSERT INTO normative_parameters
                       (id, param_code, name, category, value, unit, legal_basis, source,
                        valid_from, valid_to, version, is_verified, is_fictitious_demo, approved_by, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, '2027-01-01', '2027-12-31', '2027-excel', 1, 1, 'Carga Excel Auditoría', ?)""",
                    (new_id(), code, name, cat, val, unit, legal, src, now),
                )
                tracker.created("normative_parameters", code, f"{name} = {val if code != 'MATRIZ_AFECTACIONES' else '(matriz)'}")


def clear_operational_data(db: Database) -> None:
    """Clear operational tables before a full wipe/reload from Excel (preserves master catalogs & audit_logs)."""
    tables_in_delete_order = [
        "notifications",
        "reports",
        "remediations",
        "findings",
        "cross_checks",
        "liquidation_audits",
        "payroll_workpapers",
        "payroll_records",
        "validation_evaluations",
        "document_extractions",
        "documents",
        "period_requirements",
        "supervision_periods",
        "workers",
        "sessions",
        "users",
        "service_contracts",
        "contractors",
        "projects",
        "clients",
    ]
    with db.session() as conn:
        for tbl in tables_in_delete_order:
            conn.execute(f"DELETE FROM {tbl}")


def _ensure_base_org_and_users(
    db: Database,
    src_name: str,
    sheets_count: int,
    periods_sorted: list[str],
    now: str,
) -> tuple[str, str, dict[str, str]]:
    """Ensure Statkraft client, project, and core SEYSES/Client users exist without duplicating them."""
    client = db.fetch_one("SELECT * FROM clients WHERE code = 'CLI-STATKRAFT'")
    if not client:
        client = db.fetch_one("SELECT * FROM clients ORDER BY created_at ASC LIMIT 1")
    if client:
        client_id = client["id"]
    else:
        client_id = new_id()
        db.execute(
            """INSERT INTO clients
               (id, code, ruc, business_name, trade_name, sector, status, contact_name, contact_email, created_at, updated_at)
               VALUES (?, 'CLI-STATKRAFT', '20500000101', 'Statkraft Perú S.A.', 'Statkraft Perú',
                       'Generación de Energía Renovable', 'ACTIVO',
                       'Gerencia de Sostenibilidad y Contratistas', 'ejecutivo@statkraft.pe', ?, ?)""",
            (client_id, now, now),
        )

    period_range_label = f"{periods_sorted[0]} a {periods_sorted[-1]}" if periods_sorted else "2027"
    project = db.fetch_one("SELECT * FROM projects WHERE code = 'PRJ-AUD-2027'")
    if not project:
        project = db.fetch_one("SELECT * FROM projects WHERE client_id = ? ORDER BY created_at ASC LIMIT 1", (client_id,))
    if project:
        project_id = project["id"]
        new_proj_name = f"Auditoría Laboral Integral 2027 ({period_range_label})"
        if project["code"] == "PRJ-AUD-2027" and project["name"] != new_proj_name:
            db.execute(
                "UPDATE projects SET name = ?, description = ?, updated_at = ? WHERE id = ?",
                (
                    new_proj_name,
                    f"Datos sincronizados desde {src_name} ({sheets_count} hojas, periodos {', '.join(periods_sorted)}).",
                    now,
                    project_id,
                ),
            )
    else:
        project_id = new_id()
        db.execute(
            """INSERT INTO projects
               (id, client_id, code, name, location, description, start_date, end_date, status, created_at, updated_at)
               VALUES (?, ?, 'PRJ-AUD-2027', ?, 'Lima / Operaciones Perú', ?, '2027-01-01', '2027-12-31', 'ACTIVO', ?, ?)""",
            (
                project_id,
                client_id,
                f"Auditoría Laboral Integral 2027 ({period_range_label})",
                f"Datos cargados automáticamente desde {src_name} ({sheets_count} hojas, periodos {', '.join(periods_sorted)}).",
                now,
                now,
            ),
        )

    core_users = [
        ("admin@seyses.pe", "Dra. Valeria Mendoza (Superadmin SEYSES)", "SUPERADMIN", None, None, "Seyses2027!", 1),
        ("coordinador@seyses.pe", "Ing. Ricardo Salazar (Coordinador SEYSES)", "COORDINATOR", None, None, "Seyses2027!", 1),
        ("auditor@seyses.pe", "CPC Lucía Navarro (Auditor Laboral SEYSES)", "AUDITOR", None, None, "Seyses2027!", 1),
        ("ejecutivo@statkraft.pe", "Gerencia Laboral Statkraft Perú", "CLIENT_VIEWER", client_id, None, "Statkraft2027!", 0),
    ]
    user_ids: dict[str, str] = {}
    for email, fname, role, cl_id, ct_id, pwd, mfa in core_users:
        row = db.fetch_one("SELECT id FROM users WHERE email = ?", (email,))
        if row:
            user_ids[email] = row["id"]
        else:
            uid = new_id()
            pw_hash, pw_salt = hash_password(pwd)
            mfa_sec = generate_totp_secret() if mfa else None
            db.execute(
                """INSERT INTO users
                   (id, email, full_name, role, client_id, contractor_id, password_hash, password_salt,
                    mfa_enabled, mfa_secret, is_active, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)""",
                (uid, email, fname, role, cl_id, ct_id, pw_hash, pw_salt, mfa, mfa_sec, now, now),
            )
            user_ids[email] = uid

    return client_id, project_id, user_ids


def sync_audit_workbook_into_db(
    db: Database,
    excel_path: Path | str | None = None,
    actor_user: dict[str, Any] | None = None,
    scoped_contractor_id: str | None = None,
    is_initial_seed: bool = False,
) -> dict[str, Any]:
    """
    Incrementally synchronize an audit Excel workbook into the database:
    - Detects differences on existing records and updates only changed fields
    - Creates any new contractors, workers, periods, requirements, payroll records,
      workpapers, liquidations, findings, and remediations
    - Preserves all existing IDs, user sessions, document versions, and SHA-256 audit log chain
    - If `scoped_contractor_id` is set (e.g. CONTRACTOR_ADMIN upload), strictly restricts
      synchronization to that contractor's rows (multi-tenant isolation).
    """
    seed_master_catalogs(db)
    src_path = Path(excel_path) if excel_path else AUDIT_EXCEL_PATH
    if not src_path.exists():
        raise FileNotFoundError(f"No se encontró el archivo Excel de auditoría en: {src_path}")

    actor_role = "SUPERADMIN" if is_initial_seed or not actor_user else actor_user["role"]
    perms = get_role_sync_permissions(actor_role)
    if not perms["can_sync"]:
        raise PermissionError(f"El rol {actor_role} no tiene permisos para cargar o sincronizar libros Excel.")

    if perms["scope_to_own_contractor"] and not scoped_contractor_id:
        scoped_contractor_id = actor_user.get("contractor_id") if actor_user else None

    wb = openpyxl.load_workbook(src_path, data_only=True)
    tracker = _SyncTracker()
    now = now_iso()

    # 1. Parse workbook sheets (contractor-only uploads only strictly require the contractor sheets)
    param_blocks = _parse_parametros(wb)
    afectaciones = _parse_afectaciones(wb)
    guia_notes = _parse_guia(wb)
    bases_rows = _parse_repeated_table_blocks(_get_sheet(wb, "Bases (contratista)"), "ID")
    asist_rows = _parse_repeated_table_blocks(_get_sheet(wb, "Asistencia (contratista)"), "ID")
    quinta_rows = _parse_repeated_table_blocks(_get_sheet(wb, "Quinta (contratista)", required=False), "ID")
    decl_rows = _parse_repeated_table_blocks(_get_sheet(wb, "Declarada (contratista)"), "ID")
    recalc_rows = _parse_repeated_table_blocks(_get_sheet(wb, "Recalculo", required=False), "ID")
    benef_rows = _parse_repeated_table_blocks(_get_sheet(wb, "Beneficios", required=False), "ID")
    liq_rows = _parse_repeated_table_blocks(_get_sheet(wb, "Liquidaciones", required=False), "ID")
    doc_rows = _parse_repeated_table_blocks(_get_sheet(wb, "Documentos", required=perms["can_sync_documents"]), "Empresa")
    obs_rows = _parse_repeated_table_blocks(_get_sheet(wb, "Observaciones", required=perms["can_sync_audit_results"]), "ID hallazgo")
    gest_rows = _parse_repeated_table_blocks(_get_sheet(wb, "Gestion", required=perms["can_sync_audit_results"]), "ID hallazgo")
    reg_gest_map = _parse_registro_gestion(wb)
    riesgo_rows = _parse_repeated_table_blocks(_get_sheet(wb, "Resumen Riesgo Laboral", required=False), "Empresa")
    control_rows = _parse_repeated_table_blocks(_get_sheet(wb, "Resumen Control Laboral", required=False), "Empresa")
    hist_summary = _parse_resumen_historico(wb)

    # Sync normative parameters (SUPERADMIN & COORDINATOR only)
    if perms["can_sync_parameters"]:
        _sync_normative_parameters_from_excel(db, param_blocks, afectaciones, tracker)
    elif param_blocks or afectaciones:
        tracker.skip_notice(
            f"Hojas 'Parametros' y 'Afectaciones' omitidas: el rol {actor_role} no tiene permiso para modificar parámetros normativos."
        )

    asist_map = {(_clean_str(r.get("Periodo")), _clean_str(r.get("ID"))): r for r in asist_rows}
    quinta_map = {(_clean_str(r.get("Periodo")), _clean_str(r.get("ID"))): r for r in quinta_rows}
    decl_map = {(_clean_str(r.get("Periodo")), _clean_str(r.get("ID"))): r for r in decl_rows}
    recalc_map = {(_clean_str(r.get("Periodo")), _clean_str(r.get("ID"))): r for r in recalc_rows}
    benef_map = {(_clean_str(r.get("Periodo")), _clean_str(r.get("ID"))): r for r in benef_rows}
    riesgo_map = {(_clean_str(r.get("Periodo")), _clean_str(r.get("Empresa"))): r for r in riesgo_rows}
    control_map = {(_clean_str(r.get("Periodo")), _clean_str(r.get("Empresa"))): r for r in control_rows}
    obs_by_id = {_clean_str(r.get("ID hallazgo")): r for r in obs_rows if _clean_str(r.get("ID hallazgo"))}
    gest_by_id = {_clean_str(g.get("ID hallazgo")): g for g in gest_rows if _clean_str(g.get("ID hallazgo"))}

    periods_sorted = sorted(
        {
            p
            for p in (
                [_clean_str(r.get("Periodo")) for r in bases_rows]
                + [_clean_str(r.get("Periodo")) for r in control_rows]
                + [_clean_str(r.get("Periodo")) for r in doc_rows]
                + list(param_blocks.keys())
            )
            if p
        }
    )
    companies_ordered: list[str] = []
    for src in (control_rows, riesgo_rows, bases_rows, doc_rows):
        for r in src:
            emp = _clean_str(r.get("Empresa"))
            if emp and emp not in companies_ordered:
                companies_ordered.append(emp)

    # 2. Ensure base client, project & SEYSES users exist
    client_id, project_id, user_ids = _ensure_base_org_and_users(
        db, src_path.name, len(wb.sheetnames), periods_sorted, now
    )
    auditor_id = user_ids["auditor@seyses.pe"]
    coord_id = user_ids["coordinador@seyses.pe"]
    admin_id = user_ids["admin@seyses.pe"]

    # If scoped to a specific contractor (CONTRACTOR_ADMIN), filter companies to ONLY their contractor
    allowed_companies: set[str] | None = None
    if scoped_contractor_id:
        scoped_c = db.fetch_one("SELECT * FROM contractors WHERE id = ?", (scoped_contractor_id,))
        if not scoped_c:
            raise ValueError("Contratista del usuario no encontrada.")
        allowed_companies = set()
        for emp in companies_ordered:
            if (
                emp.lower() == _clean_str(scoped_c.get("trade_name")).lower()
                or emp.lower() == _clean_str(scoped_c.get("business_name")).lower()
                or f"contratista {emp.lower()}" in _clean_str(scoped_c.get("business_name")).lower()
            ):
                allowed_companies.add(emp)
        if not allowed_companies:
            raise ValueError(
                f"El archivo Excel no contiene registros de su empresa ({scoped_c.get('trade_name') or scoped_c['business_name']})."
            )
        ignored_other = [e for e in companies_ordered if e not in allowed_companies]
        if ignored_other:
            tracker.skip_notice(
                f"Aislamiento multiempresa: se omitieron filas de otras empresas ({', '.join(ignored_other)})."
            )
        companies_ordered = [e for e in companies_ordered if e in allowed_companies]

    # 3. UPSERT CONTRACTORS, SERVICE CONTRACTS & CONTRACTOR USERS
    contractor_ids: dict[str, str] = {}
    contract_ids: dict[str, str] = {}
    contractor_rows_cache: dict[str, dict[str, Any]] = {}
    contract_rows_cache: dict[str, dict[str, Any]] = {}
    period_range_label = f"{periods_sorted[0]} a {periods_sorted[-1]}" if periods_sorted else "2027"

    for idx, emp in enumerate(companies_ordered, start=1):
        ruc = f"FICTICIO-{idx}"
        for pcode in periods_sorted:
            ctrl = control_map.get((pcode, emp)) or {}
            ries = riesgo_map.get((pcode, emp)) or {}
            found_ruc = _clean_str(ctrl.get("RUC de la empresa") or ries.get("RUC"))
            if found_ruc:
                ruc = found_ruc
                break

        slug = _slugify(emp)
        email_admin = f"admin@{slug}.pe"
        business_name = f"Contratista {emp} (Auditoría 2027)" if len(emp) <= 12 else emp

        existing_c = (
            db.fetch_one("SELECT * FROM contractors WHERE id = ?", (scoped_contractor_id,))
            if scoped_contractor_id
            else (
                db.fetch_one("SELECT * FROM contractors WHERE ruc = ?", (ruc,))
                or db.fetch_one("SELECT * FROM contractors WHERE LOWER(trade_name) = LOWER(?)", (emp,))
            )
        )

        if existing_c:
            cid = existing_c["id"]
            if perms["can_create_contractors"]:
                diffs = _diff_fields(
                    existing_c,
                    {"ruc": ruc, "trade_name": emp, "business_name": business_name},
                    {"ruc": "RUC", "trade_name": "Nombre comercial", "business_name": "Razón social"},
                )
                if diffs:
                    db.execute(
                        "UPDATE contractors SET ruc = ?, trade_name = ?, business_name = ?, updated_at = ? WHERE id = ?",
                        (ruc, emp, business_name, now, cid),
                    )
                    tracker.updated("contractors", emp, diffs)
                else:
                    tracker.unchanged("contractors")
            else:
                tracker.unchanged("contractors")
        else:
            if not perms["can_create_contractors"]:
                tracker.skip_notice(
                    f"Empresa nueva '{emp}' omitida: el rol {actor_role} no tiene permiso para registrar nuevas contratistas."
                )
                continue
            cid = new_id()
            db.execute(
                """INSERT INTO contractors
                   (id, client_id, parent_contractor_id, ruc, business_name, trade_name, company_type,
                    economic_activity, ciiu_code, default_labor_regime, is_remype, remype_category,
                    remype_reg_date, sencico_applicable, conafovicer_applicable, utilidades_applicable,
                    contact_name, contact_email, status, created_at, updated_at)
                   VALUES (?, ?, NULL, ?, ?, ?, 'CONTRATISTA',
                           'Servicios Operativos y Mantenimiento Industrial', '4290', 'REGIMEN_GENERAL',
                           0, NULL, NULL, 0, 0, 1, ?, ?, 'ACTIVO', ?, ?)""",
                (cid, client_id, ruc, business_name, emp, f"Responsable Laboral {emp}", email_admin, now, now),
            )
            tracker.created("contractors", emp, f"Nueva contratista {emp} (RUC {ruc})")

        existing_sc = db.fetch_one(
            "SELECT * FROM service_contracts WHERE contractor_id = ? ORDER BY created_at ASC LIMIT 1",
            (cid,),
        )
        if existing_sc:
            sc_id = existing_sc["id"]
        else:
            sc_id = new_id()
            db.execute(
                """INSERT INTO service_contracts
                   (id, project_id, contractor_id, contract_number, service_description, start_date, end_date,
                    risk_activity, marsh_allowed, pdt601_required, status, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, '2027-01-01', '2027-12-31', 1, 1, 1, 'VIGENTE', ?, ?)""",
                (
                    sc_id,
                    project_id,
                    cid,
                    f"CTR-AUD-2027-{slug.upper()[:8]}-{sc_id[:4].upper()}",
                    f"Contrato de Servicios – Empresa {emp} ({period_range_label})",
                    now,
                    now,
                ),
            )

        # Ensure contractor admin user exists
        u_row = db.fetch_one("SELECT id FROM users WHERE email = ?", (email_admin,))
        if u_row:
            user_ids[email_admin] = u_row["id"]
        else:
            uid = new_id()
            pw_hash, pw_salt = hash_password("Contratista2027!")
            db.execute(
                """INSERT INTO users
                   (id, email, full_name, role, client_id, contractor_id, password_hash, password_salt,
                    mfa_enabled, mfa_secret, is_active, created_at, updated_at)
                   VALUES (?, ?, ?, 'CONTRACTOR_ADMIN', ?, ?, ?, ?, 0, NULL, 1, ?, ?)""",
                (uid, email_admin, f"Admin Contratista {emp}", client_id, cid, pw_hash, pw_salt, now, now),
            )
            user_ids[email_admin] = uid

        if idx == 1 and not scoped_contractor_id:
            op_email = f"operativo@{slug}.pe"
            op_row = db.fetch_one("SELECT id FROM users WHERE email = ?", (op_email,))
            if op_row:
                user_ids[op_email] = op_row["id"]
            else:
                uid = new_id()
                pw_hash, pw_salt = hash_password("Contratista2027!")
                db.execute(
                    """INSERT INTO users
                       (id, email, full_name, role, client_id, contractor_id, password_hash, password_salt,
                        mfa_enabled, mfa_secret, is_active, created_at, updated_at)
                       VALUES (?, ?, ?, 'CONTRACTOR_USER', ?, ?, ?, ?, 0, NULL, 1, ?, ?)""",
                    (uid, op_email, f"Operativo Contratista {emp}", client_id, cid, pw_hash, pw_salt, now, now),
                )
                user_ids[op_email] = uid

        contractor_ids[emp] = cid
        contract_ids[emp] = sc_id
        contractor_rows_cache[emp] = db.fetch_one("SELECT * FROM contractors WHERE id = ?", (cid,))
        contract_rows_cache[emp] = db.fetch_one("SELECT * FROM service_contracts WHERE id = ?", (sc_id,))

    # 4. UPSERT WORKERS (use latest period row per worker ID so salary/regime changes in newer months apply!)
    latest_base_by_worker: dict[str, dict[str, Any]] = {}
    for b in sorted(bases_rows, key=lambda r: _clean_str(r.get("Periodo"))):
        wcode = _clean_str(b.get("ID"))
        emp = _clean_str(b.get("Empresa"))
        if wcode and emp in contractor_ids:
            latest_base_by_worker[wcode] = b

    worker_ids_by_code: dict[str, str] = {}
    worker_meta_by_code: dict[str, dict[str, Any]] = {}
    worker_id_by_emp_name: dict[tuple[str, str], str] = {}

    for wcode, b in latest_base_by_worker.items():
        emp = _clean_str(b.get("Empresa"))
        cid = contractor_ids[emp]
        sc_id = contract_ids[emp]
        raw_wname = _clean_str(b.get("Trabajador"))
        full_name = _normalize_worker_name(wcode, raw_wname)
        hire_date = _to_iso_date(b.get("Fecha ingreso")) or "2025-01-01"
        sueldo = _num_dec(b.get("Sueldo"))
        pension_sys = _map_pension_system(_clean_str(b.get("Pensión")), _clean_str(b.get("AFP")))
        modalidad = _clean_str(b.get("Modalidad")).upper() or "MIXTA"
        if modalidad not in ("FLUJO", "MIXTA"):
            modalidad = "MIXTA"
        has_af = 1 if int(b.get("Derecho AF") or 0) == 1 else 0
        jornada_h = int(b.get("Jornada h") or 8)
        work_schedule = "ORDINARIA_48H" if jornada_h <= 8 else "ATIPICA_14X7"

        existing_w = db.fetch_one(
            "SELECT * FROM workers WHERE contractor_id = ? AND dni = ?",
            (cid, wcode),
        )
        new_w_fields = {
            "full_name": full_name,
            "hire_date": hire_date,
            "pension_system": pension_sys,
            "afp_commission_type": modalidad,
            "base_salary": money_str(sueldo),
            "has_family_allowance": has_af,
            "work_schedule": work_schedule,
        }
        if existing_w:
            w_id = existing_w["id"]
            diffs = _diff_fields(
                existing_w,
                new_w_fields,
                {
                    "full_name": "Nombre",
                    "hire_date": "Fecha ingreso",
                    "pension_system": "Pensión",
                    "afp_commission_type": "Modalidad AFP",
                    "base_salary": "Sueldo",
                    "has_family_allowance": "Derecho AF",
                    "work_schedule": "Jornada",
                },
            )
            if diffs:
                db.execute(
                    """UPDATE workers
                       SET full_name = ?, hire_date = ?, pension_system = ?, afp_commission_type = ?,
                           base_salary = ?, has_family_allowance = ?, work_schedule = ?, updated_at = ?
                       WHERE id = ?""",
                    (
                        full_name,
                        hire_date,
                        pension_sys,
                        modalidad,
                        money_str(sueldo),
                        has_af,
                        work_schedule,
                        now,
                        w_id,
                    ),
                )
                tracker.updated("workers", f"{emp}/{wcode}", diffs)
            else:
                tracker.unchanged("workers")
        else:
            w_id = new_id()
            db.execute(
                """INSERT INTO workers
                   (id, contractor_id, service_contract_id, dni, full_name, position, hire_date,
                    termination_date, termination_reason, labor_regime, pension_system, afp_commission_type,
                    base_salary, has_family_allowance, work_schedule, is_high_risk_sctr, is_remype_applicable,
                    t_registro_alta_date, t_registro_baja_date, destaque_start_date, status, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, 'Personal Operativo Auditado', ?, NULL, NULL, 'REGIMEN_GENERAL',
                           ?, ?, ?, ?, ?, 1, 0, ?, NULL, ?, 'ACTIVO', ?, ?)""",
                (
                    w_id,
                    cid,
                    sc_id,
                    wcode,
                    full_name,
                    hire_date,
                    pension_sys,
                    modalidad,
                    money_str(sueldo),
                    has_af,
                    work_schedule,
                    hire_date,
                    hire_date,
                    now,
                    now,
                ),
            )
            tracker.created("workers", f"{emp}/{wcode}", f"{full_name} (Sueldo S/ {sueldo:.2f}, {pension_sys})")

        worker_ids_by_code[wcode] = w_id
        worker_meta_by_code[wcode] = {
            "id": w_id,
            "code": wcode,
            "emp": emp,
            "full_name": full_name,
            "base_salary": sueldo,
            "pension_system": pension_sys,
            "modalidad": modalidad,
            "has_af": has_af,
        }
        worker_id_by_emp_name[(emp, full_name.lower())] = w_id
        if raw_wname:
            worker_id_by_emp_name[(emp, raw_wname.lower())] = w_id

    # 5. UPSERT SUPERVISION PERIODS
    period_map: dict[tuple[str, str], str] = {}
    affected_periods: set[tuple[str, str]] = set()

    # Determine which (emp, pcode) pairs actually have data in the workbook
    active_emp_periods: set[tuple[str, str]] = set()
    for r in bases_rows + doc_rows + control_rows + riesgo_rows:
        emp = _clean_str(r.get("Empresa"))
        pcode = _clean_str(r.get("Periodo"))
        if emp in contractor_ids and pcode:
            active_emp_periods.add((emp, pcode))

    for emp, pcode in sorted(active_emp_periods, key=lambda x: (x[1], x[0])):
        cid = contractor_ids[emp]
        sc_id = contract_ids[emp]
        ries = riesgo_map.get((pcode, emp)) or {}
        ctrl = control_map.get((pcode, emp)) or {}

        carga_dt = _to_iso_date(ries.get("Fecha de carga documentaria")) or f"{pcode}-12"
        deadline = f"{pcode}-15"
        submitted_at = f"{carga_dt}T10:00:00-05:00"

        saldo_per = _num_dec(ctrl.get("Saldo del periodo S/"))
        cump_doc = ctrl.get("Cumplimiento del mes actual")
        if ctrl:
            if saldo_per == Decimal("0.00") and cump_doc == 1:
                p_status = "APROBADO"
            elif saldo_per == Decimal("0.00"):
                p_status = "SUBSANACION"
            else:
                p_status = "OBSERVADO"
        else:
            p_status = "EN_REVISION"

        existing_p = db.fetch_one(
            "SELECT * FROM supervision_periods WHERE service_contract_id = ? AND period_code = ? AND supervision_type = 'MENSUAL'",
            (sc_id, pcode),
        )
        if existing_p:
            if existing_p["status"] in ("CERRADO", "APROBADO") and not perms["allow_closed_periods"]:
                tracker.skip_notice(
                    f"Periodo '{emp} ({pcode})' en estado {existing_p['status']} bloqueado para modificaciones del rol {actor_role}."
                )
                tracker.unchanged("supervision_periods")
                continue
            p_id = existing_p["id"]
            if perms["can_sync_audit_results"]:
                diffs = _diff_fields(
                    existing_p,
                    {"submitted_at": submitted_at, "status": p_status},
                    {"submitted_at": "Fecha carga", "status": "Estado periodo"},
                )
                if diffs:
                    db.execute(
                        "UPDATE supervision_periods SET submitted_at = ?, status = ?, updated_at = ? WHERE id = ?",
                        (submitted_at, p_status, now, p_id),
                    )
                    tracker.updated("supervision_periods", f"{emp} ({pcode})", diffs)
                    affected_periods.add((emp, pcode))
                else:
                    tracker.unchanged("supervision_periods")
            else:
                tracker.unchanged("supervision_periods")
        else:
            if not perms["can_create_periods"]:
                tracker.skip_notice(
                    f"Periodo nuevo '{emp} ({pcode})' omitido: solo SUPERADMIN o COORDINATOR pueden habilitar nuevos periodos."
                )
                continue
            p_id = new_id()
            slug = _slugify(emp)
            submitter = user_ids.get(f"admin@{slug}.pe", admin_id)
            db.execute(
                """INSERT INTO supervision_periods
                   (id, client_id, project_id, service_contract_id, contractor_id, period_code,
                    supervision_type, submission_deadline, submitted_at, submitted_by,
                    assigned_auditor_id, status, accreditation_status, accreditation_notes, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, 'MENSUAL', ?, ?, ?, ?, ?, 'EN_EVALUACION', ?, ?, ?)""",
                (
                    p_id,
                    client_id,
                    project_id,
                    sc_id,
                    cid,
                    pcode,
                    deadline,
                    submitted_at,
                    submitter,
                    auditor_id,
                    p_status,
                    _clean_str(ctrl.get("Descripción de incumplimientos")) or f"Periodo {pcode}",
                    now,
                    now,
                ),
            )
            initialize_period_requirements(
                db,
                p_id,
                contractor_rows_cache[emp],
                contract_rows_cache[emp],
                pcode,
                "MENSUAL",
                deadline,
                admin_id,
                has_ceased_workers=False,
            )
            tracker.created("supervision_periods", f"{emp} ({pcode})", f"Nuevo periodo {pcode} con 17 requisitos")
            affected_periods.add((emp, pcode))

        period_map[(emp, pcode)] = p_id

    # 6. UPSERT 17-REQUIREMENT STATUSES FROM 'Documentos' + PRESERVE DOCUMENT VERSIONS (SEYSES roles only!)
    if not perms["can_sync_documents"]:
        if doc_rows:
            tracker.skip_notice(
                f"Hoja 'Documentos' omitida: el rol {actor_role} no puede modificar ni auto-aprobar estados documentales (requiere revisión SEYSES)."
            )
    else:
        docs_by_key: dict[tuple[str, str, str], str] = {}
        for drow in doc_rows:
            emp = _clean_str(drow.get("Empresa"))
            req_label = _clean_str(drow.get("Requisito")).lower()
            estado = _clean_str(drow.get("Estado"))
            pcode = _clean_str(drow.get("Periodo"))
            req_code = EXCEL_DOC_REQ_MAP.get(req_label)
            if emp in contractor_ids and pcode and req_code:
                docs_by_key[(emp, pcode, req_code)] = estado

        for (emp, pcode), pid in period_map.items():
            cid = contractor_ids[emp]
            c_row = contractor_rows_cache[emp]
            slug = _slugify(emp)
            uploader = user_ids.get(f"admin@{slug}.pe", admin_id)
            prs = db.fetch_all("SELECT * FROM period_requirements WHERE period_id = ?", (pid,))
            emp_workers = [w for w in worker_meta_by_code.values() if w["emp"] == emp]
            ref_worker_code = emp_workers[0]["code"] if emp_workers else "N/A"
            ctrl = control_map.get((pcode, emp)) or {}
            monto_riesgo = _num_dec(ctrl.get("Monto total en riesgo del periodo actual"))

            for pr in prs:
                rc = pr["requirement_code"]
                excel_st = docs_by_key.get((emp, pcode, rc), "")
                if not excel_st:
                    continue
                excel_st_low = excel_st.lower()

                if excel_st_low in ("no aplica", "aún no exigible", "aun no exigible"):
                    target_app = 0
                    target_status = "NO_APLICABLE"
                    target_reason = f"Requisito marcado como '{excel_st}' en la hoja Documentos ({pcode})."
                elif excel_st_low in ("conforme", "observado", "pendiente", "vencido"):
                    target_app = 1
                    target_status = {
                        "conforme": "CONFORME",
                        "observado": "OBSERVADO",
                        "pendiente": "PENDIENTE",
                        "vencido": "VENCIDO",
                    }[excel_st_low]
                    target_reason = None
                else:
                    continue

                diffs = _diff_fields(
                    pr,
                    {"is_applicable": target_app, "doc_status": target_status},
                    {"is_applicable": "Aplicable", "doc_status": "Estado documental"},
                )
                has_doc = db.fetch_one(
                    "SELECT 1 FROM documents WHERE period_requirement_id = ? LIMIT 1",
                    (pr["id"],),
                )

                if diffs or (target_status in ("CONFORME", "OBSERVADO") and not has_doc):
                    if target_app == 0:
                        db.execute(
                            """UPDATE period_requirements
                               SET is_applicable = 0, non_applicable_reason = ?, non_applicable_by = ?,
                                   non_applicable_at = ?, expected_docs_count = 0, doc_status = 'NO_APLICABLE',
                                   last_updated_at = ?
                               WHERE id = ?""",
                            (target_reason, auditor_id, now, now, pr["id"]),
                        )
                    else:
                        db.execute(
                            """UPDATE period_requirements
                               SET is_applicable = 1, non_applicable_reason = NULL,
                                   expected_docs_count = CASE WHEN expected_docs_count = 0 THEN 1 ELSE expected_docs_count END,
                                   reviewer_notes = ?, last_updated_at = ?
                               WHERE id = ?""",
                            (f"Estado en hoja Documentos ({pcode}): {excel_st}", now, pr["id"]),
                        )
                        if target_status in ("CONFORME", "OBSERVADO") and not has_doc:
                            sample_body = (
                                f"SEYSES AUDITORIA EXCEL | RUC: {c_row['ruc']} | EMPRESA: {emp} | "
                                f"PERIODO: {pcode} | REQUISITO: {rc} | ESTADO EXCEL: {excel_st} | "
                                f"MONTO EN RIESGO PERIODO: S/ {monto_riesgo:,.2f} | REF TRABAJADOR: {ref_worker_code}\n"
                            ).encode("utf-8")
                            save_versioned_document(
                                db,
                                pr["id"],
                                pid,
                                cid,
                                rc,
                                f"{rc}_{pcode}_{c_row['ruc']}.txt",
                                sample_body,
                                "text/plain",
                                uploader,
                                component_code="R1" if rc == "REQ-07" else None,
                                uploader_comment=f"Respaldo documental sincronizado desde {src_path.name} ({excel_st})",
                                doc_issue_date=f"{pcode}-01",
                                doc_expiry_date=_period_end_date(pcode),
                            )
                        db.execute(
                            "UPDATE period_requirements SET doc_status = ?, last_updated_at = ? WHERE id = ?",
                            (target_status, now, pr["id"]),
                        )
                    if diffs:
                        tracker.updated("period_requirements", f"{emp} {pcode} {rc}", diffs)
                        affected_periods.add((emp, pcode))
                    else:
                        tracker.unchanged("period_requirements")
                else:
                    tracker.unchanged("period_requirements")

    # 7. UPSERT PAYROLL RECORDS
    for b in bases_rows:
        wcode = _clean_str(b.get("ID"))
        emp = _clean_str(b.get("Empresa"))
        pcode = _clean_str(b.get("Periodo"))
        if (emp, pcode) not in period_map or wcode not in worker_ids_by_code:
            continue

        pid = period_map[(emp, pcode)]
        wid = worker_ids_by_code[wcode]
        asist = asist_map.get((pcode, wcode), {})
        decl = decl_map.get((pcode, wcode), {})
        _ = quinta_map.get((pcode, wcode), {}), benef_map.get((pcode, wcode), {})

        tareo_days = int(asist.get("Días sueldo computables") or 30)
        tareo_absent = int(asist.get("Faltas") or 0)
        tareo_sub_days = sum(
            int(asist.get(k) or 0)
            for k in ("Sub. acc. laboral", "Sub. acc. común", "Sub. enfermedad", "Sub. maternidad")
        )
        h25 = _num_dec(asist.get("HE25 h"))
        h35 = _num_dec(asist.get("HE35 h"))
        h100 = _num_dec(asist.get("HE100 descanso h")) + _num_dec(asist.get("Feriado h"))

        boleta_base = _num_dec(decl.get("Sueldo"))
        boleta_af = _num_dec(decl.get("Asignación familiar"))
        boleta_he25 = _num_dec(decl.get("HE 25%"))
        boleta_he35 = _num_dec(decl.get("HE 35%"))
        boleta_hol = _num_dec(decl.get("HE 100%")) + _num_dec(decl.get("Feriado"))
        boleta_bonos = _num_dec(decl.get("Bono regular")) + _num_dec(decl.get("Bono extraordinario"))
        boleta_vac = _num_dec(decl.get("Vacaciones"))
        boleta_sub = (
            _num_dec(decl.get("Sub. acc. laboral"))
            + _num_dec(decl.get("Sub. acc. común"))
            + _num_dec(decl.get("Sub. enfermedad"))
            + _num_dec(decl.get("Sub. maternidad"))
        )
        boleta_other_inc = (
            _num_dec(decl.get("Descanso médico"))
            + _num_dec(decl.get("Lic. paternidad"))
            + _num_dec(decl.get("Lic. grave"))
            + _num_dec(decl.get("Lic. fallecimiento"))
            + _num_dec(decl.get("Movilidad"))
        )
        boleta_total_inc = (
            boleta_base + boleta_af + boleta_he25 + boleta_he35 + boleta_hol
            + boleta_bonos + boleta_vac + boleta_sub + boleta_other_inc
        )
        boleta_afp = (
            _num_dec(decl.get("AFP fondo"))
            + _num_dec(decl.get("AFP seguro"))
            + _num_dec(decl.get("AFP comisión"))
        )
        boleta_onp = _num_dec(decl.get("ONP"))
        boleta_quinta = _num_dec(decl.get("Quinta categoría"))
        boleta_other_ded = _num_dec(decl.get("Tardanzas")) + _num_dec(decl.get("Otros descuentos"))
        deposito = _num_dec(decl.get("Depósito bancario"))
        boleta_paid_acc = 1 if deposito > Decimal("0.00") else 0
        essalud_decl = _num_dec(decl.get("EsSalud"))
        sctr_ok = 1 if (_num_dec(decl.get("SCTR salud")) > 0 or _num_dec(decl.get("SCTR pensión")) > 0) else 0
        vl_ok = 1 if _num_dec(decl.get("Vida Ley")) > 0 else 0

        new_pr_fields = {
            "tareo_days_worked": tareo_days,
            "tareo_days_absent": tareo_absent,
            "tareo_days_subsidized": tareo_sub_days,
            "tareo_overtime_25_hours": money_str(h25),
            "tareo_overtime_35_hours": money_str(h35),
            "tareo_holiday_hours": money_str(h100),
            "boleta_days_paid": tareo_days,
            "boleta_base_salary": money_str(boleta_base),
            "boleta_family_allowance": money_str(boleta_af),
            "boleta_overtime_25": money_str(boleta_he25),
            "boleta_overtime_35": money_str(boleta_he35),
            "boleta_holiday_pay": money_str(boleta_hol),
            "boleta_bonuses": money_str(boleta_bonos),
            "boleta_vacation_pay": money_str(boleta_vac),
            "boleta_subsidy": money_str(boleta_sub),
            "boleta_other_income": money_str(boleta_other_inc),
            "boleta_total_income": money_str(boleta_total_inc),
            "boleta_afp_deduction": money_str(boleta_afp),
            "boleta_onp_deduction": money_str(boleta_onp),
            "boleta_fifth_cat_tax": money_str(boleta_quinta),
            "boleta_other_deductions": money_str(boleta_other_ded),
            "boleta_net_pay": money_str(deposito),
            "boleta_payment_accredited": boleta_paid_acc,
            "boleta_paid_amount": money_str(deposito) if boleta_paid_acc else None,
            "plame_declared_income": money_str(boleta_total_inc),
            "plame_days_worked": tareo_days,
            "afp_declared_amount": money_str(boleta_afp),
            "afp_paid_amount": money_str(boleta_afp) if boleta_afp > 0 else "0.00",
            "onp_declared_amount": money_str(boleta_onp),
            "onp_paid_amount": money_str(boleta_onp) if boleta_onp > 0 else "0.00",
            "essalud_declared_amount": money_str(essalud_decl),
            "essalud_paid_amount": money_str(essalud_decl) if essalud_decl > 0 else "0.00",
            "has_sctr_coverage": sctr_ok,
            "has_vida_ley_coverage": vl_ok,
        }

        existing_pr = db.fetch_one(
            "SELECT * FROM payroll_records WHERE period_id = ? AND worker_id = ?",
            (pid, wid),
        )
        if existing_pr:
            diffs = _diff_fields(
                existing_pr,
                new_pr_fields,
                {
                    "tareo_days_worked": "Días tareo",
                    "boleta_base_salary": "Sueldo boleta",
                    "boleta_overtime_25": "HE 25%",
                    "boleta_total_income": "Total ingresos",
                    "boleta_afp_deduction": "AFP",
                    "boleta_onp_deduction": "ONP",
                    "essalud_declared_amount": "EsSalud",
                    "boleta_net_pay": "Neto banco",
                },
            )
            if diffs:
                set_clause = ", ".join(f"{k} = ?" for k in new_pr_fields)
                db.execute(
                    f"UPDATE payroll_records SET {set_clause}, updated_at = ? WHERE id = ?",
                    (*new_pr_fields.values(), now, existing_pr["id"]),
                )
                tracker.updated("payroll_records", f"{emp}/{wcode} ({pcode})", diffs[:5])
                affected_periods.add((emp, pcode))
            else:
                tracker.unchanged("payroll_records")
        else:
            cols = list(new_pr_fields.keys())
            placeholders = ", ".join("?" for _ in cols)
            db.execute(
                f"""INSERT INTO payroll_records
                    (id, period_id, worker_id, tareo_night_hours, boleta_night_bonus, boleta_commissions,
                     boleta_conafovicer, is_omitted_in_plame, is_omitted_in_afp, has_contract_and_alta,
                     has_destaque_match, {', '.join(cols)}, created_at, updated_at)
                    VALUES (?, ?, ?, '0.00', '0.00', '0.00', '0.00', 0, 0, 1, 1, {placeholders}, ?, ?)""",
                (new_id(), pid, wid, *new_pr_fields.values(), now, now),
            )
            tracker.created("payroll_records", f"{emp}/{wcode} ({pcode})", f"Nómina bruto S/ {boleta_total_inc:.2f}, neto S/ {deposito:.2f}")
            affected_periods.add((emp, pcode))

    # 8-11. AUDIT RESULTS (Workpapers, Liquidations, Findings, Remediations, Cross-Checks, Evaluations, Accreditation)
    # Strictly reserved for SEYSES audit roles (SUPERADMIN, COORDINATOR, AUDITOR) — contractors can NEVER self-audit or self-close findings!
    findings_by_period_req: dict[tuple[str, str], list[str]] = {}
    if not perms["can_sync_audit_results"]:
        if obs_rows or gest_rows or liq_rows:
            tracker.skip_notice(
                f"Hojas de auditoría ('Recalculo', 'Observaciones', 'Liquidaciones', 'Gestion') omitidas: el rol {actor_role} no puede modificar hallazgos, contingencias ni resultados de auditoría SEYSES."
            )
        obs_rows_eff: list[dict[str, Any]] = []
        liq_rows_eff: list[dict[str, Any]] = []
        gest_rows_eff: list[dict[str, Any]] = []
    else:
        obs_rows_eff = obs_rows
        liq_rows_eff = liq_rows
        gest_rows_eff = gest_rows

    # 8. UPSERT PAYROLL WORKPAPERS (from Observaciones + Recalculo + Gestion)
    for o in obs_rows_eff:
        oid = _clean_str(o.get("ID hallazgo"))
        emp = _clean_str(o.get("Empresa"))
        pcode = _clean_str(o.get("Periodo"))
        concepto = _clean_str(o.get("Concepto"))
        grupo = _clean_str(o.get("Grupo"))
        estado_obs = _clean_str(o.get("Estado")).upper()
        if not oid or (emp, pcode) not in period_map:
            continue

        parts = oid.split("-")
        wcode = parts[2] if len(parts) >= 4 else ""
        wid = worker_ids_by_code.get(wcode)
        if not wid:
            wname = _clean_str(o.get("Trabajador")).lower()
            wid = worker_id_by_emp_name.get((emp, wname))
        if not wid:
            continue

        decl_amt = _num_dec(o.get("Declarado"))
        esp_amt = _num_dec(o.get("Esperado"))
        diff_amt = _num_dec(o.get("Diferencia"))
        pot_amt = _num_dec(o.get("Potencial a regularizar"))
        inv_amt = _num_dec(o.get("Diferencia inversa"))
        if decl_amt == 0 and esp_amt == 0 and estado_obs == "CONFORME":
            continue

        pid = period_map[(emp, pcode)]
        cid = contractor_ids[emp]
        req_code, _, _ = CONCEPT_META_MAP.get(concepto.lower(), ("REQ-01", "VAL-01-01", "Legislación Laboral Perú"))
        recalc_r = recalc_map.get((pcode, wcode), {})
        asist_r = asist_map.get((pcode, wcode), {})
        gest_r = gest_by_id.get(oid)

        c_low = concepto.lower()
        if c_low.startswith("afp"):
            calc_base = _num_dec(recalc_r.get("Base AFP"))
            rate_str = "10.00%" if "fondo" in c_low else ("1.37%" if "seguro" in c_low else "Flujo/Mixta")
            qty_str = "1 mes"
        elif c_low == "onp":
            calc_base = _num_dec(recalc_r.get("Base ONP"))
            rate_str = "13.00%"
            qty_str = "1 mes"
        elif c_low == "essalud":
            calc_base = _num_dec(recalc_r.get("Base EsSalud"))
            rate_str = "9.00%"
            qty_str = "1 mes"
        elif c_low == "he 25%":
            calc_base = _num_dec(recalc_r.get("Sueldo")) + _num_dec(recalc_r.get("Asignación familiar"))
            rate_str = "1.25x hora"
            qty_str = f"{_num_dec(asist_r.get('HE25 h')):.2f} h"
        elif c_low == "he 35%":
            calc_base = _num_dec(recalc_r.get("Sueldo")) + _num_dec(recalc_r.get("Asignación familiar"))
            rate_str = "1.35x hora"
            qty_str = f"{_num_dec(asist_r.get('HE35 h')):.2f} h"
        elif c_low == "he 100%":
            calc_base = _num_dec(recalc_r.get("Sueldo")) + _num_dec(recalc_r.get("Asignación familiar"))
            rate_str = "2.00x hora"
            qty_str = f"{_num_dec(asist_r.get('HE100 descanso h')):.2f} h"
        elif c_low == "sueldo":
            calc_base = worker_meta_by_code[wcode]["base_salary"]
            rate_str = "1/30 diario"
            qty_str = f"{int(asist_r.get('Días sueldo computables') or 30)} días"
        else:
            calc_base = _num_dec(recalc_r.get("Bruto"))
            rate_str = grupo
            qty_str = "1 mes"

        wp_cat = "PAGO_EXCESO" if inv_amt > 0 else ("PREVISIONAL" if grupo.lower() in ("descuento", "aporte") else "FAVOR_TRABAJADOR")
        wp_result = "NO_CONFORME" if estado_obs != "CONFORME" else "CONFORME"
        wp_crit = _map_criticality(_clean_str(gest_r.get("Riesgo"))) if gest_r else "BAJO"
        wp_obs = (
            f"Observación detectada en {concepto}: Declarado S/ {decl_amt:.2f} vs Recalculado S/ {esp_amt:.2f} (Dif. S/ {diff_amt:.2f})."
            if gest_r
            else f"Conforme según auditoría de nómina ({pcode})."
        )
        concept_code = re.sub(r"[^A-Z0-9]+", "_", concepto.upper()).strip("_")[:24]
        aud_conf = 1 if gest_r and _num_dec(gest_r.get("Confirmado")) > 0 else 0

        new_wp_fields = {
            "category": wp_cat,
            "calculation_base": money_str(calc_base),
            "quantity": qty_str,
            "rate": rate_str,
            "declared_amount": money_str(decl_amt),
            "recalculated_amount": money_str(esp_amt),
            "paid_accredited_amount": money_str(decl_amt),
            "calc_difference": money_str(diff_amt),
            "pay_difference": money_str(esp_amt - decl_amt),
            "result": wp_result,
            "criticality": wp_crit,
            "observation": wp_obs,
            "auditor_confirmed": aud_conf,
        }

        existing_wp = db.fetch_one(
            "SELECT * FROM payroll_workpapers WHERE period_id = ? AND worker_id = ? AND concept_code = ?",
            (pid, wid, concept_code),
        )
        if existing_wp:
            diffs = _diff_fields(
                existing_wp,
                new_wp_fields,
                {
                    "declared_amount": "Declarado",
                    "recalculated_amount": "Recalculado",
                    "calc_difference": "Diferencia",
                    "result": "Resultado",
                    "criticality": "Criticidad",
                },
            )
            if diffs:
                set_clause = ", ".join(f"{k} = ?" for k in new_wp_fields)
                db.execute(
                    f"UPDATE payroll_workpapers SET {set_clause} WHERE id = ?",
                    (*new_wp_fields.values(), existing_wp["id"]),
                )
                tracker.updated("payroll_workpapers", oid, diffs[:4])
                affected_periods.add((emp, pcode))
            else:
                tracker.unchanged("payroll_workpapers")
        else:
            db.execute(
                """INSERT INTO payroll_workpapers
                   (id, period_id, contractor_id, project_id, worker_id, concept_code, concept_name,
                    category, requirement_code, calculation_base, quantity, rate, declared_amount,
                    recalculated_amount, paid_accredited_amount, calc_difference, pay_difference,
                    payment_accreditation_status, evidence_ref, result, criticality, observation,
                    auditor_confirmed, confirmed_by, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ACREDITADO', ?, ?, ?, ?, ?, ?, ?)""",
                (
                    new_id(),
                    pid,
                    cid,
                    project_id,
                    wid,
                    concept_code,
                    concepto,
                    wp_cat,
                    req_code,
                    money_str(calc_base),
                    qty_str,
                    rate_str,
                    money_str(decl_amt),
                    money_str(esp_amt),
                    money_str(decl_amt),
                    money_str(diff_amt),
                    money_str(esp_amt - decl_amt),
                    f"Excel {src_path.name} ({oid})",
                    wp_result,
                    wp_crit,
                    wp_obs,
                    aud_conf,
                    auditor_id,
                    now,
                ),
            )
            tracker.created("payroll_workpapers", oid, f"{concepto}: Decl S/ {decl_amt:.2f} vs Recalc S/ {esp_amt:.2f}")
            affected_periods.add((emp, pcode))

    # 9. UPSERT LIQUIDATIONS (if any cessation rows exist in 'Liquidaciones')
    for lrow in liq_rows_eff:
        wcode = _clean_str(lrow.get("ID"))
        emp = _clean_str(lrow.get("Empresa"))
        cese_dt = _to_iso_date(lrow.get("Cese"))
        if not wcode or not emp or not cese_dt or wcode not in worker_ids_by_code:
            continue
        pcode = cese_dt[:7]
        pid = period_map.get((emp, pcode))
        if not pid:
            continue
        wid = worker_ids_by_code[wcode]
        total_esp = _num_dec(lrow.get("Total esperado"))
        pagado = _num_dec(lrow.get("Pagado"))
        diff = _num_dec(lrow.get("Diferencia")) if lrow.get("Diferencia") is not None else (total_esp - pagado)
        liq_status = "OBSERVADO" if abs(diff) > Decimal("0.01") else "CONFORME"

        new_liq = {
            "termination_date": cese_dt,
            "computable_remuneration": money_str(_num_dec(lrow.get("Base CTS"))),
            "cts_trunca_recalc": money_str(_num_dec(lrow.get("CTS esperada"))),
            "grati_trunca_recalc": money_str(_num_dec(lrow.get("Grat esperada"))),
            "bonif_extra_recalc": money_str(_num_dec(lrow.get("Bonif"))),
            "vac_truncas_recalc": money_str(_num_dec(lrow.get("Vac esperada"))),
            "net_declared": money_str(pagado),
            "net_recalc": money_str(total_esp),
            "economic_difference": money_str(diff),
            "payment_accredited": 1 if pagado > 0 else 0,
            "status": liq_status,
        }
        existing_liq = db.fetch_one(
            "SELECT * FROM liquidation_audits WHERE period_id = ? AND worker_id = ?",
            (pid, wid),
        )
        if existing_liq:
            diffs = _diff_fields(
                existing_liq,
                new_liq,
                {"net_declared": "Pagado", "net_recalc": "Total esperado", "economic_difference": "Diferencia", "status": "Estado"},
            )
            if diffs:
                set_clause = ", ".join(f"{k} = ?" for k in new_liq)
                db.execute(
                    f"UPDATE liquidation_audits SET {set_clause}, updated_at = ? WHERE id = ?",
                    (*new_liq.values(), now, existing_liq["id"]),
                )
                tracker.updated("liquidations", f"{emp}/{wcode} ({pcode})", diffs)
                affected_periods.add((emp, pcode))
            else:
                tracker.unchanged("liquidations")
        else:
            db.execute(
                """INSERT INTO liquidation_audits
                   (id, period_id, worker_id, hire_date, termination_date, termination_reason,
                    service_years, service_months, service_days, labor_regime, computable_remuneration,
                    pending_remuneration_declared, pending_remuneration_recalc,
                    cts_trunca_declared, cts_trunca_recalc, grati_trunca_declared, grati_trunca_recalc,
                    bonif_extra_declared, bonif_extra_recalc, vac_truncas_declared, vac_truncas_recalc,
                    vac_pendientes_declared, vac_pendientes_recalc, indem_vacacional_declared, indem_vacacional_recalc,
                    deductions_declared, net_declared, net_recalc, economic_difference, payment_accredited,
                    baja_t_registro_date, baja_date_mismatch, status, auditor_notes, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, 'Cese auditado (Excel)', 0, ?, ?, 'REGIMEN_GENERAL', ?,
                           '0.00', '0.00', '0.00', ?, '0.00', ?, '0.00', ?, '0.00', ?, '0.00', '0.00', '0.00', '0.00',
                           '0.00', ?, ?, ?, ?, ?, 0, ?, 'Cargado desde hoja Liquidaciones.', ?, ?)""",
                (
                    new_id(),
                    pid,
                    wid,
                    _to_iso_date(lrow.get("Ingreso")) or "2025-01-01",
                    cese_dt,
                    int(lrow.get("Meses CTS") or 0),
                    int(lrow.get("Días CTS") or 0),
                    new_liq["computable_remuneration"],
                    new_liq["cts_trunca_recalc"],
                    new_liq["grati_trunca_recalc"],
                    new_liq["bonif_extra_recalc"],
                    new_liq["vac_truncas_recalc"],
                    new_liq["net_declared"],
                    new_liq["net_recalc"],
                    new_liq["economic_difference"],
                    new_liq["payment_accredited"],
                    cese_dt,
                    liq_status,
                    now,
                    now,
                ),
            )
            db.execute(
                "UPDATE workers SET status = 'CESADO', termination_date = ?, updated_at = ? WHERE id = ?",
                (cese_dt, now, wid),
            )
            tracker.created("liquidations", f"{emp}/{wcode} ({pcode})", f"Liquidación esperado S/ {total_esp:.2f}, dif. S/ {diff:.2f}")
            affected_periods.add((emp, pcode))

    # 10. UPSERT FINDINGS & REMEDIATIONS (from Gestion + Observaciones + Registro gestión)
    gest_sorted = sorted(
        [g for g in gest_rows_eff if _clean_str(g.get("ID hallazgo"))],
        key=lambda x: (_clean_str(x.get("Periodo")), _clean_str(x.get("ID hallazgo"))),
    )
    prior_finding_by_key: dict[tuple[str, str, str], str] = {}

    for g in gest_sorted:
        hid = _clean_str(g.get("ID hallazgo"))
        emp = _clean_str(g.get("Empresa"))
        pcode = _clean_str(g.get("Periodo"))
        concepto = _clean_str(g.get("Concepto"))
        if (emp, pcode) not in period_map:
            continue

        o = obs_by_id.get(hid, {})
        rg = reg_gest_map.get(hid, {})
        parts = hid.split("-")
        wcode = parts[2] if len(parts) >= 4 else ""
        wid = worker_ids_by_code.get(wcode)
        if not wid:
            wname = _clean_str(g.get("Trabajador")).lower()
            wid = worker_id_by_emp_name.get((emp, wname))

        cid = contractor_ids[emp]
        pid = period_map[(emp, pcode)]
        req_code, crit_code, legal_basis = CONCEPT_META_MAP.get(
            concepto.lower(), ("REQ-01", "VAL-01-01", "Legislación Laboral Peruana")
        )
        grupo = _clean_str(o.get("Grupo")) or _clean_str(g.get("Tipo de riesgo"))
        tipo_riesgo = _clean_str(g.get("Tipo de riesgo"))
        estado_tec = _clean_str(g.get("Estado técnico"))
        riesgo_excel = _clean_str(g.get("Riesgo"))
        riesgo_vig = _clean_str(g.get("Riesgo vigente"))
        sustento = _clean_str(g.get("Sustento")) or _clean_str(rg.get("Sustento"))

        decl_amt = _num_dec(o.get("Declarado"))
        esp_amt = _num_dec(o.get("Esperado"))
        diff_amt = _num_dec(o.get("Diferencia")) if o.get("Diferencia") is not None else (esp_amt - decl_amt)
        pot_amt = _num_dec(g.get("Potencial detectado"))
        conf_amt = _num_dec(g.get("Confirmado"))
        reg_amt = _num_dec(g.get("Regularizado"))
        inv_amt = _num_dec(g.get("Diferencia inversa"))
        pend_amt = max(Decimal("0.00"), conf_amt - reg_amt)

        ftype = _map_finding_type(concepto, grupo, tipo_riesgo)
        raw_p = g.get("Probabilidad")
        raw_i = g.get("Impacto")
        if raw_p is not None and raw_i is not None:
            risk_eval = evaluate_risk(raw_p, raw_i)
        else:
            def_p, def_i = default_pi_for_criticality(_map_criticality(riesgo_excel))
            risk_eval = evaluate_risk(def_p, def_i)
        prob_val = risk_eval["probability"]
        imp_val = risk_eval["impact"]
        score_val = risk_eval["risk_score"]
        criticality = risk_eval["criticality"]
        sup_action = risk_eval["supervision_action"]
        status = _map_finding_status(estado_tec, riesgo_vig, conf_amt, reg_amt)
        demo_tag = _map_demo_tag(tipo_riesgo, estado_tec)

        rec_key = (emp, wcode, concepto.lower())
        prev_fid = prior_finding_by_key.get(rec_key)
        is_recidivist = 1 if prev_fid else 0

        ctrl = control_map.get((pcode, emp)) or {}
        rev_dt = _to_iso_date(ctrl.get("Fecha de revisión")) or f"{pcode}-13"
        due_dt = _period_end_date(pcode)
        closed_at = f"{rev_dt}T17:00:00-05:00" if status == "CERRADO" else None

        clean_sust = _clean_excel_sustento(sustento)
        desc_parts = [
            f"{concepto} ({grupo}): Declarado S/ {decl_amt:,.2f} vs Recalculado S/ {esp_amt:,.2f} (Diferencia S/ {abs(diff_amt):,.2f}).",
        ]
        if inv_amt > 0 and conf_amt == 0:
            desc_parts.append(f"Diferencia inversa de S/ {inv_amt:,.2f} sujeta a verificación (sin saldo exigible al trabajador).")
        elif reg_amt > 0 and pend_amt > 0:
            desc_parts.append(f"Regularizado parcialmente S/ {reg_amt:,.2f}; saldo pendiente S/ {pend_amt:,.2f}.")
        elif reg_amt > 0 and pend_amt == 0:
            desc_parts.append(f"Subsanado y acreditado íntegramente por S/ {reg_amt:,.2f}.")
        if clean_sust:
            desc_parts.append(clean_sust)
        description = " ".join(desc_parts)

        new_f_fields = {
            "declared_amount": money_str(decl_amt),
            "recalculated_amount": money_str(esp_amt),
            "paid_accredited_amount": money_str(decl_amt),
            "difference_amount": money_str(diff_amt),
            "contingency_potential": money_str(pot_amt),
            "contingency_confirmed": money_str(conf_amt),
            "regularized_amount": money_str(reg_amt),
            "contingency_pending": money_str(pend_amt),
            "probability": prob_val,
            "impact": imp_val,
            "risk_score": score_val,
            "supervision_action": sup_action,
            "criticality": criticality,
            "status": status,
            "demo_tag": demo_tag,
            "description": description,
            "is_recidivist": is_recidivist,
            "closed_at": closed_at,
        }

        existing_f = db.fetch_one("SELECT * FROM findings WHERE code = ?", (hid,))
        if existing_f:
            fid = existing_f["id"]
            diffs = _diff_fields(
                existing_f,
                {k: v for k, v in new_f_fields.items() if k not in ("description", "closed_at", "supervision_action")},
                {
                    "declared_amount": "Declarado",
                    "recalculated_amount": "Recalculado",
                    "contingency_confirmed": "Confirmado",
                    "regularized_amount": "Regularizado",
                    "contingency_pending": "Pendiente",
                    "probability": "Probabilidad (P)",
                    "impact": "Impacto (I)",
                    "risk_score": "Puntaje (P×I)",
                    "criticality": "Criticidad",
                    "status": "Estado",
                },
            )
            if not diffs and existing_f["description"] != description:
                diffs.append("Descripción/sustento actualizado")
            if diffs:
                set_clause = ", ".join(f"{k} = ?" for k in new_f_fields)
                db.execute(
                    f"UPDATE findings SET {set_clause}, updated_at = ? WHERE id = ?",
                    (*new_f_fields.values(), now, fid),
                )
                tracker.updated("findings", hid, diffs[:5])
                affected_periods.add((emp, pcode))
            else:
                tracker.unchanged("findings")
        else:
            fid = new_id()
            db.execute(
                """INSERT INTO findings
                   (id, code, obligation_uid, client_id, project_id, contractor_id, period_id,
                    requirement_code, criterion_code, worker_id, finding_type, labor_concept, description,
                    legal_basis, evidence_ref, declared_amount, recalculated_amount, paid_accredited_amount,
                    difference_amount, contingency_potential, contingency_confirmed, regularized_amount,
                    contingency_pending, probability, impact, risk_score, supervision_action,
                    criticality, is_recidivist, previous_finding_id, responsible_id,
                    detected_at, notified_at, remediation_due_date, status, contractor_response, closed_at,
                    demo_tag, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    fid,
                    hid,
                    hid,
                    client_id,
                    project_id,
                    cid,
                    pid,
                    req_code,
                    crit_code,
                    wid,
                    ftype,
                    concepto,
                    description,
                    legal_basis,
                    f"Excel Gestion/Observaciones ({hid})",
                    money_str(decl_amt),
                    money_str(esp_amt),
                    money_str(decl_amt),
                    money_str(diff_amt),
                    money_str(pot_amt),
                    money_str(conf_amt),
                    money_str(reg_amt),
                    money_str(pend_amt),
                    prob_val,
                    imp_val,
                    score_val,
                    sup_action,
                    criticality,
                    is_recidivist,
                    prev_fid,
                    auditor_id,
                    f"{rev_dt}T09:00:00-05:00",
                    f"{rev_dt}T10:00:00-05:00",
                    due_dt,
                    status,
                    "Regularización acreditada en hoja Gestión del libro Excel." if status == "CERRADO" else None,
                    closed_at,
                    demo_tag,
                    now,
                    now,
                ),
            )
            tracker.created("findings", hid, f"{emp} / {concepto} ({status}, conf. S/ {conf_amt:.2f}, pend. S/ {pend_amt:.2f})")
            affected_periods.add((emp, pcode))

        prior_finding_by_key[rec_key] = fid
        findings_by_period_req.setdefault((pid, req_code), []).append(status)

        # Upsert remediation record if Regularizado > 0
        if reg_amt > Decimal("0.00"):
            existing_rem = db.fetch_one(
                "SELECT * FROM remediations WHERE finding_id = ? AND contractor_comment LIKE 'Regularización registrada en Excel%'",
                (fid,),
            )
            if existing_rem:
                if existing_rem["approved_regularized_amount"] != money_str(reg_amt):
                    db.execute(
                        """UPDATE remediations
                           SET claimed_regularized_amount = ?, approved_regularized_amount = ?,
                               reviewer_comment = ?, reviewed_at = ?
                           WHERE id = ?""",
                        (money_str(reg_amt), money_str(reg_amt), sustento or "Actualizado desde Excel.", now, existing_rem["id"]),
                    )
                    tracker.updated("remediations", hid, [f"Regularizado: {existing_rem['approved_regularized_amount']} → {money_str(reg_amt)}"])
                    affected_periods.add((emp, pcode))
                else:
                    tracker.unchanged("remediations")
            else:
                slug = _slugify(emp)
                sub_uid = user_ids.get(f"admin@{slug}.pe", admin_id)
                db.execute(
                    """INSERT INTO remediations
                       (id, finding_id, contractor_id, submitted_by, submitted_at, contractor_comment,
                        claimed_regularized_amount, review_status, approved_regularized_amount,
                        reviewer_id, reviewer_comment, reviewed_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, 'APROBADA', ?, ?, ?, ?)""",
                    (
                        new_id(),
                        fid,
                        cid,
                        sub_uid,
                        f"{rev_dt}T15:00:00-05:00",
                        f"Regularización registrada en Excel para {hid} ({concepto}) por S/ {reg_amt:.2f}.",
                        money_str(reg_amt),
                        money_str(reg_amt),
                        auditor_id,
                        sustento or "Regularización validada según hoja Gestión.",
                        f"{rev_dt}T17:00:00-05:00",
                    ),
                )
                tracker.created("remediations", hid, f"Regularización acreditada S/ {reg_amt:.2f}")
                affected_periods.add((emp, pcode))

    # Build per-(emp, pcode, econ_code) summary from Observaciones for the 30 economic payroll concepts
    econ_obs_stats: dict[tuple[str, str, str], dict[str, Any]] = {}
    for o in obs_rows_eff:
        emp_o = _clean_str(o.get("Empresa"))
        pcode_o = _clean_str(o.get("Periodo"))
        conc_o = _clean_str(o.get("Concepto")).lower()
        ec_meta = ECONOMIC_CONCEPT_BY_NAME.get(conc_o)
        if not ec_meta or not emp_o or not pcode_o:
            continue
        est_o = _clean_str(o.get("Estado")).upper()
        decl_o = _num_dec(o.get("Declarado"))
        esp_o = _num_dec(o.get("Esperado"))
        diff_o = _num_dec(o.get("Diferencia"))
        pot_o = _num_dec(o.get("Potencial a regularizar"))
        inv_o = _num_dec(o.get("Diferencia inversa"))
        k = (emp_o, pcode_o, ec_meta["code"])
        st = econ_obs_stats.setdefault(
            k, {"active": 0, "non_conform": 0, "diff_sum": Decimal("0.00")}
        )
        if abs(decl_o) > Decimal("0.00") or abs(esp_o) > Decimal("0.00") or abs(diff_o) > Decimal("0.00") or est_o != "CONFORME":
            st["active"] += 1
            if est_o != "CONFORME":
                st["non_conform"] += 1
                st["diff_sum"] += pot_o if pot_o > Decimal("0.00") else (inv_o if inv_o > Decimal("0.00") else abs(diff_o))

    # 11. REFRESH CROSS-CHECKS, VALIDATION EVALUATIONS & ACCREDITATION ON AFFECTED PERIODS (SEYSES audit roles only)
    periods_to_refresh = (
        (affected_periods if not is_initial_seed else set(period_map.keys()))
        if perms["can_sync_audit_results"]
        else set()
    )
    criteria = db.fetch_all("SELECT * FROM validation_criteria WHERE active = 1") if periods_to_refresh else []

    for emp, pcode in sorted(periods_to_refresh):
        pid = period_map.get((emp, pcode))
        if not pid:
            continue
        run_period_cross_checks(db, pid, auditor_id)

        pr_map = {r["requirement_code"]: r for r in db.fetch_all("SELECT * FROM period_requirements WHERE period_id = ?", (pid,))}
        # Refresh validation_evaluations for this period (both 30 ECON-* payroll concepts + VAL-* controls)
        with db.session() as conn:
            conn.execute("DELETE FROM validation_evaluations WHERE period_id = ?", (pid,))
            for cr in criteria:
                rc = cr["requirement_code"]
                pr = pr_map[rc]
                ccode = cr["criterion_code"]
                econ_diff_str = "0.00"
                if ccode in ECONOMIC_CONCEPT_BY_CODE:
                    ec_meta = ECONOMIC_CONCEPT_BY_CODE[ccode]
                    st = econ_obs_stats.get((emp, pcode, ccode))
                    if not st or st["active"] == 0:
                        res = "NO_APLICABLE"
                        obs_txt = f"Sin movimiento económico en {ec_meta['name']} ({emp} – {pcode})."
                    elif st["non_conform"] > 0:
                        res = "NO_CONFORME"
                        econ_diff_str = money_str(st["diff_sum"])
                        obs_txt = f"{st['non_conform']}/{st['active']} trabajador(es) con observación en {ec_meta['name']} (Dif. S/ {econ_diff_str})."
                    else:
                        res = "CONFORME"
                        obs_txt = f"{st['active']} trabajador(es) evaluados conformes en {ec_meta['name']} ({emp} – {pcode})."
                else:
                    open_on_req = any(st != "CERRADO" for st in findings_by_period_req.get((pid, rc), []))
                    if not pr["is_applicable"]:
                        res = "NO_APLICABLE"
                    elif pr["doc_status"] in ("OBSERVADO", "VENCIDO") or open_on_req:
                        res = "NO_CONFORME"
                    elif pr["doc_status"] == "PENDIENTE":
                        res = "INFORMACION_INSUFICIENTE"
                    else:
                        res = "CONFORME"
                    obs_txt = f"Evaluación técnica {cr['evaluated_concept']} ({emp} – {pcode}, fuente Excel)"
                conn.execute(
                    """INSERT INTO validation_evaluations
                       (id, period_id, period_requirement_id, criterion_id, result, economic_difference,
                        observation, evaluator_id, evaluated_at, criterion_version, created_at, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        new_id(),
                        pid,
                        pr["id"],
                        cr["id"],
                        res,
                        econ_diff_str,
                        obs_txt,
                        auditor_id,
                        now if res in ("CONFORME", "NO_CONFORME") else None,
                        cr["version"] or "1.0",
                        now,
                        now,
                    ),
                )

        acc = evaluate_period_accreditation(db, pid)
        notes = " ".join(acc["reasons"]).strip()
        db.execute(
            "UPDATE supervision_periods SET accreditation_status = ?, accreditation_notes = ?, updated_at = ? WHERE id = ?",
            (acc["suggested_status"], notes, now, pid),
        )

    # 12. INITIAL REPORTS & NOTIFICATIONS (on initial seed or when new periods are created)
    guia_text = " | ".join(f"{t}: {i}" for t, i in guia_notes[:4])
    latest_period = periods_sorted[-1] if periods_sorted else "2027-03"
    if perms["can_sync_audit_results"] and not scoped_contractor_id:
        for pcode in periods_sorted:
            exists_rep = db.fetch_one(
                "SELECT id FROM reports WHERE client_id = ? AND period_code = ? LIMIT 1",
                (client_id, pcode),
            )
            if not exists_rep:
                rtype = "RESUMEN_EJECUTIVO" if pcode == latest_period else "MENSUAL_CONSOLIDADO"
                rep = create_report_record(db, rtype, client_id, pcode, auditor_id)
                if guia_text:
                    db.execute(
                        "UPDATE reports SET methodology_text = methodology_text || ' ' || ? WHERE id = ?",
                        (f"Notas libro Excel: {guia_text}", rep["id"]),
                    )
                if pcode != latest_period:
                    db.execute(
                        "UPDATE reports SET status = 'APROBADO', approved_by = ?, approved_at = ? WHERE id = ?",
                        (coord_id, now, rep["id"]),
                    )

    totals = tracker.totals()
    if is_initial_seed:
        for emp in companies_ordered:
            slug = _slugify(emp)
            cid = contractor_ids[emp]
            uid = user_ids.get(f"admin@{slug}.pe")
            h_emp = hist_summary.get(emp, {})
            pend_tot = h_emp.get("pending", Decimal("0.00"))
            reg_tot = h_emp.get("regularized", Decimal("0.00"))
            sev = "WARNING" if pend_tot > Decimal("500.00") else "INFO"
            db.execute(
                """INSERT INTO notifications
                   (id, user_id, contractor_id, role_target, title, message, severity, link_module, link_entity_id, is_read, created_at)
                   VALUES (?, ?, ?, NULL, ?, ?, ?, 'findings', NULL, 0, ?)""",
                (
                    new_id(),
                    uid,
                    cid,
                    f"Auditoría Integral {period_range_label} – Empresa {emp}",
                    f"Saldo confirmado pendiente acumulado: S/ {pend_tot:,.2f} (Regularizado: S/ {reg_tot:,.2f}).",
                    sev,
                    now,
                ),
            )
    elif totals["created"] > 0 or totals["updated"] > 0:
        db.execute(
            """INSERT INTO notifications
               (id, user_id, contractor_id, role_target, title, message, severity, link_module, link_entity_id, is_read, created_at)
               VALUES (?, ?, ?, 'AUDITOR', ?, ?, 'SUCCESS', 'findings', NULL, 0, ?)""",
            (
                new_id(),
                actor_user["id"] if actor_user else auditor_id,
                scoped_contractor_id,
                f"Sincronización Excel completada ({src_path.name})",
                f"Detectados {totals['created']} registro(s) nuevo(s) y {totals['updated']} cambio(s) actualizado(s).",
                now,
            ),
        )

    # Reconcile totals from DB (scoped if contractor)
    if scoped_contractor_id:
        loaded_tot = db.fetch_one(
            """SELECT
                   COALESCE(SUM(CAST(contingency_confirmed AS REAL)), 0) AS conf,
                   COALESCE(SUM(CAST(regularized_amount AS REAL)), 0) AS reg,
                   COALESCE(SUM(CAST(contingency_pending AS REAL)), 0) AS pend,
                   COUNT(*) AS fcnt
               FROM findings WHERE contractor_id = ?""",
            (scoped_contractor_id,),
        )
    else:
        loaded_tot = db.fetch_one(
            """SELECT
                   COALESCE(SUM(CAST(contingency_confirmed AS REAL)), 0) AS conf,
                   COALESCE(SUM(CAST(regularized_amount AS REAL)), 0) AS reg,
                   COALESCE(SUM(CAST(contingency_pending AS REAL)), 0) AS pend,
                   COUNT(*) AS fcnt
               FROM findings"""
        )

    summary_payload = {
        "mode": "INITIAL_LOAD" if is_initial_seed else "INCREMENTAL_SYNC",
        "role": actor_role,
        "role_permissions_label": perms["label"],
        "source_file": src_path.name,
        "sheets_count": len(wb.sheetnames),
        "periods": periods_sorted,
        "contractors": len(companies_ordered),
        "workers": len(worker_ids_by_code),
        "supervision_periods": len(period_map),
        "findings": int(loaded_tot["fcnt"]),
        "contingency_confirmed": money_str(loaded_tot["conf"]),
        "contingency_regularized": money_str(loaded_tot["reg"]),
        "contingency_pending": money_str(loaded_tot["pend"]),
        "totals": totals,
        "by_entity": tracker.stats,
        "changes": tracker.changes,
        "changes_truncated": (totals["created"] + totals["updated"]) > len(tracker.changes),
        "skipped_notices": tracker.skipped_notices,
    }

    log_audit(
        db,
        actor_user,
        "EXCEL_AUDIT_LOAD" if is_initial_seed else "EXCEL_AUDIT_SYNC",
        "SYSTEM",
        scoped_contractor_id or client_id,
        None,
        {
            "source_file": src_path.name,
            "mode": summary_payload["mode"],
            "role": actor_role,
            "totals": totals,
            "periods": periods_sorted,
            "skipped_notices": tracker.skipped_notices,
        },
        reason=f"Sincronización Excel ({src_path.name}, rol {actor_role}): +{totals['created']} nuevos, ~{totals['updated']} actualizados",
    )
    return summary_payload


def load_audit_workbook_into_db(
    db: Database,
    excel_path: Path | str | None = None,
    force_reload: bool = False,
    actor_user: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Bootstrap entrypoint (idempotent unless force_reload=True).
    When force_reload=True, performs a full clean wipe & load; otherwise uses incremental sync on empty DB.
    """
    seed_master_catalogs(db)
    existing = db.fetch_one("SELECT COUNT(*) AS cnt FROM clients")
    if existing and existing["cnt"] > 0 and not force_reload:
        return {"skipped": True, "reason": "Base de datos ya inicializada."}

    if force_reload:
        clear_operational_data(db)

    return sync_audit_workbook_into_db(
        db,
        excel_path=excel_path,
        actor_user=actor_user,
        scoped_contractor_id=None,
        is_initial_seed=True,
    )
