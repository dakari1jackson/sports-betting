"""Build player and team-defense rankings for each category."""

from __future__ import annotations

from typing import Iterable

import pandas as pd

from nba_mismatch.categories import Category, StrategyDefaults, metric_value


def _row_dict(row: pd.Series) -> dict:
    return {k: row[k] for k in row.index}


def qualify_players(players: pd.DataFrame, defaults: StrategyDefaults) -> pd.DataFrame:
    df = players.copy()
    df = df[df["G"].fillna(0) >= defaults.min_games]
    df = df[df["MP"].fillna(0) >= defaults.min_minutes]
    return df


def player_category_table(
    players: pd.DataFrame,
    category: Category,
    defaults: StrategyDefaults,
) -> pd.DataFrame:
    df = qualify_players(players, defaults).copy()
    values = [
        metric_value(
            _row_dict(row),
            stat=category.player_stat,
            formula=category.player_formula,
        )
        for _, row in df.iterrows()
    ]
    df["metric"] = values
    df = df.sort_values("metric", ascending=False).reset_index(drop=True)
    df["player_rank"] = df.index + 1
    df["category"] = category.name
    return df[
        [
            "category",
            "Player",
            "team_abbr",
            "G",
            "MP",
            "metric",
            "player_rank",
        ]
    ].rename(columns={"Player": "player", "team_abbr": "team"})


def team_softness_table(teams: pd.DataFrame, category: Category) -> pd.DataFrame:
    df = teams.copy()
    values = [
        metric_value(
            _row_dict(row),
            stat=category.team_opp_stat,
            formula=category.team_opp_formula,
        )
        for _, row in df.iterrows()
    ]
    df["opp_metric"] = values
    # Higher opponent-allowed value => softer matchup for overs.
    df = df.sort_values("opp_metric", ascending=False).reset_index(drop=True)
    df["soft_rank"] = df.index + 1  # 1 = softest
    df["tough_rank"] = len(df) - df.index  # 1 = toughest
    df["category"] = category.name
    return df[
        [
            "category",
            "Team",
            "team_abbr",
            "opp_metric",
            "soft_rank",
            "tough_rank",
        ]
    ].rename(columns={"Team": "team_name", "team_abbr": "team"})


def build_all_rankings(
    players: pd.DataFrame,
    teams: pd.DataFrame,
    categories: Iterable[Category],
    defaults: StrategyDefaults,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    player_frames = []
    team_frames = []
    for cat in categories:
        player_frames.append(player_category_table(players, cat, defaults))
        team_frames.append(team_softness_table(teams, cat))
    return pd.concat(player_frames, ignore_index=True), pd.concat(team_frames, ignore_index=True)
