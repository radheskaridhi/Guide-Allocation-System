"""Streamlit interface for the mini-project guide allocation system."""

import csv
import io

import streamlit as st

import database


def rows_to_csv(rows, fieldnames):
    """Convert report rows to CSV text for a Streamlit download."""
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


st.set_page_config(page_title="Guide Allocation System", page_icon="📚", layout="wide")
database.init_db()

st.title("Guide Allocation System")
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
    st.download_button(
        "Download guide workload CSV",
        data=rows_to_csv(
            workload,
            ["guide_name", "department", "max_teams", "active_teams", "available_slots"],
        ),
        file_name="guide_workload.csv",
        mime="text/csv",
        key="download_guide_workload",
    )

    st.subheader("Unallocated teams")
    unallocated = database.get_unallocated_teams()
    if unallocated:
        st.dataframe(unallocated, use_container_width=True, hide_index=True)
    else:
        st.success("Every registered team currently has an active guide.")

    st.subheader("Reset application data")
    if st.button("Reset all data", key="reset_all_data_start"):
        st.session_state["confirm_reset_all"] = True
        st.rerun()
    if st.session_state.get("confirm_reset_all"):
        st.warning("This will permanently delete every guide, team, and allocation.")
        confirm_col, cancel_col = st.columns(2)
        with confirm_col:
            if st.button("Confirm reset", key="confirm_reset_all"):
                database.reset_all_data()
                st.session_state["confirm_reset_all"] = False
                st.success("All data has been reset.")
                st.rerun()
        with cancel_col:
            if st.button("Cancel reset", key="cancel_reset_all"):
                st.session_state["confirm_reset_all"] = False
                st.rerun()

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

    st.subheader("Edit a guide")
    if guides:
        guide_edit_labels = {
            f"{guide['guide_name']} (ID {guide['guide_id']})": guide["guide_id"]
            for guide in guides
        }
        selected_edit_guide = st.selectbox(
            "Guide to edit", list(guide_edit_labels), key="edit_guide_select"
        )
        selected_edit_guide_id = guide_edit_labels[selected_edit_guide]
        guide = next(
            item for item in guides if item["guide_id"] == selected_edit_guide_id
        )
        with st.form("edit_guide_form"):
            edited_name = st.text_input("Guide name", guide["guide_name"])
            edited_department = st.text_input("Department", guide["department"])
            edited_expertise = st.text_input(
                "Area of expertise", guide["area_of_expertise"]
            )
            edited_max_teams = st.number_input(
                "Maximum active teams",
                min_value=1,
                step=1,
                value=int(guide["max_teams"]),
            )
            edit_submitted = st.form_submit_button("Save guide changes")
        if edit_submitted:
            try:
                database.update_guide(
                    selected_edit_guide_id,
                    edited_name,
                    edited_department,
                    edited_expertise,
                    edited_max_teams,
                )
                st.success("Guide updated.")
                st.rerun()
            except ValueError as error:
                st.error(str(error))
    else:
        st.info("No guides are available to edit.")

    st.subheader("Delete a guide")
    if guides:
        delete_guide_labels = {
            f"{guide['guide_name']} (ID {guide['guide_id']})": guide["guide_id"]
            for guide in guides
        }
        selected_delete_guide = st.selectbox(
            "Guide to delete", list(delete_guide_labels), key="delete_guide_select"
        )
        if st.button("Delete guide", key="delete_guide_start"):
            st.session_state["confirm_delete_guide"] = delete_guide_labels[
                selected_delete_guide
            ]
            st.rerun()
        if st.session_state.get("confirm_delete_guide"):
            st.warning("Confirm deleting this guide?")
            confirm_col, cancel_col = st.columns(2)
            with confirm_col:
                if st.button("Confirm delete", key="confirm_delete_guide"):
                    try:
                        database.delete_guide(
                            st.session_state["confirm_delete_guide"]
                        )
                        st.session_state["confirm_delete_guide"] = None
                        st.success("Guide deleted.")
                        st.rerun()
                    except ValueError as error:
                        st.error(str(error))
            with cancel_col:
                if st.button("Cancel delete", key="cancel_delete_guide"):
                    st.session_state["confirm_delete_guide"] = None
                    st.rerun()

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
    st.download_button(
        "Download project teams CSV",
        data=rows_to_csv(
            teams,
            ["team_id", "team_name", "project_title", "domain", "member_count"],
        ),
        file_name="project_teams.csv",
        mime="text/csv",
        key="download_project_teams",
    )

    st.subheader("Edit a team")
    if teams:
        team_edit_labels = {
            f"{team['team_name']} — {team['project_title']} (ID {team['team_id']})":
            team["team_id"]
            for team in teams
        }
        selected_edit_team = st.selectbox(
            "Team to edit", list(team_edit_labels), key="edit_team_select"
        )
        selected_edit_team_id = team_edit_labels[selected_edit_team]
        team = next(item for item in teams if item["team_id"] == selected_edit_team_id)
        with st.form("edit_team_form"):
            edited_team_name = st.text_input("Team name", team["team_name"])
            edited_project_title = st.text_input(
                "Project title", team["project_title"]
            )
            edited_domain = st.text_input("Project domain", team["domain"])
            edited_member_count = st.number_input(
                "Number of members",
                min_value=1,
                step=1,
                value=int(team["member_count"]),
            )
            edit_team_submitted = st.form_submit_button("Save team changes")
        if edit_team_submitted:
            try:
                database.update_team(
                    selected_edit_team_id,
                    edited_team_name,
                    edited_project_title,
                    edited_domain,
                    edited_member_count,
                )
                st.success("Team updated.")
                st.rerun()
            except ValueError as error:
                st.error(str(error))
    else:
        st.info("No teams are available to edit.")

    st.subheader("Delete a team")
    if teams:
        delete_team_labels = {
            f"{team['team_name']} — {team['project_title']} (ID {team['team_id']})":
            team["team_id"]
            for team in teams
        }
        selected_delete_team = st.selectbox(
            "Team to delete", list(delete_team_labels), key="delete_team_select"
        )
        if st.button("Delete team", key="delete_team_start"):
            st.session_state["confirm_delete_team"] = delete_team_labels[
                selected_delete_team
            ]
            st.rerun()
        if st.session_state.get("confirm_delete_team"):
            st.warning(
                "Confirm deleting this team and all of its allocation records?"
            )
            confirm_col, cancel_col = st.columns(2)
            with confirm_col:
                if st.button("Confirm delete", key="confirm_delete_team"):
                    try:
                        database.delete_team(
                            st.session_state["confirm_delete_team"]
                        )
                        st.session_state["confirm_delete_team"] = None
                        st.success("Team and its allocation records deleted.")
                        st.rerun()
                    except ValueError as error:
                        st.error(str(error))
            with cancel_col:
                if st.button("Cancel delete", key="cancel_delete_team"):
                    st.session_state["confirm_delete_team"] = None
                    st.rerun()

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

    st.subheader("Remove a team's allocation")
    if active_allocations:
        remove_labels = {
            f"{item['team_name']} — {item['project_title']} "
            f"(currently {item['guide_name']})": item["team_id"]
            for item in active_allocations
        }
        selected_remove_team = st.selectbox(
            "Active team to remove", list(remove_labels), key="remove_allocation_team"
        )
        if st.button("Remove allocation", key="remove_allocation_start"):
            try:
                database.remove_team_allocation(
                    remove_labels[selected_remove_team]
                )
                st.success("Team allocation removed; the team is now unallocated.")
                st.rerun()
            except ValueError as error:
                st.error(str(error))
    else:
        st.info("No active allocations are available to remove.")

    st.subheader("Allocation history")
    allocation_history = database.get_all_allocations()
    if allocation_history:
        st.dataframe(
            allocation_history,
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("No allocation history yet.")
    st.download_button(
        "Download allocations CSV",
        data=rows_to_csv(
            allocation_history,
            [
                "allocation_id",
                "guide_id",
                "guide_name",
                "team_id",
                "team_name",
                "project_title",
                "allocated_date",
                "status",
            ],
        ),
        file_name="allocations.csv",
        mime="text/csv",
        key="download_allocations",
    )
