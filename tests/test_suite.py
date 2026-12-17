"""
Comprehensive Automated Test Suite for SEYSES Labor Compliance 360:
1. 17-Requirement Invariant Tests
2. Deterministic Decimal Payroll & REQ-15 Liquidation Calculation Tests
3. KPI Formulas & Deduplicated Economic Contingencies Tests
4. Multi-Tenant Isolation & Security (MFA, RBAC, Signed Downloads, Immutable Versions & Audit Chain)
5. Full 24-Step End-to-End Acceptance Scenario (Section 36) + Real PDF/XLSX Export Verification
"""
from __future__ import annotations

import io
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import aiohttp
import openpyxl
from aiohttp.test_utils import TestClient, TestServer

import app.api as api_mod
import app.engines.ocr_extractor as ocr_mod
from app.api import create_app
from app.config import AUDIT_EXCEL_PATH
from app.db import Database
from app.engines.kpi_engine import compute_deduplicated_contingencies
from app.engines.payroll_engine import calculate_liquidation_recalc, resolve_effective_worker_regime
from app.engines.risk_engine import evaluate_risk
from app.seed import seed_demo_data
from app.security import compute_totp, verify_audit_chain


class UnitComplianceTests(unittest.TestCase):
    def test_remype_preserves_prior_acquired_rights(self):
        contractor = {"is_remype": 1, "remype_reg_date": "2025-06-01", "default_labor_regime": "REMYPE_PEQUENA"}
        worker_before = {"hire_date": "2024-02-15", "labor_regime": "REMYPE_PEQUENA", "is_remype_applicable": 1}
        worker_after = {"hire_date": "2026-01-10", "labor_regime": "REMYPE_PEQUENA", "is_remype_applicable": 1}
        self.assertEqual(resolve_effective_worker_regime(worker_before, contractor), "REGIMEN_GENERAL")
        self.assertEqual(resolve_effective_worker_regime(worker_after, contractor), "REMYPE_PEQUENA")

    def test_liquidation_req15_deterministic_decimal(self):
        res = calculate_liquidation_recalc(
            computable_remuneration=Decimal("3313.00"),
            labor_regime="REGIMEN_GENERAL",
            cts_months=3, cts_days=15,
            grati_full_months=1,
            vac_months=7, vac_days=15,
            pending_rem=Decimal("1656.50"),
        )
        # Verify exact Decimal outputs
        self.assertEqual(res["grati_trunca_recalc"], Decimal("552.17"))
        self.assertEqual(res["bonif_extra_recalc"], Decimal("49.70"))
        self.assertGreater(res["cts_trunca_recalc"], Decimal("1000.00"))
        self.assertGreater(res["vac_truncas_recalc"], Decimal("2000.00"))

    def test_contingency_deduplication_by_obligation_uid(self):
        # Same obligation observed in both REQ-06 (AFP) and REQ-07 (PLAME) must NOT double-count!
        findings = [
            {
                "obligation_uid": "OBL-SHARED-001",
                "finding_type": "DIFERENCIA_PREVISIONAL",
                "labor_concept": "AFP",
                "requirement_code": "REQ-06",
                "criticality": "ALTO",
                "contingency_potential": "412.47",
                "contingency_confirmed": "115.49",
                "regularized_amount": "0.00",
            },
            {
                "obligation_uid": "OBL-SHARED-001",
                "finding_type": "DOCUMENTO_INCONSISTENTE",
                "labor_concept": "PLAME",
                "requirement_code": "REQ-07",
                "criticality": "MEDIO",
                "contingency_potential": "412.47",
                "contingency_confirmed": "115.49",
                "regularized_amount": "0.00",
            },
            {
                "obligation_uid": "OBL-UNIQUE-002",
                "finding_type": "DIFERENCIA_REMUNERATIVA",
                "labor_concept": "HE 25%",
                "requirement_code": "REQ-01",
                "criticality": "ALTO",
                "contingency_potential": "200.00",
                "contingency_confirmed": "200.00",
                "regularized_amount": "50.00",
            },
        ]
        res = compute_deduplicated_contingencies(findings)
        self.assertEqual(res["unique_obligations_count"], 2)
        self.assertEqual(res["contingency_confirmed"], "315.49")
        self.assertEqual(res["contingency_regularized"], "50.00")
        self.assertEqual(res["contingency_pending"], "265.49")

    def test_risk_evaluation_pxi_methodology(self):
        # Bajo (1-4)
        r_bajo = evaluate_risk(2, 2)
        self.assertEqual(r_bajo["risk_score"], 4)
        self.assertEqual(r_bajo["criticality"], "BAJO")
        # Caso 01: Horas extras — Riesgo moderado (P=2 x I=3 = 6)
        r_c1 = evaluate_risk(2, 3)
        self.assertEqual(r_c1["risk_score"], 6)
        self.assertEqual(r_c1["criticality"], "MEDIO")
        self.assertEqual(r_c1["risk_label"], "Moderado")
        # Caso 02: Horas extras — Riesgo alto (P=3 x I=4 = 12)
        r_c2 = evaluate_risk(3, 4)
        self.assertEqual(r_c2["risk_score"], 12)
        self.assertEqual(r_c2["criticality"], "ALTO")
        # Crítico (16-25): escalar inmediatamente a Statkraft
        r_crit = evaluate_risk(4, 5)
        self.assertEqual(r_crit["risk_score"], 20)
        self.assertEqual(r_crit["criticality"], "CRITICO")
        self.assertIn("Statkraft", r_crit["supervision_action"])

    def test_cloud_persistence_snapshot_and_mocked_github_roundtrip(self):
        import os
        from unittest import mock
        from app.engines import cloud_persistence as cp

        with tempfile.TemporaryDirectory() as tmp:
            src_db = Path(tmp) / "src.db"
            dst_db = Path(tmp) / "dst.db"
            db = Database(src_db)
            db.init_schema()
            db.execute(
                "INSERT INTO users (id, email, full_name, password_hash, password_salt, role, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                ("u1", "admin@seyses.pe", "Admin Test", "hash", "salt123", "SUPERADMIN", "2027-01-01T00:00:00-05:00", "2027-01-01T00:00:00-05:00"),
            )

            # 1. WAL-safe snapshot + verified restore
            gz = cp.create_sqlite_gz_snapshot(src_db)
            self.assertGreater(len(gz), 50)
            self.assertTrue(cp.restore_sqlite_gz_snapshot(gz, dst_db))
            restored = Database(dst_db).fetch_one("SELECT email FROM users WHERE id = 'u1'")
            self.assertEqual(restored["email"], "admin@seyses.pe")

            # 2. Mocked GitHub backup + restore flow (orphan branch)
            stored_blob: dict[str, bytes] = {}

            def fake_gh(method, url, token, payload=None, accept="application/vnd.github+json", timeout=25):
                if method == "POST" and url.endswith("/git/blobs"):
                    import base64
                    stored_blob["gz"] = base64.b64decode(payload["content"])
                    return 201, b'{"sha":"blob123"}'
                if method == "POST" and url.endswith("/git/trees"):
                    return 201, b'{"sha":"tree123"}'
                if method == "POST" and url.endswith("/git/commits"):
                    self.assertEqual(payload["parents"], [])
                    return 201, b'{"sha":"commit123"}'
                if method == "PATCH" and "/git/refs/heads/" in url:
                    return 404, b'{"message":"Not Found"}'
                if method == "POST" and url.endswith("/git/refs"):
                    return 201, b'{"ref":"refs/heads/data-state"}'
                if method == "GET" and "/contents/" in url:
                    return 200, stored_blob["gz"]
                raise AssertionError(f"Unexpected call: {method} {url}")

            env_override = {
                "CLOUD_BACKUP_TOKEN": "ghp_test_token_123",
                "CLOUD_BACKUP_REPO": "AceitunaV0ladora/seyses-labor-compliance-360",
                "CLOUD_BACKUP_BRANCH": "data-state",
                "CLOUD_BACKUP_PATH": "state/seyses_compliance.db.gz",
            }
            with mock.patch.dict(os.environ, env_override, clear=False), mock.patch.object(cp, "_gh_request", side_effect=fake_gh):
                b_res = cp.backup_db_to_cloud(src_db, reason="unit_test")
                self.assertTrue(b_res["enabled"])
                self.assertTrue(b_res["saved"])

                cold_db = Path(tmp) / "cold_start.db"
                r_res = cp.restore_db_from_cloud(cold_db)
                self.assertTrue(r_res["restored"])
                u = Database(cold_db).fetch_one("SELECT full_name FROM users WHERE id = 'u1'")
                self.assertEqual(u["full_name"], "Admin Test")

    def test_criticality_email_alert_routing_and_brevo_mock(self):
        import os
        from unittest import mock
        from app.engines import email_alerts as ea

        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "alerts.db")
            db.init_schema()
            st = ea.get_email_settings(db)
            self.assertEqual(st["statkraft_email"], "mcencara@seyses.com")

            # Bajo & Moderado -> To: Contratista, CC: mcencara@seyses.com
            for crit in ("BAJO", "MEDIO"):
                r = ea.resolve_alert_routing(crit, "admin@gamma.pe", st)
                self.assertEqual(r["routing_rule"], "CONTRATISTA_CC_STATKRAFT")
                self.assertEqual(r["to"], ["admin@gamma.pe"])
                self.assertEqual(r["cc"], ["mcencara@seyses.com"])

            # Alto & Crítico -> To: mcencara@seyses.com (Alerta directa Statkraft)
            for crit in ("ALTO", "CRITICO"):
                r = ea.resolve_alert_routing(crit, "admin@gamma.pe", st)
                self.assertEqual(r["routing_rule"], "ALERTA_DIRECTA_STATKRAFT")
                self.assertEqual(r["to"], ["mcencara@seyses.com"])
                self.assertEqual(r["cc"], [])

            # Mock Brevo delivery on test email
            sent_payloads = []
            def fake_brevo(to_l, cc_l, subj, body, f_em, f_nm, key):
                sent_payloads.append({"to": to_l, "cc": cc_l, "subject": subj, "key": key})

            with mock.patch.dict(os.environ, {"BREVO_API_KEY": "xkeysib-test", "EMAIL_FROM": "alertas@seyses.com"}, clear=False), \
                 mock.patch.object(ea, "_deliver_via_brevo", side_effect=fake_brevo):
                res = ea.send_test_email(db, triggered_by="admin@seyses.pe")
                self.assertEqual(res["provider"], "brevo")
                self.assertEqual(res["delivery_status"], "ENVIADO")
                self.assertEqual(sent_payloads[0]["to"], ["mcencara@seyses.com"])


class FullPlatformE2ETests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.TemporaryDirectory()
        cls.orig_api_storage = api_mod.STORAGE_DIR
        cls.orig_ocr_storage = ocr_mod.STORAGE_DIR
        cls.orig_api_data_dir = api_mod.DATA_DIR
        test_storage = Path(cls.tmpdir.name) / "storage"
        test_data = Path(cls.tmpdir.name) / "data"
        test_storage.mkdir(parents=True, exist_ok=True)
        test_data.mkdir(parents=True, exist_ok=True)
        api_mod.STORAGE_DIR = test_storage
        ocr_mod.STORAGE_DIR = test_storage
        api_mod.DATA_DIR = test_data
        cls.db_file = Path(cls.tmpdir.name) / "test_seyses.db"
        cls.db = Database(cls.db_file)
        cls.db.init_schema()
        seed_demo_data(cls.db)

    @classmethod
    def tearDownClass(cls):
        api_mod.STORAGE_DIR = cls.orig_api_storage
        ocr_mod.STORAGE_DIR = cls.orig_ocr_storage
        api_mod.DATA_DIR = cls.orig_api_data_dir
        cls.tmpdir.cleanup()

    async def asyncSetUp(self):
        self.app = create_app(self.db)
        self.server = TestServer(self.app)
        self.client = TestClient(self.server)
        await self.client.start_server()

    async def asyncTearDown(self):
        await self.client.close()

    async def _login(self, email: str, password: str) -> str:
        resp = await self.client.post("/api/auth/login", json={"email": email, "password": password})
        self.assertEqual(resp.status, 200)
        data = await resp.json()
        if data.get("mfa_required"):
            # Verify real MFA TOTP challenge for privileged SEYSES accounts
            u = self.db.fetch_one("SELECT mfa_secret FROM users WHERE email = ?", (email,))
            totp = compute_totp(u["mfa_secret"])
            vresp = await self.client.post(
                "/api/auth/mfa/verify",
                json={"pre_mfa_token": data["pre_mfa_token"], "mfa_code": totp},
            )
            self.assertEqual(vresp.status, 200)
            vdata = await vresp.json()
            return vdata["token"]
        return data["token"]

    async def test_01_exact_17_requirements_and_seed_integrity(self):
        tok = await self._login("admin@seyses.pe", "Seyses2027!")
        hdrs = {"Authorization": f"Bearer {tok}"}

        # Exactly 17 requirements in catalog
        resp = await self.client.get("/api/requirements/catalog", headers=hdrs)
        self.assertEqual(resp.status, 200)
        cat = await resp.json()
        self.assertEqual(cat["total"], 17)
        self.assertEqual(len(cat["plame_catalog"]), 9)

        # Attempting to add requirement #18 MUST be rejected (403)
        r18 = await self.client.post("/api/requirements/catalog", headers=hdrs, json={"code": "REQ-18", "name": "Extra"})
        self.assertEqual(r18.status, 403)

        # Verify Excel-loaded entities: 3 contractors (Alfa, Beta, Gamma), 15 workers, 9 periods, 97 findings
        ct_resp = await self.client.get("/api/contractors", headers=hdrs)
        ct_data = await ct_resp.json()
        self.assertEqual(len(ct_data["contractors"]), 3)
        self.assertEqual({c["trade_name"] for c in ct_data["contractors"]}, {"Alfa", "Beta", "Gamma"})

        wresp = await self.client.get("/api/workers", headers=hdrs)
        wdata = await wresp.json()
        self.assertEqual(len(wdata["workers"]), 15)

        presp = await self.client.get("/api/periods", headers=hdrs)
        pdata = await presp.json()
        self.assertEqual(len(pdata["periods"]), 12)
        self.assertEqual({p["period_code"] for p in pdata["periods"]}, {"2027-01", "2027-02", "2027-03", "2027-04"})

        fresp = await self.client.get("/api/findings", headers=hdrs)
        fdata = await fresp.json()
        self.assertEqual(len(fdata["findings"]), 27)

        # Verify exact economic reconciliation & 27-concept Worker x Concept labor compliance
        dash_all = await (await self.client.get("/api/dashboards/executive", headers=hdrs)).json()
        self.assertEqual(dash_all["economic"]["contingency_confirmed"], "6796.00")
        self.assertEqual(dash_all["economic"]["contingency_regularized"], "1093.00")
        self.assertEqual(dash_all["economic"]["contingency_pending"], "5703.00")
        self.assertEqual(len(dash_all["charts"]["economic_concepts_matrix"]), 27)
        self.assertEqual(dash_all["general"]["econ_concepts_applicable"], 1620)
        self.assertEqual(dash_all["general"]["econ_concepts_conform"], 1598)
        self.assertEqual(dash_all["general"]["econ_concepts_non_conform"], 22)
        self.assertEqual(dash_all["general"]["cumplimiento_laboral"]["display"], "98.6%")

        dash_apr = await (await self.client.get("/api/dashboards/executive?period_code=2027-04", headers=hdrs)).json()
        self.assertEqual(dash_apr["economic"]["contingency_confirmed"], "3485.00")
        self.assertEqual(dash_apr["economic"]["contingency_regularized"], "724.50")
        self.assertEqual(dash_apr["economic"]["contingency_pending"], "2760.50")
        self.assertEqual(dash_apr["general"]["econ_concepts_applicable"], 405)
        self.assertEqual(dash_apr["general"]["econ_concepts_conform"], 397)
        self.assertEqual(dash_apr["general"]["econ_concepts_non_conform"], 8)
        self.assertEqual(dash_apr["general"]["cumplimiento_laboral"]["display"], "98.0%")

        # Verify audit log hash-chain integrity
        self.assertTrue(verify_audit_chain(self.db)["valid"])

    async def test_02_multi_tenant_isolation_security(self):
        tok_alfa = await self._login("admin@alfa.pe", "Contratista2027!")
        tok_beta = await self._login("admin@beta.pe", "Contratista2027!")

        # Get Beta's contractor ID and one worker/document ID
        b_me = await (await self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {tok_beta}"})).json()
        beta_cid = b_me["user"]["contractor_id"]
        b_workers = await (await self.client.get("/api/workers", headers={"Authorization": f"Bearer {tok_beta}"})).json()
        beta_worker_id = b_workers["workers"][0]["id"]
        b_docs = await (await self.client.get("/api/documents", headers={"Authorization": f"Bearer {tok_beta}"})).json()
        beta_doc_id = b_docs["documents"][0]["id"]

        # Alfa MUST get 403 when requesting Beta's workers, dossier, findings, or document download URL!
        h_alfa = {"Authorization": f"Bearer {tok_alfa}"}
        self.assertEqual((await self.client.get(f"/api/workers?contractor_id={beta_cid}", headers=h_alfa)).status, 403)
        self.assertEqual((await self.client.get(f"/api/workers/{beta_worker_id}/dossier", headers=h_alfa)).status, 403)
        self.assertEqual((await self.client.get(f"/api/findings?contractor_id={beta_cid}", headers=h_alfa)).status, 403)
        self.assertEqual((await self.client.get(f"/api/documents/{beta_doc_id}/download-url", headers=h_alfa)).status, 403)

    async def test_03_full_24_step_acceptance_scenario_and_exports(self):
        """Execute end-to-end all 24 steps of Section 36."""
        tok_admin = await self._login("admin@seyses.pe", "Seyses2027!")
        tok_aud = await self._login("auditor@seyses.pe", "Seyses2027!")
        h_admin = {"Authorization": f"Bearer {tok_admin}"}
        h_aud = {"Authorization": f"Bearer {tok_aud}"}

        # 1. SEYSES creates a client
        c_res = await (await self.client.post("/api/clients", headers=h_admin, json={
            "ruc": "20599999888", "business_name": "Energía Andina E2E S.A.", "sector": "Energía",
        })).json()
        client_id = c_res["client"]["id"]

        # 2. SEYSES creates a project
        p_res = await (await self.client.post("/api/projects", headers=h_admin, json={
            "client_id": client_id, "name": "Proyecto E2E Central Sur 2027", "location": "Cusco",
        })).json()
        project_id = p_res["project"]["id"]

        # 3. SEYSES registers a contractor (+ service contract)
        ct_res = await (await self.client.post("/api/contractors", headers=h_admin, json={
            "client_id": client_id, "project_id": project_id, "ruc": "20688888777",
            "business_name": "Contratista E2E del Sur S.A.C.", "contract_number": "CTR-E2E-001",
        })).json()
        contractor_id = ct_res["contractor"]["id"]
        contract_id = ct_res["service_contract"]["id"]

        # 4. SEYSES creates a contractor user
        u_resp = await self.client.post("/api/users", headers=h_admin, json={
            "email": "e2e@contratistasur.pe", "password": "E2eUser2027!",
            "full_name": "Admin E2E Sur", "role": "CONTRACTOR_ADMIN",
            "client_id": client_id, "contractor_id": contractor_id,
        })
        self.assertEqual(u_resp.status, 201)
        tok_ctr = await self._login("e2e@contratistasur.pe", "E2eUser2027!")
        h_ctr = {"Authorization": f"Bearer {tok_ctr}"}

        # 5. Contractor registers a worker
        w_res = await (await self.client.post("/api/workers", headers=h_ctr, json={
            "dni": "75554433", "full_name": "Rosa María Campos León", "base_salary": "2500.00",
            "has_family_allowance": True, "pension_system": "AFP_INTEGRA",
        })).json()
        worker_id = w_res["worker"]["id"]

        # 6 & 7. SEYSES enables period -> system generates EXACTLY 17 requirements & applicability
        per_res = await (await self.client.post("/api/periods", headers=h_admin, json={
            "service_contract_id": contract_id, "period_code": "2027-03", "submission_deadline": "2027-04-05",
        })).json()
        period_id = per_res["period"]["id"]
        reqs_data = await (await self.client.get(f"/api/periods/{period_id}/requirements", headers=h_ctr)).json()
        self.assertEqual(len(reqs_data["requirements"]), 17)
        pr_req01 = next(r for r in reqs_data["requirements"] if r["requirement_code"] == "REQ-01")

        # 8. Contractor uploads document (v1)
        up1 = await self.client.post("/api/documents/upload", headers=h_ctr, json={
            "period_requirement_id": pr_req01["id"],
            "filename": "boleta_2027_03.txt",
            "content_text": "RUC 20688888777 PERIODO 2027-03 DNI 75554433 IMPORTE S/ 2,500.00",
            "comment": "Boleta inicial v1",
        })
        self.assertEqual(up1.status, 201)

        # 9. Contractor formally submits period
        sub = await self.client.post(f"/api/periods/{period_id}/submit", headers=h_ctr, json={})
        self.assertEqual(sub.status, 200)

        # 10-13. Register payroll data (omitting Asignación Familiar S/ 113) -> Auditor runs payroll audit & 19 cross-checks
        await self.client.post("/api/payroll-records", headers=h_aud, json={
            "period_id": period_id, "worker_id": worker_id,
            "tareo_days_worked": 30, "boleta_days_paid": 30,
            "boleta_base_salary": "2500.00", "boleta_family_allowance": "0.00",
            "boleta_total_income": "2500.00", "boleta_net_pay": "2168.75",
            "boleta_payment_accredited": True, "boleta_paid_amount": "2168.75",
            "afp_declared_amount": "331.25", "afp_paid_amount": "331.25",
            "essalud_declared_amount": "225.00", "essalud_paid_amount": "225.00",
        })
        pa_res = await (await self.client.post("/api/payroll-audit/run", headers=h_aud, json={"period_id": period_id})).json()
        self.assertGreaterEqual(pa_res["non_conform_rows"], 1)
        cc_res = await (await self.client.post("/api/cross-checks/run", headers=h_aud, json={"period_id": period_id})).json()
        self.assertEqual(cc_res["total_checks"], 19)

        # 14-17. Auditor confirms finding, classifies risk, quantifies contingency, notifies contractor
        fi_res = await (await self.client.post("/api/findings", headers=h_aud, json={
            "period_id": period_id, "requirement_code": "REQ-01", "worker_id": worker_id,
            "finding_type": "DIFERENCIA_REMUNERATIVA", "labor_concept": "Asignación Familiar Omitida",
            "description": "Omisión de Asignación Familiar S/ 113.00 en periodo 2027-03.",
            "declared_amount": "0.00", "recalculated_amount": "113.00",
            "contingency_potential": "113.00", "contingency_confirmed": "113.00",
            "criticality": "ALTO", "status": "NOTIFICADO",
        })).json()
        finding_id = fi_res["finding"]["id"]

        # 18. Contractor uploads remediation doc v2 (NEVER deletes v1!) and submits remediation (NEVER auto-closes!)
        up2 = await self.client.post("/api/documents/upload", headers=h_ctr, json={
            "period_requirement_id": pr_req01["id"],
            "filename": "boleta_reintegro_2027_03.txt",
            "content_text": "RUC 20688888777 PERIODO 2027-03 REINTEGRO S/ 113.00",
            "is_remediation_doc": True, "finding_id": finding_id, "comment": "Reintegro v2",
        })
        self.assertEqual(up2.status, 201)
        up2_data = await up2.json()
        self.assertEqual(up2_data["uploaded"][0]["version_number"], 2)
        docs_cnt = self.db.fetch_one("SELECT COUNT(*) AS cnt FROM documents WHERE period_requirement_id = ?", (pr_req01["id"],))["cnt"]
        self.assertEqual(docs_cnt, 2)  # v1 preserved!

        rem_res = await (await self.client.post("/api/remediations", headers=h_ctr, json={
            "finding_id": finding_id, "contractor_comment": "Se abonó reintegro de S/ 113.00 con voucher.",
            "claimed_regularized_amount": "113.00",
        })).json()
        rem_id = rem_res["remediation"]["id"]
        # Verify finding is NOT auto-closed
        f_mid = self.db.fetch_one("SELECT status FROM findings WHERE id = ?", (finding_id,))
        self.assertEqual(f_mid["status"], "SUBSANACION_PRESENTADA")

        # 19-21. SEYSES re-evaluates and approves remediation -> closes finding & updates dashboard KPIs!
        rev_res = await (await self.client.put(f"/api/remediations/{rem_id}/review", headers=h_aud, json={
            "review_status": "APROBADA", "approved_regularized_amount": "113.00",
            "reviewer_comment": "Reintegro acreditado y validado.",
        })).json()
        self.assertEqual(rev_res["finding"]["status"], "CERRADO")
        self.assertEqual(rev_res["finding"]["contingency_pending"], "0.00")

        dash = await (await self.client.get(f"/api/dashboards/executive?period_id={period_id}", headers=h_admin)).json()
        self.assertEqual(dash["economic"]["contingency_pending"], "0.00")
        self.assertEqual(dash["economic"]["contingency_regularized"], "113.00")

        # 20. Approve closing
        close_resp = await self.client.post(f"/api/periods/{period_id}/close", headers=h_admin, json={})
        self.assertEqual(close_resp.status, 200)

        # 22. Generate monthly report, approve it, and export REAL PDF and REAL Excel (.xlsx)!
        rep_res = await (await self.client.post("/api/reports", headers=h_aud, json={
            "report_type": "MENSUAL_CONSOLIDADO", "client_id": client_id, "period_code": "2027-03",
        })).json()
        rep_id = rep_res["report"]["id"]
        await self.client.put(f"/api/reports/{rep_id}/approve", headers=h_admin, json={})

        pdf_resp = await self.client.get(f"/api/reports/{rep_id}/export?format=pdf", headers=h_admin)
        self.assertEqual(pdf_resp.status, 200)
        pdf_bytes = await pdf_resp.read()
        self.assertTrue(pdf_bytes.startswith(b"%PDF-1.4"))

        xlsx_resp = await self.client.get(f"/api/reports/{rep_id}/export?format=xlsx", headers=h_admin)
        self.assertEqual(xlsx_resp.status, 200)
        xlsx_bytes = await xlsx_resp.read()
        wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes))
        self.assertIn("Resumen Ejecutivo", wb.sheetnames)
        self.assertIn("Matriz 17 Requisitos", wb.sheetnames)
        self.assertIn("Papel Trabajo Nómina", wb.sheetnames)

        # 23. Statkraft client queries results
        tok_cli = await self._login("ejecutivo@statkraft.pe", "Statkraft2027!")
        st_dash = await self.client.get("/api/dashboards/executive", headers={"Authorization": f"Bearer {tok_cli}"})
        self.assertEqual(st_dash.status, 200)

        # 24. Immutable audit chain remains 100% valid
        chain = verify_audit_chain(self.db)
        self.assertTrue(chain["valid"])
        self.assertGreater(chain["checked"], 15)

    async def test_04_incremental_excel_sync_detects_changes_and_creates_new(self):
        """Verify uploading an Excel detects changes, creates new records, stays idempotent, and isolates tenants."""
        tok_admin = await self._login("admin@seyses.pe", "Seyses2027!")
        h_admin = {"Authorization": f"Bearer {tok_admin}"}

        # 1) Idempotent re-sync of unchanged Excel -> 0 created, 0 updated
        sync0 = await self.client.post("/api/audit-excel/sync", headers=h_admin, json={"mode": "sync"})
        self.assertEqual(sync0.status, 200)
        d0 = await sync0.json()
        self.assertEqual(d0["summary"]["totals"]["created"], 0)
        self.assertEqual(d0["summary"]["totals"]["updated"], 0)

        # 2) Build a modified workbook in memory with BOTH updates AND new records
        wb = openpyxl.load_workbook(AUDIT_EXCEL_PATH, data_only=True)

        # (a) Update A01 salary in latest month (2027-04) from 2400 -> 2750
        ws_b = wb["Bases (contratista)"]
        for r in range(1, ws_b.max_row + 1):
            if ws_b.cell(r, 1).value == "A01" and ws_b.cell(r, 23).value == "2027-04":
                ws_b.cell(r, 5).value = 2750
                break
        # Append a NEW company 'Delta' and NEW worker 'D01' in 2027-03
        ws_b.append([
            "D01", "2026-06-01", "Delta", "Trabajador nuevo D01", 3100,
            "AFP", "Prima", "Flujo", 1, 8, 0, 0, 100, 1, 0, 0, 0, 0, 0, 12, 10, 5, "2027-03",
        ])

        # (b) Update Alfa 2027-01 Boleta from 'Observado' -> 'Conforme' + add Delta 2027-03 Boleta
        ws_d = wb["Documentos"]
        for r in range(1, ws_d.max_row + 1):
            if ws_d.cell(r, 1).value == "Alfa" and ws_d.cell(r, 2).value == "Boleta" and ws_d.cell(r, 4).value == "2027-01":
                ws_d.cell(r, 3).value = "Conforme"
                break
        ws_d.append(["Delta", "Boleta", "Observado", "2027-03"])

        # (c) Update existing finding 2027-01-B05-21 to Regularizado (180.00) + add NEW finding for Delta D01
        ws_g = wb["Gestion"]
        for r in range(1, ws_g.max_row + 1):
            if ws_g.cell(r, 1).value == "2027-01-B05-21":
                ws_g.cell(r, 5).value = 180.0  # Regularizado
                ws_g.cell(r, 10).value = 0.0  # Saldo confirmado
                ws_g.cell(r, 16).value = "Regularizado"  # Estado técnico
                ws_g.cell(r, 18).value = "Cerrado"  # Riesgo vigente
                break
        ws_g.append([
            "2027-03-D01-4", "Delta", "HE 25%", 45.5, 0, 2, 3, 6, "Moderado", 45.5,
            "Nuevo hallazgo detectado en carga incremental.", "Trabajador nuevo D01",
            45.5, 0, "Ingreso", "Confirmado abierto", "2027-03", "Moderado",
        ])

        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)

        w_a01_before = self.db.fetch_one("SELECT id, base_salary FROM workers WHERE dni = 'A01'")
        form = aiohttp.FormData()
        form.add_field("mode", "sync")
        form.add_field(
            "file",
            buf.getvalue(),
            filename="Auditoria_Modificada.xlsx",
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        sync1 = await self.client.post("/api/audit-excel/sync", headers=h_admin, data=form)
        self.assertEqual(sync1.status, 200)
        d1 = await sync1.json()
        by_ent = d1["summary"]["by_entity"]
        self.assertGreaterEqual(by_ent["contractors"]["created"], 1)
        self.assertGreaterEqual(by_ent["workers"]["created"], 1)
        self.assertGreaterEqual(by_ent["workers"]["updated"], 1)
        self.assertGreaterEqual(by_ent["supervision_periods"]["created"], 1)
        self.assertGreaterEqual(by_ent["period_requirements"]["updated"], 1)
        self.assertGreaterEqual(by_ent["findings"]["created"], 1)
        self.assertGreaterEqual(by_ent["findings"]["updated"], 1)
        self.assertGreaterEqual(by_ent["remediations"]["created"], 1)

        # Verify A01 kept the exact same ID and updated base_salary to 2750.00
        w_a01_after = self.db.fetch_one("SELECT id, base_salary FROM workers WHERE dni = 'A01'")
        self.assertEqual(w_a01_before["id"], w_a01_after["id"])
        self.assertEqual(w_a01_after["base_salary"], "2750.00")

        # Verify Delta & D01 & new finding exist
        self.assertIsNotNone(self.db.fetch_one("SELECT id FROM contractors WHERE trade_name = 'Delta'"))
        self.assertIsNotNone(self.db.fetch_one("SELECT id FROM workers WHERE dni = 'D01'"))
        self.assertIsNotNone(self.db.fetch_one("SELECT id FROM findings WHERE code = '2027-03-D01-4'"))

        # Verify 2027-01-B05-21 is now CERRADO with regularized_amount 180.00
        f_b05 = self.db.fetch_one("SELECT status, regularized_amount, contingency_pending FROM findings WHERE code = '2027-01-B05-21'")
        self.assertEqual(f_b05["status"], "CERRADO")
        self.assertEqual(f_b05["regularized_amount"], "180.00")
        self.assertEqual(f_b05["contingency_pending"], "0.00")

        # 3) Multi-tenant + anti-self-approval RBAC on CONTRACTOR_ADMIN upload:
        # admin@alfa.pe tries to modify A02 (allowed), B02 (other company -> ignored),
        # Alfa 2027-03 Boleta -> Conforme (self-approval -> IGNORED!),
        # and Alfa 2027-02 finding -> Regularizado/Cerrado (self-closing -> IGNORED!)
        tok_alfa = await self._login("admin@alfa.pe", "Contratista2027!")
        h_alfa = {"Authorization": f"Bearer {tok_alfa}"}
        wb2 = openpyxl.load_workbook(AUDIT_EXCEL_PATH, data_only=True)
        ws_b2 = wb2["Bases (contratista)"]
        for r in range(1, ws_b2.max_row + 1):
            if ws_b2.cell(r, 1).value == "A02" and ws_b2.cell(r, 23).value == "2027-04":
                ws_b2.cell(r, 5).value = 1950
            if ws_b2.cell(r, 1).value == "B02" and ws_b2.cell(r, 23).value == "2027-04":
                ws_b2.cell(r, 5).value = 9999  # Must be IGNORED for Alfa!
        ws_d2 = wb2["Documentos"]
        for r in range(1, ws_d2.max_row + 1):
            if ws_d2.cell(r, 1).value == "Alfa" and ws_d2.cell(r, 2).value == "Boleta" and ws_d2.cell(r, 4).value == "2027-03":
                ws_d2.cell(r, 3).value = "Conforme"  # Self-approval MUST BE IGNORED!
        ws_g2 = wb2["Gestion"]
        alfa_f_before = self.db.fetch_one("SELECT code, status, regularized_amount FROM findings WHERE code = '2027-03-A01-4'")
        for r in range(1, ws_g2.max_row + 1):
            if ws_g2.cell(r, 1).value == "2027-03-A01-4":
                ws_g2.cell(r, 5).value = 999.0  # Self-regularization MUST BE IGNORED!
                ws_g2.cell(r, 16).value = "Regularizado"
                ws_g2.cell(r, 18).value = "Cerrado"
        buf2 = io.BytesIO()
        wb2.save(buf2)
        buf2.seek(0)

        form2 = aiohttp.FormData()
        form2.add_field("mode", "sync")
        form2.add_field(
            "file",
            buf2.getvalue(),
            filename="Alfa_Upload.xlsx",
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        sync_alfa = await self.client.post("/api/audit-excel/sync", headers=h_alfa, data=form2)
        self.assertEqual(sync_alfa.status, 200)
        d_alfa = await sync_alfa.json()
        self.assertGreaterEqual(len(d_alfa["summary"]["skipped_notices"]), 2)
        # Allowed contractor input updated
        self.assertEqual(self.db.fetch_one("SELECT base_salary FROM workers WHERE dni = 'A02'")["base_salary"], "1950.00")
        # Other company untouched
        self.assertEqual(self.db.fetch_one("SELECT base_salary FROM workers WHERE dni = 'B02'")["base_salary"], "1800.00")
        # Self-approval of Documentos BLOCKED (still OBSERVADO)
        pr_a_mar = self.db.fetch_one(
            """SELECT pr.doc_status FROM period_requirements pr
               JOIN supervision_periods sp ON sp.id = pr.period_id
               JOIN contractors c ON c.id = sp.contractor_id
               WHERE c.trade_name = 'Alfa' AND sp.period_code = '2027-03' AND pr.requirement_code = 'REQ-01'"""
        )
        self.assertEqual(pr_a_mar["doc_status"], "OBSERVADO")
        # Self-closing of Finding BLOCKED
        if alfa_f_before:
            alfa_f_after = self.db.fetch_one("SELECT status, regularized_amount FROM findings WHERE code = '2027-03-A01-4'")
            self.assertEqual(alfa_f_after["status"], alfa_f_before["status"])
            self.assertEqual(alfa_f_after["regularized_amount"], alfa_f_before["regularized_amount"])

        # 4) AUDITOR cannot modify normative parameters or create new companies, and cannot run replace
        tok_aud = await self._login("auditor@seyses.pe", "Seyses2027!")
        h_aud = {"Authorization": f"Bearer {tok_aud}"}
        rep_aud = await self.client.post("/api/audit-excel/sync", headers=h_aud, json={"mode": "replace"})
        self.assertEqual(rep_aud.status, 403)
        wb3 = openpyxl.load_workbook(AUDIT_EXCEL_PATH, data_only=True)
        ws_p3 = wb3["Parametros"]
        for r in range(1, ws_p3.max_row + 1):
            if ws_p3.cell(r, 1).value == "RMV":
                ws_p3.cell(r, 2).value = 9999  # Auditor MUST NOT change RMV!
        ws_b3 = wb3["Bases (contratista)"]
        ws_b3.append([
            "Z01", "2026-06-01", "OmegaNoPermitida", "Trabajador Z01", 2000,
            "ONP", None, "Flujo", 0, 8, 0, 0, 100, 1, 0, 0, 0, 0, 0, 12, 10, 5, "2027-03",
        ])
        buf3 = io.BytesIO()
        wb3.save(buf3)
        buf3.seek(0)
        form3 = aiohttp.FormData()
        form3.add_field("mode", "sync")
        form3.add_field("file", buf3.getvalue(), filename="Aud_Test.xlsx")
        sync_aud = await self.client.post("/api/audit-excel/sync", headers=h_aud, data=form3)
        self.assertEqual(sync_aud.status, 200)
        rmv_row = self.db.fetch_one("SELECT value FROM normative_parameters WHERE param_code = 'RMV' AND valid_from = '2027-01-01'")
        self.assertEqual(rmv_row["value"], "1230.00")
        self.assertIsNone(self.db.fetch_one("SELECT id FROM contractors WHERE trade_name = 'OmegaNoPermitida'"))

        # 5) CONTRACTOR_USER & CLIENT_VIEWER are strictly blocked (403) from Excel sync
        tok_op = await self._login("operativo@alfa.pe", "Contratista2027!")
        tok_cli = await self._login("ejecutivo@statkraft.pe", "Statkraft2027!")
        self.assertEqual((await self.client.post("/api/audit-excel/sync", headers={"Authorization": f"Bearer {tok_op}"}, json={})).status, 403)
        self.assertEqual((await self.client.post("/api/audit-excel/sync", headers={"Authorization": f"Bearer {tok_cli}"}, json={})).status, 403)

        # 6) Document upload RBAC: contractor cannot upload to NO_APLICABLE requirement
        pr_na = self.db.fetch_one(
            """SELECT pr.id FROM period_requirements pr
               JOIN supervision_periods sp ON sp.id = pr.period_id
               JOIN contractors c ON c.id = sp.contractor_id
               WHERE c.trade_name = 'Alfa' AND sp.period_code = '2027-03' AND pr.is_applicable = 0 LIMIT 1"""
        )
        up_na = await self.client.post("/api/documents/upload", headers=h_alfa, json={
            "period_requirement_id": pr_na["id"],
            "filename": "test.txt",
            "content_text": "No deberia subir a requisito NA",
        })
        self.assertEqual(up_na.status, 400)

        # Audit chain still 100% valid
        self.assertTrue(verify_audit_chain(self.db)["valid"])

    async def test_05_scoped_excel_export_and_roundtrip_sync(self):
        """Verify tenant-scoped Excel export (e.g., Gamma only sees Gamma), cross-tenant 403, and round-trip edit->sync."""
        tok_gamma = await self._login("admin@gamma.pe", "Contratista2027!")
        h_gamma = {"Authorization": f"Bearer {tok_gamma}"}

        # 1) Gamma cannot export Alfa's data (403 Forbidden)
        alfa_row = self.db.fetch_one("SELECT id FROM contractors WHERE trade_name = 'Alfa'")
        forbidden_resp = await self.client.get(f"/api/audit-excel/export?contractor_id={alfa_row['id']}", headers=h_gamma)
        self.assertEqual(forbidden_resp.status, 403)

        # 2) Gamma exports its own Excel workbook (all periods)
        exp_resp = await self.client.get("/api/audit-excel/export", headers=h_gamma)
        self.assertEqual(exp_resp.status, 200)
        self.assertIn("Gamma", exp_resp.headers.get("Content-Disposition", ""))
        xlsx_bytes = await exp_resp.read()
        wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes), data_only=True)

        # Gamma gets contractor sheets + read-only reference sheets, NOT SEYSES 'Parametros'
        self.assertIn("Bases (contratista)", wb.sheetnames)
        self.assertIn("Declarada (contratista)", wb.sheetnames)
        self.assertIn("Documentos", wb.sheetnames)
        self.assertIn("Gestion", wb.sheetnames)
        self.assertNotIn("Parametros", wb.sheetnames)

        # Verify ZERO rows from Alfa or Beta appear in ANY sheet of Gamma's export!
        for sheet_name in ("Bases (contratista)", "Declarada (contratista)", "Documentos", "Observaciones", "Gestion", "Resumen Control Laboral"):
            ws = wb[sheet_name]
            all_text = " ".join(str(cell.value) for row in ws.iter_rows() for cell in row if cell.value is not None)
            self.assertIn("Gamma", all_text, f"Expected Gamma in {sheet_name}")
            self.assertNotIn("Alfa", all_text, f"Leak of Alfa in {sheet_name}")
            self.assertNotIn("Beta", all_text, f"Leak of Beta in {sheet_name}")

        # 3) Round-trip: Gamma edits G01's salary in the downloaded workbook and re-uploads via /api/audit-excel/sync
        ws_bases = wb["Bases (contratista)"]
        edited = False
        for r in range(1, ws_bases.max_row + 1):
            if ws_bases.cell(r, 1).value == "G01" and ws_bases.cell(r, 23).value == "2027-04":
                ws_bases.cell(r, 5).value = 2880
                edited = True
        self.assertTrue(edited)
        out_buf = io.BytesIO()
        wb.save(out_buf)
        out_buf.seek(0)

        form = aiohttp.FormData()
        form.add_field("mode", "sync")
        form.add_field("file", out_buf.getvalue(), filename="Gamma_Roundtrip.xlsx")
        rt_resp = await self.client.post("/api/audit-excel/sync", headers=h_gamma, data=form)
        self.assertEqual(rt_resp.status, 200)
        self.assertEqual(self.db.fetch_one("SELECT base_salary FROM workers WHERE dni = 'G01'")["base_salary"], "2880.00")

        # 4) CLIENT_VIEWER export omits raw contractor payroll sheets
        tok_cli = await self._login("ejecutivo@statkraft.pe", "Statkraft2027!")
        cli_resp = await self.client.get("/api/audit-excel/export?period_code=2027-03", headers={"Authorization": f"Bearer {tok_cli}"})
        self.assertEqual(cli_resp.status, 200)
        wb_cli = openpyxl.load_workbook(io.BytesIO(await cli_resp.read()), data_only=True)
        self.assertIn("Gestion", wb_cli.sheetnames)
        self.assertNotIn("Bases (contratista)", wb_cli.sheetnames)
        self.assertNotIn("Declarada (contratista)", wb_cli.sheetnames)

        # 5) SUPERADMIN consolidated export includes Parametros and multiple companies
        tok_admin = await self._login("admin@seyses.pe", "Seyses2027!")
        adm_resp = await self.client.get("/api/audit-excel/export", headers={"Authorization": f"Bearer {tok_admin}"})
        self.assertEqual(adm_resp.status, 200)
        wb_adm = openpyxl.load_workbook(io.BytesIO(await adm_resp.read()), data_only=True)
        self.assertIn("Parametros", wb_adm.sheetnames)
        self.assertIn("Bases (contratista)", wb_adm.sheetnames)

        # Audit chain remains valid
        self.assertTrue(verify_audit_chain(self.db)["valid"])

        # 6) Verify official P × I Risk Methodology endpoint & automatic scoring on finding creation/update
        m_resp = await self.client.get("/api/risk-methodology", headers={"Authorization": f"Bearer {tok_admin}"})
        self.assertEqual(m_resp.status, 200)
        m_data = await m_resp.json()
        self.assertEqual(len(m_data["probability_scale"]), 5)
        self.assertEqual(len(m_data["impact_scale"]), 5)
        self.assertEqual(len(m_data["risk_levels"]), 4)
        self.assertEqual(len(m_data["reference_cases"]), 2)

        per_row = self.db.fetch_one("SELECT id FROM supervision_periods LIMIT 1")
        f_new = await (await self.client.post("/api/findings", headers={"Authorization": f"Bearer {tok_admin}"}, json={
            "period_id": per_row["id"], "requirement_code": "REQ-01",
            "finding_type": "DIFERENCIA_REMUNERATIVA", "labor_concept": "Caso 02 HE",
            "description": "Fórmula incorrecta HHEE 5 trabajadores",
            "probability": 3, "impact": 4, "contingency_confirmed": "371.00",
        })).json()
        self.assertEqual(f_new["finding"]["risk_score"], 12)
        self.assertEqual(f_new["finding"]["criticality"], "ALTO")
        f_upd = await (await self.client.put(f"/api/findings/{f_new['finding']['id']}", headers={"Authorization": f"Bearer {tok_admin}"}, json={
            "probability": 4, "impact": 5,
        })).json()
        self.assertEqual(f_upd["finding"]["risk_score"], 20)
        self.assertEqual(f_upd["finding"]["criticality"], "CRITICO")
        self.assertIn("Statkraft", f_upd["finding"]["supervision_action"])


if __name__ == "__main__":
    unittest.main()
