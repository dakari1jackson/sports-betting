# Documented NBA betting rules

Paper tests only. A published rule is not added to a live card until it has been screened on recent seasons.

Minutes-under testing stays on its own card. This folder does not write the minutes ledger or the mismatch ledger.

Lines are the stored close from ESPN. Break-even at -110 is 52.38%. A screen pass needs at least 40 decided bets, a hit rate above 52.38%, and positive units on 2024-25, 2025-26, and 2026-27 through Dec 26.

## Screen

Command: `python3 scripts/screen_documented_strategies.py`

Sample cleaning: NBA games only. Drop postponed 0-0 games, All-Star games, exhibitions, and the NBA Cup final.

### Passed

Davis and Krieger (2017), *Applied Economics*. Bet every NBA preseason underdog. Pick'em games omitted.

- 2024-25: 41/69, +9.27 units
- 2025-26: 36/65, +3.73 units
- 2026-27: 38/63, +9.55 units
- Combined: 115/197, 58.4%, +22.55 units

The window is closed until the next preseason. No live card tonight.

The paper also said the bias is larger when the underdog gets 5 or more points. That subset was 51/90, +7.36 units combined, and 14/28 in the 2026-27 preseason. It is not a separate live rule. The 2026-27 preseason did not clear break-even.

### Failed the recent screen

- Levitt (2004) home underdogs: 607/1202, 50.5%, -43.18 units
- Paul and Weinbach (2005) home underdogs of 10 or more: 100/208, 48.1%, -17.09 units
- Paul and Weinbach (2005) underdogs of 10 or more: 330/678, 48.7%, -48.00 units
- Paul and Weinbach (2005) fade a 4-game winning streak: 260/492, 52.8%, +4.36 units. The combined rate clears 52.38% by a thin margin, and 2024-25 lost, 98/203. Not added.
- Ashman, Bowman, and Lambrinos (2010) fade the home back-to-back: 174/335, 51.9%, -2.82 units. 2024-25 won. The next two seasons lost.
- Byrnes and Farinella momentum: 483/989, 48.8%, -66.91 units
- Girdner, Davis, Fodor, and Kirch (2013) week-1 unders: 73/157, 46.5%, -17.64 units
- Krieger, Pace, Clarke, and Girdner locked playoff seed, closing line: 13/33, 39.4%, -8.18 units. Under 40 decided bets, and the hit rate lost.

Baryla, Borghesi, Dare, and Dennis (2007) was not scored. The abstract does not state the side or the early-season window, and the full text was not available.

## Nightly card

No screened rule is live on Dec 27. The earlier Dec 27 card of unscreened rules was withdrawn before tip.

```bash
python3 scripts/research_documented_strategies.py --card --asof YYYY-MM-DD
```

That command writes an empty card until a rule has passed the screen and its window is open.
