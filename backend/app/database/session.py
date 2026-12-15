
import psycopg
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import settings


def _make_connection():
    """Create a raw psycopg connection using keyword args.

    This avoids URL-parsing issues with passwords that contain
    special characters such as '@'.
    """
    return psycopg.connect(**settings.DATABASE_CONNECT_ARGS)


engine = create_engine(
    "postgresql+psycopg://",
    creator=_make_connection,
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=20,
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
