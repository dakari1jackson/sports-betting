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

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nba_mismatch.categories import load_config
from nba_mismatch.data_sources.basketball_reference import (
    fetch_player_per_game,
    fetch_team_opponent_per_game,
)
from nba_mismatch.data_sources.espn_schedule import (
    annotate_injuries,
    fetch_injuries,
    fetch_slate,
)
from nba_mismatch.data_sources.prizepicks import (
    fetch_board,
    filter_board_for_date,
    load_board_file,
    normalize_board,
    prefer_standard_lines,
    save_board,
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
    try:
        before = len(signals)
        signals = annotate_injuries(signals, fetch_injuries())
        print(f"injury filter: dropped {before - len(signals)} candidates for players listed Out")
    except Exception as exc:  # noqa: BLE001
        print(f"injury feed unavailable ({exc}); candidates are NOT injury-filtered")

    board = None
    if args.board:
        board = prefer_standard_lines(load_board_file(Path(args.board)))
        print(f"loaded board file rows={len(board)}")
    else:
        try:
            board = fetch_board(standard_only=True)
            board_path = ROOT / "data" / "prizepicks" / f"board_{asof.isoformat()}.csv"
            save_board(board, board_path)
            print(f"fetched PrizePicks board rows={len(board)} cached={board_path}")
        except RuntimeError as exc:
            print(f"PrizePicks live board unavailable: {exc}")
            print("Scan will still emit mismatches without lines.")
        try:
            sys.path.insert(0, str(ROOT / "scripts"))
            from fetch_books import snapshot as snapshot_books

            snapshot_books(asof.isoformat())
        except Exception as exc:  # noqa: BLE001
            print(f"other-book snapshot unavailable: {exc}")

    if board is not None:
        board = filter_board_for_date(board, asof)
        board = normalize_board(board, categories)
        matched = int(board["category_resolved"].notna().sum())
        print(
            f"board rows={len(board)} mapped={matched} "
            f"players={board['player'].nunique() if not board.empty else 0}"
        )
        signals = attach_prizepicks_lines(signals, board)

    out_dir = ROOT / "data" / "scans"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"scan_{asof.isoformat()}.csv"
    signals.to_csv(out_path, index=False)
    lined = signals[signals["line"].notna()] if "line" in signals.columns else signals.iloc[0:0]
    lined_n = len(lined)
    lined_path = out_dir / f"scan_{asof.isoformat()}_lined.csv"
    lined.to_csv(lined_path, index=False)
    print(f"wrote {out_path} rows={len(signals)} with_lines={lined_n} ({lined_path.name})")

    if not signals.empty:
        show = signals.copy()
        if lined_n:
            # Surface bettable rows first when lines are available.
            show = pd.concat(
                [show[show["line"].notna()], show[show["line"].isna()]],
                ignore_index=True,
            )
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
                "injury",
                "reason",
            ]
            if c in show.columns
        ]
        print(show[show_cols].to_string(index=False))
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
