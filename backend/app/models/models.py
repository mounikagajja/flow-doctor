"""
SQLAlchemy models for FlowDoctor's core tables.

Schema is designed around the real fields GitHub's Actions API returns
(seen in Phase 1 ingestion), not a guessed/generic shape.
"""

from sqlalchemy import (
    BigInteger,
    Column,
    DateTime,
    ForeignKey,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    pass


class WorkflowRun(Base):
    __tablename__ = "workflow_runs"

    # GitHub's own run ID is used directly as the primary key rather than
    # a separate auto-increment ID, since it's already globally unique
    # and lets us upsert on re-ingestion without duplicate rows.
    id = Column(BigInteger, primary_key=True)

    owner = Column(String, nullable=False)
    repo = Column(String, nullable=False)
    workflow_name = Column(String, nullable=True)
    run_number = Column(BigInteger, nullable=True)
    event = Column(String, nullable=True)
    status = Column(String, nullable=True)
    conclusion = Column(String, nullable=True)
    head_branch = Column(String, nullable=True)
    head_sha = Column(String, nullable=True)
    html_url = Column(String, nullable=True)

    created_at = Column(DateTime(timezone=True), nullable=True)
    updated_at = Column(DateTime(timezone=True), nullable=True)
    run_started_at = Column(DateTime(timezone=True), nullable=True)

    jobs = relationship("Job", back_populates="run", cascade="all, delete-orphan")


class Job(Base):
    __tablename__ = "jobs"

    id = Column(BigInteger, primary_key=True)
    run_id = Column(BigInteger, ForeignKey("workflow_runs.id"), nullable=False)

    name = Column(String, nullable=True)
    status = Column(String, nullable=True)
    conclusion = Column(String, nullable=True)
    html_url = Column(String, nullable=True)

    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    run = relationship("WorkflowRun", back_populates="jobs")
    failure_log = relationship(
        "FailureLog", back_populates="job", uselist=False, cascade="all, delete-orphan"
    )


class FailureLog(Base):
    __tablename__ = "failure_logs"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    job_id = Column(BigInteger, ForeignKey("jobs.id"), nullable=False, unique=True)

    log_text = Column(Text, nullable=False)
    ingested_at = Column(DateTime(timezone=True), nullable=True)

    job = relationship("Job", back_populates="failure_log")