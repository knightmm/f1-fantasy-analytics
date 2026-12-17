DROP TABLE IF EXISTS mart_asset_race_performance;

CREATE TABLE mart_asset_race_performance AS

WITH event_summary AS (

    SELECT
        season,
        race_number,
        asset_id,

        COUNT(*) AS scoring_event_count,

        SUM(points) AS detailed_weekend_points,

        SUM(CASE
            WHEN event_key = 'race_not_classified'
            THEN 1 ELSE 0
        END) AS race_nc_count,

        SUM(CASE
            WHEN event_key = 'sprint_not_classified'
            THEN 1 ELSE 0
        END) AS sprint_nc_count,

        SUM(CASE
            WHEN event_key = 'qf_not_classified'
            THEN 1 ELSE 0
        END) AS qualifying_nc_count,

        SUM(CASE
            WHEN event_key = 'race_not_classified'
            THEN points ELSE 0
        END) AS race_nc_penalty,

        SUM(CASE
            WHEN event_key = 'sprint_not_classified'
            THEN points ELSE 0
        END) AS sprint_nc_penalty,

        SUM(CASE
            WHEN event_key = 'qf_not_classified'
            THEN points ELSE 0
        END) AS qualifying_nc_penalty,

        SUM(CASE
            WHEN event_key = 'dq_sprint'
            THEN points ELSE 0
        END) AS disqualification_penalty,

        SUM(CASE
            WHEN event_key = 'race_overtake_bonus'
            THEN frequency_numeric ELSE 0
        END) AS race_overtakes,

        SUM(CASE
            WHEN event_key = 'sprint_overtake_bonus'
            THEN frequency_numeric ELSE 0
        END) AS sprint_overtakes

    FROM asset_session_event

    GROUP BY
        season,
        race_number,
        asset_id

)

SELECT
    a.season,
    a.race_number,
    a.asset_id,
    a.display_name,
    a.asset_type,
    a.TeamName AS asset_team_name,
    a.is_active,

    a.gameday_points AS snapshot_weekend_points,

    e.detailed_weekend_points,

    CASE
        WHEN e.asset_id IS NOT NULL THEN 1
        ELSE 0
    END AS has_scoring_events,

    COALESCE(e.scoring_event_count, 0)
        AS scoring_event_count,

    COALESCE(e.race_nc_count, 0)
        AS race_nc_count,

    COALESCE(e.sprint_nc_count, 0)
        AS sprint_nc_count,

    COALESCE(e.qualifying_nc_count, 0)
        AS qualifying_nc_count,

    COALESCE(e.race_nc_count, 0)
        + COALESCE(e.sprint_nc_count, 0)
        + COALESCE(e.qualifying_nc_count, 0)
        AS total_nc_count,

    COALESCE(e.race_nc_penalty, 0)
        AS race_nc_penalty,

    COALESCE(e.sprint_nc_penalty, 0)
        AS sprint_nc_penalty,

    COALESCE(e.qualifying_nc_penalty, 0)
        AS qualifying_nc_penalty,

    COALESCE(e.race_nc_penalty, 0)
        + COALESCE(e.sprint_nc_penalty, 0)
        + COALESCE(e.qualifying_nc_penalty, 0)
        AS total_nc_penalty,

    COALESCE(e.disqualification_penalty, 0)
        AS disqualification_penalty,

    COALESCE(e.race_overtakes, 0)
        AS race_overtakes,

    COALESCE(e.sprint_overtakes, 0)
        AS sprint_overtakes,

    CASE
        WHEN e.detailed_weekend_points < 0 THEN 1
        WHEN e.detailed_weekend_points >= 0 THEN 0
        ELSE NULL
    END AS negative_weekend

FROM asset_race AS a

LEFT JOIN event_summary AS e
    ON a.season = e.season
    AND a.race_number = e.race_number
    AND a.asset_id = e.asset_id;

-- Historical Team Asset Selections

DROP TABLE IF EXISTS mart_team_race_asset;

CREATE TABLE mart_team_race_asset AS

SELECT
    s.season,
    s.race_number,
    r.race_name,
    r.race_short_name,
    s.user_guid,
    s.team_no,
    s.team_name,
    s.asset_id,
    a.display_name,
    a.asset_type,
    a.is_active,
    s.player_position,
    s.is_captain,
    s.is_mg_captain,
    s.is_final,

    CASE
        WHEN s.is_final = 1 THEN 0
        ELSE 1
    END AS is_original_selection,

    a.gameday_points,
    a.qualifying_points,
    a.sprint_points,
    a.race_points,
    a.value,
    a.old_asset_value,

    a.selected_percentage
        AS global_selection_percentage,

    a.captain_selected_percentage
        AS global_captain_selection_percentage,

    -- Detailed scoring data

    p.detailed_weekend_points,
    p.has_scoring_events,
    p.negative_weekend,

    p.race_nc_count,
    p.sprint_nc_count,
    p.qualifying_nc_count,
    p.total_nc_count,

    p.race_nc_penalty,
    p.sprint_nc_penalty,
    p.qualifying_nc_penalty,
    p.total_nc_penalty,

    p.disqualification_penalty,

    p.race_overtakes,
    p.sprint_overtakes

FROM team_race_asset AS s

LEFT JOIN asset_race AS a
    ON s.season = a.season
    AND s.race_number = a.race_number
    AND s.asset_id = a.asset_id

LEFT JOIN races AS r
    ON s.season = r.season
    AND s.race_number = r.race_number

LEFT JOIN mart_asset_race_performance AS p
    ON s.season = p.season
    AND s.race_number = p.race_number
    AND s.asset_id = p.asset_id;


-- League Asset Ownership and Performance by Race
DROP TABLE IF EXISTS mart_league_asset_race;

CREATE TABLE mart_league_asset_race AS
WITH observed_teams AS (
    -- Count each observed team once per race.
    SELECT DISTINCT
        season,
        race_number,
        user_guid,
        team_no
    FROM mart_team_race_asset
),

league_sizes AS (
    SELECT
        season,
        race_number,
        COUNT(*) AS league_team_count
    FROM observed_teams
    GROUP BY
        season,
        race_number
),

asset_selections AS (
    SELECT
        season,
        race_number,
        asset_id,
        COUNT(*) AS league_selection_count,
        SUM(is_captain) AS league_captain_count,
        SUM(is_mg_captain) AS league_mega_captain_count
    FROM mart_team_race_asset
    WHERE is_original_selection = 1
    GROUP BY
        season,
        race_number,
        asset_id
)

SELECT
    a.season,
    a.race_number,
    r.race_name,
    r.race_short_name,
    a.asset_id,
    a.display_name,
    a.asset_type,
    a.is_active,

    -- League ownership.
    l.league_team_count,

    COALESCE(s.league_selection_count, 0)
        AS league_selection_count,

    ROUND(
        100.0 * COALESCE(s.league_selection_count, 0)
        / l.league_team_count,
        2
    ) AS league_selection_percentage,

    -- Recorded global ownership.
    a.selected_percentage
        AS global_selection_percentage,

    -- Recorded boost selections.
    COALESCE(s.league_captain_count, 0)
        AS league_captain_count,

    COALESCE(s.league_mega_captain_count, 0)
        AS league_mega_captain_count,

    -- Unadjusted asset performance.
    a.gameday_points,
    a.qualifying_points,
    a.sprint_points,
    a.race_points,

    -- Base points associated with original selections.
    COALESCE(s.league_selection_count, 0)
        * a.gameday_points AS league_base_points,

    -- Recorded valuation.
    a.value,
    a.old_asset_value

FROM asset_race AS a

JOIN league_sizes AS l
    ON a.season = l.season
   AND a.race_number = l.race_number

LEFT JOIN asset_selections AS s
    ON a.season = s.season
   AND a.race_number = s.race_number
   AND a.asset_id = s.asset_id

LEFT JOIN races AS r
    ON a.season = r.season
   AND a.race_number = r.race_number;


-- Historical team decisions, one row per team per race

DROP TABLE IF EXISTS mart_team_race_decisions;

CREATE TABLE mart_team_race_decisions AS

WITH team_race_stats AS (
    SELECT
        season,
        race_number,
        user_guid,
        team_no,
        team_name,
        COUNT(*) AS driver_picks,
        SUM(CASE WHEN is_active = 1 THEN 1 ELSE 0 END) AS active_driver_picks,
        SUM(CASE WHEN is_active = 0 THEN 1 ELSE 0 END) AS inactive_driver_picks,
        SUM(CASE WHEN is_active = 1 AND COALESCE(has_scoring_events, 0) = 0 THEN 1 ELSE 0 END) AS missing_active_scoring_records,
        SUM(race_nc_count) AS race_dnfs,
        SUM(sprint_nc_count) AS sprint_dnfs,
        SUM(qualifying_nc_count) AS qualifying_nc,
        SUM(total_nc_count) AS total_nc_count,
        SUM(race_nc_penalty) AS race_dnf_penalty,
        SUM(sprint_nc_penalty) AS sprint_dnf_penalty,
        SUM(qualifying_nc_penalty) AS qualifying_nc_penalty,
        SUM(total_nc_penalty) AS total_nc_penalty,
        SUM(race_overtakes) AS race_overtakes,
        SUM(sprint_overtakes) AS sprint_overtakes,
        SUM(CASE WHEN total_nc_count > 0 THEN 1 ELSE 0 END) AS affected_driver_picks,
        SUM(CASE WHEN total_nc_count > 0 AND detailed_weekend_points < 0 THEN 1 ELSE 0 END) AS negative_nc_picks,
        SUM(CASE WHEN total_nc_count > 0 AND detailed_weekend_points = 0 THEN 1 ELSE 0 END) AS neutral_nc_picks,
        SUM(CASE WHEN total_nc_count > 0 AND detailed_weekend_points > 0 THEN 1 ELSE 0 END) AS positive_nc_picks,
        SUM(CASE WHEN total_nc_count = 0 AND detailed_weekend_points < 0 THEN 1 ELSE 0 END) AS negative_picks_without_nc,
        SUM(CASE WHEN total_nc_count > 0 THEN detailed_weekend_points ELSE 0 END) AS nc_affected_weekend_points
    FROM mart_team_race_asset
    WHERE asset_type = 'DRIVER' AND is_original_selection = 1
    GROUP BY season, race_number, user_guid, team_no, team_name
)

SELECT
    d.season,
    d.race_number,
    r.race_name,
    r.race_short_name,
    d.user_guid,
    d.team_no,
    d.team_name,
    t.race_points,
    t.race_rank,

    d.driver_picks,
    d.active_driver_picks,
    d.inactive_driver_picks,
    d.missing_active_scoring_records,

    d.race_dnfs,
    d.sprint_dnfs,
    d.race_dnf_penalty,
    d.sprint_dnf_penalty,
    d.qualifying_nc,
    d.total_nc_count,
    d.qualifying_nc_penalty,
    d.total_nc_penalty,
    d.race_overtakes,
    d.sprint_overtakes,
    d.affected_driver_picks,
    d.negative_nc_picks,
    d.neutral_nc_picks,
    d.positive_nc_picks,
    d.negative_picks_without_nc,
    d.nc_affected_weekend_points,


    CASE
        WHEN d.race_dnfs > 0
        THEN 1 ELSE 0
    END AS race_affected_by_dnf,

    CASE
        WHEN d.race_dnfs >= 2
        THEN 1 ELSE 0
    END AS multiple_race_dnfs,
    CASE WHEN d.total_nc_count > 0 THEN 1 ELSE 0 END AS weekend_affected_by_nc

FROM team_race_stats AS d

LEFT JOIN races AS r
    ON d.season = r.season
    AND d.race_number = r.race_number

LEFT JOIN team_race AS t
    ON d.season = t.season
    AND d.race_number = t.race_number
    AND d.user_guid = t.user_guid
    AND d.team_no = t.team_no;


-- Captaincy performance by team and race

DROP TABLE IF EXISTS mart_team_race_captaincy;

CREATE TABLE mart_team_race_captaincy AS

WITH overall_best AS (

    SELECT
        season,
        race_number,
        MAX(detailed_weekend_points) AS overall_best_points

    FROM mart_asset_race_performance

    WHERE asset_type = 'DRIVER'
        AND is_active = 1
        AND has_scoring_events = 1

    GROUP BY
        season,
        race_number

),

roster_performance AS (

    SELECT
        season,
        race_number,
        user_guid,
        team_no,
        team_name,

        MAX(detailed_weekend_points)
            AS roster_best_points,

        MAX(CASE
            WHEN is_captain = 1
            THEN detailed_weekend_points
        END) AS captain_points,

        MAX(CASE
            WHEN is_captain = 1
            THEN display_name
        END) AS captain_name,

        SUM(is_captain) AS captain_count,

        SUM(is_mg_captain) AS mega_captain_count,

        SUM(CASE
            WHEN is_active = 1
                AND detailed_weekend_points IS NULL
            THEN 1 ELSE 0
        END) AS missing_active_scores

    FROM mart_team_race_asset

    WHERE asset_type = 'DRIVER'
        AND is_original_selection = 1

    GROUP BY
        season,
        race_number,
        user_guid,
        team_no,
        team_name

),

eligible_captaincy AS (

    SELECT
        p.*,
        b.overall_best_points

    FROM roster_performance AS p

    JOIN overall_best AS b
        ON p.season = b.season
        AND p.race_number = b.race_number

    WHERE p.captain_count = 1
        AND p.mega_captain_count = 0
        AND p.captain_points IS NOT NULL
        AND p.missing_active_scores = 0

        AND NOT EXISTS (

            SELECT 1

            FROM team_chip_usage AS c

            WHERE c.season = p.season
                AND c.race_used = p.race_number
                AND c.user_guid = p.user_guid
                AND c.team_no = p.team_no
                AND c.chip_id IN (3, 4, 5, 6)

        )

)

SELECT
    e.season,
    e.race_number,
    r.race_name,
    r.race_short_name,
    e.user_guid,
    e.team_no,
    e.team_name,

    e.captain_name,
    e.captain_points,
    e.roster_best_points,
    e.overall_best_points,

    CASE
        WHEN e.captain_points = e.roster_best_points
        THEN 1 ELSE 0
    END AS optimal_roster_captain,

    CASE
        WHEN e.captain_points = e.overall_best_points
        THEN 1 ELSE 0
    END AS optimal_overall_captain,

    CASE
        WHEN e.roster_best_points = e.overall_best_points
        THEN 1 ELSE 0
    END AS selected_overall_best,

    e.roster_best_points - e.captain_points
        AS missed_roster_boost_points,

    e.overall_best_points - e.captain_points
        AS missed_overall_boost_points,

    CASE
        WHEN e.captain_points < 0
        THEN 1 ELSE 0
    END AS negative_captain

FROM eligible_captaincy AS e

LEFT JOIN races AS r
    ON e.season = r.season
    AND e.race_number = r.race_number;



