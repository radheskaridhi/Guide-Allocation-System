"""Streamlit interface for the mini-project guide allocation system."""

import streamlit as st

import database


st.set_page_config(page_title="Guide Allocation System", page_icon="📚", layout="wide")
database.init_db()

st.title("Mini-Project Guide Allocation System")
st.caption("Manage guides, project teams, and their active allocations.")

guides = database.get_guides()
teams = database.get_teams()
active_allocations = database.get_active_allocations()

guide_labels = {
    f"{guide['guide_name']} (ID {guide['guide_id']})": guide["guide_id"]
    for guide in guides
}
team_labels = {
    f"{team['team_name']} — {team['project_title']} (ID {team['team_id']})": team[
        "team_id"
    ]
    for team in teams
}

overview_tab, guides_tab, teams_tab, allocations_tab = st.tabs(
    ["Overview", "Guides", "Teams", "Allocations"]
)

with overview_tab:
    st.subheader("Guide-wise workload")
    workload = database.get_guide_workload()
    if workload:
        st.dataframe(workload, use_container_width=True, hide_index=True)
    else:
        st.info("Add a guide to see workload here.")

    st.subheader("Unallocated teams")
    unallocated = database.get_unallocated_teams()
    if unallocated:
        st.dataframe(unallocated, use_container_width=True, hide_index=True)
    else:
        st.success("Every registered team currently has an active guide.")

with guides_tab:
    st.subheader("Add a guide")
    with st.form("add_guide_form", clear_on_submit=True):
        guide_name = st.text_input("Guide name")
        department = st.text_input("Department")
        expertise = st.text_input("Area of expertise")
        max_teams = st.number_input("Maximum active teams", min_value=1, step=1)
        submitted = st.form_submit_button("Add guide")

    if submitted:
        try:
            database.add_guide(guide_name, department, expertise, max_teams)
            st.success("Guide added.")
            st.rerun()
        except ValueError as error:
            st.error(str(error))

    st.subheader("Registered guides")
    if guides:
        st.dataframe(guides, use_container_width=True, hide_index=True)
    else:
        st.info("No guides have been added yet.")

with teams_tab:
    st.subheader("Register a project team")
    with st.form("add_team_form", clear_on_submit=True):
        team_name = st.text_input("Team name")
        project_title = st.text_input("Project title")
        domain = st.text_input("Project domain")
        member_count = st.number_input("Number of members", min_value=1, step=1)
        submitted = st.form_submit_button("Register team")

    if submitted:
        try:
            database.add_team(team_name, project_title, domain, member_count)
            st.success("Team registered.")
            st.rerun()
        except ValueError as error:
            st.error(str(error))

    st.subheader("Registered teams")
    if teams:
        st.dataframe(teams, use_container_width=True, hide_index=True)
    else:
        st.info("No teams have been registered yet.")

with allocations_tab:
    st.subheader("Allocate a guide")
    unallocated = database.get_unallocated_teams()
    if not guides:
        st.info("Add a guide before creating an allocation.")
    elif not unallocated:
        st.info("There are no unallocated teams.")
    else:
        unallocated_labels = {
            f"{team['team_name']} — {team['project_title']} (ID {team['team_id']})": team[
                "team_id"
            ]
            for team in unallocated
        }
        with st.form("allocate_form"):
            selected_guide = st.selectbox("Guide", list(guide_labels))
            selected_team = st.selectbox("Unallocated team", list(unallocated_labels))
            submitted = st.form_submit_button("Allocate guide")

        if submitted:
            try:
                database.allocate_team(
                    guide_labels[selected_guide], unallocated_labels[selected_team]
                )
                st.success("Guide allocated.")
                st.rerun()
            except ValueError as error:
                st.error(str(error))

    st.subheader("Reassign an active team")
    active_allocations = database.get_active_allocations()
    if not active_allocations:
        st.info("There are no active allocations to reassign.")
    elif len(guides) < 2:
        st.info("Add another guide before reassigning a team.")
    else:
        allocation_labels = {
            f"{item['team_name']} — {item['project_title']} "
            f"(currently {item['guide_name']})": item["team_id"]
            for item in active_allocations
        }
        with st.form("reassign_form"):
            selected_allocation = st.selectbox(
                "Active team", list(allocation_labels)
            )
            selected_new_guide = st.selectbox("New guide", list(guide_labels))
            submitted = st.form_submit_button("Reassign team")

        if submitted:
            try:
                database.reassign_team(
                    allocation_labels[selected_allocation],
                    guide_labels[selected_new_guide],
                )
                st.success("Team reassigned.")
                st.rerun()
            except ValueError as error:
                st.error(str(error))

    st.subheader("Active allocations")
    active_allocations = database.get_active_allocations()
    if active_allocations:
        st.dataframe(active_allocations, use_container_width=True, hide_index=True)
    else:
        st.info("No active allocations yet.")
