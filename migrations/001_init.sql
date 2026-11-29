-- Every table carries clinic_id so multi-clinic is a data change, not a migration.

CREATE TABLE clinic (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    doctor_name TEXT NOT NULL,
    address TEXT
);

CREATE TABLE staff (
    id INTEGER PRIMARY KEY,
    clinic_id INTEGER NOT NULL REFERENCES clinic(id),
    name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('doctor', 'compounder', 'pharmacist')),
    pin_hash TEXT
);

CREATE TABLE patient (
    id INTEGER PRIMARY KEY,
    clinic_id INTEGER NOT NULL REFERENCES clinic(id),
    phone TEXT NOT NULL,
    name TEXT,
    age INTEGER,
    sex TEXT,
    language TEXT NOT NULL DEFAULT 'hi',
    consent_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (clinic_id, phone)
);

CREATE TABLE medicine (
    id INTEGER PRIMARY KEY,
    clinic_id INTEGER NOT NULL REFERENCES clinic(id),
    brand TEXT NOT NULL,
    salt TEXT NOT NULL,
    strength TEXT,
    form TEXT NOT NULL DEFAULT 'tablet',
    colour TEXT,
    shape TEXT,
    hex TEXT,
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

-- State machine: queued -> draft -> approved -> given. Cancelled from queued or draft.
CREATE TABLE visit (
    id INTEGER PRIMARY KEY,
    clinic_id INTEGER NOT NULL REFERENCES clinic(id),
    patient_id INTEGER NOT NULL REFERENCES patient(id),
    state TEXT NOT NULL DEFAULT 'queued'
        CHECK (state IN ('queued', 'recording', 'draft', 'approved', 'given', 'cancelled')),
    transcript TEXT NOT NULL DEFAULT '[]',
    complaints TEXT,
    findings TEXT,
    diagnosis TEXT,
    advice TEXT,
    patient_mentioned TEXT NOT NULL DEFAULT '[]',
    version INTEGER NOT NULL DEFAULT 1,
    parent_visit_id INTEGER REFERENCES visit(id),
    approved_at TEXT,
    given_at TEXT,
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
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE rx_item (
    id INTEGER PRIMARY KEY,
    clinic_id INTEGER NOT NULL REFERENCES clinic(id),
    visit_id INTEGER NOT NULL REFERENCES visit(id),
    position INTEGER NOT NULL DEFAULT 0,
    heard TEXT,
    medicine_id INTEGER REFERENCES medicine(id),
    status TEXT NOT NULL DEFAULT 'yellow' CHECK (status IN ('green', 'yellow', 'red')),
    flag_reason TEXT,
    confidence REAL,
    options_json TEXT NOT NULL DEFAULT '[]',
    dose TEXT,
    timing TEXT,
    days INTEGER,
    qty INTEGER,
    qty_given INTEGER,
    packet_no INTEGER
);

-- What the AI drafted, kept next to what the doctor approved.
CREATE TABLE ai_draft (
    id INTEGER PRIMARY KEY,
    clinic_id INTEGER NOT NULL REFERENCES clinic(id),
    visit_id INTEGER NOT NULL REFERENCES visit(id),
    provider TEXT NOT NULL,
    raw_json TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Every doctor edit to a draft item. Source for the drug-name error rate.
CREATE TABLE draft_edit (
    id INTEGER PRIMARY KEY,
    clinic_id INTEGER NOT NULL REFERENCES clinic(id),
    visit_id INTEGER NOT NULL REFERENCES visit(id),
    rx_item_id INTEGER,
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
    request_id TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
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

-- What the patient's phone shows. kind: text | voice | photos.
CREATE TABLE patient_message (
    id INTEGER PRIMARY KEY,
    clinic_id INTEGER NOT NULL REFERENCES clinic(id),
    patient_id INTEGER NOT NULL REFERENCES patient(id),
    visit_id INTEGER REFERENCES visit(id),
    direction TEXT NOT NULL CHECK (direction IN ('in', 'out')),
    kind TEXT NOT NULL DEFAULT 'text',
    text TEXT,
    payload TEXT NOT NULL DEFAULT '{}',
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
CREATE INDEX idx_rx_visit ON rx_item(visit_id);
CREATE INDEX idx_msg_patient ON patient_message(patient_id);
CREATE INDEX idx_outbox_due ON outbox(status, next_try_at);

-- Stock can never be edited in place.
CREATE TRIGGER stock_movement_no_update BEFORE UPDATE ON stock_movement
BEGIN SELECT RAISE(ABORT, 'stock_movement is append-only'); END;
CREATE TRIGGER stock_movement_no_delete BEFORE DELETE ON stock_movement
BEGIN SELECT RAISE(ABORT, 'stock_movement is append-only'); END;
