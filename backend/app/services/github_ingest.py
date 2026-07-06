"""
Phase 1 (extended): GitHub Actions data ingestion + DB load.

Pulls workflow run history for a configured repo, fetches jobs for every
run, and pulls raw failure logs for any failed jobs. Writes everything
into Postgres (workflow_runs, jobs, failure_logs) via SQLAlchemy, and
also keeps the original JSON/log file output as a raw audit trail.

Run from the `backend/` directory:
    python -m app.services.github_ingest
"""

import json
import os
from datetime import datetime, timezone
from pathlib import Path

import httpx
from dotenv import load_dotenv

from app.db.session import SessionLocal
from app.models.models import FailureLog, Job, WorkflowRun

load_dotenv()

GITHUB_API_BASE = "https://api.github.com"
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
GITHUB_OWNER = os.getenv("GITHUB_OWNER")
GITHUB_REPO = os.getenv("GITHUB_REPO")

# Where raw ingested data lands. Not committed to git (see .gitignore).
DATA_DIR = Path(__file__).resolve().parents[2] / "data"
RUNS_DIR = DATA_DIR / "runs"
LOGS_DIR = DATA_DIR / "logs"


def _headers() -> dict:
    if not GITHUB_TOKEN:
        raise RuntimeError(
            "GITHUB_TOKEN is not set. Copy .env.example to .env and fill in a real token."
        )
    return {
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def _parse_dt(value: str | None) -> datetime | None:
    """GitHub returns ISO 8601 timestamps like '2026-04-21T23:12:05Z'."""
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def fetch_workflow_runs(owner: str, repo: str, per_page: int = 100) -> list[dict]:
    """
    Fetch workflow run history for a repo. GitHub returns newest first.
    per_page max is 100; for a portfolio-scale repo this single page is
    typically enough. Pagination can be added later if the repo has more
    history than one page covers.
    """
    url = f"{GITHUB_API_BASE}/repos/{owner}/{repo}/actions/runs"
    params = {"per_page": per_page}

    with httpx.Client(headers=_headers(), timeout=30.0) as client:
        response = client.get(url, params=params)
        response.raise_for_status()
        data = response.json()

    return data.get("workflow_runs", [])


def fetch_jobs_for_run(owner: str, repo: str, run_id: int) -> list[dict]:
    """Fetch the individual jobs that make up a single workflow run."""
    url = f"{GITHUB_API_BASE}/repos/{owner}/{repo}/actions/runs/{run_id}/jobs"

    with httpx.Client(headers=_headers(), timeout=30.0) as client:
        response = client.get(url)
        response.raise_for_status()
        data = response.json()

    return data.get("jobs", [])


def fetch_job_logs(owner: str, repo: str, job_id: int) -> str:
    """
    Fetch raw log text for a single job. GitHub responds with a redirect
    to a temporary download URL; httpx follows it automatically when
    follow_redirects=True.
    """
    url = f"{GITHUB_API_BASE}/repos/{owner}/{repo}/actions/jobs/{job_id}/logs"

    with httpx.Client(headers=_headers(), timeout=30.0, follow_redirects=True) as client:
        response = client.get(url)
        response.raise_for_status()
        return response.text


def _upsert_workflow_run(session, owner: str, repo: str, run: dict) -> None:
    """Insert or update a workflow_runs row. Merge makes re-ingestion idempotent."""
    row = WorkflowRun(
        id=run["id"],
        owner=owner,
        repo=repo,
        workflow_name=run.get("name"),
        run_number=run.get("run_number"),
        event=run.get("event"),
        status=run.get("status"),
        conclusion=run.get("conclusion"),
        head_branch=run.get("head_branch"),
        head_sha=run.get("head_sha"),
        html_url=run.get("html_url"),
        created_at=_parse_dt(run.get("created_at")),
        updated_at=_parse_dt(run.get("updated_at")),
        run_started_at=_parse_dt(run.get("run_started_at")),
    )
    session.merge(row)


def _upsert_job(session, run_id: int, job: dict) -> None:
    row = Job(
        id=job["id"],
        run_id=run_id,
        name=job.get("name"),
        status=job.get("status"),
        conclusion=job.get("conclusion"),
        html_url=job.get("html_url"),
        started_at=_parse_dt(job.get("started_at")),
        completed_at=_parse_dt(job.get("completed_at")),
    )
    session.merge(row)


def _upsert_failure_log(session, job_id: int, log_text: str) -> None:
    row = FailureLog(
        job_id=job_id,
        log_text=log_text,
        ingested_at=datetime.now(timezone.utc),
    )
    # There's a unique constraint on job_id, so check for an existing row
    # first rather than relying on merge (FailureLog's PK is its own id,
    # not job_id, so merge alone would create a duplicate row per re-run).
    existing = session.query(FailureLog).filter_by(job_id=job_id).first()
    if existing:
        existing.log_text = log_text
        existing.ingested_at = row.ingested_at
    else:
        session.add(row)


def ingest(owner: str, repo: str) -> dict:
    """
    Full ingestion pass:
    1. Pull all workflow runs; write each to workflow_runs (JSON file too).
    2. For every run, pull its jobs; write each to jobs.
    3. For every job that failed, pull its raw log; write to failure_logs
       (and to a local .log file).
    """
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    LOGS_DIR.mkdir(parents=True, exist_ok=True)

    print(f"Fetching workflow runs for {owner}/{repo}...")
    runs = fetch_workflow_runs(owner, repo)
    print(f"  Found {len(runs)} total runs.")

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    runs_file = RUNS_DIR / f"runs_{timestamp}.json"
    with open(runs_file, "w", encoding="utf-8") as f:
        json.dump(runs, f, indent=2)
    print(f"  Saved raw run list to {runs_file}")

    failed_runs_count = 0
    total_jobs_count = 0
    failed_jobs_logged = 0

    session = SessionLocal()
    try:
        for run in runs:
            run_id = run["id"]
            _upsert_workflow_run(session, owner, repo, run)

            if run.get("conclusion") == "failure":
                failed_runs_count += 1

            print(f"  Fetching jobs for run {run_id}...")
            jobs = fetch_jobs_for_run(owner, repo, run_id)
            total_jobs_count += len(jobs)

            for job in jobs:
                job_id = job["id"]
                _upsert_job(session, run_id, job)

                if job.get("conclusion") == "failure":
                    job_name = job.get("name", "unknown_job")
                    print(f"    Fetching logs for failed job: {job_name} ({job_id})")

                    try:
                        log_text = fetch_job_logs(owner, repo, job_id)
                    except httpx.HTTPStatusError as e:
                        print(f"    Could not fetch logs for job {job_id}: {e}")
                        continue

                    _upsert_failure_log(session, job_id, log_text)

                    safe_name = "".join(c if c.isalnum() else "_" for c in job_name)
                    log_file = LOGS_DIR / f"run{run_id}_job{job_id}_{safe_name}.log"
                    with open(log_file, "w", encoding="utf-8") as f:
                        f.write(log_text)

                    failed_jobs_logged += 1

        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

    summary = {
        "owner": owner,
        "repo": repo,
        "total_runs": len(runs),
        "failed_runs": failed_runs_count,
        "total_jobs": total_jobs_count,
        "failed_jobs_with_logs_saved": failed_jobs_logged,
        "runs_file": str(runs_file),
        "logs_dir": str(LOGS_DIR),
    }

    print("\nIngestion summary:")
    print(json.dumps(summary, indent=2))

    return summary


if __name__ == "__main__":
    if not GITHUB_OWNER or not GITHUB_REPO:
        raise RuntimeError(
            "GITHUB_OWNER and GITHUB_REPO must be set in .env"
        )
    ingest(GITHUB_OWNER, GITHUB_REPO)