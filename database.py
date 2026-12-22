"""SQLite setup and database operations for guide allocation."""

import sqlite3
from contextlib import contextmanager
from pathlib import Path


DATABASE_PATH = Path(__file__).with_name("guide_allocation.db")


@contextmanager
def get_connection():
    """Open the database and return rows that can be accessed by column name."""
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def init_db():
    """Create the tables and indexes the first time the app runs."""
    with get_connection() as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS guides (
                guide_id INTEGER PRIMARY KEY AUTOINCREMENT,
                guide_name TEXT NOT NULL,
                department TEXT NOT NULL,
                area_of_expertise TEXT NOT NULL,
                max_teams INTEGER NOT NULL CHECK (max_teams > 0)
            );

            CREATE TABLE IF NOT EXISTS teams (
                team_id INTEGER PRIMARY KEY AUTOINCREMENT,
                team_name TEXT NOT NULL,
                project_title TEXT NOT NULL,
                domain TEXT NOT NULL,
                member_count INTEGER NOT NULL CHECK (member_count > 0)
            );

            CREATE TABLE IF NOT EXISTS allocations (
                allocation_id INTEGER PRIMARY KEY AUTOINCREMENT,
                guide_id INTEGER NOT NULL REFERENCES guides(guide_id),
                team_id INTEGER NOT NULL REFERENCES teams(team_id),
                allocated_date TEXT NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('Active', 'Reassigned', 'Removed'))
            );

            CREATE UNIQUE INDEX IF NOT EXISTS one_active_allocation_per_team
            ON allocations(team_id)
            WHERE status = 'Active';

            CREATE TABLE IF NOT EXISTS students (
                student_id INTEGER PRIMARY KEY AUTOINCREMENT,
                usn TEXT NOT NULL UNIQUE,
                student_name TEXT NOT NULL,
                team_id INTEGER NULL REFERENCES teams(team_id) ON DELETE SET NULL
            );
            """
        )

        allocation_schema = connection.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'allocations'"
        ).fetchone()
        if allocation_schema and "Removed" not in allocation_schema["sql"]:
            connection.executescript(
                """
                CREATE TABLE allocations_with_removed (
                    allocation_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guide_id INTEGER NOT NULL REFERENCES guides(guide_id),
                    team_id INTEGER NOT NULL REFERENCES teams(team_id),
                    allocated_date TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('Active', 'Reassigned', 'Removed'))
                );
                INSERT INTO allocations_with_removed
                    (allocation_id, guide_id, team_id, allocated_date, status)
                SELECT allocation_id, guide_id, team_id, allocated_date, status
                FROM allocations;
                DROP TABLE allocations;
                ALTER TABLE allocations_with_removed RENAME TO allocations;
                CREATE UNIQUE INDEX IF NOT EXISTS one_active_allocation_per_team
                ON allocations(team_id)
                WHERE status = 'Active';
                """
            )


def _required_text(value, label):
    """Return normalized text or reject blank, short, or Swagger placeholder values."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} is required.")
    normalized = value.strip()
    if normalized.casefold() == "string":
        raise ValueError(f'{label} cannot be the placeholder value "string".')
    if len(normalized) < 2:
        raise ValueError(f"{label} must contain at least 2 characters.")
    return normalized


def _is_valid_text(value):
    """Check persisted text against the same rules as new input."""
    if not isinstance(value, str):
        return False
    normalized = value.strip()
    return len(normalized) >= 2 and normalized.casefold() != "string"


def _has_valid_text(row, *fields):
    return all(_is_valid_text(row[field]) for field in fields)


def _normalized_record(row, *fields):
    normalized = dict(row)
    for field in fields:
        if isinstance(normalized[field], str):
            normalized[field] = normalized[field].strip()
    return normalized


def _positive_integer(value, label):
    """Validate positive integer values, including values from UI number inputs."""
    if isinstance(value, bool):
        raise ValueError(f"{label} must be a positive whole number.")
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{label} must be a positive whole number.") from None
    if number < 1 or number != value:
        raise ValueError(f"{label} must be a positive whole number.")
    return number


def add_guide(guide_name, department, area_of_expertise, max_teams):
    """Add a guide after validating the form values."""
    name = _required_text(guide_name, "Guide name")
    dept = _required_text(department, "Department")
    expertise = _required_text(area_of_expertise, "Area of expertise")
    limit = _positive_integer(max_teams, "Maximum active teams")

    with get_connection() as connection:
        cursor = connection.execute(
            """
            INSERT INTO guides (guide_name, department, area_of_expertise, max_teams)
            VALUES (?, ?, ?, ?)
            """,
            (name, dept, expertise, limit),
        )
        return cursor.lastrowid


def add_team(team_name, project_title, domain, member_count):
    """Register a team after validating its details."""
    name = _required_text(team_name, "Team name")
    title = _required_text(project_title, "Project title")
    team_domain = _required_text(domain, "Project domain")
    members = _positive_integer(member_count, "Number of members")

    with get_connection() as connection:
        cursor = connection.execute(
            """
            INSERT INTO teams (team_name, project_title, domain, member_count)
            VALUES (?, ?, ?, ?)
            """,
            (name, title, team_domain, members),
        )
        return cursor.lastrowid


def _get_guide(connection, guide_id):
    """Find a guide or raise a useful error."""
    guide = connection.execute(
        "SELECT guide_id, max_teams FROM guides WHERE guide_id = ?", (guide_id,)
    ).fetchone()
    if guide is None:
        raise ValueError("The selected guide does not exist.")
    return guide


def _get_team(connection, team_id):
    """Find a team or raise a useful error."""
    team = connection.execute(
        "SELECT team_id FROM teams WHERE team_id = ?", (team_id,)
    ).fetchone()
    if team is None:
        raise ValueError("The selected team does not exist.")


def _check_guide_capacity(connection, guide_id, guide):
    """Count only Active allocations when enforcing a guide's limit."""
    active_count = connection.execute(
        """
        SELECT COUNT(*) AS team_count
        FROM allocations
        WHERE guide_id = ? AND status = 'Active'
        """,
        (guide_id,),
    ).fetchone()["team_count"]
    if active_count >= guide["max_teams"]:
        raise ValueError("This guide has reached their maximum active team limit.")


def allocate_team(guide_id, team_id):
    """Create one Active allocation if the team and guide are eligible."""
    guide_id = _positive_integer(guide_id, "Guide")
    team_id = _positive_integer(team_id, "Team")

    with get_connection() as connection:
        connection.execute("BEGIN IMMEDIATE")
        guide = _get_guide(connection, guide_id)
        _get_team(connection, team_id)

        already_allocated = connection.execute(
            """
            SELECT 1 FROM allocations
            WHERE team_id = ? AND status = 'Active'
            """,
            (team_id,),
        ).fetchone()
        if already_allocated:
            raise ValueError("This team already has an active guide.")

        _check_guide_capacity(connection, guide_id, guide)
        connection.execute(
            """
            INSERT INTO allocations (guide_id, team_id, allocated_date, status)
            VALUES (?, ?, DATE('now'), 'Active')
            """,
            (guide_id, team_id),
        )


def reassign_team(team_id, new_guide_id):
    """Mark the old allocation Reassigned and create a new Active allocation."""
    team_id = _positive_integer(team_id, "Team")
    new_guide_id = _positive_integer(new_guide_id, "New guide")

    with get_connection() as connection:
        connection.execute("BEGIN IMMEDIATE")
        _get_team(connection, team_id)
        new_guide = _get_guide(connection, new_guide_id)
        old_allocation = connection.execute(
            """
            SELECT allocation_id, guide_id
            FROM allocations
            WHERE team_id = ? AND status = 'Active'
            """,
            (team_id,),
        ).fetchone()
        if old_allocation is None:
            raise ValueError("This team does not have an active guide to reassign.")
        if old_allocation["guide_id"] == new_guide_id:
            raise ValueError("Choose a different guide for reassignment.")

        _check_guide_capacity(connection, new_guide_id, new_guide)
        connection.execute(
            "UPDATE allocations SET status = 'Reassigned' WHERE allocation_id = ?",
            (old_allocation["allocation_id"],),
        )
        connection.execute(
            """
            INSERT INTO allocations (guide_id, team_id, allocated_date, status)
            VALUES (?, ?, DATE('now'), 'Active')
            """,
            (new_guide_id, team_id),
        )


def update_guide(guide_id, guide_name, department, area_of_expertise, max_teams):
    """Edit a guide while ensuring capacity is not below active assignments."""
    guide_id = _positive_integer(guide_id, "Guide")
    name = _required_text(guide_name, "Guide name")
    dept = _required_text(department, "Department")
    expertise = _required_text(area_of_expertise, "Area of expertise")
    limit = _positive_integer(max_teams, "Maximum active teams")

    with get_connection() as connection:
        guide = connection.execute(
            "SELECT guide_id FROM guides WHERE guide_id = ?", (guide_id,)
        ).fetchone()
        if guide is None:
            raise ValueError("The selected guide does not exist.")
        active_count = connection.execute(
            "SELECT COUNT(*) AS team_count FROM allocations "
            "WHERE guide_id = ? AND status = 'Active'",
            (guide_id,),
        ).fetchone()["team_count"]
        if limit < active_count:
            raise ValueError(
                f"Maximum active teams cannot be below the current active team count "
                f"of {active_count}."
            )
        connection.execute(
            """
            UPDATE guides
            SET guide_name = ?, department = ?, area_of_expertise = ?, max_teams = ?
            WHERE guide_id = ?
            """,
            (name, dept, expertise, limit, guide_id),
        )


def delete_guide(guide_id):
    """Delete a guide and past allocation records, but never an active guide."""
    guide_id = _positive_integer(guide_id, "Guide")
    with get_connection() as connection:
        connection.execute("BEGIN IMMEDIATE")
        guide = connection.execute(
            "SELECT guide_id FROM guides WHERE guide_id = ?", (guide_id,)
        ).fetchone()
        if guide is None:
            raise ValueError("The selected guide does not exist.")
        active_allocation = connection.execute(
            "SELECT 1 FROM allocations "
            "WHERE guide_id = ? AND status = 'Active' LIMIT 1",
            (guide_id,),
        ).fetchone()
        if active_allocation:
            raise ValueError(
                "This guide has active teams. Reassign or remove those allocations "
                "before deleting the guide."
            )
        connection.execute(
            "DELETE FROM allocations WHERE guide_id = ?", (guide_id,)
        )
        connection.execute(
            "DELETE FROM guides WHERE guide_id = ?", (guide_id,)
        )


def update_team(team_id, team_name, project_title, domain, member_count):
    """Edit a project's team details."""
    team_id = _positive_integer(team_id, "Team")
    name = _required_text(team_name, "Team name")
    title = _required_text(project_title, "Project title")
    team_domain = _required_text(domain, "Project domain")
    members = _positive_integer(member_count, "Number of members")

    with get_connection() as connection:
        connection.execute("BEGIN IMMEDIATE")
        team = connection.execute(
            "SELECT team_id FROM teams WHERE team_id = ?", (team_id,)
        ).fetchone()
        if team is None:
            raise ValueError("The selected team does not exist.")
        assigned_count = connection.execute(
            "SELECT COUNT(*) AS student_count FROM students WHERE team_id = ?",
            (team_id,),
        ).fetchone()["student_count"]
        if members < assigned_count:
            raise ValueError(
                "Member count cannot be below the number of students assigned "
                f"to this team ({assigned_count})."
            )
        connection.execute(
            """
            UPDATE teams
            SET team_name = ?, project_title = ?, domain = ?, member_count = ?
            WHERE team_id = ?
            """,
            (name, title, team_domain, members, team_id),
        )


def delete_team(team_id):
    """Delete a team and every allocation record associated with it."""
    team_id = _positive_integer(team_id, "Team")
    with get_connection() as connection:
        connection.execute("BEGIN IMMEDIATE")
        team = connection.execute(
            "SELECT team_id FROM teams WHERE team_id = ?", (team_id,)
        ).fetchone()
        if team is None:
            raise ValueError("The selected team does not exist.")
        connection.execute(
            "UPDATE students SET team_id = NULL WHERE team_id = ?", (team_id,)
        )
        connection.execute(
            "DELETE FROM allocations WHERE team_id = ?", (team_id,)
        )
        connection.execute(
            "DELETE FROM teams WHERE team_id = ?", (team_id,)
        )


def remove_team_allocation(team_id):
    """Mark a team's active allocation as Removed, making the team unallocated."""
    team_id = _positive_integer(team_id, "Team")
    with get_connection() as connection:
        active_allocation = connection.execute(
            "SELECT allocation_id FROM allocations "
            "WHERE team_id = ? AND status = 'Active'",
            (team_id,),
        ).fetchone()
        if active_allocation is None:
            raise ValueError("This team does not have an active allocation.")
        connection.execute(
            "UPDATE allocations SET status = 'Removed' "
            "WHERE allocation_id = ?",
            (active_allocation["allocation_id"],),
        )


def reset_all_data():
    """Delete all students, allocations, teams, and guides."""
    with get_connection() as connection:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("DELETE FROM students")
        connection.execute("DELETE FROM allocations")
        connection.execute("DELETE FROM teams")
        connection.execute("DELETE FROM guides")
        connection.execute("DELETE FROM sqlite_sequence "
                           "WHERE name IN (?, ?, ?, ?)",
                           ("students", "allocations", "teams", "guides"))


def add_student(usn, student_name):
    """Add an unassigned student."""
    student_usn = _required_text(usn, "USN")
    name = _required_text(student_name, "Student name")
    try:
        with get_connection() as connection:
            cursor = connection.execute(
                "INSERT INTO students (usn, student_name) VALUES (?, ?)",
                (student_usn, name),
            )
            return cursor.lastrowid
    except sqlite3.IntegrityError as error:
        if "students.usn" in str(error):
            raise ValueError("A student with this USN already exists.") from error
        raise


def get_students():
    """Return all students and their current team details, if assigned."""
    students = _fetch_all(
        """
        SELECT s.student_id, s.usn, s.student_name, s.team_id,
               t.team_name, t.project_title
        FROM students AS s
        LEFT JOIN teams AS t ON t.team_id = s.team_id
        ORDER BY s.student_name, s.student_id
        """
    )
    return [
        _normalized_record(
            student,
            "usn",
            "student_name",
            "team_name",
            "project_title",
        )
        for student in students
        if _has_valid_text(student, "usn", "student_name")
        and (
            student["team_id"] is None
            or _has_valid_text(student, "team_name", "project_title")
        )
    ]


def get_students_for_team(team_id):
    """Return students assigned to a team."""
    team_id = _positive_integer(team_id, "Team")
    valid_team_ids = {team["team_id"] for team in get_teams()}
    if team_id not in valid_team_ids:
        return []
    students = _fetch_all(
        """
        SELECT student_id, usn, student_name, team_id
        FROM students
        WHERE team_id = ?
        ORDER BY student_name, student_id
        """,
        (team_id,),
    )
    return [
        _normalized_record(student, "usn", "student_name")
        for student in students
        if _has_valid_text(student, "usn", "student_name")
    ]


def update_student(student_id, usn, student_name):
    """Edit a student's USN and name without changing their team assignment."""
    student_id = _positive_integer(student_id, "Student")
    student_usn = _required_text(usn, "USN")
    name = _required_text(student_name, "Student name")
    with get_connection() as connection:
        student = connection.execute(
            "SELECT student_id FROM students WHERE student_id = ?",
            (student_id,),
        ).fetchone()
        if student is None:
            raise ValueError("The selected student does not exist.")
        try:
            connection.execute(
                "UPDATE students SET usn = ?, student_name = ? "
                "WHERE student_id = ?",
                (student_usn, name, student_id),
            )
        except sqlite3.IntegrityError as error:
            if "students.usn" in str(error):
                raise ValueError(
                    "A student with this USN already exists."
                ) from error
            raise


def delete_student(student_id):
    """Delete a student."""
    student_id = _positive_integer(student_id, "Student")
    with get_connection() as connection:
        cursor = connection.execute(
            "DELETE FROM students WHERE student_id = ?", (student_id,)
        )
        if cursor.rowcount == 0:
            raise ValueError("The selected student does not exist.")


def assign_student_to_team(student_id, team_id):
    """Assign a student to a team while enforcing its member capacity."""
    student_id = _positive_integer(student_id, "Student")
    team_id = _positive_integer(team_id, "Team")
    with get_connection() as connection:
        connection.execute("BEGIN IMMEDIATE")
        student = connection.execute(
            "SELECT student_id, team_id FROM students WHERE student_id = ?",
            (student_id,),
        ).fetchone()
        if student is None:
            raise ValueError("The selected student does not exist.")
        team = connection.execute(
            "SELECT team_id, member_count FROM teams WHERE team_id = ?",
            (team_id,),
        ).fetchone()
        if team is None:
            raise ValueError("The selected team does not exist.")
        if student["team_id"] == team_id:
            return
        assigned_count = connection.execute(
            "SELECT COUNT(*) AS student_count FROM students WHERE team_id = ?",
            (team_id,),
        ).fetchone()["student_count"]
        if assigned_count >= team["member_count"]:
            raise ValueError("This team has reached its student capacity.")
        connection.execute(
            "UPDATE students SET team_id = ? WHERE student_id = ?",
            (team_id, student_id),
        )


def remove_student_from_team(student_id):
    """Remove a student's team assignment."""
    student_id = _positive_integer(student_id, "Student")
    with get_connection() as connection:
        cursor = connection.execute(
            "UPDATE students SET team_id = NULL WHERE student_id = ?",
            (student_id,),
        )
        if cursor.rowcount == 0:
            raise ValueError("The selected student does not exist.")


def _fetch_all(query, parameters=()):
    """Run a read query and return its rows as ordinary dictionaries."""
    with get_connection() as connection:
        rows = connection.execute(query, parameters).fetchall()
    return [dict(row) for row in rows]


def get_guides():
    guides = _fetch_all(
        """
        SELECT guide_id, guide_name, department, area_of_expertise, max_teams
        FROM guides ORDER BY guide_name, guide_id
        """
    )
    return [
        _normalized_record(
            guide, "guide_name", "department", "area_of_expertise"
        )
        for guide in guides
        if _has_valid_text(
            guide, "guide_name", "department", "area_of_expertise"
        )
    ]


def get_teams():
    teams = _fetch_all(
        """
        SELECT team_id, team_name, project_title, domain, member_count
        FROM teams ORDER BY team_name, team_id
        """
    )
    return [
        _normalized_record(team, "team_name", "project_title", "domain")
        for team in teams
        if _has_valid_text(team, "team_name", "project_title", "domain")
    ]


def get_guide_workload():
    """Show each guide's current active count and remaining capacity."""
    guides = get_guides()
    valid_guide_ids = {guide["guide_id"] for guide in guides}
    valid_team_ids = {team["team_id"] for team in get_teams()}
    active_allocations = _fetch_all(
        """
        SELECT guide_id, team_id
        FROM allocations
        WHERE status = 'Active'
        """
    )
    active_counts = {guide_id: 0 for guide_id in valid_guide_ids}
    for allocation in active_allocations:
        if (
            allocation["guide_id"] in valid_guide_ids
            and allocation["team_id"] in valid_team_ids
        ):
            active_counts[allocation["guide_id"]] += 1

    return [
        {
            "guide_name": guide["guide_name"],
            "department": guide["department"],
            "max_teams": guide["max_teams"],
            "active_teams": active_counts[guide["guide_id"]],
            "available_slots": (
                guide["max_teams"] - active_counts[guide["guide_id"]]
            ),
        }
        for guide in guides
    ]


def get_unallocated_teams():
    """Return valid teams without any Active allocation."""
    active_team_ids = {
        row["team_id"]
        for row in _fetch_all(
            "SELECT DISTINCT team_id FROM allocations WHERE status = 'Active'"
        )
    }
    return [
        team for team in get_teams() if team["team_id"] not in active_team_ids
    ]


def get_active_allocations():
    """Return active allocations whose guide and team details are valid."""
    valid_guide_ids = {guide["guide_id"] for guide in get_guides()}
    valid_team_ids = {team["team_id"] for team in get_teams()}
    allocations = _fetch_all(
        """
        SELECT a.guide_id, a.team_id, a.allocated_date,
               t.team_name, t.project_title, g.guide_name
        FROM allocations AS a
        JOIN teams AS t ON t.team_id = a.team_id
        JOIN guides AS g ON g.guide_id = a.guide_id
        WHERE a.status = 'Active'
        ORDER BY t.team_name, t.team_id
        """
    )
    return [
        {
            key: value
            for key, value in _normalized_record(
                allocation, "team_name", "project_title", "guide_name"
            ).items()
            if key != "guide_id"
        }
        for allocation in allocations
        if allocation["guide_id"] in valid_guide_ids
        and allocation["team_id"] in valid_team_ids
    ]


def get_all_allocations():
    """Return all allocation history with guide and team names."""
    valid_guide_ids = {guide["guide_id"] for guide in get_guides()}
    valid_team_ids = {team["team_id"] for team in get_teams()}
    allocations = _fetch_all(
        """
        SELECT a.allocation_id, a.guide_id, g.guide_name,
               a.team_id, t.team_name, t.project_title,
               a.allocated_date, a.status
        FROM allocations AS a
        JOIN teams AS t ON t.team_id = a.team_id
        JOIN guides AS g ON g.guide_id = a.guide_id
        ORDER BY a.allocated_date DESC, a.allocation_id DESC
        """
    )
    return [
        _normalized_record(
            allocation, "guide_name", "team_name", "project_title"
        )
        for allocation in allocations
        if allocation["guide_id"] in valid_guide_ids
        and allocation["team_id"] in valid_team_ids
    ]
