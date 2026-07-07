"""
API routes for serving ingested workflow run data.
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.models import FailureLog, Job, WorkflowRun
from app.api.schemas import FailureLogOut, RunDetailOut, WorkflowRunOut

router = APIRouter()


@router.get(
    "/runs",
    response_model=list[WorkflowRunOut],
    tags=["Runs"],
    summary="List all workflow runs",
    description="Returns all ingested GitHub Actions workflow runs, newest first.",
)
def list_runs(db: Session = Depends(get_db)):
    runs = db.query(WorkflowRun).order_by(WorkflowRun.created_at.desc()).all()
    return runs


@router.get(
    "/runs/{run_id}",
    response_model=RunDetailOut,
    tags=["Runs"],
    summary="Get a single run, with its jobs",
    description="Returns one workflow run's details, including every job that ran as part of it.",
)
def get_run(run_id: int, db: Session = Depends(get_db)):
    run = db.query(WorkflowRun).filter(WorkflowRun.id == run_id).first()
    if run is None:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    return run


@router.get(
    "/jobs/{job_id}/log",
    response_model=FailureLogOut,
    tags=["Jobs"],
    summary="Get a job's failure log",
    description="Returns the raw log text for a job. 404 if the job didn't fail or has no log stored.",
)
def get_job_log(job_id: int, db: Session = Depends(get_db)):
    job = db.query(Job).filter(Job.id == job_id).first()
    if job is None:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")

    log = db.query(FailureLog).filter(FailureLog.job_id == job_id).first()
    if log is None:
        raise HTTPException(
            status_code=404,
            detail=f"No failure log stored for job {job_id} (it may not have failed)",
        )
    return log