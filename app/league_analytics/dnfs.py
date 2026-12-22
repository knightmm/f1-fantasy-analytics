
import pandas as pd
import streamlit as st
import plotly.express as px

from league_analytics.shared import (
    metric_card,
    team_bar_colors,
)


def render_dnfs(
    decisions_df,
    selections_df,
    race_order,
    selected_team,
):

    # LEAGUE SUMMARY

    nc_summary = (
        decisions_df.groupby(
            ["team_name", "team_no"],
            as_index=False,
        )
        .agg(
            gp_count=("race_dnfs", "sum"),
            sprint_count=("sprint_dnfs", "sum"),
            quali_count=("qualifying_nc", "sum"),
            gp_penalty=("race_dnf_penalty", "sum"),
            sprint_penalty=("sprint_dnf_penalty", "sum"),
            quali_penalty=("qualifying_nc_penalty", "sum"),
            weekends=("race_number", "nunique"),
        )
    )

    nc_summary["incidents"] = (
        nc_summary["gp_count"]
        + nc_summary["sprint_count"]
        + nc_summary["quali_count"]
    )

    nc_summary["penalty_points"] = (
        nc_summary["gp_penalty"]
        + nc_summary["sprint_penalty"]
        + nc_summary["quali_penalty"]
    )

    nc_summary["points_lost"] = -nc_summary["penalty_points"]

    nc_summary["lost_per_weekend"] = (
        nc_summary["points_lost"]
        / nc_summary["weekends"]
    )

    nc_summary["penalty_rank"] = (
        nc_summary["points_lost"]
        .rank(method="min", ascending=True)
        .astype(int)
    )

    # SELECTED TEAM INCIDENTS

    nc_selections = selections_df.loc[
        (selections_df["is_original_selection"] == 1)
        & (selections_df["team_name"] == selected_team)
        & (selections_df["total_nc_count"] > 0)
    ].copy()

    nc_selections["negative_pick"] = (
        nc_selections["detailed_weekend_points"] < 0
    ).astype(int)

    selected_summary = nc_summary.loc[
        nc_summary["team_name"] == selected_team
    ]

    # SUMMARY METRICS

    if not selected_summary.empty:

        team = selected_summary.iloc[0]

        rank = int(team["penalty_rank"])
        league_size = len(nc_summary)

        tied_rank = (
            nc_summary["penalty_rank"] == rank
        ).sum() > 1

        if rank % 100 in (11, 12, 13):
            suffix = "th"
        else:
            suffix = {
                1: "st",
                2: "nd",
                3: "rd",
            }.get(rank % 10, "th")

        ordinal_rank = f"{rank}{suffix}"

        rank_caption = (
            f"{'Joint ' if tied_rank else ''}"
            f"{ordinal_rank} fewest points lost"
        )

        col1, col2, col3 = st.columns(3)

        metric_card(
            col1,
            "Non-classifications",
            f"{team['incidents']:.0f}",
            (
                f"{team['gp_count']:.0f} GP · "
                f"{team['sprint_count']:.0f} sprint · "
                f"{team['quali_count']:.0f} quali"
            ),
        )

        metric_card(
            col2,
            "Penalty points",
            f"{team['penalty_points']:.0f}",
            (
                f"{team['lost_per_weekend']:.1f} "
                "lost per weekend"
            ),
        )

        metric_card(
            col3,
            "Penalty ranking",
            f"{ordinal_rank} / {league_size}",
            rank_caption,
        )

    # LEAGUE COMPARISON

    st.subheader("Which teams lost the most points?")

    st.caption(
        "Base non-classification penalties across the season."
    )

    nc_summary = nc_summary.sort_values(
        "points_lost",
        ascending=True,
    )

    fig = px.bar(
        nc_summary,
        x="points_lost",
        y="team_name",
        orientation="h",
        text="points_lost",
        hover_data={
            "incidents": True,
            "gp_count": True,
            "sprint_count": True,
            "quali_count": True,
            "weekends": True,
            "lost_per_weekend": ":.1f",
        },
        labels={
            "points_lost": "Points lost",
            "team_name": "Team",
            "incidents": "Non-classifications",
            "gp_count": "GP incidents",
            "sprint_count": "Sprint incidents",
            "quali_count": "Qualifying incidents",
            "weekends": "Weekends played",
            "lost_per_weekend": "Lost per weekend",
        },
    )

    fig.update_traces(
        marker_color=team_bar_colors(
            nc_summary["team_name"],
            selected_team,
        ),
        texttemplate="%{x:.0f}",
        textposition="outside",
        cliponaxis=False,
    )

    fig.update_layout(
        height=max(400, len(nc_summary) * 32 + 100),
        yaxis_title=None,
        margin=dict(l=10, r=40, t=20, b=20),
        xaxis_range=[
            0,
            max(1, nc_summary["points_lost"].max() * 1.15),
        ],
    )

    fig.update_yaxes(
        categoryorder="array",
        categoryarray=nc_summary["team_name"].tolist(),
    )

    st.plotly_chart(
        fig,
        use_container_width=True,
    )

    st.caption(
        "Original driver selections only. "
        "Penalties exclude boosts and chip effects."
    )

    # DRIVER SUMMARY

    st.subheader("Which drivers incurred the most penalties?")

    st.caption(selected_team)

    if nc_selections.empty:
        st.info(
            "No non-classifications recorded for this team."
        )
        return

    driver_summary = (
        nc_selections.groupby(
            ["asset_id", "display_name"],
            as_index=False,
        )
        .agg(
            gp=("race_nc_count", "sum"),
            sprint=("sprint_nc_count", "sum"),
            quali=("qualifying_nc_count", "sum"),
            points_lost=("total_nc_penalty", "sum"),
            affected_picks=("race_number", "size"),
            negative_picks=("negative_pick", "sum"),
            net_points=(
                "detailed_weekend_points",
                lambda points: points.sum(min_count=1),
            ),
        )
        .sort_values("points_lost")
        .reset_index(drop=True)
    )

    def negative_style(value):
        return (
            "color: #C45C5C"
            if pd.notna(value) and value < 0
            else ""
        )

    st.dataframe(
        driver_summary[[
            "display_name",
            "gp",
            "sprint",
            "quali",
            "points_lost",
            "affected_picks",
            "negative_picks",
            "net_points",
        ]].style.map(
            negative_style,
            subset=["points_lost", "net_points"],
        ),
        column_config={
            "display_name": st.column_config.TextColumn(
                "Driver",
                pinned=True,
            ),
            "gp": "GP",
            "sprint": "Sprint",
            "quali": "Quali",
            "points_lost": st.column_config.NumberColumn(
                "Penalties",
                format="%.0f",
            ),
            "affected_picks": st.column_config.NumberColumn(
                "Affected picks",
                help="Selections affected by non-classification.",
            ),
            "negative_picks": st.column_config.NumberColumn(
                "Negative picks",
                help="Affected selections with negative base points.",
            ),
            "net_points": st.column_config.NumberColumn(
                "Weekend pts",
                format="%.0f",
                help=(
                    "Total base points scored across "
                    "affected weekends."
                ),
            ),
        },
        hide_index=True,
        use_container_width=True,
    )

    st.caption(
        "Weekend points include all base points scored "
        "during affected weekends."
    )

    # INDIVIDUAL INCIDENT HISTORY

    st.subheader("When did you incur penalties?")

    st.caption(
        f"{selected_team} · Lowest weekend scores first."
    )

    nc_selections["Race"] = (
        nc_selections["race_number"].map(
            lambda n: f"R{int(n):02d}"
        )
        + " · "
        + nc_selections["race_number"].map(
            race_order.set_index(
                "race_number"
            )["race_short_name"]
        ).fillna("")
    )

    def incident_sessions(row):
        sessions = []

        for column, label in [
            ("race_nc_count", "GP"),
            ("sprint_nc_count", "Sprint"),
            ("qualifying_nc_count", "Quali"),
        ]:
            if row[column] > 0:
                sessions.append(label)

        return " / ".join(sessions)

    nc_selections["Session"] = nc_selections.apply(
        incident_sessions,
        axis=1,
    )

    # IDENTIFY BOOSTED DRIVERS

    nc_selections["Boost"] = "—"

    nc_selections.loc[
        nc_selections["is_captain"] == 1,
        "Boost",
    ] = "x2"

    nc_selections.loc[
        nc_selections["is_mg_captain"] == 1,
        "Boost",
    ] = "x3"

    # SORT BY WORST WEEKEND SCORE

    nc_selections = nc_selections.sort_values(
        [
            "detailed_weekend_points",
            "total_nc_penalty",
            "race_number",
        ],
        ascending=[True, True, True],
        na_position="last",
    )

    st.dataframe(
        nc_selections[[
            "Race",
            "display_name",
            "Session",
            "Boost",
            "total_nc_penalty",
            "detailed_weekend_points",
        ]].style.map(
            negative_style,
            subset=[
                "total_nc_penalty",
                "detailed_weekend_points",
            ],
        ),
        column_config={
            "Race": st.column_config.TextColumn(
                "Race",
                pinned=True,
            ),
            "display_name": "Driver",
            "Session": "Session",
            "Boost": st.column_config.TextColumn(
                "Boost",
                help="Boost recorded on the original driver selection.",
            ),
            "total_nc_penalty": st.column_config.NumberColumn(
                "Penalty",
                format="%.0f",
            ),
            "detailed_weekend_points": (
                st.column_config.NumberColumn(
                    "Weekend pts",
                    format="%.0f",
                )
            ),
        },
        hide_index=True,
        use_container_width=True,
    )

    st.caption(
        "Penalties and weekend points are base scores, "
        "before boosts and chip effects."
    )
