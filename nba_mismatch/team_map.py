"""Map Basketball-Reference team names / abbreviations to ESPN abbreviations."""

from __future__ import annotations

# Canonical abbreviation used across the project (ESPN-style where possible).
BR_NAME_TO_ABBR = {
    "Atlanta Hawks": "ATL",
    "Boston Celtics": "BOS",
    "Brooklyn Nets": "BKN",
    "Charlotte Hornets": "CHA",
    "Chicago Bulls": "CHI",
    "Cleveland Cavaliers": "CLE",
    "Dallas Mavericks": "DAL",
    "Denver Nuggets": "DEN",
    "Detroit Pistons": "DET",
    "Golden State Warriors": "GS",
    "Houston Rockets": "HOU",
    "Indiana Pacers": "IND",
    "Los Angeles Clippers": "LAC",
    "Los Angeles Lakers": "LAL",
    "Memphis Grizzlies": "MEM",
    "Miami Heat": "MIA",
    "Milwaukee Bucks": "MIL",
    "Minnesota Timberwolves": "MIN",
    "New Orleans Pelicans": "NO",
    "New York Knicks": "NY",
    "Oklahoma City Thunder": "OKC",
    "Orlando Magic": "ORL",
    "Philadelphia 76ers": "PHI",
    "Phoenix Suns": "PHX",
    "Portland Trail Blazers": "POR",
    "Sacramento Kings": "SAC",
    "San Antonio Spurs": "SAS",
    "Toronto Raptors": "TOR",
    "Utah Jazz": "UTAH",
    "Washington Wizards": "WSH",
}

# Basketball-Reference player Team column often uses these codes.
BR_PLAYER_TEAM_TO_ABBR = {
    "ATL": "ATL",
    "BOS": "BOS",
    "BRK": "BKN",
    "BKN": "BKN",
    "CHO": "CHA",
    "CHA": "CHA",
    "CHI": "CHI",
    "CLE": "CLE",
    "DAL": "DAL",
    "DEN": "DEN",
    "DET": "DET",
    "GSW": "GS",
    "GS": "GS",
    "HOU": "HOU",
    "IND": "IND",
    "LAC": "LAC",
    "LAL": "LAL",
    "MEM": "MEM",
    "MIA": "MIA",
    "MIL": "MIL",
    "MIN": "MIN",
    "NOP": "NO",
    "NO": "NO",
    "NYK": "NY",
    "NY": "NY",
    "OKC": "OKC",
    "ORL": "ORL",
    "PHI": "PHI",
    "PHO": "PHX",
    "PHX": "PHX",
    "POR": "POR",
    "SAC": "SAC",
    "SAS": "SAS",
    "TOR": "TOR",
    "UTA": "UTAH",
    "UTAH": "UTAH",
    "WAS": "WSH",
    "WSH": "WSH",
    "2TM": None,
    "3TM": None,
}

ESPN_ABBR_ALIASES = {
    "GS": "GS",
    "GSW": "GS",
    "NO": "NO",
    "NOP": "NO",
    "NY": "NY",
    "NYK": "NY",
    "SA": "SAS",
    "SAS": "SAS",
    "UTAH": "UTAH",
    "UTA": "UTAH",
    "WSH": "WSH",
    "WAS": "WSH",
    "CHA": "CHA",
    "CHO": "CHA",
    "PHX": "PHX",
    "PHO": "PHX",
    "BKN": "BKN",
    "BRK": "BKN",
}


def normalize_team_abbr(value: str | None) -> str | None:
    if value is None:
        return None
    raw = str(value).strip()
    if not raw or raw.upper() in {"2TM", "3TM", "TOT"}:
        return None
    if raw in BR_NAME_TO_ABBR:
        return BR_NAME_TO_ABBR[raw]
    upper = raw.upper()
    if upper in ESPN_ABBR_ALIASES:
        return ESPN_ABBR_ALIASES[upper]
    if upper in BR_PLAYER_TEAM_TO_ABBR:
        return BR_PLAYER_TEAM_TO_ABBR[upper]
    return upper
