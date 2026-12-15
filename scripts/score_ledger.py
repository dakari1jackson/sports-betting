#!/usr/bin/env python3
"""Score ledger picks and print hit-rate by category/side.

Usage:
  python scripts/score_ledger.py
  python scripts/score_ledger.py --results data/ledger/results_2026-12-11.csv
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nba_mismatch.ledger import (
    apply_results,
    default_ledger_path,
    load_ledger,
    save_ledger,
    summarize,
)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Score NBA mismatch ledger")
    p.add_argument("--results", help="CSV with pick_id,actual OR asof,player,category,side,actual")
    p.add_argument("--ledger", help="Override ledger path")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    ledger_path = Path(args.ledger) if args.ledger else default_ledger_path(ROOT)
    ledger = load_ledger(ledger_path)
    if ledger.empty:
        print(f"ledger empty: {ledger_path}")
        return 0

    if args.results:
        results = pd.read_csv(args.results)
        ledger = apply_results(ledger, results)
        save_ledger(ledger, ledger_path)
        print(f"applied results from {args.results}")

    summary = summarize(ledger)
    open_n = int((ledger["result"] == "OPEN").sum())
    print(f"ledger={ledger_path} rows={len(ledger)} open={open_n}")
    if summary.empty:
        print("No graded picks yet.")
    else:
        print(summary.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
