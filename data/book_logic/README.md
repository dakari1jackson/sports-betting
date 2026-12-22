# Book-logic track

Separate from the mismatch ledger and the minutes ledger.

Source idea, in our words: player props are a weaker market than main sides and totals. A prop is more interesting when news arrives and the prop line does not move. A line that moves with the news has already absorbed it. Paper results are not the same as money results. Judge a rule on a logged record, and say who is wrong on the other side of the line: either we have information the line does not include, or we are using public information better.

This track does not copy the book. It tests one frozen hypothesis.

## Hypothesis

After a baseline snapshot, a prop is stale only when:

1. A teammate changes to Out after the baseline.
2. The remaining player is not Out.
3. That player's volume line is unchanged from the baseline.
4. The paper side is OVER on one line only: Pts+Rebs+Asts if posted, otherwise Points.

Known injuries already on the baseline are treated as priced in. Day-To-Day is logged and not carded.

## Commands

```bash
python3 scripts/book_logic_scan.py --asof 2026-12-22 --save-baseline
python3 scripts/book_logic_scan.py --asof 2026-12-22 --card
python3 scripts/grade_book_logic.py --asof 2026-12-22
```
