"""Document Storage Security, Versioned Persistence, and Local OCR/Field Extraction Engine."""
from __future__ import annotations

import csv
import hashlib
import io
import re
import zipfile
from pathlib import Path
from typing import Any

import openpyxl

from app.config import ALLOWED_EXTENSIONS, MAX_UPLOAD_BYTES, STORAGE_DIR, now_iso
from app.db import Database, new_id

RUC_PATTERN = re.compile(r"\b(10|20)\d{9}\b")
DNI_PATTERN = re.compile(r"\b\d{8}\b")
PERIOD_PATTERN = re.compile(r"\b(202\d[-/](0[1-9]|1[0-2]))\b")
AMOUNT_PATTERN = re.compile(r"(?:S/\s*|PEN\s*)(\d{1,3}(?:,\d{3})*(?:\.\d{2})|\d+\.\d{2})")


def validate_upload_file(filename: str, content: bytes) -> tuple[bool, str]:
    """Validate file extension, size limit, and ZIP safety (anti zip-slip / zip-bomb)."""
    if not filename:
        return False, "Nombre de archivo vacío."
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        return False, f"Extensión no permitida ({ext}). Permitidas: {', '.join(sorted(ALLOWED_EXTENSIONS))}"
    if len(content) == 0:
        return False, "El archivo está vacío (0 bytes)."
    if len(content) > MAX_UPLOAD_BYTES:
        return False, f"El archivo supera el límite máximo permitido ({MAX_UPLOAD_BYTES // (1024 * 1024)} MB)."

    if ext == ".zip":
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as zf:
                total_uncompressed = 0
                for info in zf.infolist():
                    if ".." in info.filename or info.filename.startswith("/") or info.filename.startswith("\\"):
                        return False, "Archivo ZIP rechazado por seguridad (ruta maliciosa Zip-Slip)."
                    inner_ext = Path(info.filename).suffix.lower()
                    if inner_ext and inner_ext not in ALLOWED_EXTENSIONS:
                        return False, f"El ZIP contiene un archivo con extensión no permitida ({inner_ext})."
                    total_uncompressed += info.file_size
                if total_uncompressed > MAX_UPLOAD_BYTES * 3:
                    return False, "Archivo ZIP rechazado por exceder el límite seguro de descompresión."
        except zipfile.BadZipFile:
            return False, "Archivo ZIP corrupto o inválido."

    return True, "OK"


def save_versioned_document(
    db: Database,
    period_requirement_id: str,
    period_id: str,
    contractor_id: str,
    requirement_code: str,
    filename: str,
    content: bytes,
    mime_type: str,
    uploader_id: str,
    component_code: str | None = None,
    uploader_comment: str = "",
    is_remediation_doc: bool = False,
    finding_id: str | None = None,
    doc_issue_date: str | None = None,
    doc_expiry_date: str | None = None,
    is_marsh_evidence: bool = False,
) -> dict[str, Any]:
    """
    Persist an immutable document version to local S3-compatible storage and register in DB.
    NEVER deletes previous versions when uploading replacements or remediations.
    Detects duplicate files via SHA-256 hash.
    """
    ok, msg = validate_upload_file(filename, content)
    if not ok:
        raise ValueError(msg)

    sha256_hash = hashlib.sha256(content).hexdigest()
    now = now_iso()

    with db.session() as conn:
        # Determine next version number for this period_requirement + component
        ver_row = conn.execute(
            """SELECT COALESCE(MAX(version_number), 0) AS max_ver
               FROM documents
               WHERE period_requirement_id = ? AND COALESCE(component_code, '') = COALESCE(?, '')""",
            (period_requirement_id, component_code),
        ).fetchone()
        version_number = int(ver_row["max_ver"]) + 1

        # Mark earlier versions as non-current WITHOUT deleting them
        conn.execute(
            """UPDATE documents SET is_current_version = 0
               WHERE period_requirement_id = ? AND COALESCE(component_code, '') = COALESCE(?, '')""",
            (period_requirement_id, component_code),
        )

        # Check SHA-256 duplicate within the same contractor
        dup_row = conn.execute(
            """SELECT id FROM documents
               WHERE contractor_id = ? AND sha256_hash = ?
               ORDER BY created_at ASC LIMIT 1""",
            (contractor_id, sha256_hash),
        ).fetchone()
        is_duplicate = 1 if dup_row else 0
        dup_id = dup_row["id"] if dup_row else None

        doc_id = new_id()
        safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", Path(filename).name)
        rel_dir = Path(contractor_id) / period_id / requirement_code
        abs_dir = STORAGE_DIR / rel_dir
        abs_dir.mkdir(parents=True, exist_ok=True)
        stored_name = f"v{version_number}_{doc_id[:8]}_{safe_name}"
        abs_path = abs_dir / stored_name
        abs_path.write_bytes(content)
        stored_rel = str((rel_dir / stored_name).as_posix())

        conn.execute(
            """INSERT INTO documents
               (id, period_requirement_id, period_id, contractor_id, requirement_code, component_code,
                version_number, is_current_version, is_remediation_doc, finding_id, original_filename,
                stored_path, mime_type, file_size_bytes, sha256_hash, is_duplicate_hash,
                duplicate_of_document_id, doc_issue_date, doc_expiry_date, is_marsh_evidence,
                marsh_validated, uploader_id, uploader_comment, review_status, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, 'PENDIENTE', ?)""",
            (
                doc_id, period_requirement_id, period_id, contractor_id, requirement_code, component_code,
                version_number, 1 if is_remediation_doc else 0, finding_id, filename,
                stored_rel, mime_type or "application/octet-stream", len(content), sha256_hash,
                is_duplicate, dup_id, doc_issue_date, doc_expiry_date,
                1 if is_marsh_evidence else 0, uploader_id, uploader_comment, now,
            ),
        )

        # Update submitted count and doc_status on period_requirements
        cnt_row = conn.execute(
            """SELECT COUNT(*) AS cnt FROM documents
               WHERE period_requirement_id = ? AND is_current_version = 1""",
            (period_requirement_id,),
        ).fetchone()
        pr_row = conn.execute(
            "SELECT doc_status FROM period_requirements WHERE id = ?",
            (period_requirement_id,),
        ).fetchone()
        new_status = pr_row["doc_status"]
        if is_remediation_doc:
            new_status = "SUBSANACION_PRESENTADA"
        elif new_status in ("PENDIENTE", "BORRADOR", "VENCIDO"):
            new_status = "BORRADOR"

        conn.execute(
            """UPDATE period_requirements
               SET submitted_docs_count = ?, doc_status = ?, last_updated_at = ?
               WHERE id = ?""",
            (int(cnt_row["cnt"]), new_status, now, period_requirement_id),
        )

    extractions = run_local_extraction(db, doc_id, filename, content)
    return {
        "id": doc_id,
        "version_number": version_number,
        "sha256_hash": sha256_hash,
        "is_duplicate_hash": bool(is_duplicate),
        "duplicate_of_document_id": dup_id,
        "extractions_count": len(extractions),
    }


def _extract_text_from_pdf_bytes(content: bytes) -> str:
    """Lightweight local PDF text extractor for uncompressed/simple text streams without external services."""
    try:
        raw = content.decode("latin-1", errors="ignore")
        chunks = re.findall(r"\(([^()]{2,200})\)", raw)
        joined = " ".join(c.replace("\\(", "(").replace("\\)", ")") for c in chunks)
        return joined.strip()
    except Exception:
        return ""


def run_local_extraction(db: Database, document_id: str, filename: str, content: bytes) -> list[dict[str, Any]]:
    """
    Local Document Automation / OCR Assistant (zero external AI data transfer).
    Preserves source location (page/cell), raw value, normalized value, confidence, and review status.
    Never invents data: illegible/raster files are flagged REVISION_HUMANA_REQUERIDA.
    """
    ext = Path(filename).suffix.lower()
    extracted: list[dict[str, Any]] = []
    now = now_iso()

    def add_field(loc: str, field: str, raw_val: str, norm_val: str, conf: float, status: str = "PENDIENTE_REVISION"):
        extracted.append({
            "id": new_id(),
            "document_id": document_id,
            "source_location": loc,
            "field_name": field,
            "raw_value": str(raw_val)[:300],
            "normalized_value": str(norm_val)[:300],
            "confidence": round(conf, 2),
            "review_status": status,
            "created_at": now,
        })

    text_blocks: list[tuple[str, str]] = []

    if ext in (".txt", ".csv"):
        decoded = content.decode("utf-8", errors="ignore")
        if ext == ".csv":
            reader = csv.reader(io.StringIO(decoded))
            for r_idx, row in enumerate(reader, start=1):
                if r_idx > 40:
                    break
                text_blocks.append((f"CSV Fila {r_idx}", " | ".join(row)))
        else:
            text_blocks.append(("Texto Página 1", decoded))
    elif ext == ".xlsx":
        try:
            wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True)
            for sheet_name in wb.sheetnames[:3]:
                ws = wb[sheet_name]
                for r_idx, row in enumerate(ws.iter_rows(max_row=35, values_only=True), start=1):
                    vals = [str(v) for v in row if v is not None]
                    if vals:
                        text_blocks.append((f"{sheet_name}!Fila{r_idx}", " | ".join(vals)))
        except Exception:
            add_field("Archivo Excel", "estado_lectura", "No legible", "REVISION_HUMANA", 0.0, "REVISION_HUMANA_REQUERIDA")
    elif ext == ".pdf":
        pdf_text = _extract_text_from_pdf_bytes(content)
        if pdf_text and len(pdf_text) >= 12:
            text_blocks.append(("PDF Capa Texto Pág. 1", pdf_text))
        else:
            add_field(
                "PDF Pág. 1",
                "ocr_legibilidad",
                "PDF escaneado sin capa de texto digital",
                "REVISION_HUMANA_REQUERIDA",
                0.25,
                "REVISION_HUMANA_REQUERIDA",
            )
    elif ext in (".png", ".jpg", ".jpeg", ".webp"):
        add_field(
            "Imagen Raster",
            "ocr_legibilidad",
            f"Imagen ({filename}) requiere verificación visual o motor OCR local",
            "REVISION_HUMANA_REQUERIDA",
            0.30,
            "REVISION_HUMANA_REQUERIDA",
        )

    seen_keys: set[tuple[str, str]] = set()
    for loc, txt in text_blocks:
        for m in RUC_PATTERN.finditer(txt):
            val = m.group(0)
            if ("ruc", val) not in seen_keys:
                seen_keys.add(("ruc", val))
                add_field(loc, "ruc_empleador", val, val, 0.96)
        for m in PERIOD_PATTERN.finditer(txt):
            val = m.group(1)
            norm = val.replace("/", "-")
            if ("periodo", norm) not in seen_keys:
                seen_keys.add(("periodo", norm))
                add_field(loc, "periodo", val, norm, 0.94)
        for m in DNI_PATTERN.finditer(txt):
            val = m.group(0)
            if ("dni", val) not in seen_keys and len(seen_keys) < 15:
                seen_keys.add(("dni", val))
                add_field(loc, "dni_trabajador", val, val, 0.90)
        for m in AMOUNT_PATTERN.finditer(txt):
            raw_amt = m.group(0)
            norm_amt = m.group(1).replace(",", "")
            if ("importe", norm_amt) not in seen_keys and len(seen_keys) < 20:
                seen_keys.add(("importe", norm_amt))
                add_field(loc, "importe_monetario", raw_amt, norm_amt, 0.88)

    if not extracted:
        add_field("Documento completo", "contenido", "Sin campos estructurados detectados", "REVISION_HUMANA_REQUERIDA", 0.35, "REVISION_HUMANA_REQUERIDA")

    with db.session() as conn:
        for ex in extracted:
            conn.execute(
                """INSERT INTO document_extractions
                   (id, document_id, source_location, field_name, raw_value, normalized_value,
                    confidence, review_status, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    ex["id"], ex["document_id"], ex["source_location"], ex["field_name"],
                    ex["raw_value"], ex["normalized_value"], ex["confidence"],
                    ex["review_status"], ex["created_at"],
                ),
            )
    return extracted
