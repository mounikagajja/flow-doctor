"""
Phase 1: GitHub Actions data ingestion.

Pulls workflow run history for a configured repo, identifies failed runs,
and fetches the raw logs for the failed jobs within those runs. Saves
everything as JSON/text files locally so the data can be inspected before
Phase 2 (database schema) is designed around it.

Run from the `backend/` directory:
    python -m app.services.github_ingest
"""

import json
import os
from datetime import datetime, timezone
from pathlib import Path

import httpx
from dotenv import load_dotenv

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


def ingest(owner: str, repo: str) -> dict:
    """
    Full ingestion pass:
    1. Pull all workflow runs.
    2. Save the run list as-is (this becomes the input for Phase 2's DB schema).
    3. For every run that failed, pull its jobs.
    4. For every job that failed, pull its raw log and save it to disk.

    Returns a small summary dict so the caller can see what happened
    without re-reading files from disk.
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
    print(f"  Saved run list to {runs_file}")

    failed_runs = [r for r in runs if r.get("conclusion") == "failure"]
    print(f"  {len(failed_runs)} runs had conclusion == 'failure'.")

    failed_jobs_logged = 0

    for run in failed_runs:
        run_id = run["id"]
        print(f"  Fetching jobs for failed run {run_id}...")
        jobs = fetch_jobs_for_run(owner, repo, run_id)

        failed_jobs = [j for j in jobs if j.get("conclusion") == "failure"]

        for job in failed_jobs:
            job_id = job["id"]
            job_name = job.get("name", "unknown_job")
            print(f"    Fetching logs for failed job: {job_name} ({job_id})")

            try:
                log_text = fetch_job_logs(owner, repo, job_id)
            except httpx.HTTPStatusError as e:
                print(f"    Could not fetch logs for job {job_id}: {e}")
                continue

            safe_name = "".join(c if c.isalnum() else "_" for c in job_name)
            log_file = LOGS_DIR / f"run{run_id}_job{job_id}_{safe_name}.log"
            with open(log_file, "w", encoding="utf-8") as f:
                f.write(log_text)

            failed_jobs_logged += 1

    summary = {
        "owner": owner,
        "repo": repo,
        "total_runs": len(runs),
        "failed_runs": len(failed_runs),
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