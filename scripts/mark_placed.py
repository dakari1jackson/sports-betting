#!/usr/bin/env python3
"""Mark ledger rows as placed (small play-money bets) and optional stake.

Usage:
  python scripts/mark_placed.py --pick-id 20261211-001 --stake 1
  python scripts/mark_placed.py --pick-id 20261211-001 --pick-id 20261211-002 --stake 1
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nba_mismatch.ledger import default_ledger_path, load_ledger, save_ledger


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--pick-id", action="append", required=True)
    p.add_argument("--stake", type=float, default=1.0)
    p.add_argument("--ledger")
    args = p.parse_args()

    path = Path(args.ledger) if args.ledger else default_ledger_path(ROOT)
    ledger = load_ledger(path)
    ids = set(args.pick_id)
    mask = ledger["pick_id"].isin(ids)
    if mask.sum() == 0:
        print("No matching pick_ids")
        return 1
    ledger.loc[mask, "placed"] = True
    ledger.loc[mask, "stake"] = args.stake
    save_ledger(ledger, path)
    print(ledger.loc[mask, ["pick_id", "player", "category", "side", "line", "stake", "placed"]])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
