"""Core mismatch strategy: elite producers vs soft defenses (overs),
weak producers vs tough defenses (unders)."""

from __future__ import annotations

from datetime import date

import pandas as pd

from nba_mismatch.categories import StrategyDefaults
from nba_mismatch.data_sources.espn_schedule import opponent_map
from nba_mismatch.rankings import build_all_rankings

CORE_N = 5  # original strict rule: top/bottom 5 players vs soft/tough 5 teams


def generate_signals(
    players: pd.DataFrame,
    teams: pd.DataFrame,
    slate: pd.DataFrame,
    categories: dict,
    defaults: StrategyDefaults,
    *,
    asof: date | None = None,
) -> pd.DataFrame:
    player_ranks, team_ranks = build_all_rankings(
        players, teams, categories.values(), defaults
    )
    opp = opponent_map(slate)
    playing = set(opp.keys())

    rows: list[dict] = []
    for cat_name, cat in categories.items():
        pr = player_ranks[player_ranks["category"] == cat_name].copy()
        tr = team_ranks[team_ranks["category"] == cat_name].copy()
        soft_teams = set(tr.nsmallest(defaults.soft_n_teams, "soft_rank")["team"])
        tough_teams = set(tr.nsmallest(defaults.tough_n_teams, "tough_rank")["team"])

        top = pr[pr["player_rank"] <= defaults.top_n_players]
        # Bottom among qualified = highest rank numbers.
        bottom = pr.sort_values("player_rank", ascending=False).head(defaults.bottom_n_players)

        team_lookup = tr.set_index("team")
        pool = int(pr["player_rank"].max()) if not pr.empty else 0

        for _, prow in top.iterrows():
            if prow["team"] not in playing:
                continue
            opponent = opp[prow["team"]]
            if opponent not in soft_teams:
                continue
            opp_row = team_lookup.loc[opponent]
            row = _signal_row(
                asof=asof,
                side="OVER",
                reason="top_player_vs_soft_defense",
                prow=prow,
                opponent=opponent,
                opp_row=opp_row,
                defaults=defaults,
            )
            row["core_top5"] = bool(
                prow["player_rank"] <= CORE_N and opp_row["soft_rank"] <= CORE_N
            )
            rows.append(row)

        for _, prow in bottom.iterrows():
            if prow["team"] not in playing:
                continue
            opponent = opp[prow["team"]]
            if opponent not in tough_teams:
                continue
            opp_row = team_lookup.loc[opponent]
            row = _signal_row(
                asof=asof,
                side="UNDER",
                reason="bottom_player_vs_tough_defense",
                prow=prow,
                opponent=opponent,
                opp_row=opp_row,
                defaults=defaults,
            )
            row["core_top5"] = bool(
                prow["player_rank"] > pool - CORE_N and opp_row["tough_rank"] <= CORE_N
            )
            rows.append(row)

    signals = pd.DataFrame(rows)
    if signals.empty:
        return signals
    return signals.sort_values(
        ["category", "side", "player_rank", "opp_soft_rank"]
    ).reset_index(drop=True)


def _signal_row(
    *,
    asof: date | None,
    side: str,
    reason: str,
    prow: pd.Series,
    opponent: str,
    opp_row: pd.Series,
    defaults: StrategyDefaults,
) -> dict:
    # Strength: closer to rank 1 on both sides is stronger.
    if side == "OVER":
        strength = (defaults.top_n_players + 1 - prow["player_rank"]) + (
            defaults.soft_n_teams + 1 - opp_row["soft_rank"]
        )
    else:
        # bottom player_rank is large; invert relative to pool size via soft/tough ranks.
        strength = (defaults.bottom_n_players) + (
            defaults.tough_n_teams + 1 - opp_row["tough_rank"]
        )
    return {
        "asof": asof.isoformat() if asof else None,
        "category": prow["category"],
        "side": side,
        "reason": reason,
        "player": prow["player"],
        "team": prow["team"],
        "opponent": opponent,
        "player_metric": round(float(prow["metric"]), 3),
        "player_rank": int(prow["player_rank"]),
        "opp_metric_allowed": round(float(opp_row["opp_metric"]), 3),
        "opp_soft_rank": int(opp_row["soft_rank"]),
        "opp_tough_rank": int(opp_row["tough_rank"]),
        "strength": float(strength),
        "status": "candidate",  # not yet placed / tracked
    }


def _line_key(name: object) -> str:
    import unicodedata

    text = unicodedata.normalize("NFKD", str(name))
    text = "".join(c for c in text if not unicodedata.combining(c))
    return text.casefold().replace(".", "").replace("'", "").replace("-", " ").strip()


def attach_prizepicks_lines(signals: pd.DataFrame, board: pd.DataFrame) -> pd.DataFrame:
    """Left-join resolved PrizePicks lines onto mismatch candidates."""
    if signals.empty:
        return signals
    if board is None or board.empty:
        out = signals.copy()
        out["line"] = pd.NA
        out["board_category"] = pd.NA
        out["odds_type"] = pd.NA
        return out

    from nba_mismatch.data_sources.prizepicks import prefer_standard_lines

    b = prefer_standard_lines(board.copy())
    if "category_resolved" not in b.columns:
        b["category_resolved"] = b["category"]
    b = b[b["category_resolved"].notna()].copy()
    b["player_key"] = b["player"].map(_line_key)
    s = signals.copy()
    s["player_key"] = s["player"].map(_line_key)
    keep = ["player_key", "category_resolved", "line", "category"]
    if "odds_type" in b.columns:
        keep.append("odds_type")
    merged = s.merge(
        b[keep].rename(
            columns={"category": "board_category", "category_resolved": "category"}
        ),
        on=["player_key", "category"],
        how="left",
    )
    return merged.drop(columns=["player_key"])
