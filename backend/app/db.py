from collections.abc import Iterator
from pathlib import Path

from sqlalchemy import Connection, MetaData, create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"

# Deterministic constraint names keep Alembic migrations stable.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


engine = create_engine(get_settings().database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

# Imports and re-analysis both rewrite review analyses, so they share one lock.
WRITE_LOCK_ID = 7_210_001


class OperationInProgress(Exception):
    code = "operation_in_progress"


def acquire_write_lock(db: Session) -> None:
    """Take a transaction-scoped advisory lock or raise OperationInProgress.

    The lock is released automatically on commit or rollback.
    """
    if not db.scalar(text("SELECT pg_try_advisory_xact_lock(:id)"), {"id": WRITE_LOCK_ID}):
        db.rollback()
        raise OperationInProgress("An import or analysis is already running. Try again shortly.")


def run_migrations(connection: Connection | None = None) -> None:
    """Apply Alembic migrations up to head (same as `alembic upgrade head`)."""
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(ALEMBIC_INI))
    cfg.attributes["configure_logging"] = False
    if connection is not None:
        cfg.attributes["connection"] = connection
    command.upgrade(cfg, "head")


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
