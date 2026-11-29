-- Course-end check-in, free follow-up booking and referral summary (plans 0008, 0009).

-- dose: per-dose reminders (later). checkin: the one "Ab kaisa lag raha hai?" after the course.
ALTER TABLE reminder ADD COLUMN kind TEXT NOT NULL DEFAULT 'dose' CHECK (kind IN ('dose', 'checkin'));

-- The patient's answer to the check-in. NULL until they answer or the wait runs out.
ALTER TABLE visit ADD COLUMN feeling TEXT CHECK (feeling IN ('ok', 'not_ok', 'no_reply'));

-- A free follow-up booked by the compounder. One per parchi (visit_id is the old visit).
CREATE TABLE appointment (
    id INTEGER PRIMARY KEY,
    clinic_id INTEGER NOT NULL REFERENCES clinic(id),
    patient_id INTEGER NOT NULL REFERENCES patient(id),
    visit_id INTEGER NOT NULL UNIQUE REFERENCES visit(id),
    slot_date TEXT NOT NULL,
    session TEXT NOT NULL CHECK (session IN ('subah', 'shaam')),
    token_no INTEGER NOT NULL,
    fee_paise INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'booked' CHECK (status IN ('booked', 'arrived', 'cancelled')),
    booked_by TEXT NOT NULL DEFAULT 'compounder',
    followup_visit_id INTEGER REFERENCES visit(id),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (clinic_id, slot_date, session, token_no)
);

-- Referral summary. Shared only after the patient says yes; the link expires.
CREATE TABLE referral (
    id INTEGER PRIMARY KEY,
    clinic_id INTEGER NOT NULL REFERENCES clinic(id),
    patient_id INTEGER NOT NULL REFERENCES patient(id),
    visit_id INTEGER NOT NULL REFERENCES visit(id),
    to_place TEXT NOT NULL,
    reason TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'needs_consent'
        CHECK (status IN ('needs_consent', 'shared', 'declined')),
    summary_json TEXT,
    token TEXT UNIQUE,
    consent_at TEXT,
    shared_at TEXT,
    expires_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX idx_reminder_due ON reminder(kind, status, due_at);
CREATE INDEX idx_appointment_patient ON appointment(patient_id, status);
CREATE INDEX idx_referral_patient ON referral(patient_id);
