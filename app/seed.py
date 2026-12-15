"""
Data Seeder Entrypoint for SEYSES Labor Compliance 360.
Delegates operational data loading to app.engines.excel_loader using
Auditoria_Laboral_2027_Revision_Integral.xlsx (19 sheets) as the canonical data source.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from app.db import Database
from app.engines.excel_loader import load_audit_workbook_into_db


def seed_demo_data(
    db: Database,
    excel_path: Path | str | None = None,
    force_reload: bool = False,
) -> dict[str, Any]:
    """Idempotent bootstrap seeder backed by Auditoria_Laboral_2027_Revision_Integral.xlsx."""
    return load_audit_workbook_into_db(db, excel_path=excel_path, force_reload=force_reload)
