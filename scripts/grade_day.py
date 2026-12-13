#!/usr/bin/env python3
"""Grade every ledger pick for a slate date from ESPN box scores.

Picks with a real book line are graded into `result` as usual. Picks without a
line are graded against a proxy line (season average rounded to the nearest 0.5,
floor 0.5) into `proxy_result`, so we can judge whether the *idea* worked before
finding a book that offers it. Players with no box-score row are marked VOID.

Usage:
  python scripts/grade_day.py --asof 2026-12-11
  python scripts/grade_day.py --asof 2026-12-11 --dry-run
"""

from __future__ import annotations

import argparse
import sys
import unicodedata
from datetime import date
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nba_mismatch.ledger import default_ledger_path, grade_row, load_ledger, save_ledger

UA = "Mozilla/5.0 (compatible; nba-mismatch-scanner/0.1)"
BASE = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"


def norm(name: str) -> str:
    s = unicodedata.normalize("NFKD", str(name))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return s.casefold().replace(".", "").replace("'", "").replace("-", " ").strip()


def get(url: str, **params) -> dict:
    r = requests.get(url, params=params, headers={"User-Agent": UA}, timeout=30)
    r.raise_for_status()
    return r.json()


def fetch_box_stats(asof: date) -> dict[str, dict[str, float]]:
    board = get(f"{BASE}/scoreboard", dates=asof.strftime("%Y%m%d"))
    stats: dict[str, dict[str, float]] = {}
    for ev in board.get("events", []):
        if ev["status"]["type"]["state"] != "post":
            print(f"skip {ev['name']}: not final ({ev['status']['type']['description']})")
            continue
        summ = get(f"{BASE}/summary", event=ev["id"])
        for team in summ["boxscore"]["players"]:
            block = team["statistics"][0]
            labels = block["labels"]
            for ath in block["athletes"]:
                if not ath["stats"]:
                    continue
                r = dict(zip(labels, ath["stats"]))
                fgm, fga = map(int, r["FG"].split("-"))
                tpm, tpa = map(int, r["3PT"].split("-"))
                ftm, fta = map(int, r["FT"].split("-"))
                o = {
                    "MIN": float(r["MIN"]), "PTS": float(r["PTS"]), "REB": float(r["REB"]),
                    "AST": float(r["AST"]), "TO": float(r["TO"]), "STL": float(r["STL"]),
                    "BLK": float(r["BLK"]), "OREB": float(r["OREB"]), "DREB": float(r["DREB"]),
                    "PF": float(r["PF"]), "FGM": fgm, "FGA": fga, "3PM": tpm, "3PA": tpa,
                    "FTM": ftm, "FTA": fta,
                }
                stats[norm(ath["athlete"]["displayName"])] = o
    return stats


def stat_value(o: dict[str, float], category: str) -> float | None:
    m = {
        "Points": o["PTS"], "Rebounds": o["REB"], "Assists": o["AST"], "3-PT Made": o["3PM"],
        "Blocked Shots": o["BLK"], "Steals": o["STL"], "Turnovers": o["TO"],
        "Offensive Rebounds": o["OREB"], "Defensive Rebounds": o["DREB"],
        "Free Throws Made": o["FTM"], "Free Throws Attempted": o["FTA"],
        "FG Attempted": o["FGA"], "FG Made": o["FGM"], "Two Pointers Made": o["FGM"] - o["3PM"],
        "3-PT Attempted": o["3PA"], "Personal Fouls": o["PF"], "Minutes Played": o["MIN"],
        "Pts+Rebs": o["PTS"] + o["REB"], "Pts+Asts": o["PTS"] + o["AST"],
        "Rebs+Asts": o["REB"] + o["AST"], "Blks+Stls": o["BLK"] + o["STL"],
        "Pts+Rebs+Asts": o["PTS"] + o["REB"] + o["AST"],
        "Fantasy Score": o["PTS"] + 1.2 * o["REB"] + 1.5 * o["AST"] + 3 * o["BLK"]
        + 3 * o["STL"] - o["TO"],
    }
    return m.get(category)


def proxy_line(metric: float) -> float:
    return max(0.5, round(float(metric) * 2) / 2)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--asof", required=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--ledger")
    args = ap.parse_args()
    asof = date.fromisoformat(args.asof)

    ledger_path = Path(args.ledger) if args.ledger else default_ledger_path(ROOT)
    ledger = load_ledger(ledger_path)
    for col in ("notes", "result", "proxy_result"):
        ledger[col] = ledger[col].astype(object)
    stats = fetch_box_stats(asof)
    print(f"box-score players={len(stats)}")

    day = ledger["asof"].astype(str) == asof.isoformat()
    for idx in ledger[day].index:
        row = ledger.loc[idx]
        o = stats.get(norm(row["player"]))
        if o is None:
            ledger.at[idx, "result"] = "VOID"
            ledger.at[idx, "proxy_result"] = "VOID"
            ledger.at[idx, "notes"] = "no box-score row (DNP/inactive)"
            continue
        actual = stat_value(o, row["category"])
        if actual is None:
            continue
        ledger.at[idx, "actual"] = round(actual, 2)
        if pd.notna(row["line"]):
            ledger.at[idx, "result"] = grade_row(row["side"], row["line"], actual)
        pl = proxy_line(row["player_metric"])
        ledger.at[idx, "proxy_line"] = pl
        ledger.at[idx, "proxy_result"] = grade_row(row["side"], pl, actual)

    g = ledger[day]
    cols = ["pick_id", "player", "category", "side", "line", "proxy_line", "actual", "result", "proxy_result"]
    print(g[cols].to_string(index=False))
    done = g[g["proxy_result"].isin(["HIT", "MISS"])]
    print(
        f"\nproxy: {(done['proxy_result'] == 'HIT').sum()} HIT / "
        f"{(done['proxy_result'] == 'MISS').sum()} MISS of {len(done)} graded"
    )
    if args.dry_run:
        print("dry-run: ledger not saved")
    else:
        save_ledger(ledger, ledger_path)
        print(f"saved {ledger_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
