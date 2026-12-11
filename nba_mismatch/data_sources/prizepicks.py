"""PrizePicks board loader.

Primary source is partner-api.prizepicks.com (works without an upload).
Falls back to api.prizepicks.com, then optional CSV/JSON files.
"""

from __future__ import annotations

import json
import time
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import requests

from nba_mismatch.categories import Category, resolve_category

ET = ZoneInfo("America/New_York")

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)
HEADERS = {
    "User-Agent": UA,
    "Accept": "application/json",
    "Origin": "https://app.prizepicks.com",
    "Referer": "https://app.prizepicks.com/",
}

# partner-api is the reliable unauthenticated board feed; api.* is often CF-blocked.
BOARD_URLS = (
    "https://partner-api.prizepicks.com/projections",
    "https://api.prizepicks.com/projections",
)

# League id 7 = NBA on PrizePicks.
NBA_LEAGUE_ID = 7
REQUIRED_COLUMNS = {"player", "category", "line"}
ODDS_PRIORITY = {"standard": 0, "goblin": 1, "demon": 2}


def _parse_payload(payload: dict) -> pd.DataFrame:
    included = {
        item["id"]: item for item in (payload.get("included") or []) if "id" in item
    }
    rows = []
    for proj in payload.get("data") or []:
        attrs = proj.get("attributes") or {}
        rel = proj.get("relationships") or {}
        player_ref = (rel.get("new_player") or {}).get("data") or {}
        player_attrs = (included.get(player_ref.get("id")) or {}).get("attributes") or {}
        rows.append(
            {
                "player": player_attrs.get("display_name")
                or player_attrs.get("name"),
                "team": player_attrs.get("team") or player_attrs.get("team_name"),
                "position": player_attrs.get("position"),
                "category": attrs.get("stat_type") or attrs.get("stat_display_name"),
                "line": attrs.get("line_score"),
                "projection_id": proj.get("id"),
                "start_time": attrs.get("start_time"),
                "odds_type": (attrs.get("odds_type") or "standard").lower(),
                "projection_type": attrs.get("projection_type"),
                "status": attrs.get("status"),
                "is_promo": attrs.get("is_promo"),
                "opponent_hint": attrs.get("description"),
            }
        )
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)
    df["line"] = pd.to_numeric(df["line"], errors="coerce")
    return df.dropna(subset=["player", "category", "line"]).reset_index(drop=True)


def fetch_board(
    league_id: int = NBA_LEAGUE_ID,
    *,
    single_stat: bool = True,
    standard_only: bool = True,
    retries: int = 4,
) -> pd.DataFrame:
    """Fetch live PrizePicks projections. Raises on total failure."""
    params = {
        "league_id": league_id,
        "per_page": 1000,
        "single_stat": "true" if single_stat else "false",
    }
    errors: list[str] = []
    for url in BOARD_URLS:
        for attempt in range(retries):
            try:
                resp = requests.get(url, params=params, headers=HEADERS, timeout=30)
                if resp.status_code == 429:
                    sleep_s = 2 ** attempt
                    time.sleep(sleep_s)
                    errors.append(f"{url} -> HTTP 429 (retry {attempt + 1})")
                    continue
                if resp.status_code != 200:
                    errors.append(f"{url} -> HTTP {resp.status_code}")
                    break
                # Cloudflare challenge pages are HTML/JSON captcha payloads.
                ctype = (resp.headers.get("content-type") or "").lower()
                if "json" not in ctype:
                    errors.append(f"{url} -> non-JSON content-type {ctype!r}")
                    break
                payload = resp.json()
                if "data" not in payload:
                    errors.append(f"{url} -> missing data key")
                    break
                df = _parse_payload(payload)
                if df.empty:
                    errors.append(f"{url} -> empty board")
                    break
                # Drop combo props like "Player A + Player B".
                df = df[~df["player"].astype(str).str.contains(r"\+", regex=True)].copy()
                if standard_only and "odds_type" in df.columns:
                    std = df[df["odds_type"] == "standard"]
                    if not std.empty:
                        df = std
                return df.reset_index(drop=True)
            except (requests.RequestException, ValueError, json.JSONDecodeError) as exc:
                errors.append(f"{url} -> {exc}")
                time.sleep(2 ** attempt)
    raise RuntimeError("PrizePicks board fetch failed: " + "; ".join(errors))


def filter_board_for_date(board: pd.DataFrame, asof: date) -> pd.DataFrame:
    """Keep projections whose ET tip date matches asof."""
    if board.empty or "start_time" not in board.columns:
        return board
    tips = pd.to_datetime(board["start_time"], utc=True, errors="coerce")
    tip_dates = tips.dt.tz_convert(ET).dt.date
    matched = board[tip_dates == asof].copy()
    return matched if not matched.empty else board


def try_fetch_board(
    league_id: int = NBA_LEAGUE_ID,
    *,
    standard_only: bool = True,
) -> pd.DataFrame | None:
    try:
        return fetch_board(league_id=league_id, standard_only=standard_only)
    except RuntimeError:
        return None


def prefer_standard_lines(board: pd.DataFrame) -> pd.DataFrame:
    """One row per player+category, preferring standard > goblin > demon."""
    if board.empty:
        return board
    df = board.copy()
    df["_odds_rank"] = df.get("odds_type", "standard").map(
        lambda x: ODDS_PRIORITY.get(str(x).lower(), 99)
    )
    df = df.sort_values(["player", "category", "_odds_rank", "line"])
    df = df.drop_duplicates(subset=["player", "category"], keep="first")
    return df.drop(columns=["_odds_rank"]).reset_index(drop=True)


def save_board(board: pd.DataFrame, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    board.to_csv(path, index=False)
    return path


def load_board_file(path: Path) -> pd.DataFrame:
    if path.suffix.lower() == ".json":
        payload = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(payload, dict) and "data" in payload:
            df = _parse_payload(payload)
        elif isinstance(payload, dict) and "projections" in payload:
            df = pd.DataFrame(payload["projections"])
        else:
            df = pd.DataFrame(payload)
    else:
        df = pd.read_csv(path)

    df.columns = [str(c).strip().lower() for c in df.columns]
    rename = {
        "player_name": "player",
        "name": "player",
        "stat": "category",
        "stat_type": "category",
        "prop": "category",
        "projection": "line",
        "line_score": "line",
    }
    df = df.rename(columns={k: v for k, v in rename.items() if k in df.columns})
    missing = REQUIRED_COLUMNS - set(df.columns)
    if missing:
        raise ValueError(f"{path} missing columns: {sorted(missing)}")
    df["line"] = pd.to_numeric(df["line"], errors="coerce")
    return df


def normalize_board(
    board: pd.DataFrame,
    categories: dict[str, Category],
) -> pd.DataFrame:
    out = board.copy()
    out["category_resolved"] = out["category"].map(
        lambda x: (
            resolve_category(str(x), categories).name
            if resolve_category(str(x), categories)
            else None
        )
    )
    return out


def sample_template_path() -> Path:
    return Path(__file__).resolve().parents[2] / "data" / "prizepicks" / "board_template.csv"
