"""Tests run on SQLite by default; set TEST_DATABASE_URL to run them on Postgres.

The target database's tables are dropped and recreated, so never point
TEST_DATABASE_URL at a database that holds anything you want to keep.
"""

import os
import tempfile

os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or (
    "sqlite:///" + os.path.join(tempfile.mkdtemp(), "test.db").replace("\\", "/")
)

import pytest
from fastapi.testclient import TestClient

from app import limits, models  # noqa: F401
from app.database import Base, get_engine
from app.main import app
from app.services import processing


@pytest.fixture
def client(monkeypatch):
    Base.metadata.drop_all(get_engine())
    Base.metadata.create_all(get_engine())
    limits.reset()
    monkeypatch.setattr(processing, "enqueue", processing.process_document)  # run inline
    with TestClient(app) as test_client:
        yield test_client


def session(letter: str = "a") -> dict[str, str]:
    return {"X-Session-Token": letter * 40}
