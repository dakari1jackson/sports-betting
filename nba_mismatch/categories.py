"""Load and resolve PrizePicks-style NBA categories."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "config" / "categories.yaml"


@dataclass(frozen=True)
class Category:
    name: str
    player_stat: str | list[str] | None = None
    team_opp_stat: str | list[str] | None = None
    player_formula: str | None = None
    team_opp_formula: str | None = None
    prizepicks_names: tuple[str, ...] = ()

    def aliases(self) -> set[str]:
        names = {self.name, *self.prizepicks_names}
        return {n.casefold() for n in names}


@dataclass(frozen=True)
class StrategyDefaults:
    top_n_players: int = 5
    bottom_n_players: int = 5
    soft_n_teams: int = 5
    tough_n_teams: int = 5
    min_games: int = 8
    min_minutes: float = 18.0


def load_config(path: Path | None = None) -> tuple[StrategyDefaults, dict[str, Category]]:
    cfg_path = path or DEFAULT_CONFIG
    raw = yaml.safe_load(cfg_path.read_text())
    defaults = StrategyDefaults(**raw.get("defaults", {}))
    categories: dict[str, Category] = {}
    for name, body in (raw.get("categories") or {}).items():
        categories[name] = Category(
            name=name,
            player_stat=body.get("player_stat"),
            team_opp_stat=body.get("team_opp_stat"),
            player_formula=body.get("player_formula"),
            team_opp_formula=body.get("team_opp_formula"),
            prizepicks_names=tuple(body.get("prizepicks_names") or []),
        )
    return defaults, categories


def resolve_category(name: str, categories: dict[str, Category]) -> Category | None:
    key = name.casefold().strip()
    for cat in categories.values():
        if key in cat.aliases():
            return cat
    return None


def eval_formula(formula: str, row: dict[str, Any]) -> float:
    """Evaluate a simple arithmetic formula against a stats row."""
    allowed = {k: float(v) for k, v in row.items() if isinstance(v, (int, float))}
    return float(eval(formula, {"__builtins__": {}}, allowed))  # noqa: S307 — intentional tiny DSL


def metric_value(
    row: dict[str, Any],
    *,
    stat: str | list[str] | None,
    formula: str | None,
) -> float:
    if formula:
        return eval_formula(formula, row)
    if stat is None:
        raise ValueError("category missing stat definition")
    if isinstance(stat, list):
        return float(sum(float(row[s]) for s in stat))
    return float(row[stat])
