#!/usr/bin/env python3
"""Save NBA player-prop and game-total snapshots from reachable books.

Writes CSVs under data/books/. A failed book is logged and skipped.
Does not grade cards and does not touch the minutes or mismatch ledgers.

Usage:
  python3 scripts/fetch_books.py --asof 2026-12-23
"""

from __future__ import annotations

import argparse
import csv
import json
import urllib.request
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
ET = ZoneInfo("America/New_York")
UA = "Mozilla/5.0 (compatible; nba-book-snapshot/0.1)"
FIELDS = [
    "captured_at_et",
    "asof",
    "book",
    "market",
    "event",
    "player",
    "side",
    "line",
    "price",
    "open_line",
    "open_price",
]


def get_json(url: str, referer: str | None = None):
    headers = {"User-Agent": UA, "Accept": "application/json"}
    if referer:
        headers["Referer"] = referer
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=40) as resp:
        return json.loads(resp.read())


def tip_date(iso: str) -> str | None:
    if not iso:
        return None
    raw = iso.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(raw).astimezone(ET).date().isoformat()
    except ValueError:
        return None


def main_line(pairs: list[tuple[float, str, str]]) -> tuple[float, str, str] | None:
    """Prefer the over/under pair whose prices sit closest to even."""
    if not pairs:
        return None

    def score(item):
        _line, over, under = item
        try:
            return abs(abs(int(over)) - 110) + abs(abs(int(under)) - 110)
        except (TypeError, ValueError):
            return 9999

    return min(pairs, key=score)


def pinnacle_rows(asof: str, captured: str) -> list[dict]:
    matchups = get_json(
        "https://guest.api.arcadia.pinnacle.com/0.1/sports/4/matchups?withSpecials=true",
        referer="https://www.pinnacle.com/",
    )
    games = {
        m["id"]: m
        for m in matchups
        if (m.get("league") or {}).get("name") == "NBA" and m.get("type") == "matchup"
    }
    rows = []
    for game in games.values():
        if tip_date(game.get("startTime") or "") != asof:
            continue
        names = " @ ".join(p.get("name", "") for p in game.get("participants") or [])
        try:
            markets = get_json(
                f"https://guest.api.arcadia.pinnacle.com/0.1/matchups/{game['id']}/markets/straight",
                referer="https://www.pinnacle.com/",
            )
        except Exception:
            markets = []
        for mk in markets:
            if mk.get("type") != "total" or mk.get("period") != 0:
                continue
            prices = mk.get("prices") or []
            line = next((p.get("points") for p in prices if p.get("points") is not None), None)
            for p in prices:
                rows.append(
                    {
                        "captured_at_et": captured,
                        "asof": asof,
                        "book": "Pinnacle",
                        "market": "game_total",
                        "event": names,
                        "player": "",
                        "side": p.get("designation") or "",
                        "line": line,
                        "price": p.get("price"),
                        "open_line": "",
                        "open_price": "",
                    }
                )
    for spec in matchups:
        if spec.get("type") != "special":
            continue
        if (spec.get("league") or {}).get("name") != "NBA":
            continue
        parent = spec.get("parentId") or (spec.get("parent") or {}).get("id")
        game = games.get(parent)
        if not game or tip_date(game.get("startTime") or "") != asof:
            continue
        info = spec.get("special") or {}
        if info.get("category") != "Player Props":
            continue
        try:
            markets = get_json(
                f"https://guest.api.arcadia.pinnacle.com/0.1/matchups/{spec['id']}/markets/straight",
                referer="https://www.pinnacle.com/",
            )
        except Exception:
            continue
        parts = {p.get("id"): p.get("name") for p in spec.get("participants") or []}
        event = " @ ".join(p.get("name", "") for p in game.get("participants") or [])
        for mk in markets:
            if mk.get("type") != "total":
                continue
            prices = mk.get("prices") or []
            line = next((p.get("points") for p in prices if p.get("points") is not None), None)
            for p in prices:
                rows.append(
                    {
                        "captured_at_et": captured,
                        "asof": asof,
                        "book": "Pinnacle",
                        "market": info.get("description") or spec.get("units") or "prop",
                        "event": event,
                        "player": info.get("description") or "",
                        "side": parts.get(p.get("participantId"), ""),
                        "line": line,
                        "price": p.get("price"),
                        "open_line": "",
                        "open_price": "",
                    }
                )
    return rows


def fanduel_rows(asof: str, captured: str) -> list[dict]:
    page = get_json(
        "https://sbapi.nj.sportsbook.fanduel.com/api/content-managed-page"
        "?page=CUSTOM&customPageId=nba&pbHorizontal=false&_ak=FhMFpcPWXMeyZxOx"
        "&timezone=America%2FNew_York"
    )
    events = (page.get("attachments") or {}).get("events") or {}
    rows = []
    tabs = ["player-points", "player-rebounds", "player-assists", "player-threes"]
    for event in events.values():
        if tip_date(event.get("openDate") or "") != asof:
            continue
        name = event.get("name") or ""
        # FanDuel's NBA page also lists novelty games with roster nicknames in parentheses.
        if "@" not in name or "(" in name:
            continue
        eid = event.get("eventId")
        # Game total from the default event page.
        try:
            base = get_json(
                f"https://sbapi.nj.sportsbook.fanduel.com/api/event-page?_ak=FhMFpcPWXMeyZxOx&eventId={eid}"
            )
        except Exception:
            base = {}
        for mk in ((base.get("attachments") or {}).get("markets") or {}).values():
            if mk.get("marketName") != "Total Points":
                continue
            for runner in mk.get("runners") or []:
                odds = ((runner.get("winRunnerOdds") or {}).get("americanDisplayOdds") or {})
                rows.append(
                    {
                        "captured_at_et": captured,
                        "asof": asof,
                        "book": "FanDuel",
                        "market": "game_total",
                        "event": name,
                        "player": "",
                        "side": runner.get("runnerName") or "",
                        "line": runner.get("handicap"),
                        "price": odds.get("americanOdds"),
                        "open_line": "",
                        "open_price": "",
                    }
                )
        for tab in tabs:
            try:
                tab_page = get_json(
                    "https://sbapi.nj.sportsbook.fanduel.com/api/event-page"
                    f"?_ak=FhMFpcPWXMeyZxOx&eventId={eid}&tab={tab}"
                )
            except Exception:
                continue
            for mk in ((tab_page.get("attachments") or {}).get("markets") or {}).values():
                mname = mk.get("marketName") or ""
                if " - " not in mname or mname.endswith("Alt Points") or "Alt " in mname:
                    continue
                if not any(mname.endswith(suf) for suf in (" - Points", " - Rebounds", " - Assists", " - Threes")):
                    continue
                player = mname.split(" - ")[0]
                for runner in mk.get("runners") or []:
                    odds = ((runner.get("winRunnerOdds") or {}).get("americanDisplayOdds") or {})
                    side = "Over" if "Over" in (runner.get("runnerName") or "") else "Under"
                    rows.append(
                        {
                            "captured_at_et": captured,
                            "asof": asof,
                            "book": "FanDuel",
                            "market": mname,
                            "event": name,
                            "player": player,
                            "side": side,
                            "line": runner.get("handicap"),
                            "price": odds.get("americanOdds"),
                            "open_line": "",
                            "open_price": "",
                        }
                    )
    return rows


def bovada_rows(asof: str, captured: str) -> list[dict]:
    board = get_json(
        "https://www.bovada.lv/services/sports/event/coupon/events/A/description/basketball/nba"
        "?marketFilterId=def&preMatchOnly=true&lang=en"
    )
    rows = []
    for group in board:
        for event in group.get("events") or []:
            if tip_date_ms(event.get("startTime")) != asof:
                continue
            link = event.get("link")
            if not link:
                continue
            try:
                detail = get_json(
                    "https://www.bovada.lv/services/sports/event/coupon/events/A/description"
                    f"{link}?marketFilterId=player-props&preMatchOnly=true&lang=en"
                )
            except Exception:
                continue
            ev = detail[0]["events"][0]
            name = ev.get("description") or ""
            for dg in ev.get("displayGroups") or []:
                if dg.get("description") == "Game Lines":
                    for mk in dg.get("markets") or []:
                        if mk.get("description") != "Total":
                            continue
                        for outcome in mk.get("outcomes") or []:
                            price = outcome.get("price") or {}
                            rows.append(
                                {
                                    "captured_at_et": captured,
                                    "asof": asof,
                                    "book": "Bovada",
                                    "market": "game_total",
                                    "event": name,
                                    "player": "",
                                    "side": outcome.get("description") or "",
                                    "line": price.get("handicap"),
                                    "price": price.get("american"),
                                    "open_line": "",
                                    "open_price": "",
                                }
                            )
                if dg.get("description") not in {
                    "Player Points",
                    "Player Rebounds",
                    "Assists & Threes",
                    "Player Combos",
                }:
                    continue
                for mk in dg.get("markets") or []:
                    pairs: dict[str, dict] = {}
                    for outcome in mk.get("outcomes") or []:
                        price = outcome.get("price") or {}
                        handicap = str(price.get("handicap") or "")
                        side = outcome.get("description") or ""
                        pairs.setdefault(handicap, {})[side] = price.get("american")
                    scored = []
                    for handicap, sides in pairs.items():
                        if "Over" in sides and "Under" in sides:
                            try:
                                scored.append((float(handicap), str(sides["Over"]), str(sides["Under"])))
                            except ValueError:
                                continue
                    chosen = main_line(scored)
                    if not chosen:
                        continue
                    line, over, under = chosen
                    player = mk.get("description") or ""
                    for side, price in (("Over", over), ("Under", under)):
                        rows.append(
                            {
                                "captured_at_et": captured,
                                "asof": asof,
                                "book": "Bovada",
                                "market": mk.get("description") or "",
                                "event": name,
                                "player": player,
                                "side": side,
                                "line": line,
                                "price": price,
                                "open_line": "",
                                "open_price": "",
                            }
                        )
    return rows


def tip_date_ms(value) -> str | None:
    try:
        ms = int(value)
    except (TypeError, ValueError):
        return None
    return datetime.fromtimestamp(ms / 1000, tz=ET).date().isoformat()


def draftkings_via_espn(asof: str, captured: str) -> list[dict]:
    """DraftKings game totals and prices, including ESPN's open and close fields.

    The DraftKings player-prop board returned 403 from this environment.
    """
    board = get_json(
        "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard"
        f"?dates={asof.replace('-', '')}"
    )
    rows = []
    for event in board.get("events") or []:
        comp = (event.get("competitions") or [{}])[0]
        odds_list = comp.get("odds") or []
        if not odds_list:
            continue
        odds = odds_list[0]
        total = odds.get("total") or {}
        for side_key, side in (("over", "Over"), ("under", "Under")):
            close = (total.get(side_key) or {}).get("close") or {}
            opened = (total.get(side_key) or {}).get("open") or {}
            rows.append(
                {
                    "captured_at_et": captured,
                    "asof": asof,
                    "book": "DraftKings via ESPN",
                    "market": "game_total",
                    "event": event.get("name") or "",
                    "player": "",
                    "side": side,
                    "line": odds.get("overUnder"),
                    "price": close.get("odds"),
                    "open_line": opened.get("line"),
                    "open_price": opened.get("odds"),
                }
            )
    return rows


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def snapshot(asof: str) -> Path:
    captured = datetime.now(tz=ET).strftime("%Y-%m-%d %H:%M:%S %Z")
    stamp = datetime.now(tz=ET).strftime("%H%M")
    out_dir = ROOT / "data" / "books"
    all_rows: list[dict] = []
    sources = [
        ("pinnacle", pinnacle_rows),
        ("fanduel", fanduel_rows),
        ("bovada", bovada_rows),
        ("draftkings_espn", draftkings_via_espn),
    ]
    summary = []
    for name, fn in sources:
        try:
            rows = fn(asof, captured)
        except Exception as exc:  # noqa: BLE001
            summary.append(f"{name}: FAILED {exc}")
            continue
        write_csv(out_dir / f"{name}_{asof}_{stamp}.csv", rows)
        all_rows.extend(rows)
        summary.append(f"{name}: {len(rows)} rows")
    write_csv(out_dir / f"all_{asof}_{stamp}.csv", all_rows)
    note = out_dir / f"README_{asof}.md"
    note.write_text(
        f"# Book snapshot {asof}\n\nCaptured {captured}.\n\n"
        + "\n".join(f"- {line}" for line in summary)
        + "\n\nMissing from this environment: DraftKings player props (403), "
        "BetOnline (403), Circa odds API (site only), The Odds API (no key).\n",
        encoding="utf-8",
    )
    print("book snapshot", "; ".join(summary))
    return out_dir


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--asof", required=True)
    args = parser.parse_args()
    date.fromisoformat(args.asof)
    snapshot(args.asof)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
