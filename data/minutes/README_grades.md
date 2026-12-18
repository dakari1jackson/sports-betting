# Minutes / usage grades

Separate from the mismatch ledger. Graded 2026-12-18 ET.

Accented names were matching as VOID (`Jokić` vs ESPN `Jokic`, `Diabaté` vs `Diabate`). `actual_for` now strips accents before the box-score join, and these dates were regraded.

## 2026-12-15

Full log: 4 HIT / 12 MISS of 16. Overs 3/14. Unders 1/2.

Coarse play card: 0/2.
- Braun PRA O18.5 → 17, MISS
- Avdija Rebounds O7.5 → 3, MISS

## 2026-12-16

Full log: 75 HIT / 49 MISS of 124 decided, 1 push, 18 VOID (no box score: Pritchard, Isaiah Joe, Curry, Paul George, Hartenstein, Melton).
Overs 66/112. Unders 9/12.

Coarse play card: 4/7 decided, 2 VOID (Pritchard, Curry).
- HIT: Zion PRA 35 vs 29.5, Shamet PRA 21 vs 13.5, Achiuwa Points 12 vs 7.5, Dybantsa PRA 28 vs 25.5
- MISS: LaVine PRA 19 vs 20.5, Diabaté PRA 20 vs 21.5, DJJ PRA 11 vs 13.5

## 2026-12-18

336 candidates logged OPEN. Coarse card (`minutes_plays_2026-12-18.csv`): L10 ≥ 7 and |edge| ≥ 4, 88 rows, 13 tagged Day-To-Day. Largest projected edges are Isaiah Joe and Bones Hyland, both Day-To-Day — log them, do not treat the bump as confirmed minutes.

Grade with `python3 scripts/grade_minutes_ledger.py --asof 2026-12-18`.
