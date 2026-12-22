import streamlit as st
import pandas as pd
import requests

from config import API_URL, DEFAULT_TEAM

from league_analytics.asset_selection import render_asset_selection
from league_analytics.value_for_money import render_value_for_money
from league_analytics.boost import render_boost
from league_analytics.dnfs import render_dnfs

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


# PAGE TABS

selection_tab, pricing_tab, captaincy_tab, dnf_tab = st.tabs(
    [
        "Asset Selection",
        "Value for Money",
        "x2 Boost",
        "DNFs",
    ]
)


# 1 - ASSET SELECTION

with selection_tab:
    render_asset_selection(
        df=df,
        performance_df=performance_df,
        constructor_performance_df=constructor_performance_df,
        selections_df=selections_df,
        constructor_selections_df=constructor_selections_df,
        selected_team=selected_team,
    )


# 2 - PRICING AND VALUE

with pricing_tab:
    render_value_for_money(
        df=df,
        performance_df=performance_df,
        selections_df=selections_df,
        constructor_selections_df=constructor_selections_df,
        selected_team=selected_team,
    )


# 3 - CAPTAINCY

with captaincy_tab:
    render_boost(
        df=df,
        captaincy_df=captaincy_df,
        performance_df=performance_df,
        selections_df=selections_df,
        race_order=race_order,
        selected_team=selected_team,
    )


# DNFs AND NON-CLASSIFICATIONS

with dnf_tab:
    render_dnfs(
        decisions_df=decisions_df,
        selections_df=selections_df,
        race_order=race_order,
        selected_team=selected_team,
    )