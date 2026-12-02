-- Admin-configured mock exam time per certificate (one row per certificate).
CREATE TABLE IF NOT EXISTS mock_exam_schedules (
    cert TEXT PRIMARY KEY,
    exam_at TIMESTAMP NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS mock_exam_registrations (
    id UUID PRIMARY KEY,
    cert TEXT NOT NULL,
    exam_at TIMESTAMP,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL,
    occupation TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_mock_exam_registrations_cert ON mock_exam_registrations (cert, created_at DESC);
