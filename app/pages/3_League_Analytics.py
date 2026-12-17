
import streamlit as st
import pandas as pd
import plotly.express as px
import requests

from config import API_URL


st.title("📊 League Analytics")

st.write(
    "Explore asset selection patterns, pricing, "
    "performance and strategic decisions across the league."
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


# FILTERS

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
        average_points=("gameday_points", "mean"),
        total_points=(
            "gameday_points",
            lambda values: values.sum(min_count=1),
        ),
        average_price=("value", "mean"),
        average_global_ownership=(
            "global_selection_percentage", "mean"
        ),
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


# PAGE TABS

dnf_tab, selection_tab, pricing_tab, captaincy_tab = st.tabs(
    [
        "DNFs & Non-classifications",
        "Asset Selection",
        "Pricing & Value",
        "Captaincy",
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

    st.subheader("Season Ownership")

    st.markdown(
        "**Which assets were most popular in our league?**"
    )

    fig = px.bar(
        summary.sort_values("selection_percentage"),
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
            "times_selected": "Times selected",
            "opportunities": "Selection opportunities",
            "races_available": "Active races",
        },
    )

    fig.update_traces(
        texttemplate="%{text:.1f}%",
        textposition="outside",
        cliponaxis=False,
    )

    fig.update_layout(
        height=max(400, len(summary) * 28 + 80),
        xaxis_range=[0, 115],
        yaxis_title=None,
        margin=dict(l=10, r=30, t=20, b=20),
    )

    st.plotly_chart(fig, use_container_width=True)

    st.caption(
        "Ownership is calculated across observed team-race "
        "opportunities when the asset was recorded as active. "
        "Incoming Final Fix replacements are excluded."
    )


    # OWNERSHIP HEATMAP

    st.subheader("Ownership Evolution")

    st.markdown(
        "**How did league preferences change throughout the season?**"
    )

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
        "Darker cells indicate higher league ownership. "
        "Blank cells indicate no active asset record."
    )


    # OWNERSHIP VS PERFORMANCE

    st.subheader("Popularity vs Performance")

    st.markdown(
        "**Did the league favour the highest-scoring assets?**"
    )

    fig = px.scatter(
        summary,
        x="selection_percentage",
        y="average_points",
        color="average_price",
        hover_name="asset_label",
        hover_data=[
            "times_selected",
            "races_available",
            "total_points",
        ],
        labels={
            "selection_percentage": "League ownership (%)",
            "average_points": "Average race points",
            "average_price": "Average price ($m)",
            "times_selected": "Times selected",
            "races_available": "Active races",
            "total_points": "Total base points",
        },
        color_continuous_scale="Viridis",
    )

    fig.update_traces(marker=dict(size=12))

    fig.update_layout(height=450)

    st.plotly_chart(fig, use_container_width=True)

    st.caption(
        "Points are unadjusted asset points. "
        "Average price is included to provide budget context."
    )


# 2 - PRICING AND VALUE

with pricing_tab:

    st.subheader("Asset Price Evolution")

    st.markdown(
        "**How did asset prices change throughout the season?**"
    )

    available_assets = summary["asset_label"].tolist()

    selected_assets = st.multiselect(
        "Compare assets",
        options=available_assets,
        default=available_assets[:5],
    )

    price_df = asset_df.loc[
        asset_df["asset_label"].isin(selected_assets)
    ].copy()

    price_df = price_df.sort_values("race_number")

    if price_df.empty:
        st.info("Select at least one asset to compare.")
    else:
        fig = px.line(
            price_df,
            x="race_number",
            y="value",
            color="asset_label",
            markers=True,
            hover_data=[
                "race_name",
                "gameday_points",
                "league_selection_percentage",
            ],
            labels={
                "race_number": "Race",
                "value": "Recorded price ($m)",
                "asset_label": "Asset",
                "race_name": "Grand Prix",
                "gameday_points": "Base points",
                "league_selection_percentage":
                    "League ownership (%)",
            },
        )

        fig.update_xaxes(
            tickmode="array",
            tickvals=race_order["race_number"].tolist(),
            ticktext=race_order["race_label"].tolist(),
            tickangle=-45,
        )

        fig.update_layout(
            height=500,
            legend_title=None,
        )

        st.plotly_chart(fig, use_container_width=True)

    st.caption(
        "Prices are shown as recorded in each race snapshot."
    )


    # PRICE CHANGES

    st.subheader("Season Price Changes")

    st.markdown(
        "**Which assets gained or lost the most value?**"
    )

    price_summary = (
        asset_df.sort_values("race_number")
        .groupby(
            ["asset_id", "asset_label"],
            as_index=False,
        )
        .agg(
            first_race=("race_number", "first"),
            last_race=("race_number", "last"),
            first_price=("value", lambda x: x.iloc[0]),
            last_price=("value", lambda x: x.iloc[-1]),
            minimum_price=("value", "min"),
            maximum_price=("value", "max"),
        )
    )

    price_summary["price_change"] = (
        price_summary["last_price"]
        - price_summary["first_price"]
    ).round(2)

    fig = px.bar(
        price_summary.sort_values("price_change"),
        x="price_change",
        y="asset_label",
        orientation="h",
        color="price_change",
        color_continuous_scale=[
            "#D97070",
            "#BBBBBB",
            "#2E9D65",
        ],
        color_continuous_midpoint=0,
        text="price_change",
        hover_data=[
            "first_price",
            "last_price",
            "first_race",
            "last_race",
        ],
        labels={
            "price_change": "Observed price change ($m)",
            "asset_label": "Asset",
            "first_price": "First recorded price",
            "last_price": "Last recorded price",
            "first_race": "First active race",
            "last_race": "Last active race",
        },
    )

    fig.update_traces(
        texttemplate="%{text:+.1f}",
        textposition="outside",
        cliponaxis=False,
    )

    fig.update_layout(
        height=max(400, len(price_summary) * 28 + 80),
        yaxis_title=None,
        coloraxis_showscale=False,
    )

    st.plotly_chart(fig, use_container_width=True)

    st.caption(
        "Change between the first and last active race "
        "snapshots. This is not necessarily the final "
        "post-season price or a team's realised budget gain."
    )


    # PERFORMANCE VS PRICE

    st.subheader("Performance vs Price")

    st.markdown(
        "**Which assets delivered strong results at lower prices?**"
    )

    fig = px.scatter(
        summary,
        x="average_price",
        y="average_points",
        color="selection_percentage",
        hover_name="asset_label",
        hover_data=[
            "races_available",
            "total_points",
        ],
        labels={
            "average_price": "Average recorded price ($m)",
            "average_points": "Average race points",
            "selection_percentage": "League ownership (%)",
            "races_available": "Active races",
            "total_points": "Total base points",
        },
        color_continuous_scale="Blues",
    )

    fig.update_traces(marker=dict(size=12))

    fig.update_layout(height=450)

    st.plotly_chart(fig, use_container_width=True)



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
                avg_missed_points=("missed_roster_boost_points", "mean"),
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

        captaincy_summary["rank"] = (
            captaincy_summary["Best in roster"]
            .rank(method="min", ascending=False)
            .astype(int)
        )

        captaincy_summary["team_label"] = (
            captaincy_summary["rank"].astype(str)
            + ". "
            + captaincy_summary["team_name"]
        )

        captaincy_summary = captaincy_summary.sort_values(
            ["Best in roster", "avg_missed_points"],
            ascending=[True, False],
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

        missed_metric = st.radio(
            "Measure",
            options=[
                "Total missed points",
                "Average per weekend",
            ],
            horizontal=True,
            key="captaincy_missed_metric",
        )

        missed_column = (
            "missed_points"
            if missed_metric == "Total missed points"
            else "avg_missed_points"
        )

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
                missed_column: missed_metric,
                "missed_label": "Team",
            },
        )

        fig.update_traces(
            marker_color="#D6A057",
            texttemplate=(
                "%{x:.0f}"
                if missed_metric == "Total missed points"
                else "%{x:.1f}"
            ),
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

        st.plotly_chart(
            fig,
            use_container_width=True,
        )

        st.caption(
            "Additional points that could have been earned "
            "by boosting the best driver already in the roster."
        )



        # CAPTAINCY SUMMARY TABLE

        st.subheader("League captaincy comparison")

        captaincy_table = captaincy_summary.sort_values(
            ["Best in roster", "avg_missed_points"],
            ascending=[False, True],
        )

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
                    "avg_missed_points",
                    "negative_boosts",
                ]
            ],
            column_config={
                "rank": "Rank",
                "team_name": "Team",
                "weekends": "Weekends",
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
                "avg_missed_points": st.column_config.NumberColumn(
                    "Missed / race",
                    format="%.1f",
                ),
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

        roster_best = selections_df.copy()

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

        captaincy_team = st.selectbox(
            "Team",
            options=sorted(
                captaincy_df["team_name"].unique().tolist()
            ),
            key="captaincy_selected_team",
        )

        team_history = captaincy_history.loc[
            captaincy_history["team_name"] == captaincy_team
        ].sort_values("race_number").copy()

        team_history["result"] = team_history["decision"].map(
            {
                0: "Suboptimal",
                1: "Best in roster",
                2: "Best overall",
            }
        )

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

        
        st.dataframe(
            team_history[
                [
                    "race_label",
                    "captain_name",
                    "captain_points",
                    "roster_best_driver",
                    "roster_best_points",
                    "overall_best_driver",
                    "overall_best_points",
                    "missed_roster_boost_points",
                    "result",
                ]
            ],
            column_config={
                "race_label": "Race",
                "captain_name": "x2 Driver",
                "captain_points": "x2 Gain",
                "roster_best_driver": "Best in roster",
                "roster_best_points": "Roster best pts",
                "overall_best_driver": "Best overall",
                "overall_best_points": "Overall best pts",
                "missed_roster_boost_points": "Missed pts",
                "result": "Decision",
            },
            hide_index=True,
            use_container_width=True,
        )


