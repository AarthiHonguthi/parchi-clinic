-- Appointments on the clinic calendar (hourly). Times are stored in UTC.
-- Named "booking" so it does not clash with the follow-up "appointment" table in PR #1;
-- follow-up booking should create rows here when that work is merged.
CREATE TABLE booking (
    id INTEGER PRIMARY KEY,
    clinic_id INTEGER NOT NULL REFERENCES clinic(id),
    patient_id INTEGER NOT NULL REFERENCES patient(id),
    starts_at TEXT NOT NULL,
    minutes INTEGER NOT NULL DEFAULT 15 CHECK (minutes BETWEEN 5 AND 240),
    reason TEXT,
    kind TEXT NOT NULL DEFAULT 'new' CHECK (kind IN ('new', 'follow_up', 'review')),
    status TEXT NOT NULL DEFAULT 'booked'
        CHECK (status IN ('booked', 'arrived', 'done', 'no_show', 'cancelled')),
    visit_id INTEGER REFERENCES visit(id),
    created_by TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX idx_booking_time ON booking(clinic_id, starts_at);
