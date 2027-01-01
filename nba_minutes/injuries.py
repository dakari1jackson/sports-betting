"""ESPN injury feed helpers for minutes bumps."""

from __future__ import annotations

import requests

from nba_minutes.espn_gamelog import norm_name

UA = {"User-Agent": "Mozilla/5.0 (compatible; nba-minutes-usage/0.1)"}
INJURIES = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries"


def fetch_injuries() -> dict[str, dict]:
    """normalized player name -> {status, team, comment}."""
    r = requests.get(INJURIES, headers=UA, timeout=30)
    r.raise_for_status()
    out: dict[str, dict] = {}
    for team in r.json().get("injuries") or []:
        tname = team.get("displayName") or ""
        for inj in team.get("injuries") or []:
            ath = inj.get("athlete") or {}
            name = ath.get("displayName")
            if not name:
                continue
            out[norm_name(name)] = {
                "player": name,
                "team": tname,
                "status": inj.get("status") or "Unknown",
                "comment": (inj.get("shortComment") or "")[:160],
            }
    return out


# Heuristic minutes bump when a teammate is Out.
# Not a projection model — a research starting point to log and grade.
STARTER_BUMP = {
    # teammate role guess is coarse; we only bump when the Out player averaged
    # meaningful minutes. Applied to remaining slate players on that team.
}


def minutes_bump_for_team(
    team_abbr: str,
    slate_players: list[str],
    injuries: dict[str, dict],
    recent_min_by_player: dict[str, float],
) -> dict[str, float]:
    """Distribute a share of missing minutes from Out teammates.

    Rule: sum L10 avg minutes of Out players on the team (capped). Give 50% of
    that pool to the highest-minute active slate player, 30% to #2, 20% to #3.
    """
    out_pool = 0.0
    for p, meta in injuries.items():
        if meta["status"] != "Out":
            continue
        # team matching is by display name in injuries; skip fine-grain if unknown
        # Caller passes recent_min for Out players when available; else 0.
        out_pool += float(recent_min_by_player.get(p, 0.0))
    out_pool = min(out_pool, 36.0)  # don't invent a whole starter's life
    if out_pool <= 0 or not slate_players:
        return {p: 0.0 for p in slate_players}

    ranked = sorted(
        slate_players,
        key=lambda p: recent_min_by_player.get(norm_name(p), 0.0),
        reverse=True,
    )
    shares = [0.50, 0.30, 0.20]
    bumps = {p: 0.0 for p in slate_players}
    for player, share in zip(ranked, shares):
        bumps[player] = round(out_pool * share, 1)
    return bumps
