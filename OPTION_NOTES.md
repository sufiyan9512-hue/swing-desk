
## Stock pullback backtest (30 Nov 2026) - pullback_backtest.py, 990 liquid stocks, 2019-12..2026-11, cost 0.25%
- Plain pullback in uptrend (-3..-9% from 10d high, RSI 38-58, near EMA20), 5d exit, 2 ATR stop: avg R -0.02, win 44.9%, n 47,419 -> NO edge (random entry avg R -0.036).
- DEEP dip in uptrend (-8..-15% from 10d high, RSI<=45, EMA20>EMA50, close>EMA50), 10d exit, 3 ATR stop: avg +1.14%/trade, win 53%, avg R +0.11, n 2,440, t=7.5; years 2020 +1.35, 2021 +2.07, 2022 -0.25, 2023 +3.03, 2024 +0.94, 2025 -0.31, 2026 +0.11. Random same exit +0.25%.
- Caveats: survivorship bias (today's liquid list), picked from ~18 variants (multiple testing), bull-market sample. Paper trade 4 weeks before real money.
