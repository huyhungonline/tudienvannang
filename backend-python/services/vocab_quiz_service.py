"""Vocabulary quiz: 100 random words, each with 6 Vietnamese meanings to choose from.

The correct option positions are stored server-side with the attempt, so the
answers can never be read from the questions sent to the browser and the score
cannot be tampered with.
"""
import asyncio
import json
import random
import uuid

import db
from services import email_service

QUIZ_SIZE = 100
OPTION_COUNT = 6
SUPPORTED_CERTS = {"qc3"}
_WORDS_CACHE: dict[str, list[dict]] = {}
_PENDING_MAILS: set = set()


async def _load_words(cert_code: str) -> list[dict]:
    if cert_code not in _WORDS_CACHE:
        _WORDS_CACHE[cert_code] = await db.query(
            "SELECT id, chapter_no, term, reading, meaning FROM vocab_words WHERE cert_code = $1",
            cert_code,
        )
    return _WORDS_CACHE[cert_code]


def _norm(meaning: str) -> str:
    return "".join(ch for ch in meaning.lower() if ch.isalnum())


def build_questions(words: list[dict], size: int = QUIZ_SIZE, rng: random.Random | None = None) -> list[dict]:
    """Pick `size` words and build one question each. Distractors come from the
    same chapter first, then from the rest of the word bank; no two options share
    the same meaning."""
    rng = rng or random.Random()
    chosen = rng.sample(words, min(size, len(words)))
    by_chapter: dict[int, list[dict]] = {}
    for w in words:
        by_chapter.setdefault(w["chapter_no"], []).append(w)

    questions = []
    for w in chosen:
        used = {_norm(w["meaning"])}
        distractors: list[str] = []
        same = [x for x in by_chapter[w["chapter_no"]] if x["id"] != w["id"]]
        other = [x for x in words if x["chapter_no"] != w["chapter_no"]]
        rng.shuffle(same)
        rng.shuffle(other)
        for x in same + other:
            key = _norm(x["meaning"])
            if key in used:
                continue
            used.add(key)
            distractors.append(x["meaning"])
            if len(distractors) == OPTION_COUNT - 1:
                break
        options = [w["meaning"], *distractors]
        rng.shuffle(options)
        questions.append({
            "wordId": w["id"],
            "term": w["term"],
            "reading": w["reading"],
            "options": options,
            "correctIndex": options.index(w["meaning"]),
        })
    return questions


async def start_quiz(user_id: str, cert_code: str) -> dict:
    words = await _load_words(cert_code)
    if len(words) < OPTION_COUNT:
        raise LookupError("No vocabulary available")
    questions = build_questions(words)
    attempt_id = uuid.uuid4()
    await db.execute(
        "INSERT INTO vocab_quiz_attempts (id, user_id, cert_code, questions, total_questions) "
        "VALUES ($1, $2, $3, $4::jsonb, $5)",
        attempt_id, uuid.UUID(user_id), cert_code, json.dumps(questions, ensure_ascii=False), len(questions),
    )
    return {
        "attemptId": str(attempt_id),
        "total": len(questions),
        "questions": [
            {"no": i + 1, "term": q["term"], "reading": q["reading"], "options": q["options"]}
            for i, q in enumerate(questions)
        ],
    }


async def submit_quiz(user_id: str, cert_code: str, attempt_id: str, answers: list[int | None]) -> dict:
    try:
        aid = uuid.UUID(attempt_id)
    except ValueError:
        raise LookupError("Attempt not found")
    row = await db.query_one(
        "SELECT questions, submitted_at FROM vocab_quiz_attempts "
        "WHERE id = $1 AND user_id = $2 AND cert_code = $3",
        aid, uuid.UUID(user_id), cert_code,
    )
    if not row:
        raise LookupError("Attempt not found")
    if row["submitted_at"] is not None:
        raise ValueError("Bài này đã được nộp rồi")
    questions = row["questions"]
    if isinstance(questions, str):
        questions = json.loads(questions)
    if len(answers) != len(questions):
        raise ValueError("Số câu trả lời không khớp với đề")

    wrong, correct = [], 0
    for i, (q, a) in enumerate(zip(questions, answers)):
        if isinstance(a, int) and 0 <= a < len(q["options"]) and a == q["correctIndex"]:
            correct += 1
        else:
            wrong.append({
                "no": i + 1,
                "term": q["term"],
                "reading": q["reading"],
                "selected": q["options"][a] if isinstance(a, int) and 0 <= a < len(q["options"]) else None,
                "correct": q["options"][q["correctIndex"]],
            })
    total = len(questions)

    saved = await db.query_one(
        "UPDATE vocab_quiz_attempts SET answers = $1::jsonb, correct_count = $2, submitted_at = NOW() "
        "WHERE id = $3 AND submitted_at IS NULL RETURNING id",
        json.dumps(answers), correct, aid,
    )
    if not saved:
        raise ValueError("Bài này đã được nộp rồi")

    task = asyncio.create_task(_send_result_email(user_id, correct, total, wrong))
    _PENDING_MAILS.add(task)
    task.add_done_callback(_PENDING_MAILS.discard)
    return {"correct": correct, "total": total, "percent": round(correct * 100 / total, 1), "wrong": wrong}


async def _send_result_email(user_id: str, correct: int, total: int, wrong: list[dict]) -> None:
    """Mail the score to the learner. Never raises: the result is already saved."""
    try:
        user = await db.query_one("SELECT email FROM users WHERE id = $1", uuid.UUID(user_id))
        if user and user.get("email"):
            await asyncio.to_thread(
                email_service.send_vocab_quiz_result_email, user["email"], correct, total, wrong
            )
    except Exception as e:
        print(f"Vocab quiz result email failed for user {user_id}: {e}")


async def list_history(user_id: str, cert_code: str, limit: int = 10) -> list[dict]:
    rows = await db.query(
        "SELECT id, correct_count, total_questions, submitted_at FROM vocab_quiz_attempts "
        "WHERE user_id = $1 AND cert_code = $2 AND submitted_at IS NOT NULL "
        "ORDER BY submitted_at DESC LIMIT $3",
        uuid.UUID(user_id), cert_code, limit,
    )
    return [
        {
            "id": str(r["id"]),
            "correct": r["correct_count"],
            "total": r["total_questions"],
            "submittedAt": r["submitted_at"].isoformat(),
        }
        for r in rows
    ]
