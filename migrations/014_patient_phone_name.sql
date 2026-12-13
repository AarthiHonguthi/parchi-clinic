-- A patient is phone + name, not phone alone: one family phone (or the one demo phone) can hold
-- several patients. SQLite cannot drop a table's UNIQUE (clinic_id, phone), so the table is
-- rebuilt the documented way (new table, copy, drop, rename), with foreign keys off meanwhile.
-- Ids are copied as they are, so every visit, booking and message still points at its patient.
PRAGMA foreign_keys=OFF;

BEGIN;

CREATE TABLE patient_new (
    id INTEGER PRIMARY KEY,
    clinic_id INTEGER NOT NULL REFERENCES clinic(id),
    phone TEXT NOT NULL,
    name TEXT,
    age INTEGER,
    sex TEXT,
    language TEXT NOT NULL DEFAULT 'hi',
    consent_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    reminder_mode TEXT NOT NULL DEFAULT 'none'
        CHECK (reminder_mode IN ('none', 'call', 'whatsapp', 'both')),
    reminder_mode_at TEXT,
    remind_morning TEXT NOT NULL DEFAULT '09:00',
    remind_afternoon TEXT NOT NULL DEFAULT '13:00',
    remind_night TEXT NOT NULL DEFAULT '21:00'
);

INSERT INTO patient_new (id, clinic_id, phone, name, age, sex, language, consent_at, created_at,
                         reminder_mode, reminder_mode_at, remind_morning, remind_afternoon,
                         remind_night)
SELECT id, clinic_id, phone, name, age, sex, language, consent_at, created_at,
       reminder_mode, reminder_mode_at, remind_morning, remind_afternoon, remind_night
FROM patient;

DROP TABLE patient;
ALTER TABLE patient_new RENAME TO patient;

-- Same phone and same name (case and outer spaces ignored) is the same patient.
CREATE UNIQUE INDEX idx_patient_phone_name
    ON patient(clinic_id, phone, lower(trim(coalesce(name, ''))));
CREATE INDEX idx_patient_phone ON patient(phone);

COMMIT;

PRAGMA foreign_keys=ON;
