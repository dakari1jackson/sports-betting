#!/usr/bin/env python3
"""Build tonight's paper shortlist from a morning-scan CSV.

Hypothesis filter (Dec 15 working rule):
  - Lined OVER only
  - Rank gate: core_top5 OR (player_rank <= 10 AND opp_soft_rank <= 5)
  - Form gate: cleared the PrizePicks line in at least --min-hits of last --lookback games
  - Players ESPN lists as Out are already dropped by morning_scan; Day-To-Day kept + flagged

Usage:
  python scripts/shortlist_plays.py --scan data/scans/scan_2026-12-15.csv
"""

from __future__ import annotations

import argparse
import sys
import unicodedata
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from grade_day import stat_value  # noqa: E402

UA = {"User-Agent": "Mozilla/5.0 (compatible; nba-mismatch-scanner/0.1)"}
SEARCH = "https://site.web.api.espn.com/apis/common/v3/search"
GAMELOG = "https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba/athletes/{id}/gamelog"


def norm(name: str) -> str:
    s = unicodedata.normalize("NFKD", str(name))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return s.casefold().replace(".", "").replace("'", "").replace("-", " ").strip()


def player_id(name: str) -> str:
    r = requests.get(
        SEARCH,
        params={"query": name, "limit": 5, "type": "player", "sport": "basketball", "league": "nba"},
        headers=UA,
        timeout=30,
    )
    r.raise_for_status()
    items = r.json().get("items") or []
    target = norm(name)
    for it in items:
        if norm(it.get("displayName") or it.get("name") or "") == target:
            return str(it["id"])
    if not items:
        raise LookupError(f"no ESPN player for {name}")
    return str(items[0]["id"])


def recent_stats(name: str, lookback: int) -> list[dict[str, float]]:
    pid = player_id(name)
    g = requests.get(GAMELOG.format(id=pid), headers=UA, timeout=30).json()
    names = g["names"]
    events_meta = g.get("events") or {}
    rows: list[tuple[str, dict]] = []
    for st in g.get("seasonTypes") or []:
        if "Regular" not in st.get("displayName", ""):
            continue
        for cat in st.get("categories") or []:
            for ev in cat.get("events") or []:
                meta = events_meta.get(str(ev["eventId"]), {})
                rows.append((meta.get("gameDate", ""), dict(zip(names, ev["stats"]))))
    rows.sort(key=lambda x: x[0], reverse=True)

    out: list[dict[str, float]] = []
    for _, r in rows[:lookback]:
        def pair(key: str) -> tuple[int, int]:
            a, b = r[key].split("-")
            return int(a), int(b)

        fgm, fga = pair("fieldGoalsMade-fieldGoalsAttempted")
        tpm, tpa = pair("threePointFieldGoalsMade-threePointFieldGoalsAttempted")
        ftm, fta = pair("freeThrowsMade-freeThrowsAttempted")
        out.append(
            {
                "MIN": float(r["minutes"]),
                "PTS": float(r["points"]),
                "REB": float(r["totalRebounds"]),
                "AST": float(r["assists"]),
                "TO": float(r["turnovers"]),
                "STL": float(r["steals"]),
                "BLK": float(r["blocks"]),
                "OREB": float("nan"),
                "DREB": float("nan"),
                "PF": float(r["fouls"]),
                "FGM": fgm,
                "FGA": fga,
                "3PM": tpm,
                "3PA": tpa,
                "FTM": ftm,
                "FTA": fta,
            }
        )
    return out


def rank_gate(row: pd.Series) -> bool:
    if bool(row.get("core_top5")):
        return True
    return int(row["player_rank"]) <= 10 and int(row["opp_soft_rank"]) <= 5


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Shortlist lined OVER plays")
    p.add_argument("--scan", required=True, help="scan_YYYY-MM-DD.csv from morning_scan")
    p.add_argument("--lookback", type=int, default=10)
    p.add_argument("--min-hits", type=int, default=7)
    p.add_argument("--out", help="optional CSV path for shortlist")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    scan = pd.read_csv(args.scan)
    lined = scan[scan["line"].notna() & (scan["side"] == "OVER")].copy()
    gated = lined[lined.apply(rank_gate, axis=1)].copy()
    print(
        f"scan={args.scan} lined_overs={len(lined)} "
        f"rank_gate={len(gated)} (core_top5 OR top10/soft5)"
    )
    if gated.empty:
        print("No candidates after rank gate.")
        return 0

    cache: dict[str, list[dict[str, float]]] = {}
    rows = []
    for _, r in gated.iterrows():
        if r["category"] in ("Offensive Rebounds", "Defensive Rebounds"):
            # ESPN public gamelog omits OREB/DREB; cannot form-check.
            form_note = "no OREB/DREB in ESPN gamelog"
            hits = None
            l10 = None
            passes = False
        else:
            form_note = ""
            try:
                if r["player"] not in cache:
                    cache[r["player"]] = recent_stats(r["player"], args.lookback)
                games = cache[r["player"]]
                vals = [stat_value(g, r["category"]) for g in games]
                vals = [v for v in vals if v is not None]
                hits = sum(1 for v in vals if v > float(r["line"]))
                l10 = round(sum(vals) / len(vals), 1) if vals else None
                passes = hits is not None and hits >= args.min_hits and len(vals) >= args.min_hits
            except Exception as exc:  # noqa: BLE001
                form_note = f"form error: {exc}"
                hits = None
                l10 = None
                passes = False
        rows.append(
            {
                "asof": r.get("asof"),
                "player": r["player"],
                "team": r["team"],
                "opponent": r["opponent"],
                "category": r["category"],
                "side": r["side"],
                "line": r["line"],
                "player_metric": r["player_metric"],
                "player_rank": r["player_rank"],
                "opp_soft_rank": r["opp_soft_rank"],
                "core_top5": bool(r.get("core_top5")),
                "injury": r.get("injury") or "",
                "l10_avg": l10,
                "l10_hits": None if hits is None else f"{hits}/{args.lookback}",
                "form_pass": passes,
                "notes": form_note,
            }
        )

    out = pd.DataFrame(rows)
    plays = out[out["form_pass"]].sort_values(
        ["core_top5", "player_rank", "opp_soft_rank"], ascending=[False, True, True]
    )
    watch = out[~out["form_pass"]]
    print("\nPLAYS (rank + form):")
    if plays.empty:
        print("  (none)")
    else:
        print(plays.to_string(index=False))
    print("\nRANK-GATE but failed form / missing form:")
    if watch.empty:
        print("  (none)")
    else:
        print(watch.to_string(index=False))

    out_path = Path(args.out) if args.out else Path(args.scan).with_name(
        Path(args.scan).stem.replace("scan_", "shortlist_") + ".csv"
    )
    plays.to_csv(out_path, index=False)
    print(f"\nwrote {out_path} rows={len(plays)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
