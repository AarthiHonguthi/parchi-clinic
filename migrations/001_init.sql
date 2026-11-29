-- Every table carries clinic_id so multi-clinic is a data change, not a migration.

CREATE TABLE clinic (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL
);

CREATE TABLE staff (
    id INTEGER PRIMARY KEY,
    clinic_id INTEGER NOT NULL REFERENCES clinic(id),
    name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('doctor', 'assistant', 'compounder')),
    pin_hash TEXT NOT NULL
);

CREATE TABLE patient (
    id INTEGER PRIMARY KEY,
    clinic_id INTEGER NOT NULL REFERENCES clinic(id),
    phone TEXT NOT NULL,
    name TEXT,
    age INTEGER,
    sex TEXT,
    caregiver_phone TEXT,
    consent_at TEXT,
    UNIQUE (clinic_id, phone)
);

CREATE TABLE medicine (
    id INTEGER PRIMARY KEY,
    clinic_id INTEGER NOT NULL REFERENCES clinic(id),
    brand TEXT NOT NULL,
    salt TEXT NOT NULL,
    strength TEXT,
    form TEXT,
    colour TEXT,
    unit TEXT,
    price_paise INTEGER NOT NULL DEFAULT 0,
    reorder_level INTEGER NOT NULL DEFAULT 0,
    photo_path TEXT,
    aliases TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE batch (
    id INTEGER PRIMARY KEY,
    clinic_id INTEGER NOT NULL REFERENCES clinic(id),
    medicine_id INTEGER NOT NULL REFERENCES medicine(id),
    batch_no TEXT NOT NULL,
    expiry TEXT NOT NULL
);

CREATE TABLE visit (
    id INTEGER PRIMARY KEY,
    clinic_id INTEGER NOT NULL REFERENCES clinic(id),
    patient_id INTEGER NOT NULL REFERENCES patient(id),
    state TEXT NOT NULL DEFAULT 'draft'
        CHECK (state IN ('draft', 'approved', 'given', 'outside', 'cancelled')),
    transcript TEXT NOT NULL DEFAULT '[]',
    complaints TEXT,
    findings TEXT,
    diagnosis TEXT,
    advice TEXT,
    version INTEGER NOT NULL DEFAULT 1,
    parent_visit_id INTEGER REFERENCES visit(id),
    approved_by INTEGER REFERENCES staff(id),
    approved_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Append-only. Batch quantity = SUM(delta). Never UPDATE or DELETE.
CREATE TABLE stock_movement (
    id INTEGER PRIMARY KEY,
    clinic_id INTEGER NOT NULL REFERENCES clinic(id),
    batch_id INTEGER NOT NULL REFERENCES batch(id),
    delta INTEGER NOT NULL,
    reason TEXT NOT NULL,
    visit_id INTEGER REFERENCES visit(id),
    staff_id INTEGER REFERENCES staff(id),
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE rx_item (
    id INTEGER PRIMARY KEY,
    clinic_id INTEGER NOT NULL REFERENCES clinic(id),
    visit_id INTEGER NOT NULL REFERENCES visit(id),
    medicine_id INTEGER REFERENCES medicine(id),
    outside_name TEXT,
    dose TEXT,
    timing TEXT,
    days INTEGER,
    unit TEXT,
    qty INTEGER,
    packet_no INTEGER
);

-- What the AI drafted, kept next to what the doctor approved.
CREATE TABLE ai_draft (
    id INTEGER PRIMARY KEY,
    clinic_id INTEGER NOT NULL REFERENCES clinic(id),
    visit_id INTEGER NOT NULL REFERENCES visit(id),
    provider TEXT NOT NULL,
    raw_json TEXT NOT NULL,
    matched_json TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Every doctor edit to a draft item. Source for the drug-name error rate.
CREATE TABLE draft_edit (
    id INTEGER PRIMARY KEY,
    clinic_id INTEGER NOT NULL REFERENCES clinic(id),
    visit_id INTEGER NOT NULL REFERENCES visit(id),
    field TEXT NOT NULL,
    before TEXT,
    after TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE bill (
    id INTEGER PRIMARY KEY,
    clinic_id INTEGER NOT NULL REFERENCES clinic(id),
    visit_id INTEGER NOT NULL REFERENCES visit(id),
    total_paise INTEGER NOT NULL,
    lines_json TEXT NOT NULL,
    request_id TEXT NOT NULL UNIQUE
);

CREATE TABLE document (
    id INTEGER PRIMARY KEY,
    clinic_id INTEGER NOT NULL REFERENCES clinic(id),
    visit_id INTEGER NOT NULL REFERENCES visit(id),
    path TEXT NOT NULL,
    sha256 TEXT NOT NULL
);

CREATE TABLE outbox (
    id INTEGER PRIMARY KEY,
    clinic_id INTEGER NOT NULL REFERENCES clinic(id),
    kind TEXT NOT NULL,
    to_phone TEXT NOT NULL,
    payload TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    tries INTEGER NOT NULL DEFAULT 0,
    next_try_at TEXT NOT NULL DEFAULT (datetime('now')),
    dedupe_key TEXT NOT NULL UNIQUE
);

CREATE TABLE patient_message (
    id INTEGER PRIMARY KEY,
    clinic_id INTEGER NOT NULL REFERENCES clinic(id),
    patient_id INTEGER NOT NULL REFERENCES patient(id),
    direction TEXT NOT NULL CHECK (direction IN ('in', 'out')),
    text TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE reminder (
    id INTEGER PRIMARY KEY,
    clinic_id INTEGER NOT NULL REFERENCES clinic(id),
    visit_id INTEGER NOT NULL REFERENCES visit(id),
    due_at TEXT NOT NULL,
    slot TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    answer TEXT,
    answered_at TEXT
);

CREATE TABLE audit (
    id INTEGER PRIMARY KEY,
    clinic_id INTEGER NOT NULL REFERENCES clinic(id),
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    entity TEXT NOT NULL,
    before TEXT,
    after TEXT,
    at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX idx_movement_batch ON stock_movement(batch_id);
CREATE INDEX idx_visit_patient ON visit(patient_id);
CREATE INDEX idx_outbox_due ON outbox(status, next_try_at);
