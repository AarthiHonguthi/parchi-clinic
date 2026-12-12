-- Real passwords, self sign-up and doctor specializations (plan 0012).
ALTER TABLE staff ADD COLUMN password_hash TEXT;
ALTER TABLE staff ADD COLUMN phone TEXT;
ALTER TABLE staff ADD COLUMN specialization TEXT;
ALTER TABLE staff ADD COLUMN failed_logins INTEGER NOT NULL DEFAULT 0;
ALTER TABLE staff ADD COLUMN locked_until TEXT;
CREATE UNIQUE INDEX idx_staff_phone ON staff(clinic_id, phone) WHERE phone IS NOT NULL;
UPDATE staff SET specialization = 'General Physician' WHERE role = 'doctor' AND specialization IS NULL;

-- The doctor a patient is sent to, and what the compounder wrote about the problem.
ALTER TABLE visit ADD COLUMN doctor_id INTEGER REFERENCES staff(id);
ALTER TABLE visit ADD COLUMN reason TEXT;
CREATE INDEX idx_visit_doctor ON visit(clinic_id, doctor_id, state);
