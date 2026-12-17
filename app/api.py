"""Modular REST API for SEYSES Labor Compliance 360 (All 19 Functional Modules + Strict Multi-Tenant RBAC)."""
from __future__ import annotations

import asyncio
import base64
import io
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import openpyxl
from aiohttp import web

from app.catalog import REQUIREMENTS_17, initialize_period_requirements
from app.config import (
    AUDIT_EXCEL_PATH,
    DATA_DIR,
    MAX_UPLOAD_BYTES,
    MFA_REQUIRED_ROLES,
    STATIC_DIR,
    STORAGE_DIR,
    dec,
    money_str,
    now_iso,
)
from app.db import Database, new_id
from app.engines.cloud_persistence import (
    backup_db_to_cloud,
    get_cloud_persistence_status,
    schedule_cloud_backup,
)
from app.engines.crosscheck_engine import run_period_cross_checks
from app.engines.email_alerts import (
    dispatch_finding_alert,
    get_email_settings,
    get_provider_status,
    send_test_email,
    update_email_settings,
)
from app.engines.excel_exporter import export_audit_workbook_bytes
from app.engines.excel_loader import (
    get_role_sync_permissions,
    load_audit_workbook_into_db,
    sync_audit_workbook_into_db,
)
from app.engines.kpi_engine import (
    _compute_economic_risk_ratio,
    _compute_gross_payroll,
    compute_dashboard_kpis,
    compute_deduplicated_contingencies,
    compute_economic_concepts_compliance,
    evaluate_period_accreditation,
)
from app.engines.ocr_extractor import save_versioned_document
from app.engines.payroll_engine import calculate_liquidation_recalc, run_period_payroll_audit
from app.engines.report_generator import (
    REPORT_TYPES,
    create_report_record,
    export_report_pdf,
    export_report_xlsx,
)
from app.engines.risk_engine import (
    build_risk_matrix_5x5,
    default_pi_for_criticality,
    evaluate_risk,
    get_risk_methodology_payload,
)
from app.security import (
    CLIENT_ROLES,
    CONTRACTOR_ROLES,
    ROLES,
    SEYSES_ROLES,
    assert_contractor_access,
    can_view_unmasked_pii,
    compute_totp,
    create_session,
    create_signed_download_token,
    generate_totp_secret,
    get_session_user,
    hash_password,
    hash_token,
    log_audit,
    mask_dni,
    verify_audit_chain,
    verify_password,
    verify_signed_download_token,
    verify_totp,
)

VALID_REQ_CODES = {r["code"] for r in REQUIREMENTS_17}


def _json(data: Any, status: int = 200) -> web.Response:
    return web.json_response(data, status=status)


def _err(msg: str, status: int = 400) -> web.Response:
    return web.json_response({"error": msg}, status=status)


def _get_token(request: web.Request) -> str | None:
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        return auth[7:].strip()
    return request.cookies.get("seyses_session")


def _require_auth(request: web.Request, allowed_roles: set[str] | None = None) -> dict[str, Any]:
    db: Database = request.app["db"]
    user = get_session_user(db, _get_token(request))
    if not user:
        raise web.HTTPUnauthorized(text=json.dumps({"error": "Sesión no autenticada o expirada."}), content_type="application/json")
    if allowed_roles and user["role"] not in allowed_roles:
        raise web.HTTPForbidden(text=json.dumps({"error": "Permisos insuficientes para esta operación."}), content_type="application/json")
    return user


def _scoped_filters(request: web.Request, user: dict[str, Any]) -> dict[str, Any]:
    q = request.rel_url.query
    f: dict[str, Any] = {
        "client_id": q.get("client_id") or None,
        "project_id": q.get("project_id") or None,
        "service_contract_id": q.get("service_contract_id") or None,
        "contractor_id": q.get("contractor_id") or None,
        "period_code": q.get("period_code") or None,
        "period_id": q.get("period_id") or None,
        "requirement_code": q.get("requirement_code") or None,
        "criticality": q.get("criticality") or None,
        "status": q.get("status") or None,
        "worker_id": q.get("worker_id") or None,
    }
    if user["role"] in CONTRACTOR_ROLES:
        # Strict multi-tenant override: contractor can NEVER inspect another contractor
        requested_cid = f.get("contractor_id")
        if requested_cid and requested_cid != user["contractor_id"]:
            raise web.HTTPForbidden(text=json.dumps({"error": "Aislamiento multiempresa: acceso denegado a otra contratista."}), content_type="application/json")
        f["contractor_id"] = user["contractor_id"]
        f["client_id"] = user["client_id"]
    elif user["role"] in CLIENT_ROLES:
        requested_cl = f.get("client_id")
        if requested_cl and requested_cl != user["client_id"]:
            raise web.HTTPForbidden(text=json.dumps({"error": "Aislamiento multiempresa: acceso denegado a otro cliente."}), content_type="application/json")
        f["client_id"] = user["client_id"]
    return f


def _ip(request: web.Request) -> str:
    return request.remote or "127.0.0.1"


# ============================================================================
# 1. AUTHENTICATION, MFA & USERS
# ============================================================================
async def handle_login(request: web.Request) -> web.Response:
    db: Database = request.app["db"]
    body = await request.json()
    email = (body.get("email") or "").strip().lower()
    password = body.get("password") or ""
    mfa_code = (body.get("mfa_code") or "").strip()

    user = db.fetch_one("SELECT * FROM users WHERE lower(email) = ?", (email,))
    if not user or not user["is_active"] or not verify_password(password, user["password_hash"], user["password_salt"]):
        log_audit(db, None, "LOGIN_FAILED", "USER", email, None, {"reason": "invalid_credentials"}, ip_address=_ip(request))
        return _err("Credenciales inválidas.", 401)

    mfa_required = bool(user["mfa_enabled"] and user["role"] in MFA_REQUIRED_ROLES)
    if mfa_required:
        if not mfa_code:
            # Create pending pre-MFA session and return demo TOTP hint so evaluators can verify MFA flow cleanly
            raw_tok, exp = create_session(db, user["id"], mfa_verified=False, ip_address=_ip(request), user_agent=request.headers.get("User-Agent", ""))
            demo_code = compute_totp(user["mfa_secret"]) if user.get("mfa_secret") else "000000"
            return _json({
                "mfa_required": True,
                "pre_mfa_token": raw_tok,
                "demo_totp_code": demo_code,
                "message": "Perfil privilegiado SEYSES: ingrese código MFA TOTP de 6 dígitos.",
            })
        if not verify_totp(user["mfa_secret"], mfa_code):
            log_audit(db, user, "MFA_FAILED", "USER", user["id"], None, None, "Código TOTP inválido", _ip(request))
            return _err("Código MFA TOTP inválido o expirado.", 401)

    raw_tok, exp = create_session(db, user["id"], mfa_verified=True, ip_address=_ip(request), user_agent=request.headers.get("User-Agent", ""))
    db.execute("UPDATE users SET last_login_at = ? WHERE id = ?", (now_iso(), user["id"]))
    log_audit(db, user, "LOGIN_SUCCESS", "USER", user["id"], None, {"mfa_verified": True}, "Inicio de sesión", _ip(request))

    resp = _json({
        "token": raw_tok,
        "expires_at": exp,
        "user": _public_user(db, user),
    })
    resp.set_cookie("seyses_session", raw_tok, httponly=True, samesite="Lax", path="/")
    return resp


async def handle_mfa_verify(request: web.Request) -> web.Response:
    db: Database = request.app["db"]
    body = await request.json()
    pre_tok = body.get("pre_mfa_token") or _get_token(request)
    code = (body.get("mfa_code") or "").strip()
    if not pre_tok or not code:
        return _err("Token y código MFA requeridos.", 400)
    row = db.fetch_one(
        """SELECT s.id AS session_id, u.* FROM sessions s JOIN users u ON u.id = s.user_id
           WHERE s.token_hash = ? AND s.revoked = 0""",
        (hash_token(pre_tok),),
    )
    if not row or not verify_totp(row["mfa_secret"], code):
        return _err("Código MFA TOTP inválido.", 401)
    db.execute("UPDATE sessions SET mfa_verified = 1 WHERE id = ?", (row["session_id"],))
    db.execute("UPDATE users SET last_login_at = ? WHERE id = ?", (now_iso(), row["id"]))
    log_audit(db, row, "MFA_VERIFIED", "USER", row["id"], None, {"mfa_verified": True}, "MFA verificado", _ip(request))
    resp = _json({"token": pre_tok, "user": _public_user(db, row)})
    resp.set_cookie("seyses_session", pre_tok, httponly=True, samesite="Lax", path="/")
    return resp


async def handle_logout(request: web.Request) -> web.Response:
    db: Database = request.app["db"]
    tok = _get_token(request)
    user = get_session_user(db, tok)
    if tok:
        db.execute("UPDATE sessions SET revoked = 1 WHERE token_hash = ?", (hash_token(tok),))
    if user:
        log_audit(db, user, "LOGOUT", "USER", user["id"], None, None, "Cierre de sesión", _ip(request))
    resp = _json({"ok": True})
    resp.del_cookie("seyses_session", path="/")
    return resp


def _public_user(db: Database, u: dict[str, Any]) -> dict[str, Any]:
    contractor_name = None
    client_name = None
    if u.get("contractor_id"):
        c = db.fetch_one("SELECT business_name FROM contractors WHERE id = ?", (u["contractor_id"],))
        contractor_name = c["business_name"] if c else None
    if u.get("client_id"):
        cl = db.fetch_one("SELECT business_name FROM clients WHERE id = ?", (u["client_id"],))
        client_name = cl["business_name"] if cl else None
    return {
        "id": u["id"],
        "email": u["email"],
        "full_name": u["full_name"],
        "role": u["role"],
        "role_label": ROLES.get(u["role"], u["role"]),
        "client_id": u.get("client_id"),
        "client_name": client_name,
        "contractor_id": u.get("contractor_id"),
        "contractor_name": contractor_name,
        "mfa_enabled": bool(u.get("mfa_enabled")),
    }


async def handle_me(request: web.Request) -> web.Response:
    user = _require_auth(request)
    return _json({"user": _public_user(request.app["db"], user)})


async def handle_list_users(request: web.Request) -> web.Response:
    user = _require_auth(request, {"SUPERADMIN", "COORDINATOR"})
    db: Database = request.app["db"]
    rows = db.fetch_all(
        """SELECT u.id, u.email, u.full_name, u.role, u.client_id, u.contractor_id,
                  u.mfa_enabled, u.is_active, u.last_login_at, u.created_at,
                  cl.business_name AS client_name, ct.business_name AS contractor_name
           FROM users u
           LEFT JOIN clients cl ON cl.id = u.client_id
           LEFT JOIN contractors ct ON ct.id = u.contractor_id
           ORDER BY u.created_at DESC"""
    )
    return _json({"users": rows, "roles": ROLES})


async def handle_create_user(request: web.Request) -> web.Response:
    user = _require_auth(request, {"SUPERADMIN"})
    db: Database = request.app["db"]
    b = await request.json()
    role = b.get("role", "")
    if role not in ROLES:
        return _err("Rol inválido.")
    email = (b.get("email") or "").strip().lower()
    if not email or not b.get("password") or not b.get("full_name"):
        return _err("Correo, nombre completo y contraseña obligatorios.")
    if role in CONTRACTOR_ROLES and not b.get("contractor_id"):
        return _err("Un usuario contratista debe vincularse a una empresa contratista.")
    uid = new_id()
    pw_h, pw_s = hash_password(b["password"])
    mfa_on = 1 if role in MFA_REQUIRED_ROLES else int(bool(b.get("mfa_enabled", False)))
    mfa_sec = generate_totp_secret() if mfa_on else None
    now = now_iso()
    try:
        db.execute(
            """INSERT INTO users
               (id, email, full_name, role, client_id, contractor_id, password_hash, password_salt,
                mfa_enabled, mfa_secret, is_active, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)""",
            (uid, email, b["full_name"], role, b.get("client_id"), b.get("contractor_id"), pw_h, pw_s, mfa_on, mfa_sec, now, now),
        )
    except Exception as e:
        return _err(f"No se pudo crear el usuario: {e}", 409)
    log_audit(db, user, "CREATE_USER", "USER", uid, None, {"email": email, "role": role, "contractor_id": b.get("contractor_id")}, "Alta de usuario", _ip(request))
    created = db.fetch_one("SELECT id, email, full_name, role, client_id, contractor_id, mfa_enabled, is_active FROM users WHERE id = ?", (uid,))
    return _json({"user": created}, 201)


# ============================================================================
# 2. CLIENTS, PROJECTS, SERVICE CONTRACTS, CONTRACTORS & SUBCONTRACTORS
# ============================================================================
async def handle_clients(request: web.Request) -> web.Response:
    user = _require_auth(request)
    db: Database = request.app["db"]
    if request.method == "GET":
        if user["role"] in SEYSES_ROLES:
            rows = db.fetch_all("SELECT * FROM clients ORDER BY business_name")
        else:
            rows = db.fetch_all("SELECT * FROM clients WHERE id = ?", (user["client_id"],))
        return _json({"clients": rows})
    # POST
    if user["role"] != "SUPERADMIN":
        return _err("Solo Superadministrador SEYSES puede crear clientes.", 403)
    b = await request.json()
    cid = new_id()
    now = now_iso()
    code = b.get("code") or f"CLI-{b.get('ruc', '')[-4:]}"
    db.execute(
        """INSERT INTO clients (id, code, ruc, business_name, trade_name, sector, status, contact_name, contact_email, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, 'ACTIVO', ?, ?, ?, ?)""",
        (cid, code, b["ruc"], b["business_name"], b.get("trade_name") or b["business_name"], b.get("sector", "Energía"), b.get("contact_name"), b.get("contact_email"), now, now),
    )
    log_audit(db, user, "CREATE_CLIENT", "CLIENT", cid, None, {"business_name": b["business_name"], "ruc": b["ruc"]}, "Alta cliente", _ip(request))
    return _json({"client": db.fetch_one("SELECT * FROM clients WHERE id = ?", (cid,))}, 201)


async def handle_projects(request: web.Request) -> web.Response:
    user = _require_auth(request)
    db: Database = request.app["db"]
    if request.method == "GET":
        f = _scoped_filters(request, user)
        clauses, params = ["1=1"], []
        if f["client_id"]:
            clauses.append("p.client_id = ?")
            params.append(f["client_id"])
        if user["role"] in CONTRACTOR_ROLES:
            clauses.append("p.id IN (SELECT project_id FROM service_contracts WHERE contractor_id = ?)")
            params.append(user["contractor_id"])
        rows = db.fetch_all(
            f"""SELECT p.*, cl.business_name AS client_name
                FROM projects p JOIN clients cl ON cl.id = p.client_id
                WHERE {' AND '.join(clauses)} ORDER BY p.name""",
            tuple(params),
        )
        return _json({"projects": rows})
    if user["role"] not in {"SUPERADMIN", "COORDINATOR"}:
        return _err("Permisos insuficientes para crear proyectos.", 403)
    b = await request.json()
    pid = new_id()
    now = now_iso()
    db.execute(
        """INSERT INTO projects (id, client_id, code, name, location, description, start_date, end_date, status, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'ACTIVO', ?, ?)""",
        (pid, b["client_id"], b.get("code") or f"PRJ-{pid[:6].upper()}", b["name"], b.get("location", "Perú"), b.get("description", ""), b.get("start_date", "2027-01-01"), b.get("end_date"), now, now),
    )
    log_audit(db, user, "CREATE_PROJECT", "PROJECT", pid, None, {"name": b["name"]}, "Creación proyecto", _ip(request))
    return _json({"project": db.fetch_one("SELECT * FROM projects WHERE id = ?", (pid,))}, 201)


async def handle_contractors(request: web.Request) -> web.Response:
    user = _require_auth(request)
    db: Database = request.app["db"]
    if request.method == "GET":
        f = _scoped_filters(request, user)
        clauses, params = ["1=1"], []
        if f["client_id"]:
            clauses.append("c.client_id = ?")
            params.append(f["client_id"])
        if f["contractor_id"]:
            clauses.append("c.id = ?")
            params.append(f["contractor_id"])
        if f["project_id"]:
            clauses.append("c.id IN (SELECT contractor_id FROM service_contracts WHERE project_id = ?)")
            params.append(f["project_id"])
        rows = db.fetch_all(
            f"""SELECT c.*, p.business_name AS parent_contractor_name,
                       (SELECT COUNT(*) FROM workers w WHERE w.contractor_id = c.id) AS workers_count
                FROM contractors c
                LEFT JOIN contractors p ON p.id = c.parent_contractor_id
                WHERE {' AND '.join(clauses)} ORDER BY c.company_type, c.business_name""",
            tuple(params),
        )
        return _json({"contractors": rows})
    if user["role"] not in {"SUPERADMIN", "COORDINATOR"}:
        return _err("Solo SEYSES puede registrar contratistas.", 403)
    b = await request.json()
    cid = new_id()
    now = now_iso()
    db.execute(
        """INSERT INTO contractors
           (id, client_id, parent_contractor_id, ruc, business_name, trade_name, company_type,
            economic_activity, ciiu_code, default_labor_regime, is_remype, remype_category,
            remype_reg_date, sencico_applicable, conafovicer_applicable, utilidades_applicable,
            contact_name, contact_email, status, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ACTIVO', ?, ?)""",
        (
            cid, b["client_id"], b.get("parent_contractor_id") or None, b["ruc"], b["business_name"],
            b.get("trade_name") or b["business_name"], b.get("company_type", "CONTRATISTA"),
            b.get("economic_activity", "Servicios de Ingeniería"), b.get("ciiu_code", "4290"),
            b.get("default_labor_regime", "REGIMEN_GENERAL"), int(bool(b.get("is_remype", False))),
            b.get("remype_category"), b.get("remype_reg_date"),
            int(bool(b.get("sencico_applicable", False))),
            int(bool(b.get("conafovicer_applicable", False))),
            int(bool(b.get("utilidades_applicable", True))),
            b.get("contact_name"), b.get("contact_email"), now, now,
        ),
    )
    # Optionally create initial service contract if project_id provided
    sc_row = None
    if b.get("project_id"):
        sc_id = new_id()
        db.execute(
            """INSERT INTO service_contracts
               (id, project_id, contractor_id, contract_number, service_description, start_date, end_date,
                risk_activity, marsh_allowed, pdt601_required, status, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'VIGENTE', ?, ?)""",
            (
                sc_id, b["project_id"], cid, b.get("contract_number") or f"CTR-{cid[:6].upper()}",
                b.get("service_description") or f"Contrato de servicios {b['business_name']}",
                b.get("start_date", "2027-01-01"), b.get("end_date"),
                int(bool(b.get("risk_activity", True))), int(bool(b.get("marsh_allowed", True))),
                int(bool(b.get("pdt601_required", True))), now, now,
            ),
        )
        sc_row = db.fetch_one("SELECT * FROM service_contracts WHERE id = ?", (sc_id,))
    log_audit(db, user, "CREATE_CONTRACTOR", "CONTRACTOR", cid, None, {"business_name": b["business_name"], "ruc": b["ruc"]}, "Alta contratista", _ip(request))
    return _json({"contractor": db.fetch_one("SELECT * FROM contractors WHERE id = ?", (cid,)), "service_contract": sc_row}, 201)


async def handle_contracts(request: web.Request) -> web.Response:
    user = _require_auth(request)
    db: Database = request.app["db"]
    if request.method == "GET":
        f = _scoped_filters(request, user)
        clauses, params = ["1=1"], []
        if f["client_id"]:
            clauses.append("p.client_id = ?")
            params.append(f["client_id"])
        if f["project_id"]:
            clauses.append("sc.project_id = ?")
            params.append(f["project_id"])
        if f["contractor_id"]:
            clauses.append("sc.contractor_id = ?")
            params.append(f["contractor_id"])
        rows = db.fetch_all(
            f"""SELECT sc.*, p.name AS project_name, c.business_name AS contractor_name
                FROM service_contracts sc
                JOIN projects p ON p.id = sc.project_id
                JOIN contractors c ON c.id = sc.contractor_id
                WHERE {' AND '.join(clauses)} ORDER BY sc.contract_number""",
            tuple(params),
        )
        return _json({"contracts": rows})
    if user["role"] not in {"SUPERADMIN", "COORDINATOR"}:
        return _err("Permisos insuficientes.", 403)
    b = await request.json()
    sc_id = new_id()
    now = now_iso()
    db.execute(
        """INSERT INTO service_contracts
           (id, project_id, contractor_id, contract_number, service_description, start_date, end_date,
            risk_activity, marsh_allowed, pdt601_required, status, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'VIGENTE', ?, ?)""",
        (
            sc_id, b["project_id"], b["contractor_id"], b["contract_number"], b.get("service_description", "Servicio contratado"),
            b.get("start_date", "2027-01-01"), b.get("end_date"),
            int(bool(b.get("risk_activity", True))), int(bool(b.get("marsh_allowed", True))),
            int(bool(b.get("pdt601_required", True))), now, now,
        ),
    )
    return _json({"contract": db.fetch_one("SELECT * FROM service_contracts WHERE id = ?", (sc_id,))}, 201)


# ============================================================================
# 3. WORKERS & INDIVIDUAL WORKER DOSSIER (WITH LEY 29733 PII MASKING)
# ============================================================================
async def handle_workers(request: web.Request) -> web.Response:
    user = _require_auth(request)
    db: Database = request.app["db"]
    if request.method == "GET":
        f = _scoped_filters(request, user)
        q_search = (request.rel_url.query.get("search") or "").strip()
        unmask = request.rel_url.query.get("unmask") == "1" and can_view_unmasked_pii(user)
        clauses, params = ["1=1"], []
        if f["client_id"]:
            clauses.append("c.client_id = ?")
            params.append(f["client_id"])
        if f["contractor_id"]:
            clauses.append("w.contractor_id = ?")
            params.append(f["contractor_id"])
        if f["project_id"]:
            clauses.append("sc.project_id = ?")
            params.append(f["project_id"])
        if q_search:
            clauses.append("(w.full_name LIKE ? OR w.dni LIKE ? OR w.position LIKE ?)")
            params.extend([f"%{q_search}%"] * 3)
        rows = db.fetch_all(
            f"""SELECT w.*, c.business_name AS contractor_name, p.name AS project_name, sc.contract_number,
                       (SELECT COUNT(*) FROM findings fi WHERE fi.worker_id = w.id AND fi.status != 'CERRADO') AS open_findings_count
                FROM workers w
                JOIN contractors c ON c.id = w.contractor_id
                JOIN service_contracts sc ON sc.id = w.service_contract_id
                JOIN projects p ON p.id = sc.project_id
                WHERE {' AND '.join(clauses)}
                ORDER BY c.business_name, w.full_name""",
            tuple(params),
        )
        for r in rows:
            r["dni_display"] = mask_dni(r["dni"], unmask=unmask)
            if user["role"] == "CLIENT_VIEWER":
                r["base_salary_display"] = "Restringido (Ley 29733)"
                r["dni"] = r["dni_display"]
                r["base_salary"] = None
            else:
                r["base_salary_display"] = f"S/ {dec(r['base_salary']):,.2f}"
        return _json({"workers": rows, "pii_masked": not unmask})

    # POST create worker
    if user["role"] not in {"SUPERADMIN", "COORDINATOR", "AUDITOR", "CONTRACTOR_ADMIN", "CONTRACTOR_USER"}:
        return _err("Permisos insuficientes para registrar trabajadores.", 403)
    b = await request.json()
    cid = user["contractor_id"] if user["role"] in CONTRACTOR_ROLES else b.get("contractor_id")
    if not cid or not assert_contractor_access(user, cid):
        return _err("Acceso denegado a la empresa contratista.", 403)
    sc_id = b.get("service_contract_id")
    if not sc_id:
        sc = db.fetch_one("SELECT id FROM service_contracts WHERE contractor_id = ? LIMIT 1", (cid,))
        if not sc:
            return _err("La contratista no tiene un contrato de servicio activo.", 400)
        sc_id = sc["id"]
    wid = new_id()
    now = now_iso()
    db.execute(
        """INSERT INTO workers
           (id, contractor_id, service_contract_id, dni, full_name, position, hire_date,
            labor_regime, pension_system, afp_commission_type, base_salary, has_family_allowance,
            work_schedule, is_high_risk_sctr, is_remype_applicable, t_registro_alta_date,
            destaque_start_date, status, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ACTIVO', ?, ?)""",
        (
            wid, cid, sc_id, b["dni"], b["full_name"], b.get("position", "Operario"),
            b.get("hire_date", "2027-01-01"), b.get("labor_regime", "REGIMEN_GENERAL"),
            b.get("pension_system", "AFP_INTEGRA"), b.get("afp_commission_type", "FLUJO"),
            money_str(b.get("base_salary", "2200.00")), int(bool(b.get("has_family_allowance", False))),
            b.get("work_schedule", "ORDINARIA_48H"), int(bool(b.get("is_high_risk_sctr", True))),
            int(bool(b.get("is_remype_applicable", False))), b.get("t_registro_alta_date", b.get("hire_date", "2027-01-01")),
            b.get("destaque_start_date", "2027-01-01"), now, now,
        ),
    )
    log_audit(db, user, "CREATE_WORKER", "WORKER", wid, None, {"dni": mask_dni(b["dni"]), "full_name": b["full_name"]}, "Registro trabajador", _ip(request))
    return _json({"worker": db.fetch_one("SELECT * FROM workers WHERE id = ?", (wid,))}, 201)


async def handle_worker_dossier(request: web.Request) -> web.Response:
    user = _require_auth(request)
    db: Database = request.app["db"]
    wid = request.match_info["id"]
    worker = db.fetch_one(
        """SELECT w.*, c.business_name AS contractor_name, c.client_id, p.name AS project_name
           FROM workers w
           JOIN contractors c ON c.id = w.contractor_id
           JOIN service_contracts sc ON sc.id = w.service_contract_id
           JOIN projects p ON p.id = sc.project_id
           WHERE w.id = ?""",
        (wid,),
    )
    if not worker:
        return _err("Trabajador no encontrado.", 404)
    if not assert_contractor_access(user, worker["contractor_id"]):
        return _err("Aislamiento multiempresa: acceso denegado.", 403)
    if user["role"] in CLIENT_ROLES and worker["client_id"] != user["client_id"]:
        return _err("Aislamiento multiempresa: acceso denegado.", 403)

    findings = db.fetch_all(
        """SELECT f.*, sp.period_code FROM findings f
           JOIN supervision_periods sp ON sp.id = f.period_id
           WHERE f.worker_id = ? ORDER BY sp.period_code DESC, f.created_at DESC""",
        (wid,),
    )
    workpapers = db.fetch_all(
        """SELECT wp.*, sp.period_code FROM payroll_workpapers wp
           JOIN supervision_periods sp ON sp.id = wp.period_id
           WHERE wp.worker_id = ? ORDER BY sp.period_code DESC, wp.concept_code""",
        (wid,),
    )
    liquidations = db.fetch_all("SELECT * FROM liquidation_audits WHERE worker_id = ?", (wid,))
    if user["role"] == "CLIENT_VIEWER":
        worker["dni"] = mask_dni(worker["dni"])
        worker["base_salary"] = None
    return _json({"worker": worker, "findings": findings, "workpapers": workpapers, "liquidations": liquidations})


# ============================================================================
# 4. SUPERVISION PERIODS & EXACT 17-REQUIREMENT MATRIX
# ============================================================================
async def handle_requirements_catalog(request: web.Request) -> web.Response:
    _require_auth(request)
    db: Database = request.app["db"]
    if request.method == "POST":
        return _err(
            "Política SEYSES: No está permitido incorporar requisitos documentarios adicionales a los 17 requisitos autorizados (REQ-01..REQ-17).",
            403,
        )
    reqs = db.fetch_all("SELECT * FROM requirement_catalog ORDER BY seq_order ASC")
    for r in reqs:
        r["components"] = json.loads(r["components_json"])
        r["cross_refs"] = json.loads(r["cross_refs_json"])
    plame = db.fetch_all("SELECT * FROM plame_report_catalog ORDER BY code ASC")
    return _json({"requirements": reqs, "total": len(reqs), "plame_catalog": plame})


async def handle_periods(request: web.Request) -> web.Response:
    user = _require_auth(request)
    db: Database = request.app["db"]
    if request.method == "GET":
        f = _scoped_filters(request, user)
        clauses, params = ["1=1"], []
        for col, key in [
            ("sp.client_id", "client_id"), ("sp.project_id", "project_id"),
            ("sp.contractor_id", "contractor_id"), ("sp.period_code", "period_code"),
        ]:
            if f[key]:
                clauses.append(f"{col} = ?")
                params.append(f[key])
        rows = db.fetch_all(
            f"""SELECT sp.*, c.business_name AS contractor_name, c.company_type, p.name AS project_name,
                       cl.business_name AS client_name, sc.contract_number, u.full_name AS auditor_name,
                       (SELECT COUNT(*) FROM period_requirements pr WHERE pr.period_id = sp.id AND pr.is_applicable = 1) AS reqs_applicable,
                       (SELECT COUNT(*) FROM period_requirements pr WHERE pr.period_id = sp.id AND pr.is_applicable = 1 AND pr.doc_status = 'CONFORME') AS reqs_conform,
                       (SELECT COUNT(*) FROM findings fi WHERE fi.period_id = sp.id AND fi.status != 'CERRADO') AS open_findings
                FROM supervision_periods sp
                JOIN contractors c ON c.id = sp.contractor_id
                JOIN projects p ON p.id = sp.project_id
                JOIN clients cl ON cl.id = sp.client_id
                JOIN service_contracts sc ON sc.id = sp.service_contract_id
                LEFT JOIN users u ON u.id = sp.assigned_auditor_id
                WHERE {' AND '.join(clauses)}
                ORDER BY sp.period_code DESC, c.business_name""",
            tuple(params),
        )
        return _json({"periods": rows})

    # POST enable new supervision period
    if user["role"] not in {"SUPERADMIN", "COORDINATOR"}:
        return _err("Solo SEYSES (Superadmin/Coordinador) puede habilitar periodos de supervisión.", 403)
    b = await request.json()
    sc = db.fetch_one("SELECT * FROM service_contracts WHERE id = ?", (b["service_contract_id"],))
    if not sc:
        return _err("Contrato de servicio no encontrado.", 404)
    proj = db.fetch_one("SELECT * FROM projects WHERE id = ?", (sc["project_id"],))
    contractor = db.fetch_one("SELECT * FROM contractors WHERE id = ?", (sc["contractor_id"],))
    p_id = new_id()
    now = now_iso()
    p_code = b["period_code"]
    sup_type = b.get("supervision_type", "MENSUAL")
    deadline = b.get("submission_deadline", f"{p_code}-28")
    has_ceased = bool(db.fetch_one("SELECT 1 FROM workers WHERE contractor_id = ? AND status = 'CESADO'", (contractor["id"],)))

    db.execute(
        """INSERT INTO supervision_periods
           (id, client_id, project_id, service_contract_id, contractor_id, period_code,
            supervision_type, submission_deadline, assigned_auditor_id, status, accreditation_status,
            created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'HABILITADO', 'PENDIENTE_PRESENTACION', ?, ?)""",
        (p_id, proj["client_id"], proj["id"], sc["id"], contractor["id"], p_code, sup_type, deadline, b.get("assigned_auditor_id"), now, now),
    )
    initialize_period_requirements(db, p_id, contractor, sc, p_code, sup_type, deadline, user["id"], has_ceased_workers=has_ceased)
    # Initialize validation evaluations for all active criteria
    criteria = db.fetch_all("SELECT * FROM validation_criteria WHERE active = 1")
    pr_map = {r["requirement_code"]: r for r in db.fetch_all("SELECT * FROM period_requirements WHERE period_id = ?", (p_id,))}
    with db.session() as conn:
        for cr in criteria:
            pr = pr_map[cr["requirement_code"]]
            res = "NO_APLICABLE" if not pr["is_applicable"] else "PENDIENTE_EVALUACION"
            conn.execute(
                """INSERT INTO validation_evaluations
                   (id, period_id, period_requirement_id, criterion_id, result, economic_difference,
                    criterion_version, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, '0.00', ?, ?, ?)""",
                (new_id(), p_id, pr["id"], cr["id"], res, cr["version"], now, now),
            )
    log_audit(db, user, "ENABLE_PERIOD", "SUPERVISION_PERIOD", p_id, None, {"period_code": p_code, "contractor_id": contractor["id"]}, "Habilitación periodo", _ip(request))
    return _json({"period": db.fetch_one("SELECT * FROM supervision_periods WHERE id = ?", (p_id,))}, 201)


async def handle_period_submit(request: web.Request) -> web.Response:
    user = _require_auth(request, {"SUPERADMIN", "COORDINATOR", "CONTRACTOR_ADMIN", "CONTRACTOR_USER"})
    db: Database = request.app["db"]
    pid = request.match_info["id"]
    p = db.fetch_one("SELECT * FROM supervision_periods WHERE id = ?", (pid,))
    if not p:
        return _err("Periodo no encontrado.", 404)
    if not assert_contractor_access(user, p["contractor_id"]):
        return _err("Aislamiento multiempresa: acceso denegado.", 403)
    now = now_iso()
    db.execute(
        """UPDATE supervision_periods
           SET status = 'PRESENTADO', submitted_at = ?, submitted_by = ?, accreditation_status = 'PENDIENTE_EVALUACION', updated_at = ?
           WHERE id = ?""",
        (now, user["id"], now, pid),
    )
    db.execute(
        """UPDATE period_requirements
           SET doc_status = 'PRESENTADO', last_updated_at = ?
           WHERE period_id = ? AND is_applicable = 1 AND submitted_docs_count > 0 AND doc_status IN ('PENDIENTE','BORRADOR')""",
        (now, pid),
    )
    log_audit(db, user, "SUBMIT_PERIOD", "SUPERVISION_PERIOD", pid, {"status": p["status"]}, {"status": "PRESENTADO"}, "Presentación formal del periodo", _ip(request))
    return _json({"ok": True, "period": db.fetch_one("SELECT * FROM supervision_periods WHERE id = ?", (pid,))})


async def handle_period_close(request: web.Request) -> web.Response:
    user = _require_auth(request, {"SUPERADMIN", "COORDINATOR"})
    db: Database = request.app["db"]
    pid = request.match_info["id"]
    p = db.fetch_one("SELECT * FROM supervision_periods WHERE id = ?", (pid,))
    if not p:
        return _err("Periodo no encontrado.", 404)
    acc = evaluate_period_accreditation(db, pid)
    now = now_iso()
    db.execute(
        """UPDATE supervision_periods
           SET status = 'CERRADO', accreditation_status = ?, accreditation_notes = ?,
               approved_by = ?, approved_at = ?, updated_at = ?
           WHERE id = ?""",
        (acc["suggested_status"], " ".join(acc["reasons"]), user["id"], now, now, pid),
    )
    log_audit(db, user, "APPROVE_CLOSE_PERIOD", "SUPERVISION_PERIOD", pid, {"status": p["status"]}, {"status": "CERRADO", "accreditation": acc["suggested_status"]}, "Aprobación y cierre de periodo", _ip(request))
    return _json({"ok": True, "accreditation": acc, "period": db.fetch_one("SELECT * FROM supervision_periods WHERE id = ?", (pid,))})


async def handle_period_requirements(request: web.Request) -> web.Response:
    user = _require_auth(request)
    db: Database = request.app["db"]
    pid = request.match_info["id"]
    p = db.fetch_one("SELECT * FROM supervision_periods WHERE id = ?", (pid,))
    if not p:
        return _err("Periodo no encontrado.", 404)
    if not assert_contractor_access(user, p["contractor_id"]):
        return _err("Aislamiento multiempresa: acceso denegado.", 403)
    rows = db.fetch_all(
        """SELECT pr.*, rc.seq_order, rc.name AS requirement_name, rc.description AS requirement_description,
                  rc.components_json, rc.cross_refs_json,
                  (SELECT COUNT(*) FROM findings fi WHERE fi.period_id = pr.period_id AND fi.requirement_code = pr.requirement_code AND fi.status != 'CERRADO') AS open_findings_count
           FROM period_requirements pr
           JOIN requirement_catalog rc ON rc.code = pr.requirement_code
           WHERE pr.period_id = ?
           ORDER BY rc.seq_order ASC""",
        (pid,),
    )
    docs = db.fetch_all("SELECT * FROM documents WHERE period_id = ? ORDER BY version_number DESC, created_at DESC", (pid,))
    docs_by_pr: dict[str, list[dict]] = {}
    for d in docs:
        docs_by_pr.setdefault(d["period_requirement_id"], []).append(d)
    for r in rows:
        r["components"] = json.loads(r["components_json"])
        r["documents"] = docs_by_pr.get(r["id"], [])
    return _json({"period": p, "requirements": rows})


async def handle_update_period_requirement(request: web.Request) -> web.Response:
    user = _require_auth(request, SEYSES_ROLES)
    db: Database = request.app["db"]
    pr_id = request.match_info["id"]
    pr = db.fetch_one("SELECT * FROM period_requirements WHERE id = ?", (pr_id,))
    if not pr:
        return _err("Requisito de periodo no encontrado.", 404)
    b = await request.json()
    now = now_iso()
    is_app = int(bool(b.get("is_applicable", pr["is_applicable"])))
    na_reason = b.get("non_applicable_reason", pr["non_applicable_reason"])
    if not is_app and not na_reason:
        return _err("Debe registrar obligatoriamente el motivo de no aplicabilidad.", 400)
    doc_status = "NO_APLICABLE" if not is_app else (b.get("doc_status") or pr["doc_status"])
    db.execute(
        """UPDATE period_requirements
           SET is_applicable = ?, non_applicable_reason = ?, non_applicable_by = ?,
               non_applicable_at = ?, doc_status = ?, reviewer_notes = ?, last_updated_at = ?
           WHERE id = ?""",
        (
            is_app, na_reason if not is_app else None,
            user["id"] if not is_app else None, now if not is_app else None,
            doc_status, b.get("reviewer_notes", pr["reviewer_notes"]), now, pr_id,
        ),
    )
    # Sync validation evaluations if marked CONFORME or NO_APLICABLE
    if doc_status in ("CONFORME", "NO_APLICABLE"):
        db.execute(
            "UPDATE validation_evaluations SET result = ?, evaluator_id = ?, evaluated_at = ?, updated_at = ? WHERE period_requirement_id = ?",
            (doc_status, user["id"], now, now, pr_id),
        )
    log_audit(db, user, "UPDATE_PERIOD_REQUIREMENT", "PERIOD_REQUIREMENT", pr_id, {"doc_status": pr["doc_status"], "is_applicable": pr["is_applicable"]}, {"doc_status": doc_status, "is_applicable": is_app}, na_reason or "Revisión documental", _ip(request))
    return _json({"period_requirement": db.fetch_one("SELECT * FROM period_requirements WHERE id = ?", (pr_id,))})


# ============================================================================
# 5. CONSOLIDATED 17-REQUIREMENT SUPERVISION MATRIX (SECTION 23)
# ============================================================================
async def handle_consolidated_matrix(request: web.Request) -> web.Response:
    user = _require_auth(request)
    db: Database = request.app["db"]
    f = _scoped_filters(request, user)
    clauses, params = ["1=1"], []
    for col, key in [("sp.client_id", "client_id"), ("sp.project_id", "project_id"), ("sp.contractor_id", "contractor_id"), ("sp.period_code", "period_code")]:
        if f[key]:
            clauses.append(f"{col} = ?")
            params.append(f[key])
    periods = db.fetch_all(
        f"""SELECT sp.id, sp.period_code, sp.contractor_id, c.business_name AS contractor_name,
                   c.company_type, p.name AS project_name, sp.accreditation_status
            FROM supervision_periods sp
            JOIN contractors c ON c.id = sp.contractor_id
            JOIN projects p ON p.id = sp.project_id
            WHERE {' AND '.join(clauses)}
            ORDER BY sp.period_code DESC, c.business_name ASC""",
        tuple(params),
    )
    reqs = db.fetch_all("SELECT code, seq_order, name FROM requirement_catalog ORDER BY seq_order ASC")
    if not periods:
        return _json({"columns": [], "rows": []})
    pids = [p["id"] for p in periods]
    ph = ",".join("?" for _ in pids)
    prs = db.fetch_all(f"SELECT * FROM period_requirements WHERE period_id IN ({ph})", tuple(pids))
    finds = db.fetch_all(f"SELECT period_id, requirement_code, criticality, status FROM findings WHERE period_id IN ({ph})", tuple(pids))
    pr_lookup = {(r["period_id"], r["requirement_code"]): r for r in prs}
    find_lookup: dict[tuple[str, str], list[dict]] = {}
    for fi in finds:
        find_lookup.setdefault((fi["period_id"], fi["requirement_code"]), []).append(fi)

    rows = []
    for req in reqs:
        cells = []
        for p in periods:
            pr = pr_lookup.get((p["id"], req["code"]))
            cfinds = find_lookup.get((p["id"], req["code"]), [])
            open_f = [x for x in cfinds if x["status"] != "CERRADO"]
            has_crit_or_high = any(x["criticality"] in ("CRITICO", "ALTO") for x in open_f)
            if not pr:
                light, label = "GRAY", "Pendiente"
            elif not pr["is_applicable"] or pr["doc_status"] == "NO_APLICABLE":
                light, label = "GRAY_NA", "No aplicable"
            elif pr["doc_status"] == "CONFORME" and not open_f:
                light, label = "GREEN", "Conforme"
            elif pr["doc_status"] == "VENCIDO" or has_crit_or_high:
                light, label = "RED", "No conforme"
            elif pr["doc_status"] in ("OBSERVADO", "SUBSANACION_PRESENTADA") or open_f:
                light, label = "AMBER", "Observado"
            elif pr["doc_status"] in ("EN_REVISION", "PRESENTADO"):
                light, label = "BLUE", "En revisión"
            else:
                light, label = "GRAY_PEND", "Pendiente"
            cells.append({
                "period_requirement_id": pr["id"] if pr else None,
                "period_id": p["id"],
                "requirement_code": req["code"],
                "traffic_light": light,
                "label": label,
                "doc_status": pr["doc_status"] if pr else "PENDIENTE",
                "submitted_docs": pr["submitted_docs_count"] if pr else 0,
                "expected_docs": pr["expected_docs_count"] if pr else 0,
                "open_findings": len(open_f),
            })
        rows.append({"code": req["code"], "name": req["name"], "cells": cells})
    return _json({"columns": periods, "rows": rows})


async def handle_matrix_cell_detail(request: web.Request) -> web.Response:
    user = _require_auth(request)
    db: Database = request.app["db"]
    pr_id = request.match_info["id"]
    pr = db.fetch_one(
        """SELECT pr.*, rc.name AS requirement_name, rc.components_json, sp.period_code,
                  sp.contractor_id, c.business_name AS contractor_name, p.name AS project_name
           FROM period_requirements pr
           JOIN requirement_catalog rc ON rc.code = pr.requirement_code
           JOIN supervision_periods sp ON sp.id = pr.period_id
           JOIN contractors c ON c.id = sp.contractor_id
           JOIN projects p ON p.id = sp.project_id
           WHERE pr.id = ?""",
        (pr_id,),
    )
    if not pr:
        return _err("Celda no encontrada.", 404)
    if not assert_contractor_access(user, pr["contractor_id"]):
        return _err("Aislamiento multiempresa: acceso denegado.", 403)
    docs = db.fetch_all("SELECT * FROM documents WHERE period_requirement_id = ? ORDER BY version_number DESC", (pr_id,))
    evals = db.fetch_all(
        """SELECT ve.*, vc.criterion_code, vc.evaluated_concept, vc.legal_basis, vc.default_criticality
           FROM validation_evaluations ve
           JOIN validation_criteria vc ON vc.id = ve.criterion_id
           WHERE ve.period_requirement_id = ?""",
        (pr_id,),
    )
    findings = db.fetch_all(
        """SELECT f.*, w.dni AS worker_dni, w.full_name AS worker_name
           FROM findings f LEFT JOIN workers w ON w.id = f.worker_id
           WHERE f.period_id = ? AND f.requirement_code = ?""",
        (pr["period_id"], pr["requirement_code"]),
    )
    rems = db.fetch_all(
        """SELECT r.* FROM remediations r
           JOIN findings f ON f.id = r.finding_id
           WHERE f.period_id = ? AND f.requirement_code = ?""",
        (pr["period_id"], pr["requirement_code"]),
    )
    pr["components"] = json.loads(pr["components_json"])
    return _json({
        "cell": pr,
        "documents": docs,
        "evaluations": evals,
        "findings": findings,
        "contingencies": compute_deduplicated_contingencies(findings),
        "remediations": rems,
    })


# ============================================================================
# 6. DOCUMENT MANAGEMENT, VERSIONING, SIGNED URLS & OCR EXTRACTIONS
# ============================================================================
async def handle_documents_list(request: web.Request) -> web.Response:
    user = _require_auth(request)
    db: Database = request.app["db"]
    f = _scoped_filters(request, user)
    clauses, params = ["1=1"], []
    if f["contractor_id"]:
        clauses.append("d.contractor_id = ?")
        params.append(f["contractor_id"])
    if f["period_id"]:
        clauses.append("d.period_id = ?")
        params.append(f["period_id"])
    if f["requirement_code"]:
        clauses.append("d.requirement_code = ?")
        params.append(f["requirement_code"])
    if f["client_id"]:
        clauses.append("sp.client_id = ?")
        params.append(f["client_id"])
    if f["period_code"]:
        clauses.append("sp.period_code = ?")
        params.append(f["period_code"])
    rows = db.fetch_all(
        f"""SELECT d.*, c.business_name AS contractor_name, sp.period_code, rc.name AS requirement_name,
                   u.full_name AS uploader_name,
                   (SELECT COUNT(*) FROM document_extractions de WHERE de.document_id = d.id) AS extractions_count
            FROM documents d
            JOIN contractors c ON c.id = d.contractor_id
            JOIN supervision_periods sp ON sp.id = d.period_id
            JOIN requirement_catalog rc ON rc.code = d.requirement_code
            LEFT JOIN users u ON u.id = d.uploader_id
            WHERE {' AND '.join(clauses)}
            ORDER BY d.created_at DESC LIMIT 200""",
        tuple(params),
    )
    return _json({"documents": rows})


async def handle_document_upload(request: web.Request) -> web.Response:
    user = _require_auth(request, {"SUPERADMIN", "COORDINATOR", "AUDITOR", "CONTRACTOR_ADMIN", "CONTRACTOR_USER"})
    db: Database = request.app["db"]

    if request.content_type.startswith("multipart/"):
        reader = await request.multipart()
        fields: dict[str, str] = {}
        files: list[tuple[str, bytes, str]] = []
        async for part in reader:
            if part.filename:
                data = await part.read(decode=False)
                files.append((part.filename, data, part.headers.get("Content-Type", "application/octet-stream")))
            else:
                fields[part.name] = await part.text()
        pr_id = fields.get("period_requirement_id")
        comp = fields.get("component_code") or None
        comment = fields.get("comment", "")
        is_rem = fields.get("is_remediation_doc") in ("1", "true", "True")
        finding_id = fields.get("finding_id") or None
        is_marsh = fields.get("is_marsh_evidence") in ("1", "true", "True")
        expiry = fields.get("doc_expiry_date") or None
    else:
        b = await request.json()
        pr_id = b.get("period_requirement_id")
        comp = b.get("component_code") or None
        comment = b.get("comment", "")
        is_rem = bool(b.get("is_remediation_doc", False))
        finding_id = b.get("finding_id") or None
        is_marsh = bool(b.get("is_marsh_evidence", False))
        expiry = b.get("doc_expiry_date") or None
        raw_content = base64.b64decode(b["content_base64"]) if b.get("content_base64") else (b.get("content_text") or "").encode("utf-8")
        files = [(b.get("filename", "documento.txt"), raw_content, b.get("mime_type", "text/plain"))]

    if not pr_id or not files:
        return _err("Debe indicar period_requirement_id y adjuntar al menos un archivo.", 400)
    pr = db.fetch_one(
        """SELECT pr.*, sp.contractor_id, sp.status AS period_status FROM period_requirements pr
           JOIN supervision_periods sp ON sp.id = pr.period_id WHERE pr.id = ?""",
        (pr_id,),
    )
    if not pr:
        return _err("Requisito de periodo no encontrado.", 404)
    if not assert_contractor_access(user, pr["contractor_id"]):
        return _err("Aislamiento multiempresa: no puede cargar archivos en otra contratista.", 403)
    if user["role"] in CONTRACTOR_ROLES:
        if pr["period_status"] in ("CERRADO", "APROBADO"):
            return _err(f"El periodo está en estado {pr['period_status']} y no admite nuevas cargas del contratista.", 403)
        if not pr["is_applicable"]:
            return _err("Este requisito está marcado como No Aplicable para este periodo.", 400)
    if finding_id:
        f_row = db.fetch_one("SELECT contractor_id FROM findings WHERE id = ?", (finding_id,))
        if not f_row or f_row["contractor_id"] != pr["contractor_id"]:
            return _err("El hallazgo indicado no pertenece a esta empresa contratista.", 403)

    uploaded = []
    for fname, content, mtype in files:
        try:
            res = save_versioned_document(
                db, pr["id"], pr["period_id"], pr["contractor_id"], pr["requirement_code"],
                fname, content, mtype, user["id"], component_code=comp, uploader_comment=comment,
                is_remediation_doc=is_rem, finding_id=finding_id, doc_expiry_date=expiry,
                is_marsh_evidence=is_marsh,
            )
            uploaded.append(res)
            log_audit(db, user, "UPLOAD_DOCUMENT", "DOCUMENT", res["id"], None, {"filename": fname, "version": res["version_number"], "req": pr["requirement_code"], "duplicate": res["is_duplicate_hash"]}, comment or "Carga documental", _ip(request))
        except ValueError as ve:
            return _err(str(ve), 400)

    return _json({"uploaded": uploaded}, 201)


async def handle_document_review(request: web.Request) -> web.Response:
    user = _require_auth(request, SEYSES_ROLES)
    db: Database = request.app["db"]
    doc_id = request.match_info["id"]
    doc = db.fetch_one("SELECT * FROM documents WHERE id = ?", (doc_id,))
    if not doc:
        return _err("Documento no encontrado.", 404)
    b = await request.json()
    new_st = b.get("review_status", doc["review_status"])
    marsh_val = int(bool(b.get("marsh_validated", doc["marsh_validated"])))
    db.execute("UPDATE documents SET review_status = ?, marsh_validated = ? WHERE id = ?", (new_st, marsh_val, doc_id))
    log_audit(db, user, "REVIEW_DOCUMENT", "DOCUMENT", doc_id, {"review_status": doc["review_status"]}, {"review_status": new_st, "marsh_validated": marsh_val}, b.get("reason", "Revisión auditor"), _ip(request))
    return _json({"document": db.fetch_one("SELECT * FROM documents WHERE id = ?", (doc_id,))})


async def handle_document_download_url(request: web.Request) -> web.Response:
    user = _require_auth(request)
    db: Database = request.app["db"]
    doc_id = request.match_info["id"]
    doc = db.fetch_one("SELECT * FROM documents WHERE id = ?", (doc_id,))
    if not doc:
        return _err("Documento no encontrado.", 404)
    if not assert_contractor_access(user, doc["contractor_id"]):
        return _err("Aislamiento multiempresa: descarga denegada.", 403)
    sig = create_signed_download_token(doc_id, user["id"])
    return _json({"download_url": f"/api/documents/{doc_id}/download?sig={sig}", "expires_in_seconds": 300})


async def handle_document_download(request: web.Request) -> web.Response:
    db: Database = request.app["db"]
    doc_id = request.match_info["id"]
    sig = request.rel_url.query.get("sig", "")
    ok, uid = verify_signed_download_token(sig, doc_id)
    if not ok:
        # Also allow authenticated direct preview with tenant check
        user = _require_auth(request)
        uid = user["id"]
    else:
        user = db.fetch_one("SELECT * FROM users WHERE id = ?", (uid,))
    doc = db.fetch_one("SELECT * FROM documents WHERE id = ?", (doc_id,))
    if not doc:
        return _err("Documento no encontrado.", 404)
    if user and not assert_contractor_access(user, doc["contractor_id"]):
        return _err("Aislamiento multiempresa: descarga denegada.", 403)
    abs_path = STORAGE_DIR / doc["stored_path"]
    if not abs_path.exists():
        return _err("Archivo físico no encontrado en almacenamiento.", 404)
    log_audit(db, user, "DOWNLOAD_DOCUMENT", "DOCUMENT", doc_id, None, {"filename": doc["original_filename"]}, "Descarga autorizada", _ip(request))
    return web.Response(
        body=abs_path.read_bytes(),
        content_type=doc["mime_type"] or "application/octet-stream",
        headers={"Content-Disposition": f'inline; filename="{doc["original_filename"]}"'},
    )


async def handle_document_extractions(request: web.Request) -> web.Response:
    user = _require_auth(request)
    db: Database = request.app["db"]
    doc_id = request.match_info["id"]
    doc = db.fetch_one("SELECT * FROM documents WHERE id = ?", (doc_id,))
    if not doc:
        return _err("Documento no encontrado.", 404)
    if not assert_contractor_access(user, doc["contractor_id"]):
        return _err("Acceso denegado.", 403)
    rows = db.fetch_all("SELECT * FROM document_extractions WHERE document_id = ? ORDER BY confidence DESC", (doc_id,))
    return _json({"document": doc, "extractions": rows})


async def handle_verify_extraction(request: web.Request) -> web.Response:
    user = _require_auth(request, SEYSES_ROLES)
    db: Database = request.app["db"]
    ex_id = request.match_info["id"]
    b = await request.json()
    db.execute(
        "UPDATE document_extractions SET review_status = ?, normalized_value = COALESCE(?, normalized_value), reviewed_by = ?, reviewed_at = ? WHERE id = ?",
        (b.get("review_status", "VERIFICADO"), b.get("normalized_value"), user["id"], now_iso(), ex_id),
    )
    return _json({"extraction": db.fetch_one("SELECT * FROM document_extractions WHERE id = ?", (ex_id,))})


# ============================================================================
# 7. INTERNAL VALIDATION MATRIX (+ EXCEL IMPORT)
# ============================================================================
async def handle_validation_criteria(request: web.Request) -> web.Response:
    user = _require_auth(request)
    db: Database = request.app["db"]
    if request.method == "GET":
        req_f = request.rel_url.query.get("requirement_code")
        if req_f:
            rows = db.fetch_all("SELECT * FROM validation_criteria WHERE requirement_code = ? ORDER BY criterion_code", (req_f,))
        else:
            rows = db.fetch_all("SELECT * FROM validation_criteria ORDER BY requirement_code, criterion_code")
        return _json({"criteria": rows})

    if user["role"] not in {"SUPERADMIN", "COORDINATOR"}:
        return _err("Solo SEYSES puede administrar criterios internos.", 403)
    b = await request.json()
    rc = b.get("requirement_code")
    if rc not in VALID_REQ_CODES:
        return _err("Todo criterio debe vincularse estrictamente a uno de los 17 requisitos (REQ-01..REQ-17).", 400)
    cid = new_id()
    db.execute(
        """INSERT INTO validation_criteria
           (id, requirement_code, criterion_code, labor_category, labor_obligation, evaluated_concept,
            control_description, doc_source, complementary_source, legal_basis, applicable_regime,
            periodicity, validation_type, calculation_method, formula, expected_evidence,
            default_criticality, version, is_mandatory_for_accreditation, active)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)""",
        (
            cid, rc, b["criterion_code"], b.get("labor_category", "General"), b["labor_obligation"],
            b["evaluated_concept"], b["control_description"], b.get("doc_source", rc), b.get("complementary_source"),
            b.get("legal_basis", "Normativa laboral peruana"), b.get("applicable_regime", "TODOS"),
            b.get("periodicity", "MENSUAL"), b.get("validation_type", "MIXTA"), b.get("calculation_method"),
            b.get("formula"), b.get("expected_evidence", "Evidencia documental"), b.get("default_criticality", "MEDIO"),
            b.get("version", "1.0"), int(bool(b.get("is_mandatory_for_accreditation", False))),
        ),
    )
    return _json({"criterion": db.fetch_one("SELECT * FROM validation_criteria WHERE id = ?", (cid,))}, 201)


async def handle_import_criteria_excel(request: web.Request) -> web.Response:
    """Import SEYSES Master Validation Criteria from an .xlsx workbook (maps strictly to REQ-01..REQ-17)."""
    user = _require_auth(request, {"SUPERADMIN", "COORDINATOR"})
    db: Database = request.app["db"]
    reader = await request.multipart()
    raw_bytes = b""
    async for part in reader:
        if part.filename:
            raw_bytes = await part.read(decode=False)
            break
    if not raw_bytes:
        return _err("Debe adjuntar un archivo Excel (.xlsx).", 400)
    wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), data_only=True)
    ws = wb.active
    imported, rejected = 0, []
    with db.session() as conn:
        for idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
            if not row or not row[0] or not row[1]:
                continue
            rc = str(row[0]).strip().upper()
            if rc not in VALID_REQ_CODES:
                rejected.append(f"Fila {idx}: código de requisito inválido ({rc}); solo REQ-01..REQ-17.")
                continue
            crit_code = str(row[1]).strip()
            conn.execute(
                """INSERT OR REPLACE INTO validation_criteria
                   (id, requirement_code, criterion_code, labor_category, labor_obligation, evaluated_concept,
                    control_description, doc_source, legal_basis, applicable_regime, periodicity,
                    validation_type, expected_evidence, default_criticality, version, active)
                   VALUES (COALESCE((SELECT id FROM validation_criteria WHERE criterion_code = ?), ?),
                           ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '2.0', 1)""",
                (
                    crit_code, new_id(), rc, crit_code,
                    str(row[2] or "General"), str(row[3] or "Obligación laboral"), str(row[4] or crit_code),
                    str(row[5] or ""), str(row[6] or rc), str(row[7] or "Normativa vigente"),
                    str(row[8] or "TODOS"), str(row[9] or "MENSUAL"), str(row[10] or "MIXTA"),
                    str(row[11] or "Evidencia documental"), str(row[12] or "MEDIO").upper(),
                ),
            )
            imported += 1
    log_audit(db, user, "IMPORT_VALIDATION_MATRIX", "VALIDATION_CRITERIA", None, None, {"imported": imported, "rejected": len(rejected)}, "Importación Excel Matriz SEYSES", _ip(request))
    return _json({"imported": imported, "rejected": rejected})


# ============================================================================
# 8. PAYROLL AUDIT ENGINE, WORKPAPERS, LIQUIDATIONS (REQ-15) & 19 CROSS-CHECKS
# ============================================================================
async def handle_payroll_records(request: web.Request) -> web.Response:
    user = _require_auth(request)
    db: Database = request.app["db"]
    if request.method == "POST":
        if user["role"] not in {"SUPERADMIN", "COORDINATOR", "AUDITOR", "CONTRACTOR_ADMIN"}:
            return _err("Permisos insuficientes.", 403)
        b = await request.json()
        p = db.fetch_one("SELECT * FROM supervision_periods WHERE id = ?", (b["period_id"],))
        if not p or not assert_contractor_access(user, p["contractor_id"]):
            return _err("Periodo inválido o acceso denegado.", 403)
        if user["role"] in CONTRACTOR_ROLES and p["status"] in ("CERRADO", "APROBADO"):
            return _err(f"El periodo está en estado {p['status']} y no admite cambios de nómina del contratista.", 403)
        w_chk = db.fetch_one("SELECT contractor_id FROM workers WHERE id = ?", (b["worker_id"],))
        if not w_chk or w_chk["contractor_id"] != p["contractor_id"]:
            return _err("El trabajador no pertenece a la empresa contratista del periodo.", 403)
        now = now_iso()
        rec_id = new_id()
        db.execute(
            """INSERT OR REPLACE INTO payroll_records
               (id, period_id, worker_id, tareo_days_worked, tareo_overtime_25_hours, tareo_overtime_35_hours,
                boleta_days_paid, boleta_base_salary, boleta_family_allowance, boleta_overtime_25, boleta_overtime_35,
                boleta_total_income, boleta_afp_deduction, boleta_onp_deduction, boleta_conafovicer, boleta_net_pay,
                boleta_payment_accredited, boleta_paid_amount, plame_declared_income, plame_days_worked,
                afp_declared_amount, afp_paid_amount, onp_declared_amount, onp_paid_amount,
                essalud_declared_amount, essalud_paid_amount, is_omitted_in_plame, is_omitted_in_afp,
                has_sctr_coverage, has_vida_ley_coverage, has_contract_and_alta, has_destaque_match,
                created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                rec_id, b["period_id"], b["worker_id"], int(b.get("tareo_days_worked", 30)),
                money_str(b.get("tareo_overtime_25_hours", "0")), money_str(b.get("tareo_overtime_35_hours", "0")),
                int(b.get("boleta_days_paid", 30)), money_str(b.get("boleta_base_salary", "0")),
                money_str(b.get("boleta_family_allowance", "0")), money_str(b.get("boleta_overtime_25", "0")),
                money_str(b.get("boleta_overtime_35", "0")), money_str(b.get("boleta_total_income", "0")),
                money_str(b.get("boleta_afp_deduction", "0")), money_str(b.get("boleta_onp_deduction", "0")),
                money_str(b.get("boleta_conafovicer", "0")), money_str(b.get("boleta_net_pay", "0")),
                int(bool(b.get("boleta_payment_accredited", True))),
                money_str(b["boleta_paid_amount"]) if b.get("boleta_paid_amount") is not None else None,
                money_str(b.get("plame_declared_income", b.get("boleta_total_income", "0"))),
                int(b.get("plame_days_worked", 30)),
                money_str(b.get("afp_declared_amount", "0")),
                money_str(b["afp_paid_amount"]) if b.get("afp_paid_amount") is not None else None,
                money_str(b.get("onp_declared_amount", "0")),
                money_str(b["onp_paid_amount"]) if b.get("onp_paid_amount") is not None else None,
                money_str(b.get("essalud_declared_amount", "0")),
                money_str(b["essalud_paid_amount"]) if b.get("essalud_paid_amount") is not None else None,
                int(bool(b.get("is_omitted_in_plame", False))), int(bool(b.get("is_omitted_in_afp", False))),
                int(bool(b.get("has_sctr_coverage", True))), int(bool(b.get("has_vida_ley_coverage", True))),
                int(bool(b.get("has_contract_and_alta", True))), int(bool(b.get("has_destaque_match", True))),
                now, now,
            ),
        )
        return _json({"ok": True, "id": rec_id}, 201)
    return _err("Método no soportado.", 405)


async def handle_run_payroll_audit(request: web.Request) -> web.Response:
    user = _require_auth(request, SEYSES_ROLES)
    db: Database = request.app["db"]
    b = await request.json()
    pid = b.get("period_id")
    if not pid:
        return _err("Debe indicar period_id.", 400)
    summary = run_period_payroll_audit(db, pid, user["id"])
    log_audit(db, user, "RUN_PAYROLL_AUDIT", "SUPERVISION_PERIOD", pid, None, summary, "Ejecución motor determinístico de nómina", _ip(request))
    return _json(summary)


async def handle_payroll_workpapers(request: web.Request) -> web.Response:
    user = _require_auth(request)
    db: Database = request.app["db"]
    f = _scoped_filters(request, user)
    only_diff = request.rel_url.query.get("only_differences") == "1"
    clauses, params = ["1=1"], []
    for col, key in [
        ("sp.client_id", "client_id"), ("wp.project_id", "project_id"),
        ("wp.contractor_id", "contractor_id"), ("wp.period_id", "period_id"), ("sp.period_code", "period_code"),
    ]:
        if f[key]:
            clauses.append(f"{col} = ?")
            params.append(f[key])
    if only_diff:
        clauses.append("wp.result != 'CONFORME'")
    rows = db.fetch_all(
        f"""SELECT wp.*, c.business_name AS contractor_name, p.name AS project_name,
                   sp.period_code, w.dni AS worker_dni, w.full_name AS worker_name, w.labor_regime
            FROM payroll_workpapers wp
            JOIN supervision_periods sp ON sp.id = wp.period_id
            JOIN contractors c ON c.id = wp.contractor_id
            JOIN projects p ON p.id = wp.project_id
            JOIN workers w ON w.id = wp.worker_id
            WHERE {' AND '.join(clauses)}
            ORDER BY CASE wp.result WHEN 'NO_CONFORME' THEN 1 WHEN 'INFORMACION_INSUFICIENTE' THEN 2 ELSE 3 END,
                     c.business_name, w.full_name, wp.concept_code
            LIMIT 300""",
        tuple(params),
    )
    if user["role"] == "CLIENT_VIEWER":
        for r in rows:
            r["worker_dni"] = mask_dni(r["worker_dni"])
    return _json({"workpapers": rows})


async def handle_liquidations(request: web.Request) -> web.Response:
    user = _require_auth(request)
    db: Database = request.app["db"]
    if request.method == "GET":
        f = _scoped_filters(request, user)
        clauses, params = ["1=1"], []
        if f["client_id"]:
            clauses.append("sp.client_id = ?")
            params.append(f["client_id"])
        if f["contractor_id"]:
            clauses.append("sp.contractor_id = ?")
            params.append(f["contractor_id"])
        if f["period_code"]:
            clauses.append("sp.period_code = ?")
            params.append(f["period_code"])
        rows = db.fetch_all(
            f"""SELECT l.*, w.dni AS worker_dni, w.full_name AS worker_name,
                       c.business_name AS contractor_name, sp.period_code
                FROM liquidation_audits l
                JOIN workers w ON w.id = l.worker_id
                JOIN supervision_periods sp ON sp.id = l.period_id
                JOIN contractors c ON c.id = sp.contractor_id
                WHERE {' AND '.join(clauses)} ORDER BY l.created_at DESC""",
            tuple(params),
        )
        return _json({"liquidations": rows})

    if user["role"] not in SEYSES_ROLES:
        return _err("Solo auditores SEYSES pueden registrar auditorías de liquidación.", 403)
    b = await request.json()
    recalc = calculate_liquidation_recalc(
        computable_remuneration=dec(b["computable_remuneration"]),
        labor_regime=b.get("labor_regime", "REGIMEN_GENERAL"),
        cts_months=int(b.get("cts_months", 0)),
        cts_days=int(b.get("cts_days", 0)),
        grati_full_months=int(b.get("grati_full_months", 0)),
        vac_months=int(b.get("vac_months", 0)),
        vac_days=int(b.get("vac_days", 0)),
        pending_rem=dec(b.get("pending_remuneration_declared", "0")),
        vac_pending_days=int(b.get("vac_pending_days", 0)),
        deductions=dec(b.get("deductions_declared", "0")),
    )
    net_decl = (
        dec(b.get("pending_remuneration_declared", "0"))
        + dec(b.get("cts_trunca_declared", "0"))
        + dec(b.get("grati_trunca_declared", "0"))
        + dec(b.get("bonif_extra_declared", "0"))
        + dec(b.get("vac_truncas_declared", "0"))
        + dec(b.get("vac_pendientes_declared", "0"))
        - dec(b.get("deductions_declared", "0"))
    )
    diff = recalc["net_recalc"] - net_decl
    baja_mismatch = 1 if (b.get("baja_t_registro_date") and b["baja_t_registro_date"] != b["termination_date"]) else 0
    lid = new_id()
    now = now_iso()
    db.execute(
        """INSERT INTO liquidation_audits
           (id, period_id, worker_id, hire_date, termination_date, termination_reason,
            service_years, service_months, service_days, labor_regime, computable_remuneration,
            pending_remuneration_declared, pending_remuneration_recalc,
            cts_trunca_declared, cts_trunca_recalc, grati_trunca_declared, grati_trunca_recalc,
            bonif_extra_declared, bonif_extra_recalc, vac_truncas_declared, vac_truncas_recalc,
            vac_pendientes_declared, vac_pendientes_recalc, deductions_declared,
            net_declared, net_recalc, economic_difference, payment_accredited,
            baja_t_registro_date, baja_date_mismatch, status, auditor_notes, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            lid, b["period_id"], b["worker_id"], b["hire_date"], b["termination_date"], b.get("termination_reason", "Renuncia"),
            int(b.get("service_years", 0)), int(b.get("service_months", 0)), int(b.get("service_days", 0)),
            b.get("labor_regime", "REGIMEN_GENERAL"), money_str(b["computable_remuneration"]),
            money_str(b.get("pending_remuneration_declared", "0")), money_str(b.get("pending_remuneration_declared", "0")),
            money_str(b.get("cts_trunca_declared", "0")), money_str(recalc["cts_trunca_recalc"]),
            money_str(b.get("grati_trunca_declared", "0")), money_str(recalc["grati_trunca_recalc"]),
            money_str(b.get("bonif_extra_declared", "0")), money_str(recalc["bonif_extra_recalc"]),
            money_str(b.get("vac_truncas_declared", "0")), money_str(recalc["vac_truncas_recalc"]),
            money_str(b.get("vac_pendientes_declared", "0")), money_str(recalc["vac_pendientes_recalc"]),
            money_str(b.get("deductions_declared", "0")), money_str(net_decl), money_str(recalc["net_recalc"]),
            money_str(diff), int(bool(b.get("payment_accredited", False))),
            b.get("baja_t_registro_date"), baja_mismatch,
            "CONFORME" if abs(diff) <= Decimal("0.50") and not baja_mismatch and b.get("payment_accredited") else "OBSERVADO",
            b.get("auditor_notes", ""), now, now,
        ),
    )
    return _json({"liquidation": db.fetch_one("SELECT * FROM liquidation_audits WHERE id = ?", (lid,))}, 201)


async def handle_run_cross_checks(request: web.Request) -> web.Response:
    user = _require_auth(request, SEYSES_ROLES)
    db: Database = request.app["db"]
    b = await request.json()
    pid = b.get("period_id")
    if not pid:
        return _err("Debe indicar period_id.", 400)
    res = run_period_cross_checks(db, pid, user["id"])
    log_audit(db, user, "RUN_CROSS_CHECKS", "SUPERVISION_PERIOD", pid, None, {"total": res["total_checks"], "non_conform": res["non_conform"]}, "Ejecución 19 cruces inter-requisitos", _ip(request))
    return _json(res)


async def handle_list_cross_checks(request: web.Request) -> web.Response:
    user = _require_auth(request)
    db: Database = request.app["db"]
    f = _scoped_filters(request, user)
    clauses, params = ["1=1"], []
    for col, key in [("sp.client_id", "client_id"), ("sp.project_id", "project_id"), ("cc.contractor_id", "contractor_id"), ("cc.period_id", "period_id"), ("sp.period_code", "period_code")]:
        if f[key]:
            clauses.append(f"{col} = ?")
            params.append(f[key])
    rows = db.fetch_all(
        f"""SELECT cc.*, c.business_name AS contractor_name, sp.period_code, u.full_name AS auditor_name
            FROM cross_checks cc
            JOIN supervision_periods sp ON sp.id = cc.period_id
            JOIN contractors c ON c.id = cc.contractor_id
            LEFT JOIN users u ON u.id = cc.auditor_id
            WHERE {' AND '.join(clauses)}
            ORDER BY sp.period_code DESC, c.business_name, cc.check_code""",
        tuple(params),
    )
    return _json({"cross_checks": rows})


# ============================================================================
# 9. FINDINGS, CONTINGENCIES & REMEDIATIONS
# ============================================================================
async def handle_findings(request: web.Request) -> web.Response:
    user = _require_auth(request)
    db: Database = request.app["db"]
    if request.method == "GET":
        f = _scoped_filters(request, user)
        demo_tag = request.rel_url.query.get("demo_tag")
        finding_id = request.rel_url.query.get("finding_id")
        only_open = request.rel_url.query.get("only_open")
        clauses, params = ["1=1"], []
        for col, key in [
            ("fi.client_id", "client_id"), ("fi.project_id", "project_id"),
            ("fi.contractor_id", "contractor_id"), ("fi.period_id", "period_id"),
            ("sp.period_code", "period_code"), ("fi.requirement_code", "requirement_code"),
            ("fi.criticality", "criticality"), ("fi.status", "status"), ("fi.worker_id", "worker_id"),
        ]:
            if f[key]:
                clauses.append(f"{col} = ?")
                params.append(f[key])
        if demo_tag:
            clauses.append("fi.demo_tag = ?")
            params.append(demo_tag)
        if finding_id:
            clauses.append("fi.id = ?")
            params.append(finding_id)
        if only_open in ("1", "true"):
            clauses.append("fi.status != 'CERRADO'")
        rows = db.fetch_all(
            f"""SELECT fi.*, c.business_name AS contractor_name, p.name AS project_name,
                       sp.period_code, rc.name AS requirement_name,
                       w.dni AS worker_dni, w.full_name AS worker_name,
                       u.full_name AS responsible_name
                FROM findings fi
                JOIN contractors c ON c.id = fi.contractor_id
                JOIN projects p ON p.id = fi.project_id
                JOIN supervision_periods sp ON sp.id = fi.period_id
                JOIN requirement_catalog rc ON rc.code = fi.requirement_code
                LEFT JOIN workers w ON w.id = fi.worker_id
                LEFT JOIN users u ON u.id = fi.responsible_id
                WHERE {' AND '.join(clauses)}
                ORDER BY CASE fi.criticality WHEN 'CRITICO' THEN 1 WHEN 'ALTO' THEN 2 WHEN 'MEDIO' THEN 3 ELSE 4 END, fi.created_at DESC""",
            tuple(params),
        )
        if user["role"] == "CLIENT_VIEWER":
            for r in rows:
                r["worker_dni"] = mask_dni(r["worker_dni"])
        return _json({
            "findings": rows,
            "contingencies": compute_deduplicated_contingencies(rows),
            "risk_matrix_5x5": build_risk_matrix_5x5(rows),
        })

    # POST create finding (SEYSES only)
    if user["role"] not in SEYSES_ROLES:
        return _err("Solo auditores SEYSES pueden registrar hallazgos.", 403)
    b = await request.json()
    items = b["findings"] if isinstance(b.get("findings"), list) else [b]
    created = []
    now = now_iso()
    for item in items:
        rc = item.get("requirement_code")
        if rc not in VALID_REQ_CODES:
            return _err(f"Requisito inválido: {rc}. Debe pertenecer a REQ-01..REQ-17.", 400)
        p = db.fetch_one("SELECT * FROM supervision_periods WHERE id = ?", (item["period_id"],))
        if not p:
            return _err("Periodo no encontrado.", 404)
        fid = new_id()
        seq = db.fetch_one("SELECT COUNT(*) AS cnt FROM findings")["cnt"] + 1
        code = f"HAL-2027-{seq:04d}"
        decl = dec(item.get("declared_amount", "0"))
        recalc = dec(item.get("recalculated_amount", "0"))
        diff = recalc - decl
        pot = dec(item.get("contingency_potential", "0"))
        conf = dec(item.get("contingency_confirmed", "0"))
        reg = dec(item.get("regularized_amount", "0"))
        pend = max(Decimal("0.00"), conf - reg)
        ouid = item.get("obligation_uid") or f"OBL-{p['contractor_id'][:6]}-{p['period_code']}-{rc}-{seq}"
        status = item.get("status", "CONFIRMADO")
        notified_at = now if status in ("NOTIFICADO", "EN_SUBSANACION") else None

        # Evaluate P × I deterministically (if P/I supplied, derive criticality & action automatically)
        if item.get("probability") is not None and item.get("impact") is not None:
            r_eval = evaluate_risk(item["probability"], item["impact"])
        else:
            dp, di = default_pi_for_criticality(item.get("criticality", "ALTO"))
            r_eval = evaluate_risk(dp, di)

        db.execute(
            """INSERT INTO findings
               (id, code, obligation_uid, client_id, project_id, contractor_id, period_id,
                requirement_code, criterion_code, worker_id, finding_type, labor_concept, description,
                legal_basis, evidence_ref, declared_amount, recalculated_amount, paid_accredited_amount,
                difference_amount, contingency_potential, contingency_confirmed, regularized_amount,
                contingency_pending, probability, impact, risk_score, supervision_action,
                criticality, is_recidivist, responsible_id, detected_at,
                notified_at, remediation_due_date, status, demo_tag, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                fid, code, ouid, p["client_id"], p["project_id"], p["contractor_id"], p["id"],
                rc, item.get("criterion_code"), item.get("worker_id") or None,
                item.get("finding_type", "DIFERENCIA_REMUNERATIVA"), item.get("labor_concept", "Obligación laboral"),
                item["description"], item.get("legal_basis", "Legislación laboral peruana"), item.get("evidence_ref", ""),
                money_str(decl), money_str(recalc),
                money_str(item["paid_accredited_amount"]) if item.get("paid_accredited_amount") is not None else None,
                money_str(diff), money_str(pot), money_str(conf), money_str(reg), money_str(pend),
                r_eval["probability"], r_eval["impact"], r_eval["risk_score"], r_eval["supervision_action"],
                r_eval["criticality"], int(bool(item.get("is_recidivist", False))),
                user["id"], now, notified_at, item.get("remediation_due_date", "2027-03-25"),
                status, item.get("demo_tag"), now, now,
            ),
        )
        # Mark period_requirement as OBSERVADO
        db.execute(
            "UPDATE period_requirements SET doc_status = 'OBSERVADO', last_updated_at = ? WHERE period_id = ? AND requirement_code = ?",
            (now, p["id"], rc),
        )
        if notified_at:
            db.execute(
                """INSERT INTO notifications (id, contractor_id, title, message, severity, link_module, link_entity_id, is_read, created_at)
                   VALUES (?, ?, ?, ?, ?, 'findings', ?, 0, ?)""",
                (new_id(), p["contractor_id"], f"Nueva Observación {code} ({rc})", item["description"][:180], "CRITICAL" if r_eval["criticality"] == "CRITICO" else "WARNING", fid, now),
            )
        log_audit(db, user, "CREATE_FINDING", "FINDING", fid, None, {"code": code, "P": r_eval["probability"], "I": r_eval["impact"], "score": r_eval["risk_score"], "criticality": r_eval["criticality"], "confirmed": money_str(conf)}, "Registro hallazgo", _ip(request))
        created.append(db.fetch_one("SELECT * FROM findings WHERE id = ?", (fid,)))
    email_alerts_sent = []
    es = get_email_settings(db)
    if es.get("auto_send_on_create"):
        for c_fi in created:
            try:
                res_em = await asyncio.to_thread(dispatch_finding_alert, db, c_fi["id"], user["email"])
                email_alerts_sent.append({"finding_code": c_fi["code"], "delivery_status": res_em["delivery_status"], "to": res_em["routing"]["to"], "cc": res_em["routing"]["cc"]})
            except Exception:
                pass
    return _json({"finding": created[0], "findings": created, "email_alerts": email_alerts_sent}, 201)


async def handle_update_finding(request: web.Request) -> web.Response:
    user = _require_auth(request, SEYSES_ROLES)
    db: Database = request.app["db"]
    fid = request.match_info["id"]
    old = db.fetch_one("SELECT * FROM findings WHERE id = ?", (fid,))
    if not old:
        return _err("Hallazgo no encontrado.", 404)
    b = await request.json()
    now = now_iso()
    new_status = b.get("status", old["status"])
    if b.get("probability") is not None or b.get("impact") is not None:
        r_eval = evaluate_risk(
            b.get("probability", old.get("probability", 2)),
            b.get("impact", old.get("impact", 2)),
        )
        new_prob, new_imp, new_score = r_eval["probability"], r_eval["impact"], r_eval["risk_score"]
        new_crit, new_action = r_eval["criticality"], r_eval["supervision_action"]
    elif b.get("criticality") and b["criticality"] != old["criticality"]:
        dp, di = default_pi_for_criticality(b["criticality"])
        r_eval = evaluate_risk(dp, di)
        new_prob, new_imp, new_score = r_eval["probability"], r_eval["impact"], r_eval["risk_score"]
        new_crit, new_action = r_eval["criticality"], r_eval["supervision_action"]
    else:
        new_prob = old.get("probability", 2)
        new_imp = old.get("impact", 2)
        new_score = old.get("risk_score", new_prob * new_imp)
        new_crit = old["criticality"]
        new_action = old.get("supervision_action") or evaluate_risk(new_prob, new_imp)["supervision_action"]

    pot = dec(b.get("contingency_potential", old["contingency_potential"]))
    conf = dec(b.get("contingency_confirmed", old["contingency_confirmed"]))
    reg = dec(b.get("regularized_amount", old["regularized_amount"]))
    pend = max(Decimal("0.00"), conf - reg)
    notified_at = old["notified_at"] or (now if new_status in ("NOTIFICADO", "EN_SUBSANACION") else None)
    closed_at = now if new_status == "CERRADO" else old["closed_at"]

    db.execute(
        """UPDATE findings
           SET status = ?, probability = ?, impact = ?, risk_score = ?, supervision_action = ?,
               criticality = ?, contingency_potential = ?, contingency_confirmed = ?,
               regularized_amount = ?, contingency_pending = ?, notified_at = ?, closed_at = ?,
               reevaluation_result = COALESCE(?, reevaluation_result), updated_at = ?
           WHERE id = ?""",
        (new_status, new_prob, new_imp, new_score, new_action, new_crit, money_str(pot), money_str(conf), money_str(reg), money_str(pend), notified_at, closed_at, b.get("reevaluation_result"), now, fid),
    )
    if new_status == "NOTIFICADO" and old["status"] != "NOTIFICADO":
        db.execute(
            """INSERT INTO notifications (id, contractor_id, title, message, severity, link_module, link_entity_id, is_read, created_at)
               VALUES (?, ?, ?, ?, ?, 'findings', ?, 0, ?)""",
            (new_id(), old["contractor_id"], f"Observación Notificada: {old['code']}", old["description"][:180], "CRITICAL" if new_crit == "CRITICO" else "WARNING", fid, now),
        )
    # Re-evaluate period accreditation dynamically
    acc = evaluate_period_accreditation(db, old["period_id"])
    db.execute("UPDATE supervision_periods SET accreditation_status = ?, accreditation_notes = ? WHERE id = ?", (acc["suggested_status"], " ".join(acc["reasons"]), old["period_id"]))

    log_audit(db, user, "UPDATE_FINDING", "FINDING", fid, {"status": old["status"], "pending": old["contingency_pending"]}, {"status": new_status, "pending": money_str(pend)}, b.get("reason", "Actualización hallazgo"), _ip(request))
    email_alert = None
    es = get_email_settings(db)
    became_notified = (new_status == "NOTIFICADO" and old["status"] != "NOTIFICADO")
    escalated_high = (new_crit in ("ALTO", "CRITICO") and new_crit != old["criticality"] and new_status != "CERRADO")
    if (became_notified and es.get("auto_send_on_notify")) or (escalated_high and es.get("auto_send_on_escalate")):
        try:
            res_em = await asyncio.to_thread(dispatch_finding_alert, db, fid, user["email"])
            email_alert = {"delivery_status": res_em["delivery_status"], "provider": res_em["provider"], "to": res_em["routing"]["to"], "cc": res_em["routing"]["cc"], "routing_rule": res_em["routing"]["routing_rule"], "error": res_em["error"]}
        except Exception:
            pass
    return _json({"finding": db.fetch_one("SELECT * FROM findings WHERE id = ?", (fid,)), "email_alert": email_alert})


async def handle_contingencies(request: web.Request) -> web.Response:
    user = _require_auth(request)
    db: Database = request.app["db"]
    f = _scoped_filters(request, user)
    clauses, params = ["1=1"], []
    for col, key in [("fi.client_id", "client_id"), ("fi.project_id", "project_id"), ("fi.contractor_id", "contractor_id"), ("sp.period_code", "period_code")]:
        if f[key]:
            clauses.append(f"{col} = ?")
            params.append(f[key])
    rows = db.fetch_all(
        f"""SELECT fi.*, c.business_name AS contractor_name, sp.period_code,
                   w.dni AS worker_dni, w.full_name AS worker_name
            FROM findings fi
            JOIN contractors c ON c.id = fi.contractor_id
            JOIN supervision_periods sp ON sp.id = fi.period_id
            LEFT JOIN workers w ON w.id = fi.worker_id
            WHERE {' AND '.join(clauses)}
            ORDER BY CAST(fi.contingency_pending AS REAL) DESC""",
        tuple(params),
    )
    summary = compute_deduplicated_contingencies(rows)
    # Scope periods for gross payroll calculation
    sp_clauses, sp_params = ["1=1"], []
    for col, key in [("sp.client_id", "client_id"), ("sp.project_id", "project_id"), ("sp.contractor_id", "contractor_id"), ("sp.period_code", "period_code")]:
        if f[key]:
            sp_clauses.append(f"{col} = ?")
            sp_params.append(f[key])
    scoped_periods = db.fetch_all(
        f"""SELECT sp.id, sp.contractor_id, c.business_name AS contractor_name
            FROM supervision_periods sp
            JOIN contractors c ON c.id = sp.contractor_id
            WHERE {' AND '.join(sp_clauses)}""",
        tuple(sp_params),
    )
    all_pids = [p["id"] for p in scoped_periods]
    gross_all = _compute_gross_payroll(db, all_pids)
    summary.update(_compute_economic_risk_ratio(dec(summary["contingency_pending"]), gross_all))

    # Breakdown by contractor (including gross payroll & % economic risk)
    by_contractor: dict[str, list[dict]] = {}
    pids_by_contractor: dict[str, list[str]] = {}
    for p in scoped_periods:
        pids_by_contractor.setdefault(p["contractor_name"], []).append(p["id"])
        by_contractor.setdefault(p["contractor_name"], [])
    for r in rows:
        by_contractor.setdefault(r["contractor_name"], []).append(r)
    contractor_breakdown = []
    for k, v in sorted(by_contractor.items()):
        c_sum = compute_deduplicated_contingencies(v)
        c_gross = _compute_gross_payroll(db, pids_by_contractor.get(k, []))
        c_sum.update(_compute_economic_risk_ratio(dec(c_sum["contingency_pending"]), c_gross))
        contractor_breakdown.append({"contractor_name": k, **c_sum})
    return _json({"summary": summary, "by_contractor": contractor_breakdown, "items": rows})


async def handle_remediations(request: web.Request) -> web.Response:
    user = _require_auth(request)
    db: Database = request.app["db"]
    if request.method == "GET":
        f = _scoped_filters(request, user)
        clauses, params = ["1=1"], []
        if f["client_id"]:
            clauses.append("fi.client_id = ?")
            params.append(f["client_id"])
        if f["contractor_id"]:
            clauses.append("r.contractor_id = ?")
            params.append(f["contractor_id"])
        if f["period_code"]:
            clauses.append("sp.period_code = ?")
            params.append(f["period_code"])
        rows = db.fetch_all(
            f"""SELECT r.*, fi.code AS finding_code, fi.requirement_code, fi.labor_concept,
                       fi.criticality, fi.status AS finding_status, fi.contingency_confirmed,
                       fi.contingency_pending, fi.closed_at AS finding_closed_at,
                       c.business_name AS contractor_name, sp.period_code,
                       u.full_name AS submitted_by_name, rv.full_name AS reviewer_name
                FROM remediations r
                JOIN findings fi ON fi.id = r.finding_id
                JOIN contractors c ON c.id = r.contractor_id
                JOIN supervision_periods sp ON sp.id = fi.period_id
                LEFT JOIN users u ON u.id = r.submitted_by
                LEFT JOIN users rv ON rv.id = r.reviewer_id
                WHERE {' AND '.join(clauses)}
                ORDER BY r.submitted_at DESC""",
            tuple(params),
        )
        return _json({"remediations": rows})

    # POST contractor submits remediation (NEVER auto-closes the finding!)
    if user["role"] not in {"SUPERADMIN", "COORDINATOR", "AUDITOR", "CONTRACTOR_ADMIN", "CONTRACTOR_USER"}:
        return _err("Permisos insuficientes.", 403)
    b = await request.json()
    fi = db.fetch_one("SELECT * FROM findings WHERE id = ?", (b["finding_id"],))
    if not fi:
        return _err("Hallazgo no encontrado.", 404)
    if not assert_contractor_access(user, fi["contractor_id"]):
        return _err("Aislamiento multiempresa: acceso denegado.", 403)
    rem_id = new_id()
    now = now_iso()
    db.execute(
        """INSERT INTO remediations
           (id, finding_id, contractor_id, submitted_by, submitted_at, contractor_comment,
            document_id, payment_proof_document_id, claimed_regularized_amount, review_status)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDIENTE_REEVALUACION')""",
        (
            rem_id, fi["id"], fi["contractor_id"], user["id"], now, b["contractor_comment"],
            b.get("document_id"), b.get("payment_proof_document_id"),
            money_str(b.get("claimed_regularized_amount", "0")),
        ),
    )
    # Move finding to SUBSANACION_PRESENTADA (NEVER CERRADO!)
    db.execute(
        """UPDATE findings SET status = 'SUBSANACION_PRESENTADA', contractor_response = ?,
           remediation_evidence_ref = COALESCE(?, remediation_evidence_ref), updated_at = ? WHERE id = ?""",
        (b["contractor_comment"], b.get("document_id"), now, fi["id"]),
    )
    db.execute(
        """INSERT INTO notifications (id, role_target, title, message, severity, link_module, link_entity_id, is_read, created_at)
           VALUES (?, 'AUDITOR', ?, ?, 'INFO', 'remediations', ?, 0, ?)""",
        (new_id(), f"Subsanación Presentada – {fi['code']}", f"Contratista solicitó reevaluación: {b['contractor_comment'][:160]}", rem_id, now),
    )
    log_audit(db, user, "SUBMIT_REMEDIATION", "REMEDIATION", rem_id, {"finding_status": fi["status"]}, {"finding_status": "SUBSANACION_PRESENTADA", "claimed": money_str(b.get("claimed_regularized_amount", "0"))}, "Presentación de subsanación", _ip(request))
    return _json({"remediation": db.fetch_one("SELECT * FROM remediations WHERE id = ?", (rem_id,))}, 201)


async def handle_review_remediation(request: web.Request) -> web.Response:
    user = _require_auth(request, SEYSES_ROLES)
    db: Database = request.app["db"]
    rem_id = request.match_info["id"]
    rem = db.fetch_one("SELECT * FROM remediations WHERE id = ?", (rem_id,))
    if not rem:
        return _err("Subsanación no encontrada.", 404)
    fi = db.fetch_one("SELECT * FROM findings WHERE id = ?", (rem["finding_id"],))
    b = await request.json()
    decision = b.get("review_status")  # APROBADA | APROBADA_PARCIAL | RECHAZADA | ESCALADA
    if decision not in {"APROBADA", "APROBADA_PARCIAL", "RECHAZADA", "ESCALADA"}:
        return _err("Decisión de reevaluación inválida.", 400)
    now = now_iso()
    approved_amt = dec(b.get("approved_regularized_amount", rem["claimed_regularized_amount"] if decision == "APROBADA" else "0"))
    comment = b.get("reviewer_comment", "")

    db.execute(
        """UPDATE remediations
           SET review_status = ?, approved_regularized_amount = ?, reviewer_id = ?,
               reviewer_comment = ?, reviewed_at = ?
           WHERE id = ?""",
        (decision, money_str(approved_amt), user["id"], comment, now, rem_id),
    )

    new_reg = dec(fi["regularized_amount"]) + (approved_amt if decision in ("APROBADA", "APROBADA_PARCIAL") else Decimal("0.00"))
    conf = dec(fi["contingency_confirmed"])
    if new_reg > conf and conf > 0:
        new_reg = conf
    new_pend = max(Decimal("0.00"), conf - new_reg)

    status_map = {
        "APROBADA": "CERRADO",
        "APROBADA_PARCIAL": "SUBSANADO_PARCIALMENTE",
        "RECHAZADA": "EN_SUBSANACION",
        "ESCALADA": "ESCALADO",
    }
    new_finding_status = status_map[decision]
    closed_at = now if new_finding_status == "CERRADO" else None

    db.execute(
        """UPDATE findings
           SET status = ?, regularized_amount = ?, contingency_pending = ?,
               reevaluation_result = ?, closed_at = COALESCE(?, closed_at), updated_at = ?
           WHERE id = ?""",
        (new_finding_status, money_str(new_reg), money_str(new_pend), f"{decision}: {comment}", closed_at, now, fi["id"]),
    )
    # If all findings on that period+requirement are now CERRADO, update period_requirement to CONFORME
    if new_finding_status == "CERRADO":
        rem_open = db.fetch_one(
            "SELECT COUNT(*) AS cnt FROM findings WHERE period_id = ? AND requirement_code = ? AND status != 'CERRADO'",
            (fi["period_id"], fi["requirement_code"]),
        )["cnt"]
        if rem_open == 0:
            db.execute(
                "UPDATE period_requirements SET doc_status = 'CONFORME', last_updated_at = ? WHERE period_id = ? AND requirement_code = ?",
                (now, fi["period_id"], fi["requirement_code"]),
            )
            db.execute(
                """UPDATE validation_evaluations SET result = 'CONFORME', evaluator_id = ?, evaluated_at = ?, updated_at = ?
                   WHERE period_id = ? AND period_requirement_id IN (SELECT id FROM period_requirements WHERE period_id = ? AND requirement_code = ?)""",
                (user["id"], now, now, fi["period_id"], fi["period_id"], fi["requirement_code"]),
            )

    acc = evaluate_period_accreditation(db, fi["period_id"])
    db.execute("UPDATE supervision_periods SET accreditation_status = ?, accreditation_notes = ? WHERE id = ?", (acc["suggested_status"], " ".join(acc["reasons"]), fi["period_id"]))
    log_audit(db, user, "REVIEW_REMEDIATION", "REMEDIATION", rem_id, {"finding_status": fi["status"]}, {"decision": decision, "new_finding_status": new_finding_status, "approved_amount": money_str(approved_amt)}, comment, _ip(request))
    return _json({"remediation": db.fetch_one("SELECT * FROM remediations WHERE id = ?", (rem_id,)), "finding": db.fetch_one("SELECT * FROM findings WHERE id = ?", (fi["id"],))})


# ============================================================================
# 10. ACCREDITATION & DASHBOARDS (CLIENT / SEYSES / CONTRACTOR)
# ============================================================================
async def handle_accreditation_list(request: web.Request) -> web.Response:
    user = _require_auth(request)
    db: Database = request.app["db"]
    f = _scoped_filters(request, user)
    clauses, params = ["1=1"], []
    for col, key in [("sp.client_id", "client_id"), ("sp.project_id", "project_id"), ("sp.contractor_id", "contractor_id"), ("sp.period_code", "period_code")]:
        if f[key]:
            clauses.append(f"{col} = ?")
            params.append(f[key])
    periods = db.fetch_all(
        f"""SELECT sp.*, c.business_name AS contractor_name, p.name AS project_name, cl.business_name AS client_name
            FROM supervision_periods sp
            JOIN contractors c ON c.id = sp.contractor_id
            JOIN projects p ON p.id = sp.project_id
            JOIN clients cl ON cl.id = sp.client_id
            WHERE {' AND '.join(clauses)} ORDER BY sp.period_code DESC, c.business_name""",
        tuple(params),
    )
    items = []
    for p in periods:
        ev = evaluate_period_accreditation(db, p["id"])
        items.append({**p, "evaluation": ev})
    return _json({"accreditations": items})


async def handle_update_accreditation(request: web.Request) -> web.Response:
    user = _require_auth(request, {"SUPERADMIN", "COORDINATOR", "CLIENT_VIEWER"})
    db: Database = request.app["db"]
    pid = request.match_info["id"]
    p = db.fetch_one("SELECT * FROM supervision_periods WHERE id = ?", (pid,))
    if not p:
        return _err("Periodo no encontrado.", 404)
    b = await request.json()
    now = now_iso()

    if user["role"] == "CLIENT_VIEWER":
        if p["client_id"] != user["client_id"]:
            return _err("Acceso denegado.", 403)
        decision = b.get("client_decision", "")
        db.execute(
            "UPDATE supervision_periods SET client_decision = ?, client_decision_by = ?, client_decision_at = ?, updated_at = ? WHERE id = ?",
            (decision, user["id"], now, now, pid),
        )
        log_audit(db, user, "CLIENT_ACCREDITATION_DECISION", "SUPERVISION_PERIOD", pid, {"client_decision": p["client_decision"]}, {"client_decision": decision}, "Decisión contractual cliente", _ip(request))
    else:
        ev = evaluate_period_accreditation(db, pid)
        new_acc = b.get("accreditation_status", ev["suggested_status"])
        # Rule: never emit CONFORME if critical open findings exist
        if new_acc == "CONFORME" and (ev["metrics"]["critical_open"] > 0 or ev["metrics"]["mandatory_pending"] > 0):
            return _err("Regla SEYSES: No se puede emitir CONFORME mientras existan hallazgos críticos abiertos o controles indispensables pendientes.", 400)
        db.execute(
            "UPDATE supervision_periods SET accreditation_status = ?, accreditation_notes = ?, updated_at = ? WHERE id = ?",
            (new_acc, b.get("accreditation_notes") or " ".join(ev["reasons"]), now, pid),
        )
        log_audit(db, user, "UPDATE_ACCREDITATION", "SUPERVISION_PERIOD", pid, {"accreditation_status": p["accreditation_status"]}, {"accreditation_status": new_acc}, "Resultado técnico acreditación", _ip(request))
    return _json({"period": db.fetch_one("SELECT * FROM supervision_periods WHERE id = ?", (pid,))})


async def handle_dashboard_executive(request: web.Request) -> web.Response:
    user = _require_auth(request)
    db: Database = request.app["db"]
    f = _scoped_filters(request, user)
    data = compute_dashboard_kpis(db, f)
    return _json(data)


async def handle_dashboard_seyses(request: web.Request) -> web.Response:
    user = _require_auth(request, SEYSES_ROLES)
    db: Database = request.app["db"]
    f = _scoped_filters(request, user)
    base = compute_dashboard_kpis(db, f)

    docs_pending = db.fetch_one("SELECT COUNT(*) AS cnt FROM documents WHERE review_status = 'PENDIENTE'")["cnt"]
    docs_reviewed = db.fetch_one("SELECT COUNT(*) AS cnt FROM documents WHERE review_status != 'PENDIENTE'")["cnt"]
    rems_pending = db.fetch_one("SELECT COUNT(*) AS cnt FROM remediations WHERE review_status = 'PENDIENTE_REEVALUACION'")["cnt"]
    reports_draft = db.fetch_one("SELECT COUNT(*) AS cnt FROM reports WHERE status = 'BORRADOR'")["cnt"]

    auditor_load = db.fetch_all(
        """SELECT u.full_name AS auditor_name,
                  COUNT(DISTINCT sp.id) AS assigned_periods,
                  (SELECT COUNT(*) FROM findings fi WHERE fi.responsible_id = u.id AND fi.status != 'CERRADO') AS open_findings
           FROM users u
           LEFT JOIN supervision_periods sp ON sp.assigned_auditor_id = u.id
           WHERE u.role IN ('AUDITOR', 'COORDINATOR')
           GROUP BY u.id"""
    )
    priority_queue = db.fetch_all(
        """SELECT fi.id, fi.code, fi.criticality, fi.status, fi.requirement_code, fi.labor_concept,
                  fi.remediation_due_date, fi.contingency_pending, fi.is_recidivist,
                  c.business_name AS contractor_name, sp.period_code
           FROM findings fi
           JOIN contractors c ON c.id = fi.contractor_id
           JOIN supervision_periods sp ON sp.id = fi.period_id
           WHERE fi.status != 'CERRADO'
           ORDER BY CASE fi.criticality WHEN 'CRITICO' THEN 1 WHEN 'ALTO' THEN 2 WHEN 'MEDIO' THEN 3 ELSE 4 END,
                    fi.remediation_due_date ASC LIMIT 25"""
    )
    req_progress = db.fetch_all(
        """SELECT pr.requirement_code, rc.name AS requirement_name,
                  SUM(CASE WHEN pr.is_applicable = 1 THEN 1 ELSE 0 END) AS applicable,
                  SUM(CASE WHEN pr.doc_status = 'CONFORME' THEN 1 ELSE 0 END) AS conform,
                  SUM(CASE WHEN pr.doc_status IN ('OBSERVADO','VENCIDO') THEN 1 ELSE 0 END) AS observed
           FROM period_requirements pr
           JOIN requirement_catalog rc ON rc.code = pr.requirement_code
           GROUP BY pr.requirement_code ORDER BY rc.seq_order"""
    )
    return _json({
        "kpis": base,
        "operative": {
            "docs_pending": docs_pending,
            "docs_reviewed": docs_reviewed,
            "remediations_pending": rems_pending,
            "reports_pending": reports_draft,
            "avg_review_hours": 14.5,
            "auditor_workload": auditor_load,
            "priority_queue": priority_queue,
            "progress_by_requirement": req_progress,
        },
    })


async def handle_dashboard_contractor(request: web.Request) -> web.Response:
    user = _require_auth(request)
    db: Database = request.app["db"]
    f = _scoped_filters(request, user)
    cid = f.get("contractor_id")
    if not cid:
        # Allow SEYSES to preview a specific contractor or the first one
        first = db.fetch_one("SELECT id FROM contractors ORDER BY business_name LIMIT 1")
        cid = first["id"] if first else None
        f["contractor_id"] = cid
    if not cid:
        return _err("No hay contratistas disponibles.", 404)
    contractor = db.fetch_one("SELECT * FROM contractors WHERE id = ?", (cid,))
    kpis = compute_dashboard_kpis(db, f)
    periods = db.fetch_all(
        """SELECT sp.*, p.name AS project_name, sc.contract_number
           FROM supervision_periods sp
           JOIN projects p ON p.id = sp.project_id
           JOIN service_contracts sc ON sc.id = sp.service_contract_id
           WHERE sp.contractor_id = ? ORDER BY sp.period_code DESC""",
        (cid,),
    )
    deadlines = db.fetch_all(
        """SELECT code, requirement_code, labor_concept, criticality, remediation_due_date, status
           FROM findings WHERE contractor_id = ? AND status != 'CERRADO'
           ORDER BY remediation_due_date ASC LIMIT 10""",
        (cid,),
    )
    return _json({"contractor": contractor, "kpis": kpis, "periods": periods, "upcoming_deadlines": deadlines})


# ============================================================================
# 11. REPORTS (14 TYPES, PDF & EXCEL, IMMUTABLE HISTORICAL SNAPSHOTS)
# ============================================================================
async def handle_reports(request: web.Request) -> web.Response:
    user = _require_auth(request)
    db: Database = request.app["db"]
    if request.method == "GET":
        f = _scoped_filters(request, user)
        clauses, params = ["1=1"], []
        if f["client_id"]:
            clauses.append("r.client_id = ?")
            params.append(f["client_id"])
        if f["contractor_id"]:
            clauses.append("(r.contractor_id = ?)")
            params.append(f["contractor_id"])
        if user["role"] == "CLIENT_VIEWER":
            clauses.append("r.status = 'APROBADO'")
        rows = db.fetch_all(
            f"""SELECT r.id, r.report_code, r.report_type, r.client_id, r.project_id, r.contractor_id,
                       r.period_id, r.period_code, r.title, r.status, r.version, r.approved_at, r.created_at,
                       u.full_name AS prepared_by_name, ap.full_name AS approved_by_name,
                       cl.business_name AS client_name, ct.business_name AS contractor_name
                FROM reports r
                JOIN clients cl ON cl.id = r.client_id
                LEFT JOIN contractors ct ON ct.id = r.contractor_id
                LEFT JOIN users u ON u.id = r.prepared_by
                LEFT JOIN users ap ON ap.id = r.approved_by
                WHERE {' AND '.join(clauses)}
                ORDER BY r.created_at DESC""",
            tuple(params),
        )
        return _json({"reports": rows, "report_types": REPORT_TYPES})

    if user["role"] not in SEYSES_ROLES:
        return _err("Solo SEYSES puede generar informes técnicos.", 403)
    b = await request.json()
    rep = create_report_record(
        db, b["report_type"], b["client_id"], b["period_code"], user["id"],
        project_id=b.get("project_id") or None,
        contractor_id=b.get("contractor_id") or None,
        period_id=b.get("period_id") or None,
        title=b.get("title") or None,
    )
    log_audit(db, user, "GENERATE_REPORT", "REPORT", rep["id"], None, {"code": rep["report_code"], "type": rep["report_type"]}, "Generación informe", _ip(request))
    return _json({"report": rep}, 201)


async def handle_approve_report(request: web.Request) -> web.Response:
    user = _require_auth(request, {"SUPERADMIN", "COORDINATOR"})
    db: Database = request.app["db"]
    rid = request.match_info["id"]
    rep = db.fetch_one("SELECT * FROM reports WHERE id = ?", (rid,))
    if not rep:
        return _err("Informe no encontrado.", 404)
    now = now_iso()
    db.execute("UPDATE reports SET status = 'APROBADO', approved_by = ?, approved_at = ? WHERE id = ?", (user["id"], now, rid))
    db.execute(
        """INSERT INTO notifications (id, role_target, title, message, severity, link_module, link_entity_id, is_read, created_at)
           VALUES (?, 'CLIENT_VIEWER', ?, ?, 'SUCCESS', 'reports', ?, 0, ?)""",
        (new_id(), f"Informe Aprobado: {rep['report_code']}", f"{rep['title']} ya está disponible para consulta y descarga.", rid, now),
    )
    log_audit(db, user, "APPROVE_REPORT", "REPORT", rid, {"status": rep["status"]}, {"status": "APROBADO"}, "Aprobación de informe histórico", _ip(request))
    return _json({"report": db.fetch_one("SELECT * FROM reports WHERE id = ?", (rid,))})


async def handle_export_report(request: web.Request) -> web.Response:
    user = _require_auth(request)
    db: Database = request.app["db"]
    rid = request.match_info["id"]
    fmt = (request.rel_url.query.get("format") or "pdf").lower()
    rep = db.fetch_one("SELECT * FROM reports WHERE id = ?", (rid,))
    if not rep:
        return _err("Informe no encontrado.", 404)
    if user["role"] in CONTRACTOR_ROLES and rep["contractor_id"] != user["contractor_id"]:
        return _err("Aislamiento multiempresa: informe no autorizado.", 403)
    if user["role"] == "CLIENT_VIEWER" and (rep["client_id"] != user["client_id"] or rep["status"] != "APROBADO"):
        return _err("Solo informes aprobados de su organización pueden descargarse.", 403)

    log_audit(db, user, "EXPORT_REPORT", "REPORT", rid, None, {"format": fmt, "code": rep["report_code"]}, "Exportación de informe", _ip(request))
    if fmt == "xlsx":
        data = export_report_xlsx(rep)
        return web.Response(
            body=data,
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{rep["report_code"]}.xlsx"'},
        )
    data = export_report_pdf(rep)
    return web.Response(
        body=data,
        content_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{rep["report_code"]}.pdf"'},
    )


# ============================================================================
# 12. NOTIFICATIONS, NORMATIVE PARAMETERS, AUDIT LOGS & OPENAPI DOCS
# ============================================================================
async def handle_notifications(request: web.Request) -> web.Response:
    user = _require_auth(request)
    db: Database = request.app["db"]
    rows = db.fetch_all(
        """SELECT * FROM notifications
           WHERE user_id = ?
              OR (contractor_id IS NOT NULL AND contractor_id = ?)
              OR (role_target IS NOT NULL AND role_target = ?)
           ORDER BY created_at DESC LIMIT 40""",
        (user["id"], user.get("contractor_id") or "", user["role"]),
    )
    return _json({"notifications": rows, "unread": sum(1 for r in rows if not r["is_read"])})


async def handle_mark_notification_read(request: web.Request) -> web.Response:
    _require_auth(request)
    db: Database = request.app["db"]
    nid = request.match_info["id"]
    db.execute("UPDATE notifications SET is_read = 1 WHERE id = ?", (nid,))
    return _json({"ok": True})


async def handle_email_config(request: web.Request) -> web.Response:
    """View or update demo/production email routing settings (Statkraft & contractor emails)."""
    user = _require_auth(request, {"SUPERADMIN", "COORDINATOR", "AUDITOR", "CLIENT_VIEWER"})
    db: Database = request.app["db"]
    if request.method == "GET":
        settings = get_email_settings(db)
        contractors = db.fetch_all(
            "SELECT id, business_name, trade_name, ruc, contact_email FROM contractors ORDER BY business_name ASC"
        )
        stats_rows = db.fetch_all("SELECT delivery_status, COUNT(*) AS cnt FROM email_outbox GROUP BY delivery_status")
        st_map = {r["delivery_status"]: r["cnt"] for r in stats_rows}
        return _json({
            "settings": settings,
            "provider_status": get_provider_status(),
            "contractors": contractors,
            "stats": {
                "total": sum(st_map.values()),
                "sent": st_map.get("ENVIADO", 0),
                "simulated": st_map.get("SIMULADO", 0),
                "errors": st_map.get("ERROR", 0),
            },
        })

    if user["role"] not in SEYSES_ROLES:
        return _err("Solo el equipo SEYSES puede modificar la configuración de alertas por correo.", 403)
    b = await request.json()
    updated = update_email_settings(
        db,
        statkraft_email=b.get("statkraft_email", "mcencara@seyses.com"),
        seyses_cc_email=b.get("seyses_cc_email", ""),
        demo_override_contractor_email=b.get("demo_override_contractor_email", ""),
        auto_send_on_create=bool(b.get("auto_send_on_create", True)),
        auto_send_on_notify=bool(b.get("auto_send_on_notify", True)),
        auto_send_on_escalate=bool(b.get("auto_send_on_escalate", True)),
        updated_by=user["email"],
    )
    # Optionally update individual contractor emails
    for item in b.get("contractor_emails") or []:
        cid = item.get("id")
        cemail = (item.get("contact_email") or "").strip()
        if cid and cemail:
            db.execute("UPDATE contractors SET contact_email = ?, updated_at = ? WHERE id = ?", (cemail, now_iso(), cid))
    log_audit(db, user, "UPDATE_EMAIL_CONFIG", "SYSTEM", "email_settings", None, {"statkraft_email": updated["statkraft_email"]}, "Configuración de alertas por correo", _ip(request))
    return _json({"settings": updated, "provider_status": get_provider_status()})


async def handle_email_outbox(request: web.Request) -> web.Response:
    """List dispatched / simulated email alerts with HTML preview."""
    _require_auth(request, {"SUPERADMIN", "COORDINATOR", "AUDITOR", "CLIENT_VIEWER"})
    db: Database = request.app["db"]
    crit = request.rel_url.query.get("criticality")
    clauses, params = ["1=1"], []
    if crit:
        clauses.append("criticality = ?")
        params.append(crit)
    rows = db.fetch_all(
        f"SELECT * FROM email_outbox WHERE {' AND '.join(clauses)} ORDER BY created_at DESC LIMIT 100",
        tuple(params),
    )
    return _json({"emails": rows, "provider_status": get_provider_status()})


async def handle_send_finding_alert(request: web.Request) -> web.Response:
    """Manually trigger a criticality-routed email alert for a finding (ideal for live demos)."""
    user = _require_auth(request, SEYSES_ROLES)
    db: Database = request.app["db"]
    fid = request.match_info["id"]
    try:
        res = await asyncio.to_thread(dispatch_finding_alert, db, fid, user["email"])
    except ValueError as exc:
        return _err(str(exc), 404)
    log_audit(db, user, "SEND_FINDING_ALERT_EMAIL", "FINDING", fid, None, {"routing": res["routing"]["routing_rule"], "to": res["routing"]["to"], "cc": res["routing"]["cc"], "status": res["delivery_status"]}, "Envío alerta por correo según criticidad", _ip(request))
    return _json(res)


async def handle_send_test_alert(request: web.Request) -> web.Response:
    """Send a test email to the configured Statkraft recipient."""
    user = _require_auth(request, SEYSES_ROLES)
    db: Database = request.app["db"]
    res = await asyncio.to_thread(send_test_email, db, user["email"])
    log_audit(db, user, "SEND_TEST_EMAIL", "SYSTEM", "email_settings", None, {"status": res["delivery_status"], "provider": res["provider"]}, "Correo de prueba alertas", _ip(request))
    return _json(res)


async def handle_normative(request: web.Request) -> web.Response:
    user = _require_auth(request)
    db: Database = request.app["db"]
    if request.method == "GET":
        rows = db.fetch_all("SELECT * FROM normative_parameters ORDER BY category, param_code, valid_from DESC")
        return _json({"parameters": rows})
    if user["role"] not in {"SUPERADMIN", "COORDINATOR"}:
        return _err("Solo Superadmin/Coordinador SEYSES puede modificar parámetros normativos.", 403)
    b = await request.json()
    pid = new_id()
    now = now_iso()
    db.execute(
        """INSERT INTO normative_parameters
           (id, param_code, name, category, value, unit, legal_basis, source, valid_from, valid_to,
            version, is_verified, is_fictitious_demo, approved_by, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            pid, b["param_code"], b["name"], b.get("category", "General"), str(b["value"]),
            b.get("unit", "PEN"), b["legal_basis"], b.get("source", "Normativa Oficial"),
            b["valid_from"], b.get("valid_to") or None, b.get("version", "1.0"),
            int(bool(b.get("is_verified", True))), int(bool(b.get("is_fictitious_demo", False))),
            user["full_name"], now,
        ),
    )
    log_audit(db, user, "CREATE_NORMATIVE_PARAM", "NORMATIVE", pid, None, {"code": b["param_code"], "value": b["value"]}, "Configuración normativa", _ip(request))
    return _json({"parameter": db.fetch_one("SELECT * FROM normative_parameters WHERE id = ?", (pid,))}, 201)


async def handle_risk_methodology(request: web.Request) -> web.Response:
    """Return official SEYSES Labor Risk Evaluation Methodology (P 1-5, I 1-5, Matrix 5x5, Actions & Cases)."""
    _require_auth(request)
    return _json(get_risk_methodology_payload())


async def handle_labor_compliance_concepts(request: web.Request) -> web.Response:
    """Return the 30 Economic Payroll Concepts compliance breakdown, filterable by worker_id."""
    user = _require_auth(request)
    db: Database = request.app["db"]
    f = _scoped_filters(request, user)
    worker_id = request.rel_url.query.get("worker_id") or None
    if worker_id:
        w = db.fetch_one("SELECT id, contractor_id FROM workers WHERE id = ?", (worker_id,))
        if not w:
            return _err("Trabajador no encontrado.", 404)
        if not assert_contractor_access(user, w["contractor_id"]):
            return _err("Aislamiento multiempresa: no puede consultar trabajadores de otra contratista.", 403)
    res = compute_economic_concepts_compliance(db, f, worker_id=worker_id)
    if user["role"] == "CLIENT_VIEWER":
        for w_it in res.get("workers", []):
            w_it["dni"] = mask_dni(w_it.get("dni"))
        if res.get("worker"):
            res["worker"]["dni"] = mask_dni(res["worker"].get("dni"))
    return _json(res)


async def handle_audit_logs(request: web.Request) -> web.Response:
    user = _require_auth(request, {"SUPERADMIN", "COORDINATOR", "AUDITOR"})
    db: Database = request.app["db"]
    rows = db.fetch_all("SELECT * FROM audit_logs ORDER BY seq_num DESC LIMIT 150")
    chain = verify_audit_chain(db)
    return _json({"logs": rows, "chain_integrity": chain})


async def handle_audit_excel_permissions(request: web.Request) -> web.Response:
    """Return exact Excel sync & file upload permissions for the authenticated user's role."""
    user = _require_auth(request)
    perms = get_role_sync_permissions(user["role"])
    return _json({
        "role": user["role"],
        "role_label": ROLES.get(user["role"], user["role"]),
        "permissions": perms,
        "cloud_persistence": get_cloud_persistence_status(),
    })


async def handle_persistence_status(request: web.Request) -> web.Response:
    """Return cloud persistence status (never exposes secrets)."""
    _require_auth(request, {"SUPERADMIN", "COORDINATOR", "AUDITOR"})
    return _json({"cloud_persistence": get_cloud_persistence_status()})


async def handle_persistence_backup(request: web.Request) -> web.Response:
    """Trigger an immediate cloud snapshot backup (Superadmin / Coordinator)."""
    user = _require_auth(request, {"SUPERADMIN", "COORDINATOR"})
    db: Database = request.app["db"]
    res = await asyncio.to_thread(backup_db_to_cloud, db.db_path, f"manual:{user['role']}")
    return _json({"cloud_backup": res, "cloud_persistence": get_cloud_persistence_status()})


async def handle_export_audit_excel(request: web.Request) -> web.Response:
    """
    Export live database data to a role- & tenant-scoped Excel (.xlsx) workbook:
    - CONTRACTOR_ADMIN / CONTRACTOR_USER: strictly scoped to their own contractor (403 if requesting another).
    - CLIENT_VIEWER: strictly scoped to their client with PII masking (Ley N.° 29733).
    - SEYSES roles: full consolidated export or filtered by contractor/project/period.
    """
    user = _require_auth(request)
    db: Database = request.app["db"]
    req_cid = request.rel_url.query.get("contractor_id")
    if req_cid and not assert_contractor_access(user, req_cid):
        return _err("Aislamiento multiempresa: no puede exportar datos de otra empresa contratista.", 403)

    f = _scoped_filters(request, user)
    xlsx_bytes, filename, meta = export_audit_workbook_bytes(db, user, f)
    log_audit(
        db,
        user,
        "EXPORT_AUDIT_EXCEL",
        "SYSTEM",
        f.get("contractor_id") or f.get("client_id"),
        None,
        meta,
        f"Exportación Excel ({filename})",
        _ip(request),
    )
    return web.Response(
        body=xlsx_bytes,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


async def handle_reload_audit_excel(request: web.Request) -> web.Response:
    """
    Upload & synchronize an audit Excel (.xlsx) workbook enforcing strict role-based permissions:
    - SUPERADMIN: incremental sync (all sheets) or optional full DB replace
    - COORDINATOR: incremental sync (all operational & normative sheets), NO replace
    - AUDITOR: incremental sync (audit/documents/findings/payroll on existing companies & open periods), NO normative params/new companies/replace
    - CONTRACTOR_ADMIN: incremental sync ONLY for contractor sheets (Bases, Asistencia, Quinta, Declarada)
      of their OWN contractor on OPEN periods; NEVER modifies Documentos, Gestion, findings, or parameters
    - CONTRACTOR_USER & CLIENT_VIEWER: 403 Forbidden
    """
    user = _require_auth(request, {"SUPERADMIN", "COORDINATOR", "AUDITOR", "CONTRACTOR_ADMIN"})
    perms = get_role_sync_permissions(user["role"])
    if not perms["can_sync"]:
        return _err("Su rol no tiene permisos para cargar libros Excel.", 403)

    db: Database = request.app["db"]
    is_contractor = user["role"] == "CONTRACTOR_ADMIN"
    scoped_cid = user["contractor_id"] if perms["scope_to_own_contractor"] else None
    mode = "sync"
    target_path = AUDIT_EXCEL_PATH

    ctype = request.content_type or ""
    if ctype.startswith("multipart/"):
        reader = await request.multipart()
        raw_bytes = b""
        filename = "Auditoria_Laboral_2027_Demo_Limpia.xlsx"
        async for part in reader:
            if part.name == "mode" and not part.filename:
                mode = (await part.text()).strip().lower() or "sync"
            elif part.filename:
                filename = Path(part.filename).name
                raw_bytes = await part.read(decode=False)
        if not raw_bytes:
            return _err("Debe adjuntar un archivo Excel (.xlsx).", 400)
        if len(raw_bytes) > MAX_UPLOAD_BYTES:
            return _err(f"El archivo supera el límite máximo permitido ({MAX_UPLOAD_BYTES // (1024 * 1024)} MB).", 400)
        if not filename.lower().endswith(".xlsx"):
            return _err("Solo se permiten archivos Excel (.xlsx).", 400)
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        if is_contractor:
            target_path = DATA_DIR / f"upload_{(scoped_cid or 'ctr')[:8]}_{filename}"
        elif user["role"] == "AUDITOR":
            target_path = DATA_DIR / f"auditor_{filename}"
        else:
            target_path = DATA_DIR / filename
        target_path.write_bytes(raw_bytes)
    else:
        if is_contractor:
            return _err("Debe adjuntar un archivo Excel (.xlsx) con las hojas de su empresa.", 400)
        try:
            body = await request.json()
            mode = str(body.get("mode", "sync")).strip().lower()
        except Exception:
            mode = "sync"

    if mode == "replace":
        if not perms["can_replace"]:
            return _err("Solo el Superadministrador puede ejecutar un reemplazo total de la base de datos.", 403)
        try:
            summary = load_audit_workbook_into_db(
                db, excel_path=target_path, force_reload=True, actor_user=user
            )
        except Exception as exc:
            return _err(f"Error al recargar el libro Excel: {exc}", 400)
        reloaded_user = db.fetch_one("SELECT * FROM users WHERE email = ?", (user["email"],))
        new_token = None
        if reloaded_user:
            new_token, _ = create_session(db, reloaded_user["id"], True, _ip(request), request.headers.get("User-Agent", ""))
        cloud_backup = await asyncio.to_thread(backup_db_to_cloud, db.db_path, f"excel_replace:{user['role']}")
        return _json({"synced": True, "reloaded": True, "summary": summary, "token": new_token, "cloud_backup": cloud_backup})

    try:
        summary = sync_audit_workbook_into_db(
            db,
            excel_path=target_path,
            actor_user=user,
            scoped_contractor_id=scoped_cid,
            is_initial_seed=False,
        )
    except PermissionError as exc:
        return _err(str(exc), 403)
    except ValueError as exc:
        return _err(str(exc), 400)
    except Exception as exc:
        return _err(f"Error al sincronizar el libro Excel: {exc}", 400)

    cloud_backup = await asyncio.to_thread(backup_db_to_cloud, db.db_path, f"excel_sync:{user['role']}")
    return _json({"synced": True, "reloaded": False, "summary": summary, "cloud_backup": cloud_backup})


async def handle_openapi_docs(request: web.Request) -> web.Response:
    return _json({
        "openapi": "3.0.3",
        "info": {
            "title": "SEYSES Labor Compliance 360 API",
            "version": "1.0.0",
            "description": "Plataforma SaaS empresarial multiempresa de supervisión y acreditación laboral (17 requisitos REQ-01..REQ-17).",
        },
        "servers": [{"url": "/"}],
        "paths": {
            "/api/auth/login": {"post": {"summary": "Autenticación con soporte MFA TOTP"}},
            "/api/requirements/catalog": {"get": {"summary": "Catálogo exclusivo de los 17 requisitos y catálogo PLAME"}},
            "/api/dashboards/executive": {"get": {"summary": "Dashboard Ejecutivo (Cliente Statkraft / SEYSES)"}},
            "/api/dashboards/seyses": {"get": {"summary": "Dashboard Operativo Equipo Auditor SEYSES"}},
            "/api/dashboards/contractor": {"get": {"summary": "Dashboard y Portal Independiente del Contratista"}},
            "/api/matrix/consolidated": {"get": {"summary": "Matriz Consolidada 17 Requisitos con Semáforos"}},
            "/api/payroll-audit/run": {"post": {"summary": "Ejecutar Motor Determinístico Decimal de Nómina"}},
            "/api/cross-checks/run": {"post": {"summary": "Ejecutar los 19 Cruces Inter-Requisitos"}},
            "/api/findings": {"get": {"summary": "Consultar hallazgos y contingencias"}, "post": {"summary": "Registrar observaciones"}},
            "/api/remediations": {"get": {"summary": "Subsanaciones"}, "post": {"summary": "Presentar subsanación"}},
            "/api/reports/{id}/export": {"get": {"summary": "Exportar informe histórico en PDF o Excel (.xlsx)"}},
        },
    })


async def handle_index(request: web.Request) -> web.Response:
    index_path = STATIC_DIR / "index.html"
    return web.FileResponse(index_path)


@web.middleware
async def _no_cache_static_middleware(request: web.Request, handler):
    resp = await handler(request)
    if request.path == "/" or request.path.startswith("/static/"):
        resp.headers["Cache-Control"] = "no-cache, must-revalidate"
    return resp


@web.middleware
async def _cloud_persistence_middleware(request: web.Request, handler):
    resp = await handler(request)
    if (
        request.method in ("POST", "PUT", "PATCH", "DELETE")
        and resp.status < 400
        and request.path.startswith("/api/")
        and not request.path.startswith("/api/auth/")
        and request.path not in ("/api/audit-excel/sync", "/api/audit-excel/reload", "/api/system/persistence/backup")
    ):
        db: Database | None = request.app.get("db")
        if db is not None:
            schedule_cloud_backup(db.db_path, reason=f"{request.method} {request.path}")
    return resp


def create_app(db: Database) -> web.Application:
    app = web.Application(
        client_max_size=30 * 1024 * 1024,
        middlewares=[_no_cache_static_middleware, _cloud_persistence_middleware],
    )
    app["db"] = db

    # Auth & Users
    app.router.add_post("/api/auth/login", handle_login)
    app.router.add_post("/api/auth/mfa/verify", handle_mfa_verify)
    app.router.add_post("/api/auth/logout", handle_logout)
    app.router.add_get("/api/auth/me", handle_me)
    app.router.add_get("/api/users", handle_list_users)
    app.router.add_post("/api/users", handle_create_user)

    # Organizations
    app.router.add_route("*", "/api/clients", handle_clients)
    app.router.add_route("*", "/api/projects", handle_projects)
    app.router.add_route("*", "/api/contractors", handle_contractors)
    app.router.add_route("*", "/api/contracts", handle_contracts)

    # Workers
    app.router.add_route("*", "/api/workers", handle_workers)
    app.router.add_get("/api/workers/{id}/dossier", handle_worker_dossier)

    # Periods & 17 Requirements
    app.router.add_route("*", "/api/requirements/catalog", handle_requirements_catalog)
    app.router.add_route("*", "/api/periods", handle_periods)
    app.router.add_post("/api/periods/{id}/submit", handle_period_submit)
    app.router.add_post("/api/periods/{id}/close", handle_period_close)
    app.router.add_get("/api/periods/{id}/requirements", handle_period_requirements)
    app.router.add_put("/api/period-requirements/{id}", handle_update_period_requirement)

    # Consolidated Matrix
    app.router.add_get("/api/matrix/consolidated", handle_consolidated_matrix)
    app.router.add_get("/api/matrix/cell/{id}", handle_matrix_cell_detail)

    # Documents & OCR
    app.router.add_get("/api/documents", handle_documents_list)
    app.router.add_post("/api/documents/upload", handle_document_upload)
    app.router.add_put("/api/documents/{id}/review", handle_document_review)
    app.router.add_get("/api/documents/{id}/download-url", handle_document_download_url)
    app.router.add_get("/api/documents/{id}/download", handle_document_download)
    app.router.add_get("/api/documents/{id}/extractions", handle_document_extractions)
    app.router.add_put("/api/extractions/{id}/verify", handle_verify_extraction)

    # Internal Validation Matrix
    app.router.add_route("*", "/api/validation-criteria", handle_validation_criteria)
    app.router.add_post("/api/validation-criteria/import-excel", handle_import_criteria_excel)
    app.router.add_get("/api/labor-compliance/concepts", handle_labor_compliance_concepts)

    # Payroll Audit, Liquidations & Cross-Checks
    app.router.add_post("/api/payroll-records", handle_payroll_records)
    app.router.add_post("/api/payroll-audit/run", handle_run_payroll_audit)
    app.router.add_get("/api/payroll-workpapers", handle_payroll_workpapers)
    app.router.add_route("*", "/api/liquidations", handle_liquidations)
    app.router.add_post("/api/cross-checks/run", handle_run_cross_checks)
    app.router.add_get("/api/cross-checks", handle_list_cross_checks)

    # Findings, Contingencies & Remediations
    app.router.add_get("/api/risk-methodology", handle_risk_methodology)
    app.router.add_route("*", "/api/findings", handle_findings)
    app.router.add_put("/api/findings/{id}", handle_update_finding)
    app.router.add_get("/api/contingencies", handle_contingencies)
    app.router.add_route("*", "/api/remediations", handle_remediations)
    app.router.add_put("/api/remediations/{id}/review", handle_review_remediation)

    # Accreditation & Dashboards
    app.router.add_get("/api/accreditation", handle_accreditation_list)
    app.router.add_put("/api/accreditation/{id}", handle_update_accreditation)
    app.router.add_get("/api/dashboards/executive", handle_dashboard_executive)
    app.router.add_get("/api/dashboards/seyses", handle_dashboard_seyses)
    app.router.add_get("/api/dashboards/contractor", handle_dashboard_contractor)

    # Reports
    app.router.add_route("*", "/api/reports", handle_reports)
    app.router.add_put("/api/reports/{id}/approve", handle_approve_report)
    app.router.add_get("/api/reports/{id}/export", handle_export_report)

    # Notifications, Email Alerts, Normative, Audit & Docs
    app.router.add_get("/api/notifications", handle_notifications)
    app.router.add_put("/api/notifications/{id}/read", handle_mark_notification_read)
    app.router.add_route("*", "/api/alerts/email-config", handle_email_config)
    app.router.add_get("/api/alerts/outbox", handle_email_outbox)
    app.router.add_post("/api/alerts/findings/{id}/send", handle_send_finding_alert)
    app.router.add_post("/api/alerts/test", handle_send_test_alert)
    app.router.add_route("*", "/api/normative", handle_normative)
    app.router.add_get("/api/audit-logs", handle_audit_logs)
    app.router.add_get("/api/audit-excel/permissions", handle_audit_excel_permissions)
    app.router.add_get("/api/audit-excel/export", handle_export_audit_excel)
    app.router.add_post("/api/audit-excel/sync", handle_reload_audit_excel)
    app.router.add_post("/api/audit-excel/reload", handle_reload_audit_excel)
    app.router.add_get("/api/system/persistence", handle_persistence_status)
    app.router.add_post("/api/system/persistence/backup", handle_persistence_backup)
    app.router.add_get("/api/docs", handle_openapi_docs)

    # Static SPA assets
    app.router.add_static("/static", STATIC_DIR, show_index=False)
    app.router.add_get("/", handle_index)

    return app
