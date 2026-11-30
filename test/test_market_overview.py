"""Check moving-average maths for the admin market overview.

Run: python3 test/test_market_overview.py
"""
import os
import sys

for candidate in (os.path.join(os.path.dirname(__file__), "..", "backend-python"), "/app"):
    if os.path.isdir(os.path.join(candidate, "services")):
        sys.path.insert(0, candidate)
        break

from services.market_overview_service import moving_averages  # noqa: E402

failures = []


def check(desc, actual, expected):
    ok = actual == expected
    print(f"  {'OK  ' if ok else 'FAIL'} {desc}" + ("" if ok else f": got {actual}, expected {expected}"))
    if not ok:
        failures.append(desc)


closes = [float(i) for i in range(1, 251)]  # 1..250
ma = moving_averages(closes)
check("MA5 = mean of last 5", ma["5"], (246 + 247 + 248 + 249 + 250) / 5)
check("MA20 = mean of last 20", ma["20"], sum(range(231, 251)) / 20)
check("MA200 = mean of last 200", ma["200"], sum(range(51, 251)) / 200)
short = moving_averages([1.0, 2.0, 3.0, 4.0, 5.0, 6.0])
check("MA5 available with 6 closes", short["5"], 4.0)
check("MA10 missing with 6 closes", short["10"], None)
check("empty history gives no averages", set(moving_averages([]).values()), {None})

if failures:
    print(f"{len(failures)} check(s) FAILED")
    sys.exit(1)
print("All checks passed.")
