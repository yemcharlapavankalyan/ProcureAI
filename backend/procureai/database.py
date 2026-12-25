import json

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


class Database:
    def __init__(self, settings: Settings):
        self.engine = create_engine(
            database_url(settings),
            json_serializer=lambda data: json.dumps(
                data, ensure_ascii=False, allow_nan=False
            ),
            pool_pre_ping=True,
            pool_timeout=3,
            connect_args={"connect_timeout": 3, "options": "-c statement_timeout=5000"},
            hide_parameters=True,
        )
        self.sessions = sessionmaker(bind=self.engine, expire_on_commit=False)

    def ready(self) -> bool:
        try:
            with self.sessions.begin() as session:
                return session.scalar(text("SELECT 1")) == 1
        except (SQLAlchemyError, OSError):
            return False
