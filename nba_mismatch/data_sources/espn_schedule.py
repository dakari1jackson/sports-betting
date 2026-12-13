"""NBA slate from ESPN public scoreboard API."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pandas as pd
import requests

from nba_mismatch.team_map import normalize_team_abbr

UA = "Mozilla/5.0 (compatible; nba-mismatch-scanner/0.1)"
SCOREBOARD = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard"
ET = ZoneInfo("America/New_York")


def _ymd(d: date) -> str:
    return d.strftime("%Y%m%d")


def fetch_slate(asof: date | None = None, *, days: int = 1) -> pd.DataFrame:
    """Return games for asof (America/New_York calendar day) and optional following days."""
    start = asof or datetime.now(tz=ET).date()
    rows: list[dict] = []
    for offset in range(days):
        day = start + timedelta(days=offset)
        resp = requests.get(
            SCOREBOARD,
            params={"dates": _ymd(day)},
            headers={"User-Agent": UA, "Accept": "application/json"},
            timeout=30,
        )
        resp.raise_for_status()
        payload = resp.json()
        for event in payload.get("events") or []:
            comp = (event.get("competitions") or [{}])[0]
            competitors = comp.get("competitors") or []
            home = next((c for c in competitors if c.get("homeAway") == "home"), None)
            away = next((c for c in competitors if c.get("homeAway") == "away"), None)
            if not home or not away:
                continue
            tip_utc = event.get("date")
            tip_et = None
            if tip_utc:
                tip_et = (
                    datetime.fromisoformat(tip_utc.replace("Z", "+00:00"))
                    .astimezone(ET)
                    .isoformat()
                )
            home_abbr = normalize_team_abbr(home["team"]["abbreviation"])
            away_abbr = normalize_team_abbr(away["team"]["abbreviation"])
            rows.append(
                {
                    "slate_date": day.isoformat(),
                    "event_id": event.get("id"),
                    "name": event.get("name"),
                    "tip_et": tip_et,
                    "home": home_abbr,
                    "away": away_abbr,
                    "home_name": home["team"].get("displayName"),
                    "away_name": away["team"].get("displayName"),
                    "status": (event.get("status") or {}).get("type", {}).get("name"),
                }
            )
    return pd.DataFrame(rows)


def opponent_map(slate: pd.DataFrame) -> dict[str, str]:
    """Map each team on the slate to its opponent abbreviation."""
    mapping: dict[str, str] = {}
    for row in slate.itertuples(index=False):
        mapping[row.home] = row.away
        mapping[row.away] = row.home
    return mapping


INJURIES = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries"


def _norm_name(name: str) -> str:
    import unicodedata

    s = unicodedata.normalize("NFKD", str(name))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return s.casefold().replace(".", "").replace("'", "").replace("-", " ").strip()


def fetch_injuries() -> dict[str, str]:
    """Map normalized player name -> ESPN injury status ("Out", "Day-To-Day")."""
    resp = requests.get(INJURIES, headers={"User-Agent": UA}, timeout=30)
    resp.raise_for_status()
    out: dict[str, str] = {}
    for team in resp.json().get("injuries") or []:
        for inj in team.get("injuries") or []:
            name = (inj.get("athlete") or {}).get("displayName")
            if name:
                out[_norm_name(name)] = inj.get("status") or "Unknown"
    return out


def annotate_injuries(signals: pd.DataFrame, injuries: dict[str, str]) -> pd.DataFrame:
    """Add an `injury` column and drop players ESPN lists as Out."""
    if signals.empty:
        return signals
    out = signals.copy()
    out["injury"] = out["player"].map(lambda p: injuries.get(_norm_name(p), ""))
    return out[out["injury"] != "Out"].reset_index(drop=True)
