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
    """Return trimmed text or raise a clear validation error."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} is required.")
    return value.strip()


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
        connection.execute(
            """
            INSERT INTO guides (guide_name, department, area_of_expertise, max_teams)
            VALUES (?, ?, ?, ?)
            """,
            (name, dept, expertise, limit),
        )


def add_team(team_name, project_title, domain, member_count):
    """Register a team after validating its details."""
    name = _required_text(team_name, "Team name")
    title = _required_text(project_title, "Project title")
    team_domain = _required_text(domain, "Project domain")
    members = _positive_integer(member_count, "Number of members")

    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO teams (team_name, project_title, domain, member_count)
            VALUES (?, ?, ?, ?)
            """,
            (name, title, team_domain, members),
        )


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
        team = connection.execute(
            "SELECT team_id FROM teams WHERE team_id = ?", (team_id,)
        ).fetchone()
        if team is None:
            raise ValueError("The selected team does not exist.")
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
    """Delete all allocations, teams, and guides."""
    with get_connection() as connection:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("DELETE FROM allocations")
        connection.execute("DELETE FROM teams")
        connection.execute("DELETE FROM guides")
        connection.execute("DELETE FROM sqlite_sequence "
                           "WHERE name IN (?, ?, ?)",
                          ("allocations", "teams", "guides"))


def _fetch_all(query, parameters=()):
    """Run a read query and return its rows as ordinary dictionaries."""
    with get_connection() as connection:
        rows = connection.execute(query, parameters).fetchall()
    return [dict(row) for row in rows]


def get_guides():
    return _fetch_all(
        """
        SELECT guide_id, guide_name, department, area_of_expertise, max_teams
        FROM guides ORDER BY guide_name, guide_id
        """
    )


def get_teams():
    return _fetch_all(
        """
        SELECT team_id, team_name, project_title, domain, member_count
        FROM teams ORDER BY team_name, team_id
        """
    )


def get_guide_workload():
    """Show each guide's current active count and remaining capacity."""
    return _fetch_all(
        """
        SELECT g.guide_name, g.department, g.max_teams,
               COUNT(a.allocation_id) AS active_teams,
               g.max_teams - COUNT(a.allocation_id) AS available_slots
        FROM guides AS g
        LEFT JOIN allocations AS a
          ON a.guide_id = g.guide_id AND a.status = 'Active'
        GROUP BY g.guide_id, g.guide_name, g.department, g.max_teams
        ORDER BY g.guide_name, g.guide_id
        """
    )


def get_unallocated_teams():
    """Return teams without an Active allocation."""
    return _fetch_all(
        """
        SELECT t.team_id, t.team_name, t.project_title, t.domain, t.member_count
        FROM teams AS t
        LEFT JOIN allocations AS a
          ON a.team_id = t.team_id AND a.status = 'Active'
        WHERE a.allocation_id IS NULL
        ORDER BY t.team_name, t.team_id
        """
    )


def get_active_allocations():
    """Return active team and guide details for the allocation screen."""
    return _fetch_all(
        """
        SELECT a.team_id, a.allocated_date, t.team_name, t.project_title,
               g.guide_name
        FROM allocations AS a
        JOIN teams AS t ON t.team_id = a.team_id
        JOIN guides AS g ON g.guide_id = a.guide_id
        WHERE a.status = 'Active'
        ORDER BY t.team_name, t.team_id
        """
    )


def get_all_allocations():
    """Return all allocation history with guide and team names."""
    return _fetch_all(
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
