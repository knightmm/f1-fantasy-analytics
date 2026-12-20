
import streamlit as st
import pandas as pd
import plotly.express as px

from league_analytics.shared import (
    metric_card,
    team_bar_colors,
    highlight_team_row,
)


def render_boost(
    df,
    captaincy_df,
    performance_df,
    selections_df,
    race_order,
    selected_team,
):
    if captaincy_df.empty:
        st.info("No eligible x2 boost data available.")
        return

    # LEAGUE SUMMARY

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

    captaincy_summary["missed_per_weekend"] = (
        captaincy_summary["missed_points"]
        / captaincy_summary["weekends"]
    )

    # METRIC CARDS

    selected_summary = captaincy_summary.loc[
        captaincy_summary["team_name"] == selected_team
    ]

    col1, col2, col3 = st.columns(3)

    if selected_summary.empty:
        metric_card(col1, "Optimal boosts", "—")
        metric_card(col2, "Boost points earned", "—")
        metric_card(col3, "Missed points", "—")

        st.caption(
            "No eligible standard x2 boost weekends "
            "for the selected team."
        )

    else:
        weekends = selected_summary["weekends"].sum()
        optimal = selected_summary["best_in_roster"].sum()
        boost_points = selected_summary["boost_points"].sum()
        missed_points = selected_summary["missed_points"].sum()

        metric_card(
            col1,
            "Optimal boosts",
            f"{100 * optimal / weekends:.0f}%",
            f"{optimal:.0f} of {weekends} eligible weekends",
        )

        metric_card(
            col2,
            "Boost points earned",
            f"{boost_points:,.0f}",
            f"{boost_points / weekends:.1f} per eligible weekend",
        )

        metric_card(
            col3,
            "Missed points",
            f"{missed_points:,.0f}",
            f"{missed_points / weekends:.1f} per eligible weekend",
        )

    # MISSED BOOST POINTS

    st.subheader("How costly were suboptimal boosts?")

    st.caption(
        "Additional points each team could have earned "
        "by boosting its highest-scoring available driver."
    )

    missed_summary = captaincy_summary.sort_values(
        "missed_points",
        ascending=False,
    ).copy()

    fig = px.bar(
        missed_summary,
        x="missed_points",
        y="team_name",
        orientation="h",
        text="missed_points",
        hover_data={
            "weekends": True,
            "missed_per_weekend": ":.1f",
            "boost_points": True,
        },
        labels={
            "team_name": "Team",
            "missed_points": "Missed points",
            "weekends": "Eligible weekends",
            "missed_per_weekend": "Missed points per weekend",
            "boost_points": "Boost points earned",
        },
    )

    fig.update_traces(
        marker_color=team_bar_colors(
            missed_summary["team_name"],
            selected_team,
        ),
        texttemplate="%{x:.0f}",
        textposition="outside",
        cliponaxis=False,
    )

    fig.update_layout(
        height=max(400, len(missed_summary) * 32 + 100),
        yaxis_title=None,
        xaxis_range=[
            0,
            max(1, missed_summary["missed_points"].max() * 1.15),
        ],
        margin=dict(l=10, r=30, t=20, b=20),
    )

    fig.update_yaxes(
        categoryorder="array",
        categoryarray=missed_summary["team_name"].tolist(),
    )

    st.plotly_chart(
        fig,
        use_container_width=True,
    )

    # LEAGUE COMPARISON

    st.subheader("How did teams compare?")

    captaincy_table = captaincy_summary.sort_values(
        ["missed_points", "Best in roster"],
        ascending=[True, False],
    ).copy()

    table_columns = [
        "team_name",
        "boost_points",
        "Best in roster",
        "missed_points",
        "Owned best overall",
        "Best overall",
        "negative_boosts",
        "weekends",
    ]

    st.dataframe(
        captaincy_table[table_columns].style.apply(
            highlight_team_row,
            axis=1,
            selected_team=selected_team,
        ),
        column_config={
            "team_name": st.column_config.TextColumn(
                "Team",
                pinned=True,
                width="medium",
            ),
            "boost_points": st.column_config.NumberColumn(
                "x2 pts",
                format="%.0f",
                help="Extra points earned through standard x2 boosts.",
            ),
            "Best in roster": st.column_config.NumberColumn(
                "Best roster pick",
                format="%.0f%%",
                help="Percentage of weekends you boosted "
                     "your highest-scoring driver.",
            ),
            "missed_points": st.column_config.NumberColumn(
                "Roster pts missed",
                format="%.0f",
                help="Extra points you could have earned by "
                     "boosting the best driver already in your roster.",
            ),
            "Owned best overall": st.column_config.NumberColumn(
                "Owned race best",
                format="%.0f%%",
                help="Percentage of weekends your roster included "
                     "the highest-scoring driver overall.",
            ),
            "Best overall": st.column_config.NumberColumn(
                "Best race pick",
                format="%.0f%%",
                help="Percentage of weekends you boosted "
                     "the highest-scoring driver overall.",
            ),
            "negative_boosts": st.column_config.NumberColumn(
                "Negative x2",
                format="%d",
                help="Number of weekends with a negative boost.",
            ),
            "weekends": st.column_config.NumberColumn(
                "Races",
                format="%d",
                help="Number of eligible standard x2 weekends.",
            ),
        },
        hide_index=True,
        use_container_width=True,
    )

    st.caption(
        "Roster metrics evaluate your boost decisions. "
        "Race metrics also reflect your driver selections."
    )

    # INDIVIDUAL BOOST HISTORY

    st.subheader("Where did you miss opportunities?")

    team_history = captaincy_df.loc[
        captaincy_df["team_name"] == selected_team
    ].copy()

    if team_history.empty:
        st.info("No eligible boost history for the selected team.")
        return

    # Identify the highest-scoring drivers overall.

    price_keys = ["season", "race_number", "asset_id"]

    driver_prices = df.loc[
        (df["asset_type"] == "DRIVER")
        & (df["value"] > 0),
        price_keys + ["value"],
    ].copy()

    driver_prices = driver_prices.rename(
        columns={"value": "driver_price"}
    )
    
    overall_best = performance_df.loc[
        (performance_df["has_scoring_events"] == 1)
        & performance_df["detailed_weekend_points"].notna()
    ].copy()

    overall_best = overall_best.loc[
        overall_best["detailed_weekend_points"]
        == overall_best.groupby(
            ["season", "race_number"]
        )["detailed_weekend_points"].transform("max")
    ]

    overall_best = overall_best.merge(
        driver_prices,
        on=price_keys,
        how="left",
        validate="one_to_one",
    )

    ownership_keys = [
        "season",
        "race_number",
        "team_name",
        "team_no",
    ]

    owned_drivers = selections_df.loc[
        (selections_df["is_original_selection"] == 1)
        & (selections_df["team_name"] == selected_team),
        ownership_keys + ["asset_id"],
    ].drop_duplicates().copy()

    owned_drivers["already_owned"] = True

    overall_best = team_history[ownership_keys].merge(
        overall_best,
        on=["season", "race_number"],
        how="left",
        validate="many_to_many",
    )

    overall_best = overall_best.merge(
        owned_drivers,
        on=ownership_keys + ["asset_id"],
        how="left",
        validate="many_to_one",
    )

    overall_best["already_owned"] = (
        overall_best["already_owned"].eq(True)
    )

    overall_best = (
        overall_best.sort_values(
            ["already_owned", "driver_price", "asset_id"],
            ascending=[False, True, True],
            na_position="last",
        )
        .drop_duplicates(subset=ownership_keys)
        .rename(
            columns={
                "display_name": "overall_best_driver",
                "driver_price": "overall_best_price",
            }
        )
    )

    overall_best = overall_best[
        ownership_keys + [
            "overall_best_driver",
            "overall_best_price",
            "already_owned",
        ]
    ]
    
    # Identify the highest-scoring drivers in the selected roster.

    roster_best = selections_df.loc[
        (selections_df["is_original_selection"] == 1)
        & (selections_df["team_name"] == selected_team)
        & selections_df["detailed_weekend_points"].notna()
    ].copy()

    roster_keys = [
        "season",
        "race_number",
        "team_name",
        "team_no",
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

    # Enrich the selected team's boost history.

    team_history = team_history.merge(
        overall_best,
        on=roster_keys,
        how="left",
        validate="one_to_one",
    )

    team_history = team_history.merge(
        roster_best,
        on=roster_keys,
        how="left",
        validate="one_to_one",
    )

    captain_prices = selections_df.loc[
        (selections_df["is_original_selection"] == 1)
        & (selections_df["is_captain"] == 1)
        & (selections_df["team_name"] == selected_team),
        roster_keys + ["asset_id"],
    ].copy()

    captain_prices = captain_prices.merge(
        driver_prices,
        on=price_keys,
        how="left",
        validate="many_to_one",
    )

    captain_prices = captain_prices.rename(
        columns={"driver_price": "captain_price"}
    )

    team_history = team_history.merge(
        captain_prices[roster_keys + ["captain_price"]],
        on=roster_keys,
        how="left",
        validate="one_to_one",
    )
    
    
    def driver_and_points(name, points, price=None):
        if pd.isna(name) or pd.isna(points):
            return "—"

        name = " / ".join(
            part.split(". ", 1)[-1]
            for part in name.split(" / ")
        )

        if pd.notna(price):
            return f"{name} ({points:+.0f} | {price:.1f})"

        return f"{name} ({points:+.0f})"

    team_history["Race"] = (
        team_history["race_number"].map(lambda n: f"R{int(n):02d}")
        + " · "
        + team_history["race_number"].map(
            race_order.set_index("race_number")["race_short_name"]
        ).fillna("")
    )

    team_history["Chosen x2"] = [
        driver_and_points(name, points, price)
        for name, points, price in zip(
            team_history["captain_name"],
            team_history["captain_points"],
            team_history["captain_price"],
        )
    ]

    team_history["Best roster"] = [
        driver_and_points(name, points)
        for name, points in zip(
            team_history["roster_best_driver"],
            team_history["roster_best_points"],
        )
    ]

    team_history["Best race"] = [
        driver_and_points(
            name,
            points,
            None if owned else price,
        )
        for name, points, price, owned in zip(
            team_history["overall_best_driver"],
            team_history["overall_best_points"],
            team_history["overall_best_price"],
            team_history["already_owned"],
        )
    ]
    team_history["Roster gap"] = team_history[
        "missed_roster_boost_points"
    ]

    team_history["Race gap"] = team_history[
        "missed_overall_boost_points"
    ]

    team_history["Price Δ"] = (
        team_history["overall_best_price"]
        - team_history["captain_price"]
    ).round(1)
    
    owned_best = team_history["selected_overall_best"] == 1

    team_history.loc[
        team_history["already_owned"],
        "Price Δ",
    ] = float("nan")
    
    team_history = team_history.sort_values(
        ["Roster gap", "Race gap", "race_number"],
        ascending=[False, False, True],
    )

    st.caption(
        f"{selected_team} · Largest roster gaps first."
    )
    
    def highlight_owned_driver(row):
        styles = [""] * len(row)

        if team_history.loc[row.name, "already_owned"]:
            styles[row.index.get_loc("Best race")] = (
                "background-color: rgba(46, 157, 101, 0.25)"
            )

        return styles

    st.dataframe(
        team_history[[
            "Race",
            "Chosen x2",
            "Best roster",
            "Roster gap",
            "Best race",
            "Race gap",
            "Price Δ",
        ]].style.apply(
            highlight_owned_driver,
            axis=1,
        ).map(
            lambda value: (
                "color: #2E9D65"
                if pd.notna(value) and value < 0
                else ""
            ),
            subset=["Price Δ"],
        ),
        column_config={
            "Race": st.column_config.TextColumn(
                "Race",
                pinned=True,
            ),
            "Roster gap": st.column_config.NumberColumn(
                "Roster gap",
                format="%.0f",
                help="Extra boost points available from "
                     "your existing roster.",
            ),
            "Race gap": st.column_config.NumberColumn(
                "Race gap",
                format="%.0f",
                help="Difference between the chosen driver's "
                     "score and the highest score overall, "
                     "regardless of budget or roster.",
            ),
                        "Price Δ": st.column_config.NumberColumn(
                "Δ $m",
                format="%+.1f",
                help=(
                    "Best race driver's price minus chosen "
                    "driver's price. Negative means cheaper."
                ),
            ),
        },
        hide_index=True,
        use_container_width=True,
    )

    st.caption(
        "Green cells indicate race-best drivers already owned. "
        "Prices ($m) are recorded race prices. "
        "Price gaps exclude owned drivers and ignore transfer constraints."
    )