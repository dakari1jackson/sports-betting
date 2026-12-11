"""PrizePicks board loader.

Live API is often Cloudflare-blocked from servers, so the primary path is a
CSV/JSON export you drop into data/prizepicks/. We still try the public API
and soft-fail if blocked.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import requests

from nba_mismatch.categories import Category, resolve_category

UA = "Mozilla/5.0 (compatible; nba-mismatch-scanner/0.1)"
# League id 7 has historically been NBA on PrizePicks board endpoints.
PROJECTIONS_URL = "https://api.prizepicks.com/projections"


REQUIRED_COLUMNS = {"player", "category", "line"}


def try_fetch_board(league_id: int = 7) -> pd.DataFrame | None:
    try:
        resp = requests.get(
            PROJECTIONS_URL,
            params={"league_id": league_id, "per_page": 1000},
            headers={"User-Agent": UA, "Accept": "application/json"},
            timeout=20,
        )
        if resp.status_code != 200:
            return None
        payload = resp.json()
    except requests.RequestException:
        return None

    included = {item["id"]: item for item in payload.get("included") or [] if "id" in item}
    rows = []
    for proj in payload.get("data") or []:
        attrs = proj.get("attributes") or {}
        rel = (proj.get("relationships") or {}).get("new_player", {}).get("data") or {}
        player = included.get(rel.get("id"), {})
        player_attrs = player.get("attributes") or {}
        rows.append(
            {
                "player": player_attrs.get("name") or player_attrs.get("display_name"),
                "team": player_attrs.get("team") or player_attrs.get("team_name"),
                "category": attrs.get("stat_type"),
                "line": attrs.get("line_score"),
                "projection_id": proj.get("id"),
                "start_time": attrs.get("start_time"),
                "odds_type": attrs.get("odds_type"),
            }
        )
    if not rows:
        return None
    return pd.DataFrame(rows)


def load_board_file(path: Path) -> pd.DataFrame:
    if path.suffix.lower() == ".json":
        payload = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(payload, dict) and "projections" in payload:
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
        lambda x: (resolve_category(str(x), categories).name if resolve_category(str(x), categories) else None)
    )
    return out


def sample_template_path() -> Path:
    return Path(__file__).resolve().parents[2] / "data" / "prizepicks" / "board_template.csv"
