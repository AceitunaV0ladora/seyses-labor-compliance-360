"""
Cloud SQLite Persistence Engine for Ephemeral Containers (Render Free, Fly, etc.).

Persists a transactionally consistent, gzip-compressed SQLite snapshot to a dedicated
orphan GitHub branch (default: `data-state`, NEVER `main`, so it never triggers redeploys
and never bloats commit history).

On container cold-start / redeploy:
- Restores the latest snapshot before schema initialization & seeding.
- Verifies `PRAGMA integrity_check` and non-empty `users` table before replacing local DB.

On Excel sync & data mutations:
- Captures a clean WAL-safe snapshot via `sqlite3.Connection.backup()`.
- Uploads to `CLOUD_BACKUP_REPO` / `CLOUD_BACKUP_BRANCH` using `CLOUD_BACKUP_TOKEN`.
"""
from __future__ import annotations

import base64
import gzip
import json
import os
import sqlite3
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from app.config import now_iso

_BACKUP_LOCK = threading.Lock()
_DEBOUNCE_LOCK = threading.Lock()
_DEBOUNCE_TIMER: threading.Timer | None = None

_STATE: dict[str, Any] = {
    "restored_on_boot": False,
    "last_restore_at": None,
    "last_backup_at": None,
    "last_backup_ok": None,
    "last_backup_size_kb": None,
    "last_backup_reason": None,
    "last_error": None,
}


def _cfg() -> dict[str, str]:
    token = os.environ.get("CLOUD_BACKUP_TOKEN", "").strip()
    repo = os.environ.get("CLOUD_BACKUP_REPO", "").strip()
    branch = os.environ.get("CLOUD_BACKUP_BRANCH", "data-state").strip() or "data-state"
    path = os.environ.get("CLOUD_BACKUP_PATH", "state/seyses_compliance.db.gz").strip().lstrip("/")
    return {
        "token": token,
        "repo": repo,
        "branch": branch,
        "path": path or "state/seyses_compliance.db.gz",
    }


def is_cloud_persistence_enabled() -> bool:
    c = _cfg()
    return bool(c["token"] and c["repo"])


def get_cloud_persistence_status() -> dict[str, Any]:
    c = _cfg()
    enabled = bool(c["token"] and c["repo"])
    return {
        "enabled": enabled,
        "provider": "github_snapshot" if enabled else "local_disk",
        "repo": c["repo"] if enabled else None,
        "branch": c["branch"] if enabled else None,
        "path": c["path"] if enabled else None,
        "restored_on_boot": _STATE["restored_on_boot"],
        "last_restore_at": _STATE["last_restore_at"],
        "last_backup_at": _STATE["last_backup_at"],
        "last_backup_ok": _STATE["last_backup_ok"],
        "last_backup_size_kb": _STATE["last_backup_size_kb"],
        "last_backup_reason": _STATE["last_backup_reason"],
        "last_error": _STATE["last_error"],
    }


def _gh_request(
    method: str,
    url: str,
    token: str,
    payload: dict[str, Any] | None = None,
    accept: str = "application/vnd.github+json",
    timeout: int = 25,
) -> tuple[int, bytes]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Accept", accept)
    req.add_header("User-Agent", "SEYSES-Labor-Compliance-360/1.0")
    req.add_header("X-GitHub-Api-Version", "2022-11-28")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        body = exc.read() if exc.fp else b""
        return exc.code, body


def create_sqlite_gz_snapshot(db_path: Path) -> bytes:
    """Create a WAL-safe, transactionally consistent gzip snapshot of SQLite DB."""
    if not db_path.exists():
        raise FileNotFoundError(f"Base de datos no encontrada: {db_path}")

    with tempfile.TemporaryDirectory() as tmpdir:
        snap_path = Path(tmpdir) / "snapshot.db"
        src = sqlite3.connect(str(db_path), timeout=30.0)
        dst = sqlite3.connect(str(snap_path))
        try:
            src.backup(dst)
            dst.commit()
        finally:
            dst.close()
            src.close()
        raw = snap_path.read_bytes()
    return gzip.compress(raw, compresslevel=6)


def restore_sqlite_gz_snapshot(gz_bytes: bytes, db_path: Path) -> bool:
    """Decompress, verify SQLite integrity & users table, and atomically write to db_path."""
    raw = gzip.decompress(gz_bytes)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    fd, tmp_name = tempfile.mkstemp(prefix="restore_", suffix=".db", dir=str(db_path.parent))
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        tmp_path.write_bytes(raw)
        conn = sqlite3.connect(str(tmp_path))
        try:
            integrity = conn.execute("PRAGMA integrity_check").fetchone()
            if not integrity or str(integrity[0]).lower() != "ok":
                raise ValueError(f"Snapshot corrupto: PRAGMA integrity_check={integrity}")
            tbl = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='users'"
            ).fetchone()
            if not tbl:
                raise ValueError("Snapshot sin tabla users.")
            cnt = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            if int(cnt) < 1:
                raise ValueError("Snapshot sin usuarios registrados.")
        finally:
            conn.close()

        for sidecar in (Path(f"{db_path}-wal"), Path(f"{db_path}-shm")):
            if sidecar.exists():
                sidecar.unlink(missing_ok=True)
        os.replace(tmp_path, db_path)
        return True
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def restore_db_from_cloud(db_path: Path, force: bool = False) -> dict[str, Any]:
    """
    Restore SQLite DB from GitHub snapshot on cold start (when local DB is absent or empty).
    Safe no-op when `CLOUD_BACKUP_TOKEN` / `CLOUD_BACKUP_REPO` are not configured.
    """
    c = _cfg()
    if not c["token"] or not c["repo"]:
        return {"enabled": False, "restored": False, "reason": "not_configured"}

    if not force and db_path.exists() and db_path.stat().st_size > 16_384:
        return {"enabled": True, "restored": False, "reason": "local_db_already_present"}

    encoded_path = urllib.parse.quote(c["path"], safe="/")
    encoded_ref = urllib.parse.quote(c["branch"], safe="")
    url = f"https://api.github.com/repos/{c['repo']}/contents/{encoded_path}?ref={encoded_ref}"
    try:
        status, body = _gh_request(
            "GET",
            url,
            c["token"],
            accept="application/vnd.github.raw",
            timeout=25,
        )
        if status == 404:
            print(f"[CloudPersistence] Sin snapshot previo en {c['repo']}@{c['branch']} ({c['path']}); se inicializará desde Excel base.")
            return {"enabled": True, "restored": False, "reason": "no_remote_snapshot"}
        if status != 200:
            msg = f"HTTP {status} al descargar snapshot: {body.decode('utf-8', 'ignore')[:200]}"
            _STATE["last_error"] = msg
            print(f"[CloudPersistence] Aviso al restaurar: {msg}")
            return {"enabled": True, "restored": False, "error": msg}

        restore_sqlite_gz_snapshot(body, db_path)
        _STATE["restored_on_boot"] = True
        _STATE["last_restore_at"] = now_iso()
        _STATE["last_error"] = None
        kb = round(len(body) / 1024.0, 1)
        print(f"[CloudPersistence] Base de datos restaurada desde {c['repo']}@{c['branch']} ({kb} KB comprimidos).")
        return {"enabled": True, "restored": True, "size_kb": kb}
    except Exception as exc:
        msg = str(exc)
        _STATE["last_error"] = msg
        print(f"[CloudPersistence] Error restaurando snapshot (se continuará con inicio normal): {msg}")
        return {"enabled": True, "restored": False, "error": msg}


def backup_db_to_cloud(db_path: Path, reason: str = "sync") -> dict[str, Any]:
    """
    Capture a consistent SQLite snapshot and push it as a single-commit orphan branch
    on GitHub (`data-state`), keeping repo size flat and never triggering `main` redeploys.
    """
    c = _cfg()
    if not c["token"] or not c["repo"]:
        return {"enabled": False, "saved": False, "message": "Persistencia en la nube no configurada (solo disco local)."}

    with _BACKUP_LOCK:
        try:
            gz_bytes = create_sqlite_gz_snapshot(db_path)
            b64_content = base64.b64encode(gz_bytes).decode("ascii")
            size_kb = round(len(gz_bytes) / 1024.0, 1)
            base_api = f"https://api.github.com/repos/{c['repo']}"
            commit_msg = f"SEYSES DB snapshot: {reason} ({now_iso()})"

            # 1. Create blob
            st, body = _gh_request(
                "POST",
                f"{base_api}/git/blobs",
                c["token"],
                {"content": b64_content, "encoding": "base64"},
            )
            if st == 409:
                # Brand-new completely empty repository: initialize via Contents API
                encoded_path = urllib.parse.quote(c["path"], safe="/")
                st_put, body_put = _gh_request(
                    "PUT",
                    f"{base_api}/contents/{encoded_path}",
                    c["token"],
                    {"message": commit_msg, "content": b64_content, "branch": c["branch"]},
                )
                if st_put not in (200, 201):
                    raise RuntimeError(f"GitHub Contents PUT HTTP {st_put}: {body_put.decode('utf-8', 'ignore')[:200]}")
            else:
                if st not in (200, 201):
                    raise RuntimeError(f"GitHub blob HTTP {st}: {body.decode('utf-8', 'ignore')[:200]}")
                blob_sha = json.loads(body)["sha"]

                # 2. Create single-file tree
                st, body = _gh_request(
                    "POST",
                    f"{base_api}/git/trees",
                    c["token"],
                    {"tree": [{"path": c["path"], "mode": "100644", "type": "blob", "sha": blob_sha}]},
                )
                if st not in (200, 201):
                    raise RuntimeError(f"GitHub tree HTTP {st}: {body.decode('utf-8', 'ignore')[:200]}")
                tree_sha = json.loads(body)["sha"]

                # 3. Create orphan commit (parents: []) so binary snapshots never bloat Git history
                st, body = _gh_request(
                    "POST",
                    f"{base_api}/git/commits",
                    c["token"],
                    {"message": commit_msg, "tree": tree_sha, "parents": []},
                )
                if st not in (200, 201):
                    raise RuntimeError(f"GitHub commit HTTP {st}: {body.decode('utf-8', 'ignore')[:200]}")
                commit_sha = json.loads(body)["sha"]

                # 4. Point dedicated data branch to this commit (create if absent)
                encoded_branch = urllib.parse.quote(c["branch"], safe="/")
                st, body = _gh_request(
                    "PATCH",
                    f"{base_api}/git/refs/heads/{encoded_branch}",
                    c["token"],
                    {"sha": commit_sha, "force": True},
                )
                if st in (404, 422):
                    st2, body2 = _gh_request(
                        "POST",
                        f"{base_api}/git/refs",
                        c["token"],
                        {"ref": f"refs/heads/{c['branch']}", "sha": commit_sha},
                    )
                    if st2 not in (200, 201):
                        raise RuntimeError(f"GitHub ref create HTTP {st2}: {body2.decode('utf-8', 'ignore')[:200]}")
                elif st != 200:
                    raise RuntimeError(f"GitHub ref update HTTP {st}: {body.decode('utf-8', 'ignore')[:200]}")

            _STATE["last_backup_at"] = now_iso()
            _STATE["last_backup_ok"] = True
            _STATE["last_backup_size_kb"] = size_kb
            _STATE["last_backup_reason"] = reason
            _STATE["last_error"] = None
            print(f"[CloudPersistence] Snapshot guardado en {c['repo']}@{c['branch']} ({size_kb} KB, motivo: {reason}).")
            return {
                "enabled": True,
                "saved": True,
                "size_kb": size_kb,
                "branch": c["branch"],
                "saved_at": _STATE["last_backup_at"],
                "message": f"Datos guardados permanentemente en la nube ({size_kb} KB).",
            }
        except Exception as exc:
            msg = str(exc)
            _STATE["last_backup_at"] = now_iso()
            _STATE["last_backup_ok"] = False
            _STATE["last_backup_reason"] = reason
            _STATE["last_error"] = msg
            print(f"[CloudPersistence] Error guardando snapshot: {msg}")
            return {
                "enabled": True,
                "saved": False,
                "error": msg,
                "message": f"Los datos se guardaron localmente, pero falló el respaldo en la nube: {msg}",
            }


def schedule_cloud_backup(db_path: Path, reason: str = "mutation", delay_seconds: float = 2.0) -> None:
    """Schedule a debounced background cloud backup after any successful write request."""
    global _DEBOUNCE_TIMER
    if not is_cloud_persistence_enabled():
        return
    with _DEBOUNCE_LOCK:
        if _DEBOUNCE_TIMER is not None:
            _DEBOUNCE_TIMER.cancel()
        timer = threading.Timer(delay_seconds, backup_db_to_cloud, args=(db_path, reason))
        timer.daemon = True
        _DEBOUNCE_TIMER = timer
        timer.start()
