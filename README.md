# Mini-Project Guide Allocation System

A beginner-friendly web app for registering project teams, managing guides, and
tracking active guide allocations. It uses Python, Streamlit, and Python's
built-in `sqlite3` module.

## Setup

Run these commands from the project folder in PowerShell. The `venv` folder
already exists:

```powershell
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
streamlit run app.py
```

The app creates `guide_allocation.db` in the project folder automatically the
first time it starts. The database is intentionally not ignored by Git.

## Features

- Add guides, their department and expertise, and their maximum active team
  limit.
- Register teams with a project title, domain, and member count.
- Allocate a guide to an unallocated team.
- Enforce guide limits using only allocations with `Active` status.
- Reassign an active team: the previous allocation is retained as `Reassigned`
  and a new `Active` allocation is created.
- View guide workload, available capacity, active allocations, and teams that
  do not have an active guide.
- Edit or delete guides and teams. A guide's maximum cannot be lower than its
  current number of active teams.
- Guides with active teams cannot be deleted; reassign or remove those
  allocations first. Deleting a guide with no active teams removes its past
  allocation records. Deleting a team removes that team and all its allocation
  records.
- Remove a team's active allocation to mark it `Removed` and make the team
  unallocated.
- Reset all guides, teams, and allocations after confirmation.
- Download CSV reports for guide workload, registered project teams, and
  allocation history. Allocation history exports include guide and team names,
  project titles, allocation dates, and allocation statuses.
- Validate required text and positive whole-number fields. Database writes use
  parameterized SQL queries.

## How AI tools were used

An AI coding assistant helped draft the project structure, implementation, and
documentation. The code is kept small and uses standard Python and SQLite
features so it can be reviewed and modified by a beginner. Review the code and
test it with your own project data before relying on it.
