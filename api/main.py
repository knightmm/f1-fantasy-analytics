from fastapi import FastAPI
from pathlib import Path
from dotenv import load_dotenv
import sqlite3
import pandas as pd
import os


load_dotenv()

app = FastAPI()

PROJECT_ROOT = Path(__file__).resolve().parents[1]

DB_PATH = Path(
    os.getenv("DB_PATH", PROJECT_ROOT / "data" / "f1_fantasy.db")
).resolve()


def run_query(query, params=None):
    if params is None:
        params = []

    with sqlite3.connect(f"{DB_PATH.as_uri()}?mode=ro", uri=True) as con:
        df = pd.read_sql_query(query, con, params=params)

    # Return missing values as JSON null.
    df = df.astype(object).where(pd.notna(df), None)

    return df.to_dict(orient="records")


@app.get(
    "/",
    summary="Check API status",
    description="""
Confirms that the API is running.
Does not check database availability or data freshness.
""",
)
def root():
    return {"message": "F1 Fantasy API running"}


@app.get(
    "/assets/latest",
    summary="Get latest asset prices and points",
    description="""
Returns one row per driver or constructor with current prices,
price changes, points and selection percentages.

Filters: asset_type and display_name.
Prices and points may refer to different race snapshots.
""",
)
def get_latest_assets(
    asset_type: str | None = None,
    display_name: str | None = None,
):
    query = """
        SELECT
            asset_id,
            asset_type,
            display_name,
            points_race_number,
            price_feed_race_number,
            race_causing_change,
            current_value,
            previous_value,
            latest_value_change,
            overall_points,
            gameday_points,
            selected_percentage
        FROM mart_assets_latest
    """

    params = []
    filters = []

    if asset_type:
        filters.append("asset_type = ?")
        params.append(asset_type.upper())

    if display_name:
        filters.append("LOWER(display_name) LIKE LOWER(?)")
        params.append(f"%{display_name}%")

    if filters:
        query += " WHERE " + " AND ".join(filters)

    query += " ORDER BY asset_type, current_value DESC"

    return run_query(query, params)


@app.get(
    "/assets/value-changes",
    summary="Get historical asset value changes",
    description="""
Returns one row per asset per race with prices, price changes,
points and selection percentages.

Filters: asset_type, display_name and race_number.
Results are ordered by largest value change; limit defaults to 20.
""",
)
def get_asset_value_changes(
    asset_type: str | None = None,
    display_name: str | None = None,
    race_number: int | None = None,
    limit: int = 20,
):
    query = """
        SELECT
            season,
            race_number,
            asset_id,
            asset_type,
            display_name,
            value,
            old_asset_value,
            value_change,
            gameday_points,
            overall_points,
            selected_percentage
        FROM mart_asset_value_changes_by_race
    """

    params = []
    filters = []

    if asset_type:
        filters.append("asset_type = ?")
        params.append(asset_type.upper())

    if display_name:
        filters.append("LOWER(display_name) LIKE LOWER(?)")
        params.append(f"%{display_name}%")

    if race_number is not None:
        filters.append("race_number = ?")
        params.append(race_number)

    if filters:
        query += " WHERE " + " AND ".join(filters)

    query += """
        ORDER BY
            value_change DESC
        LIMIT ?
    """
    params.append(limit)

    return run_query(query, params)


@app.get(
    "/teams/assets/latest",
    summary="Get latest team assets",
    description="""
Returns one row per roster asset entry in the latest loaded
team snapshot, enriched with asset prices and points.

Filters: team_name.
Asset prices and points may refer to a different race from the lineup.
""",
)
def get_latest_team_assets(
    team_name: str | None = None,
):
    query = """
        SELECT
            team_snapshot_race_number,
            price_feed_race_number,
            points_race_number,
            team_name,
            asset_id,
            asset_type,
            display_name,
            current_value,
            latest_value_change,
            overall_points,
            latest_completed_race_points
        FROM mart_team_assets_latest
    """

    params = []
    filters = []

    if team_name:
        filters.append("LOWER(team_name) LIKE LOWER(?)")
        params.append(f"%{team_name}%")

    if filters:
        query += " WHERE " + " AND ".join(filters)

    query += """
        ORDER BY
            team_name,
            asset_type,
            current_value DESC
    """

    return run_query(query, params)


@app.get(
    "/teams/by-race",
    summary="Get team performance and finances by race",
    description="""
Returns one row per team per race with official points,
cumulative points, finances, wealth changes and league averages.

Filters: season, race_number and team_name.
Recorded valuations are preferred, with calculated fallbacks where possible.
""",
)
def get_teams_by_race(
    season: int | None = None,
    race_number: int | None = None,
    team_name: str | None = None,
):
    query = """
        SELECT
            t.season,
            t.race_number,
            t.race_name,
            r.race_date,
            r.sprint_weekend,
            t.user_guid,
            t.team_no,
            t.team_name,
            t.race_points,
            t.race_rank,
            t.cumulative_points,
            t.league_average_race_points,
            t.league_average_cumulative_points,
            t.asset_value,
            t.remaining_budget,
            t.total_wealth,
            t.wealth_change,
            t.league_average_total_wealth,
            t.valuation_source
        FROM mart_team_race AS t
        LEFT JOIN races AS r
            ON t.season = r.season
           AND t.race_number = r.race_number
    """

    params = []
    filters = []

    if season is not None:
        filters.append("t.season = ?")
        params.append(season)

    if race_number is not None:
        filters.append("t.race_number = ?")
        params.append(race_number)

    if team_name:
        filters.append("LOWER(t.team_name) LIKE LOWER(?)")
        params.append(f"%{team_name}%")

    if filters:
        query += " WHERE " + " AND ".join(filters)

    query += """
        ORDER BY
            t.season,
            t.race_number,
            t.cumulative_points DESC,
            t.user_guid,
            t.team_no
    """

    return run_query(query, params)


@app.get(
    "/teams/latest",
    summary="Get latest team performance and finances",
    description="""
Returns one row per team present at the latest loaded race
of each season, with points, championship rank and finances.

Filters: season and team_name.
League ranks are calculated before filtering; absent teams are excluded.
""",
)
def get_latest_teams(
    season: int | None = None,
    team_name: str | None = None,
):
    query = """
        WITH latest_race AS (
            SELECT
                season,
                MAX(race_number) AS race_number
            FROM mart_team_race
            GROUP BY season
        ),

        latest_teams AS (
            SELECT
                t.*,

                RANK() OVER (
                    PARTITION BY t.season
                    ORDER BY t.cumulative_points DESC
                ) AS league_rank

            FROM mart_team_race AS t

            JOIN latest_race AS l
                ON t.season = l.season
               AND t.race_number = l.race_number
        )

        SELECT
            season,
            race_number,
            race_name,
            user_guid,
            team_no,
            team_name,
            race_points,
            race_rank,
            cumulative_points,
            league_rank,
            asset_value,
            remaining_budget,
            total_wealth,
            wealth_change,
            valuation_source

        FROM latest_teams
    """

    params = []
    filters = []

    if season is not None:
        filters.append("season = ?")
        params.append(season)

    if team_name:
        filters.append("LOWER(team_name) LIKE LOWER(?)")
        params.append(f"%{team_name}%")

    if filters:
        query += " WHERE " + " AND ".join(filters)

    query += """
        ORDER BY
            season,
            league_rank,
            user_guid,
            team_no
    """

    return run_query(query, params)


@app.get(
    "/teams/chips",
    summary="Get team chip usage and status",
    description="""
Returns one row per team per chip with status, activation race,
team race points and the corresponding league average.

Filters: season, team_name, chip_id and chip_status.
Status uses each team's latest snapshot; scores do not measure chip impact.
""",
)
def get_team_chips(
    season: int | None = None,
    team_name: str | None = None,
    chip_id: int | None = None,
    chip_status: str | None = None,
):
    query = """
        SELECT
            season,
            user_guid,
            team_no,
            team_name,
            last_observed_race,
            chip_id,
            chip_name,
            chip_short_name,
            available_first_race,
            race_used,
            race_used_name,
            race_used_short_name,
            chip_status,
            chip_race_points,
            league_average_race_points
        FROM mart_team_chips
    """

    params = []
    filters = []

    if season is not None:
        filters.append("season = ?")
        params.append(season)

    if team_name:
        filters.append("LOWER(team_name) LIKE LOWER(?)")
        params.append(f"%{team_name}%")

    if chip_id is not None:
        filters.append("chip_id = ?")
        params.append(chip_id)

    if chip_status:
        filters.append("chip_status = ?")
        params.append(chip_status.lower())

    if filters:
        query += " WHERE " + " AND ".join(filters)

    query += """
        ORDER BY
            season,
            team_name,
            user_guid,
            team_no,
            chip_id
    """

    return run_query(query, params)


@app.get(
    "/analytics/league-assets",
    summary="Get historical league asset ownership",
    description="""
Returns one row per asset per race, including assets
not selected by any league team.

Includes league ownership, recorded global ownership,
boost selections, base points and recorded prices.

Ownership is based on original roster selections.
""",
)
def get_league_assets(
    season: int | None = None,
    race_number: int | None = None,
    asset_type: str | None = None,
    asset_id: int | None = None,
    active_only: bool = False,
):
    query = """
        SELECT
            m.season,
            m.race_number,
            m.race_name,
            m.race_short_name,
            m.asset_id,
            m.display_name,
            m.asset_type,
            a.TeamName AS asset_team_name,
            m.is_active,
            m.league_team_count,
            m.league_selection_count,
            m.league_selection_percentage,
            m.global_selection_percentage,
            m.league_captain_count,
            m.league_mega_captain_count,
            m.gameday_points,
            m.qualifying_points,
            m.sprint_points,
            m.race_points,
            m.league_base_points,
            m.value,
            m.old_asset_value
        FROM mart_league_asset_race AS m
        LEFT JOIN asset_race AS a
            ON m.season = a.season
           AND m.race_number = a.race_number
           AND m.asset_id = a.asset_id
    """

    params = []
    filters = []

    if season is not None:
        filters.append("m.season = ?")
        params.append(season)

    if race_number is not None:
        filters.append("m.race_number = ?")
        params.append(race_number)

    if asset_type:
        filters.append("m.asset_type = ?")
        params.append(asset_type.upper())

    if asset_id is not None:
        filters.append("m.asset_id = ?")
        params.append(asset_id)

    if active_only:
        filters.append("m.is_active = 1")

    if filters:
        query += " WHERE " + " AND ".join(filters)

    query += """
        ORDER BY
            m.season,
            m.race_number,
            m.asset_type,
            m.league_selection_count DESC,
            m.asset_id
    """

    return run_query(query, params)


@app.get(
    "/analytics/team-assets",
    summary="Get historical fantasy team asset selections",
    description="""
Returns historical team asset selections with asset
performance, prices and recorded captaincy flags.

Original roster selections are returned by default.
Final Fix replacements can optionally be included.

Points are unadjusted asset points, not actual
team-specific scoring contributions.
""",
)
def get_historical_team_assets(
    season: int | None = None,
    race_number: int | None = None,
    team_name: str | None = None,
    asset_type: str | None = None,
    original_only: bool = True,
):
    query = """
        SELECT
            m.season,
            m.race_number,
            m.race_name,
            m.race_short_name,
            m.team_no,
            m.team_name,
            m.asset_id,
            m.display_name,
            m.asset_type,
            a.TeamName AS asset_team_name,
            m.is_active,
            m.player_position,
            m.is_captain,
            m.is_mg_captain,
            m.is_final,
            m.is_original_selection,
            m.gameday_points,
            m.qualifying_points,
            m.sprint_points,
            m.race_points,
            m.value,
            m.old_asset_value,
            m.global_selection_percentage,
            m.global_captain_selection_percentage,
            m.detailed_weekend_points,
            m.has_scoring_events,
            m.negative_weekend,
            m.race_nc_count,
            m.sprint_nc_count,
            m.qualifying_nc_count,
            m.total_nc_count,
            m.race_nc_penalty,
            m.sprint_nc_penalty,
            m.qualifying_nc_penalty,
            m.total_nc_penalty,
            m.disqualification_penalty,
            m.race_overtakes,
            m.sprint_overtakes
        FROM mart_team_race_asset AS m
        LEFT JOIN asset_race AS a
            ON m.season = a.season
           AND m.race_number = a.race_number
           AND m.asset_id = a.asset_id
    """

    params = []
    filters = []

    if season is not None:
        filters.append("m.season = ?")
        params.append(season)

    if race_number is not None:
        filters.append("m.race_number = ?")
        params.append(race_number)

    if team_name:
        filters.append("LOWER(m.team_name) LIKE LOWER(?)")
        params.append(f"%{team_name}%")

    if asset_type:
        filters.append("m.asset_type = ?")
        params.append(asset_type.upper())

    if original_only:
        filters.append("m.is_original_selection = 1")

    if filters:
        query += " WHERE " + " AND ".join(filters)

    query += """
        ORDER BY
            m.season,
            m.race_number,
            m.team_name,
            m.team_no,
            m.player_position
    """

    return run_query(query, params)


@app.get(
    "/analytics/team-decisions",
    summary="Get historical team decision metrics",
    description="""
Returns one row per team per race, with original driver selections,
non-classification counts, base penalties and weekend score outcomes.
Excludes constructor penalties and chip or captaincy adjustments.
""",
)
def get_team_decisions(
    season: int | None = None,
    race_number: int | None = None,
    team_name: str | None = None,
):
    query = """
        SELECT
            season, race_number, race_name, race_short_name,
            team_no, team_name, race_points, race_rank,
            driver_picks, active_driver_picks, inactive_driver_picks,
            missing_active_scoring_records,
            race_dnfs, sprint_dnfs, qualifying_nc, total_nc_count,
            race_dnf_penalty, sprint_dnf_penalty,
            qualifying_nc_penalty, total_nc_penalty,
            affected_driver_picks, negative_nc_picks,
            neutral_nc_picks, positive_nc_picks,
            nc_affected_weekend_points, negative_picks_without_nc,
            race_overtakes, sprint_overtakes,
            race_affected_by_dnf, multiple_race_dnfs,
            weekend_affected_by_nc
        FROM mart_team_race_decisions
    """
    params = []
    filters = []

    if season is not None:
        filters.append("season = ?")
        params.append(season)

    if race_number is not None:
        filters.append("race_number = ?")
        params.append(race_number)

    if team_name:
        filters.append("LOWER(team_name) LIKE LOWER(?)")
        params.append(f"%{team_name}%")

    if filters:
        query += " WHERE " + " AND ".join(filters)

    query += " ORDER BY season, race_number, team_name, team_no"
    return run_query(query, params)


@app.get(
    "/analytics/asset-performance",
    summary="Get detailed historical asset performance",
    description="""
Returns one row per asset per race, with detailed weekend points,
non-classification events, base penalties and scored overtakes.
Missing detailed scores remain null. Constructor event counts are
scoring event counts, not necessarily individual driver incidents.
""",
)
def get_asset_performance(
    season: int | None = None,
    race_number: int | None = None,
    asset_type: str | None = None,
    asset_id: int | None = None,
    active_only: bool = False,
):
    query = """
        SELECT
            p.season, p.race_number, r.race_name, r.race_short_name,
            p.asset_id, p.display_name, p.asset_type, p.asset_team_name,
            p.is_active, p.snapshot_weekend_points,
            p.detailed_weekend_points, p.has_scoring_events,
            p.scoring_event_count, p.negative_weekend,
            p.race_nc_count, p.sprint_nc_count,
            p.qualifying_nc_count, p.total_nc_count,
            p.race_nc_penalty, p.sprint_nc_penalty,
            p.qualifying_nc_penalty, p.total_nc_penalty,
            p.disqualification_penalty, p.race_overtakes, p.sprint_overtakes
        FROM mart_asset_race_performance AS p
        LEFT JOIN races AS r
            ON p.season = r.season
           AND p.race_number = r.race_number
    """
    params = []
    filters = []

    if season is not None:
        filters.append("p.season = ?")
        params.append(season)

    if race_number is not None:
        filters.append("p.race_number = ?")
        params.append(race_number)

    if asset_type:
        filters.append("p.asset_type = ?")
        params.append(asset_type.upper())

    if asset_id is not None:
        filters.append("p.asset_id = ?")
        params.append(asset_id)

    if active_only:
        filters.append("p.is_active = 1")

    if filters:
        query += " WHERE " + " AND ".join(filters)

    query += " ORDER BY p.season, p.race_number, p.asset_type, p.asset_id"
    return run_query(query, params)


@app.get(
    "/analytics/captaincy",
    summary="Get historical captaincy performance",
    description="""
Returns one row per eligible team per race.

Compares the selected x2 captain with the highest-scoring
driver in the team's roster and the highest-scoring driver
overall.

Special chips affecting captaincy or scoring are excluded.
""",
)
def get_captaincy_performance(
    season: int | None = None,
    race_number: int | None = None,
    team_name: str | None = None,
):
    query = """
        SELECT
            season,
            race_number,
            race_name,
            race_short_name,
            team_no,
            team_name,
            captain_name,
            captain_points,
            roster_best_points,
            overall_best_points,
            optimal_roster_captain,
            optimal_overall_captain,
            selected_overall_best,
            missed_roster_boost_points,
            missed_overall_boost_points,
            negative_captain

        FROM mart_team_race_captaincy
    """

    params = []
    filters = []

    if season is not None:
        filters.append("season = ?")
        params.append(season)

    if race_number is not None:
        filters.append("race_number = ?")
        params.append(race_number)

    if team_name:
        filters.append("LOWER(team_name) LIKE LOWER(?)")
        params.append(f"%{team_name}%")

    if filters:
        query += " WHERE " + " AND ".join(filters)

    query += """
        ORDER BY
            season,
            race_number,
            team_name,
            team_no
    """

    return run_query(query, params)
