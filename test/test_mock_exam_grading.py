"""Verify mock exam label normalisation and choice detection.

Run: python3 test/test_mock_exam_grading.py
"""
import sys
import os

# Works both from the repo root (backend-python/) and inside the container (/app)
for candidate in (
    os.path.join(os.path.dirname(__file__), "..", "backend-python"),
    "/app",
):
    if os.path.isdir(os.path.join(candidate, "services")):
        sys.path.insert(0, candidate)
        break

from services.mock_exam_service import (  # noqa: E402
    normalise_label,
    extract_choice_labels,
    is_true_false,
    itpp_scoring,
    select_ids_by_field_quota,
    ITPP_FIELD_OF,
    QC3_CHAPTER_QUOTA,
    QC3_PART_OF,
    qc3_part,
    qc3_scoring,
    select_ids_by_chapter_quota,
)

failures = []


def check(desc, actual, expected):
    if actual == expected:
        print(f"  OK   {desc}")
    else:
        print(f"  FAIL {desc}: got {actual!r}, expected {expected!r}")
        failures.append(desc)


print("=== normalise_label: real values found in the database ===")
check("plain circle", normalise_label("○"), "○")
check("circle with Vietnamese suffix", normalise_label("○ — Đúng"), "○")
check("plain cross", normalise_label("×"), "×")
check("cross with suffix", normalise_label("× — Sai"), "×")
check("katakana marker", normalise_label("ア"), "ア")
check("parenthesised number", normalise_label("(3)"), "3")
check("bare number", normalise_label("3"), "3")
check("cancelled question marker", normalise_label("※ — Tất cả thí sinh được công nhận đúng"), "※")
check("None", normalise_label(None), "")
check("empty", normalise_label(""), "")
check("alternate circle glyph 〇", normalise_label("〇"), "○")

print()
print("=== Equivalence: stored vs submitted forms must match ===")
check("'○ — Đúng' equals '○'", normalise_label("○ — Đúng") == normalise_label("○"), True)
check("'(2)' equals '2'", normalise_label("(2)") == normalise_label("2"), True)
check("'×' does not equal '○'", normalise_label("×") == normalise_label("○"), False)

print()
print("=== is_true_false ===")
check("circle label with bool set", is_true_false("○", True), True)
check("cross label with bool set", is_true_false("× — Sai", False), True)
check("katakana with NULL bool", is_true_false("ア", None), False)
check("number with NULL bool", is_true_false("(3)", None), False)

print()
print("=== extract_choice_labels ===")
check("true/false question", extract_choice_labels("下図は、フライス盤である。", "○"), ["○", "×"])

itpp_question = """問1 生成AIを用いた生成物の取扱いに関して,どれか。
a 好みのアーティストの楽曲に似た音楽を生成し，公開した。
b 自分のPC上に保管し,個人で視聴した。
c 偶然似た音楽が生成できたので保管した。
ア a
イ a, b
ウ a, b, c
エ b, c"""
check(
    "katakana multiple choice",
    extract_choice_labels(itpp_question, "ウ"),
    ["ア", "イ", "ウ", "エ"],
)

numbered_question = """次の記述のうち、正しいものはどれか。
(1) 第一の選択肢
(2) 第二の選択肢
(3) 第三の選択肢
(4) 第四の選択肢"""
check(
    "parenthesised multiple choice",
    extract_choice_labels(numbered_question, "(3)"),
    ["1", "2", "3", "4"],
)

check(
    "unparseable body still offers choices",
    len(extract_choice_labels("問題文のみ、選択肢が検出できない。", "イ")) >= 2,
    True,
)

print()
print("=== Grading simulation (pure logic) ===")


def grade(stored_label, submitted_label):
    expected = normalise_label(stored_label)
    chosen = normalise_label(submitted_label)
    if expected == "※":
        return True
    return bool(chosen) and chosen == expected


check("correct true/false answer", grade("○ — Đúng", "○"), True)
check("wrong true/false answer", grade("○", "×"), False)
check("correct multiple choice", grade("ウ", "ウ"), True)
check("wrong multiple choice", grade("ウ", "ア"), False)
check("paren stored vs bare submitted", grade("(4)", "4"), True)
check("unanswered counts as wrong", grade("ア", None), False)
check("cancelled question always correct", grade("※ — Tất cả thí sinh được công nhận đúng", "ア"), True)
check("cancelled question correct even if unanswered", grade("※", None), True)

def itpp_results(s_ok, m_ok, t_ok):
    groups = [("経営戦略", 35, s_ok), ("開発技術", 20, m_ok), ("技術要素", 45, t_ok)]
    return [
        {"knowledgeGroup": g, "isCorrect": i < ok}
        for g, n, ok in groups for i in range(n)
    ]


print("itpp scoring")
all_ok = itpp_scoring(itpp_results(35, 20, 45))
check("perfect score is 1000 and passes", (all_ok["totalScore"], all_ok["passed"]), (1000, True))
exact = itpp_scoring(itpp_results(21, 12, 27))
check("60 correct = 600 passes", (exact["totalScore"], exact["passed"]), (600, True))
low = itpp_scoring(itpp_results(21, 12, 26))
check("59 correct = 590 fails", (low["totalScore"], low["passed"]), (590, False))
lopsided = itpp_scoring(itpp_results(35, 3, 45))
check("high total but field < 300 fails",
      (lopsided["totalScore"] >= 600, lopsided["passed"], lopsided["failingFields"]),
      (True, False, ["management"]))

# --- Random paper selection ---------------------------------------------
groups = {"strategy": "経営戦略", "management": "開発技術", "technology": "基礎理論"}
index = [(i, groups["strategy"]) for i in range(1, 401)]     + [(i, groups["management"]) for i in range(401, 701)]     + [(i, groups["technology"]) for i in range(701, 1201)]
paper_a = select_ids_by_field_quota(index, 100)
paper_b = select_ids_by_field_quota(index, 100)


def field_counts(ids):
    f = {i: ITPP_FIELD_OF[g] for i, g in index}
    return tuple(sum(1 for i in ids if f[i] == k) for k in ("strategy", "management", "technology"))


check("paper has 100 distinct questions", (len(paper_a), len(set(paper_a))), (100, 100))
check("paper follows 35/20/45 quota", field_counts(paper_a), (35, 20, 45))
check("two papers differ", paper_a != paper_b, True)
seq = [ITPP_FIELD_OF[dict(index)[i]] for i in paper_a]
check("papers ordered strategy->management->technology",
      seq == ["strategy"] * 35 + ["management"] * 20 + ["technology"] * 45, True)
small = select_ids_by_field_quota(index[:10], 100)
check("small pool returns what exists", len(small), 10)

# --- QC3 chapter quota ---------------------------------------------------
qc_index = []
next_id = 1
for chapter, size in zip(QC3_CHAPTER_QUOTA, (27, 30, 30, 29, 30, 30, 29, 26, 24, 22)):
    qc_index += [(next_id + k, chapter) for k in range(size)]
    next_id += size
qc_chapter = dict(qc_index)
qc_paper = select_ids_by_chapter_quota(qc_index, 90, QC3_CHAPTER_QUOTA)
qc_counts = [sum(1 for i in qc_paper if qc_chapter[i] == c) for c in QC3_CHAPTER_QUOTA]
check("QC3 paper has 90 distinct questions", (len(qc_paper), len(set(qc_paper))), (90, 90))
check("QC3 paper follows chapter quota", qc_counts, list(QC3_CHAPTER_QUOTA.values()))
check("QC3 methods and practice are 45/45", (sum(qc_counts[:5]), sum(qc_counts[5:])), (45, 45))
check("QC3 small pool returns what exists", len(select_ids_by_chapter_quota(qc_index[:10], 90, QC3_CHAPTER_QUOTA)), 10)

print()
# --- QC3 手法 / 実践 scoring -----------------------------------------------
chapters = list(QC3_CHAPTER_QUOTA)
check("chapters 1-5 are 手法", [QC3_PART_OF[c] for c in chapters[:5]], ["method"] * 5)
check("chapters 6-10 are 実践", [QC3_PART_OF[c] for c in chapters[5:]], ["practice"] * 5)
check("qc3_part names the part", qc3_part(chapters[0]), {"id": "method", "nameJa": "手法"})
check("unknown chapter has no part", qc3_part("unknown"), None)


def qc3_results(method_ok, practice_ok, per_part=45):
    rows = []
    for part, ok, chapter in (("method", method_ok, chapters[0]), ("practice", practice_ok, chapters[5])):
        rows += [{"knowledgeGroup": chapter, "isCorrect": i < ok} for i in range(per_part)]
    return rows


good = qc3_scoring(qc3_results(35, 35))
check("78% with both parts >= 50% passes", (good["totalPercent"], good["passed"]), (77.8, True))
edge = qc3_scoring(qc3_results(32, 31))  # 63/90 = 70.0%
check("exactly 70% total passes", (edge["totalPercent"], edge["passed"]), (70.0, True))
below = qc3_scoring(qc3_results(32, 30))  # 62/90 = 68.9%
check("68.9% total fails", (below["totalPercent"], below["passed"]), (68.9, False))
lopsided_qc = qc3_scoring(qc3_results(45, 22))  # 74.4% total but practice 48.9%
check("high total but 実践 < 50% fails",
      (lopsided_qc["totalPassed"], lopsided_qc["passed"], lopsided_qc["failingParts"]),
      (True, False, ["practice"]))
half = qc3_scoring(qc3_results(23, 23))  # both 51.1%, total 51.1% < 70
check("parts >= 50% but total < 70% fails", (half["passed"], half["failingParts"]), (False, []))

if failures:
    print(f"{len(failures)} check(s) FAILED")
    sys.exit(1)
print("All checks passed.")
