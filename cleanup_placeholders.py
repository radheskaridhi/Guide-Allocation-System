"""Interactively remove database records containing Swagger placeholder text."""

import database


PLACEHOLDER = "string"
RECORDS = {
    "guides": ("guide_id", ("guide_name", "department", "area_of_expertise")),
    "teams": ("team_id", ("team_name", "project_title", "domain")),
    "students": ("student_id", ("usn", "student_name")),
}


def _is_placeholder(value):
    return isinstance(value, str) and value.strip().casefold() == PLACEHOLDER


def _find_placeholder_records(connection):
    matches = {}
    for table, (id_column, text_columns) in RECORDS.items():
        columns = ", ".join((id_column,) + text_columns)
        rows = connection.execute(
            f"SELECT {columns} FROM {table}"
        ).fetchall()
        matches[table] = [
            dict(row)
            for row in rows
            if any(_is_placeholder(row[column]) for column in text_columns)
        ]
    return matches


def _print_records(matches):
    for table, records in matches.items():
        print(f"\n{table.title()}:")
        if not records:
            print("  None")
            continue
        id_column, text_columns = RECORDS[table]
        for record in records:
            values = ", ".join(
                f"{column}={record[column]!r}" for column in text_columns
            )
            print(f"  ID {record[id_column]}: {values}")


def _delete_ids(connection, table, id_column, ids):
    if not ids:
        return
    placeholders = ", ".join("?" for _ in ids)
    connection.execute(
        f"DELETE FROM {table} WHERE {id_column} IN ({placeholders})",
        ids,
    )


def main():
    database.init_db()
    with database.get_connection() as connection:
        matches = _find_placeholder_records(connection)

    _print_records(matches)
    listed_ids = {
        table: {record[RECORDS[table][0]] for record in records}
        for table, records in matches.items()
    }
    if not any(listed_ids.values()):
        print("\nNo placeholder records were found.")
        return

    answer = input(
        '\nDelete these records and their allocation records? Type y or n: '
    ).strip().casefold()
    if answer != "y":
        print("Cleanup cancelled; no data was deleted.")
        return

    with database.get_connection() as connection:
        connection.execute("BEGIN IMMEDIATE")
        current_matches = _find_placeholder_records(connection)
        confirmed = {
            table: [
                record
                for record in records
                if record[RECORDS[table][0]] in listed_ids[table]
            ]
            for table, records in current_matches.items()
        }
        guide_ids = [record["guide_id"] for record in confirmed["guides"]]
        team_ids = [record["team_id"] for record in confirmed["teams"]]
        student_ids = [record["student_id"] for record in confirmed["students"]]

        _delete_ids(connection, "allocations", "guide_id", guide_ids)
        _delete_ids(connection, "allocations", "team_id", team_ids)
        _delete_ids(connection, "students", "student_id", student_ids)
        _delete_ids(connection, "teams", "team_id", team_ids)
        _delete_ids(connection, "guides", "guide_id", guide_ids)

    deleted_counts = {
        table: len(records) for table, records in confirmed.items()
    }
    print(
        "\nCleanup complete: "
        + ", ".join(
            f"{table}={count}" for table, count in deleted_counts.items()
        )
        + " deleted."
    )


if __name__ == "__main__":
    main()
