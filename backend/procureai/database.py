import json
from functools import cache
from pathlib import Path

from alembic.script import ScriptDirectory
from sqlalchemy import URL, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import Settings


class Base(DeclarativeBase):
    """Shared metadata for future mapped records."""


def database_url(settings: Settings) -> URL:
    if not settings.postgres_password:
        raise RuntimeError("POSTGRES_PASSWORD is required for database access")
    return URL.create(
        "postgresql+psycopg",
        username=settings.postgres_user,
        password=settings.postgres_password.get_secret_value(),
        host=settings.postgres_host,
        port=settings.postgres_port,
        database=settings.postgres_db,
    )


@cache
def required_revisions():
    # Resolve from the packaged migration tree so new revisions cannot silently
    # leave a hard-coded readiness version behind.
    return frozenset(
        ScriptDirectory(
            str(Path(__file__).resolve().parents[1] / "migrations")
        ).get_heads()
    )


class Database:
    def __init__(self, settings: Settings):
        self.engine = create_engine(
            database_url(settings),
            json_serializer=lambda data: json.dumps(
                data, ensure_ascii=False, allow_nan=False
            ),
            pool_pre_ping=True,
            pool_timeout=3,
            pool_size=settings.postgres_pool_size,
            max_overflow=2,
            connect_args={
                "sslmode": settings.postgres_sslmode,
                "connect_timeout": 3,
                "options": "-c statement_timeout=5000",
            },
            hide_parameters=True,
        )
        self.sessions = sessionmaker(
            bind=self.engine, expire_on_commit=False, info={"settings": settings}
        )

    def ready(self) -> bool:
        try:
            with self.sessions.begin() as session:
                applied = set(
                    session.scalars(text("SELECT version_num FROM alembic_version"))
                )
                return bool(applied) and applied == required_revisions()
        except (SQLAlchemyError, OSError):
            return False
