"""Tests run against a separate Postgres database (<main db>_test).

The schema is rebuilt from the Alembic migrations once per session, so the
tests also prove the migrations work.
"""

from collections.abc import Iterator
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.collectors.base import RawRecord, ReviewSource, SourceStatus
from app.config import get_settings
from app.db import get_db, run_migrations
from app.main import app
from app.models import Property
from app.services.ingestion import ingest


def _test_url() -> str:
    settings = get_settings()
    if settings.test_database_url:
        return settings.test_database_url
    url = make_url(settings.database_url)
    return url.set(database=f"{url.database}_test").render_as_string(hide_password=False)


@pytest.fixture(scope="session")
def engine():
    url = make_url(_test_url())
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        if not conn.scalar(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": url.database}):
            conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    admin.dispose()

    eng = create_engine(url)
    with eng.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    with eng.begin() as conn:
        run_migrations(conn)
    yield eng
    eng.dispose()


@pytest.fixture
def db(engine) -> Iterator[Session]:
    with engine.begin() as conn:
        conn.execute(text(
            "TRUNCATE review_topics, review_analyses, reviews, collection_runs RESTART IDENTITY CASCADE"
        ))
    session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)()
    yield session
    session.close()


@pytest.fixture
def client(db: Session) -> Iterator[TestClient]:
    def override():
        yield db

    app.dependency_overrides[get_db] = override
    yield TestClient(app, raise_server_exceptions=False)
    app.dependency_overrides.clear()


@pytest.fixture
def props(db: Session) -> dict[str, int]:
    return {p.slug: p.id for p in db.query(Property)}


class ListSource(ReviewSource):
    """In-memory source so tests exercise the real ingestion path."""

    def __init__(self, rows: list[dict], name: str = "json"):
        self.rows = rows
        self.name = name

    def status(self) -> SourceStatus:
        return SourceStatus(self.name, enabled=True, configured=True)

    def fetch(self, since: date | None = None):
        for i, row in enumerate(self.rows, start=1):
            yield RawRecord(i, row, row)


def review(prop: str, day: str, score: float, liked: str = "", disliked: str = "", **extra) -> dict:
    return {"property": prop, "review_date": day, "score": score, "liked_text": liked,
            "disliked_text": disliked, **extra}


@pytest.fixture
def load(db: Session):
    def _load(rows: list[dict], name: str = "json", property_id: int | None = None):
        return ingest(db, ListSource(rows, name), triggered_by="cli", property_id=property_id)

    return _load
