
import sqlite3
import pandas as pd
import os

from src.utils.database import load_csvs_to_table
from src.validate_database import validate_database


def main():
    DATABASE_PATH = os.path.join("data", "f1_fantasy.db")
    PROCESSED_DIR = os.path.join("data", "processed")

    with sqlite3.connect(DATABASE_PATH) as con:

        load_csvs_to_table(
            PROCESSED_DIR,
            "asset_race_",
            "asset_race",
            con,
        )

        load_csvs_to_table(
            PROCESSED_DIR,
            "team_race_",
            "team_race",
            con,
        )

        load_csvs_to_table(
            PROCESSED_DIR,
            "team_race_asset_",
            "team_race_asset",
            con,
        )

        # Load team chip usage
        chip_usage_filepath = os.path.join(
            PROCESSED_DIR, "team_chip_usage_2026.csv"
        )

        chip_usage_df = pd.read_csv(chip_usage_filepath)
        chip_usage_df.to_sql(
            "team_chip_usage",
            con,
            if_exists="replace",
            index=False,
        )
        print(f"Loaded team_chip_usage table: {len(chip_usage_df)} rows")

        # Load race reference data
        races_filepath = os.path.join("data", "reference", "races_2026.csv")

        races_df = pd.read_csv(races_filepath)
        races_df["race_date"] = pd.to_datetime(races_df["race_date"], utc=True)

        races_df.to_sql("races", con, if_exists="replace", index=False)
        print(f"Loaded races table: {len(races_df)} rows")

        # Load chip reference data
        chips_filepath = os.path.join("data", "reference", "chips_2026.csv")

        chips_df = pd.read_csv(chips_filepath)
        chips_df.to_sql("chips", con, if_exists="replace", index=False)
        print(f"Loaded chips table: {len(chips_df)} rows")

        # Load detailed asset scoring events
        load_asset_session_events(PROCESSED_DIR, con)

        validate_database(con)
        
        
def load_asset_session_events(processed_dir, con):

    filepath = os.path.join(
        processed_dir,
        "asset_session_event_2026.csv",
    )

    events_df = pd.read_csv(
        filepath,
        dtype={
            "frequency_raw": str,
            "frequency_numeric": "Int64",
        },
        keep_default_na=False,
        na_values=[""],
    )

    columns = [
        "season",
        "race_number",
        "session_id",
        "session_type",
        "asset_id",
        "asset_type",
        "event_name",
        "event_key",
        "frequency_raw",
        "frequency_numeric",
        "points",
    ]

    # Convert Pandas missing values to SQL NULL.
    events_df = events_df[columns].astype(object)
    events_df = events_df.where(
        pd.notna(events_df),
        None,
    )

    rows = list(
        events_df.itertuples(
            index=False,
            name=None,
        )
    )

    con.execute("SAVEPOINT load_asset_events")

    try:

        con.execute("""
            DROP TABLE IF EXISTS asset_session_event
        """)

        con.execute("""
            CREATE TABLE asset_session_event (
                season INTEGER NOT NULL,
                race_number INTEGER NOT NULL,
                session_id INTEGER NOT NULL,
                session_type TEXT NOT NULL,
                asset_id INTEGER NOT NULL,
                asset_type TEXT NOT NULL,
                event_name TEXT NOT NULL,
                event_key TEXT NOT NULL,
                frequency_raw TEXT NOT NULL,
                frequency_numeric INTEGER,
                points REAL NOT NULL,

                PRIMARY KEY (
                    season,
                    session_id,
                    asset_id,
                    event_key
                ),

                CHECK (
                    asset_type IN (
                        'DRIVER',
                        'CONSTRUCTOR'
                    )
                )
            )
        """)

        con.executemany("""
            INSERT INTO asset_session_event (
                season,
                race_number,
                session_id,
                session_type,
                asset_id,
                asset_type,
                event_name,
                event_key,
                frequency_raw,
                frequency_numeric,
                points
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, rows)

        con.execute("""
            CREATE INDEX idx_asset_event_race
            ON asset_session_event (
                season,
                race_number,
                asset_id
            )
        """)

        con.execute("RELEASE SAVEPOINT load_asset_events")

    except Exception:

        con.execute(
            "ROLLBACK TO SAVEPOINT load_asset_events"
        )

        con.execute(
            "RELEASE SAVEPOINT load_asset_events"
        )

        raise

    print(
        f"Loaded asset_session_event table: "
        f"{len(rows)} rows"
    )


if __name__ == "__main__":
    main()
