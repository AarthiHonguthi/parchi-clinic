-- The patient's own reminder times (plan 0015), asked by the compounder at registration.
-- IST wall-clock 'HH:MM'. Defaults: morning 9 am, afternoon 1 pm, night 9 pm.
ALTER TABLE patient ADD COLUMN remind_morning TEXT NOT NULL DEFAULT '09:00';
ALTER TABLE patient ADD COLUMN remind_afternoon TEXT NOT NULL DEFAULT '13:00';
ALTER TABLE patient ADD COLUMN remind_night TEXT NOT NULL DEFAULT '21:00';

-- Reminders already scheduled at the old fixed times (08:00 and 20:00 IST) move to the new
-- defaults (09:00 and 21:00 IST). Stored in UTC: 02:30 -> 03:30, 14:30 -> 15:30.
UPDATE reminder SET due_at = substr(due_at, 1, 11) || '03:30:00'
WHERE kind = 'dose' AND status = 'pending' AND slot = 'morning' AND substr(due_at, 12) = '02:30:00';
UPDATE reminder SET due_at = substr(due_at, 1, 11) || '15:30:00'
WHERE kind = 'dose' AND status = 'pending' AND slot = 'night' AND substr(due_at, 12) = '14:30:00';
