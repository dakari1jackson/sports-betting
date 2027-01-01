#!/usr/bin/env python3
"""Minutes / usage prop scan — SEPARATE from the mismatch study.

Hypothesis: projected minutes × recent per-minute rate vs the PrizePicks line
is a cleaner edge than defense-rank mismatch alone.

Does NOT write to data/ledger/picks.csv. Uses data/minutes/ instead.

Usage:
  python3 scripts/minutes_scan.py --asof 2026-12-15
  python3 scripts/minutes_scan.py --asof 2026-12-16 --log-candidates
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime
from pathlib import Path
from statistics import median
from zoneinfo import ZoneInfo

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nba_mismatch.categories import load_config
from nba_mismatch.data_sources.espn_schedule import fetch_slate
from nba_mismatch.data_sources.prizepicks import (
    fetch_board,
    filter_board_for_date,
    normalize_board,
    prefer_standard_lines,
    save_board,
)
from nba_mismatch.team_map import BR_NAME_TO_ABBR
from nba_minutes.espn_gamelog import (
    CATEGORY_FROM_GAME,
    norm_name,
    rate_per_min,
    recent_games,
)
from nba_minutes.injuries import fetch_injuries
from nba_minutes import ledger as mu_ledger

ET = ZoneInfo("America/New_York")

# Volume categories where minutes × rate is meaningful.
FOCUS = {
    "Points",
    "Rebounds",
    "Assists",
    "Pts+Rebs",
    "Pts+Asts",
    "Rebs+Asts",
    "Pts+Rebs+Asts",
    "Fantasy Score",
    "FG Attempted",
    "FG Made",
    "Minutes Played",
}

# Minimum absolute edge (projected - line) to flag a research play.
EDGE_MIN = 1.5
# Require recent clears of the line in lookback games.
MIN_HITS = 6
LOOKBACK = 10


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Minutes/usage prop scan")
    p.add_argument("--asof", help="YYYY-MM-DD America/New_York")
    p.add_argument("--log-candidates", action="store_true")
    p.add_argument("--edge-min", type=float, default=EDGE_MIN)
    p.add_argument("--min-hits", type=int, default=MIN_HITS)
    return p.parse_args()


def team_display_to_abbr() -> dict[str, str]:
    return {v: k for k, v in {}} | {name: abbr for name, abbr in BR_NAME_TO_ABBR.items()}


def avg_rate(games: tuple[dict, ...], category: str) -> float | None:
    rates = []
    for g in games:
        if g["MIN"] < 8:
            continue
        r = rate_per_min(g, category)
        if r is not None and r == r:
            rates.append(r)
    if not rates:
        return None
    return sum(rates) / len(rates)


def base_minutes(games: tuple[dict, ...]) -> float:
    mins = [g["MIN"] for g in games[:5] if g["MIN"] > 0]
    if not mins:
        mins = [g["MIN"] for g in games if g["MIN"] > 0]
    return float(median(mins)) if mins else 0.0


def hits_vs_line(games: tuple[dict, ...], category: str, line: float, side: str) -> tuple[int, int]:
    fn = CATEGORY_FROM_GAME.get(category)
    if fn is None:
        return 0, 0
    vals = [float(fn(g)) for g in games]
    if side == "OVER":
        h = sum(1 for v in vals if v > line)
    else:
        h = sum(1 for v in vals if v < line)
    return h, len(vals)


def main() -> int:
    args = parse_args()
    asof = date.fromisoformat(args.asof) if args.asof else datetime.now(tz=ET).date()
    _, categories = load_config()
    print(f"asof={asof.isoformat()} (America/New_York)  track=minutes/usage")

    slate = fetch_slate(asof)
    if slate.empty:
        print("No games on slate.")
        return 0
    print("slate:")
    for r in slate.itertuples():
        print(f"  {r.away} @ {r.home}  {r.tip_et}")

    board = prefer_standard_lines(fetch_board(standard_only=True))
    board_path = ROOT / "data" / "minutes" / f"board_{asof.isoformat()}.csv"
    save_board(board, board_path)
    board = filter_board_for_date(board, asof)
    board = normalize_board(board, categories)
    board = board[board["category_resolved"].isin(FOCUS)].copy()
    print(f"prizepicks focus rows={len(board)} players={board['player'].nunique()}")

    injuries = fetch_injuries()
    abbr_of = team_display_to_abbr()
    # Out players by team abbr
    out_by_team: dict[str, list[str]] = {}
    recent_min_norm: dict[str, float] = {}
    for nname, meta in injuries.items():
        if meta["status"] != "Out":
            continue
        abbr = abbr_of.get(meta["team"])
        if not abbr:
            continue
        out_by_team.setdefault(abbr, []).append(meta["player"])
        try:
            games = recent_games(meta["player"], LOOKBACK)
            recent_min_norm[nname] = base_minutes(games) if games else 0.0
        except Exception:
            recent_min_norm[nname] = 0.0

    # Players on board grouped by team for bump allocation
    board_players_by_team: dict[str, list[str]] = {}
    for _, row in board.iterrows():
        # PrizePicks board may not always have team; join via slate names only when present
        pass

    # Build opponent map from slate
    opp = {}
    team_tip = {}
    for r in slate.itertuples():
        opp[r.home] = r.away
        opp[r.away] = r.home
        team_tip[r.home] = r.tip_et
        team_tip[r.away] = r.tip_et

    # Attach team from Basketball-Reference-less board: use ESPN scoreboard competitors
    # PrizePicks board from partner API often includes team_name / team fields — check columns
    rows = []
    cache_games: dict[str, tuple] = {}
    for _, brow in board.iterrows():
        player = str(brow["player"])
        category = str(brow["category_resolved"])
        line = float(brow["line"])
        if category not in FOCUS:
            continue
        inj = injuries.get(norm_name(player))
        if inj and inj["status"] == "Out":
            continue

        try:
            if player not in cache_games:
                cache_games[player] = recent_games(player, LOOKBACK)
            games = cache_games[player]
        except Exception as exc:  # noqa: BLE001
            print(f"skip {player}: {exc}")
            continue
        if not games:
            continue

        base = base_minutes(games)
        rate = avg_rate(games, category)
        # Skip deep-bench noise: need a real minutes role to project from.
        if rate is None or base < 18:
            continue

        team = str(brow.get("team") or "")
        if team in abbr_of:
            team = abbr_of[team]
        opponent = str(brow.get("opponent_hint") or opp.get(team, "") or "")
        bump = 0.0
        if team and team in out_by_team:
            pool = min(
                sum(recent_min_norm.get(norm_name(p), 0.0) for p in out_by_team[team]),
                36.0,
            )
            # Coarse rotation bump: more minutes for already-heavy players when teammates sit.
            if base >= 28:
                bump = pool * 0.25
            elif base >= 22:
                bump = pool * 0.15
            elif base >= 15:
                bump = pool * 0.08
            bump = round(min(bump, 6.0), 1)  # never invent more than +6 min

        # Soft cap: don't project beyond ~38 unless they already play that much.
        hard_cap = 40.0 if base >= 36 else 38.0
        proj_min = min(base + bump, hard_cap)
        if category == "Minutes Played":
            proj = proj_min
        else:
            proj = rate * proj_min
        edge = proj - line
        over_hits, n = hits_vs_line(games, category, line, "OVER")
        under_hits, _ = hits_vs_line(games, category, line, "UNDER")

        if abs(edge) < args.edge_min:
            continue
        if edge > 0:
            side = "OVER"
            hits = over_hits
        else:
            side = "UNDER"
            hits = under_hits
        if hits < args.min_hits:
            continue

        rows.append(
            {
                "asof": asof.isoformat(),
                "player": player,
                "team": team or "",
                "opponent": opponent,
                "category": category,
                "side": side,
                "line": line,
                "proj_minutes": round(proj_min, 1),
                "base_minutes": round(base, 1),
                "minutes_bump": bump,
                "rate_per_min": round(rate, 4),
                "proj_stat": round(proj, 2),
                "edge": round(edge, 2),
                "l10_hits": f"{hits}/{n}",
                "injury": (inj or {}).get("status", ""),
                "reason": "minutes_x_rate_vs_line",
                "notes": (inj or {}).get("comment", ""),
            }
        )

    out = pd.DataFrame(rows)
    if not out.empty:
        out = out.sort_values(["edge"], key=lambda s: s.abs(), ascending=False)
    out_dir = ROOT / "data" / "minutes" / "scans"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"minutes_scan_{asof.isoformat()}.csv"
    out.to_csv(out_path, index=False)
    print(f"wrote {out_path} candidates={len(out)}")
    if out.empty:
        print("No minutes/usage candidates cleared edge + form gates.")
    else:
        show = [
            c
            for c in [
                "player",
                "team",
                "category",
                "side",
                "line",
                "proj_stat",
                "edge",
                "proj_minutes",
                "minutes_bump",
                "l10_hits",
                "injury",
            ]
            if c in out.columns
        ]
        print(out[show].to_string(index=False))

    if args.log_candidates and not out.empty:
        path = mu_ledger.default_path(ROOT)
        book = mu_ledger.load(path)
        book = mu_ledger.append_rows(book, out.to_dict(orient="records"))
        mu_ledger.save(book, path)
        print(f"minutes ledger updated: {path} rows={len(book)}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
