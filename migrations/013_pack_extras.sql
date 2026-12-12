-- Medicines the pharmacist adds while packing, on top of what the doctor approved (plan 0016).
-- Kept apart from rx_item on purpose: an approved prescription is never edited in place, and
-- these never reach the patient's parchi, voice note, check-in or dose reminders. They only
-- change the bill and the stock ledger, when the pharmacist gives the order.
CREATE TABLE pack_extra (
    id INTEGER PRIMARY KEY,
    clinic_id INTEGER NOT NULL REFERENCES clinic(id),
    visit_id INTEGER NOT NULL REFERENCES visit(id),
    medicine_id INTEGER NOT NULL REFERENCES medicine(id),
    qty INTEGER NOT NULL CHECK (qty > 0),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (visit_id, medicine_id)
);
CREATE INDEX idx_pack_extra_visit ON pack_extra(visit_id);
