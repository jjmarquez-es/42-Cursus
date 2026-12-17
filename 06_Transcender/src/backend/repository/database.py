"""Manage the database engine and sessions; PostgreSQL initialization scripts create the tables."""

import logging
from collections.abc import Generator
from typing import Annotated

from fastapi import Depends
from sqlalchemy import text
from sqlalchemy.engine import Engine, URL
from sqlmodel import create_engine, Session

from services.core.config import settings


logger = logging.getLogger(__name__)

engine: Engine | None = None	# Shared database engine.


def init_db() -> None:
    """Initialize and verify the database engine using the configured credentials."""

    global engine

    # Prevent duplicate initialization.
    if engine is not None:
        raise RuntimeError("Database is already initialized.")

    # Build the connection URL without manually interpolating credentials.
    database_url = URL.create(
        drivername	= "postgresql+psycopg2",
        username	= settings.DB_USER,
        password	= settings.DB_PASSWORD,
        host		= settings.DB_HOST,
        port		= settings.DB_PORT,
        database	= settings.DB_NAME )

    # Check pooled connections before use and replace stale connections when possible.
    new_engine = create_engine(database_url, echo=settings.DATABASE_ECHO, pool_pre_ping=True)

    try:
        # Establish a real connection and verify PostgreSQL availability.
        with new_engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception:
        new_engine.dispose()
        logger.exception("Could not initialize database connection.")
        raise

    # Publish the engine only after verifying the connection.
    engine = new_engine
    logger.info("Database connection established.")


# Sessions created by internal operations, such as administrator bootstrap.
def create_session() -> Session:
    """Create a database session whose lifecycle is managed by the caller."""

    if engine is None:
        raise RuntimeError("Database is not initialized. init_db() must run first.")
    return Session(engine)

def get_session() -> Generator[Session, None, None]:
    """Provide a database session and close it after dependency use."""
    with create_session() as session:
        yield session

def check_db_connection() -> bool:
    """Return whether PostgreSQL accepts a query without logging failed health probes."""

    if engine is None:
        return False
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def close_db() -> None:
    """Dispose database connections and clear the shared engine during shutdown."""

    global engine
    if engine is not None:
        engine.dispose()
        engine = None
        logger.info("Database connections closed.")


# Typed database session dependency.
DatabaseSession = Annotated[Session, Depends(get_session)]
