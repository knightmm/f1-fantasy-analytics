
import argparse
import json
from pathlib import Path

import pandas as pd

from src.transform_asset_stats import (
    transform_asset_stats,
)


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--season",
        type=int,
        required=True,
    )

    args = parser.parse_args()
    season = args.season

    raw_dir = Path("data/raw")
    processed_dir = Path("data/processed")

    paths = sorted(
        raw_dir.glob(
            f"asset_stats_{season}_*.json"
        )
    )

    if not paths:
        raise FileNotFoundError(
            f"No asset statistics found for {season}"
        )

    frames = []

    for path in paths:

        with path.open() as file:
            data = json.load(file)

        df = transform_asset_stats(data)

        if not df.empty:
            frames.append(df)

    if not frames:
        raise ValueError("No scoring events extracted.")

    events = pd.concat(
        frames,
        ignore_index=True,
    )

    events["frequency_numeric"] = (
        events["frequency_numeric"].astype("Int64")
    )

    key_columns = [
        "season",
        "session_id",
        "asset_id",
        "event_key",
    ]

    if events[key_columns].isna().any().any():
        raise ValueError("Missing event key values.")

    duplicates = events.duplicated(
        subset=key_columns,
        keep=False,
    )

    if duplicates.any():
        print(events.loc[duplicates])
        raise ValueError("Duplicate scoring event keys.")

    if set(events["season"]) != {season}:
        raise ValueError("Unexpected season values.")

    if events["points"].isna().any():
        raise ValueError("Missing event points.")

    events = events.sort_values(
        [
            "season",
            "race_number",
            "session_id",
            "asset_id",
            "event_key",
        ]
    )

    processed_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    output_path = (
        processed_dir
        / f"asset_session_event_{season}.csv"
    )

    events.to_csv(
        output_path,
        index=False,
    )

    print(f"Files processed: {len(paths)}")
    print(f"Scoring events: {len(events)}")
    print(f"Assets: {events['asset_id'].nunique()}")
    print(f"Races: {events['race_number'].nunique()}")
    print(f"Sessions: {events['session_id'].nunique()}")
    print(f"Event types: {events['event_key'].nunique()}")
    print(f"Duplicate keys: {duplicates.sum()}")
    print(f"Saved to: {output_path}")

    print("\nEvents by asset type:")
    print(events.groupby("asset_type").size())

    print("\nGrand Prix non-classifications:")
    print(
        events.loc[
            events["event_key"] == "race_not_classified"
        ]
        .groupby("asset_type")
        .agg(
            records=("event_key", "size"),
            points=("points", "sum"),
        )
    )


if __name__ == "__main__":
    main()
