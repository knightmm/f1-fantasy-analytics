import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests

from config import API_URL, DEFAULT_TEAM

st.title("📊 League Analytics")

st.write(
    "Explore how teams selected their assets, "
    "used their budget and made strategic decisions."
)

SEASON = 2026



# DATA COLLECTION

@st.cache_data(ttl=300, show_spinner=False)
def fetch_analytics(endpoint, season, **filters):
    response = requests.get(
        f"{API_URL}/analytics/{endpoint}",
        params={"season": season, **filters},
        timeout=120,
    )

    response.raise_for_status()

    return pd.DataFrame(response.json())


with st.spinner("Loading historical league data..."):
    try:
        df = fetch_analytics(
            "league-assets",
            SEASON,
        )

        decisions_df = fetch_analytics(
            "team-decisions",
            SEASON,
        )

        performance_df = fetch_analytics(
            "asset-performance",
            SEASON,
            asset_type="DRIVER",
            active_only=True,
        )

        selections_df = fetch_analytics(
            "team-assets",
            SEASON,
            asset_type="DRIVER",
        )

        captaincy_df = fetch_analytics(
            "captaincy",
            SEASON,
        )

        constructor_selections_df = fetch_analytics(
            "team-assets",
            SEASON,
            asset_type="CONSTRUCTOR",
        )

        constructor_performance_df = fetch_analytics(
            "asset-performance",
            SEASON,
            asset_type="CONSTRUCTOR",
            active_only=True,
        )

    except requests.RequestException as error:
        st.error(f"Unable to load league analytics: {error}")
        st.stop()


if any(
    data.empty
    for data in [
        df,
        decisions_df,
        performance_df,
        selections_df,
        constructor_selections_df,
        constructor_performance_df,
    ]
):
    st.info("League analytics data is incomplete.")
    st.stop()



# ASSET LABELS

df["asset_id"] = df["asset_id"].astype(int)

df["asset_label"] = df["display_name"]

# Distinguish assets sharing the same display name.
duplicate_names = (
    df.groupby("display_name")["asset_id"]
    .nunique()
)

duplicate_names = duplicate_names[
    duplicate_names > 1
].index

duplicate_mask = df["display_name"].isin(duplicate_names)

df.loc[duplicate_mask, "asset_label"] = (
    df.loc[duplicate_mask, "display_name"]
    + " ("
    + df.loc[duplicate_mask, "asset_team_name"]
        .fillna("Unknown team")
    + ")"
)

# Fallback if name and constructor still do not identify
# an asset uniquely.
duplicate_labels = (
    df.groupby("asset_label")["asset_id"]
    .nunique()
)

ambiguous_labels = duplicate_labels[
    duplicate_labels > 1
].index

ambiguous_mask = df["asset_label"].isin(ambiguous_labels)

df.loc[ambiguous_mask, "asset_label"] = (
    df.loc[ambiguous_mask, "asset_label"]
    + " · "
    + df.loc[ambiguous_mask, "asset_id"].astype(str)
)


# RACE LABELS

race_order = (
    df[["race_number", "race_short_name"]]
    .drop_duplicates()
    .sort_values("race_number")
)

race_order["race_label"] = (
    "R"
    + race_order["race_number"].astype(str)
    + " · "
    + race_order["race_short_name"].fillna("")
)

race_labels = race_order.set_index(
    "race_number"
)["race_label"].to_dict()

df["race_label"] = df["race_number"].map(race_labels)


# TEAM SELECTION

team_options = sorted(
    decisions_df["team_name"].dropna().unique().tolist()
)

default_index = (
    team_options.index(DEFAULT_TEAM)
    if DEFAULT_TEAM in team_options
    else 0
)

selected_team = st.selectbox(
    "Your team",
    options=team_options,
    index=default_index,
    key="analytics_selected_team",
)

# VISUALISATION HELPERS

HIGHLIGHT_COLOR = "#E9B44C"
NEUTRAL_COLOR = "#64B6AC"


def team_bar_colors(team_names):
    return [
        HIGHLIGHT_COLOR if name == selected_team
        else NEUTRAL_COLOR
        for name in team_names
    ]


def metric_card(column, label, value, caption=None):
    with column:
        with st.container(border=True, height=140):
            st.metric(label, value)

            if caption:
                st.caption(caption)
                
                
# PAGE TABS

selection_tab, pricing_tab, captaincy_tab, dnf_tab = st.tabs(
    [
        "Asset Selection",
        "Value for Money",
        "x2 Boost",
        "DNFs",
    ]
)


# DNFs AND NON-CLASSIFICATIONS

with dnf_tab:

    st.subheader("Non-classifications by team")

    st.caption(
        "Which teams were most affected by "
        "non-classification penalties?"
    )

    metric = st.radio(
        "Measure",
        options=["Incidents", "Points lost"],
        horizontal=True,
        key="nc_metric",
    )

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

    if metric == "Incidents":
        nc_summary["Grand Prix"] = nc_summary["gp_count"]
        nc_summary["Sprint"] = nc_summary["sprint_count"]
        nc_summary["Qualifying"] = nc_summary["quali_count"]

    else:
        nc_summary["Grand Prix"] = -nc_summary["gp_penalty"]
        nc_summary["Sprint"] = -nc_summary["sprint_penalty"]
        nc_summary["Qualifying"] = -nc_summary["quali_penalty"]

    session_columns = [
        "Grand Prix",
        "Sprint",
        "Qualifying",
    ]

    nc_summary["total"] = nc_summary[
        session_columns
    ].sum(axis=1)

    nc_summary = nc_summary.sort_values(
        "total",
        ascending=True,
    )

    nc_summary["rank"] = (
        nc_summary["total"]
        .rank(method="min", ascending=False)
        .astype(int)
    )

    nc_summary["team_label"] = (
        nc_summary["rank"].astype(str)
        + ". "
        + nc_summary["team_name"]
    )

    fig = px.bar(
        nc_summary,
        x=session_columns,
        y="team_label",
        orientation="h",
        barmode="stack",
        color_discrete_map={
            "Grand Prix": "#C45C5C",
            "Sprint": "#D6A057",
            "Qualifying": "#7799BC",
        },
        hover_data=["weekends", "total"],
        labels={
            "value": metric,
            "team_name": "Team",
            "variable": "Session",
            "weekends": "Weekends played",
            "total": "Combined total",
        },
    )

    fig.update_layout(
        height=max(450, len(nc_summary) * 32 + 100),
        yaxis_title=None,
        legend_title=None,
        legend=dict(
            orientation="h",
            y=1.05,
            x=0,
        ),
        margin=dict(l=10, r=40, t=50, b=20),
        xaxis_range=[
            0,
            nc_summary["total"].max() * 1.15,
        ],
    )

    for _, team in nc_summary.iterrows():
        fig.add_annotation(
            x=team["total"],
            y=team["team_label"],
            text=f"{team['total']:,.0f}",
            showarrow=False,
            xanchor="left",
            xshift=5,
        )

    st.plotly_chart(
        fig,
        use_container_width=True,
    )

    st.caption(
        "Based on original driver selections. "
        "Points lost exclude boosts and chip effects."
    )


    # DRIVERS RESPONSIBLE FOR PENALTIES

    st.subheader("Drivers responsible for penalties")

    nc_selected_team = st.selectbox(
        "Team",
        options=["Entire league"] + sorted(
            selections_df["team_name"].unique().tolist()
        ),
        key="nc_selected_team",
    )

    nc_selections = selections_df.loc[
        selections_df["total_nc_count"] > 0
    ].copy()

    if nc_selected_team != "Entire league":
        nc_selections = nc_selections.loc[
        nc_selections["team_name"] == nc_selected_team
    ]

    nc_selections["negative_pick"] = (
        nc_selections["detailed_weekend_points"] < 0
    ).astype(int)

    driver_summary = (
        nc_selections.groupby(
            ["display_name"],
            as_index=False,
        )
        .agg(
            gp=("race_nc_count", "sum"),
            sprint=("sprint_nc_count", "sum"),
            quali=("qualifying_nc_count", "sum"),
            incidents=("total_nc_count", "sum"),
            points_lost=("total_nc_penalty", "sum"),
            affected_picks=("race_number", "size"),
            negative_picks=("negative_pick", "sum"),
            net_points=("detailed_weekend_points", "sum"),
        )
        .sort_values("points_lost")
        .reset_index(drop=True)
    )

    driver_summary["rank"] = (
        driver_summary["points_lost"]
        .rank(method="min", ascending=True)
        .astype(int)
    )

    st.dataframe(
        driver_summary[
            [
                "rank",
                "display_name",
                "gp",
                "sprint",
                "quali",
                "incidents",
                "points_lost",
                "affected_picks",
                "negative_picks",
                "net_points",
            ]
        ],
        column_config={
            "rank": "Rank",
            "display_name": "Driver",
            "gp": "GP",
            "sprint": "Sprint",
            "quali": "Quali",
            "incidents": "Total",
            "points_lost": st.column_config.NumberColumn(
                "Penalty points",
                format="%d",
            ),
            "affected_picks": "Affected picks",
            "negative_picks": "Negative picks",
            "net_points": st.column_config.NumberColumn(
                "Net points",
                format="%d",
            ),
        },
        hide_index=True,
        use_container_width=True,
    )

    st.caption(
        "Net points include all points scored during "
        "weekends affected by a non-classification."
    )






# 1 - ASSET SELECTION

with selection_tab:

    selection_type = st.radio(
        "Asset type",
        options=["DRIVER", "CONSTRUCTOR"],
        format_func=lambda value: value.title() + "s",
        horizontal=True,
        key="selection_asset_type",
    )

    is_driver = selection_type == "DRIVER"

    top_n = 5 if is_driver else 3
    roster_size = 5 if is_driver else 2
    asset_name = "driver" if is_driver else "constructor"

    performance = (
        performance_df if is_driver
        else constructor_performance_df
    ).copy()

    selections = (
        selections_df if is_driver
        else constructor_selections_df
    ).copy()

    # Rank assets by their base fantasy points each weekend

    performance = performance.loc[
        performance["detailed_weekend_points"].notna()
    ].copy()

    performance["performance_rank"] = (
        performance.groupby(
            ["season", "race_number"]
        )["detailed_weekend_points"]
        .rank(method="min", ascending=False)
    )

    # Attach performance data to original team selections

    ranked_picks = selections.loc[
        selections["is_original_selection"] == 1
    ].merge(
        performance[
            [
                "season",
                "race_number",
                "asset_id",
                "performance_rank",
                "detailed_weekend_points",
            ]
        ],
        on=["season", "race_number", "asset_id"],
        how="left",
        validate="many_to_one",
        suffixes=("", "_performance"),
    )

    ranked_picks["best_pick"] = (
        ranked_picks["performance_rank"] == 1
    ).astype(int)

    ranked_picks["top_two_pick"] = (
        ranked_picks["performance_rank"] <= 2
    ).astype(int)

    # Aggregate selections by team and race

    race_summary = (
        ranked_picks.groupby(
            ["team_name", "team_no", "race_number"],
            as_index=False,
        )
        .agg(
            best_selected=("best_pick", "max"),
            top_two_picks=("top_two_pick", "sum"),
            picks=("asset_id", "size"),
            scored_picks=("performance_rank", "count"),
            points=("detailed_weekend_points_performance", "sum"),
        )
    )

        # Only compare weekends with complete, scored rosters

    race_summary = race_summary.loc[
        (race_summary["picks"] == roster_size)
        & (race_summary["scored_picks"] == roster_size)
    ].copy()

    race_summary["both_top_selected"] = (
        race_summary["top_two_picks"] >= 2
    ).astype(int)

    selection_summary = (
        race_summary.groupby(
            ["team_name", "team_no"],
            as_index=False,
        )
        .agg(
            weekends=("race_number", "nunique"),
            best_weekends=("best_selected", "sum"),
            both_top_weekends=("both_top_selected", "sum"),
            total_points=("points", "sum"),
            total_picks=("picks", "sum"),
        )
    )

    selection_summary["best_accuracy"] = (
        100
        * selection_summary["best_weekends"]
        / selection_summary["weekends"]
    )

    selection_summary["both_top_accuracy"] = (
        100
        * selection_summary["both_top_weekends"]
        / selection_summary["weekends"]
    )

    selection_summary["points_per_pick"] = (
        selection_summary["total_points"]
        / selection_summary["total_picks"]
    )

        # SELECTED TEAM METRICS

    team_summary = selection_summary.loc[
        selection_summary["team_name"] == selected_team
    ]

    if not team_summary.empty:

        my_selection = team_summary.iloc[0]

        weekends = int(my_selection["weekends"])

        col1, col2 = st.columns(2)

        metric_card(
            col1,
            f"Highest-scoring {asset_name} selected",
            f"{int(my_selection['best_weekends'])} / {weekends}",
            f"{my_selection['best_accuracy']:.0f}% of race weekends",
        )

        metric_card(
            col2,
            "Both top scorers selected",
            f"{int(my_selection['both_top_weekends'])} / {weekends}",
            f"{my_selection['both_top_accuracy']:.0f}% of race weekends",
        )

    else:
        st.info("No complete scored rosters for this team.")
        
    
    # LEAGUE SELECTION QUALITY

    st.subheader("Picking the best")

    st.markdown(
        f"**How often did teams select the weekend's "
        f"highest-scoring {asset_name}?**"
    )

    chart_df = selection_summary.sort_values(
        "best_weekends",
        ascending=True,
    )

    fig = px.bar(
        chart_df,
        x="best_weekends",
        y="team_name",
        orientation="h",
        text="best_weekends",
        hover_data={
            "best_accuracy": ":.1f",
            "weekends": True,
        },
        labels={
            "best_weekends": "Successful race weekends",
            "team_name": "Team",
            "best_accuracy": "Success rate (%)",
            "weekends": "Eligible races",
        },
    )

    fig.update_traces(
        marker_color=team_bar_colors(chart_df["team_name"]),
        texttemplate="%{x:.0f}",
        textposition="outside",
        cliponaxis=False,
    )

    fig.update_layout(
        height=max(350, len(chart_df) * 30 + 100),
        yaxis_title=None,
        margin=dict(l=0, r=20, t=15, b=10),
        showlegend=False,
        bargap=0.4,
        font=dict(size=12),
    )

    fig.update_xaxes(
        rangemode="tozero",
        dtick=5,
        showgrid=True,
        gridcolor="rgba(128, 128, 128, 0.15)",
        zeroline=False,
        showline=False,
    )

    fig.update_yaxes(
        categoryorder="array",
        categoryarray=chart_df["team_name"].tolist(),
        showgrid=False,
        ticks="",
        showline=False,
    )

    st.plotly_chart(
        fig,
        use_container_width=True,
    )

    # ASSET POPULARITY

    st.subheader("League mainstays")

    st.markdown(
        f"**Which {asset_name}s appeared most frequently "
        "in league teams?**"
    )

    asset_df = df.loc[
        (df["asset_type"] == selection_type)
        & (df["is_active"] == 1)
    ].copy()

    popularity = (
        asset_df.groupby(
            ["asset_id", "asset_label"],
            as_index=False,
        )
        .agg(
            times_selected=("league_selection_count", "sum"),
            opportunities=("league_team_count", "sum"),
            races_available=("race_number", "nunique"),
        )
    )

    popularity["ownership"] = (
        100
        * popularity["times_selected"]
        / popularity["opportunities"].where(
            popularity["opportunities"] > 0
        )
    )

    top_assets = (
        popularity.nlargest(5, "ownership")
        .sort_values("ownership")
    )

    fig = px.bar(
        top_assets,
        x="ownership",
        y="asset_label",
        orientation="h",
        text="ownership",
        hover_data={
            "ownership": ":.1f",
            "times_selected": True,
            "races_available": True,
        },
        labels={
            "ownership": "League ownership (%)",
            "asset_label": asset_name.title(),
            "times_selected": "Total selections",
            "races_available": "Races available",
        },
    )

    fig.update_traces(
        marker_color=NEUTRAL_COLOR,
        texttemplate="%{x:.1f}%",
        textposition="outside",
        cliponaxis=False,
    )

    fig.update_layout(
        height=250,
        xaxis_range=[0, 115],
        yaxis_title=None,
        margin=dict(l=10, r=30, t=10, b=20),
        showlegend=False,
    )

    st.plotly_chart(
        fig,
        use_container_width=True,
    )

    st.caption("Ownership across available race weekends.")


# 2 - PRICING AND VALUE

with pricing_tab:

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
                chart_df["team_name"]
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

# 3 - CAPTAINCY

with captaincy_tab:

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
