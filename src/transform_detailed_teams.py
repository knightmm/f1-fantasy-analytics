import pandas as pd
from urllib.parse import unquote


def make_team_chip_usage_dataframe(team, user_guid):
    # Internal chip ID: (API usage field, API race field, expected API value)
    chip_fields = {
        1: ("islimitlesstaken", "limitlesstakengd", 1),
        2: ("iswildcardtaken", "is_wildcard_taken_gd_id", 1),
        3: ("isfinalfixtaken", "finalfixtakengd", 3),
        4: ("isautopilottaken", "autopilottakengd", 4),
        5: ("isnonigativetaken", "nonigativetakengd", 5),
        6: ("isextradrstaken", "extradrstakengd", 6),
    }

    records = []

    for chip_id, (taken_field, race_field, expected_value) in chip_fields.items():
        if team[taken_field] == expected_value:
            records.append({
                "season": 2026,
                "user_guid": user_guid,
                "team_no": team["teamno"],
                "team_name": unquote(team["teamname"]),
                "chip_id": chip_id,
                "race_used": team[race_field],
            })

    return pd.DataFrame(records)


def make_detailed_team_assets_dataframe(team, user_guid, race_number):
    records = []

    for player in team["playerid"]:
        records.append({
            "season": 2026,
            "race_number": race_number,
            "user_guid": user_guid,
            "team_no": team["teamno"],
            "asset_id": player["id"],
            "is_captain": player["iscaptain"],
            "is_mg_captain": player["ismgcaptain"],
            "player_position": player["playerpostion"],
            "is_final": player["isfinal"],
        })

    return pd.DataFrame(records)

def make_detailed_team_race_dataframe(team, user_guid, race_number):
    return pd.DataFrame([{
        "season": 2026,
        "race_number": race_number,
        "user_guid": user_guid,
        "team_no": team["teamno"],
        "recorded_asset_value": team.get("teamval"),
        "remaining_budget": team.get("teambal"),
        "recorded_total_budget": team.get("maxteambal"),
        "transfers_made": team.get("usersubs"),
        "free_transfers_remaining": team.get("usersubsleft"),
    }]).astype({
        "recorded_asset_value": "float64",
        "remaining_budget": "float64",
        "recorded_total_budget": "float64",
    })