"""Database access layer for SEYSES Labor Compliance 360 (SQLite WAL, Postgres-compatible SQL)."""
from __future__ import annotations

import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from app.config import DB_PATH, MIGRATIONS_DIR


def new_id() -> str:
    return str(uuid.uuid4())


class Database:
    def __init__(self, db_path: Path | str | None = None):
        self.db_path = Path(db_path) if db_path else DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        return conn

    @contextmanager
    def session(self) -> Iterator[sqlite3.Connection]:
        conn = self.connect()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_schema(self) -> None:
        sql_path = MIGRATIONS_DIR / "001_initial_sqlite.sql"
        sql = sql_path.read_text(encoding="utf-8")
        with self.session() as conn:
            conn.executescript(sql)
            # Idempotent schema upgrade for existing DBs: add P×I risk evaluation columns on findings
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(findings)").fetchall()}
            if "probability" not in cols:
                conn.execute("ALTER TABLE findings ADD COLUMN probability INTEGER NOT NULL DEFAULT 2")
            if "impact" not in cols:
                conn.execute("ALTER TABLE findings ADD COLUMN impact INTEGER NOT NULL DEFAULT 2")
            if "risk_score" not in cols:
                conn.execute("ALTER TABLE findings ADD COLUMN risk_score INTEGER NOT NULL DEFAULT 4")
            if "supervision_action" not in cols:
                conn.execute("ALTER TABLE findings ADD COLUMN supervision_action TEXT")
            # Ensure default email_settings row exists (pre-configured for Statkraft demo recipient)
            conn.execute(
                """INSERT OR IGNORE INTO email_settings
                   (id, statkraft_email, seyses_cc_email, demo_override_contractor_email,
                    auto_send_on_create, auto_send_on_notify, auto_send_on_escalate, updated_at)
                   VALUES ('default', 'mcencara@seyses.com', '', '', 1, 1, 1, datetime('now'))"""
            )

    def fetch_all(self, query: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        with self.session() as conn:
            rows = conn.execute(query, params).fetchall()
            return [dict(r) for r in rows]

    def fetch_one(self, query: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        with self.session() as conn:
            row = conn.execute(query, params).fetchone()
            return dict(row) if row else None

    def execute(self, query: str, params: tuple[Any, ...] = ()) -> int:
        with self.session() as conn:
            cur = conn.execute(query, params)
            return cur.rowcount
