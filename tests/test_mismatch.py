from __future__ import annotations

import pandas as pd

from nba_mismatch.categories import Category, StrategyDefaults
from nba_mismatch.data_sources.espn_boxscore import actual_for
from nba_mismatch.data_sources.prizepicks import prefer_standard_lines
from nba_mismatch.ledger import append_signals, grade_row, summarize
from nba_mismatch.mismatch import generate_signals


def _cat(name: str, stat: str) -> Category:
    return Category(name=name, player_stat=stat, team_opp_stat=stat, prizepicks_names=(name,))


def test_over_signal_top_vs_soft():
    players = pd.DataFrame(
        [
            {"Player": "Ace Rebounder", "team_abbr": "LAL", "G": 20, "MP": 30, "ORB": 4.5},
            {"Player": "Bench Guy", "team_abbr": "BOS", "G": 20, "MP": 22, "ORB": 0.2},
            {"Player": "Mid", "team_abbr": "CHI", "G": 20, "MP": 25, "ORB": 1.0},
            {"Player": "Mid2", "team_abbr": "MIA", "G": 20, "MP": 25, "ORB": 0.9},
            {"Player": "Mid3", "team_abbr": "NY", "G": 20, "MP": 25, "ORB": 0.8},
            {"Player": "Mid4", "team_abbr": "PHI", "G": 20, "MP": 25, "ORB": 0.7},
        ]
    )
    teams = pd.DataFrame(
        [
            {"Team": "Soft Board Team", "team_abbr": "ORL", "ORB": 14.0},
            {"Team": "Tough Board Team", "team_abbr": "MIN", "ORB": 8.0},
            {"Team": "A", "team_abbr": "ATL", "ORB": 11.0},
            {"Team": "B", "team_abbr": "BKN", "ORB": 10.5},
            {"Team": "C", "team_abbr": "CHA", "ORB": 10.0},
            {"Team": "D", "team_abbr": "CLE", "ORB": 9.5},
        ]
    )
    slate = pd.DataFrame(
        [
            {"home": "LAL", "away": "ORL"},
            {"home": "BOS", "away": "MIN"},
        ]
    )
    defaults = StrategyDefaults(
        top_n_players=1,
        bottom_n_players=1,
        soft_n_teams=1,
        tough_n_teams=1,
        min_games=5,
        min_minutes=10,
    )
    cats = {"Offensive Rebounds": _cat("Offensive Rebounds", "ORB")}
    signals = generate_signals(players, teams, slate, cats, defaults)
    assert len(signals) == 2
    over = signals[signals["side"] == "OVER"].iloc[0]
    under = signals[signals["side"] == "UNDER"].iloc[0]
    assert over["player"] == "Ace Rebounder"
    assert over["opponent"] == "ORL"
    assert under["player"] == "Bench Guy"
    assert under["opponent"] == "MIN"


def test_prefer_standard_lines():
    board = pd.DataFrame(
        [
            {"player": "A", "category": "Points", "line": 20.5, "odds_type": "demon"},
            {"player": "A", "category": "Points", "line": 24.5, "odds_type": "standard"},
            {"player": "B", "category": "Assists", "line": 5.5, "odds_type": "goblin"},
        ]
    )
    out = prefer_standard_lines(board)
    assert len(out) == 2
    a = out[out["player"] == "A"].iloc[0]
    assert a["odds_type"] == "standard"
    assert a["line"] == 24.5


def test_grade_and_summary():
    assert grade_row("OVER", 10.5, 12) == "HIT"
    assert grade_row("OVER", 10.5, 9) == "MISS"
    assert grade_row("UNDER", 10.5, 9) == "HIT"
    assert grade_row("OVER", 10.5, 10.5) == "PUSH"

    ledger = append_signals(
        pd.DataFrame(),
        pd.DataFrame(
            [
                {
                    "asof": "2026-12-11",
                    "player": "A",
                    "team": "LAL",
                    "opponent": "ORL",
                    "category": "Points",
                    "side": "OVER",
                    "line": 20.5,
                    "player_metric": 25,
                    "player_rank": 1,
                    "opp_soft_rank": 1,
                    "opp_tough_rank": 30,
                    "strength": 10,
                    "reason": "top_player_vs_soft_defense",
                }
            ]
        ),
    )
    ledger.loc[0, "actual"] = 22
    ledger.loc[0, "result"] = grade_row("OVER", 20.5, 22)
    summary = summarize(ledger)
    assert summary.iloc[0]["hits"] == 1


def test_actual_for_matches_accented_names():
    lines = pd.DataFrame(
        [
            {
                "player": "Nikola Jokic",
                "MP": 34,
                "PTS": 30,
                "REB": 10,
                "AST": 8,
                "STL": 1,
                "BLK": 1,
                "TOV": 3,
            }
        ]
    )
    assert actual_for(lines, "Nikola Jokić", "Points") == 30.0
    assert actual_for(lines, "Nikola Jokic", "Fantasy Score") == 57.0
