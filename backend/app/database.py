"""
Database configuration for Supabase PostgreSQL connection.
"""
from __future__ import annotations

import os
from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models import Base


@lru_cache
def get_database_url() -> str:
    """
    Get the database URL from environment variables.
    
    For Supabase, the connection string format is:
    postgresql://postgres.[project-ref]:[password]@aws-0-[region].pooler.supabase.com:6543/postgres
    
    Environment variables:
    - DATABASE_URL: Full connection string (preferred)
    - Or individual components:
      - SUPABASE_DB_HOST: Supabase database host
      - SUPABASE_DB_PORT: Database port (default: 6543 for transaction pooler, 5432 for direct)
      - SUPABASE_DB_NAME: Database name (default: postgres)
      - SUPABASE_DB_USER: Database user (default: postgres)
      - SUPABASE_DB_PASSWORD: Database password
    """
    # Check for full DATABASE_URL first
    database_url = os.getenv("DATABASE_URL")
    if database_url:
        return database_url
    
    # Build from individual components
    host = os.getenv("SUPABASE_DB_HOST")
    port = os.getenv("SUPABASE_DB_PORT", "6543")
    dbname = os.getenv("SUPABASE_DB_NAME", "postgres")
    user = os.getenv("SUPABASE_DB_USER", "postgres")
    password = os.getenv("SUPABASE_DB_PASSWORD")
    
    if not host or not password:
        raise ValueError(
            "Database configuration missing. Set DATABASE_URL or "
            "SUPABASE_DB_HOST and SUPABASE_DB_PASSWORD environment variables."
        )
    
    return f"postgresql://{user}:{password}@{host}:{port}/{dbname}"


def create_db_engine(echo: bool = False):
    """
    Create SQLAlchemy engine for Supabase PostgreSQL.
    
    Args:
        echo: If True, log all SQL statements
    """
    database_url = get_database_url()
    
    return create_engine(
        database_url,
        echo=echo,
        pool_pre_ping=True,  # Verify connections before using
        pool_size=5,
        max_overflow=10,
    )


def get_session_factory(engine=None):
    """Create a session factory."""
    if engine is None:
        engine = create_db_engine()
    return sessionmaker(autocommit=False, autoflush=False, bind=engine)


# Default engine and session factory (lazy initialization)
_engine = None
_SessionLocal = None


def get_engine():
    """Get or create the default engine."""
    global _engine
    if _engine is None:
        _engine = create_db_engine()
    return _engine


def get_session():
    """Get a database session."""
    global _SessionLocal
    if _SessionLocal is None:
        _SessionLocal = get_session_factory(get_engine())
    return _SessionLocal()


def get_db():
    """
    Dependency for FastAPI to get database sessions.
    Yields a session and ensures it's closed after use.
    """
    db = get_session()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """
    Initialize database tables.
    Note: For production, use Alembic migrations instead.
    """
    engine = get_engine()
    Base.metadata.create_all(bind=engine)
