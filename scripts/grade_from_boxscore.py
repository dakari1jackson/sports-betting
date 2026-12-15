#!/usr/bin/env python3
"""Auto-grade OPEN ledger picks from final ESPN box scores.

Usage:
  python3 scripts/grade_from_boxscore.py --asof 2026-12-11
  python3 scripts/grade_from_boxscore.py          # every asof with OPEN picks
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nba_mismatch.data_sources.espn_boxscore import actual_for, fetch_final_player_lines
from nba_mismatch.ledger import default_ledger_path, grade_row, load_ledger, save_ledger, summarize


def main() -> int:
    p = argparse.ArgumentParser(description="Grade ledger picks from box scores")
    p.add_argument("--asof", help="Only grade picks from this slate date (YYYY-MM-DD)")
    p.add_argument("--ledger", help="Override ledger path")
    args = p.parse_args()

    path = Path(args.ledger) if args.ledger else default_ledger_path(ROOT)
    ledger = load_ledger(path)
    if ledger.empty:
        print("ledger empty")
        return 0

    ledger["actual"] = pd.to_numeric(ledger["actual"], errors="coerce")
    ledger["result"] = ledger["result"].astype("object")
    ledger["notes"] = ledger["notes"].astype("object")
    todo = ledger["actual"].isna()
    if args.asof:
        todo &= ledger["asof"].astype(str) == args.asof

    for asof_str in sorted(ledger.loc[todo, "asof"].astype(str).unique()):
        lines = fetch_final_player_lines(date.fromisoformat(asof_str))
        if lines.empty:
            print(f"{asof_str}: no FINAL games yet, skipping")
            continue
        mask = todo & (ledger["asof"].astype(str) == asof_str)
        for idx in ledger[mask].index:
            row = ledger.loc[idx]
            actual = actual_for(lines, row["player"], row["category"])
            if actual is None:
                ledger.at[idx, "notes"] = "DNP or no box score"
                continue
            ledger.at[idx, "actual"] = actual
            ledger.at[idx, "result"] = grade_row(row["side"], row["line"], actual)

    save_ledger(ledger, path)
    graded = ledger[ledger["result"].isin(["HIT", "MISS", "PUSH"])]
    print(f"graded={len(graded)} open={(ledger['result'] == 'OPEN').sum()}")
    if not graded.empty:
        print(
            graded[["pick_id", "player", "category", "side", "line", "actual", "result"]].to_string(
                index=False
            )
        )
        print()
        print(summarize(ledger).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
