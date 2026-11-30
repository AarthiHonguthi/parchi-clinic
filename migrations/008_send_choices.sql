-- What the doctor chose at "Approve and send" (plan 0011). Defaults keep the old behaviour.
-- send_patient: WhatsApp the parchi PDF and voice note once the pharmacist gives the medicines.
-- checkin: one "Ab kaisa lag raha hai?" after the course ends.
-- closing_note: the doctor's own short note, sent last. Written by the doctor, never by the AI.
ALTER TABLE visit ADD COLUMN send_patient INTEGER NOT NULL DEFAULT 1 CHECK (send_patient IN (0, 1));
ALTER TABLE visit ADD COLUMN checkin INTEGER NOT NULL DEFAULT 1 CHECK (checkin IN (0, 1));
ALTER TABLE visit ADD COLUMN closing_note TEXT CHECK (closing_note IS NULL OR length(closing_note) <= 300);
