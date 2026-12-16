-- ============================================================================
-- SEYSES Labor Compliance 360 - Initial Database Schema (SQLite 3 / Production Parity)
-- Encoding: UTF-8 | Currency: PEN (DECIMAL stored as exact TEXT/NUMERIC)
-- Timezone: America/Lima | Scope: Strictly 17 Document Requirements (REQ-01..REQ-17)
-- ============================================================================

PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

-- 1. TENANTS & ORGANIZATIONAL HIERARCHY
CREATE TABLE IF NOT EXISTS clients (
    id TEXT PRIMARY KEY,
    code TEXT UNIQUE NOT NULL,
    ruc TEXT UNIQUE NOT NULL,
    business_name TEXT NOT NULL,
    trade_name TEXT,
    sector TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'ACTIVO',
    contact_name TEXT,
    contact_email TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    client_id TEXT NOT NULL REFERENCES clients(id),
    code TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    location TEXT NOT NULL,
    description TEXT,
    start_date TEXT NOT NULL,
    end_date TEXT,
    status TEXT NOT NULL DEFAULT 'ACTIVO',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS contractors (
    id TEXT PRIMARY KEY,
    client_id TEXT NOT NULL REFERENCES clients(id),
    parent_contractor_id TEXT REFERENCES contractors(id), -- Non-null for subcontractors
    ruc TEXT UNIQUE NOT NULL,
    business_name TEXT NOT NULL,
    trade_name TEXT,
    company_type TEXT NOT NULL DEFAULT 'CONTRATISTA', -- CONTRATISTA | SUBCONTRATISTA
    economic_activity TEXT NOT NULL,
    ciiu_code TEXT,
    default_labor_regime TEXT NOT NULL DEFAULT 'REGIMEN_GENERAL', -- REGIMEN_GENERAL | CONSTRUCCION_CIVIL | REMYPE_PEQUENA | REMYPE_MICRO
    is_remype INTEGER NOT NULL DEFAULT 0,
    remype_category TEXT, -- MICRO | PEQUENA | NULL
    remype_reg_date TEXT,
    sencico_applicable INTEGER NOT NULL DEFAULT 0,
    conafovicer_applicable INTEGER NOT NULL DEFAULT 0,
    utilidades_applicable INTEGER NOT NULL DEFAULT 1,
    contact_name TEXT,
    contact_email TEXT,
    status TEXT NOT NULL DEFAULT 'ACTIVO',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS service_contracts (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id),
    contractor_id TEXT NOT NULL REFERENCES contractors(id),
    contract_number TEXT UNIQUE NOT NULL,
    service_description TEXT NOT NULL,
    start_date TEXT NOT NULL,
    end_date TEXT,
    risk_activity INTEGER NOT NULL DEFAULT 1, -- Triggers mandatory SCTR
    marsh_allowed INTEGER NOT NULL DEFAULT 1, -- Allows MARSH conditional evidence
    pdt601_required INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'VIGENTE',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- 2. USERS, RBAC & SESSIONS
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL, -- SUPERADMIN | COORDINATOR | AUDITOR | CONTRACTOR_ADMIN | CONTRACTOR_USER | CLIENT_VIEWER
    client_id TEXT REFERENCES clients(id),
    contractor_id TEXT REFERENCES contractors(id),
    password_hash TEXT NOT NULL,
    password_salt TEXT NOT NULL,
    mfa_enabled INTEGER NOT NULL DEFAULT 0,
    mfa_secret TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    last_login_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id),
    token_hash TEXT UNIQUE NOT NULL,
    mfa_verified INTEGER NOT NULL DEFAULT 0,
    ip_address TEXT,
    user_agent TEXT,
    expires_at TEXT NOT NULL,
    revoked INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

-- 3. WORKERS
CREATE TABLE IF NOT EXISTS workers (
    id TEXT PRIMARY KEY,
    contractor_id TEXT NOT NULL REFERENCES contractors(id),
    service_contract_id TEXT NOT NULL REFERENCES service_contracts(id),
    dni TEXT NOT NULL,
    full_name TEXT NOT NULL,
    position TEXT NOT NULL,
    hire_date TEXT NOT NULL,
    termination_date TEXT,
    termination_reason TEXT,
    labor_regime TEXT NOT NULL DEFAULT 'REGIMEN_GENERAL',
    pension_system TEXT NOT NULL DEFAULT 'AFP_INTEGRA', -- ONP | AFP_INTEGRA | AFP_PRIMA | AFP_PROFUTURO | AFP_HABITAT
    afp_commission_type TEXT DEFAULT 'MIXTA', -- FLUJO | MIXTA
    base_salary TEXT NOT NULL, -- Exact Decimal string
    has_family_allowance INTEGER NOT NULL DEFAULT 0,
    work_schedule TEXT NOT NULL DEFAULT 'ORDINARIA_48H', -- ORDINARIA_48H | ATIPICA_14X7 | NOCTURNA
    is_high_risk_sctr INTEGER NOT NULL DEFAULT 1,
    is_remype_applicable INTEGER NOT NULL DEFAULT 0,
    t_registro_alta_date TEXT,
    t_registro_baja_date TEXT,
    destaque_start_date TEXT,
    destaque_end_date TEXT,
    status TEXT NOT NULL DEFAULT 'ACTIVO', -- ACTIVO | CESADO | DESTACADO_RETIRADO
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(contractor_id, service_contract_id, dni)
);

-- 4. SUPERVISION PERIODS
CREATE TABLE IF NOT EXISTS supervision_periods (
    id TEXT PRIMARY KEY,
    client_id TEXT NOT NULL REFERENCES clients(id),
    project_id TEXT NOT NULL REFERENCES projects(id),
    service_contract_id TEXT NOT NULL REFERENCES service_contracts(id),
    contractor_id TEXT NOT NULL REFERENCES contractors(id),
    period_code TEXT NOT NULL, -- YYYY-MM (e.g., 2027-01, 2027-02)
    supervision_type TEXT NOT NULL DEFAULT 'MENSUAL', -- INICIAL | MENSUAL | CIERRE
    submission_deadline TEXT NOT NULL,
    submitted_at TEXT,
    submitted_by TEXT REFERENCES users(id),
    assigned_auditor_id TEXT REFERENCES users(id),
    status TEXT NOT NULL DEFAULT 'HABILITADO', -- HABILITADO | PRESENTADO | EN_REVISION | OBSERVADO | SUBSANACION | APROBADO | CERRADO
    accreditation_status TEXT NOT NULL DEFAULT 'PENDIENTE_PRESENTACION',
    accreditation_notes TEXT,
    client_decision TEXT,
    client_decision_by TEXT REFERENCES users(id),
    client_decision_at TEXT,
    approved_by TEXT REFERENCES users(id),
    approved_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(service_contract_id, period_code, supervision_type)
);

-- 5. MASTER 17 DOCUMENT REQUIREMENTS (IMMUTABLE COUNT = 17)
CREATE TABLE IF NOT EXISTS requirement_catalog (
    code TEXT PRIMARY KEY, -- REQ-01 through REQ-17 ONLY
    seq_order INTEGER UNIQUE NOT NULL,
    name TEXT NOT NULL,
    default_periodicity TEXT NOT NULL,
    description TEXT NOT NULL,
    components_json TEXT NOT NULL, -- JSON array of internal sub-components
    cross_refs_json TEXT NOT NULL, -- JSON array of related REQ codes
    is_core_17 INTEGER NOT NULL DEFAULT 1 CHECK (is_core_17 = 1)
);

-- Configurable PLAME Reports Catalog (sub-components of REQ-07)
CREATE TABLE IF NOT EXISTS plame_report_catalog (
    code TEXT PRIMARY KEY, -- R1..R7, R15, R17
    official_name TEXT NOT NULL,
    version TEXT NOT NULL,
    purpose TEXT NOT NULL,
    available_fields_json TEXT NOT NULL,
    info_type TEXT NOT NULL,
    associated_controls_json TEXT NOT NULL,
    official_source TEXT NOT NULL
);

-- Period-specific Requirement Matrix Instance (exactly 17 rows per supervision_period)
CREATE TABLE IF NOT EXISTS period_requirements (
    id TEXT PRIMARY KEY,
    period_id TEXT NOT NULL REFERENCES supervision_periods(id),
    requirement_code TEXT NOT NULL REFERENCES requirement_catalog(code),
    is_applicable INTEGER NOT NULL DEFAULT 1,
    non_applicable_reason TEXT,
    non_applicable_by TEXT REFERENCES users(id),
    non_applicable_at TEXT,
    periodicity TEXT NOT NULL,
    due_date TEXT NOT NULL,
    expected_docs_count INTEGER NOT NULL DEFAULT 1,
    submitted_docs_count INTEGER NOT NULL DEFAULT 0,
    doc_status TEXT NOT NULL DEFAULT 'PENDIENTE',
    -- PENDIENTE | BORRADOR | PRESENTADO | EN_REVISION | OBSERVADO | SUBSANACION_PRESENTADA | CONFORME | VENCIDO | NO_APLICABLE
    last_updated_at TEXT NOT NULL,
    reviewer_notes TEXT,
    UNIQUE(period_id, requirement_code)
);

-- 6. VERSIONED DOCUMENT STORAGE & OCR EXTRACTION
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    period_requirement_id TEXT NOT NULL REFERENCES period_requirements(id),
    period_id TEXT NOT NULL REFERENCES supervision_periods(id),
    contractor_id TEXT NOT NULL REFERENCES contractors(id),
    requirement_code TEXT NOT NULL REFERENCES requirement_catalog(code),
    component_code TEXT, -- e.g. R1, SCTR_SALUD, MARSH, CARTA_DEPOSITO, LIQUIDACION_PRIMA
    version_number INTEGER NOT NULL DEFAULT 1,
    is_current_version INTEGER NOT NULL DEFAULT 1,
    is_remediation_doc INTEGER NOT NULL DEFAULT 0,
    finding_id TEXT,
    original_filename TEXT NOT NULL,
    stored_path TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    file_size_bytes INTEGER NOT NULL,
    sha256_hash TEXT NOT NULL,
    is_duplicate_hash INTEGER NOT NULL DEFAULT 0,
    duplicate_of_document_id TEXT REFERENCES documents(id),
    doc_issue_date TEXT,
    doc_expiry_date TEXT,
    is_marsh_evidence INTEGER NOT NULL DEFAULT 0,
    marsh_validated INTEGER DEFAULT 0,
    uploader_id TEXT NOT NULL REFERENCES users(id),
    uploader_comment TEXT,
    review_status TEXT NOT NULL DEFAULT 'PENDIENTE', -- PENDIENTE | REVISADO | OBSERVADO | APROBADO | ILEGIBLE
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS document_extractions (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES documents(id),
    source_location TEXT NOT NULL, -- Page 1 / Sheet1!B4
    field_name TEXT NOT NULL,
    raw_value TEXT NOT NULL,
    normalized_value TEXT NOT NULL,
    confidence REAL NOT NULL,
    review_status TEXT NOT NULL DEFAULT 'PENDIENTE_REVISION', -- PENDIENTE_REVISION | VERIFICADO | RECHAZADO | REVISION_HUMANA_REQUERIDA
    reviewed_by TEXT REFERENCES users(id),
    reviewed_at TEXT,
    created_at TEXT NOT NULL
);

-- 7. INTERNAL VALIDATION MATRIX (SEYSES MASTER CONTROLS)
CREATE TABLE IF NOT EXISTS validation_criteria (
    id TEXT PRIMARY KEY,
    requirement_code TEXT NOT NULL REFERENCES requirement_catalog(code),
    criterion_code TEXT UNIQUE NOT NULL,
    labor_category TEXT NOT NULL,
    labor_obligation TEXT NOT NULL,
    evaluated_concept TEXT NOT NULL,
    control_description TEXT NOT NULL,
    doc_source TEXT NOT NULL,
    complementary_source TEXT,
    legal_basis TEXT NOT NULL,
    applicable_regime TEXT NOT NULL DEFAULT 'TODOS',
    periodicity TEXT NOT NULL DEFAULT 'MENSUAL',
    validation_type TEXT NOT NULL DEFAULT 'MIXTA', -- AUTOMATICA | DOCUMENTAL | CALCULO | CRUCE | MIXTA
    calculation_method TEXT,
    formula TEXT,
    expected_evidence TEXT NOT NULL,
    default_criticality TEXT NOT NULL DEFAULT 'MEDIO', -- CRITICO | ALTO | MEDIO | BAJO
    version TEXT NOT NULL DEFAULT '1.0',
    is_mandatory_for_accreditation INTEGER NOT NULL DEFAULT 0,
    active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS validation_evaluations (
    id TEXT PRIMARY KEY,
    period_id TEXT NOT NULL REFERENCES supervision_periods(id),
    period_requirement_id TEXT NOT NULL REFERENCES period_requirements(id),
    criterion_id TEXT NOT NULL REFERENCES validation_criteria(id),
    worker_id TEXT REFERENCES workers(id),
    result TEXT NOT NULL DEFAULT 'PENDIENTE_EVALUACION',
    -- CONFORME | NO_CONFORME | INFORMACION_INSUFICIENTE | PENDIENTE_EVALUACION | REQUIERE_REVISION_ESPECIALIZADA | NO_APLICABLE
    economic_difference TEXT DEFAULT '0.00',
    observation TEXT,
    evaluator_id TEXT REFERENCES users(id),
    evaluated_at TEXT,
    criterion_version TEXT NOT NULL DEFAULT '1.0',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- 8. PAYROLL AUDIT & WORKPAPER (MOTOR DETERMINÍSTICO)
CREATE TABLE IF NOT EXISTS payroll_records (
    id TEXT PRIMARY KEY,
    period_id TEXT NOT NULL REFERENCES supervision_periods(id),
    worker_id TEXT NOT NULL REFERENCES workers(id),
    -- Attendance (REQ-04 Tareo)
    tareo_days_worked INTEGER NOT NULL DEFAULT 30,
    tareo_days_absent INTEGER NOT NULL DEFAULT 0,
    tareo_days_subsidized INTEGER NOT NULL DEFAULT 0,
    tareo_overtime_25_hours TEXT NOT NULL DEFAULT '0.00',
    tareo_overtime_35_hours TEXT NOT NULL DEFAULT '0.00',
    tareo_night_hours TEXT NOT NULL DEFAULT '0.00',
    tareo_holiday_hours TEXT NOT NULL DEFAULT '0.00',
    -- Boleta Declared (REQ-01)
    boleta_days_paid INTEGER NOT NULL DEFAULT 30,
    boleta_base_salary TEXT NOT NULL DEFAULT '0.00',
    boleta_family_allowance TEXT NOT NULL DEFAULT '0.00',
    boleta_overtime_25 TEXT NOT NULL DEFAULT '0.00',
    boleta_overtime_35 TEXT NOT NULL DEFAULT '0.00',
    boleta_night_bonus TEXT NOT NULL DEFAULT '0.00',
    boleta_holiday_pay TEXT NOT NULL DEFAULT '0.00',
    boleta_bonuses TEXT NOT NULL DEFAULT '0.00',
    boleta_commissions TEXT NOT NULL DEFAULT '0.00',
    boleta_vacation_pay TEXT NOT NULL DEFAULT '0.00',
    boleta_subsidy TEXT NOT NULL DEFAULT '0.00',
    boleta_other_income TEXT NOT NULL DEFAULT '0.00',
    boleta_total_income TEXT NOT NULL DEFAULT '0.00',
    -- Deductions & Contributions Declared
    boleta_afp_deduction TEXT NOT NULL DEFAULT '0.00',
    boleta_onp_deduction TEXT NOT NULL DEFAULT '0.00',
    boleta_fifth_cat_tax TEXT NOT NULL DEFAULT '0.00',
    boleta_conafovicer TEXT NOT NULL DEFAULT '0.00',
    boleta_other_deductions TEXT NOT NULL DEFAULT '0.00',
    boleta_net_pay TEXT NOT NULL DEFAULT '0.00',
    boleta_payment_accredited INTEGER NOT NULL DEFAULT 1,
    boleta_paid_amount TEXT, -- NULL means Pendiente de acreditación!
    -- PLAME & Previsional (REQ-06 / REQ-07 / REQ-08)
    plame_declared_income TEXT NOT NULL DEFAULT '0.00',
    plame_days_worked INTEGER NOT NULL DEFAULT 30,
    afp_declared_amount TEXT NOT NULL DEFAULT '0.00',
    afp_paid_amount TEXT, -- NULL means Pendiente de acreditación
    onp_declared_amount TEXT NOT NULL DEFAULT '0.00',
    onp_paid_amount TEXT,
    essalud_declared_amount TEXT NOT NULL DEFAULT '0.00',
    essalud_paid_amount TEXT,
    is_omitted_in_plame INTEGER NOT NULL DEFAULT 0,
    is_omitted_in_afp INTEGER NOT NULL DEFAULT 0,
    -- Social Benefits (REQ-12..15)
    cts_declared TEXT,
    cts_paid TEXT,
    cts_on_time INTEGER DEFAULT 1,
    grati_declared TEXT,
    grati_bonif_declared TEXT,
    grati_paid TEXT,
    grati_on_time INTEGER DEFAULT 1,
    utilidades_declared TEXT,
    utilidades_paid TEXT,
    -- Coverage flags (REQ-02, REQ-03, REQ-05, REQ-17)
    has_sctr_coverage INTEGER NOT NULL DEFAULT 1,
    has_vida_ley_coverage INTEGER NOT NULL DEFAULT 1,
    has_contract_and_alta INTEGER NOT NULL DEFAULT 1,
    has_destaque_match INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(period_id, worker_id)
);

CREATE TABLE IF NOT EXISTS payroll_workpapers (
    id TEXT PRIMARY KEY,
    period_id TEXT NOT NULL REFERENCES supervision_periods(id),
    contractor_id TEXT NOT NULL REFERENCES contractors(id),
    project_id TEXT NOT NULL REFERENCES projects(id),
    worker_id TEXT NOT NULL REFERENCES workers(id),
    concept_code TEXT NOT NULL,
    concept_name TEXT NOT NULL,
    category TEXT NOT NULL, -- FAVOR_TRABAJADOR | PAGO_EXCESO | PREVISIONAL | BENEFICIOS_SOCIALES | PENDIENTE_CONFIRMACION
    requirement_code TEXT NOT NULL REFERENCES requirement_catalog(code),
    calculation_base TEXT NOT NULL,
    quantity TEXT NOT NULL,
    rate TEXT NOT NULL,
    declared_amount TEXT NOT NULL,
    recalculated_amount TEXT NOT NULL,
    paid_accredited_amount TEXT, -- NULL => Pendiente de acreditación
    calc_difference TEXT NOT NULL, -- recalculated - declared
    pay_difference TEXT, -- recalculated - paid (NULL if unaccredited)
    payment_accreditation_status TEXT NOT NULL DEFAULT 'ACREDITADO', -- ACREDITADO | PENDIENTE_ACREDITACION
    evidence_ref TEXT,
    result TEXT NOT NULL, -- CONFORME | NO_CONFORME | INFORMACION_INSUFICIENTE | PENDIENTE_EVALUACION
    criticality TEXT NOT NULL, -- CRITICO | ALTO | MEDIO | BAJO
    observation TEXT,
    auditor_confirmed INTEGER NOT NULL DEFAULT 0,
    confirmed_by TEXT REFERENCES users(id),
    created_at TEXT NOT NULL
);

-- Specialized Liquidation (REQ-15) Audit Table
CREATE TABLE IF NOT EXISTS liquidation_audits (
    id TEXT PRIMARY KEY,
    period_id TEXT NOT NULL REFERENCES supervision_periods(id),
    worker_id TEXT NOT NULL REFERENCES workers(id),
    hire_date TEXT NOT NULL,
    termination_date TEXT NOT NULL,
    termination_reason TEXT NOT NULL,
    service_years INTEGER NOT NULL DEFAULT 0,
    service_months INTEGER NOT NULL DEFAULT 0,
    service_days INTEGER NOT NULL DEFAULT 0,
    labor_regime TEXT NOT NULL,
    computable_remuneration TEXT NOT NULL,
    pending_remuneration_declared TEXT NOT NULL DEFAULT '0.00',
    pending_remuneration_recalc TEXT NOT NULL DEFAULT '0.00',
    cts_trunca_declared TEXT NOT NULL DEFAULT '0.00',
    cts_trunca_recalc TEXT NOT NULL DEFAULT '0.00',
    grati_trunca_declared TEXT NOT NULL DEFAULT '0.00',
    grati_trunca_recalc TEXT NOT NULL DEFAULT '0.00',
    bonif_extra_declared TEXT NOT NULL DEFAULT '0.00',
    bonif_extra_recalc TEXT NOT NULL DEFAULT '0.00',
    vac_truncas_declared TEXT NOT NULL DEFAULT '0.00',
    vac_truncas_recalc TEXT NOT NULL DEFAULT '0.00',
    vac_pendientes_declared TEXT NOT NULL DEFAULT '0.00',
    vac_pendientes_recalc TEXT NOT NULL DEFAULT '0.00',
    indem_vacacional_declared TEXT NOT NULL DEFAULT '0.00',
    indem_vacacional_recalc TEXT NOT NULL DEFAULT '0.00',
    deductions_declared TEXT NOT NULL DEFAULT '0.00',
    net_declared TEXT NOT NULL DEFAULT '0.00',
    net_recalc TEXT NOT NULL DEFAULT '0.00',
    economic_difference TEXT NOT NULL DEFAULT '0.00',
    payment_accredited INTEGER NOT NULL DEFAULT 0,
    payment_date TEXT,
    baja_t_registro_date TEXT,
    baja_date_mismatch INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'OBSERVADO',
    auditor_notes TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- 9. CROSS-CHECK ENGINE RESULTS (19 MATRIX CHECKS)
CREATE TABLE IF NOT EXISTS cross_checks (
    id TEXT PRIMARY KEY,
    period_id TEXT NOT NULL REFERENCES supervision_periods(id),
    contractor_id TEXT NOT NULL REFERENCES contractors(id),
    worker_id TEXT REFERENCES workers(id),
    check_code TEXT NOT NULL,
    source_req_code TEXT NOT NULL REFERENCES requirement_catalog(code),
    target_req_code TEXT NOT NULL REFERENCES requirement_catalog(code),
    purpose TEXT NOT NULL,
    evaluated_field TEXT NOT NULL,
    source_value TEXT NOT NULL,
    target_value TEXT NOT NULL,
    difference TEXT NOT NULL,
    result TEXT NOT NULL, -- CONFORME | NO_CONFORME | INFORMACION_INSUFICIENTE | NO_APLICABLE
    evidence_ref TEXT,
    evaluated_at TEXT NOT NULL,
    auditor_id TEXT REFERENCES users(id)
);

-- 10. FINDINGS / OBSERVATIONS & ECONOMIC CONTINGENCIES & REMEDIATIONS
CREATE TABLE IF NOT EXISTS findings (
    id TEXT PRIMARY KEY,
    code TEXT UNIQUE NOT NULL, -- HAL-2027-0001
    obligation_uid TEXT NOT NULL, -- Deduplication key preventing double-counting across Boleta/PLAME/PDT601
    client_id TEXT NOT NULL REFERENCES clients(id),
    project_id TEXT NOT NULL REFERENCES projects(id),
    contractor_id TEXT NOT NULL REFERENCES contractors(id),
    period_id TEXT NOT NULL REFERENCES supervision_periods(id),
    requirement_code TEXT NOT NULL REFERENCES requirement_catalog(code),
    criterion_code TEXT,
    worker_id TEXT REFERENCES workers(id),
    finding_type TEXT NOT NULL,
    -- DOCUMENTO_NO_PRESENTADO | DOCUMENTO_INCOMPLETO | DOCUMENTO_VENCIDO | DOCUMENTO_ILEGIBLE |
    -- DOCUMENTO_INCONSISTENTE | ERROR_CALCULO | DIFERENCIA_REMUNERATIVA | PAGO_INCOMPLETO |
    -- PAGO_NO_ACREDITADO | PAGO_FUERA_PLAZO | TRABAJADOR_OMITIDO | DIFERENCIA_PREVISIONAL |
    -- DIFERENCIA_BENEFICIOS_SOCIALES | FALTA_COBERTURA_ACREDITADA | INCONSISTENCIA_CONTRACTUAL |
    -- INCUMPLIMIENTO_LABORAL_CONFIRMADO
    labor_concept TEXT NOT NULL,
    description TEXT NOT NULL,
    legal_basis TEXT NOT NULL,
    evidence_ref TEXT,
    declared_amount TEXT NOT NULL DEFAULT '0.00',
    recalculated_amount TEXT NOT NULL DEFAULT '0.00',
    paid_accredited_amount TEXT, -- NULL if unaccredited
    difference_amount TEXT NOT NULL DEFAULT '0.00',
    contingency_potential TEXT NOT NULL DEFAULT '0.00',
    contingency_confirmed TEXT NOT NULL DEFAULT '0.00',
    regularized_amount TEXT NOT NULL DEFAULT '0.00',
    contingency_pending TEXT NOT NULL DEFAULT '0.00', -- Always = confirmed - regularized
    probability INTEGER NOT NULL DEFAULT 2, -- 1..5 (Probabilidad de recurrencia/extensión)
    impact INTEGER NOT NULL DEFAULT 2, -- 1..5 (Gravedad de consecuencias)
    risk_score INTEGER NOT NULL DEFAULT 4, -- P * I (1..25)
    supervision_action TEXT, -- Acción oficial según matriz P * I
    criticality TEXT NOT NULL, -- CRITICO (16-25) | ALTO (10-15) | MEDIO (5-9) | BAJO (1-4)
    is_recidivist INTEGER NOT NULL DEFAULT 0,
    previous_finding_id TEXT REFERENCES findings(id),
    responsible_id TEXT REFERENCES users(id),
    detected_at TEXT NOT NULL,
    notified_at TEXT,
    remediation_due_date TEXT,
    status TEXT NOT NULL DEFAULT 'DETECTADO',
    -- DETECTADO | EN_REVISION | CONFIRMADO | NOTIFICADO | EN_SUBSANACION |
    -- SUBSANACION_PRESENTADA | EN_REEVALUACION | SUBSANADO_PARCIALMENTE | CERRADO | ESCALADO
    contractor_response TEXT,
    remediation_evidence_ref TEXT,
    reevaluation_result TEXT,
    closed_at TEXT,
    demo_tag TEXT, -- DEMO_01 | DEMO_02 | DEMO_03 | DEMO_04 | SECUNDARIO | NULL
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS remediations (
    id TEXT PRIMARY KEY,
    finding_id TEXT NOT NULL REFERENCES findings(id),
    contractor_id TEXT NOT NULL REFERENCES contractors(id),
    submitted_by TEXT NOT NULL REFERENCES users(id),
    submitted_at TEXT NOT NULL,
    contractor_comment TEXT NOT NULL,
    document_id TEXT REFERENCES documents(id),
    payment_proof_document_id TEXT REFERENCES documents(id),
    claimed_regularized_amount TEXT NOT NULL DEFAULT '0.00',
    review_status TEXT NOT NULL DEFAULT 'PENDIENTE_REEVALUACION',
    -- PENDIENTE_REEVALUACION | APROBADA | APROBADA_PARCIAL | RECHAZADA | ESCALADA
    approved_regularized_amount TEXT NOT NULL DEFAULT '0.00',
    reviewer_id TEXT REFERENCES users(id),
    reviewer_comment TEXT,
    reviewed_at TEXT
);

-- 11. NORMATIVE CONFIGURATION (HISTORICAL EFFECTIVE DATES)
CREATE TABLE IF NOT EXISTS normative_parameters (
    id TEXT PRIMARY KEY,
    param_code TEXT NOT NULL, -- RMV | ASIG_FAM | HE_25 | HE_35 | NOCTURNA | ONP | ESSALUD | AFP_OBLIG | UIT | SENCICO | CONAFOVICER | etc.
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    value TEXT NOT NULL,
    unit TEXT NOT NULL, -- PEN | PORCENTAJE | DIAS | FACTOR | TEXTO
    legal_basis TEXT NOT NULL,
    source TEXT NOT NULL,
    valid_from TEXT NOT NULL,
    valid_to TEXT,
    version TEXT NOT NULL DEFAULT '1.0',
    is_verified INTEGER NOT NULL DEFAULT 1,
    is_fictitious_demo INTEGER NOT NULL DEFAULT 0,
    approved_by TEXT,
    created_at TEXT NOT NULL
);

-- 12. REPORTS & HISTORICAL SNAPSHOTS
CREATE TABLE IF NOT EXISTS reports (
    id TEXT PRIMARY KEY,
    report_code TEXT UNIQUE NOT NULL,
    report_type TEXT NOT NULL, -- 14 report types from Section 27
    client_id TEXT NOT NULL REFERENCES clients(id),
    project_id TEXT REFERENCES projects(id),
    contractor_id TEXT REFERENCES contractors(id),
    period_id TEXT REFERENCES supervision_periods(id),
    period_code TEXT NOT NULL,
    title TEXT NOT NULL,
    scope_text TEXT NOT NULL,
    methodology_text TEXT NOT NULL,
    limitations_text TEXT NOT NULL,
    recommendations_text TEXT NOT NULL,
    snapshot_json TEXT NOT NULL, -- Immutable historical KPI/findings/contingencies snapshot
    status TEXT NOT NULL DEFAULT 'BORRADOR', -- BORRADOR | APROBADO
    version INTEGER NOT NULL DEFAULT 1,
    prepared_by TEXT NOT NULL REFERENCES users(id),
    approved_by TEXT REFERENCES users(id),
    approved_at TEXT,
    created_at TEXT NOT NULL
);

-- 13. NOTIFICATIONS & IMMUTABLE AUDIT LOG
CREATE TABLE IF NOT EXISTS notifications (
    id TEXT PRIMARY KEY,
    user_id TEXT REFERENCES users(id),
    contractor_id TEXT REFERENCES contractors(id),
    role_target TEXT,
    title TEXT NOT NULL,
    message TEXT NOT NULL,
    severity TEXT NOT NULL DEFAULT 'INFO', -- INFO | WARNING | CRITICAL | SUCCESS
    link_module TEXT,
    link_entity_id TEXT,
    is_read INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id TEXT PRIMARY KEY,
    seq_num INTEGER NOT NULL,
    user_id TEXT,
    user_email TEXT,
    user_role TEXT,
    action TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id TEXT,
    old_value_json TEXT,
    new_value_json TEXT,
    reason TEXT,
    ip_address TEXT,
    prev_hash TEXT NOT NULL,
    entry_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);

-- 14. EMAIL ALERTS CONFIGURATION & OUTBOX (CRITICALITY-BASED NOTIFICATIONS)
CREATE TABLE IF NOT EXISTS email_settings (
    id TEXT PRIMARY KEY,
    statkraft_email TEXT NOT NULL DEFAULT 'mcencara@seyses.com',
    seyses_cc_email TEXT DEFAULT '',
    demo_override_contractor_email TEXT DEFAULT '',
    auto_send_on_create INTEGER NOT NULL DEFAULT 1,
    auto_send_on_notify INTEGER NOT NULL DEFAULT 1,
    auto_send_on_escalate INTEGER NOT NULL DEFAULT 1,
    updated_by TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS email_outbox (
    id TEXT PRIMARY KEY,
    finding_id TEXT,
    finding_code TEXT,
    contractor_id TEXT,
    contractor_name TEXT,
    period_code TEXT,
    criticality TEXT NOT NULL,
    risk_score INTEGER DEFAULT 0,
    routing_rule TEXT NOT NULL, -- CONTRATISTA_CC_STATKRAFT | ALERTA_DIRECTA_STATKRAFT | PRUEBA
    to_emails TEXT NOT NULL,
    cc_emails TEXT DEFAULT '',
    subject TEXT NOT NULL,
    html_body TEXT NOT NULL,
    provider TEXT NOT NULL DEFAULT 'simulado', -- brevo | resend | smtp | simulado
    delivery_status TEXT NOT NULL DEFAULT 'SIMULADO', -- ENVIADO | SIMULADO | ERROR
    error_message TEXT,
    triggered_by TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_workers_contractor ON workers(contractor_id);
CREATE INDEX IF NOT EXISTS idx_periods_contractor ON supervision_periods(contractor_id);
CREATE INDEX IF NOT EXISTS idx_period_req_period ON period_requirements(period_id);
CREATE INDEX IF NOT EXISTS idx_documents_period_req ON documents(period_requirement_id);
CREATE INDEX IF NOT EXISTS idx_findings_period ON findings(period_id);
CREATE INDEX IF NOT EXISTS idx_findings_contractor ON findings(contractor_id);
CREATE INDEX IF NOT EXISTS idx_findings_obligation ON findings(obligation_uid);
CREATE INDEX IF NOT EXISTS idx_audit_logs_created ON audit_logs(created_at);
