"""Vocabulary quiz: chapter quiz generation and the admin results report (pure logic, no DB)."""
import datetime
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services import vocab_quiz_service as svc


def make_words(chapters=3, per_chapter=30):
    words, n = [], 0
    for c in range(1, chapters + 1):
        for i in range(per_chapter):
            n += 1
            words.append({"id": n, "chapter_no": c, "chapter_name": f"ch{c}",
                          "term": f"T{c}-{i}", "reading": "よみ", "meaning": f"nghia {c}-{i}"})
    return words


class ChapterQuizTest(unittest.TestCase):
    def test_chapter_quiz_has_20_unique_words_from_that_chapter(self):
        words = make_words()
        pool = [w for w in words if w["chapter_no"] == 2]
        qs = svc.build_questions(words, svc.CHAPTER_QUIZ_SIZE, rng=random.Random(1), pool=pool)
        self.assertEqual(len(qs), 20)
        self.assertEqual(len({q["wordId"] for q in qs}), 20)
        by_id = {w["id"]: w for w in words}
        for q in qs:
            self.assertEqual(by_id[q["wordId"]]["chapter_no"], 2)
            self.assertEqual(len(q["options"]), 6)
            self.assertEqual(len(set(q["options"])), 6)
            self.assertEqual(q["options"][q["correctIndex"]], by_id[q["wordId"]]["meaning"])

    def test_small_chapter_gives_fewer_questions(self):
        words = make_words(per_chapter=12)
        pool = [w for w in words if w["chapter_no"] == 1]
        qs = svc.build_questions(words, svc.CHAPTER_QUIZ_SIZE, pool=pool)
        self.assertEqual(len(qs), 12)

    def test_full_test_still_uses_all_words(self):
        words = make_words()
        qs = svc.build_questions(words, 100, rng=random.Random(2))
        self.assertEqual(len(qs), 90)  # only 90 words exist
        self.assertEqual({w["chapter_no"] for w in words if w["id"] in {q["wordId"] for q in qs}}, {1, 2, 3})


class AdminAggregationTest(unittest.TestCase):
    @staticmethod
    def attempt(user, email, chapter, correct, total, minute):
        return {"user_id": user, "email": email, "chapter_no": chapter, "correct_count": correct,
                "total_questions": total,
                "submitted_at": datetime.datetime(2026, 12, 20, 10, minute, tzinfo=datetime.timezone.utc)}

    def test_groups_best_score_and_attempt_count_per_learner(self):
        rows = [
            self.attempt("u1", "a@x.com", 1, 12, 20, 1),
            self.attempt("u1", "a@x.com", 1, 18, 20, 5),
            self.attempt("u1", "a@x.com", 1, 15, 20, 9),
            self.attempt("u1", "a@x.com", None, 70, 100, 7),
            self.attempt("u2", "b@x.com", 3, 20, 20, 20),
        ]
        out = svc.aggregate_results(rows)
        self.assertEqual([u["email"] for u in out], ["b@x.com", "a@x.com"])  # latest activity first
        a = next(u for u in out if u["email"] == "a@x.com")
        self.assertEqual(a["chapters"]["1"], {"attempts": 3, "best": 18, "total": 20})
        self.assertEqual(a["overall"], {"attempts": 1, "best": 70, "total": 100})
        self.assertEqual(len(a["attempts"]), 4)
        self.assertEqual(a["attempts"][0]["chapterNo"], 1)  # newest first (minute 9 is chapter 1)
        b = next(u for u in out if u["email"] == "b@x.com")
        self.assertIsNone(b["overall"])
        self.assertEqual(list(b["chapters"]), ["3"])

    def test_no_attempts_gives_empty_report(self):
        self.assertEqual(svc.aggregate_results([]), [])


if __name__ == "__main__":
    unittest.main()
