import os
from collections.abc import Generator
from typing import TypeVar
from uuid import UUID

from dotenv import load_dotenv
from sqlmodel import Session, SQLModel, create_engine, select
from sqlmodel.sql.expression import SelectOfScalar

load_dotenv()

T = TypeVar("T", bound=SQLModel)


def normalize_database_url(raw_url: str) -> str:
    """Ensure SQLAlchemy uses the psycopg v3 driver for PostgreSQL URLs."""
    if raw_url.startswith("postgres://"):
        return raw_url.replace("postgres://", "postgresql+psycopg://", 1)
    if raw_url.startswith("postgresql://") and "+psycopg" not in raw_url:
        return raw_url.replace("postgresql://", "postgresql+psycopg://", 1)
    return raw_url


def get_database_url() -> str:
    raw = os.getenv("DATABASE_URL", "")
    if not raw:
        raise RuntimeError("DATABASE_URL environment variable is not set.")
    return normalize_database_url(raw)


_engine = None


def get_engine():
    global _engine
    if _engine is None:
        _engine = create_engine(
            get_database_url(),
            pool_pre_ping=True,
        )
    return _engine


def get_session() -> Generator[Session, None, None]:
    with Session(get_engine()) as session:
        yield session


def scoped_select(model: type[T], workspace_id: UUID) -> SelectOfScalar[T]:
    """Return a select statement strictly filtered by workspace_id."""
    return select(model).where(getattr(model, "workspace_id") == workspace_id)


def get_scoped_by_id(
    session: Session,
    model: type[T],
    record_id: UUID,
    workspace_id: UUID,
) -> T | None:
    """Fetch a single tenant record by id and workspace_id."""
    stmt = scoped_select(model, workspace_id).where(
        getattr(model, "id") == record_id
    )
    return session.exec(stmt).first()


def list_scoped(
    session: Session,
    model: type[T],
    workspace_id: UUID,
) -> list[T]:
    """Return all records of a tenant model belonging to workspace_id."""
    return list(session.exec(scoped_select(model, workspace_id)).all())
