#!/usr/bin/env python3
"""Grade the book-logic paper card from ESPN finals."""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nba_mismatch.data_sources.espn_boxscore import actual_for, fetch_final_player_lines
from nba_mismatch.ledger import grade_row


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--asof", required=True)
    args = p.parse_args()
    asof = date.fromisoformat(args.asof)
    path = ROOT / "data" / "book_logic" / f"card_{asof.isoformat()}.csv"
    if not path.exists():
        print(f"no card at {path}")
        return 0
    card = pd.read_csv(path)
    if card.empty:
        print("card empty")
        return 0
    lines = fetch_final_player_lines(asof)
    results = []
    actuals = []
    for row in card.itertuples(index=False):
        actual = actual_for(lines, row.player, row.category)
        actuals.append(actual)
        if actual is None:
            results.append("VOID")
        else:
            results.append(grade_row(row.side, row.line, actual))
    card["actual"] = actuals
    card["result"] = results
    card.to_csv(path, index=False)
    decided = card[card["result"].isin(["HIT", "MISS"])]
    print(card.to_string(index=False))
    print(
        f"HIT={(decided['result']=='HIT').sum()} MISS={(decided['result']=='MISS').sum()} "
        f"of {len(decided)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
