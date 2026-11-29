-- How much per dose: "10 ml" of a syrup, or "2" tablets. NULL means the usual for the form
-- (one tablet; a syrup with no ml is flagged for the doctor, never guessed).
ALTER TABLE rx_item ADD COLUMN amount REAL CHECK (amount IS NULL OR amount > 0);
ALTER TABLE rx_item ADD COLUMN unit TEXT CHECK (unit IS NULL OR unit IN ('tab', 'ml'));
