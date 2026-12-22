from typing import TypedDict

MATCHES_COLLECTION = "matches"
BALLS_COLLECTION = "balls"
OVERS_COLLECTION = "overs"
JOBS_COLLECTION = "jobs"


class PlayerInfo(TypedDict):
    id: str
    name: str
    shortName: str
    role: str
    canBowl: bool


class TeamInfo(TypedDict):
    id: str
    name: str
    shortName: str
    players: list[PlayerInfo]


# Fixed fictional rosters for the clearly labeled simulated T20 match.
SIMULATED_TEAM_A: TeamInfo = {
    "id": "IND",
    "name": "India",
    "shortName": "IND",
    "players": [
        {"id": "ind_1", "name": "Aarav Verma", "shortName": "A. Verma", "role": "Batter", "canBowl": False},
        {"id": "ind_2", "name": "Rohan Iyer", "shortName": "R. Iyer", "role": "Batter", "canBowl": False},
        {"id": "ind_3", "name": "Kabir Nair", "shortName": "K. Nair", "role": "Batter", "canBowl": False},
        {"id": "ind_4", "name": "Devansh Rao", "shortName": "D. Rao", "role": "Batter", "canBowl": False},
        {"id": "ind_5", "name": "Siddharth Patel", "shortName": "S. Patel", "role": "All-rounder", "canBowl": True},
        {"id": "ind_6", "name": "Vikram Desai", "shortName": "V. Desai", "role": "WK-Batter", "canBowl": False},
        {"id": "ind_7", "name": "Arjun Kulkarni", "shortName": "A. Kulkarni", "role": "All-rounder", "canBowl": True},
        {"id": "ind_8", "name": "Nikhil Joshi", "shortName": "N. Joshi", "role": "Bowler", "canBowl": True},
        {"id": "ind_9", "name": "Pranav Menon", "shortName": "P. Menon", "role": "Bowler", "canBowl": True},
        {"id": "ind_10", "name": "Karan Gill", "shortName": "K. Gill", "role": "Bowler", "canBowl": True},
        {"id": "ind_11", "name": "Ritesh Das", "shortName": "R. Das", "role": "Bowler", "canBowl": True},
    ],
}

SIMULATED_TEAM_B: TeamInfo = {
    "id": "AUS",
    "name": "Australia",
    "shortName": "AUS",
    "players": [
        {"id": "aus_1", "name": "Liam Carter", "shortName": "L. Carter", "role": "Batter", "canBowl": False},
        {"id": "aus_2", "name": "Noah Brooks", "shortName": "N. Brooks", "role": "Batter", "canBowl": False},
        {"id": "aus_3", "name": "Ethan Hughes", "shortName": "E. Hughes", "role": "Batter", "canBowl": False},
        {"id": "aus_4", "name": "Lucas Turner", "shortName": "L. Turner", "role": "All-rounder", "canBowl": True},
        {"id": "aus_5", "name": "Mason Reid", "shortName": "M. Reid", "role": "WK-Batter", "canBowl": False},
        {"id": "aus_6", "name": "Oliver Grant", "shortName": "O. Grant", "role": "All-rounder", "canBowl": True},
        {"id": "aus_7", "name": "Jack Bennett", "shortName": "J. Bennett", "role": "All-rounder", "canBowl": True},
        {"id": "aus_8", "name": "Cooper Hayes", "shortName": "C. Hayes", "role": "Bowler", "canBowl": True},
        {"id": "aus_9", "name": "Dylan Price", "shortName": "D. Price", "role": "Bowler", "canBowl": True},
        {"id": "aus_10", "name": "Blake Foster", "shortName": "B. Foster", "role": "Bowler", "canBowl": True},
        {"id": "aus_11", "name": "Ryan Cole", "shortName": "R. Cole", "role": "Bowler", "canBowl": True},
    ],
}


def get_team_by_id(team_id: str, team_a: TeamInfo, team_b: TeamInfo) -> TeamInfo:
    return team_a if team_a["id"] == team_id else team_b


def get_player_map(team_a: TeamInfo, team_b: TeamInfo) -> dict[str, PlayerInfo]:
    mapping: dict[str, PlayerInfo] = {}
    for p in team_a["players"]:
        mapping[p["id"]] = p
    for p in team_b["players"]:
        mapping[p["id"]] = p
    return mapping
