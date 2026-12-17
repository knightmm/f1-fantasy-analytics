import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests

from config import API_URL


st.title("📊 League Analytics")

st.write(
    "Compare how league teams spent their budget, chose their assets, "
    "used the x2 boost and were affected by non-classifications."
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


# PAGE TABS

pricing_tab, selection_tab, captaincy_tab, dnf_tab = st.tabs(
    [
        "Pricing & Value",
        "Asset Selection",
        "Captaincy",
        "DNFs & Non-classifications",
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

    selected_team = st.selectbox(
        "Team",
        options=["Entire league"] + sorted(
            selections_df["team_name"].unique().tolist()
        ),
        key="nc_selected_team",
    )

    nc_selections = selections_df.loc[
        selections_df["total_nc_count"] > 0
    ].copy()

    if selected_team != "Entire league":
        nc_selections = nc_selections.loc[
            nc_selections["team_name"] == selected_team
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

    st.subheader("Picking the weekend’s top scorers")

    st.caption(
        "How often did each team select the highest-scoring "
        "assets of the weekend?"
    )

    # Combine driver and constructor data

    all_selections = pd.concat(
        [selections_df, constructor_selections_df],
        ignore_index=True,
    )

    all_performance = pd.concat(
        [performance_df, constructor_performance_df],
        ignore_index=True,
    )

    all_performance = all_performance.loc[
        all_performance["detailed_weekend_points"].notna()
    ].copy()

    # Rank assets within each race and asset type

    all_performance["performance_rank"] = (
        all_performance.groupby(
            ["season", "race_number", "asset_type"]
        )["detailed_weekend_points"]
        .rank(method="min", ascending=False)
    )

    # Attach performance ranks to original league selections

    ranked_selections = all_selections.loc[
        all_selections["is_original_selection"] == 1
    ].merge(
        all_performance[
            [
                "season",
                "race_number",
                "asset_id",
                "asset_type",
                "performance_rank",
            ]
        ],
        on=[
            "season",
            "race_number",
            "asset_id",
            "asset_type",
        ],
        how="left",
        validate="many_to_one",
    )

    ranked_selections["best_asset"] = (
        ranked_selections["performance_rank"] == 1
    ).astype(int)

    # Did each team own the best asset that weekend?

    race_selection_summary = (
        ranked_selections.groupby(
            [
                "season",
                "race_number",
                "team_name",
                "team_no",
                "asset_type",
            ],
            as_index=False,
        )
        .agg(
            selected_best=("best_asset", "max"),
            picks=("asset_id", "size"),
        )
    )

    selection_accuracy = (
        race_selection_summary.groupby(
            ["team_name", "team_no", "asset_type"],
            as_index=False,
        )
        .agg(
            weekends=("race_number", "nunique"),
            best_selected=("selected_best", "sum"),
        )
    )

    selection_accuracy["accuracy"] = (
        100
        * selection_accuracy["best_selected"]
        / selection_accuracy["weekends"]
    )

    selection_accuracy["Asset"] = (
        selection_accuracy["asset_type"]
        .map({
            "DRIVER": "Best driver",
            "CONSTRUCTOR": "Best constructor",
        })
    )

    accuracy_matrix = selection_accuracy.pivot(
        index=["team_name", "team_no"],
        columns="Asset",
        values="accuracy",
    ).reset_index()

    accuracy_matrix["rank"] = (
        accuracy_matrix["Best driver"]
        .rank(method="min", ascending=False)
        .astype(int)
    )

    accuracy_matrix["team_label"] = (
        accuracy_matrix["rank"].astype(str)
        + ". "
        + accuracy_matrix["team_name"]
    )

    accuracy_matrix = accuracy_matrix.sort_values(
        ["Best driver", "Best constructor"],
        ascending=True,
    )

    fig = px.bar(
        accuracy_matrix,
        x=["Best driver", "Best constructor"],
        y="team_label",
        orientation="h",
        barmode="group",
        text_auto=".1f",
        color_discrete_map={
            "Best driver": "#7799BC",
            "Best constructor": "#2E9D65",
        },
        labels={
            "value": "Weekends selected (%)",
            "variable": "Asset",
            "team_label": "Team",
        },
    )

    fig.update_traces(
        texttemplate="%{x:.1f}%",
        textposition="outside",
        cliponaxis=False,
    )

    fig.update_layout(
        height=max(500, len(accuracy_matrix) * 44 + 100),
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

    st.plotly_chart(fig, use_container_width=True)

    st.caption(
        "Based on original selections and base weekend "
        "points, before boosts and chip effects. "
        "Teams are ranked by driver selection accuracy."
    )


    # SELECTION QUALITY

    st.subheader("Share of picks among the top scorers")

    st.caption(
        "How many of each team's picks were among "
        "the weekend's strongest performers?"
    )

    quality_type = st.radio(
        "Asset type",
        options=["DRIVER", "CONSTRUCTOR"],
        format_func=lambda value: value.title() + "s",
        horizontal=True,
        key="selection_quality_type",
    )

    top_n = 5 if quality_type == "DRIVER" else 3

    quality_df = ranked_selections.loc[
        ranked_selections["asset_type"] == quality_type
    ].copy()

    quality_df["top_pick"] = (
        quality_df["performance_rank"] <= top_n
    ).astype(int)

    quality_summary = (
        quality_df.groupby(
            ["team_name", "team_no"],
            as_index=False,
        )
        .agg(
            picks=("asset_id", "size"),
            top_picks=("top_pick", "sum"),
            weekends=("race_number", "nunique"),
        )
    )

    quality_summary["top_pick_percentage"] = (
        100
        * quality_summary["top_picks"]
        / quality_summary["picks"]
    )

    quality_summary["rank"] = (
        quality_summary["top_pick_percentage"]
        .rank(method="min", ascending=False)
        .astype(int)
    )

    quality_summary["team_label"] = (
        quality_summary["rank"].astype(str)
        + ". "
        + quality_summary["team_name"]
    )

    quality_summary = quality_summary.sort_values(
        "top_pick_percentage"
    )

    fig = px.bar(
        quality_summary,
        x="top_pick_percentage",
        y="team_label",
        orientation="h",
        text="top_pick_percentage",
        hover_data=[
            "top_picks",
            "picks",
            "weekends",
        ],
        labels={
            "top_pick_percentage": f"Top {top_n} picks (%)",
            "team_label": "Team",
            "top_picks": f"Top {top_n} selections",
            "picks": "Total selections",
            "weekends": "Weekends played",
        },
    )

    fig.update_traces(
        marker_color="#7799BC",
        texttemplate="%{x:.1f}%",
        textposition="outside",
        cliponaxis=False,
    )

    fig.update_layout(
        height=max(450, len(quality_summary) * 32 + 100),
        xaxis_range=[0, 115],
        yaxis_title=None,
        margin=dict(l=10, r=30, t=20, b=20),
    )

    st.plotly_chart(fig, use_container_width=True)

    st.caption(
        f"Percentage of all {quality_type.lower()} picks "
        f"that finished in the top {top_n} for fantasy points. "
        "Tied scores receive the same rank."
    )


    # POPULARITY AND OWNERSHIP

    st.divider()
    st.subheader("Most popular assets")

    asset_type = st.radio(
        "Asset type",
        options=["DRIVER", "CONSTRUCTOR"],
        format_func=lambda value: value.title() + "s",
        horizontal=True,
    )

    asset_df = df.loc[
        (df["asset_type"] == asset_type)
        & (df["is_active"] == 1)
    ].copy()


    if asset_df.empty:
        st.info("No active assets found.")
        st.stop()


    # SEASON AGGREGATIONS

    summary = (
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

    summary["selection_percentage"] = (
        100
        * summary["times_selected"]
        / summary["opportunities"]
    )

    summary = summary.sort_values(
        "selection_percentage",
        ascending=False,
    )

    top_five = summary.nlargest(
        5,
        "selection_percentage",
    ).sort_values("selection_percentage")

    fig = px.bar(
        top_five,
        x="selection_percentage",
        y="asset_label",
        orientation="h",
        text="selection_percentage",
        hover_data=[
            "times_selected",
            "opportunities",
            "races_available",
        ],
        labels={
            "selection_percentage": "League ownership (%)",
            "asset_label": "Asset",
        },
    )

    fig.update_traces(
        texttemplate="%{x:.1f}%",
        textposition="outside",
        cliponaxis=False,
    )

    fig.update_layout(
        height=250,
        xaxis_range=[0, 115],
        yaxis_title=None,
        margin=dict(l=10, r=30, t=10, b=20),
    )

    st.plotly_chart(fig, use_container_width=True)


    # OWNERSHIP HEATMAP

    st.subheader("Ownership throughout the season")

    ownership_matrix = asset_df.pivot(
        index="asset_label",
        columns="race_label",
        values="league_selection_percentage",
    )

    ownership_matrix = ownership_matrix.reindex(
        index=summary["asset_label"].tolist(),
        columns=race_order["race_label"].tolist(),
    )

    fig = px.imshow(
        ownership_matrix,
        aspect="auto",
        color_continuous_scale="Blues",
        zmin=0,
        zmax=100,
        labels={
            "x": "Race",
            "y": "Asset",
            "color": "Ownership (%)",
        },
    )

    fig.update_layout(
        height=max(400, len(summary) * 25 + 130),
        xaxis_title=None,
        yaxis_title=None,
    )

    fig.update_xaxes(tickangle=-45)

    st.plotly_chart(fig, use_container_width=True)

    st.caption(
        "Stronger blue indicates higher league ownership. "
        "Blank cells indicate no active asset record."
    )


# 2 - PRICING AND VALUE

with pricing_tab:

    st.subheader("Season points by asset price tier")

    tier_order = ["Budget", "Mid-tier", "Premium"]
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

    tier_picks = pd.concat(
        [selections_df, constructor_selections_df], ignore_index=True
    )
    tier_picks = tier_picks.loc[
        tier_picks["is_original_selection"] == 1
    ].merge(
        tier_prices[tier_keys + ["price_tier"]],
        on=tier_keys, how="left", validate="many_to_one",
    )

    tier_scope = st.radio(
        "Assets included", ["All assets", "Drivers", "Constructors"],
        horizontal=True, key="tier_scope",
    )
    if tier_scope != "All assets":
        tier_picks = tier_picks.loc[
            tier_picks["asset_type"] == (
                "DRIVER" if tier_scope == "Drivers" else "CONSTRUCTOR"
            )
        ]

    missing = (
        tier_picks["price_tier"].isna()
        | tier_picks["detailed_weekend_points"].isna()
    )
    if missing.any():
        st.caption(
            f"Excluded {int(missing.sum())} picks without an active "
            "price tier or detailed score."
        )
    tier_picks = tier_picks.loc[~missing].copy()

    st.caption(
        "Base points before boosts and chips. Tiers are recalculated "
        "each race from recorded prices: drivers 1–8 / 9–15 / 16+; "
        "constructors 1–4 / 5–8 / 9+. Equal prices share a rank."
    )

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

        fig = px.bar(
            tier_season, x=tier_order, y="tier_team", orientation="h",
            barmode="relative", color_discrete_map=tier_colors,
            text_auto=".0f", hover_data=["Total"],
            labels={
                "value": "Base fantasy points", "variable": "Price tier",
                "tier_team": "Team",
            },
        )
        fig.update_layout(
            height=max(450, len(tier_season) * 34 + 100),
            yaxis_title=None, legend_title=None,
            legend=dict(orientation="h", y=1.05, x=0),
        )
        fig.update_yaxes(
            categoryorder="array",
            categoryarray=tier_season["tier_team"].tolist(),
        )
        st.plotly_chart(fig, use_container_width=True)

        # Compare the evolution of each tier across selected teams.
        # Calculate per-race and cumulative contributions before filtering
        # the display, so shares are always relative to the team's total.
        st.subheader("Compare price-tier contributions over time")
        tier_teams = sorted(tier_picks["tier_team"].unique())
        default_teams = [
            t for t in ["In Search of Lost Sainz", "Ramen Face Racing"]
            if t in tier_teams
        ] or tier_teams[:2]

        selected_tier_teams = st.multiselect(
            "Teams to compare",
            tier_teams, default=default_teams, key="tier_comparison_teams",
        )
        tier_mode = st.radio(
            "View",
            ["Cumulative share (%)", "Race share (%)", "Race points", "Cumulative points"],
            horizontal=True, key="tier_comparison_mode",
        )

        tier_history = tier_picks.pivot_table(
            index=["tier_team", "race_number"],
            columns="price_tier",
            values="detailed_weekend_points",
            aggfunc="sum", fill_value=0,
        ).reindex(columns=tier_order, fill_value=0).sort_index()

        if not selected_tier_teams:
            st.info("Select at least one team to compare.")
        else:
            if tier_mode in ["Cumulative share (%)", "Cumulative points"]:
                tier_history = tier_history.groupby(level="tier_team").cumsum()

            tier_history["Total"] = tier_history[tier_order].sum(axis=1)

            # A single team can still be viewed as stacked point totals.
            if len(selected_tier_teams) == 1 and tier_mode in ["Race points", "Cumulative points"]:
                team_series = tier_history.loc[selected_tier_teams[0]].reset_index()
                team_series["Race"] = team_series["race_number"].map(race_labels)
                fig = px.bar(
                    team_series, x="Race", y=tier_order, barmode="relative",
                    color_discrete_map=tier_colors, hover_data=["Total"],
                    labels={"value": "Base fantasy points", "variable": "Price tier"},
                    category_orders={"Race": race_order["race_label"].tolist()},
                )
                fig.update_layout(
                    height=460, legend_title=None,
                    legend=dict(orientation="h", y=1.05, x=0),
                )
                fig.update_xaxes(tickangle=-45)
            else:
                history = tier_history.reset_index()
                history = history.loc[
                    history["tier_team"].isin(selected_tier_teams)
                ].copy()
                history = history.melt(
                    id_vars=["tier_team", "race_number", "Total"],
                    value_vars=tier_order,
                    var_name="Price tier", value_name="Tier points",
                )
                if tier_mode.endswith("(%)"):
                    history["Contribution"] = (
                        100 * history["Tier points"]
                        / history["Total"].where(history["Total"] > 0)
                    )
                    axis_title = "Share of net points (%)"
                else:
                    history["Contribution"] = history["Tier points"]
                    axis_title = "Base fantasy points"

                # Keep absent weekends blank (rather than plotting zero).
                all_races = race_order["race_number"].tolist()
                compare_grid = pd.MultiIndex.from_product(
                    [selected_tier_teams, tier_order, all_races],
                    names=["tier_team", "Price tier", "race_number"],
                )
                history = history.set_index(
                    ["tier_team", "Price tier", "race_number"]
                ).reindex(compare_grid).reset_index()

                fig = px.line(
                    history, x="race_number", y="Contribution",
                    color="tier_team", facet_row="Price tier", markers=True,
                    category_orders={
                        "tier_team": selected_tier_teams,
                        "Price tier": tier_order,
                    },
                    labels={
                        "tier_team": "Team", "race_number": "Race",
                        "Contribution": axis_title, "Total": "Team total",
                    },
                    hover_data={"Tier points": ":.0f", "Total": ":.0f"},
                    facet_row_spacing=0.07,
                )
                fig.update_traces(connectgaps=False)
                fig.for_each_annotation(
                    lambda annotation: annotation.update(
                        text=annotation.text.split("=")[-1],
                        font=dict(color=tier_colors.get(
                            annotation.text.split("=")[-1], "#999999"
                        )),
                    )
                )
                fig.update_yaxes(matches="y", title_text=None)
                if tier_mode.endswith("(%)"):
                    fig.update_yaxes(ticksuffix="%")
                fig.update_xaxes(
                    tickmode="array", tickvals=all_races,
                    ticktext=[f"R{r}" for r in all_races],
                    title_text=None,
                )
                fig.update_layout(
                    height=630,
                    legend_title=None,
                    legend=dict(orientation="h", y=1.05, x=0),
                    margin=dict(l=10, r=55, t=55, b=20),
                )

            st.plotly_chart(fig, use_container_width=True)

            if tier_mode.endswith("(%)"):
                st.caption(
                    "Each line shows the tier’s share of the team’s net points "
                    f"({'season to date' if tier_mode.startswith('Cumulative') else 'that weekend'}). "
                    "Negative contributions can put another tier above 100%; "
                    "shares are blank when the total is zero or negative."
                )
            else:
                st.caption(
                    "Compare base points from the same price tier across teams. "
                    "Select just one team to see stacked totals."
                )
    else:
        st.info("No scored selections available for this asset type.")

    st.divider()

    # Budget driver choices. Use the same price ranks as the tier chart.
    st.subheader("How well did teams pick their budget drivers?")
    st.caption(
        "Budget = drivers ranked among the eight cheapest each weekend, "
        "including price ties."
    )

    race_keys = ["season", "race_number"]
    value_df = df.loc[
        (df["asset_type"] == "DRIVER") & (df["is_active"] == 1),
        tier_keys + ["asset_label", "race_label", "value",
                     "league_selection_count", "league_team_count"],
    ].merge(
        tier_prices[tier_keys + ["price_rank", "price_tier"]],
        on=tier_keys, how="inner", validate="one_to_one",
    ).merge(
        performance_df[
            race_keys + ["asset_id", "detailed_weekend_points"]
        ],
        on=race_keys + ["asset_id"], how="left", validate="one_to_one",
    ).dropna(subset=["detailed_weekend_points"])

    # Rank against all active drivers with scores (even if a price is missing).
    driver_ranks = performance_df.loc[
        performance_df["detailed_weekend_points"].notna(),
        race_keys + ["asset_id", "detailed_weekend_points"],
    ].copy()
    driver_ranks["points_rank"] = driver_ranks.groupby(race_keys)[
        "detailed_weekend_points"
    ].rank(method="min", ascending=False)
    value_df = value_df.merge(
        driver_ranks[race_keys + ["asset_id", "points_rank"]],
        on=race_keys + ["asset_id"], how="left", validate="one_to_one",
    )

    budget_df = value_df.loc[value_df["price_tier"] == "Budget"].copy()
    budget_df["best_budget_driver"] = (
        budget_df["detailed_weekend_points"]
        == budget_df.groupby(race_keys)["detailed_weekend_points"].transform("max")
    ).astype(int)

    original_driver_picks = selections_df.loc[
        selections_df["is_original_selection"] == 1
    ].copy()
    team_keys = ["team_name", "team_no"]
    team_weekends = original_driver_picks.groupby(
        team_keys, as_index=False,
    ).agg(weekends=("race_number", "nunique"))

    # Use the same recorded asset price and score as the tier ranking.
    budget_selections = original_driver_picks[
        team_keys + race_keys + ["asset_id"]
    ].merge(
        budget_df[
            race_keys + ["asset_id", "asset_label", "value",
                         "detailed_weekend_points", "best_budget_driver"]
        ],
        on=race_keys + ["asset_id"], how="inner", validate="many_to_one",
    )

    budget_summary = budget_selections.groupby(
        team_keys, as_index=False,
    ).agg(
        budget_picks=("asset_id", "size"),
        avg_points=("detailed_weekend_points", "mean"),
        avg_price=("value", "mean"),
    )

    best_budget_summary = (
        budget_selections.groupby(
            team_keys + ["race_number"], as_index=False,
        ).agg(selected_best=("best_budget_driver", "max"))
        .groupby(team_keys, as_index=False)
        .agg(best_budget_weekends=("selected_best", "sum"))
    )

    budget_summary = team_weekends.merge(
        budget_summary, on=team_keys, how="left", validate="one_to_one",
    ).merge(
        best_budget_summary, on=team_keys, how="left", validate="one_to_one",
    )
    budget_summary[["budget_picks", "best_budget_weekends"]] = (
        budget_summary[["budget_picks", "best_budget_weekends"]].fillna(0)
    )
    budget_summary["avg_budget_picks"] = (
        budget_summary["budget_picks"] / budget_summary["weekends"]
    )
    budget_summary["best_budget_accuracy"] = (
        100 * budget_summary["best_budget_weekends"] / budget_summary["weekends"]
    )

    winning_picks = budget_selections.loc[
        budget_selections["best_budget_driver"] == 1
    ]
    winning_counts = winning_picks.groupby(
        team_keys + ["asset_label"], as_index=False,
    ).agg(times_selected=("race_number", "nunique")).sort_values(
        ["times_selected", "asset_label"], ascending=[False, True],
    )
    winning_counts["driver_summary"] = (
        winning_counts["asset_label"] + " ×"
        + winning_counts["times_selected"].astype(str)
    )
    winning_summary = winning_counts.groupby(
        team_keys, as_index=False,
    ).agg(winning_drivers=("driver_summary", ", ".join))
    budget_summary = budget_summary.merge(
        winning_summary, on=team_keys, how="left", validate="one_to_one",
    )
    budget_summary["winning_drivers"] = budget_summary["winning_drivers"].fillna("None")

    budget_summary["budget_rank"] = (
        budget_summary["best_budget_accuracy"].rank(method="min", ascending=False)
        .astype(int)
    )
    chart_df = budget_summary.sort_values(
        ["best_budget_accuracy", "team_name"], ascending=[True, False],
    ).copy()
    chart_df["team_label"] = (
        chart_df["budget_rank"].astype(str) + ". " + chart_df["team_name"]
    )

    st.markdown(f"#### Picking the best budget driver — {SEASON} season")
    fig = px.bar(
        chart_df, x="best_budget_accuracy", y="team_label",
        orientation="h", text="best_budget_accuracy",
        hover_data=["best_budget_weekends", "weekends", "winning_drivers"],
        labels={
            "best_budget_accuracy": "Weekends with best budget driver (%)",
            "team_label": "Team", "best_budget_weekends": "Successful weekends",
            "weekends": "Weekends played", "winning_drivers": "Drivers selected",
        },
    )
    fig.update_traces(
        marker_color=tier_colors["Budget"], texttemplate="%{x:.1f}%",
        textposition="outside", cliponaxis=False,
    )
    fig.update_yaxes(
        categoryorder="array", categoryarray=chart_df["team_label"].tolist(),
    )
    fig.update_layout(
        height=max(450, len(chart_df) * 32 + 100), xaxis_range=[0, 115],
        yaxis_title=None, margin=dict(l=10, r=30, t=20, b=20),
    )
    st.plotly_chart(fig, use_container_width=True)
    st.caption(
        "A weekend counts once if a team owned at least one of the "
        "highest-scoring budget drivers, including ties."
    )

    st.markdown("#### Budget driver choices by team")
    budget_table = budget_summary.sort_values(
        ["avg_points", "team_name"], ascending=[False, True],
    )[
        ["team_name", "avg_budget_picks", "avg_price",
         "avg_points", "winning_drivers"]
    ].rename(columns={
        "team_name": "Team",
        "avg_budget_picks": "Picks / race",
        "avg_price": "Avg. price ($m)",
        "avg_points": "Pts / pick",
        "winning_drivers": "Best budget drivers picked",
    })
    st.dataframe(
        budget_table.round(2), hide_index=True, use_container_width=True,
        column_config={
            "Team": st.column_config.TextColumn("Team", pinned=True),
            "Best budget drivers picked": st.column_config.TextColumn(
                "Best budget drivers picked", width="large",
            ),
        },
    )
    st.caption(
        "Ranked by points per budget pick. Picks / race shows how many "
        "budget drivers each team used; the final column lists the "
        "weekend-winning budget drivers it actually picked."
    )

    st.divider()
    st.subheader("When did budget drivers deliver?")

    if budget_df.empty:
        st.info("No scored budget drivers are available.")
    else:
        # Every eligible budget-driver weekend in one chart.
        # Stars identify the best-scoring budget driver(s) of that round.
        budget_winners = budget_df.loc[
            budget_df["best_budget_driver"] == 1
        ].copy()
        driver_order = (
            budget_df.groupby("asset_label", as_index=False)
            .agg(wins=("best_budget_driver", "sum"),
                 avg_points=("detailed_weekend_points", "mean"))
            .sort_values(["wins", "avg_points", "asset_label"],
                         ascending=[False, False, True])["asset_label"].tolist()
        )
        heat_races = race_order["race_label"].tolist()
        budget_df["heat_text"] = [
            f"{points:.0f}{' ★' if winner else ''}"
            for points, winner in zip(
                budget_df["detailed_weekend_points"],
                budget_df["best_budget_driver"],
            )
        ]

        def budget_matrix(column):
            return budget_df.pivot(
                index="asset_label", columns="race_label", values=column,
            ).reindex(index=driver_order, columns=heat_races)

        points_matrix = budget_matrix("detailed_weekend_points")
        cell_text = budget_matrix("heat_text").fillna("")
        max_abs = max(1.0, float(budget_df["detailed_weekend_points"].abs().max()))
        # A custom hover gives price, scoring rank and league owners.
        price_matrix = budget_matrix("value")
        rank_matrix = budget_matrix("points_rank")
        owners_matrix = budget_matrix("league_selection_count")
        teams_matrix = budget_matrix("league_team_count")
        custom_data = [
            [
                [matrix.iat[i, j] for matrix in
                 [price_matrix, rank_matrix, owners_matrix, teams_matrix]]
                for j in range(len(heat_races))
            ]
            for i in range(len(driver_order))
        ]

        fig = go.Figure(go.Heatmap(
            x=heat_races, y=driver_order, z=points_matrix.to_numpy(),
            text=cell_text.to_numpy(), texttemplate="%{text}",
            textfont=dict(size=10, color="white"), customdata=custom_data,
            zmin=-max_abs, zmax=max_abs, zmid=0,
            colorscale=[[0, "#B84C4C"], [0.5, "#30343B"], [1, "#2E9D65"]],
            colorbar=dict(title="Points"),
            hoverongaps=False,
            hovertemplate=(
                "%{y} · %{x}<br>Points: %{z:.0f}"
                "<br>Price: $%{customdata[0]:.1f}m"
                "<br>Overall driver rank: %{customdata[1]:.0f}"
                "<br>League owners: %{customdata[2]:.0f}/%{customdata[3]:.0f}"
                "<extra></extra>"
            ),
        ))
        fig.update_layout(
            height=max(460, len(driver_order) * 28 + 170),
            margin=dict(l=10, r=20, t=20, b=30),
        )
        fig.update_yaxes(autorange="reversed")
        fig.update_xaxes(tickangle=-45, side="bottom")
        st.plotly_chart(fig, use_container_width=True)
        st.caption(
            "Numbers are base weekend points. ★ marks the best budget "
            "driver(s) that race. Blanks mean the driver was outside "
            "the budget tier, inactive or lacked a recorded score."
        )

        st.markdown("#### Most frequent best budget drivers")
        best_budget_drivers = budget_winners.groupby(
            "asset_label", as_index=False,
        ).agg(
            wins=("race_number", "nunique"),
            avg_price=("value", "mean"),
            avg_points=("detailed_weekend_points", "mean"),
            owners=("league_selection_count", "sum"),
            opportunities=("league_team_count", "sum"),
        )
        best_budget_drivers["ownership"] = (
            100 * best_budget_drivers["owners"]
            / best_budget_drivers["opportunities"].where(
                best_budget_drivers["opportunities"] > 0
            )
        )
        best_budget_drivers = best_budget_drivers.sort_values(
            ["wins", "avg_points"], ascending=[False, False],
        )[
            ["asset_label", "wins", "avg_price", "avg_points", "ownership"]
        ].rename(columns={
            "asset_label": "Driver", "wins": "Times best",
            "avg_price": "Avg. price ($m)", "avg_points": "Avg. points",
            "ownership": "League owned (%)",
        })
        st.dataframe(
            best_budget_drivers.round(1), hide_index=True, use_container_width=True,
        )
        st.caption(
            "Price, points and ownership refer only to weekends "
            "when the driver was the best budget pick."
        )

        st.markdown("#### Budget drivers who finished in the overall top 10")
        standouts = budget_df.loc[budget_df["points_rank"] <= 10].sort_values(
            ["points_rank", "detailed_weekend_points", "race_number"],
            ascending=[True, False, True],
        )
        col1, col2, col3 = st.columns(3)
        col1.metric("Top 10 finishes", len(standouts))
        col2.metric("Top 5 finishes", int((standouts["points_rank"] <= 5).sum()))
        col3.metric(
            "Missed by the whole league",
            int((standouts["league_selection_count"] == 0).sum()),
        )
        if standouts.empty:
            st.info("No budget drivers finished in the overall top 10.")
        else:
            st.dataframe(
                standouts[
                    ["race_label", "asset_label", "value",
                     "detailed_weekend_points", "points_rank",
                     "league_selection_count"]
                ].rename(columns={
                    "race_label": "Race", "asset_label": "Driver",
                    "value": "Price ($m)", "detailed_weekend_points": "Points",
                    "points_rank": "Overall rank",
                    "league_selection_count": "League owners",
                }),
                hide_index=True, use_container_width=True,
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
