"""Pick ledger: log candidates / placed bets and score HIT/MISS later."""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

ET = ZoneInfo("America/New_York")

LEDGER_COLUMNS = [
    "pick_id",
    "asof",
    "recorded_at_et",
    "player",
    "team",
    "opponent",
    "category",
    "side",
    "line",
    "player_metric",
    "player_rank",
    "opp_soft_rank",
    "opp_tough_rank",
    "strength",
    "reason",
    "stake",
    "placed",
    "actual",
    "result",  # HIT / MISS / PUSH / OPEN
    "notes",
    "proxy_line",  # season avg rounded to .5 when no book line existed
    "proxy_result",  # HIT / MISS / PUSH / VOID vs proxy_line
    "core_top5",  # True if it also meets the original strict top-5 vs top-5 rule
]


def default_ledger_path(root: Path) -> Path:
    return root / "data" / "ledger" / "picks.csv"


def _empty() -> pd.DataFrame:
    return pd.DataFrame(columns=LEDGER_COLUMNS)


def load_ledger(path: Path) -> pd.DataFrame:
    if not path.exists():
        return _empty()
    df = pd.read_csv(path)
    for col in LEDGER_COLUMNS:
        if col not in df.columns:
            df[col] = pd.NA
    return df[LEDGER_COLUMNS]


def save_ledger(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    out = df.copy()
    for col in LEDGER_COLUMNS:
        if col not in out.columns:
            out[col] = pd.NA
    out[LEDGER_COLUMNS].to_csv(path, index=False)


def _next_pick_id(df: pd.DataFrame, asof: str) -> str:
    prefix = asof.replace("-", "")
    if df.empty or "pick_id" not in df.columns:
        return f"{prefix}-001"
    existing = df[df["pick_id"].astype(str).str.startswith(prefix)]["pick_id"].tolist()
    n = len(existing) + 1
    return f"{prefix}-{n:03d}"


def append_signals(
    ledger: pd.DataFrame,
    signals: pd.DataFrame,
    *,
    placed: bool = False,
    stake: float = 0.0,
    only_with_lines: bool = False,
) -> pd.DataFrame:
    """Append scan candidates into the ledger for tracking."""
    if signals.empty:
        return ledger if not ledger.empty else _empty()

    rows = []
    now = datetime.now(tz=ET).strftime("%Y-%m-%d %H:%M:%S %Z")
    working = ledger.copy() if not ledger.empty else _empty()
    for _, sig in signals.iterrows():
        if only_with_lines and pd.isna(sig.get("line")):
            continue
        asof = str(sig.get("asof") or date.today().isoformat())
        pick_id = _next_pick_id(working, asof)
        row = {
            "pick_id": pick_id,
            "asof": asof,
            "recorded_at_et": now,
            "player": sig.get("player"),
            "team": sig.get("team"),
            "opponent": sig.get("opponent"),
            "category": sig.get("category"),
            "side": sig.get("side"),
            "line": sig.get("line"),
            "player_metric": sig.get("player_metric"),
            "player_rank": sig.get("player_rank"),
            "opp_soft_rank": sig.get("opp_soft_rank"),
            "opp_tough_rank": sig.get("opp_tough_rank"),
            "strength": sig.get("strength"),
            "reason": sig.get("reason"),
            "stake": stake if placed else 0.0,
            "placed": bool(placed),
            "actual": pd.NA,
            "result": "OPEN",
            "core_top5": bool(sig.get("core_top5")) if pd.notna(sig.get("core_top5")) else False,
            "notes": (
                f"injury: {sig.get('injury')}" if str(sig.get("injury") or "").strip() else ""
            ),
        }
        rows.append(row)
        working = pd.concat([working, pd.DataFrame([row])], ignore_index=True)

    if not rows:
        return ledger
    return working


def grade_row(side: str, line: float, actual: float) -> str:
    if pd.isna(line) or pd.isna(actual):
        return "OPEN"
    side_u = str(side).upper()
    actual_f = float(actual)
    line_f = float(line)
    if actual_f == line_f:
        return "PUSH"
    if side_u == "OVER":
        return "HIT" if actual_f > line_f else "MISS"
    if side_u == "UNDER":
        return "HIT" if actual_f < line_f else "MISS"
    return "OPEN"


def apply_results(ledger: pd.DataFrame, results: pd.DataFrame) -> pd.DataFrame:
    """Merge actuals from a results frame with columns pick_id or player+asof+category+side."""
    out = ledger.copy()
    if results.empty:
        return out

    if "pick_id" in results.columns:
        lookup = results.set_index("pick_id")["actual"].to_dict()
        for idx, row in out.iterrows():
            if row["pick_id"] in lookup:
                actual = lookup[row["pick_id"]]
                out.at[idx, "actual"] = actual
                out.at[idx, "result"] = grade_row(row["side"], row["line"], actual)
        return out

    results = results.copy()
    results["key"] = (
        results["asof"].astype(str)
        + "|"
        + results["player"].astype(str).str.casefold()
        + "|"
        + results["category"].astype(str).str.casefold()
        + "|"
        + results["side"].astype(str).str.upper()
    )
    lookup = results.set_index("key")["actual"].to_dict()
    for idx, row in out.iterrows():
        key = (
            f"{row['asof']}|{str(row['player']).casefold()}|"
            f"{str(row['category']).casefold()}|{str(row['side']).upper()}"
        )
        if key in lookup:
            actual = lookup[key]
            out.at[idx, "actual"] = actual
            out.at[idx, "result"] = grade_row(row["side"], row["line"], actual)
    return out


def summarize(ledger: pd.DataFrame) -> pd.DataFrame:
    graded = ledger[ledger["result"].isin(["HIT", "MISS", "PUSH"])].copy()
    if graded.empty:
        return pd.DataFrame(
            columns=["category", "side", "n", "hits", "misses", "pushes", "hit_rate"]
        )

    def agg(g: pd.DataFrame) -> pd.Series:
        hits = (g["result"] == "HIT").sum()
        misses = (g["result"] == "MISS").sum()
        pushes = (g["result"] == "PUSH").sum()
        decided = hits + misses
        return pd.Series(
            {
                "n": len(g),
                "hits": hits,
                "misses": misses,
                "pushes": pushes,
                "hit_rate": (hits / decided) if decided else pd.NA,
            }
        )

    return (
        graded.groupby(["category", "side"], dropna=False)
        .apply(agg, include_groups=False)
        .reset_index()
        .sort_values(["hit_rate", "n"], ascending=[False, False])
    )
