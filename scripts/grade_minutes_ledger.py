#!/usr/bin/env python3
"""Grade the minutes/usage ledger from ESPN finals (separate from mismatch)."""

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
from nba_minutes import ledger as mu_ledger



def grade_category_under_cards(book: pd.DataFrame, asof: date) -> None:
    """Fill HIT/MISS on the separate points and pts+rebs under cards, if saved."""
    day = book[book["asof"].astype(str) == asof.isoformat()]
    for stem in ("points_unders", "pts_rebs_unders"):
        path = ROOT / "data" / "minutes" / "scans" / f"{stem}_{asof.isoformat()}.csv"
        if not path.exists():
            continue
        card = pd.read_csv(path)
        if card.empty:
            continue
        card["result"] = card.get("result", pd.Series(dtype=object)).astype(object)
        if "actual" not in card.columns:
            card["actual"] = pd.NA
        for idx, row in card.iterrows():
            hit = day[
                (day["player"] == row["player"])
                & (day["category"] == row["category"])
                & (day["side"] == row["side"])
            ]
            if hit.empty:
                card.at[idx, "result"] = "VOID"
                continue
            card.at[idx, "actual"] = hit.iloc[0]["actual"]
            card.at[idx, "result"] = hit.iloc[0]["result"]
        card.to_csv(path, index=False)
        decided = card[card["result"].isin(["HIT", "MISS"])]
        print(
            f"{stem} {asof}: HIT={(decided['result']=='HIT').sum()} "
            f"MISS={(decided['result']=='MISS').sum()} of {len(decided)}"
        )


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--asof", required=True)
    args = p.parse_args()
    asof = date.fromisoformat(args.asof)
    path = mu_ledger.default_path(ROOT)
    book = mu_ledger.load(path)
    if book.empty:
        print("minutes ledger empty")
        return 0

    lines = fetch_final_player_lines(asof)
    if lines.empty:
        print(f"{asof}: no FINAL games yet")
        return 0

    book["result"] = book["result"].astype(object)
    book["notes"] = book["notes"].astype(object)
    mask = book["asof"].astype(str) == asof.isoformat()
    for idx in book[mask].index:
        row = book.loc[idx]
        actual = actual_for(lines, row["player"], row["category"])
        if actual is None:
            book.at[idx, "result"] = "VOID"
            book.at[idx, "notes"] = "DNP or no box score"
            continue
        book.at[idx, "actual"] = actual
        book.at[idx, "result"] = grade_row(row["side"], row["line"], actual)

    mu_ledger.save(book, path)
    grade_category_under_cards(book, asof)
    g = book[mask]
    print(g[["pick_id", "player", "category", "side", "line", "proj_stat", "actual", "result"]].to_string(index=False))
    decided = g[g["result"].isin(["HIT", "MISS"])]
    print(
        f"HIT={(decided['result']=='HIT').sum()} MISS={(decided['result']=='MISS').sum()} "
        f"of {len(decided)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
