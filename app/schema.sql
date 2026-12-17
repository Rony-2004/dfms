-- DFMS Online: PostgreSQL (Neon) schema. Safe to run again: only creates what is missing.

CREATE TABLE IF NOT EXISTS app_meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS settings (
    id            INT PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    org_name      TEXT NOT NULL DEFAULT 'DF Management System',
    receipt_note  TEXT NOT NULL DEFAULT 'Thank you.'
);

CREATE TABLE IF NOT EXISTS areas (
    id          SERIAL PRIMARY KEY,
    name        TEXT NOT NULL,
    active      BOOLEAN NOT NULL DEFAULT TRUE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_areas_name ON areas (lower(name));

CREATE TABLE IF NOT EXISTS users (
    id             SERIAL PRIMARY KEY,
    name           TEXT NOT NULL,
    mobile         TEXT NOT NULL DEFAULT '',
    username       TEXT NOT NULL,
    password_hash  TEXT NOT NULL,
    role           TEXT NOT NULL CHECK (role IN ('ADMIN', 'AREA_ADMIN')),
    active         BOOLEAN NOT NULL DEFAULT TRUE,
    must_change    BOOLEAN NOT NULL DEFAULT TRUE,
    last_login     TIMESTAMPTZ,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_users_username ON users (lower(username));

-- Which areas an area admin looks after. An area has at most one area admin.
CREATE TABLE IF NOT EXISTS user_areas (
    user_id  INT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    area_id  INT NOT NULL REFERENCES areas (id) ON DELETE CASCADE,
    PRIMARY KEY (user_id, area_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_user_areas_area ON user_areas (area_id);

CREATE TABLE IF NOT EXISTS members (
    id           SERIAL PRIMARY KEY,
    member_no    TEXT UNIQUE,
    name         TEXT NOT NULL,
    father_name  TEXT NOT NULL DEFAULT '',
    mobile       TEXT NOT NULL DEFAULT '',
    address      TEXT NOT NULL DEFAULT '',
    area_id      INT NOT NULL REFERENCES areas (id),
    monthly_fee  INT NOT NULL CHECK (monthly_fee > 0),
    joined_on    DATE NOT NULL,
    active       BOOLEAN NOT NULL DEFAULT TRUE,
    notes        TEXT NOT NULL DEFAULT '',
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_members_area ON members (area_id);

-- Fee changes: a new fee applies from its month; earlier months keep the old fee.
CREATE TABLE IF NOT EXISTS fee_history (
    member_id   INT NOT NULL REFERENCES members (id) ON DELETE CASCADE,
    from_month  DATE NOT NULL,
    fee         INT NOT NULL CHECK (fee > 0),
    PRIMARY KEY (member_id, from_month)
);

-- Cash a sub admin handed over to the main admin.
CREATE TABLE IF NOT EXISTS settlements (
    id          SERIAL PRIMARY KEY,
    user_id     INT NOT NULL REFERENCES users (id),
    amount      INT NOT NULL,
    payments    INT NOT NULL,
    settled_by  INT NOT NULL REFERENCES users (id),
    settled_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_settlements_user ON settlements (user_id);

CREATE TABLE IF NOT EXISTS payments (
    id            SERIAL PRIMARY KEY,
    receipt_no    TEXT NOT NULL UNIQUE,
    member_id     INT NOT NULL REFERENCES members (id),
    amount        INT NOT NULL CHECK (amount > 0),
    mode          TEXT NOT NULL CHECK (mode IN ('CASH', 'ONLINE')),
    reference     TEXT NOT NULL DEFAULT '',
    months_text   TEXT NOT NULL,
    month_count   INT NOT NULL,
    collected_by  INT REFERENCES users (id),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- PAID counts at once. REJECTED = cancelled by the main admin (months become unpaid again).
    status        TEXT NOT NULL DEFAULT 'PAID' CHECK (status IN ('PAID', 'REJECTED')),
    settlement_id INT REFERENCES settlements (id),
    checked_by    INT REFERENCES users (id),
    checked_at    TIMESTAMPTZ,
    reject_reason TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS ix_payments_member ON payments (member_id);
CREATE INDEX IF NOT EXISTS ix_payments_created ON payments (created_at);
CREATE INDEX IF NOT EXISTS ix_payments_status ON payments (status);

-- One row per month a member has covered (paid or paid in advance).
CREATE TABLE IF NOT EXISTS payment_months (
    member_id       INT NOT NULL REFERENCES members (id) ON DELETE CASCADE,
    month           DATE NOT NULL,
    payment_id      INT NOT NULL REFERENCES payments (id),
    status          TEXT NOT NULL CHECK (status IN ('ALLOCATED', 'ADVANCE')),
    fee             INT NOT NULL,
    converted_from  INT REFERENCES payments (id),
    PRIMARY KEY (member_id, month)
);
CREATE INDEX IF NOT EXISTS ix_payment_months_payment ON payment_months (payment_id);

CREATE TABLE IF NOT EXISTS counters (
    name  TEXT PRIMARY KEY,
    value INT NOT NULL
);

CREATE TABLE IF NOT EXISTS activity (
    id       BIGSERIAL PRIMARY KEY,
    at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    user_id  INT,
    action   TEXT NOT NULL,
    detail   TEXT NOT NULL DEFAULT ''
);

-- ---- upgrades for databases made by older versions --------------------------
ALTER TABLE users ADD COLUMN IF NOT EXISTS deleted BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE payments ADD COLUMN IF NOT EXISTS settlement_id INT REFERENCES settlements (id);
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid = 'payments'::regclass AND conname = 'payments_status_check'
               AND pg_get_constraintdef(oid) LIKE '%PENDING%') THEN
        ALTER TABLE payments DROP CONSTRAINT payments_status_check;
        UPDATE payments SET status = 'PAID' WHERE status <> 'REJECTED';
        ALTER TABLE payments ADD CONSTRAINT payments_status_check CHECK (status IN ('PAID', 'REJECTED'));
        ALTER TABLE payments ALTER COLUMN status SET DEFAULT 'PAID';
    END IF;
END $$;
CREATE INDEX IF NOT EXISTS ix_payments_unsettled ON payments (collected_by) WHERE settlement_id IS NULL;

-- ---- v4: area admins work offline with sheets ---------------------------------
ALTER TABLE members ADD COLUMN IF NOT EXISTS assigned_to INT REFERENCES users (id) ON DELETE SET NULL;
CREATE TABLE IF NOT EXISTS sheets (
    id           TEXT PRIMARY KEY,
    collector_id INT NOT NULL REFERENCES users (id),
    month        DATE NOT NULL,
    member_ids   INT[] NOT NULL,
    made_by      INT REFERENCES users (id),
    made_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    imported_at  TIMESTAMPTZ,
    imported_by  INT REFERENCES users (id),
    paid_count   INT,
    paid_amount  INT
);
ALTER TABLE payments ADD COLUMN IF NOT EXISTS sheet_id TEXT REFERENCES sheets (id);
