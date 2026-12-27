-- Question formats beyond IT Passport's "4 options labelled ア-エ":
--   * 2-6 options with any label (1-5, イロハニ ...)
--   * several correct answers: answer_label "1,4" and source_json {"select": 2}
-- Images are described in assets_json as {"kind": "image", "path": "<code>/<file>"}.
ALTER TABLE certificate_exam_questions DROP CONSTRAINT IF EXISTS ck_cert_question_options;
ALTER TABLE certificate_exam_questions ADD CONSTRAINT ck_cert_question_options
    CHECK (source_key IS NULL OR
           (exam_id IS NOT NULL AND jsonb_typeof(options_json) = 'array'
            AND jsonb_array_length(options_json) BETWEEN 2 AND 6
            AND answer_label IS NOT NULL AND answer_label <> ''));
