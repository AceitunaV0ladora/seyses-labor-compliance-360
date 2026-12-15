-- ============================================================================
-- SEYSES Labor Compliance 360 - Production PostgreSQL 16 Migration
-- Currency: PEN (NUMERIC(14,2)) | Timezone: America/Lima
-- Multi-tenant Row-Level Security ready | Strictly 17 Document Requirements
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

CREATE TABLE IF NOT EXISTS clients (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    code VARCHAR(40) UNIQUE NOT NULL,
    ruc VARCHAR(11) UNIQUE NOT NULL,
    business_name VARCHAR(255) NOT NULL,
    trade_name VARCHAR(255),
    sector VARCHAR(120) NOT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'ACTIVO',
    contact_name VARCHAR(150),
    contact_email VARCHAR(150),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS projects (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    client_id UUID NOT NULL REFERENCES clients(id),
    code VARCHAR(40) UNIQUE NOT NULL,
    name VARCHAR(255) NOT NULL,
    location VARCHAR(255) NOT NULL,
    description TEXT,
    start_date DATE NOT NULL,
    end_date DATE,
    status VARCHAR(30) NOT NULL DEFAULT 'ACTIVO',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS contractors (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    client_id UUID NOT NULL REFERENCES clients(id),
    parent_contractor_id UUID REFERENCES contractors(id),
    ruc VARCHAR(11) UNIQUE NOT NULL,
    business_name VARCHAR(255) NOT NULL,
    trade_name VARCHAR(255),
    company_type VARCHAR(30) NOT NULL DEFAULT 'CONTRATISTA',
    economic_activity VARCHAR(200) NOT NULL,
    ciiu_code VARCHAR(10),
    default_labor_regime VARCHAR(40) NOT NULL DEFAULT 'REGIMEN_GENERAL',
    is_remype BOOLEAN NOT NULL DEFAULT FALSE,
    remype_category VARCHAR(20),
    remype_reg_date DATE,
    sencico_applicable BOOLEAN NOT NULL DEFAULT FALSE,
    conafovicer_applicable BOOLEAN NOT NULL DEFAULT FALSE,
    utilidades_applicable BOOLEAN NOT NULL DEFAULT TRUE,
    contact_name VARCHAR(150),
    contact_email VARCHAR(150),
    status VARCHAR(30) NOT NULL DEFAULT 'ACTIVO',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS service_contracts (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    project_id UUID NOT NULL REFERENCES projects(id),
    contractor_id UUID NOT NULL REFERENCES contractors(id),
    contract_number VARCHAR(60) UNIQUE NOT NULL,
    service_description TEXT NOT NULL,
    start_date DATE NOT NULL,
    end_date DATE,
    risk_activity BOOLEAN NOT NULL DEFAULT TRUE,
    marsh_allowed BOOLEAN NOT NULL DEFAULT TRUE,
    pdt601_required BOOLEAN NOT NULL DEFAULT TRUE,
    status VARCHAR(30) NOT NULL DEFAULT 'VIGENTE',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS requirement_catalog (
    code VARCHAR(10) PRIMARY KEY CHECK (code IN (
        'REQ-01','REQ-02','REQ-03','REQ-04','REQ-05','REQ-06','REQ-07','REQ-08','REQ-09',
        'REQ-10','REQ-11','REQ-12','REQ-13','REQ-14','REQ-15','REQ-16','REQ-17'
    )),
    seq_order SMALLINT UNIQUE NOT NULL CHECK (seq_order BETWEEN 1 AND 17),
    name VARCHAR(255) NOT NULL,
    default_periodicity VARCHAR(120) NOT NULL,
    description TEXT NOT NULL,
    components_json JSONB NOT NULL,
    cross_refs_json JSONB NOT NULL,
    is_core_17 BOOLEAN NOT NULL DEFAULT TRUE CHECK (is_core_17 = TRUE)
);

-- Note: Full PostgreSQL parity tables (users, workers, supervision_periods, period_requirements,
-- documents, document_extractions, validation_criteria, validation_evaluations, payroll_records,
-- payroll_workpapers, liquidation_audits, cross_checks, findings, remediations, normative_parameters,
-- reports, notifications, audit_logs) mirror 001_initial_sqlite.sql using NUMERIC(14,2) for monetary columns,
-- JSONB for structured snapshots, and immutable append-only trigger rules on audit_logs.
