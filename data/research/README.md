# Documented NBA betting rules

Paper tests only. These rules come from published studies. They are not retuned after the result is known.

Minutes-under testing stays on its own card. This folder does not write the minutes ledger or the mismatch ledger.

Lines are DraftKings spreads and totals from ESPN. The season backtest uses the line ESPN still stores after the game. The nightly card uses the line available when the card is saved. Break-even at -110 is 52.38%.

## Locked rules

1. Levitt (2004), *The Economic Journal*. Bet the home underdog against the spread. Levitt reported NBA home underdogs covered 53.0% in 2002.
2. Paul and Weinbach (2005), *Journal of Sports Economics*. Bet a home underdog getting 10 or more points. They reported 60.2% on 166 games from 1995-96 through 2001-02. Kochman and Goodwin (2012) found the same home-dog rule won 62.5% in 2002-03 through 2006-07, on only 40 games, and said the edge had shrunk.
3. Ashman, Bowman, and Lambrinos (2010), *Journal of Sports Economics*. When the home team is playing the second night of a back-to-back and the visitor has 1 or 2 days of rest, bet the visitor against the spread. Home teams covered 45.45% in that spot. The paper said profitability evidence was weak.
4. Paul and Weinbach (2005). Bet against a team that has won 4 or more straight games. They tested winning streaks of 2 or more and 4 or more, and reported that betting against winning streaks was profitable. If both teams are on a 4-game winning streak, no bet. Paul, Weinbach, and Humphreys (2011) later found that betting against the hot hand did not win more than an efficient market implies.
5. Girdner, Davis, Fodor, and Kirch (2013), *Journal of Prediction Markets*. Bet the under on every game in week 1, defined as the first seven days of the season. They reported 58.2% unders in 2009-2012. Baryla, Borghesi, Dare, and Dennis (2007) had already reported a 56.72% early-season totals strategy. Week 1 of 2026-27 was Oct 20-26, so this rule has no live card until next October.

## Backtest through 2026-12-26

DraftKings lines via ESPN. 466 completed games. No missing spreads or totals.

- Week-1 unders: 30/52, +5.27 units. Window closed.
- Big home underdogs: 15/25, +3.64 units. Small sample.
- Fade a 4-game winning streak: 44/76, +8.00 units.
- Home underdogs: 94/197, -17.55 units.
- Fade the home back-to-back: 20/46, -7.82 units.

None of these is a proven system. Three cleared the -110 break-even on this partial season. Two lost. The samples are one season, and several published edges failed in later papers.

## Nightly card

`card_YYYY-MM-DD.csv` is saved before tip. Grade it after finals with:

```bash
python3 scripts/research_documented_strategies.py --grade --asof YYYY-MM-DD
python3 scripts/research_documented_strategies.py --card --asof YYYY-MM-DD
```

Dec 27 morning card, before tip:
- Sacramento +2.5 vs Utah
- Golden State +1.5 vs Minnesota
- Clippers +8.5 vs Philadelphia
- Atlanta +5.5 vs San Antonio, fading a San Antonio winning streak
- Philadelphia -8.5 at the Clippers, fading a Clippers back-to-back

The Clippers game is on both the home-underdog card and the back-to-back fade. Those are opposite sides. They stay separate tests.
