#!/usr/bin/env python3
"""Fetch live PrizePicks NBA board with no manual upload.

Usage:
  python3 scripts/fetch_prizepicks.py
  python3 scripts/fetch_prizepicks.py --out data/prizepicks/board_latest.csv
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nba_mismatch.data_sources.prizepicks import fetch_board, save_board

ET = ZoneInfo("America/New_York")


def main() -> int:
    p = argparse.ArgumentParser(description="Fetch live PrizePicks NBA board")
    p.add_argument(
        "--out",
        help="Output CSV path (default: data/prizepicks/board_YYYY-MM-DD.csv)",
    )
    p.add_argument(
        "--include-alt-odds",
        action="store_true",
        help="Keep goblin/demon lines instead of standard-only",
    )
    args = p.parse_args()

    board = fetch_board(standard_only=not args.include_alt_odds)
    asof = datetime.now(tz=ET).date().isoformat()
    out = Path(args.out) if args.out else ROOT / "data" / "prizepicks" / f"board_{asof}.csv"
    save_board(board, out)
    print(f"fetched rows={len(board)} -> {out}")
    print(board.groupby("category").size().sort_values(ascending=False).head(20).to_string())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
