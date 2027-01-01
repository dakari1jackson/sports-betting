# Nightly pick log

Standing directives for every agent: `STANDING_INSTRUCTIONS.md`. Read that file first.

Save the board and every candidate before tip, then grade after finals. Do not wait for a tighter filter before logging. The point is to see which rules actually hit.

Paper research only. Nothing in the ledgers is a placed bet unless `placed` is marked.

Documented game-line rules live in `data/research/`. Do not save a live research card unless a rule has passed the recent-season screen. Keep the minutes-under card on its own.

## Every night, before games

```bash
# 1. Grade any finished slate that is still OPEN
python3 scripts/grade_day.py --asof YYYY-MM-DD
python3 scripts/grade_minutes_ledger.py --asof YYYY-MM-DD

# 2. Save tonight
python3 scripts/morning_scan.py --asof YYYY-MM-DD --log-candidates
python3 scripts/shortlist_plays.py --scan data/scans/scan_YYYY-MM-DD.csv
python3 scripts/minutes_scan.py --asof YYYY-MM-DD --log-candidates
```

Mismatch shortlist (paper card, not the full log):

- Lined OVER only
- `core_top5` or (player rank ≤ 10 and opponent soft rank ≤ 5)
- Cleared the PrizePicks line in at least 7 of the last 10 games
- Unders stay in the ledger for research

Minutes coarse card, saved beside the full scan:

- Last-10 hits ≥ 7 and absolute edge ≥ 4
- Full candidate list stays in `data/minutes/ledger.csv`

## What cannot be rebuilt later

PrizePicks lines move and then disappear. A night with no saved board cannot be graded against the line we would have used. Grade only nights that were snapshotted.


## Category under cards

After `minutes_scan.py`, the morning loop can rely on `grade_minutes_ledger.py` to grade:

- `data/minutes/scans/points_unders_YYYY-MM-DD.csv`
- `data/minutes/scans/pts_rebs_unders_YYYY-MM-DD.csv`

Those cards are separate from the mismatch shortlist. Strategy candidates that are not yet cards live in the daily scan notes.
