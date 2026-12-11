#!/usr/bin/env python3
"""Run the NBA mismatch morning scan.

Usage:
  python scripts/morning_scan.py
  python scripts/morning_scan.py --asof 2026-12-11
  python scripts/morning_scan.py --board data/prizepicks/today.csv --log-candidates
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nba_mismatch.categories import load_config
from nba_mismatch.data_sources.basketball_reference import (
    fetch_player_per_game,
    fetch_team_opponent_per_game,
)
from nba_mismatch.data_sources.espn_schedule import fetch_slate
from nba_mismatch.data_sources.prizepicks import (
    load_board_file,
    normalize_board,
    try_fetch_board,
)
from nba_mismatch.ledger import append_signals, default_ledger_path, load_ledger, save_ledger
from nba_mismatch.mismatch import attach_prizepicks_lines, generate_signals

ET = ZoneInfo("America/New_York")


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="NBA mismatch morning scan")
    p.add_argument("--asof", help="Slate date YYYY-MM-DD in America/New_York")
    p.add_argument("--board", help="PrizePicks CSV/JSON export path")
    p.add_argument("--season", type=int, help="Season end year, e.g. 2027 for 2026-27")
    p.add_argument(
        "--log-candidates",
        action="store_true",
        help="Append all scan candidates into data/ledger/picks.csv",
    )
    p.add_argument(
        "--log-lined-only",
        action="store_true",
        help="When logging, only keep rows that matched a PrizePicks line",
    )
    p.add_argument("--top-n", type=int, help="Override top/bottom player N")
    p.add_argument("--soft-n", type=int, help="Override soft/tough team N")
    p.add_argument("--min-games", type=int, help="Override min games filter")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    asof = (
        date.fromisoformat(args.asof)
        if args.asof
        else datetime.now(tz=ET).date()
    )
    defaults, categories = load_config()
    if args.top_n:
        defaults = defaults.__class__(
            **{
                **defaults.__dict__,
                "top_n_players": args.top_n,
                "bottom_n_players": args.top_n,
            }
        )
    if args.soft_n:
        defaults = defaults.__class__(
            **{
                **defaults.__dict__,
                "soft_n_teams": args.soft_n,
                "tough_n_teams": args.soft_n,
            }
        )
    if args.min_games:
        defaults = defaults.__class__(**{**defaults.__dict__, "min_games": args.min_games})

    cache_dir = ROOT / "data" / "cache"
    print(f"asof={asof.isoformat()} (America/New_York)")
    print(f"categories={len(categories)}  top_n={defaults.top_n_players}  soft_n={defaults.soft_n_teams}")

    players = fetch_player_per_game(args.season, cache_dir=cache_dir, asof=asof)
    teams = fetch_team_opponent_per_game(args.season, cache_dir=cache_dir, asof=asof)
    slate = fetch_slate(asof)
    print(f"players={len(players)}  teams={len(teams)}  games_on_slate={len(slate)}")
    if slate.empty:
        print("No games on slate — nothing to scan.")
        return 0

    signals = generate_signals(players, teams, slate, categories, defaults, asof=asof)

    board = None
    if args.board:
        board = normalize_board(load_board_file(Path(args.board)), categories)
        print(f"loaded board file rows={len(board)}")
    else:
        board = try_fetch_board()
        if board is not None:
            board = normalize_board(board, categories)
            print(f"fetched PrizePicks board rows={len(board)}")
        else:
            print(
                "PrizePicks live board unavailable (often Cloudflare-blocked). "
                "Scan will still emit mismatches; pass --board path/to/export.csv to attach lines."
            )

    if board is not None:
        signals = attach_prizepicks_lines(signals, board)

    out_dir = ROOT / "data" / "scans"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"scan_{asof.isoformat()}.csv"
    signals.to_csv(out_path, index=False)
    print(f"wrote {out_path} rows={len(signals)}")

    if not signals.empty:
        show_cols = [
            c
            for c in [
                "category",
                "side",
                "player",
                "team",
                "opponent",
                "player_rank",
                "opp_soft_rank",
                "line",
                "strength",
                "reason",
            ]
            if c in signals.columns
        ]
        print(signals[show_cols].to_string(index=False))
    else:
        print("No mismatches for current slate/filters.")

    if args.log_candidates or args.log_lined_only:
        ledger_path = default_ledger_path(ROOT)
        ledger = load_ledger(ledger_path)
        ledger = append_signals(
            ledger,
            signals,
            placed=False,
            only_with_lines=bool(args.log_lined_only),
        )
        save_ledger(ledger, ledger_path)
        print(f"ledger updated: {ledger_path} total_rows={len(ledger)}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
