-- Staff ID used to sign in (role-based access).
ALTER TABLE staff ADD COLUMN login TEXT;
UPDATE staff SET login = CASE role WHEN 'doctor' THEN 'DR-001' WHEN 'compounder' THEN 'CMP-001' WHEN 'pharmacist' THEN 'PH-001' END WHERE login IS NULL;
CREATE UNIQUE INDEX idx_staff_login ON staff(clinic_id, login);
