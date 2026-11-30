-- Payment tracking for paid courses (e.g. QC検定 3級); NULL means unpaid.
ALTER TABLE class_registrations ADD COLUMN IF NOT EXISTS paid_at TIMESTAMPTZ;
