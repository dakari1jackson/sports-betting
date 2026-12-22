#!/usr/bin/env python3
"""Paper scan for stale PrizePicks lines after a teammate is ruled Out.

Separate from mismatch and minutes. Does not write those ledgers.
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

from nba_mismatch.data_sources.prizepicks import (
    fetch_board,
    filter_board_for_date,
    prefer_standard_lines,
)
from nba_minutes.espn_gamelog import norm_name
from nba_minutes.injuries import fetch_injuries

ET = ZoneInfo("America/New_York")
VOLUME = ("Pts+Rebs+Asts", "Points")
TEAM_ALIASES = {
    "GS": "GSW",
    "GSW": "GSW",
    "WSH": "WAS",
    "WAS": "WAS",
    "NY": "NYK",
    "NYK": "NYK",
    "SA": "SAS",
    "SAS": "SAS",
    "NO": "NOP",
    "NOP": "NOP",
    "UTAH": "UTA",
    "UTA": "UTA",
}
TEAM_FROM_ESPN = {
    "Atlanta Hawks": "ATL",
    "Boston Celtics": "BOS",
    "Brooklyn Nets": "BKN",
    "Charlotte Hornets": "CHA",
    "Chicago Bulls": "CHI",
    "Cleveland Cavaliers": "CLE",
    "Dallas Mavericks": "DAL",
    "Denver Nuggets": "DEN",
    "Detroit Pistons": "DET",
    "Golden State Warriors": "GSW",
    "Houston Rockets": "HOU",
    "Indiana Pacers": "IND",
    "LA Clippers": "LAC",
    "Los Angeles Clippers": "LAC",
    "Los Angeles Lakers": "LAL",
    "Memphis Grizzlies": "MEM",
    "Miami Heat": "MIA",
    "Milwaukee Bucks": "MIL",
    "Minnesota Timberwolves": "MIN",
    "New Orleans Pelicans": "NOP",
    "New York Knicks": "NYK",
    "Oklahoma City Thunder": "OKC",
    "Orlando Magic": "ORL",
    "Philadelphia 76ers": "PHI",
    "Phoenix Suns": "PHX",
    "Portland Trail Blazers": "POR",
    "Sacramento Kings": "SAC",
    "San Antonio Spurs": "SAS",
    "Toronto Raptors": "TOR",
    "Utah Jazz": "UTA",
    "Washington Wizards": "WAS",
}


def team_key(value: str) -> str:
    raw = str(value or "").strip()
    return TEAM_ALIASES.get(raw, raw)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("--asof", required=True)
    p.add_argument("--save-baseline", action="store_true")
    p.add_argument("--card", action="store_true")
    return p.parse_args()


def slate_board(asof: date) -> pd.DataFrame:
    board = prefer_standard_lines(fetch_board(standard_only=True))
    board = filter_board_for_date(board, asof)
    board = board.copy()
    board["player_key"] = board["player"].map(norm_name)
    board["team_key"] = board["team"].map(team_key)
    return board


def injury_frame() -> pd.DataFrame:
    rows = []
    for item in fetch_injuries().values():
        rows.append(
            {
                "player": item["player"],
                "player_key": norm_name(item["player"]),
                "team": item["team"],
                "status": item["status"],
                "comment": item["comment"],
            }
        )
    return pd.DataFrame(rows)


def line_map(board: pd.DataFrame) -> dict[tuple[str, str], float]:
    out = {}
    for row in board.itertuples(index=False):
        out[(row.player_key, str(row.category))] = float(row.line)
    return out


def main() -> int:
    args = parse_args()
    asof = date.fromisoformat(args.asof)
    out_dir = ROOT / "data" / "book_logic"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(tz=ET).strftime("%H%M")

    board = slate_board(asof)
    injuries = injury_frame()
    board_path = out_dir / f"board_{asof.isoformat()}_{stamp}.csv"
    inj_path = out_dir / f"injuries_{asof.isoformat()}_{stamp}.csv"
    board.to_csv(board_path, index=False)
    injuries.to_csv(inj_path, index=False)
    print(f"board {board_path.name} rows={len(board)} injuries={len(injuries)}")

    if args.save_baseline:
        board.to_csv(out_dir / f"baseline_board_{asof.isoformat()}.csv", index=False)
        injuries.to_csv(out_dir / f"baseline_injuries_{asof.isoformat()}.csv", index=False)
        print("saved baseline")

    if not args.card:
        return 0

    base_board = pd.read_csv(out_dir / f"baseline_board_{asof.isoformat()}.csv")
    base_inj = pd.read_csv(out_dir / f"baseline_injuries_{asof.isoformat()}.csv")
    base_board["player_key"] = base_board["player"].map(norm_name)
    base_board["team_key"] = base_board["team"].map(team_key)
    base_lines = line_map(base_board)
    now_lines = line_map(board)

    base_out = set(
        base_inj.loc[base_inj["status"].astype(str).eq("Out"), "player_key"].astype(str)
    )
    now_out = injuries[injuries["status"].astype(str).eq("Out")]
    new_out = now_out[~now_out["player_key"].isin(base_out)]
    print(f"new Out since baseline: {len(new_out)}")
    if not new_out.empty:
        print(new_out[["player", "team", "status"]].to_string(index=False))

    # Map ESPN team display name to board team via players on the board.
    board_team_by_player = dict(zip(board["player_key"], board["team_key"]))
    base_team_by_player = dict(zip(base_board["player_key"], base_board["team_key"]))
    team_by_player = {**base_team_by_player, **board_team_by_player}

    now_out_keys = set(now_out["player_key"].astype(str))
    rows = []
    for injured in new_out.itertuples(index=False):
        team = team_by_player.get(injured.player_key) or TEAM_FROM_ESPN.get(str(injured.team))
        if not team:
            continue
        teammates = board[board["team_key"].eq(team)]
        for player_key, group in teammates.groupby("player_key"):
            if player_key == injured.player_key or player_key in now_out_keys:
                continue
            chosen = None
            for category in VOLUME:
                if category in set(group["category"].astype(str)):
                    chosen = category
                    break
            if chosen is None:
                continue
            old = base_lines.get((player_key, chosen))
            new = now_lines.get((player_key, chosen))
            if old is None or new is None or old != new:
                continue
            player = group["player"].iloc[0]
            rows.append(
                {
                    "asof": asof.isoformat(),
                    "player": player,
                    "team": team,
                    "category": chosen,
                    "side": "OVER",
                    "line": new,
                    "baseline_line": old,
                    "new_out": injured.player,
                    "reason": "teammate_newly_out_line_unchanged",
                }
            )

    card = pd.DataFrame(rows)
    if not card.empty:
        card = card.drop_duplicates(["player", "category", "side"])
    card_path = out_dir / f"card_{asof.isoformat()}.csv"
    card.to_csv(card_path, index=False)
    print(f"card rows={len(card)} wrote {card_path.name}")
    if not card.empty:
        print(card.to_string(index=False))
    else:
        print("no stale props: no new Out, or the related lines already moved")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
