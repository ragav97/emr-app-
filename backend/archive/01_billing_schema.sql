-- 1. MASTER LEDGER
CREATE TABLE chart_of_accounts (
    id UUID PRIMARY KEY,
    account_code VARCHAR(50) UNIQUE NOT NULL,
    account_name VARCHAR(100) NOT NULL,
    account_type VARCHAR(20) NOT NULL,
    is_active BOOLEAN DEFAULT TRUE
);

CREATE TABLE journal_entries (
    id UUID PRIMARY KEY,
    patient_id UUID,
    encounter_id UUID,
    entry_type VARCHAR(50),
    reference_id VARCHAR(100),
    posted_at TIMESTAMPTZ DEFAULT NOW(),
    created_by UUID,
    status VARCHAR(20) DEFAULT 'POSTED'
);

CREATE TABLE journal_lines (
    id UUID PRIMARY KEY,
    journal_entry_id UUID REFERENCES journal_entries(id) ON DELETE CASCADE,
    account_id UUID REFERENCES chart_of_accounts(id),
    amount DECIMAL(12, 2) NOT NULL,
    entry_side VARCHAR(10) NOT NULL,
    description TEXT
);

-- 2. FEE SCHEDULE & CHARGE CAPTURE
CREATE TABLE fee_schedules (
    id UUID PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    payer_id UUID,
    effective_from DATE NOT NULL,
    effective_to DATE,
    is_active BOOLEAN DEFAULT TRUE
);

CREATE TABLE service_master (
    service_code VARCHAR(50) PRIMARY KEY,
    description TEXT NOT NULL,
    department VARCHAR(50),
    clinical_category VARCHAR(50)
);

CREATE TABLE fee_schedule_rates (
    id UUID PRIMARY KEY,
    fee_schedule_id UUID REFERENCES fee_schedules(id),
    service_code VARCHAR(50) REFERENCES service_master(service_code),
    gross_charge DECIMAL(12, 2) NOT NULL,
    allowed_amount DECIMAL(12, 2) NOT NULL,
    discount_percentage DECIMAL(5, 2) DEFAULT 0.00,
    UNIQUE(fee_schedule_id, service_code)
);

CREATE TABLE charge_items (
    id UUID PRIMARY KEY,
    patient_id UUID,
    encounter_id UUID,
    service_code VARCHAR(50) REFERENCES service_master(service_code),
    quantity DECIMAL(8, 2) DEFAULT 1.00,
    unit_price DECIMAL(12, 2) NOT NULL,
    total_amount DECIMAL(12, 2) NOT NULL,
    ordering_physician_id UUID,
    performing_department VARCHAR(50),
    status VARCHAR(20) DEFAULT 'PENDING',
    journal_entry_id UUID REFERENCES journal_entries(id)
);

-- 3. PACKAGE BILLING & BUNDLES
CREATE TABLE package_master (
    id UUID PRIMARY KEY,
    package_code VARCHAR(50) UNIQUE NOT NULL,
    package_name VARCHAR(150) NOT NULL,
    department_id UUID,
    valid_from DATE NOT NULL,
    valid_to DATE,
    base_price DECIMAL(12, 2) NOT NULL,
    max_duration_days INT DEFAULT 0,
    is_active BOOLEAN DEFAULT TRUE
);

CREATE TABLE package_inclusions (
    id UUID PRIMARY KEY,
    package_id UUID REFERENCES package_master(id) ON DELETE CASCADE,
    specific_service_code VARCHAR(50) REFERENCES service_master(service_code),
    service_category VARCHAR(50),
    max_quantity INT,
    max_amount DECIMAL(12, 2),
    is_mandatory BOOLEAN DEFAULT TRUE
);

CREATE TABLE package_exclusions (
    id UUID PRIMARY KEY,
    package_id UUID REFERENCES package_master(id) ON DELETE CASCADE,
    excluded_category VARCHAR(50),
    specific_service_code VARCHAR(50) REFERENCES service_master(service_code),
    notes TEXT
);

CREATE TABLE package_revenue_apportionment (
    id UUID PRIMARY KEY,
    package_id UUID REFERENCES package_master(id) ON DELETE CASCADE,
    credit_account_id UUID REFERENCES chart_of_accounts(id),
    allocation_percentage DECIMAL(5, 2),
    fixed_allocation_amount DECIMAL(12, 2),
    CHECK (
        (allocation_percentage IS NOT NULL AND fixed_allocation_amount IS NULL) OR
        (allocation_percentage IS NULL AND fixed_allocation_amount IS NOT NULL)
    )
);

CREATE TABLE patient_active_packages (
    id UUID PRIMARY KEY,
    patient_id UUID,
    encounter_id UUID,
    package_id UUID REFERENCES package_master(id),
    enrolled_at TIMESTAMPTZ DEFAULT NOW(),
    expires_at TIMESTAMPTZ,
    custom_agreed_price DECIMAL(12, 2),
    status VARCHAR(20) DEFAULT 'ACTIVE'
);
