# Minutes / usage track (separate from mismatch)

This folder is a **different study** from `data/ledger/` (the defense-mismatch lab).
Do not mix ledgers. Grade and learn each strategy on its own.

## Hypothesis

Prop edges are mostly **who plays and how many minutes**, then production rate:

1. Estimate tonight’s minutes (recent median + coarse bump when teammates are Out).
2. Multiply by recent per-minute rate in the prop category.
3. Compare to the PrizePicks line → `edge = proj_stat - line`.
4. Keep only rows with |edge| ≥ 1.5 and L10 clears ≥ 6/10 on that side.
5. Coarse play card for grading: L10 ≥ 7 and |edge| ≥ 4. The full candidate list is still logged.

## Commands

```bash
# Scan a slate (writes data/minutes/scans/minutes_scan_YYYY-MM-DD.csv)
python3 scripts/minutes_scan.py --asof 2026-12-16

# Log candidates into the minutes ledger only
python3 scripts/minutes_scan.py --asof 2026-12-16 --log-candidates

# Grade after finals
python3 scripts/grade_minutes_ledger.py --asof 2026-12-16
```

## What this is not

- Not a full rotation model (no depth chart scrape, no coach quotes parser yet).
- Minutes bumps for Out teammates are a coarse heuristic to log and grade — not “truth.”
- PrizePicks is still the line source for now so we can compare apples-to-apples with the mismatch study; the *model* is minutes/usage, not the app.
- Grades through 2026-12-23 are in `README_grades.md`.


- Paper test card: minutes-model UNDER, L10 ≥ 7, absolute edge ≥ 4, no Day-To-Day tag.
