import argparse
import json
from pathlib import Path

import requests

from src.utils.paths import save_asset_stats_raw


def get_known_asset_ids():
    asset_ids = set()

    for path in Path("data/raw").glob(
        "asset_snapshot_race_*.json"
    ):
        with open(path) as f:
            data = json.load(f)

        for asset in data["Data"]["Value"]:
            asset_ids.add(int(asset["PlayerId"]))

    if not asset_ids:
        raise ValueError("No asset IDs found in raw snapshots.")

    return sorted(asset_ids)


def fetch_asset_stats(asset_id):
    url = (
        "https://fantasy.formula1.com/feeds/popup/"
        f"playerstats_{asset_id}.json"
    )

    response = requests.get(url, timeout=30)
    response.raise_for_status()

    return response.json()


def validate_asset_stats(data, asset_id, season):
    player = data["Value"]

    if int(player["PlayerId"]) != asset_id:
        raise ValueError("Unexpected asset ID")

    required_sections = [
        "GamedayWiseStats",
        "TourWiseStats",
        "FixtureWiseStats",
        "MatchWiseStats",
    ]

    for section in required_sections:
        if section not in player:
            raise ValueError(f"Missing section: {section}")

    seasons = {
        int(session["Season"])
        for race in player["FixtureWiseStats"]
        for session in race["RaceDayWise"]
    }

    if seasons != {season}:
        raise ValueError(f"Unexpected feed seasons: {seasons}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--season", type=int, required=True)
    args = parser.parse_args()

    asset_ids = get_known_asset_ids()

    print(f"Discovered {len(asset_ids)} assets.")

    fetched = 0
    failed = []

    for asset_id in asset_ids:
        try:
            data = fetch_asset_stats(asset_id)

            validate_asset_stats(
                data, asset_id, args.season
            )

            save_asset_stats_raw(
                data, args.season, asset_id
            )

            fetched += 1
            print(f"Saved asset {asset_id}")

        except (
            requests.RequestException,
            ValueError,
            KeyError,
            TypeError,
            OSError,
        ) as error:
            failed.append(asset_id)
            print(f"Failed asset {asset_id}: {error}")

    print(
        f"\nAsset stats fetch complete: "
        f"{fetched}/{len(asset_ids)} saved."
    )

    if failed:
        print("Failed asset IDs:", failed)
        raise SystemExit(1)


if __name__ == "__main__":
    main()