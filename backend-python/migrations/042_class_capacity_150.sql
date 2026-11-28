-- Raise the IT Passport registration capacity and the default for new sessions.
ALTER TABLE class_sessions ALTER COLUMN capacity SET DEFAULT 150;
UPDATE class_sessions SET capacity = 150 WHERE course = 'it-passport' AND capacity < 150;
