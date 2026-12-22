"""Streamlit interface for the mini-project guide allocation system."""

import csv
import io

import requests
import streamlit as st


API_BASE_URL = "http://127.0.0.1:8000"
REQUEST_TIMEOUT = 5


def api_request(method, path, **kwargs):
    """Send a request to the API and stop clearly if the service is unavailable."""
    try:
        return requests.request(
            method,
            f"{API_BASE_URL}{path}",
            timeout=REQUEST_TIMEOUT,
            **kwargs,
        )
    except requests.ConnectionError:
        st.error(
            "The API is not running. Start it in another terminal with "
            "`uvicorn api:app --reload`, then refresh this page."
        )
        st.stop()
    except requests.RequestException as error:
        st.error(f"Could not communicate with the API: {error}")
        st.stop()


def show_api_error(response):
    """Display a JSON API error, falling back to its HTTP status."""
    try:
        payload = response.json()
    except ValueError:
        payload = {}
    if isinstance(payload, dict):
        message = payload.get(
            "message",
            payload.get(
                "detail", f"Request failed with status {response.status_code}."
            ),
        )
    else:
        message = f"Request failed with status {response.status_code}."
    st.error(message)


def api_data(method, path, **kwargs):
    """Return decoded JSON data or stop on an unsuccessful API response."""
    response = api_request(method, path, **kwargs)
    if not response.ok:
        show_api_error(response)
        st.stop()
    if response.status_code == 204:
        return None
    try:
        return response.json()
    except ValueError:
        st.error("The API returned an invalid JSON response.")
        st.stop()


def submit_api_action(method, path, success_message, **kwargs):
    """Display a write result and refresh the view after successful changes."""
    response = api_request(method, path, **kwargs)
    if response.ok:
        st.success(success_message)
        st.rerun()
    show_api_error(response)


def rows_to_csv(rows, fieldnames):
    """Convert report rows to CSV text for a Streamlit download."""
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


def label_to_id(items, label_function, id_field):
    return {label_function(item): item[id_field] for item in items}


st.set_page_config(page_title="Guide Allocation System", page_icon="📚", layout="wide")
st.title("Guide Allocation System")
st.caption("Manage guides, project teams, students, and their allocations.")

guides = api_data("GET", "/guides")
teams = api_data("GET", "/teams")
students = api_data("GET", "/students")
workload = api_data("GET", "/workload")
unallocated_teams = api_data("GET", "/teams/unallocated")
allocation_history = api_data("GET", "/allocations")
active_allocations = [
    item for item in allocation_history if item["status"] == "Active"
]

guide_labels = label_to_id(
    guides,
    lambda item: f"{item['guide_name']} (ID {item['guide_id']})",
    "guide_id",
)
team_labels = label_to_id(
    teams,
    lambda item: (
        f"{item['team_name']} — {item['project_title']} (ID {item['team_id']})"
    ),
    "team_id",
)
student_labels = label_to_id(
    students,
    lambda item: (
        f"{item['student_name']} ({item['usn']}, ID {item['student_id']})"
    ),
    "student_id",
)

overview_tab, guides_tab, teams_tab, allocations_tab, students_tab = st.tabs(
    ["Overview", "Guides", "Teams", "Allocations", "Students"]
)

with overview_tab:
    st.subheader("Guide-wise workload")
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
    if unallocated_teams:
        st.dataframe(unallocated_teams, use_container_width=True, hide_index=True)
    else:
        st.success("Every registered team currently has an active guide.")

    st.subheader("Reset application data")
    if st.button("Reset all data", key="reset_all_data_start"):
        st.session_state["confirm_reset_all"] = True
        st.rerun()
    if st.session_state.get("confirm_reset_all"):
        st.warning(
            "This permanently deletes every guide, team, student, and allocation."
        )
        confirm_col, cancel_col = st.columns(2)
        with confirm_col:
            if st.button("Confirm reset", key="confirm_reset_all"):
                response = api_request("POST", "/reset")
                if response.ok:
                    st.session_state["confirm_reset_all"] = False
                    st.success("All data has been reset.")
                    st.rerun()
                show_api_error(response)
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
        submit_api_action(
            "POST",
            "/guides",
            "Guide added.",
            json={
                "guide_name": guide_name,
                "department": department,
                "area_of_expertise": expertise,
                "max_teams": max_teams,
            },
        )

    st.subheader("Registered guides")
    if guides:
        st.dataframe(guides, use_container_width=True, hide_index=True)
    else:
        st.info("No guides have been added yet.")

    st.subheader("Edit a guide")
    if guides:
        selected_label = st.selectbox(
            "Guide to edit", list(guide_labels), key="edit_guide_select"
        )
        selected_id = guide_labels[selected_label]
        guide = next(item for item in guides if item["guide_id"] == selected_id)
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
            submit_api_action(
                "PUT",
                f"/guides/{selected_id}",
                "Guide updated.",
                json={
                    "guide_name": edited_name,
                    "department": edited_department,
                    "area_of_expertise": edited_expertise,
                    "max_teams": edited_max_teams,
                },
            )
    else:
        st.info("No guides are available to edit.")

    st.subheader("Delete a guide")
    if guides:
        selected_label = st.selectbox(
            "Guide to delete", list(guide_labels), key="delete_guide_select"
        )
        if st.button("Delete guide", key="delete_guide_start"):
            st.session_state["confirm_delete_guide"] = guide_labels[selected_label]
            st.rerun()
        if st.session_state.get("confirm_delete_guide"):
            st.warning("Confirm deleting this guide?")
            confirm_col, cancel_col = st.columns(2)
            with confirm_col:
                if st.button("Confirm delete", key="confirm_delete_guide"):
                    response = api_request(
                        "DELETE",
                        f"/guides/{st.session_state['confirm_delete_guide']}",
                    )
                    if response.ok:
                        st.session_state["confirm_delete_guide"] = None
                        st.success("Guide deleted.")
                        st.rerun()
                    show_api_error(response)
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
        submit_api_action(
            "POST",
            "/teams",
            "Team registered.",
            json={
                "team_name": team_name,
                "project_title": project_title,
                "domain": domain,
                "member_count": member_count,
            },
        )

    student_map = {}
    for student in students:
        if student["team_id"] is not None:
            student_map.setdefault(student["team_id"], []).append(student)
    team_report = []
    for team in teams:
        roster = student_map.get(team["team_id"], [])
        team_report.append(
            {
                **team,
                "student_count": len(roster),
                "student_names": "; ".join(
                    student["student_name"] for student in roster
                ),
                "student_usns": "; ".join(student["usn"] for student in roster),
            }
        )

    st.subheader("Registered teams")
    if team_report:
        st.dataframe(team_report, use_container_width=True, hide_index=True)
    else:
        st.info("No teams have been registered yet.")
    st.download_button(
        "Download project teams CSV",
        data=rows_to_csv(
            team_report,
            [
                "team_id",
                "team_name",
                "project_title",
                "domain",
                "member_count",
                "student_count",
                "student_names",
                "student_usns",
            ],
        ),
        file_name="project_teams.csv",
        mime="text/csv",
        key="download_project_teams",
    )

    st.subheader("Edit a team")
    if teams:
        selected_label = st.selectbox(
            "Team to edit", list(team_labels), key="edit_team_select"
        )
        selected_id = team_labels[selected_label]
        team = next(item for item in teams if item["team_id"] == selected_id)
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
            edit_submitted = st.form_submit_button("Save team changes")
        if edit_submitted:
            submit_api_action(
                "PUT",
                f"/teams/{selected_id}",
                "Team updated.",
                json={
                    "team_name": edited_team_name,
                    "project_title": edited_project_title,
                    "domain": edited_domain,
                    "member_count": edited_member_count,
                },
            )
    else:
        st.info("No teams are available to edit.")

    st.subheader("Delete a team")
    if teams:
        selected_label = st.selectbox(
            "Team to delete", list(team_labels), key="delete_team_select"
        )
        if st.button("Delete team", key="delete_team_start"):
            st.session_state["confirm_delete_team"] = team_labels[selected_label]
            st.rerun()
        if st.session_state.get("confirm_delete_team"):
            st.warning(
                "Deleting this team also removes its allocations. Its students "
                "will remain registered and become unassigned."
            )
            confirm_col, cancel_col = st.columns(2)
            with confirm_col:
                if st.button("Confirm delete", key="confirm_delete_team"):
                    response = api_request(
                        "DELETE",
                        f"/teams/{st.session_state['confirm_delete_team']}",
                    )
                    if response.ok:
                        st.session_state["confirm_delete_team"] = None
                        st.success("Team and its allocations deleted.")
                        st.rerun()
                    show_api_error(response)
            with cancel_col:
                if st.button("Cancel delete", key="cancel_delete_team"):
                    st.session_state["confirm_delete_team"] = None
                    st.rerun()

with allocations_tab:
    st.subheader("Allocate a guide")
    if not guides:
        st.info("Add a guide before creating an allocation.")
    elif not unallocated_teams:
        st.info("There are no unallocated teams.")
    else:
        unallocated_labels = label_to_id(
            unallocated_teams,
            lambda item: (
                f"{item['team_name']} — {item['project_title']} "
                f"(ID {item['team_id']})"
            ),
            "team_id",
        )
        with st.form("allocate_form"):
            selected_guide = st.selectbox("Guide", list(guide_labels))
            selected_team = st.selectbox(
                "Unallocated team", list(unallocated_labels)
            )
            submitted = st.form_submit_button("Allocate guide")
        if submitted:
            submit_api_action(
                "POST",
                "/allocations",
                "Guide allocated.",
                json={
                    "guide_id": guide_labels[selected_guide],
                    "team_id": unallocated_labels[selected_team],
                },
            )

    st.subheader("Reassign an active team")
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
            submit_api_action(
                "PUT",
                "/allocations/reassign",
                "Team reassigned.",
                json={
                    "team_id": allocation_labels[selected_allocation],
                    "new_guide_id": guide_labels[selected_new_guide],
                },
            )

    st.subheader("Active allocations")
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
            submit_api_action(
                "PUT",
                "/allocations/remove",
                "Team allocation removed; the team is now unallocated.",
                json={"team_id": remove_labels[selected_remove_team]},
            )
    else:
        st.info("No active allocations are available to remove.")

    st.subheader("Allocation history")
    if allocation_history:
        st.dataframe(allocation_history, use_container_width=True, hide_index=True)
    else:
        st.info("No allocation history yet.")
    allocations_report = []
    for allocation in allocation_history:
        roster = student_map.get(allocation["team_id"], [])
        allocations_report.append(
            {
                **allocation,
                "student_names": "; ".join(
                    student["student_name"] for student in roster
                ),
                "student_usns": "; ".join(student["usn"] for student in roster),
            }
        )
    st.download_button(
        "Download allocations CSV",
        data=rows_to_csv(
            allocations_report,
            [
                "allocation_id",
                "guide_id",
                "guide_name",
                "team_id",
                "team_name",
                "project_title",
                "allocated_date",
                "status",
                "student_names",
                "student_usns",
            ],
        ),
        file_name="allocations.csv",
        mime="text/csv",
        key="download_allocations",
    )

with students_tab:
    st.subheader("Add a student")
    with st.form("add_student_form", clear_on_submit=True):
        usn = st.text_input("USN")
        student_name = st.text_input("Student name")
        submitted = st.form_submit_button("Add student")
    if submitted:
        submit_api_action(
            "POST",
            "/students",
            "Student added.",
            json={"usn": usn, "student_name": student_name},
        )

    st.subheader("Registered students")
    if students:
        st.dataframe(students, use_container_width=True, hide_index=True)
    else:
        st.info("No students have been registered yet.")
    st.download_button(
        "Download students CSV",
        data=rows_to_csv(
            students,
            [
                "student_id",
                "usn",
                "student_name",
                "team_id",
                "team_name",
                "project_title",
            ],
        ),
        file_name="students.csv",
        mime="text/csv",
        key="download_students",
    )

    st.subheader("Edit a student")
    if students:
        selected_label = st.selectbox(
            "Student to edit", list(student_labels), key="edit_student_select"
        )
        selected_id = student_labels[selected_label]
        student = next(
            item for item in students if item["student_id"] == selected_id
        )
        with st.form("edit_student_form"):
            edited_usn = st.text_input("USN", student["usn"])
            edited_student_name = st.text_input(
                "Student name", student["student_name"]
            )
            edit_submitted = st.form_submit_button("Save student changes")
        if edit_submitted:
            submit_api_action(
                "PUT",
                f"/students/{selected_id}",
                "Student updated.",
                json={"usn": edited_usn, "student_name": edited_student_name},
            )
    else:
        st.info("No students are available to edit.")

    st.subheader("Assign or remove a student from a team")
    if not students:
        st.info("Add a student before assigning them to a team.")
    else:
        assignment_options = ["Not assigned"] + list(team_labels)
        team_id_by_assignment = {
            label: team_id for label, team_id in team_labels.items()
        }
        with st.form("student_team_form"):
            selected_student = st.selectbox(
                "Student", list(student_labels), key="assign_student_select"
            )
            selected_assignment = st.selectbox(
                "Team", assignment_options, key="assign_student_team"
            )
            assignment_submitted = st.form_submit_button("Save team assignment")
        if assignment_submitted:
            submit_api_action(
                "PUT",
                f"/students/{student_labels[selected_student]}/team",
                "Student team assignment updated.",
                json={
                    "team_id": team_id_by_assignment.get(selected_assignment),
                },
            )

    st.subheader("Delete a student")
    if students:
        selected_label = st.selectbox(
            "Student to delete", list(student_labels), key="delete_student_select"
        )
        if st.button("Delete student", key="delete_student_start"):
            st.session_state["confirm_delete_student"] = student_labels[
                selected_label
            ]
            st.rerun()
        if st.session_state.get("confirm_delete_student"):
            st.warning("Confirm deleting this student?")
            confirm_col, cancel_col = st.columns(2)
            with confirm_col:
                if st.button("Confirm delete", key="confirm_delete_student"):
                    response = api_request(
                        "DELETE",
                        f"/students/{st.session_state['confirm_delete_student']}",
                    )
                    if response.ok:
                        st.session_state["confirm_delete_student"] = None
                        st.success("Student deleted.")
                        st.rerun()
                    show_api_error(response)
            with cancel_col:
                if st.button("Cancel delete", key="cancel_delete_student"):
                    st.session_state["confirm_delete_student"] = None
                    st.rerun()

    st.subheader("Students by team")
    if teams:
        selected_team_label = st.selectbox(
            "Team roster", list(team_labels), key="team_roster_select"
        )
        team_id = team_labels[selected_team_label]
        roster = api_data("GET", f"/teams/{team_id}/students")
        if roster:
            st.dataframe(roster, use_container_width=True, hide_index=True)
        else:
            st.info("No students are assigned to this team.")
    else:
        st.info("Register a team to view its student roster.")
