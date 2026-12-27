"""Fetch NBA player + opponent team stats from Basketball-Reference."""

from __future__ import annotations

import re
import time
from datetime import date
from pathlib import Path

import pandas as pd
import requests
from bs4 import BeautifulSoup

from nba_mismatch.team_map import normalize_team_abbr

UA = (
    "Mozilla/5.0 (compatible; nba-mismatch-scanner/0.1; "
    "+https://github.com/dakari1jackson/sports-betting)"
)
BASE = "https://www.basketball-reference.com"


def season_end_year(asof: date | None = None) -> int:
    """NBA season labeled by ending year (2026-27 -> 2027)."""
    d = asof or date.today()
    return d.year + 1 if d.month >= 10 else d.year


def _get_html(
    url: str,
    cache_path: Path | None = None,
    max_age_hours: float = 6.0,
    required_table: str | None = None,
) -> str:
    if cache_path and cache_path.exists():
        age_h = (time.time() - cache_path.stat().st_mtime) / 3600.0
        cached = cache_path.read_text(encoding="utf-8", errors="replace")
        if age_h <= max_age_hours and (required_table is None or required_table in cached):
            return cached

    resp = requests.get(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en"}, timeout=45)
    resp.raise_for_status()
    # Basketball-Reference serves UTF-8; apparent_encoding mangles names like Şengün.
    resp.encoding = "utf-8"
    text = resp.text
    if cache_path and (required_table is None or required_table in text):
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(text, encoding="utf-8")
    return text


def _read_table(html: str, table_id: str) -> pd.DataFrame:
    cleaned = re.sub(r"<!--|-->", "", html)
    soup = BeautifulSoup(cleaned, "lxml")
    table = soup.find("table", id=table_id)
    if table is None:
        raise ValueError(f"table id={table_id!r} not found")
    tmp = Path("/tmp") / f"br_{table_id}.html"
    tmp.write_text(str(table), encoding="utf-8")
    df = pd.read_html(tmp, encoding="utf-8")[0]
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = [
            "_".join(str(x) for x in col if not str(x).startswith("Unnamed")).strip("_")
            for col in df.columns
        ]
    return df


def _finalize_players(df: pd.DataFrame, year: int) -> pd.DataFrame:
    df = df[df["Player"].astype(str) != "Player"].copy()
    numeric_cols = [
        c
        for c in df.columns
        if c
        not in {
            "Player",
            "Team",
            "Pos",
            "Awards",
        }
    ]
    for col in numeric_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["team_abbr"] = df["Team"].map(normalize_team_abbr)
    # Keep primary/team rows; drop multi-team aggregate rows without a team.
    df = df[df["team_abbr"].notna()].copy()
    df["season"] = year
    return df.reset_index(drop=True)


def _players_from_csv(path: Path, year: int) -> pd.DataFrame | None:
    if not path.exists():
        return None
    age_h = (time.time() - path.stat().st_mtime) / 3600.0
    if age_h > 18:
        return None
    return _finalize_players(pd.read_csv(path), year)


def _espn_player_per_game(year: int) -> pd.DataFrame:
    """Fallback when Basketball-Reference serves the player page without the stats table."""
    url = "https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba/statistics/byathlete"
    rows: list[dict] = []
    page = 1
    pages = 1
    while page <= pages:
        resp = requests.get(
            url,
            params={
                "region": "us",
                "lang": "en",
                "contentorigin": "espn",
                "limit": 100,
                "season": year,
                "seasontype": 2,
                "page": page,
            },
            headers={"User-Agent": UA},
            timeout=45,
        )
        resp.raise_for_status()
        payload = resp.json()
        pages = int((payload.get("pagination") or {}).get("pages") or 1)
        for item in payload.get("athletes") or []:
            athlete = item.get("athlete") or {}
            cats = {c.get("name"): c.get("values") or [] for c in item.get("categories") or []}
            general = cats.get("general") or []
            offense = cats.get("offensive") or []
            defense = cats.get("defensive") or []
            if len(general) < 2 or len(offense) < 12 or len(defense) < 2:
                continue
            fg = float(offense[1])
            threes = float(offense[4])
            rows.append(
                {
                    "Player": athlete.get("displayName"),
                    "Team": athlete.get("teamShortName"),
                    "G": general[0],
                    "MP": general[1],
                    "FG": fg,
                    "FGA": offense[2],
                    "3P": threes,
                    "3PA": offense[5],
                    "2P": fg - threes,
                    "FT": offense[7],
                    "FTA": offense[8],
                    "TRB": general[11] if len(general) > 11 else None,
                    "AST": offense[10],
                    "STL": defense[0],
                    "BLK": defense[1],
                    "TOV": offense[11],
                    "PF": general[2] if len(general) > 2 else None,
                    "PTS": offense[0],
                }
            )
        page += 1
    if not rows:
        raise ValueError("ESPN player stats fallback returned no rows")
    return _finalize_players(pd.DataFrame(rows), year)


def fetch_player_per_game(
    season: int | None = None,
    *,
    cache_dir: Path | None = None,
    asof: date | None = None,
) -> pd.DataFrame:
    year = season or season_end_year(asof)
    cache = (cache_dir / f"players_per_game_{year}.html") if cache_dir else None
    csv_cache = (cache_dir / f"players_per_game_{year}.csv") if cache_dir else None
    html = _get_html(
        f"{BASE}/leagues/NBA_{year}_per_game.html",
        cache,
        required_table="per_game_stats",
    )
    try:
        df = _read_table(html, "per_game_stats")
    except ValueError:
        if csv_cache is not None:
            cached = _players_from_csv(csv_cache, year)
            if cached is not None and not cached.empty:
                print(f"Basketball-Reference player table missing; using {csv_cache.name}")
                return cached
        print("Basketball-Reference player table missing; using ESPN season averages")
        return _espn_player_per_game(year)
    finalized = _finalize_players(df, year)
    if csv_cache is not None:
        csv_cache.parent.mkdir(parents=True, exist_ok=True)
        finalized.to_csv(csv_cache, index=False)
    return finalized


def fetch_team_opponent_per_game(
    season: int | None = None,
    *,
    cache_dir: Path | None = None,
    asof: date | None = None,
) -> pd.DataFrame:
    year = season or season_end_year(asof)
    cache = (cache_dir / f"league_{year}.html") if cache_dir else None
    html = _get_html(f"{BASE}/leagues/NBA_{year}.html", cache)
    df = _read_table(html, "per_game-opponent")
    df = df[df["Team"].astype(str).str.lower() != "league average"].copy()
    df = df[df["Team"].astype(str) != "Team"].copy()
    for col in df.columns:
        if col != "Team":
            df[col] = pd.to_numeric(df[col], errors="coerce")
    df["team_abbr"] = df["Team"].map(normalize_team_abbr)
    df = df[df["team_abbr"].notna()].copy()
    df["season"] = year
    return df.reset_index(drop=True)
