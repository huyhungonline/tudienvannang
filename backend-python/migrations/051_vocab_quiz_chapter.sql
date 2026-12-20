-- Chapter quizzes (20 words of one chapter) reuse vocab_quiz_attempts; NULL chapter_no = the full 100-word test.
ALTER TABLE vocab_quiz_attempts ADD COLUMN IF NOT EXISTS chapter_no INTEGER;
CREATE INDEX IF NOT EXISTS idx_vocab_quiz_attempts_chapter ON vocab_quiz_attempts (cert_code, chapter_no, submitted_at);
