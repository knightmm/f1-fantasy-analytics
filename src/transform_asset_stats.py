
import re

import pandas as pd


def normalise_event_name(name):
    """Convert source event names into consistent keys."""
    return re.sub(
        r"\s+",
        "_",
        name.strip().lower(),
    )


def parse_frequency(value):
    """Extract numeric counts or positions where available."""
    text = str(value).strip().lower()

    if text.isdigit():
        return int(text)

    # Finishing positions: 1st, 2nd, 3rd, 4th, etc.
    match = re.fullmatch(
        r"(\d+)(st|nd|rd|th)",
        text,
    )

    if match:
        return int(match.group(1))

    return None


def transform_asset_stats(data):
    """Flatten historical asset scoring events."""

    player = data["Value"]

    asset_id = int(player["PlayerId"])
    asset_type = {
        1: "DRIVER",
        2: "CONSTRUCTOR",
    }[int(player["PlayerSkill"])]

    rows = []

    for race in player["MatchWiseStats"]:

        race_number = int(race["GamedayId"])

        for session in race["RaceDayWise"]:

            season = int(session["Season"])
            session_id = int(session["RaceDayId"])

            if int(session["MeetingNumber"]) != race_number:
                raise ValueError(
                    f"Race number mismatch: "
                    f"asset {asset_id}, race {race_number}"
                )

            for event in session["StatsWise"]:

                event_name = event["Event"]
                event_key = normalise_event_name(
                    event_name
                )

                # Totals are aggregates, not individual
                # scoring events.
                if event_key == "total":
                    continue

                rows.append(
                    {
                        "season": season,
                        "race_number": race_number,
                        "session_id": session_id,
                        "session_type": session["SessionType"],
                        "asset_id": asset_id,
                        "asset_type": asset_type,
                        "event_name": event_name,
                        "event_key": event_key,
                        "frequency_raw": str(
                            event["Frequency"]
                        ),
                        "frequency_numeric": parse_frequency(
                            event["Frequency"]
                        ),
                        "points": event["Value"],
                    }
                )

    return pd.DataFrame(rows)
