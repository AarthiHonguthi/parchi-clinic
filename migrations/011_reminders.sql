-- Dose reminders by call or WhatsApp, the way the patient chooses (plan 0015).

-- How the patient wants reminders. 'none' until they choose; the time of the choice is the
-- consent record (DPDP).
ALTER TABLE patient ADD COLUMN reminder_mode TEXT NOT NULL DEFAULT 'none'
    CHECK (reminder_mode IN ('none', 'call', 'whatsapp', 'both'));
ALTER TABLE patient ADD COLUMN reminder_mode_at TEXT;

-- A dose reminder ('dose' rows of the existing reminder table) knows its patient and which
-- medicines are due at that time (JSON list of rx_item ids), fixed when it is created.
ALTER TABLE reminder ADD COLUMN patient_id INTEGER REFERENCES patient(id);
ALTER TABLE reminder ADD COLUMN item_ids TEXT;
CREATE INDEX idx_reminder_patient ON reminder(patient_id, kind, status);

-- One row per call. At most two per dose reminder: the UNIQUE key means a restarted worker can
-- never ring the patient a third time. `state` is the call's progress (which medicine, answers).
CREATE TABLE call_attempt (
    id INTEGER PRIMARY KEY,
    clinic_id INTEGER NOT NULL REFERENCES clinic(id),
    reminder_id INTEGER NOT NULL REFERENCES reminder(id),
    patient_id INTEGER NOT NULL REFERENCES patient(id),
    attempt INTEGER NOT NULL CHECK (attempt IN (1, 2)),
    -- web = rings on the in-app phone page; twilio = a real call (ext_id is Twilio's call id).
    transport TEXT NOT NULL DEFAULT 'web' CHECK (transport IN ('web', 'twilio')),
    ext_id TEXT,
    status TEXT NOT NULL DEFAULT 'ringing'
        CHECK (status IN ('ringing', 'answered', 'no_answer', 'ended')),
    state TEXT NOT NULL DEFAULT '{}',
    started_at TEXT NOT NULL DEFAULT (datetime('now')),
    answered_at TEXT,
    ended_at TEXT,
    UNIQUE (reminder_id, attempt)
);

-- The medicine history. One answer per medicine per dose time. Add-only, like stock_movement.
-- taken = said yes, not_taken = said no, not_yet = "I will take it later",
-- not_answered = both calls missed or no WhatsApp reply, unclear = asked twice, still not clear
-- (we never guess, rule 3).
CREATE TABLE dose_event (
    id INTEGER PRIMARY KEY,
    clinic_id INTEGER NOT NULL REFERENCES clinic(id),
    patient_id INTEGER NOT NULL REFERENCES patient(id),
    visit_id INTEGER NOT NULL REFERENCES visit(id),
    rx_item_id INTEGER NOT NULL REFERENCES rx_item(id),
    reminder_id INTEGER NOT NULL REFERENCES reminder(id),
    outcome TEXT NOT NULL
        CHECK (outcome IN ('taken', 'not_taken', 'not_yet', 'not_answered', 'unclear')),
    said_text TEXT,
    source TEXT NOT NULL
        CHECK (source IN ('call', 'whatsapp_button', 'whatsapp_text', 'system')),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (reminder_id, rx_item_id)
);

CREATE INDEX idx_dose_event_patient ON dose_event(patient_id, created_at);
CREATE INDEX idx_call_attempt_status ON call_attempt(status, started_at);

CREATE TRIGGER dose_event_no_update BEFORE UPDATE ON dose_event
BEGIN SELECT RAISE(ABORT, 'dose_event is append-only'); END;
CREATE TRIGGER dose_event_no_delete BEFORE DELETE ON dose_event
BEGIN SELECT RAISE(ABORT, 'dose_event is append-only'); END;
