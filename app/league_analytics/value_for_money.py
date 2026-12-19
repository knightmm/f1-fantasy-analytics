import streamlit as st
import pandas as pd
import plotly.express as px

from league_analytics.shared import (
    metric_card,
    team_bar_colors,
)


def render_value_for_money(
    df,
    performance_df,
    selections_df,
    constructor_selections_df,
    selected_team,
):

    tier_order = ["Premium", "Mid-tier", "Budget"]
    tier_colors = {
        "Budget": "#7799BC",
        "Mid-tier": "#D6A057",
        "Premium": "#2E9D65",
    }
    tier_keys = ["season", "race_number", "asset_id", "asset_type"]
    tier_prices = df.loc[
        (df["is_active"] == 1) & (df["value"] > 0),
        tier_keys + ["value"],
    ].copy()
    tier_prices["price_rank"] = tier_prices.groupby(
        ["season", "race_number", "asset_type"]
    )["value"].rank(method="min")
    tier_prices["price_tier"] = "Premium"

    for kind, budget_limit, mid_limit in [
        ("DRIVER", 8, 15), ("CONSTRUCTOR", 4, 8)
    ]:
        kind_mask = tier_prices["asset_type"] == kind
        tier_prices.loc[
            kind_mask & (tier_prices["price_rank"] <= mid_limit),
            "price_tier",
        ] = "Mid-tier"
        tier_prices.loc[
            kind_mask & (tier_prices["price_rank"] <= budget_limit),
            "price_tier",
        ] = "Budget"

    race_keys = ["season", "race_number"]
    team_keys = ["team_name", "team_no"]

    budget_drivers = tier_prices.loc[
        (tier_prices["asset_type"] == "DRIVER")
        & (tier_prices["price_tier"] == "Budget")
    ].copy()

    budget_drivers = budget_drivers.merge(
        performance_df[
            race_keys + ["asset_id", "detailed_weekend_points"]
        ],
        on=race_keys + ["asset_id"],
        how="inner",
        validate="one_to_one",
    ).dropna(subset=["detailed_weekend_points"])

    original_driver_picks = selections_df.loc[
        selections_df["is_original_selection"] == 1
    ].copy()

    budget_selections = original_driver_picks[
        team_keys + race_keys + ["asset_id"]
    ].merge(
        budget_drivers[
            race_keys + [
                "asset_id",
                "value",
                "detailed_weekend_points",
            ]
        ],
        on=race_keys + ["asset_id"],
        how="inner",
        validate="many_to_one",
    )

    budget_selections["positive_pick"] = (
        budget_selections["detailed_weekend_points"] > 0
    ).astype(int)

    budget_summary = (
        budget_selections.groupby(team_keys, as_index=False)
        .agg(
            budget_picks=("asset_id", "size"),
            positive_picks=("positive_pick", "sum"),
            avg_points=("detailed_weekend_points", "mean"),
            avg_price=("value", "mean"),
        )
    )

    budget_summary["positive_rate"] = (
        100
        * budget_summary["positive_picks"]
        / budget_summary["budget_picks"]
    )

    # SELECTED TEAM METRICS

    team_budget = budget_summary.loc[
        budget_summary["team_name"] == selected_team
    ]

    team_races = original_driver_picks.loc[
        original_driver_picks["team_name"] == selected_team,
        "race_number",
    ].nunique()

    col1, col2, col3 = st.columns(3)

    if not team_budget.empty and team_races > 0:

        my_budget = team_budget.iloc[0]

        metric_card(
            col1,
            "Budget drivers per race",
            f"{my_budget['budget_picks'] / team_races:.1f}",
            "Average selections",
        )

        metric_card(
            col2,
            "Positive budget picks",
            f"{my_budget['positive_rate']:.0f}%",
            f"{int(my_budget['positive_picks'])} of "
            f"{int(my_budget['budget_picks'])} picks",
        )

        metric_card(
            col3,
            "Points per budget pick",
            f"{my_budget['avg_points']:.1f}",
            "Before boosts and chips",
        )

    else:

        metric_card(
            col1,
            "Budget drivers per race",
            "—",
        )

        metric_card(
            col2,
            "Positive budget picks",
            "—",
        )

        metric_card(
            col3,
            "Points per budget pick",
            "—",
        )

    tier_picks = pd.concat(
        [selections_df, constructor_selections_df], ignore_index=True
    )
    tier_picks = tier_picks.loc[
        tier_picks["is_original_selection"] == 1
    ].merge(
        tier_prices[tier_keys + ["price_tier"]],
        on=tier_keys, how="left", validate="many_to_one",
    )

    st.subheader("Where did the points come from?")

    st.markdown(
        "**Season points contributed by each price tier**"
    )

    filter_col, view_col = st.columns([3, 2])

    with filter_col:
        tier_scope = st.segmented_control(
            "Assets included",
            ["All assets", "Drivers", "Constructors"],
            default="All assets",
            selection_mode="single",
            label_visibility="collapsed",
            key="tier_scope_segmented",
        )

    with view_col:
        contribution_view = st.segmented_control(
            "Show contributions as",
            ["Points", "Percentage"],
            default="Points",
            selection_mode="single",
            label_visibility="collapsed",
            key="tier_contribution_segmented",
        )

    tier_scope = tier_scope or "All assets"
    contribution_view = contribution_view or "Points"

    if tier_scope != "All assets":
        tier_picks = tier_picks.loc[
            tier_picks["asset_type"] == (
                "DRIVER" if tier_scope == "Drivers"
                else "CONSTRUCTOR"
            )
        ].copy()

    missing = (
        tier_picks["price_tier"].isna()
        | tier_picks["detailed_weekend_points"].isna()
    )

    tier_picks = tier_picks.loc[~missing].copy()

    tier_picks["tier_team"] = tier_picks["team_name"]
    duplicate_teams = (
        tier_picks.groupby("team_name")["team_no"].transform("nunique") > 1
    )
    tier_picks.loc[duplicate_teams, "tier_team"] += (
        " (#" + tier_picks.loc[duplicate_teams, "team_no"].astype(str) + ")"
    )

    if not tier_picks.empty:
        tier_season = tier_picks.pivot_table(
            index="tier_team", columns="price_tier",
            values="detailed_weekend_points", aggfunc="sum", fill_value=0,
        ).reindex(columns=tier_order, fill_value=0)
        tier_season["Total"] = tier_season.sum(axis=1)
        tier_season = tier_season.sort_values("Total").reset_index()

        tier_display = tier_season.copy()

        if contribution_view == "Percentage":
            tier_display[tier_order] = (
                tier_display[tier_order]
                .div(
                    tier_display["Total"].where(
                        tier_display["Total"] > 0
                    ),
                    axis=0,
                )
                * 100
            )

            axis_label = "Share of net points (%)"
            bar_text_format = ".0f"

        else:
            axis_label = "Base fantasy points"
            bar_text_format = ".0f"

        fig = px.bar(
            tier_display,
            x=tier_order,
            y="tier_team",
            orientation="h",
            barmode="relative",
            color_discrete_map=tier_colors,
            text_auto=bar_text_format,
            hover_data=["Total"],
            labels={
                "value": axis_label,
                "variable": "Price tier",
                "tier_team": "Team",
            },
        )

        if contribution_view == "Percentage":
            fig.update_traces(
                texttemplate="%{x:.0f}%",
                hovertemplate=(
                    "%{y}<br>"
                    "Contribution: %{x:.1f}%"
                    "<extra>%{fullData.name}</extra>"
                ),
            )
            fig.update_xaxes(ticksuffix="%")

        fig.update_traces(
            textangle=0,
            textposition="inside",
            insidetextanchor="middle",
        )

        # Show negative contributions in red
        for trace in fig.data:
            trace.marker.color = [
                "#B84C4C" if points < 0
                else tier_colors[trace.name]
                for points in trace.x
            ]

        fig.update_layout(
            height=max(350, len(tier_season) * 30 + 70),
            yaxis_title=None,
            legend_title=None,
            legend=dict(
                orientation="h",
                y=1.02,
                yanchor="bottom",
                x=0,
            ),
            uniformtext_minsize=10,
            uniformtext_mode="hide",
            margin=dict(l=10, r=20, t=35, b=20),
            bargap=0.25,
        )
        fig.update_yaxes(
            categoryorder="array",
            categoryarray=tier_season["tier_team"].tolist(),
        )

        fig.update_xaxes(
            zeroline=True,
            zerolinewidth=1,
            zerolinecolor="#888888",
        )

        st.plotly_chart(fig, use_container_width=True)

    else:
        st.info("No scored selections available for this asset type.")

    with st.expander("How are price tiers defined?"):
        st.markdown(
            """
            Assets are grouped by their relative price
            at each race weekend.

            | Price tier | Drivers | Constructors |
            |---|---|---|
            | Premium | 7 most expensive | 3 most expensive |
            | Mid-tier | Middle 7 | Middle 4 |
            | Budget | 8 cheapest | 4 cheapest |

            Equal prices share the same rank, so the number
            of assets in each tier may vary.

            All points shown are before boosts and chips.
            """
        )

    st.divider()

        # BUDGET DRIVER SELECTION QUALITY

    st.subheader("Making the most of cheaper drivers")

    st.markdown(
        "**How often did budget driver selections score positive points?**"
    )



    chart_df = budget_summary.sort_values(
        "positive_rate"
    ).copy()

    if not chart_df.empty:

        fig = px.bar(
            chart_df,
            x="positive_rate",
            y="team_name",
            orientation="h",
            text="positive_rate",
            hover_data={
                "positive_picks": True,
                "budget_picks": True,
                "avg_points": ":.1f",
                "avg_price": ":.1f",
            },
            labels={
                "positive_rate": "Positive picks (%)",
                "team_name": "Team",
                "positive_picks": "Positive picks",
                "budget_picks": "Total budget picks",
                "avg_points": "Points per pick",
                "avg_price": "Average price ($m)",
            },
        )

        fig.update_traces(
            marker_color=team_bar_colors(
                chart_df["team_name"],
                selected_team,
            ),
            texttemplate="%{x:.0f}%",
            textposition="outside",
            cliponaxis=False,
        )

        fig.update_yaxes(
            categoryorder="array",
            categoryarray=chart_df["team_name"].tolist(),
        )

        fig.update_layout(
            height=max(350, len(chart_df) * 30 + 100),
            xaxis_range=[0, 115],
            yaxis_title=None,
            margin=dict(l=10, r=30, t=20, b=20),
            bargap=0.4,
        )

        st.plotly_chart(fig, use_container_width=True)

    else:
        st.info("No scored budget driver selections available.")

    st.caption(
        "Budget picks: selections from the eight cheapest "
        "active drivers each weekend, including price ties. "
        "Each driver selection counts once per weekend. "
        "Positive picks score more than zero points."
    )

    # BUDGET DRIVER COMPARISON TABLE

    st.markdown("#### Budget driver choices by team")

    team_weekends = (
        original_driver_picks.groupby(
            team_keys, as_index=False
        )
        .agg(
            weekends=("race_number", "nunique")
        )
    )

    budget_table = team_weekends.merge(
        budget_summary,
        on=team_keys,
        how="left",
        validate="one_to_one",
    )

    budget_table["budget_picks"] = (
        budget_table["budget_picks"].fillna(0).astype(int)
    )

    budget_table["picks_per_race"] = (
        budget_table["budget_picks"]
        / budget_table["weekends"]
    )

    budget_table = budget_table.sort_values(
        "positive_rate",
        ascending=False,
    )

    budget_table = budget_table[
        [
            "team_name",
            "budget_picks",
            "picks_per_race",
            "positive_rate",
            "avg_points",
            "avg_price",
        ]
    ].rename(columns={
        "team_name": "Team",
        "budget_picks": "Season picks",
        "picks_per_race": "Picks / race",
        "positive_rate": "Positive picks (%)",
        "avg_points": "Pts / pick",
        "avg_price": "Avg. price ($m)",
    })

    def highlight_budget_team(row):
        if row["Team"] == selected_team:
            return [
                "background-color: rgba(233, 180, 76, 0.15);"
            ] * len(row)
        return [""] * len(row)

    styled_budget_table = (
        budget_table.style
        .apply(highlight_budget_team, axis=1)
        .format({
            "Season picks": "{:.0f}",
            "Picks / race": "{:.1f}",
            "Positive picks (%)": "{:.0f}%",
            "Pts / pick": "{:.1f}",
            "Avg. price ($m)": "{:.1f}",
        }, na_rep="—")
    )

    st.dataframe(
        styled_budget_table,
        hide_index=True,
        use_container_width=True,
        height=35 * (len(budget_table) + 1) + 3,
        column_config={
            "Team": st.column_config.TextColumn(
                "Team", pinned=True
            ),
        },
    )
