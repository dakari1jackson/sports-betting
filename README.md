# sports-betting

Two research tracks (keep them separate):

1. **Mismatch** (`nba_mismatch/`, `data/ledger/`) — producer rank vs soft/tough defense.
2. **Minutes / usage** (`nba_minutes/`, `data/minutes/`) — projected minutes × per-minute rate vs the line.

Do not mix ledgers. See `data/minutes/README.md` for the second track.

Nightly loop: save every candidate before tip, grade after finals. Commands are in `NIGHTLY.md`. Standing directives: `STANDING_INSTRUCTIONS.md`.


NBA-first PrizePicks **mismatch** lab: rank players in a prop category, match them against teams that are soft/tough vs that same category, log every candidate, and learn which categories actually print.

## Strategy

For each PrizePicks-style category (points, OREB, blocks, PRA, fantasy, …):

1. Rank qualified players by season per-game production.
2. Rank teams by what **opponents average against them** in that category (soft = allows the most).
3. Emit candidates:
   - **OVER** — top-N player vs a top-N soft defense
   - **UNDER** — bottom-N player vs a top-N tough defense
4. Restrict to today’s slate, optionally join PrizePicks lines, then track HIT/MISS.

Default N = 5 for players and teams (configurable). Early phase is **data collection**, not forced betting every signal.

## Categories covered

Configured in `config/categories.yaml`:

Points, Rebounds, Assists, 3-PT Made, Blocks, Steals, Turnovers, ORB, DRB, FTM, FGA, FGM, Fouls, Minutes, Pts+Rebs, Pts+Asts, Rebs+Asts, Blks+Stls, PRA, Fantasy Score.

## Quick start

```bash
python3 -m pip install -r requirements.txt

# Pull live PrizePicks NBA lines (no upload)
python3 scripts/fetch_prizepicks.py

# Morning scan: mismatches + auto-joined PrizePicks lines
python3 scripts/morning_scan.py --log-candidates

# After games, score results into the ledger
python3 scripts/score_ledger.py --results data/ledger/results_YYYY-MM-DD.csv

# Mark a logged pick as a play-money bet
python3 scripts/mark_placed.py --pick-id 20261211-001 --stake 1
```

Outputs:

- `data/scans/scan_YYYY-MM-DD.csv` — that day’s mismatch candidates
- `data/ledger/picks.csv` — running tracker (OPEN → HIT/MISS/PUSH)
- `data/cache/` — Basketball-Reference HTML cache

## PrizePicks lines

No upload needed. The scanner pulls the live NBA board from PrizePicks’ partner API:

```bash
python3 scripts/fetch_prizepicks.py
# or just run the morning scan — it fetches + caches automatically
python3 scripts/morning_scan.py
```

Cached copy lands at `data/prizepicks/board_YYYY-MM-DD.csv`. Manual CSV still works via `--board` if you want an offline override.

## Results file format

```csv
pick_id,actual
20261211-001,4
```

or

```csv
asof,player,category,side,actual
2026-12-11,Victor Wembanyama,Blocked Shots,OVER,4
```

## Data sources

- **Basketball-Reference** — player per-game + team opponent per-game
- **ESPN scoreboard** — day’s matchups
- **PrizePicks** — optional CSV/JSON board join

## Tests

```bash
python -m pytest -q
```
