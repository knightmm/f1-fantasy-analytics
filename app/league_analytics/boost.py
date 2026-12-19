import streamlit as st
import pandas as pd
import plotly.express as px


def render_boost(
    captaincy_df,
    performance_df,
    selections_df,
    race_labels,
    race_order,
):

    if captaincy_df.empty:
        st.info("No eligible captaincy data available.")

    else:

        st.subheader("Captaincy accuracy")

        st.caption(
            "How often did each team boost its best driver "
            "or the highest-scoring driver overall?"
        )

        captaincy_summary = (
            captaincy_df.groupby(
                ["team_name", "team_no"],
                as_index=False,
            )
            .agg(
                weekends=("race_number", "nunique"),
                best_in_roster=("optimal_roster_captain", "sum"),
                best_overall=("optimal_overall_captain", "sum"),
                owned_best=("selected_overall_best", "sum"),
                boost_points=("captain_points", "sum"),
                missed_points=("missed_roster_boost_points", "sum"),
                negative_boosts=("negative_captain", "sum"),
            )
        )

        captaincy_summary["Best in roster"] = (
            100
            * captaincy_summary["best_in_roster"]
            / captaincy_summary["weekends"]
        )

        captaincy_summary["Best overall"] = (
            100
            * captaincy_summary["best_overall"]
            / captaincy_summary["weekends"]
        )

        captaincy_summary["Owned best overall"] = (
            100
            * captaincy_summary["owned_best"]
            / captaincy_summary["weekends"]
        )

        captaincy_sort = st.radio(
            "Rank teams by",
            ["Best in roster", "Best overall"],
            horizontal=True,
            key="captaincy_accuracy_sort",
        )
        other_benchmark = (
            "Best overall" if captaincy_sort == "Best in roster"
            else "Best in roster"
        )

        captaincy_summary["rank"] = (
            captaincy_summary[captaincy_sort]
            .rank(method="min", ascending=False)
            .astype(int)
        )

        captaincy_summary["team_label"] = (
            captaincy_summary["rank"].astype(str)
            + ". "
            + captaincy_summary["team_name"]
        )

        captaincy_summary = captaincy_summary.sort_values(
            [captaincy_sort, other_benchmark, "missed_points", "team_name"],
            ascending=[True, True, False, False],
        )

        fig = px.bar(
            captaincy_summary,
            x=["Best in roster", "Best overall"],
            y="team_label",
            orientation="h",
            barmode="group",
            text_auto=".1f",
            color_discrete_map={
                "Best in roster": "#7799BC",
                "Best overall": "#2E9D65",
            },
            hover_data=[
                "weekends",
                "best_in_roster",
                "best_overall",
                "owned_best",
            ],
            labels={
                "value": "Captaincy accuracy (%)",
                "variable": "Benchmark",
                "team_label": "Team",
                "weekends": "Eligible weekends",
            },
        )

        fig.update_traces(
            texttemplate="%{x:.1f}%",
            textposition="outside",
            cliponaxis=False,
        )

        fig.update_layout(
            height=max(
                500,
                len(captaincy_summary) * 44 + 100,
            ),
            xaxis_range=[0, 115],
            yaxis_title=None,
            legend_title=None,
            legend=dict(
                orientation="h",
                y=1.05,
                x=0,
            ),
            margin=dict(l=10, r=30, t=50, b=20),
        )

        fig.update_yaxes(
            categoryorder="array",
            categoryarray=captaincy_summary["team_label"].tolist(),
        )

        st.plotly_chart(
            fig,
            use_container_width=True,
        )

        st.caption(
            "Tied highest-scoring drivers count as equally "
            "valid choices. Only eligible standard x2 "
            "captaincy weekends are included."
        )


        # MISSED CAPTAINCY POINTS

        st.subheader("Missed captaincy points")

        missed_column = "missed_points"

        missed_summary = captaincy_summary.sort_values(
            missed_column,
            ascending=False,
        ).copy()

        missed_summary["missed_rank"] = (
            missed_summary[missed_column]
            .rank(method="min", ascending=True)
            .astype(int)
        )

        missed_summary["missed_label"] = (
            missed_summary["missed_rank"].astype(str)
            + ". "
            + missed_summary["team_name"]
        )

        fig = px.bar(
            missed_summary,
            x=missed_column,
            y="missed_label",
            orientation="h",
            text=missed_column,
            hover_data=[
                "weekends",
                "boost_points",
                "negative_boosts",
            ],
            labels={
                missed_column: "Total missed points",
                "missed_label": "Team",
            },
        )

        fig.update_traces(
            marker_color="#D6A057",
            texttemplate="%{x:.0f}",
            textposition="outside",
            cliponaxis=False,
        )

        fig.update_layout(
            height=max(
                450,
                len(missed_summary) * 32 + 100,
            ),
            yaxis_title=None,
            xaxis_range=[
                0,
                max(
                    1,
                    missed_summary[missed_column].max() * 1.15,
                ),
            ],
            margin=dict(l=10, r=30, t=20, b=20),
        )

        fig.update_yaxes(
            categoryorder="array",
            categoryarray=missed_summary["missed_label"].tolist(),
        )

        st.plotly_chart(
            fig,
            use_container_width=True,
        )

        st.caption(
            "Additional points that could have been earned "
            "by boosting the best driver already in the roster. "
            "Totals cover eligible weekends only; some teams have "
            "fewer eligible weekends."
        )



        # CAPTAINCY SUMMARY TABLE

        st.subheader("League captaincy comparison")

        # Match the order of the accuracy ranking above.
        captaincy_table = captaincy_summary.iloc[::-1].copy()

        st.dataframe(
            captaincy_table[
                [
                    "rank",
                    "team_name",
                    "weekends",
                    "Best in roster",
                    "Best overall",
                    "Owned best overall",
                    "boost_points",
                    "missed_points",
                    "negative_boosts",
                ]
            ],
            column_config={
                "rank": "Rank",
                "team_name": "Team",
                "weekends": "Eligible races",
                "Best in roster": st.column_config.NumberColumn(
                    "Best in roster",
                    format="%.1f%%",
                ),
                "Best overall": st.column_config.NumberColumn(
                    "Best overall",
                    format="%.1f%%",
                ),
                "Owned best overall": st.column_config.NumberColumn(
                    "Owned best",
                    format="%.1f%%",
                ),
                "boost_points": "Boost points",
                "missed_points": "Missed points",
                "negative_boosts": "Negative boosts",
            },
            hide_index=True,
            use_container_width=True,
        )



        # RACE-BY-RACE HEATMAP

        st.subheader("Captaincy decisions by race")

        captaincy_history = captaincy_df.copy()


        # Identify the highest-scoring drivers overall

        overall_best = performance_df.copy()

        overall_best = overall_best.loc[
            overall_best["detailed_weekend_points"].notna()
        ]

        overall_best = overall_best.loc[
            overall_best["detailed_weekend_points"]
            == overall_best.groupby(
                ["season", "race_number"]
            )["detailed_weekend_points"].transform("max")
        ]

        overall_best = (
            overall_best.groupby(
                ["season", "race_number"],
                as_index=False,
            )
            .agg(
                overall_best_driver=(
                    "display_name",
                    lambda names: " / ".join(sorted(set(names))),
                )
            )
        )

        # Identify the highest-scoring drivers in each roster

        roster_best = selections_df.loc[
            selections_df["is_original_selection"] == 1
        ].copy()

        roster_keys = [
            "season",
            "race_number",
            "team_name",
            "team_no",
        ]

        roster_best = roster_best.loc[
            roster_best["detailed_weekend_points"].notna()
        ]

        roster_best = roster_best.loc[
            roster_best["detailed_weekend_points"]
            == roster_best.groupby(
                roster_keys
            )["detailed_weekend_points"].transform("max")
        ]

        roster_best = (
            roster_best.groupby(
                roster_keys,
                as_index=False,
            )
            .agg(
                roster_best_driver=(
                    "display_name",
                    lambda names: " / ".join(sorted(set(names))),
                )
            )
        )

        # Enrich the captaincy history

        captaincy_history = captaincy_history.merge(
            overall_best,
            on=["season", "race_number"],
            how="left",
            validate="many_to_one",
        )

        captaincy_history = captaincy_history.merge(
            roster_best,
            on=roster_keys,
            how="left",
            validate="one_to_one",
        )


        captaincy_history["race_label"] = (
            captaincy_history["race_number"].map(race_labels)
        )

        captaincy_history["decision"] = 0

        captaincy_history.loc[
            captaincy_history["optimal_roster_captain"] == 1,
            "decision",
        ] = 1

        captaincy_history.loc[
            captaincy_history["optimal_overall_captain"] == 1,
            "decision",
        ] = 2

        captaincy_matrix = captaincy_history.pivot(
            index="team_name",
            columns="race_label",
            values="decision",
        )

        captaincy_matrix = captaincy_matrix.reindex(
            index=captaincy_table["team_name"].tolist(),
            columns=race_order["race_label"].tolist(),
        )

        fig = px.imshow(
            captaincy_matrix,
            aspect="auto",
            zmin=0,
            zmax=2,
            color_continuous_scale=[
                [0.0, "#C45C5C"],
                [0.25, "#C45C5C"],
                [0.25, "#7799BC"],
                [0.75, "#7799BC"],
                [0.75, "#2E9D65"],
                [1.0, "#2E9D65"],
            ],
        )

        fig.update_layout(
            height=max(
                400,
                len(captaincy_matrix) * 28 + 130,
            ),
            xaxis_title=None,
            yaxis_title=None,
            coloraxis_colorbar=dict(
                tickvals=[0, 1, 2],
                ticktext=[
                    "Suboptimal",
                    "Best in roster",
                    "Best overall",
                ],
                title=None,
            ),
        )

        fig.update_xaxes(tickangle=-45)

        fig.update_traces(
            hovertemplate=(
                "%{y}<br>"
                "%{x}"
                "<extra></extra>"
            )
        )

        st.plotly_chart(
            fig,
            use_container_width=True,
        )

        st.caption(
            "Blank cells represent weekends that were "
            "not eligible for standard captaincy analysis."
        )


        # INDIVIDUAL TEAM HISTORY

        st.subheader("Individual captaincy decisions")

        captaincy_teams = sorted(captaincy_df["team_name"].unique().tolist())
        captaincy_team = st.selectbox(
            "Team",
            options=captaincy_teams,
            index=(
                captaincy_teams.index("In Search of Lost Sainz")
                if "In Search of Lost Sainz" in captaincy_teams else 0
            ),
            key="captaincy_selected_team",
        )

        team_history = captaincy_history.loc[
            captaincy_history["team_name"] == captaincy_team
        ].sort_values(
            ["missed_roster_boost_points", "race_number"],
            ascending=[False, True],
        ).copy()

        team_history["result"] = team_history["decision"].map({
            0: "Missed opportunity",
            1: "Best in roster",
            2: "Best overall",
        })

        col1, col2, col3 = st.columns(3)
        col1.metric(
            "Roster accuracy",
            f"{100 * team_history['optimal_roster_captain'].mean():.1f}%",
        )
        col2.metric(
            "Overall accuracy",
            f"{100 * team_history['optimal_overall_captain'].mean():.1f}%",
        )
        col3.metric(
            "Missed points",
            f"{team_history['missed_roster_boost_points'].sum():.0f}",
        )

        # Keep names and points together, so all three choices can be
        # compared side by side without a wide, repetitive table.
        def driver_and_points(name, points):
            if pd.isna(name) or pd.isna(points):
                return "—"
            return f"{name} ({points:+.0f})"

        team_history["Race"] = (
            team_history["race_number"].map(lambda n: f"R{int(n):02d}")
            + " · "
            + team_history["race_number"].map(
                race_order.set_index("race_number")["race_short_name"]
            ).fillna("")
        )
        for label, name_col, points_col in [
            ("Chosen x2", "captain_name", "captain_points"),
            ("Best in roster", "roster_best_driver", "roster_best_points"),
            ("Best overall", "overall_best_driver", "overall_best_points"),
        ]:
            team_history[label] = [
                driver_and_points(name, points)
                for name, points in zip(
                    team_history[name_col], team_history[points_col]
                )
            ]

        team_history["Missed pts"] = team_history[
            "missed_roster_boost_points"
        ]
        team_history["Decision"] = team_history["result"]

        st.caption(
            "Biggest missed opportunities first. Click Race to restore "
            "chronological order. Points in brackets are the driver’s "
            "base score (the extra points from a standard x2 boost). "
            "Missed points compare the chosen driver with the best driver "
            "already in your roster."
        )

        st.dataframe(
            team_history[
                ["Race", "Missed pts", "Chosen x2", "Best in roster",
                 "Best overall", "Decision"]
            ],
            column_config={
                "Race": st.column_config.TextColumn("Race", pinned=True),
                "Missed pts": st.column_config.NumberColumn(
                    "Missed pts", format="%.0f"
                ),
            },
            hide_index=True,
            use_container_width=True,
        )
