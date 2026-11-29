-- Messages patients send on WhatsApp (plan 0010). Meta retries a webhook until it gets a 200,
-- so the same message can arrive twice; this table makes each one count once.
CREATE TABLE inbound_message (
    wa_message_id TEXT PRIMARY KEY,
    clinic_id INTEGER NOT NULL REFERENCES clinic(id),
    patient_id INTEGER REFERENCES patient(id),
    kind TEXT NOT NULL,
    received_at TEXT NOT NULL DEFAULT (datetime('now'))
);
