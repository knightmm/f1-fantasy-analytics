import streamlit as st


HIGHLIGHT_COLOR = "#E9B44C"
NEUTRAL_COLOR = "#64B6AC"


def team_bar_colors(team_names, selected_team):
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