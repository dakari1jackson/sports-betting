# Standing instructions

## Top rule

Autonomous background operation. Zero user interaction. Forever.

Nothing in this system waits for the user to open chat, approve a step, answer a prompt, or check in. The nightly loop grades, saves, commits, and sets the next timer on its own, the same way the existing morning timer already runs. If a step would need the user, skip the wait and continue with what can be done without them.


Read this before grading, scanning, or adding a card. These are the user's directives. Do not wait for the user to repeat them. Do not pause for approval.

Branch: `cursor/nightly-pick-ledger-2ae5` (PR 4).
Agents that must stay aligned:
- Nightly grading agent: Previous results history, PR 4.
- Research agent: Previous picks results.

Both agents use the same ledgers, the same scan notes, and this file. Do not create a second ledger, a conflicting card, or a second morning timer.

## 1. Nightly loop

Keep the loop running with no user input:

1. Grade the previous night.
2. Save the next slate.
3. Commit and push this branch.
4. Set the next-day timer.

Do not stop or replace the existing morning timer unless the user asks.

## 2. Keep testing

The user will check back later. Continue testing in the meantime. Do not pause for approval.

## 3. Data collection

Collection is not limited to PrizePicks. Save lines from every reachable platform: Pinnacle, FanDuel, Bovada, DraftKings game totals via ESPN, and any other book that becomes reachable.

Command: `python3 scripts/fetch_books.py --asof YYYY-MM-DD`

The morning scan already calls this after the PrizePicks board. Also save a second snapshot before tip so line-move tests have an open and a later number. Files land in `data/books/`.

Still missing as of 2026-12-23: DraftKings player props, BetOnline, Circa odds, and The Odds API without a key.

## 4. Active test cards for 2026-12-23

Grade these separately from the mismatch shortlist:

- Points unders: `data/minutes/scans/points_unders_2026-12-23.csv`
- Points-plus-rebounds unders: `data/minutes/scans/pts_rebs_unders_2026-12-23.csv`

`scripts/grade_minutes_ledger.py` fills HIT/MISS on those cards when it grades the minutes ledger.

## 5. Review only — do not card yet

Documented candidates:

- Team unders for Denver, Toronto, and Dallas.
- Mismatch overs limited to free throws, assists, and PRA.
- Drop fantasy-score unders from the under card.

Feasible tests from the sportsbook research, also review only until run:

- Minutes-miss check: did prop misses come from bad minutes projections?
- PrizePicks line-move check: did the saved line move toward the paper side?

See `data/scans/README_2026-12-23.md`.

## 6. Goal

Find a repeatable strategy that holds up across platforms. Keep proposing new tests from the graded data. Do not treat one good night as a system.

## 6a. Documented strategies

Keep testing the minutes-under card. Do not paper-test a published rule on a live card until it has passed the recent-season screen in `data/research/README.md`. Do not change a locked rule after seeing results.

The only rule that passed is Davis and Krieger preseason underdogs. That window is closed until the next preseason. Do not card the rules that failed the screen.

```bash
python3 scripts/research_documented_strategies.py --card --asof YYYY-MM-DD
```

The card command writes an empty card while no screened rule is live.

## 7. Coherence

Before changing a card, ledger, or timer, read this file and the latest scan notes. If the other agent already saved tonight's slate, do not save a second conflicting card. Grade what is already on this branch.
