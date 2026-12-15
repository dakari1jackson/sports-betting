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


def _get_html(url: str, cache_path: Path | None = None, max_age_hours: float = 6.0) -> str:
    if cache_path and cache_path.exists():
        age_h = (time.time() - cache_path.stat().st_mtime) / 3600.0
        if age_h <= max_age_hours:
            return cache_path.read_text(encoding="utf-8", errors="replace")

    resp = requests.get(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en"}, timeout=45)
    resp.raise_for_status()
    # Basketball-Reference serves UTF-8; apparent_encoding mangles names like Şengün.
    resp.encoding = "utf-8"
    text = resp.text
    if cache_path:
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


def fetch_player_per_game(
    season: int | None = None,
    *,
    cache_dir: Path | None = None,
    asof: date | None = None,
) -> pd.DataFrame:
    year = season or season_end_year(asof)
    cache = (cache_dir / f"players_per_game_{year}.html") if cache_dir else None
    html = _get_html(f"{BASE}/leagues/NBA_{year}_per_game.html", cache)
    df = _read_table(html, "per_game_stats")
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
