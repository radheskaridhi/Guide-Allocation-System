"""REST API for the guide allocation system."""

from typing import Annotated, Optional

from fastapi import FastAPI, HTTPException, Path, Response
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    conint,
    field_validator,
)

import database


PositiveInt = conint(strict=True, gt=0)
RequiredText = Annotated[
    str, StringConstraints(strict=True, strip_whitespace=True, min_length=2)
]

app = FastAPI(title="Guide Allocation System API")


class CleanTextInput(BaseModel):
    @field_validator("*", mode="before")
    @classmethod
    def strip_and_reject_placeholder(cls, value):
        if isinstance(value, str):
            value = value.strip()
            if value.casefold() == "string":
                raise ValueError('The placeholder value "string" is not allowed.')
        return value


class GuideInput(CleanTextInput):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "guide_name": "Dr. Priya",
                    "department": "Computer Science",
                    "area_of_expertise": "Machine Learning",
                    "max_teams": 4,
                }
            ]
        }
    )

    guide_name: RequiredText
    department: RequiredText
    area_of_expertise: RequiredText
    max_teams: PositiveInt


class TeamInput(CleanTextInput):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "team_name": "Team Alpha",
                    "project_title": "Campus Resource Planner",
                    "domain": "Web Development",
                    "member_count": 4,
                }
            ]
        }
    )

    team_name: RequiredText
    project_title: RequiredText
    domain: RequiredText
    member_count: PositiveInt


class AllocationInput(BaseModel):
    guide_id: PositiveInt
    team_id: PositiveInt


class ReassignmentInput(BaseModel):
    team_id: PositiveInt
    new_guide_id: PositiveInt


class StudentInput(CleanTextInput):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "usn": "1XX23CS001",
                    "student_name": "Aarav Sharma",
                }
            ]
        }
    )

    usn: RequiredText
    student_name: RequiredText


class StudentTeamInput(BaseModel):
    team_id: Optional[PositiveInt] = Field(...)


class AllocationRemovalInput(BaseModel):
    team_id: PositiveInt


@app.on_event("startup")
def initialize_database():
    database.init_db()


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request, error):
    errors = error.errors()
    message = "Invalid request data."
    if errors:
        message = errors[0]["msg"]
        prefix = "Value error, "
        if message.startswith(prefix):
            message = message[len(prefix):]
    return JSONResponse(
        status_code=422,
        content={
            "message": message,
            "errors": jsonable_encoder(errors),
        },
    )


@app.exception_handler(HTTPException)
async def http_error_handler(request, error):
    return JSONResponse(
        status_code=error.status_code,
        content={"message": error.detail},
        headers=error.headers,
    )


def _raise_database_error(error, not_found=()):
    message = str(error)
    if any(fragment in message for fragment in not_found):
        raise HTTPException(status_code=404, detail=message) from error
    if (
        "maximum active team limit" in message
        or "already has an active guide" in message
        or "guide has active teams" in message
        or "student capacity" in message
        or "member count cannot be below" in message.lower()
        or "student with this usn already exists" in message.lower()
    ):
        raise HTTPException(status_code=409, detail=message) from error
    raise HTTPException(status_code=422, detail=message) from error


def _get_guide(guide_id):
    guide = next(
        (item for item in database.get_guides() if item["guide_id"] == guide_id),
        None,
    )
    if guide is None:
        raise HTTPException(status_code=404, detail="Guide not found.")
    return guide


def _get_team(team_id):
    team = next(
        (item for item in database.get_teams() if item["team_id"] == team_id),
        None,
    )
    if team is None:
        raise HTTPException(status_code=404, detail="Team not found.")
    return team


def _get_student(student_id):
    student = next(
        (
            item
            for item in database.get_students()
            if item["student_id"] == student_id
        ),
        None,
    )
    if student is None:
        raise HTTPException(status_code=404, detail="Student not found.")
    return student


@app.post("/guides", status_code=201)
def create_guide(guide: GuideInput):
    try:
        guide_id = database.add_guide(**guide.dict())
        return _get_guide(guide_id)
    except ValueError as error:
        _raise_database_error(error)


@app.get("/guides")
def list_guides():
    return database.get_guides()


@app.get("/guides/{guide_id}")
def get_guide(guide_id: int = Path(gt=0)):
    return _get_guide(guide_id)


@app.put("/guides/{guide_id}")
def edit_guide(guide: GuideInput, guide_id: int = Path(gt=0)):
    _get_guide(guide_id)
    try:
        database.update_guide(guide_id, **guide.dict())
        return _get_guide(guide_id)
    except ValueError as error:
        _raise_database_error(error)


@app.delete("/guides/{guide_id}", status_code=204)
def remove_guide(guide_id: int = Path(gt=0)):
    _get_guide(guide_id)
    try:
        database.delete_guide(guide_id)
    except ValueError as error:
        _raise_database_error(error)
    return Response(status_code=204)


@app.post("/teams", status_code=201)
def create_team(team: TeamInput):
    try:
        team_id = database.add_team(**team.dict())
        return _get_team(team_id)
    except ValueError as error:
        _raise_database_error(error)


@app.get("/teams")
def list_teams():
    return database.get_teams()


@app.get("/teams/unallocated")
def list_unallocated_teams():
    return database.get_unallocated_teams()


@app.get("/teams/{team_id}/students")
def list_team_students(team_id: int = Path(gt=0)):
    _get_team(team_id)
    return database.get_students_for_team(team_id)


@app.get("/teams/{team_id}")
def get_team(team_id: int = Path(gt=0)):
    return _get_team(team_id)


@app.put("/teams/{team_id}")
def edit_team(team: TeamInput, team_id: int = Path(gt=0)):
    _get_team(team_id)
    try:
        database.update_team(team_id, **team.dict())
        return _get_team(team_id)
    except ValueError as error:
        _raise_database_error(error)


@app.delete("/teams/{team_id}", status_code=204)
def remove_team(team_id: int = Path(gt=0)):
    _get_team(team_id)
    try:
        database.delete_team(team_id)
    except ValueError as error:
        _raise_database_error(error)
    return Response(status_code=204)


@app.post("/allocations", status_code=201)
def create_allocation(allocation: AllocationInput):
    try:
        database.allocate_team(allocation.guide_id, allocation.team_id)
        return {"message": "Allocation created."}
    except ValueError as error:
        _raise_database_error(
            error,
            not_found=("guide does not exist", "team does not exist"),
        )


@app.put("/allocations/reassign")
def reassign_allocation(reassignment: ReassignmentInput):
    try:
        database.reassign_team(
            reassignment.team_id, reassignment.new_guide_id
        )
        return {"message": "Allocation reassigned."}
    except ValueError as error:
        _raise_database_error(
            error,
            not_found=("guide does not exist", "team does not exist"),
        )


@app.put("/allocations/remove")
def remove_allocation(removal: AllocationRemovalInput):
    try:
        database.remove_team_allocation(removal.team_id)
        return {"message": "Allocation removed."}
    except ValueError as error:
        _raise_database_error(
            error,
            not_found=("team does not exist",),
        )


@app.get("/allocations")
def list_allocations():
    return database.get_all_allocations()


@app.get("/workload")
def get_workload():
    return database.get_guide_workload()


@app.post("/students", status_code=201)
def create_student(student: StudentInput):
    try:
        student_id = database.add_student(**student.dict())
        return _get_student(student_id)
    except ValueError as error:
        _raise_database_error(error)


@app.get("/students")
def list_students():
    return database.get_students()


@app.get("/students/{student_id}")
def get_student(student_id: int = Path(gt=0)):
    return _get_student(student_id)


@app.put("/students/{student_id}")
def edit_student(student: StudentInput, student_id: int = Path(gt=0)):
    _get_student(student_id)
    try:
        database.update_student(student_id, **student.dict())
        return _get_student(student_id)
    except ValueError as error:
        _raise_database_error(error)


@app.delete("/students/{student_id}", status_code=204)
def remove_student(student_id: int = Path(gt=0)):
    _get_student(student_id)
    try:
        database.delete_student(student_id)
    except ValueError as error:
        _raise_database_error(error)
    return Response(status_code=204)


@app.put("/students/{student_id}/team")
def set_student_team(
    assignment: StudentTeamInput,
    student_id: int = Path(gt=0),
):
    try:
        if assignment.team_id is None:
            database.remove_student_from_team(student_id)
        else:
            database.assign_student_to_team(student_id, assignment.team_id)
        return _get_student(student_id)
    except ValueError as error:
        _raise_database_error(
            error,
            not_found=("student does not exist", "team does not exist"),
        )


@app.post("/reset")
def reset_data():
    database.reset_all_data()
    return {"message": "All data has been reset."}
