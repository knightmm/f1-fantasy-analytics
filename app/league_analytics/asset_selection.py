import streamlit as st
import plotly.express as px

from league_analytics.shared import (
    metric_card,
    team_bar_colors,
    NEUTRAL_COLOR,
)


def render_asset_selection(
    df,
    performance_df,
    constructor_performance_df,
    selections_df,
    constructor_selections_df,
    selected_team,
):
    selection_type = st.segmented_control(
        "Asset type",
        options=["DRIVER", "CONSTRUCTOR"],
        format_func=lambda value: value.title() + "s",
        default="DRIVER",
        selection_mode="single",
        label_visibility="collapsed",
        key="selection_asset_type",
    )

    selection_type = selection_type or "DRIVER"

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
        (race_summary["top_two_picks"] >= 2)
        & (race_summary["best_selected"] == 1)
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
        marker_color=team_bar_colors(
            chart_df["team_name"],
            selected_team,
        ),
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