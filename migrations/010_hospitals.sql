-- Hospitals as the top entity (plan 0013). The clinic table is the hospital.
ALTER TABLE clinic ADD COLUMN code TEXT;          -- public Hospital ID, e.g. HSP-1001
ALTER TABLE clinic ADD COLUMN join_code TEXT;     -- 6 digits, shown to the hospital's staff
ALTER TABLE clinic ADD COLUMN phone TEXT;
ALTER TABLE clinic ADD COLUMN created_at TEXT;
UPDATE clinic SET code = 'HSP-' || (1000 + id) WHERE code IS NULL;
UPDATE clinic SET join_code = '246810' WHERE id = 1 AND join_code IS NULL;
CREATE UNIQUE INDEX idx_clinic_code ON clinic(code);

-- Staff IDs and phones are unique across all hospitals, so sign-in needs no hospital field.
DROP INDEX IF EXISTS idx_staff_login;
DROP INDEX IF EXISTS idx_staff_phone;
CREATE UNIQUE INDEX idx_staff_login_global ON staff(login);
CREATE UNIQUE INDEX idx_staff_phone_global ON staff(phone) WHERE phone IS NOT NULL;
ALTER TABLE staff ADD COLUMN fee_paise INTEGER;   -- doctor's consultation fee
UPDATE staff SET fee_paise = 20000 WHERE role = 'doctor' AND fee_paise IS NULL;

-- Token for the day per doctor, and the fee charged for this visit (0 for a free follow-up).
ALTER TABLE visit ADD COLUMN token INTEGER;
ALTER TABLE visit ADD COLUMN fee_paise INTEGER;

-- A referral may go to another hospital on Parchi, by its Hospital ID.
ALTER TABLE referral ADD COLUMN to_clinic_id INTEGER REFERENCES clinic(id);
CREATE INDEX idx_referral_to_clinic ON referral(to_clinic_id, status);
