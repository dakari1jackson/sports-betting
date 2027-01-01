"""ESPN player search + recent gamelog stats (minutes + counting stats)."""

from __future__ import annotations

import unicodedata
from functools import lru_cache

import requests

UA = {"User-Agent": "Mozilla/5.0 (compatible; nba-minutes-usage/0.1)"}
SEARCH = "https://site.web.api.espn.com/apis/common/v3/search"
GAMELOG = (
    "https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba/athletes/{id}/gamelog"
)


def norm_name(name: str) -> str:
    s = unicodedata.normalize("NFKD", str(name))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return s.casefold().replace(".", "").replace("'", "").replace("-", " ").strip()


@lru_cache(maxsize=512)
def player_id(name: str) -> str:
    r = requests.get(
        SEARCH,
        params={
            "query": name,
            "limit": 8,
            "type": "player",
            "sport": "basketball",
            "league": "nba",
        },
        headers=UA,
        timeout=30,
    )
    r.raise_for_status()
    items = r.json().get("items") or []
    target = norm_name(name)
    for it in items:
        label = it.get("displayName") or it.get("name") or ""
        if norm_name(label) == target:
            return str(it["id"])
    if not items:
        raise LookupError(f"no ESPN player id for {name!r}")
    return str(items[0]["id"])


def _pair(raw: str) -> tuple[float, float]:
    try:
        a, b = str(raw).split("-")
        return float(a), float(b)
    except ValueError:
        return float("nan"), float("nan")


@lru_cache(maxsize=256)
def recent_games(name: str, lookback: int = 10) -> tuple[dict, ...]:
    """Most recent regular-season games, newest first. Each dict has MIN/PTS/..."""
    pid = player_id(name)
    g = requests.get(GAMELOG.format(id=pid), headers=UA, timeout=30).json()
    names = g.get("names") or []
    events_meta = g.get("events") or {}
    rows: list[tuple[str, dict]] = []
    for st in g.get("seasonTypes") or []:
        if "Regular" not in st.get("displayName", ""):
            continue
        for cat in st.get("categories") or []:
            for ev in cat.get("events") or []:
                meta = events_meta.get(str(ev["eventId"]), {}) or events_meta.get(
                    ev["eventId"], {}
                )
                rows.append((str(meta.get("gameDate") or ""), dict(zip(names, ev["stats"]))))
    rows.sort(key=lambda x: x[0], reverse=True)

    out: list[dict] = []
    for _, r in rows[:lookback]:
        fgm, fga = _pair(r.get("fieldGoalsMade-fieldGoalsAttempted", "0-0"))
        tpm, tpa = _pair(r.get("threePointFieldGoalsMade-threePointFieldGoalsAttempted", "0-0"))
        ftm, fta = _pair(r.get("freeThrowsMade-freeThrowsAttempted", "0-0"))
        out.append(
            {
                "MIN": float(r.get("minutes") or 0),
                "PTS": float(r.get("points") or 0),
                "REB": float(r.get("totalRebounds") or 0),
                "AST": float(r.get("assists") or 0),
                "STL": float(r.get("steals") or 0),
                "BLK": float(r.get("blocks") or 0),
                "TO": float(r.get("turnovers") or 0),
                "PF": float(r.get("fouls") or 0),
                "FGM": fgm,
                "FGA": fga,
                "3PM": tpm,
                "3PA": tpa,
                "FTM": ftm,
                "FTA": fta,
            }
        )
    return tuple(out)


CATEGORY_FROM_GAME = {
    "Points": lambda g: g["PTS"],
    "Rebounds": lambda g: g["REB"],
    "Assists": lambda g: g["AST"],
    "3-PT Made": lambda g: g["3PM"],
    "3-PT Attempted": lambda g: g["3PA"],
    "Blocked Shots": lambda g: g["BLK"],
    "Steals": lambda g: g["STL"],
    "Turnovers": lambda g: g["TO"],
    "Free Throws Made": lambda g: g["FTM"],
    "Free Throws Attempted": lambda g: g["FTA"],
    "FG Attempted": lambda g: g["FGA"],
    "FG Made": lambda g: g["FGM"],
    "Two Pointers Made": lambda g: g["FGM"] - g["3PM"],
    "Personal Fouls": lambda g: g["PF"],
    "Minutes Played": lambda g: g["MIN"],
    "Pts+Rebs": lambda g: g["PTS"] + g["REB"],
    "Pts+Asts": lambda g: g["PTS"] + g["AST"],
    "Rebs+Asts": lambda g: g["REB"] + g["AST"],
    "Blks+Stls": lambda g: g["BLK"] + g["STL"],
    "Pts+Rebs+Asts": lambda g: g["PTS"] + g["REB"] + g["AST"],
    "Fantasy Score": lambda g: g["PTS"]
    + 1.2 * g["REB"]
    + 1.5 * g["AST"]
    + 3 * g["BLK"]
    + 3 * g["STL"]
    - g["TO"],
}


def rate_per_min(game: dict, category: str) -> float | None:
    fn = CATEGORY_FROM_GAME.get(category)
    if fn is None:
        return None
    mins = game["MIN"]
    if mins <= 0:
        return None
    if category == "Minutes Played":
        return 1.0
    return float(fn(game)) / mins
