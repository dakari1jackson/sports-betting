"""Final player box scores from ESPN, mapped to PrizePicks-style category actuals."""

from __future__ import annotations

import unicodedata
from datetime import date

import pandas as pd
import requests

UA = "Mozilla/5.0 (compatible; nba-mismatch-scanner/0.1)"
BASE = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"


def _split_made_att(value: str) -> tuple[float, float]:
    try:
        made, att = str(value).split("-")
        return float(made), float(att)
    except ValueError:
        return float("nan"), float("nan")


def _num(value: str) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return float("nan")


def fetch_final_player_lines(asof: date) -> pd.DataFrame:
    """One row per player who logged stats in a FINAL game on asof (ET slate date)."""
    sb = requests.get(
        f"{BASE}/scoreboard",
        params={"dates": asof.strftime("%Y%m%d")},
        headers={"User-Agent": UA},
        timeout=30,
    )
    sb.raise_for_status()
    rows: list[dict] = []
    for event in sb.json().get("events") or []:
        if (event.get("status") or {}).get("type", {}).get("name") != "STATUS_FINAL":
            continue
        summary = requests.get(
            f"{BASE}/summary",
            params={"event": event["id"]},
            headers={"User-Agent": UA},
            timeout=30,
        )
        summary.raise_for_status()
        for team in summary.json().get("boxscore", {}).get("players") or []:
            block = (team.get("statistics") or [{}])[0]
            labels = block.get("labels") or []
            for ath in block.get("athletes") or []:
                stats = ath.get("stats") or []
                if not stats:
                    continue
                s = dict(zip(labels, stats))
                fgm, fga = _split_made_att(s.get("FG"))
                tpm, tpa = _split_made_att(s.get("3PT"))
                ftm, fta = _split_made_att(s.get("FT"))
                rows.append(
                    {
                        "player": ath["athlete"]["displayName"],
                        "team": team["team"]["abbreviation"],
                        "MP": _num(s.get("MIN")),
                        "PTS": _num(s.get("PTS")),
                        "REB": _num(s.get("REB")),
                        "AST": _num(s.get("AST")),
                        "STL": _num(s.get("STL")),
                        "BLK": _num(s.get("BLK")),
                        "TOV": _num(s.get("TO")),
                        "OREB": _num(s.get("OREB")),
                        "DREB": _num(s.get("DREB")),
                        "PF": _num(s.get("PF")),
                        "FGM": fgm,
                        "FGA": fga,
                        "3PM": tpm,
                        "3PA": tpa,
                        "FTM": ftm,
                        "FTA": fta,
                    }
                )
    return pd.DataFrame(rows)


CATEGORY_ACTUALS = {
    "Points": lambda r: r.PTS,
    "Rebounds": lambda r: r.REB,
    "Assists": lambda r: r.AST,
    "3-PT Made": lambda r: r["3PM"],
    "3-PT Attempted": lambda r: r["3PA"],
    "Blocked Shots": lambda r: r.BLK,
    "Steals": lambda r: r.STL,
    "Turnovers": lambda r: r.TOV,
    "Offensive Rebounds": lambda r: r.OREB,
    "Defensive Rebounds": lambda r: r.DREB,
    "Free Throws Made": lambda r: r.FTM,
    "Free Throws Attempted": lambda r: r.FTA,
    "FG Attempted": lambda r: r.FGA,
    "FG Made": lambda r: r.FGM,
    "Two Pointers Made": lambda r: r.FGM - r["3PM"],
    "Personal Fouls": lambda r: r.PF,
    "Minutes Played": lambda r: r.MP,
    "Pts+Rebs": lambda r: r.PTS + r.REB,
    "Pts+Asts": lambda r: r.PTS + r.AST,
    "Rebs+Asts": lambda r: r.REB + r.AST,
    "Blks+Stls": lambda r: r.BLK + r.STL,
    "Pts+Rebs+Asts": lambda r: r.PTS + r.REB + r.AST,
    "Fantasy Score": lambda r: r.PTS + 1.2 * r.REB + 1.5 * r.AST + 3 * r.BLK + 3 * r.STL - r.TOV,
}


def _norm_name(name: str) -> str:
    s = unicodedata.normalize("NFKD", str(name))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return s.casefold().replace(".", "").replace("'", "").replace("-", " ").strip()


def actual_for(lines: pd.DataFrame, player: str, category: str) -> float | None:
    fn = CATEGORY_ACTUALS.get(category)
    if fn is None or lines.empty:
        return None
    target = _norm_name(player)
    match = lines[lines["player"].map(_norm_name) == target]
    if match.empty:
        return None
    row = match.iloc[0]
    if row["MP"] == 0 or pd.isna(row["MP"]):
        return None
    return float(fn(row))
