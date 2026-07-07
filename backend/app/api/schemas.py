"""
Pydantic schemas for API responses. Kept separate from the SQLAlchemy
models in app/models/models.py since the API's shape and the DB's shape
are allowed to diverge over time.
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    run_id: int
    name: str | None
    status: str | None
    conclusion: str | None
    html_url: str | None
    started_at: datetime | None
    completed_at: datetime | None


class WorkflowRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    owner: str
    repo: str
    workflow_name: str | None
    run_number: int | None
    event: str | None
    status: str | None
    conclusion: str | None
    head_branch: str | None
    head_sha: str | None
    html_url: str | None
    created_at: datetime | None
    updated_at: datetime | None
    run_started_at: datetime | None


class RunDetailOut(WorkflowRunOut):
    jobs: list[JobOut] = []


class FailureLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    job_id: int
    log_text: str
    ingested_at: datetime | None