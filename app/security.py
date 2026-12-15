"""Security, Authentication, TOTP MFA, RBAC, Multi-tenant Isolation, PII Masking & Immutable Audit Log."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import struct
import time
from datetime import timedelta
from typing import Any

from app.config import MFA_REQUIRED_ROLES, SESSION_SECRET, SESSION_TTL_HOURS, SIGNED_URL_TTL_SECONDS, now_iso, now_lima
from app.db import Database, new_id

ROLES = {
    "SUPERADMIN": "Superadministrador SEYSES",
    "COORDINATOR": "Coordinador de Supervisión Laboral",
    "AUDITOR": "Auditor Laboral SEYSES",
    "CONTRACTOR_ADMIN": "Administrador de Empresa Contratista",
    "CONTRACTOR_USER": "Usuario Operativo del Contratista",
    "CLIENT_VIEWER": "Cliente Principal (Statkraft)",
}

SEYSES_ROLES = {"SUPERADMIN", "COORDINATOR", "AUDITOR"}
CONTRACTOR_ROLES = {"CONTRACTOR_ADMIN", "CONTRACTOR_USER"}
CLIENT_ROLES = {"CLIENT_VIEWER"}


# ---------------------------------------------------------------------------
# Password Hashing (PBKDF2-HMAC-SHA256)
# ---------------------------------------------------------------------------
def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    salt_val = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_val.encode("utf-8"), 120_000)
    return base64.b64encode(dk).decode("ascii"), salt_val


def verify_password(password: str, stored_hash: str, salt: str) -> bool:
    calc_hash, _ = hash_password(password, salt)
    return hmac.compare_digest(calc_hash, stored_hash)


# ---------------------------------------------------------------------------
# TOTP MFA (RFC 6238, SHA-1, 30-second window, 6 digits)
# ---------------------------------------------------------------------------
def generate_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def compute_totp(secret_b32: str, timestamp: int | None = None, step: int = 30) -> str:
    ts = int(time.time()) if timestamp is None else timestamp
    counter = ts // step
    padded = secret_b32.upper() + "=" * ((8 - len(secret_b32) % 8) % 8)
    key = base64.b32decode(padded, casefold=True)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code_int = (struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF) % 1_000_000
    return f"{code_int:06d}"


def verify_totp(secret_b32: str, code: str) -> bool:
    if not secret_b32 or not code:
        return False
    clean = code.strip().replace(" ", "")
    now_ts = int(time.time())
    for delta in (-30, 0, 30):
        if hmac.compare_digest(compute_totp(secret_b32, now_ts + delta), clean):
            return True
    return False


# ---------------------------------------------------------------------------
# Sessions & Signed Download Tokens
# ---------------------------------------------------------------------------
def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_session(db: Database, user_id: str, mfa_verified: bool, ip_address: str = "", user_agent: str = "") -> tuple[str, str]:
    raw_token = secrets.token_urlsafe(40)
    token_hash = hash_token(raw_token)
    expires_at = (now_lima() + timedelta(hours=SESSION_TTL_HOURS)).isoformat(timespec="seconds")
    sess_id = new_id()
    db.execute(
        """INSERT INTO sessions (id, user_id, token_hash, mfa_verified, ip_address, user_agent, expires_at, revoked, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)""",
        (sess_id, user_id, token_hash, 1 if mfa_verified else 0, ip_address, user_agent[:200], expires_at, now_iso()),
    )
    return raw_token, expires_at


def get_session_user(db: Database, raw_token: str | None) -> dict[str, Any] | None:
    if not raw_token:
        return None
    token_hash = hash_token(raw_token)
    row = db.fetch_one(
        """SELECT s.id AS session_id, s.mfa_verified, s.expires_at, s.revoked,
                  u.id, u.email, u.full_name, u.role, u.client_id, u.contractor_id,
                  u.mfa_enabled, u.is_active
           FROM sessions s
           JOIN users u ON u.id = s.user_id
           WHERE s.token_hash = ?""",
        (token_hash,),
    )
    if not row or row["revoked"] or not row["is_active"]:
        return None
    if row["expires_at"] < now_iso():
        return None
    if row["role"] in MFA_REQUIRED_ROLES and row["mfa_enabled"] and not row["mfa_verified"]:
        return None
    return row


def create_signed_download_token(document_id: str, user_id: str, ttl_seconds: int = SIGNED_URL_TTL_SECONDS) -> str:
    exp = int(time.time()) + ttl_seconds
    payload = f"{document_id}:{user_id}:{exp}"
    sig = hmac.new(SESSION_SECRET.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    raw = f"{payload}:{sig}".encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii")


def verify_signed_download_token(token: str, expected_doc_id: str) -> tuple[bool, str]:
    try:
        decoded = base64.urlsafe_b64decode(token.encode("ascii")).decode("utf-8")
        doc_id, user_id, exp_str, sig = decoded.split(":")
        if doc_id != expected_doc_id:
            return False, ""
        if int(exp_str) < int(time.time()):
            return False, ""
        payload = f"{doc_id}:{user_id}:{exp_str}"
        expected_sig = hmac.new(SESSION_SECRET.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected_sig):
            return False, ""
        return True, user_id
    except Exception:
        return False, ""


# ---------------------------------------------------------------------------
# PII Masking (Ley N.° 29733 - Protección de Datos Personales)
# ---------------------------------------------------------------------------
def mask_dni(dni: str | None, unmask: bool = False) -> str:
    if not dni:
        return "—"
    if unmask or len(dni) <= 4:
        return dni
    return f"****{dni[-4:]}"


def can_view_unmasked_pii(user: dict[str, Any]) -> bool:
    return user["role"] in {"SUPERADMIN", "COORDINATOR", "AUDITOR", "CONTRACTOR_ADMIN"}


# ---------------------------------------------------------------------------
# Multi-Tenant Scope Enforcement
# ---------------------------------------------------------------------------
def assert_contractor_access(user: dict[str, Any], target_contractor_id: str) -> bool:
    """Return True if user is allowed to access target_contractor_id, False otherwise."""
    role = user["role"]
    if role in SEYSES_ROLES:
        return True
    if role in CONTRACTOR_ROLES:
        return bool(user.get("contractor_id") and user["contractor_id"] == target_contractor_id)
    if role in CLIENT_ROLES:
        return True  # Further constrained by client_id at SQL query level
    return False


def assert_client_access(user: dict[str, Any], target_client_id: str) -> bool:
    role = user["role"]
    if role in SEYSES_ROLES:
        return True
    if user.get("client_id"):
        return user["client_id"] == target_client_id
    return False


# ---------------------------------------------------------------------------
# Immutable Append-Only Audit Log (Hash-Chained SHA-256)
# ---------------------------------------------------------------------------
def log_audit(
    db: Database,
    user: dict[str, Any] | None,
    action: str,
    entity_type: str,
    entity_id: str | None = None,
    old_value: Any = None,
    new_value: Any = None,
    reason: str = "",
    ip_address: str = "127.0.0.1",
) -> str:
    with db.session() as conn:
        last = conn.execute(
            "SELECT seq_num, entry_hash FROM audit_logs ORDER BY seq_num DESC LIMIT 1"
        ).fetchone()
        seq_num = (last["seq_num"] + 1) if last else 1
        prev_hash = last["entry_hash"] if last else "GENESIS_SEYSES_360"
        created_at = now_iso()
        old_json = json.dumps(old_value, ensure_ascii=False, sort_keys=True) if old_value is not None else None
        new_json = json.dumps(new_value, ensure_ascii=False, sort_keys=True) if new_value is not None else None
        user_id = user["id"] if user else None
        user_email = user["email"] if user else "system@seyses.pe"
        user_role = user["role"] if user else "SYSTEM"

        hash_input = "|".join([
            prev_hash,
            str(seq_num),
            created_at,
            str(user_id or ""),
            action,
            entity_type,
            str(entity_id or ""),
            old_json or "",
            new_json or "",
            reason or "",
        ])
        entry_hash = hashlib.sha256(hash_input.encode("utf-8")).hexdigest()
        log_id = new_id()
        conn.execute(
            """INSERT INTO audit_logs
               (id, seq_num, user_id, user_email, user_role, action, entity_type, entity_id,
                old_value_json, new_value_json, reason, ip_address, prev_hash, entry_hash, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                log_id, seq_num, user_id, user_email, user_role, action, entity_type, entity_id,
                old_json, new_json, reason, ip_address, prev_hash, entry_hash, created_at,
            ),
        )
        return log_id


def verify_audit_chain(db: Database) -> dict[str, Any]:
    rows = db.fetch_all("SELECT * FROM audit_logs ORDER BY seq_num ASC")
    expected_prev = "GENESIS_SEYSES_360"
    for idx, row in enumerate(rows, start=1):
        if row["seq_num"] != idx or row["prev_hash"] != expected_prev:
            return {"valid": False, "checked": idx, "broken_at_seq": row["seq_num"]}
        hash_input = "|".join([
            row["prev_hash"],
            str(row["seq_num"]),
            row["created_at"],
            str(row["user_id"] or ""),
            row["action"],
            row["entity_type"],
            str(row["entity_id"] or ""),
            row["old_value_json"] or "",
            row["new_value_json"] or "",
            row["reason"] or "",
        ])
        calc = hashlib.sha256(hash_input.encode("utf-8")).hexdigest()
        if not hmac.compare_digest(calc, row["entry_hash"]):
            return {"valid": False, "checked": idx, "broken_at_seq": row["seq_num"]}
        expected_prev = row["entry_hash"]
    return {"valid": True, "checked": len(rows), "broken_at_seq": None}
