import streamlit as st


HIGHLIGHT_COLOR = "#E9B44C"
NEUTRAL_COLOR = "#64B6AC"

TEAM_ROW_OPACITY = 0.25

TEAM_ROW_HIGHLIGHT = "rgba({}, {}, {}, {})".format(
    int(HIGHLIGHT_COLOR[1:3], 16),
    int(HIGHLIGHT_COLOR[3:5], 16),
    int(HIGHLIGHT_COLOR[5:7], 16),
    TEAM_ROW_OPACITY,
)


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
                
                
def highlight_team_row(row, selected_team, team_column="team_name"):
    style = (
        f"background-color: {TEAM_ROW_HIGHLIGHT}"
        if row[team_column] == selected_team
        else ""
    )

    return [style] * len(row)