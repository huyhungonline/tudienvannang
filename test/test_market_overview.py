"""Check moving-average maths for the admin market overview.

Run: python3 test/test_market_overview.py
"""
import os
import sys

for candidate in (os.path.join(os.path.dirname(__file__), "..", "backend-python"), "/app"):
    if os.path.isdir(os.path.join(candidate, "services")):
        sys.path.insert(0, candidate)
        break

from services.market_overview_service import (  # noqa: E402
    moving_averages, trend_signals, rsi_series, macd_series, find_divergence, divergence_signals,
)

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

up = {"5": 110.0, "20": 105.0, "50": 100.0, "200": 90.0}
check("uptrend short+medium", trend_signals(112.0, up), {"short": "up", "medium": "up"})
down = {"5": 90.0, "20": 95.0, "50": 100.0, "200": 110.0}
check("downtrend short+medium", trend_signals(88.0, down), {"short": "down", "medium": "down"})
mixed = {"5": 100.0, "20": 105.0, "50": 100.0, "200": 90.0}
check("price above MA20 but MA5 below -> sideways short", trend_signals(106.0, mixed)["short"], "sideways")
check("missing MA200 -> no medium trend", trend_signals(1.0, {"5": 1.0, "20": 1.0, "50": 1.0, "200": None})["medium"], None)

# --- RSI / MACD / divergence ---------------------------------------------
rising = [float(i) for i in range(1, 40)]
check("RSI of a steady rise is 100", rsi_series(rising)[-1], 100.0)
check("RSI undefined before 14 changes", rsi_series(rising)[13], None)
check("RSI of a steady fall is 0", rsi_series(list(reversed(rising)))[-1], 0.0)
check("MACD needs 26 closes", macd_series(rising[:25])[-1], None)
check("MACD positive in an uptrend", macd_series(rising)[-1] > 0, True)

# Two swing highs 8 sessions apart: price higher, indicator lower -> bearish.
price = [float(p) for p in [10, 11, 12, 13, 14, 15, 14, 13, 12, 13, 14, 15, 16, 17, 16, 15, 14, 13, 12]]
ind_bear = [float(x) for x in [5, 5, 5, 5, 5, 9, 5, 5, 5, 5, 5, 5, 5, 7, 5, 5, 5, 5, 5]]
check("price HH + indicator LH = bearish", find_divergence(price, ind_bear), "bearish")
# Two swing lows: price lower, indicator higher -> bullish.
price_l = [float(p) for p in [20, 19, 18, 17, 16, 15, 16, 17, 18, 17, 16, 15, 14, 13, 14, 15, 16, 17, 18]]
ind_bull = [float(x) for x in [5, 5, 5, 5, 5, 3, 5, 5, 5, 5, 5, 5, 5, 4, 5, 5, 5, 5, 5]]
check("price LL + indicator HL = bullish", find_divergence(price_l, ind_bull), "bullish")
ind_confirm = [float(x) for x in [5, 5, 5, 5, 5, 9, 5, 5, 5, 5, 5, 5, 5, 12, 5, 5, 5, 5, 5]]
check("indicator confirming price = no divergence", find_divergence(price, ind_confirm), None)
check("short history = no divergence", set(divergence_signals([1.0, 2.0, 3.0]).values()), {None})

if failures:
    print(f"{len(failures)} check(s) FAILED")
    sys.exit(1)
print("All checks passed.")
