"""Regional, path, and security configuration for SEYSES Labor Compliance 360."""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

try:
    from zoneinfo import ZoneInfo
    LIMA_TZ = ZoneInfo("America/Lima")
except Exception:
    LIMA_TZ = timezone(timedelta(hours=-5))

BASE_DIR = Path(__file__).resolve().parent.parent

# Load local .env automatically if present (never overrides system / Render env vars)
_dotenv_file = BASE_DIR / ".env"
if _dotenv_file.exists():
    for _raw_line in _dotenv_file.read_text(encoding="utf-8").splitlines():
        _line = _raw_line.strip()
        if not _line or _line.startswith("#") or "=" not in _line:
            continue
        _k, _v = _line.split("=", 1)
        _k = _k.strip()
        _v = _v.strip().strip('"').strip("'")
        if _k and _v:
            os.environ.setdefault(_k, _v)

DATA_DIR = BASE_DIR / "data"
MIGRATIONS_DIR = BASE_DIR / "migrations"
STATIC_DIR = BASE_DIR / "static"
STORAGE_DIR = Path(os.environ.get("LOCAL_STORAGE_DIR", str(BASE_DIR / "storage")))
DB_PATH = Path(os.environ.get("SQLITE_PATH", str(BASE_DIR / "seyses_compliance.db")))
AUDIT_EXCEL_PATH = Path(
    os.environ.get("AUDIT_EXCEL_PATH", str(DATA_DIR / "Auditoria_Laboral_2027_Enero_Abril.xlsx"))
)

_cloud_port = os.environ.get("PORT")
APP_HOST = os.environ.get("APP_HOST", "0.0.0.0" if _cloud_port else "127.0.0.1")
APP_PORT = int(os.environ.get("APP_PORT") or _cloud_port or "8080")
SESSION_SECRET = os.environ.get("SESSION_SECRET", "seyses-labor-compliance-360-dev-secret-2027-lima")
SESSION_TTL_HOURS = int(os.environ.get("SESSION_TTL_HOURS", "12"))
SIGNED_URL_TTL_SECONDS = int(os.environ.get("SIGNED_URL_TTL_SECONDS", "300"))
MAX_UPLOAD_BYTES = int(os.environ.get("MAX_UPLOAD_MB", "25")) * 1024 * 1024

ALLOWED_EXTENSIONS = {
    ".pdf", ".xlsx", ".xls", ".csv", ".png", ".jpg", ".jpeg", ".webp", ".txt", ".zip"
}

MFA_REQUIRED_ROLES = {"SUPERADMIN", "COORDINATOR", "AUDITOR"}


def now_lima() -> datetime:
    return datetime.now(LIMA_TZ)


def now_iso() -> str:
    return now_lima().isoformat(timespec="seconds")


def fmt_date_pe(iso_str: str | None) -> str:
    """Format ISO date (YYYY-MM-DD or full ISO timestamp) to DD/MM/AAAA."""
    if not iso_str:
        return "—"
    try:
        date_part = iso_str[:10]
        y, m, d = date_part.split("-")
        return f"{d}/{m}/{y}"
    except Exception:
        return iso_str


def dec(val: str | int | float | Decimal | None) -> Decimal:
    """Parse any value safely into a 2-decimal-place Decimal."""
    if val is None or val == "":
        return Decimal("0.00")
    if isinstance(val, Decimal):
        return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return Decimal(str(val)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def dec_raw(val: str | int | float | Decimal | None) -> Decimal:
    """Parse into full-precision Decimal for intermediate calculations."""
    if val is None or val == "":
        return Decimal("0")
    if isinstance(val, Decimal):
        return val
    return Decimal(str(val))


def money_str(val: str | int | float | Decimal | None) -> str:
    return f"{dec(val):.2f}"


def fmt_pen(val: str | int | float | Decimal | None) -> str:
    """Format monetary value in Peruvian Soles: S/ 0,000.00."""
    d = dec(val)
    sign = "-" if d < 0 else ""
    return f"{sign}S/ {abs(d):,.2f}"
