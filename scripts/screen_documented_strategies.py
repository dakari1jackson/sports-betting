#!/usr/bin/env python3
"""Screen published NBA rules on recent seasons before any live card.

Rules are fixed before the results are read. A rule passes only if the
combined 2024-25, 2025-26, and 2026-27 sample has at least 40 decided
bets, a hit rate above 52.38%, and positive units at -110.

Batch 2 rules are locked in data/research/screen_lock_batch2.md.
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "research"
UA = {"User-Agent": "Mozilla/5.0 (compatible; nba-research-screen/0.1)"}
SCOREBOARD = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard"
ODDS = (
    "https://sports.core.api.espn.com/v2/sports/basketball/leagues/nba/"
    "events/{eid}/competitions/{eid}/odds"
)

NBA = {
    "ATL", "BOS", "BKN", "CHA", "CHI", "CLE", "DAL", "DEN", "DET", "GS",
    "HOU", "IND", "LAC", "LAL", "MEM", "MIA", "MIL", "MIN", "NO", "NY",
    "OKC", "ORL", "PHI", "PHX", "POR", "SAC", "SA", "TOR", "UTAH", "WSH",
}
EAST = {
    "ATL", "BOS", "BKN", "CHA", "CHI", "CLE", "DET", "IND", "MIA", "MIL",
    "NY", "ORL", "PHI", "TOR", "WSH",
}
WEST = NBA - EAST
# Cup finals do not count in the standings. Quarterfinals and semifinals do.
CUP_FINALS = {
    ("2024-25", "2024-12-17", frozenset({"MIL", "OKC"})),
    ("2025-26", "2025-12-16", frozenset({"NY", "SA"})),
}

SEASONS = [
    {
        "name": "2024-25",
        "pre_start": date(2024, 10, 1),
        "pre_end": date(2024, 10, 21),
        "reg_start": date(2024, 10, 22),
        "reg_end": date(2025, 4, 13),
        "week1_end": date(2024, 10, 28),
    },
    {
        "name": "2025-26",
        "pre_start": date(2025, 10, 1),
        "pre_end": date(2025, 10, 20),
        "reg_start": date(2025, 10, 21),
        "reg_end": date(2026, 4, 12),
        "week1_end": date(2025, 10, 27),
    },
    {
        "name": "2026-27",
        "pre_start": date(2026, 10, 1),
        "pre_end": date(2026, 10, 19),
        "reg_start": date(2026, 10, 20),
        "reg_end": date(2026, 12, 26),
        "week1_end": date(2026, 10, 26),
    },
]


def get_json(url: str, **params) -> dict:
    r = requests.get(url, params=params or None, headers=UA, timeout=30)
    r.raise_for_status()
    return r.json()


def parse_line(value) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(str(value).replace("+", "").strip())
    except ValueError:
        return None


def fetch_odds(event_id: str) -> dict:
    payload = get_json(ODDS.format(eid=event_id))
    chosen = None
    for item in payload.get("items") or []:
        if "provider" not in item and item.get("$ref"):
            item = get_json(item["$ref"])
        name = str((item.get("provider") or {}).get("name") or "")
        if "live" in name.casefold():
            continue
        if chosen is None or "draftkings" in name.casefold():
            chosen = item
            if "draftkings" in name.casefold():
                break
    if not chosen:
        return {}
    home = chosen.get("homeTeamOdds") or {}
    close = ((home.get("close") or {}).get("pointSpread") or {}).get("alternateDisplayValue")
    open_ = ((home.get("open") or {}).get("pointSpread") or {}).get("alternateDisplayValue")
    home_spread = parse_line(close)
    if home_spread is None:
        home_spread = parse_line(chosen.get("spread"))
    total = chosen.get("overUnder")
    return {
        "home_spread": home_spread,
        "home_open": parse_line(open_),
        "total": None if total is None else float(total),
        "provider": (chosen.get("provider") or {}).get("name") or "",
    }


def fetch_range(start: date, end: date, season: str, phase: str) -> list[dict]:
    rows = []
    day = start
    while day <= end:
        board = get_json(SCOREBOARD, dates=day.strftime("%Y%m%d"))
        events = board.get("events") or []
        for event in events:
            comp = event["competitions"][0]
            if comp["status"]["type"].get("state") != "post":
                continue
            sides = {c["homeAway"]: c for c in comp["competitors"]}
            home_abbr = ((sides.get("home") or {}).get("team") or {}).get("abbreviation")
            away_abbr = ((sides.get("away") or {}).get("team") or {}).get("abbreviation")
            if not home_abbr or not away_abbr:
                print(f"skip {event.get('shortName')} missing team abbreviation")
                continue
            try:
                odds = fetch_odds(str(event["id"]))
            except requests.RequestException as exc:
                print(f"odds failed {event.get('shortName')}: {exc}")
                odds = {}
            rows.append(
                {
                    "season": season,
                    "phase": phase,
                    "game_id": str(event["id"]),
                    "date": day.isoformat(),
                    "home": home_abbr,
                    "away": away_abbr,
                    "home_score": pd.to_numeric(sides["home"].get("score"), errors="coerce"),
                    "away_score": pd.to_numeric(sides["away"].get("score"), errors="coerce"),
                    "home_spread": odds.get("home_spread"),
                    "home_open": odds.get("home_open"),
                    "total": odds.get("total"),
                    "provider": odds.get("provider"),
                }
            )
        print(f"{season} {phase} {day.isoformat()} games={len(events)} kept={sum(1 for r in rows if r['date']==day.isoformat())}")
        day += timedelta(days=1)
    return rows


def is_cup_final(row) -> bool:
    key = (row.season, row.date, frozenset({row.home, row.away}))
    return key in CUP_FINALS


def real_score(row) -> bool:
    if pd.isna(row.home_score) or pd.isna(row.away_score):
        return False
    return (row.home_score + row.away_score) >= 50


def nba_game(row) -> bool:
    return row.home in NBA and row.away in NBA and real_score(row)


def clean_games(games: pd.DataFrame) -> pd.DataFrame:
    keep = []
    for row in games.itertuples(index=False):
        keep.append(nba_game(row) and not is_cup_final(row))
    return games.loc[keep].copy()


def add_rest(games: pd.DataFrame) -> pd.DataFrame:
    games = games.sort_values(["season", "date", "game_id"]).reset_index(drop=True)
    last: dict[tuple[str, str], date] = {}
    home_rest, away_rest = [], []
    for row in games.itertuples(index=False):
        day = date.fromisoformat(row.date)
        for team, bucket in ((row.home, home_rest), (row.away, away_rest)):
            prev = last.get((row.season, team))
            bucket.append(None if prev is None else (day - prev).days - 1)
        last[(row.season, row.home)] = day
        last[(row.season, row.away)] = day
    out = games.copy()
    out["home_rest"] = home_rest
    out["away_rest"] = away_rest
    return out


def locked_seed(team: str, wins: dict[str, int], played: dict[str, int]) -> int | None:
    conf = EAST if team in EAST else WEST
    ahead = 0
    behind = 0
    team_min = wins[team]
    team_max = wins[team] + (82 - played[team])
    for other in conf:
        if other == team:
            continue
        other_min = wins[other]
        other_max = wins[other] + (82 - played[other])
        if other_min > team_max:
            ahead += 1
        elif team_min > other_max:
            behind += 1
        else:
            return None
    rank = ahead + 1
    if rank < 1 or rank > 8 or ahead + behind != 14:
        return None
    return rank


def add_locked_seeds(games: pd.DataFrame) -> pd.DataFrame:
    games = games.sort_values(["season", "date", "game_id"]).reset_index(drop=True)
    home_seed, away_seed = [], []
    home_game_n, away_game_n = [], []
    lock_game: dict[tuple[str, str], int] = {}
    current_season = None
    season_wins: dict[str, int] = {}
    season_played: dict[str, int] = {}
    for row in games.itertuples(index=False):
        if row.season != current_season:
            current_season = row.season
            season_wins = {team: 0 for team in NBA}
            season_played = {team: 0 for team in NBA}
        if row.phase == "regular":
            hs = locked_seed(row.home, season_wins, season_played)
            aws = locked_seed(row.away, season_wins, season_played)
        else:
            hs = aws = None
        home_seed.append(hs)
        away_seed.append(aws)
        for team, seed, bucket in (
            (row.home, hs, home_game_n),
            (row.away, aws, away_game_n),
        ):
            key = (row.season, team)
            if seed is not None and key not in lock_game:
                lock_game[key] = 0
            if seed is not None:
                lock_game[key] = lock_game.get(key, 0) + 1
                bucket.append(lock_game[key])
            else:
                bucket.append(None)
        if row.phase != "regular":
            continue
        season_played[row.home] += 1
        season_played[row.away] += 1
        if row.home_score > row.away_score:
            season_wins[row.home] += 1
        elif row.away_score > row.home_score:
            season_wins[row.away] += 1
    out = games.copy()
    out["home_locked_seed"] = home_seed
    out["away_locked_seed"] = away_seed
    out["home_games_since_lock"] = home_game_n
    out["away_games_since_lock"] = away_game_n
    return out


def add_streaks(games: pd.DataFrame) -> pd.DataFrame:
    games = games.sort_values(["season", "date", "game_id"]).reset_index(drop=True)
    win: dict[tuple[str, str], int] = {}
    loss: dict[tuple[str, str], int] = {}
    hw, aw, hl, al = [], [], [], []
    for row in games.itertuples(index=False):
        key_h = (row.season, row.home)
        key_a = (row.season, row.away)
        hw.append(win.get(key_h, 0))
        aw.append(win.get(key_a, 0))
        hl.append(loss.get(key_h, 0))
        al.append(loss.get(key_a, 0))
        if row.phase != "regular" or pd.isna(row.home_score) or pd.isna(row.away_score):
            continue
        if row.home_score > row.away_score:
            win[key_h] = win.get(key_h, 0) + 1
            loss[key_h] = 0
            win[key_a] = 0
            loss[key_a] = loss.get(key_a, 0) + 1
        elif row.away_score > row.home_score:
            win[key_a] = win.get(key_a, 0) + 1
            loss[key_a] = 0
            win[key_h] = 0
            loss[key_h] = loss.get(key_h, 0) + 1
    out = games.copy()
    out["home_win_streak"] = hw
    out["away_win_streak"] = aw
    out["home_loss_streak"] = hl
    out["away_loss_streak"] = al
    return out


def ats(side: str, home_score, away_score, home_spread) -> str:
    margin = home_score - away_score + home_spread
    if margin == 0:
        return "PUSH"
    home_covers = margin > 0
    if side == "home":
        return "HIT" if home_covers else "MISS"
    return "HIT" if not home_covers else "MISS"


def under_result(home_score, away_score, total) -> str:
    scored = home_score + away_score
    if scored == total:
        return "PUSH"
    return "HIT" if scored < total else "MISS"


def dog_side(home_spread: float) -> str | None:
    if home_spread > 0:
        return "home"
    if home_spread < 0:
        return "away"
    return None


def build_picks(games: pd.DataFrame) -> pd.DataFrame:
    rows = []
    week1 = {s["name"]: (s["reg_start"], s["week1_end"]) for s in SEASONS}
    for row in games.itertuples(index=False):
        if pd.isna(row.home_score) or pd.isna(row.away_score) or pd.isna(row.home_spread):
            continue
        day = date.fromisoformat(row.date)
        cands = []
        if row.phase == "regular":
            start, end = week1[row.season]
            if start <= day <= end and pd.notna(row.total):
                cands.append(("girdner_week1_under", "under", row.total))
            if row.home_spread >= 10:
                cands.append(("paul_big_home_dog", "home", row.home_spread))
            dog = dog_side(row.home_spread)
            if dog and abs(row.home_spread) >= 10:
                line = row.home_spread if dog == "home" else -row.home_spread
                cands.append(("paul_big_underdog", dog, line))
            hot_home = row.home_win_streak >= 4
            hot_away = row.away_win_streak >= 4
            cold_home = row.home_loss_streak >= 4
            cold_away = row.away_loss_streak >= 4
            side = None
            if hot_home and not hot_away and not cold_away:
                side = "home"
            elif hot_away and not hot_home and not cold_home:
                side = "away"
            elif cold_home and not cold_away and not hot_away:
                side = "away"
            elif cold_away and not cold_home and not hot_home:
                side = "home"
            elif hot_home and cold_away:
                side = "home"
            elif hot_away and cold_home:
                side = "away"
            if side:
                line = row.home_spread if side == "home" else -row.home_spread
                cands.append(("byrnes_momentum", side, line))
            if row.home_spread > 0:
                cands.append(("levitt_home_underdog", "home", row.home_spread))
            home_hot = row.home_win_streak >= 4
            away_hot = row.away_win_streak >= 4
            if home_hot != away_hot:
                fade = "away" if home_hot else "home"
                line = row.home_spread if fade == "home" else -row.home_spread
                cands.append(("paul_fade_4_win_streak", fade, line))
            if row.home_rest == 0 and row.away_rest in (1, 2):
                cands.append(("ashman_home_b2b_fade", "away", -row.home_spread))
            home_locked = pd.notna(row.home_locked_seed)
            away_locked = pd.notna(row.away_locked_seed)
            if home_locked != away_locked:
                fade = "away" if home_locked else "home"
                line = row.home_spread if fade == "home" else -row.home_spread
                cands.append(("krieger_locked_seed", fade, line))
                since = row.home_games_since_lock if home_locked else row.away_games_since_lock
                if since == 1:
                    cands.append(("krieger_locked_seed_next", fade, line))
                if pd.notna(since) and since <= 3:
                    cands.append(("krieger_locked_seed_next3", fade, line))
        elif row.phase == "preseason":
            dog = dog_side(row.home_spread)
            if dog:
                line = row.home_spread if dog == "home" else -row.home_spread
                cands.append(("davis_krieger_preseason_dog", dog, line))
                if abs(row.home_spread) >= 5:
                    cands.append(("davis_krieger_preseason_dog_5", dog, line))
        for rule, side, line in cands:
            if rule == "girdner_week1_under":
                result = under_result(row.home_score, row.away_score, row.total)
            else:
                result = ats(side, row.home_score, row.away_score, row.home_spread)
            rows.append(
                {
                    "season": row.season,
                    "date": row.date,
                    "away": row.away,
                    "home": row.home,
                    "rule": rule,
                    "side": side,
                    "line": line,
                    "result": result,
                }
            )
    return pd.DataFrame(rows)


def summarize(picks: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (rule, season), group in picks.groupby(["rule", "season"]):
        decided = group[group["result"].isin(["HIT", "MISS"])]
        hits = int((decided["result"] == "HIT").sum())
        misses = int((decided["result"] == "MISS").sum())
        n = hits + misses
        rows.append(
            {
                "rule": rule,
                "season": season,
                "hits": hits,
                "misses": misses,
                "pushes": int((group["result"] == "PUSH").sum()),
                "decided": n,
                "hit_rate": None if n == 0 else hits / n,
                "units": hits * (100 / 110) - misses,
            }
        )
    for rule, group in picks.groupby("rule"):
        decided = group[group["result"].isin(["HIT", "MISS"])]
        hits = int((decided["result"] == "HIT").sum())
        misses = int((decided["result"] == "MISS").sum())
        n = hits + misses
        rate = None if n == 0 else hits / n
        units = hits * (100 / 110) - misses
        rows.append(
            {
                "rule": rule,
                "season": "combined",
                "hits": hits,
                "misses": misses,
                "pushes": int((group["result"] == "PUSH").sum()),
                "decided": n,
                "hit_rate": rate,
                "units": units,
                "passes": bool(
                    rule
                    not in {
                        "krieger_locked_seed_next",
                        "krieger_locked_seed_next3",
                    }
                    and n >= 40
                    and rate is not None
                    and rate > 0.5238
                    and units > 0
                ),
            }
        )
    return pd.DataFrame(rows)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    cache = OUT / "screen_games.csv"
    if cache.exists():
        games = pd.read_csv(cache)
        print(f"loaded cache rows={len(games)}")
    else:
        rows = []
        for season in SEASONS:
            rows.extend(fetch_range(season["pre_start"], season["pre_end"], season["name"], "preseason"))
            rows.extend(fetch_range(season["reg_start"], season["reg_end"], season["name"], "regular"))
        games = pd.DataFrame(rows)
        games.to_csv(cache, index=False)
    games = clean_games(games)
    games = add_rest(games)
    games = add_locked_seeds(games)
    games = add_streaks(games)
    picks = build_picks(games)
    picks.to_csv(OUT / "screen_picks.csv", index=False)
    summary = summarize(picks)
    summary.to_csv(OUT / "screen_summary.csv", index=False)
    print(summary.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
