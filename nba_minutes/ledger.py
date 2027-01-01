"""Separate ledger for the minutes/usage study (does not touch mismatch picks)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

ET = ZoneInfo("America/New_York")

COLUMNS = [
    "pick_id",
    "asof",
    "recorded_at_et",
    "player",
    "team",
    "opponent",
    "category",
    "side",
    "line",
    "proj_minutes",
    "base_minutes",
    "minutes_bump",
    "rate_per_min",
    "proj_stat",
    "edge",
    "l10_hits",
    "injury",
    "reason",
    "actual",
    "result",
    "notes",
]


def default_path(root: Path) -> Path:
    return root / "data" / "minutes" / "ledger.csv"


def load(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame(columns=COLUMNS)
    df = pd.read_csv(path)
    for c in COLUMNS:
        if c not in df.columns:
            df[c] = pd.NA
    return df[COLUMNS]


def save(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    out = df.copy()
    for c in COLUMNS:
        if c not in out.columns:
            out[c] = pd.NA
    out[COLUMNS].to_csv(path, index=False)


def append_rows(ledger: pd.DataFrame, rows: list[dict]) -> pd.DataFrame:
    if not rows:
        return ledger if not ledger.empty else pd.DataFrame(columns=COLUMNS)
    working = ledger.copy() if not ledger.empty else pd.DataFrame(columns=COLUMNS)
    now = datetime.now(tz=ET).strftime("%Y-%m-%d %H:%M:%S %Z")
    for row in rows:
        asof = str(row["asof"])
        prefix = asof.replace("-", "")
        n = int((working["pick_id"].astype(str).str.startswith(prefix)).sum()) + 1 if not working.empty else 1
        full = {
            **{c: pd.NA for c in COLUMNS},
            **row,
            "pick_id": f"MU{prefix}-{n:03d}",
            "recorded_at_et": now,
            "actual": pd.NA,
            "result": "OPEN",
        }
        working = pd.concat([working, pd.DataFrame([full])], ignore_index=True)
    return working[COLUMNS]
