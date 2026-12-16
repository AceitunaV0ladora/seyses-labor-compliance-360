"""
Criticality-Based Automated Email Alert Engine for SEYSES Labor Compliance 360.

Routing Rules:
- BAJO (1-4) & MEDIO / Moderado (5-9):
    To: Empresa contratista o subcontratista que presenta el incumplimiento
    CC: Statkraft (default demo: mcencara@seyses.com)
    Purpose: Solicitud formal de subsanación correspondiente.
- ALTO (10-15) & CRITICO (16-25):
    To: Alerta directa a Statkraft (default demo: mcencara@seyses.com)
    CC: Coordinación SEYSES (opcional si está configurado)
    Purpose: Alerta preventiva/prioritaria para minimizar exposición a contingencias o sanciones laborales.

Supported Real Delivery Providers (auto-detected via env vars, zero extra dependencies):
1. Brevo HTTP API   (BREVO_API_KEY + EMAIL_FROM) — recommended for Render Free (HTTPS 443)
2. Resend HTTP API  (RESEND_API_KEY + EMAIL_FROM) — HTTPS 443
3. SMTP (TLS/SSL)   (SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASS, EMAIL_FROM) — Gmail / Outlook / Office 365
4. Simulado         (when no external provider env var is configured; logs full HTML preview in email_outbox)
"""
from __future__ import annotations

import html
import json
import os
import smtplib
import ssl
import urllib.error
import urllib.request
from email.message import EmailMessage
from typing import Any

from app.config import fmt_date_pe, fmt_pen, now_iso
from app.db import Database, new_id
from app.engines.risk_engine import RISK_LEVEL_BY_CODE, evaluate_risk

DEFAULT_STATKRAFT_EMAIL = "mcencara@seyses.com"


def _parse_email_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    out: list[str] = []
    for part in raw.replace(";", ",").split(","):
        addr = part.strip()
        if addr and "@" in addr and addr not in out:
            out.append(addr)
    return out


def get_provider_status() -> dict[str, Any]:
    brevo_key = os.environ.get("BREVO_API_KEY", "").strip()
    resend_key = os.environ.get("RESEND_API_KEY", "").strip()
    smtp_host = os.environ.get("SMTP_HOST", "").strip()
    smtp_user = os.environ.get("SMTP_USER", "").strip()
    smtp_pass = os.environ.get("SMTP_PASS", "").strip()
    email_from = os.environ.get("EMAIL_FROM", "").strip() or smtp_user or "alertas@seyses-compliance.pe"
    email_from_name = os.environ.get("EMAIL_FROM_NAME", "SEYSES Labor Compliance 360").strip()

    if brevo_key:
        provider = "brevo"
        label = "Brevo API (Envío real HTTPS activo)"
    elif resend_key:
        provider = "resend"
        label = "Resend API (Envío real HTTPS activo)"
    elif smtp_host and smtp_user and smtp_pass:
        provider = "smtp"
        label = f"SMTP ({smtp_host}) — Envío real activo"
    else:
        provider = "simulado"
        label = "Modo Simulación Visual (configure BREVO_API_KEY o SMTP en Render para envío real)"

    return {
        "provider": provider,
        "real_delivery": provider != "simulado",
        "label": label,
        "from_email": email_from,
        "from_name": email_from_name,
    }


def get_email_settings(db: Database) -> dict[str, Any]:
    row = db.fetch_one("SELECT * FROM email_settings WHERE id = 'default'")
    if not row:
        default_st = os.environ.get("STATKRAFT_ALERT_EMAIL", DEFAULT_STATKRAFT_EMAIL).strip() or DEFAULT_STATKRAFT_EMAIL
        now = now_iso()
        db.execute(
            """INSERT OR IGNORE INTO email_settings
               (id, statkraft_email, seyses_cc_email, demo_override_contractor_email,
                auto_send_on_create, auto_send_on_notify, auto_send_on_escalate, updated_at)
               VALUES ('default', ?, '', '', 1, 1, 1, ?)""",
            (default_st, now),
        )
        row = db.fetch_one("SELECT * FROM email_settings WHERE id = 'default'")
    return row


def update_email_settings(
    db: Database,
    statkraft_email: str,
    seyses_cc_email: str = "",
    demo_override_contractor_email: str = "",
    auto_send_on_create: bool = True,
    auto_send_on_notify: bool = True,
    auto_send_on_escalate: bool = True,
    updated_by: str | None = None,
) -> dict[str, Any]:
    get_email_settings(db)
    now = now_iso()
    st_clean = statkraft_email.strip() or DEFAULT_STATKRAFT_EMAIL
    db.execute(
        """UPDATE email_settings
           SET statkraft_email = ?, seyses_cc_email = ?, demo_override_contractor_email = ?,
               auto_send_on_create = ?, auto_send_on_notify = ?, auto_send_on_escalate = ?,
               updated_by = ?, updated_at = ?
           WHERE id = 'default'""",
        (
            st_clean,
            seyses_cc_email.strip(),
            demo_override_contractor_email.strip(),
            1 if auto_send_on_create else 0,
            1 if auto_send_on_notify else 0,
            1 if auto_send_on_escalate else 0,
            updated_by,
            now,
        ),
    )
    return get_email_settings(db)


def resolve_alert_routing(
    criticality: str,
    contractor_email: str | None,
    settings: dict[str, Any],
) -> dict[str, Any]:
    """
    Determine exact To/CC recipients according to SEYSES/Statkraft criticality rules:
    - BAJO / MEDIO (Moderado): To = Contractor, CC = Statkraft
    - ALTO / CRITICO:          To = Statkraft (direct alert), CC = SEYSES coordination (optional)
    """
    crit = (criticality or "BAJO").strip().upper()
    statkraft_list = _parse_email_list(settings.get("statkraft_email") or DEFAULT_STATKRAFT_EMAIL)
    seyses_cc = _parse_email_list(settings.get("seyses_cc_email"))
    override_ctr = _parse_email_list(settings.get("demo_override_contractor_email"))
    ctr_list = override_ctr if override_ctr else _parse_email_list(contractor_email)

    if crit in ("ALTO", "CRITICO"):
        to_list = statkraft_list or [DEFAULT_STATKRAFT_EMAIL]
        cc_list = [e for e in seyses_cc if e not in to_list]
        return {
            "routing_rule": "ALERTA_DIRECTA_STATKRAFT",
            "routing_label": "Alerta Directa a Statkraft (Nivel Alto / Crítico)",
            "to": to_list,
            "cc": cc_list,
        }

    # BAJO or MEDIO (Moderado)
    to_list = ctr_list if ctr_list else (statkraft_list or [DEFAULT_STATKRAFT_EMAIL])
    cc_list = [e for e in (statkraft_list + seyses_cc) if e not in to_list]
    return {
        "routing_rule": "CONTRATISTA_CC_STATKRAFT",
        "routing_label": "Notificación a Contratista con Copia a Statkraft (Nivel Bajo / Moderado)",
        "to": to_list,
        "cc": cc_list,
    }


def build_finding_alert_html(finding: dict[str, Any], routing: dict[str, Any]) -> tuple[str, str]:
    """Build corporate SEYSES HTML email subject & body for a finding alert."""
    crit = (finding.get("criticality") or "BAJO").upper()
    rmeta = RISK_LEVEL_BY_CODE.get(crit, RISK_LEVEL_BY_CODE["BAJO"])
    risk_label = rmeta["label"]
    prob = int(finding.get("probability") or 2)
    imp = int(finding.get("impact") or 2)
    score = int(finding.get("risk_score") or (prob * imp))
    action = finding.get("supervision_action") or evaluate_risk(prob, imp)["supervision_action"]

    code = finding.get("code") or "HALLAZGO"
    contractor_name = finding.get("contractor_name") or "Empresa Contratista"
    period_code = finding.get("period_code") or ""
    worker_name = finding.get("worker_name") or "General / Empresa"
    req_code = finding.get("requirement_code") or "REQ-01"
    concept = finding.get("labor_concept") or "Obligación laboral"
    desc = finding.get("description") or ""
    legal = finding.get("legal_basis") or "Legislación Laboral Peruana"
    pend_pen = fmt_pen(finding.get("contingency_pending") or "0.00")
    conf_pen = fmt_pen(finding.get("contingency_confirmed") or "0.00")
    due_date = fmt_date_pe(finding.get("remediation_due_date"))

    badge_styles = {
        "BAJO": ("#E4F4EA", "#166534", "#7FC296"),
        "MEDIO": ("#FEF6CC", "#854D0E", "#D97706"),
        "ALTO": ("#FDE6D2", "#9A3412", "#EA580C"),
        "CRITICO": ("#FADBD8", "#991B1B", "#C53030"),
    }
    bg_b, fg_b, brd_b = badge_styles.get(crit, badge_styles["BAJO"])
    is_high_alert = routing["routing_rule"] == "ALERTA_DIRECTA_STATKRAFT"

    if is_high_alert:
        subject = f"[ALERTA {risk_label.upper()} SEYSES] Exposición laboral – {contractor_name} · {code} ({period_code})"
        intro = (
            f"Estimado equipo de <strong>Statkraft Perú</strong>,<br><br>"
            f"Como resultado de la supervisión laboral realizada por <strong>SEYSES</strong>, se emite la presente "
            f"<strong>alerta directa de riesgo {html.escape(risk_label.lower())}</strong> correspondiente a la empresa "
            f"contratista <strong>{html.escape(contractor_name)}</strong>, a fin de que puedan adoptar oportunamente las "
            f"medidas preventivas y correctivas necesarias para minimizar su exposición a contingencias o sanciones laborales."
        )
        cta_title = "Acción de Supervisión y Escalamiento Recomendada"
    else:
        subject = f"[SEYSES | Riesgo {risk_label}] Solicitud de subsanación – {code} ({contractor_name} · {period_code})"
        intro = (
            f"Estimado equipo de <strong>{html.escape(contractor_name)}</strong> (con copia a <strong>Statkraft Perú</strong>),<br><br>"
            f"Durante la auditoría laboral mensual del periodo <strong>{html.escape(period_code)}</strong> se ha identificado "
            f"el siguiente hallazgo de nivel <strong>{html.escape(risk_label)}</strong>. Agradecemos gestionar la subsanación "
            f"correspondiente y cargar la evidencia acreditada en la plataforma SEYSES Labor Compliance 360 dentro del plazo indicado."
        )
        cta_title = "Acción Solicitada para Subsanación"

    html_body = f"""<!DOCTYPE html>
<html lang="es">
<body style="margin:0;padding:0;background:#F4F5F6;font-family:Arial,Helvetica,sans-serif;color:#22262E;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#F4F5F6;padding:24px 12px;">
    <tr>
      <td align="center">
        <table role="presentation" width="640" cellspacing="0" cellpadding="0" style="max-width:640px;width:100%;background:#FFFFFF;border:1px solid #D5E0E5;border-top:4px solid #117894;">
          <tr>
            <td style="background:#3B414E;color:#FFFFFF;padding:18px 24px;">
              <div style="font-size:18px;font-weight:700;letter-spacing:0.04em;">SEYSES <span style="color:#86B5D8;font-weight:400;">| Labor Compliance 360</span></div>
              <div style="font-size:11px;color:#BFCED5;margin-top:4px;">Supervisión y Acreditación Laboral · Statkraft Perú</div>
            </td>
          </tr>
          <tr>
            <td style="padding:20px 24px 10px;">
              <div style="display:inline-block;background:{bg_b};color:{fg_b};border:1px solid {brd_b};padding:5px 12px;font-size:12px;font-weight:700;border-radius:3px;">
                RIESGO {html.escape(risk_label.upper())} · Puntaje P×I = {prob} × {imp} = {score}
              </div>
              <div style="font-size:11px;color:#5A6373;margin-top:6px;">
                Regla aplicada: <strong>{html.escape(routing['routing_label'])}</strong>
              </div>
              <p style="font-size:13.5px;line-height:1.55;margin:14px 0 16px;">{intro}</p>

              <table width="100%" cellspacing="0" cellpadding="8" style="border-collapse:collapse;font-size:12.5px;border:1px solid #D5E0E5;">
                <tr style="background:#EEF3F6;">
                  <td width="34%" style="font-weight:700;border-bottom:1px solid #D5E0E5;">Código de Hallazgo</td>
                  <td style="border-bottom:1px solid #D5E0E5;font-family:Consolas,monospace;"><strong>{html.escape(code)}</strong> ({html.escape(req_code)})</td>
                </tr>
                <tr>
                  <td style="font-weight:700;border-bottom:1px solid #D5E0E5;">Empresa Contratista</td>
                  <td style="border-bottom:1px solid #D5E0E5;">{html.escape(contractor_name)} · Periodo {html.escape(period_code)}</td>
                </tr>
                <tr style="background:#F6F8F9;">
                  <td style="font-weight:700;border-bottom:1px solid #D5E0E5;">Trabajador / Alcance</td>
                  <td style="border-bottom:1px solid #D5E0E5;">{html.escape(worker_name)}</td>
                </tr>
                <tr>
                  <td style="font-weight:700;border-bottom:1px solid #D5E0E5;">Concepto Laboral</td>
                  <td style="border-bottom:1px solid #D5E0E5;"><strong>{html.escape(concept)}</strong></td>
                </tr>
                <tr style="background:#F6F8F9;">
                  <td style="font-weight:700;border-bottom:1px solid #D5E0E5;">Detalle Técnico</td>
                  <td style="border-bottom:1px solid #D5E0E5;">{html.escape(desc)}<br><span style="color:#5A6373;font-size:11px;">Base normativa: {html.escape(legal)}</span></td>
                </tr>
                <tr>
                  <td style="font-weight:700;border-bottom:1px solid #D5E0E5;">Contingencia Económica</td>
                  <td style="border-bottom:1px solid #D5E0E5;font-family:Consolas,monospace;">Confirmada: <strong>{html.escape(conf_pen)}</strong> &nbsp;|&nbsp; Pendiente: <strong style="color:#C53030;">{html.escape(pend_pen)}</strong></td>
                </tr>
                <tr style="background:#F6F8F9;">
                  <td style="font-weight:700;">Plazo Límite Subsanación</td>
                  <td><strong>{html.escape(due_date)}</strong></td>
                </tr>
              </table>

              <div style="margin-top:16px;padding:12px 14px;background:#EEF3F6;border-left:4px solid {brd_b};font-size:12.5px;">
                <div style="font-weight:700;color:#3B414E;margin-bottom:4px;">{html.escape(cta_title)}</div>
                <div>{html.escape(action)}</div>
              </div>
            </td>
          </tr>
          <tr>
            <td style="padding:14px 24px 18px;font-size:11px;color:#5A6373;border-top:1px solid #D5E0E5;">
              Notificación generada automáticamente por <strong>SEYSES Labor Compliance 360</strong> · Zona horaria: America/Lima · Moneda: PEN (S/).
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""
    return subject, html_body


def _deliver_via_brevo(
    to_list: list[str], cc_list: list[str], subject: str, html_body: str, from_email: str, from_name: str, api_key: str
) -> None:
    payload: dict[str, Any] = {
        "sender": {"name": from_name, "email": from_email},
        "to": [{"email": e} for e in to_list],
        "subject": subject,
        "htmlContent": html_body,
    }
    if cc_list:
        payload["cc"] = [{"email": e} for e in cc_list]
    req = urllib.request.Request(
        "https://api.brevo.com/v3/smtp/email",
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
    )
    req.add_header("api-key", api_key)
    req.add_header("Content-Type", "application/json")
    req.add_header("Accept", "application/json")
    with urllib.request.urlopen(req, timeout=20) as resp:
        if resp.status not in (200, 201, 202):
            raise RuntimeError(f"Brevo HTTP {resp.status}")


def _deliver_via_resend(
    to_list: list[str], cc_list: list[str], subject: str, html_body: str, from_email: str, from_name: str, api_key: str
) -> None:
    payload: dict[str, Any] = {
        "from": f"{from_name} <{from_email}>",
        "to": to_list,
        "subject": subject,
        "html": html_body,
    }
    if cc_list:
        payload["cc"] = cc_list
    req = urllib.request.Request(
        "https://api.resend.com/emails",
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
    )
    req.add_header("Authorization", f"Bearer {api_key}")
    req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=20) as resp:
        if resp.status not in (200, 201, 202):
            raise RuntimeError(f"Resend HTTP {resp.status}")


def _deliver_via_smtp(
    to_list: list[str], cc_list: list[str], subject: str, html_body: str, from_email: str, from_name: str
) -> None:
    host = os.environ.get("SMTP_HOST", "").strip()
    port = int(os.environ.get("SMTP_PORT", "587"))
    user = os.environ.get("SMTP_USER", "").strip()
    pwd = os.environ.get("SMTP_PASS", "").strip()
    use_ssl = os.environ.get("SMTP_USE_SSL", "").strip().lower() in ("1", "true", "yes") or port == 465

    msg = EmailMessage()
    msg["From"] = f"{from_name} <{from_email}>"
    msg["To"] = ", ".join(to_list)
    if cc_list:
        msg["Cc"] = ", ".join(cc_list)
    msg["Subject"] = subject
    msg.set_content("Notificación de SEYSES Labor Compliance 360. Visualice este mensaje en formato HTML.")
    msg.add_alternative(html_body, subtype="html")

    if use_ssl:
        ctx = ssl.create_default_context()
        with smtplib.SMTP_SSL(host, port, context=ctx, timeout=20) as srv:
            srv.login(user, pwd)
            srv.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=20) as srv:
            srv.ehlo()
            srv.starttls(context=ssl.create_default_context())
            srv.ehlo()
            srv.login(user, pwd)
            srv.send_message(msg)


def _deliver_email(to_list: list[str], cc_list: list[str], subject: str, html_body: str) -> tuple[str, str, str | None]:
    """Send email through the configured provider or record in simulation mode. Returns (provider, status, error)."""
    pinfo = get_provider_status()
    provider = pinfo["provider"]
    if provider == "simulado":
        return "simulado", "SIMULADO", None

    try:
        if provider == "brevo":
            _deliver_via_brevo(
                to_list, cc_list, subject, html_body,
                pinfo["from_email"], pinfo["from_name"], os.environ["BREVO_API_KEY"].strip(),
            )
        elif provider == "resend":
            _deliver_via_resend(
                to_list, cc_list, subject, html_body,
                pinfo["from_email"], pinfo["from_name"], os.environ["RESEND_API_KEY"].strip(),
            )
        elif provider == "smtp":
            _deliver_via_smtp(
                to_list, cc_list, subject, html_body,
                pinfo["from_email"], pinfo["from_name"],
            )
        return provider, "ENVIADO", None
    except urllib.error.HTTPError as exc:
        err_txt = exc.read().decode("utf-8", "ignore")[:260] if exc.fp else str(exc)
        return provider, "ERROR", f"HTTP {exc.code}: {err_txt}"
    except Exception as exc:
        return provider, "ERROR", str(exc)[:260]


def dispatch_finding_alert(
    db: Database,
    finding_id: str,
    triggered_by: str | None = None,
) -> dict[str, Any]:
    """Load finding + contractor context, resolve criticality routing, deliver email, and log in email_outbox."""
    finding = db.fetch_one(
        """SELECT f.*, c.business_name AS contractor_name, c.contact_email AS contractor_email,
                  sp.period_code, w.full_name AS worker_name
           FROM findings f
           JOIN contractors c ON c.id = f.contractor_id
           JOIN supervision_periods sp ON sp.id = f.period_id
           LEFT JOIN workers w ON w.id = f.worker_id
           WHERE f.id = ?""",
        (finding_id,),
    )
    if not finding:
        raise ValueError("Hallazgo no encontrado para envío de alerta.")

    settings = get_email_settings(db)
    routing = resolve_alert_routing(finding["criticality"], finding.get("contractor_email"), settings)
    subject, html_body = build_finding_alert_html(finding, routing)
    provider, status, err_msg = _deliver_email(routing["to"], routing["cc"], subject, html_body)

    out_id = new_id()
    now = now_iso()
    db.execute(
        """INSERT INTO email_outbox
           (id, finding_id, finding_code, contractor_id, contractor_name, period_code,
            criticality, risk_score, routing_rule, to_emails, cc_emails, subject, html_body,
            provider, delivery_status, error_message, triggered_by, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            out_id,
            finding["id"],
            finding["code"],
            finding["contractor_id"],
            finding["contractor_name"],
            finding["period_code"],
            finding["criticality"],
            int(finding.get("risk_score") or 0),
            routing["routing_rule"],
            ", ".join(routing["to"]),
            ", ".join(routing["cc"]),
            subject,
            html_body,
            provider,
            status,
            err_msg,
            triggered_by or "sistema",
            now,
        ),
    )
    entry = db.fetch_one("SELECT * FROM email_outbox WHERE id = ?", (out_id,))
    return {
        "entry": entry,
        "routing": routing,
        "provider": provider,
        "delivery_status": status,
        "error": err_msg,
    }


def send_test_email(db: Database, triggered_by: str | None = None) -> dict[str, Any]:
    """Send a connectivity verification email to the configured Statkraft demo address."""
    settings = get_email_settings(db)
    to_list = _parse_email_list(settings.get("statkraft_email") or DEFAULT_STATKRAFT_EMAIL) or [DEFAULT_STATKRAFT_EMAIL]
    subject = "[SEYSES Labor Compliance 360] Correo de Prueba – Alertas Automáticas Statkraft"
    html_body = f"""<!DOCTYPE html>
<html lang="es"><body style="font-family:Arial,sans-serif;background:#F4F5F6;padding:24px;">
  <div style="max-width:600px;margin:0 auto;background:#FFFFFF;border:1px solid #D5E0E5;border-top:4px solid #117894;">
    <div style="background:#3B414E;color:#FFFFFF;padding:16px 22px;">
      <strong>SEYSES | Labor Compliance 360</strong>
      <div style="font-size:11px;color:#BFCED5;margin-top:3px;">Verificación de Alertas Automáticas por Criticidad</div>
    </div>
    <div style="padding:20px 22px;font-size:13.5px;color:#22262E;line-height:1.55;">
      <p style="margin-top:0;">Este es un <strong>correo de prueba</strong> enviado desde <strong>SEYSES Labor Compliance 360</strong> hacia el perfil simulado de <strong>Statkraft</strong> (<code>{html.escape(', '.join(to_list))}</code>).</p>
      <ul>
        <li><strong>Bajo / Moderado:</strong> notificación a la contratista con copia (CC) a Statkraft solicitando subsanación.</li>
        <li><strong>Alto / Crítico:</strong> alerta directa a Statkraft para medidas preventivas y correctivas oportunas.</li>
      </ul>
      <p style="font-size:11.5px;color:#5A6373;margin-bottom:0;">Enviado el {html.escape(now_iso())} · America/Lima</p>
    </div>
  </div>
</body></html>"""
    provider, status, err_msg = _deliver_email(to_list, [], subject, html_body)
    out_id = new_id()
    now = now_iso()
    db.execute(
        """INSERT INTO email_outbox
           (id, finding_code, contractor_name, period_code, criticality, risk_score,
            routing_rule, to_emails, cc_emails, subject, html_body, provider,
            delivery_status, error_message, triggered_by, created_at)
           VALUES (?, 'TEST-SMTP', 'Statkraft Perú (Demo)', 'DEMO', 'ALTO', 12,
                   'PRUEBA', ?, '', ?, ?, ?, ?, ?, ?, ?)""",
        (out_id, ", ".join(to_list), subject, html_body, provider, status, err_msg, triggered_by or "sistema", now),
    )
    entry = db.fetch_one("SELECT * FROM email_outbox WHERE id = ?", (out_id,))
    return {"entry": entry, "provider": provider, "delivery_status": status, "error": err_msg}
