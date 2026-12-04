-- QC検定 3級 real-exam format: 90 minutes. JSA does not publish the question
-- count; candidate reports put it at about 90 (45 methods + 45 practice).
INSERT INTO certificate_exam_config (certificate_id, question_count, duration_minutes, required_answers, note)
SELECT id, 90, 90, NULL, 'Đề thi thật 90 phút, khoảng 90 câu (手法 45 + 実践 45). Đạt khi tổng ≥70% và mỗi nhóm ≥50%.'
FROM certificates WHERE code = 'qc3'
ON CONFLICT (certificate_id) DO UPDATE SET
  question_count   = EXCLUDED.question_count,
  duration_minutes = EXCLUDED.duration_minutes,
  required_answers = EXCLUDED.required_answers,
  note             = EXCLUDED.note,
  updated_at       = NOW();
