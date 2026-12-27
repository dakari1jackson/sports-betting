#!/usr/bin/env python3
"""Paper-test five published NBA betting rules. Separate from prop ledgers.

Rules are locked to the cited papers. Do not retune them after seeing results.

Usage:
  python3 scripts/research_documented_strategies.py --backtest --through 2026-12-26
  python3 scripts/research_documented_strategies.py --card --asof 2026-12-27
  python3 scripts/research_documented_strategies.py --grade --asof 2026-12-27
"""

from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
ET = ZoneInfo("America/New_York")
UA = {"User-Agent": "Mozilla/5.0 (compatible; nba-research/0.1)"}
SCOREBOARD = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard"
ODDS = (
    "https://sports.core.api.espn.com/v2/sports/basketball/leagues/nba/"
    "events/{eid}/competitions/{eid}/odds"
)
SEASON_START = date(2026, 10, 20)
WEEK1_END = date(2026, 10, 26)
OUT = ROOT / "data" / "research"


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("--backtest", action="store_true")
    p.add_argument("--through", help="Last completed date, YYYY-MM-DD")
    p.add_argument("--card", action="store_true")
    p.add_argument("--grade", action="store_true")
    p.add_argument("--asof", help="Slate date, YYYY-MM-DD")
    return p.parse_args()


def get_json(url: str, **params) -> dict:
    r = requests.get(url, params=params or None, headers=UA, timeout=30)
    r.raise_for_status()
    return r.json()


def american_spread(value) -> float | None:
    if value is None or value == "":
        return None
    text = str(value).replace("+", "").strip()
    try:
        return float(text)
    except ValueError:
        return None


def fetch_odds(event_id: str) -> dict:
    payload = get_json(ODDS.format(eid=event_id))
    items = payload.get("items") or []
    if not items:
        return {}
    item = items[0]
    if "spread" not in item and item.get("$ref"):
        item = get_json(item["$ref"])
    home = ((item.get("homeTeamOdds") or {}).get("close") or {})
    home_spread = american_spread((home.get("pointSpread") or {}).get("alternateDisplayValue"))
    if home_spread is None:
        home_spread = american_spread(item.get("spread"))
    total = item.get("overUnder")
    return {
        "home_spread": home_spread,
        "total": None if total is None else float(total),
        "details": item.get("details") or "",
        "provider": ((item.get("provider") or {}).get("name") or "DraftKings"),
    }


def fetch_day(day: date) -> list[dict]:
    board = get_json(SCOREBOARD, dates=day.strftime("%Y%m%d"))
    rows = []
    for event in board.get("events") or []:
        comp = event["competitions"][0]
        status = comp["status"]["type"]
        sides = {c["homeAway"]: c for c in comp["competitors"]}
        home = sides["home"]
        away = sides["away"]
        odds = fetch_odds(str(event["id"]))
        rows.append(
            {
                "game_id": str(event["id"]),
                "date": day.isoformat(),
                "home": home["team"]["abbreviation"],
                "away": away["team"]["abbreviation"],
                "home_score": pd.to_numeric(home.get("score"), errors="coerce"),
                "away_score": pd.to_numeric(away.get("score"), errors="coerce"),
                "state": status.get("state"),
                "home_spread": odds.get("home_spread"),
                "total": odds.get("total"),
                "details": odds.get("details"),
                "provider": odds.get("provider"),
            }
        )
    return rows


def daterange(start: date, end: date):
    day = start
    while day <= end:
        yield day
        day += timedelta(days=1)


def load_games(start: date, end: date) -> pd.DataFrame:
    rows = []
    for day in daterange(start, end):
        rows.extend(fetch_day(day))
        print(f"fetched {day.isoformat()} games={sum(1 for r in rows if r['date']==day.isoformat())}")
    return pd.DataFrame(rows)


def add_context(games: pd.DataFrame) -> pd.DataFrame:
    games = games.sort_values(["date", "game_id"]).reset_index(drop=True)
    last_date: dict[str, date] = {}
    win_streak: dict[str, int] = {}
    home_rest = []
    away_rest = []
    home_streak = []
    away_streak = []
    for row in games.itertuples(index=False):
        day = date.fromisoformat(row.date)
        for team, bucket in ((row.home, home_rest), (row.away, away_rest)):
            prev = last_date.get(team)
            bucket.append(None if prev is None else (day - prev).days - 1)
        home_streak.append(win_streak.get(row.home, 0))
        away_streak.append(win_streak.get(row.away, 0))
        if row.state == "post" and pd.notna(row.home_score) and pd.notna(row.away_score):
            home_won = row.home_score > row.away_score
            win_streak[row.home] = win_streak.get(row.home, 0) + 1 if home_won else 0
            win_streak[row.away] = 0 if home_won else win_streak.get(row.away, 0) + 1
            last_date[row.home] = day
            last_date[row.away] = day
    games = games.copy()
    games["home_rest"] = home_rest
    games["away_rest"] = away_rest
    games["home_win_streak"] = home_streak
    games["away_win_streak"] = away_streak
    return games


def ats_result(side: str, home_score: float, away_score: float, home_spread: float) -> str:
    margin = home_score - away_score + home_spread
    if margin == 0:
        return "PUSH"
    home_covers = margin > 0
    if side == "home":
        return "HIT" if home_covers else "MISS"
    return "HIT" if not home_covers else "MISS"


def total_result(side: str, home_score: float, away_score: float, total: float) -> str:
    scored = home_score + away_score
    if scored == total:
        return "PUSH"
    went_over = scored > total
    if side == "over":
        return "HIT" if went_over else "MISS"
    return "HIT" if not went_over else "MISS"


def picks_for_game(row) -> list[dict]:
    picks = []
    if pd.notna(row.home_spread) and row.home_spread > 0:
        picks.append(
            {
                "rule": "levitt_home_underdog",
                "side": "home",
                "team": row.home,
                "line": row.home_spread,
            }
        )
    if pd.notna(row.home_spread) and row.home_spread >= 10:
        picks.append(
            {
                "rule": "paul_weinbach_big_home_dog",
                "side": "home",
                "team": row.home,
                "line": row.home_spread,
            }
        )
    if (
        row.home_rest == 0
        and row.away_rest in (1, 2)
        and pd.notna(row.home_spread)
    ):
        picks.append(
            {
                "rule": "ashman_home_b2b_fade",
                "side": "away",
                "team": row.away,
                "line": -row.home_spread,
            }
        )
    home_hot = row.home_win_streak >= 4
    away_hot = row.away_win_streak >= 4
    if pd.notna(row.home_spread) and home_hot != away_hot:
        side = "away" if home_hot else "home"
        picks.append(
            {
                "rule": "paul_weinbach_fade_4_game_streak",
                "side": side,
                "team": row.away if side == "away" else row.home,
                "line": -row.home_spread if side == "away" else row.home_spread,
            }
        )
    day = date.fromisoformat(row.date)
    if SEASON_START <= day <= WEEK1_END and pd.notna(row.total):
        picks.append(
            {
                "rule": "girdner_week1_under",
                "side": "under",
                "team": "",
                "line": row.total,
            }
        )
    out = []
    for pick in picks:
        out.append(
            {
                "date": row.date,
                "game_id": row.game_id,
                "away": row.away,
                "home": row.home,
                "rule": pick["rule"],
                "side": pick["side"],
                "team": pick["team"],
                "line": pick["line"],
                "home_spread": row.home_spread,
                "total": row.total,
                "provider": row.provider,
                "home_score": row.home_score if row.state == "post" else pd.NA,
                "away_score": row.away_score if row.state == "post" else pd.NA,
                "result": "",
            }
        )
    return out


def grade_picks(picks: pd.DataFrame) -> pd.DataFrame:
    picks = picks.copy()
    results = []
    for row in picks.itertuples(index=False):
        if pd.isna(row.home_score) or pd.isna(row.away_score):
            results.append("")
            continue
        if row.rule == "girdner_week1_under":
            results.append(total_result("under", row.home_score, row.away_score, row.total))
        else:
            results.append(ats_result(row.side, row.home_score, row.away_score, row.home_spread))
    picks["result"] = results
    return picks


def summarize(picks: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for rule, group in picks.groupby("rule"):
        decided = group[group["result"].isin(["HIT", "MISS"])]
        hits = int((decided["result"] == "HIT").sum())
        misses = int((decided["result"] == "MISS").sum())
        pushes = int((group["result"] == "PUSH").sum())
        n = hits + misses
        units = hits * (100 / 110) - misses
        rows.append(
            {
                "rule": rule,
                "hits": hits,
                "misses": misses,
                "pushes": pushes,
                "decided": n,
                "hit_rate": None if n == 0 else round(hits / n, 4),
                "units_minus_110": round(units, 2),
            }
        )
    return pd.DataFrame(rows).sort_values("rule")


def write_summary(path: Path, summary: pd.DataFrame, title: str) -> None:
    lines = [f"# {title}", ""]
    for row in summary.itertuples(index=False):
        rate = "n/a" if row.hit_rate is None else f"{row.hit_rate:.1%}"
        lines.append(
            f"- {row.rule}: {row.hits}/{row.decided} ({rate}), "
            f"pushes {row.pushes}, paper units at -110: {row.units_minus_110}"
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    args = parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if args.backtest:
        through = date.fromisoformat(args.through)
        games = add_context(load_games(SEASON_START, through))
        games = games[games["state"].eq("post")].copy()
        picks = []
        for row in games.itertuples(index=False):
            picks.extend(picks_for_game(row))
        graded = grade_picks(pd.DataFrame(picks))
        graded.to_csv(OUT / "backtest_2026_27.csv", index=False)
        games.to_csv(OUT / "games_2026_27.csv", index=False)
        summary = summarize(graded)
        summary.to_csv(OUT / "backtest_2026_27_summary.csv", index=False)
        write_summary(
            OUT / "backtest_2026_27.md",
            summary,
            f"Documented-strategy backtest through {through.isoformat()}",
        )
        print(summary.to_string(index=False))
        return 0

    if args.card:
        asof = date.fromisoformat(args.asof)
        path = OUT / f"card_{asof.isoformat()}.csv"
        # No published rule cleared the recent-season screen for a live card.
        # Preseason underdogs passed, and that window is closed until October.
        card = pd.DataFrame(
            columns=[
                "date", "game_id", "away", "home", "rule", "side", "team", "line",
                "home_spread", "total", "provider", "home_score", "away_score", "result",
            ]
        )
        card.to_csv(path, index=False)
        print(f"card rows=0 wrote {path.name}; no screened rule is live")
        return 0

    if args.grade:
        asof = date.fromisoformat(args.asof)
        path = OUT / f"card_{asof.isoformat()}.csv"
        if not path.exists():
            print(f"no card at {path}")
            return 0
        card = pd.read_csv(path)
        if card.empty:
            print("card empty; no screened rule was live")
            return 0
        day_games = {g["game_id"]: g for g in fetch_day(asof)}
        for idx, row in card.iterrows():
            game = day_games.get(str(row.game_id))
            if not game or game["state"] != "post":
                continue
            card.at[idx, "home_score"] = game["home_score"]
            card.at[idx, "away_score"] = game["away_score"]
        graded = grade_picks(card)
        graded.to_csv(path, index=False)
        summary = summarize(graded)
        print(summary.to_string(index=False))
        return 0

    raise SystemExit("choose --backtest, --card, or --grade")


if __name__ == "__main__":
    raise SystemExit(main())
