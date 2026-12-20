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
CHAPTER_QUIZ_SIZE = 20
OPTION_COUNT = 6
SUPPORTED_CERTS = {"qc3"}
_WORDS_CACHE: dict[str, list[dict]] = {}
_PENDING_MAILS: set = set()


async def _load_words(cert_code: str) -> list[dict]:
    if cert_code not in _WORDS_CACHE:
        _WORDS_CACHE[cert_code] = await db.query(
            "SELECT id, chapter_no, chapter_name, term, reading, meaning FROM vocab_words WHERE cert_code = $1",
            cert_code,
        )
    return _WORDS_CACHE[cert_code]


def _norm(meaning: str) -> str:
    return "".join(ch for ch in meaning.lower() if ch.isalnum())


def build_questions(words: list[dict], size: int = QUIZ_SIZE, rng: random.Random | None = None,
                    pool: list[dict] | None = None) -> list[dict]:
    """Pick `size` words (from `pool` when given, else from all words) and build one
    question each. Distractors come from the same chapter first, then from the rest
    of the word bank; no two options share the same meaning."""
    rng = rng or random.Random()
    source = pool if pool is not None else words
    chosen = rng.sample(source, min(size, len(source)))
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


async def list_chapters(user_id: str, cert_code: str) -> list[dict]:
    """The chapters with their word counts and the learner's best result for each."""
    words = await _load_words(cert_code)
    chapters: dict[int, dict] = {}
    for w in words:
        c = chapters.setdefault(w["chapter_no"], {"no": w["chapter_no"], "name": w["chapter_name"], "words": 0})
        c["words"] += 1
    rows = await db.query(
        "SELECT chapter_no, COUNT(*) AS attempts, MAX(correct_count) AS best, MAX(total_questions) AS total "
        "FROM vocab_quiz_attempts WHERE user_id = $1 AND cert_code = $2 AND chapter_no IS NOT NULL "
        "AND submitted_at IS NOT NULL GROUP BY chapter_no",
        uuid.UUID(user_id), cert_code,
    )
    mine = {r["chapter_no"]: r for r in rows}
    result = []
    for no in sorted(chapters):
        c = chapters[no]
        r = mine.get(no)
        result.append({**c, "quizSize": min(CHAPTER_QUIZ_SIZE, c["words"]),
                       "attempts": r["attempts"] if r else 0,
                       "best": r["best"] if r else None, "bestTotal": r["total"] if r else None})
    return result


async def start_quiz(user_id: str, cert_code: str, chapter_no: int | None = None) -> dict:
    words = await _load_words(cert_code)
    if len(words) < OPTION_COUNT:
        raise LookupError("No vocabulary available")
    chapter_name = None
    if chapter_no is None:
        questions = build_questions(words)
    else:
        pool = [w for w in words if w["chapter_no"] == chapter_no]
        if not pool:
            raise LookupError("Chapter not found")
        chapter_name = pool[0]["chapter_name"]
        questions = build_questions(words, CHAPTER_QUIZ_SIZE, pool=pool)
    attempt_id = uuid.uuid4()
    await db.execute(
        "INSERT INTO vocab_quiz_attempts (id, user_id, cert_code, questions, total_questions, chapter_no) "
        "VALUES ($1, $2, $3, $4::jsonb, $5, $6)",
        attempt_id, uuid.UUID(user_id), cert_code, json.dumps(questions, ensure_ascii=False), len(questions),
        chapter_no,
    )
    return {
        "attemptId": str(attempt_id),
        "chapterNo": chapter_no,
        "chapterName": chapter_name,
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
        "SELECT questions, submitted_at, chapter_no FROM vocab_quiz_attempts "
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

    # Only the full 100-question test is mailed; chapter quizzes are just saved (admins see them).
    if row["chapter_no"] is None:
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


async def list_history(user_id: str, cert_code: str, limit: int = 10, chapter_no: int | None = None) -> list[dict]:
    """Recent submitted attempts: the full test when chapter_no is None, else that chapter's quizzes."""
    rows = await db.query(
        "SELECT id, correct_count, total_questions, submitted_at FROM vocab_quiz_attempts "
        "WHERE user_id = $1 AND cert_code = $2 AND submitted_at IS NOT NULL "
        "AND chapter_no IS NOT DISTINCT FROM $4 "
        "ORDER BY submitted_at DESC LIMIT $3",
        uuid.UUID(user_id), cert_code, limit, chapter_no,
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


def aggregate_results(rows: list[dict]) -> list[dict]:
    """Group submitted attempts per learner for the admin report.

    `rows` are attempts (user_id, email, chapter_no, correct_count, total_questions,
    submitted_at). For the full test (chapter_no None) and for each chapter we keep
    the number of attempts, the best score and the latest time."""
    learners: dict[str, dict] = {}
    for r in rows:
        u = learners.setdefault(str(r["user_id"]), {
            "userId": str(r["user_id"]), "email": r["email"], "overall": None, "chapters": {},
            "attempts": [], "lastAt": None,
        })
        stamp = r["submitted_at"]
        u["attempts"].append({
            "chapterNo": r["chapter_no"], "correct": r["correct_count"],
            "total": r["total_questions"], "submittedAt": stamp.isoformat(),
        })
        if u["lastAt"] is None or stamp.isoformat() > u["lastAt"]:
            u["lastAt"] = stamp.isoformat()
        key = r["chapter_no"]
        slot = u["overall"] if key is None else u["chapters"].get(key)
        score = {"attempts": 1, "best": r["correct_count"], "total": r["total_questions"]}
        if slot is None:
            if key is None:
                u["overall"] = score
            else:
                u["chapters"][key] = score
        else:
            slot["attempts"] += 1
            if r["correct_count"] / r["total_questions"] > slot["best"] / slot["total"]:
                slot["best"], slot["total"] = r["correct_count"], r["total_questions"]
    result = list(learners.values())
    for u in result:
        u["attempts"].sort(key=lambda a: a["submittedAt"], reverse=True)
        u["chapters"] = {str(k): v for k, v in sorted(u["chapters"].items())}
    result.sort(key=lambda u: u["lastAt"], reverse=True)
    return result


async def admin_results(cert_code: str) -> dict:
    chapters = await list_chapters_basic(cert_code)
    rows = await db.query(
        "SELECT a.user_id, u.email, a.chapter_no, a.correct_count, a.total_questions, a.submitted_at "
        "FROM vocab_quiz_attempts a JOIN users u ON u.id = a.user_id "
        "WHERE a.cert_code = $1 AND a.submitted_at IS NOT NULL ORDER BY a.submitted_at DESC",
        cert_code,
    )
    return {"chapters": chapters, "learners": aggregate_results(rows)}


async def list_chapters_basic(cert_code: str) -> list[dict]:
    words = await _load_words(cert_code)
    names: dict[int, str] = {}
    for w in words:
        names.setdefault(w["chapter_no"], w["chapter_name"])
    return [{"no": no, "name": names[no]} for no in sorted(names)]
