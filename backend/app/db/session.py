"""
Database engine and session setup.

Reads connection details from environment variables so the same code
works locally (docker-compose Postgres) and later in Kubernetes.
"""

import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

load_dotenv()

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://flowdoctor:flowdoctor_dev_password@localhost:5432/flowdoctor",
)

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    """FastAPI-style dependency for getting a DB session, used from Phase 3 onward."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()