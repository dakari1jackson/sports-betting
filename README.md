# sports-betting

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
python -m pip install -r requirements.txt

# Morning / whenever the slate is up
python scripts/morning_scan.py

# Same scan + attach a PrizePicks export
python scripts/morning_scan.py --board data/prizepicks/today.csv --log-candidates

# After games, score results CSV into the ledger
python scripts/score_ledger.py --results data/ledger/results_YYYY-MM-DD.csv

# Mark a logged pick as a real (play-money) bet
python scripts/mark_placed.py --pick-id 20261211-001 --stake 1
```

Outputs:

- `data/scans/scan_YYYY-MM-DD.csv` — that day’s mismatch candidates
- `data/ledger/picks.csv` — running tracker (OPEN → HIT/MISS/PUSH)
- `data/cache/` — Basketball-Reference HTML cache

## PrizePicks lines

Live PrizePicks board pulls are often blocked by Cloudflare from servers. Export the board (or copy lines) into CSV:

```csv
player,team,category,line
Victor Wembanyama,SAS,Blocked Shots,3.5
```

Template: `data/prizepicks/board_template.csv`.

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
