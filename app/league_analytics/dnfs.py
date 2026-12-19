import streamlit as st
import plotly.express as px


def render_dnfs(
    decisions_df,
    selections_df,
):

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
