import logging
from contextlib import contextmanager

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import QueuePool

from app.core.config import app_config
from app.storage.models import Base

logger = logging.getLogger(__name__)

# Replace with your actual configuration
DATABASE_URL = f"postgresql+psycopg://{app_config.postgres_db_user}:{app_config.postgres_db_password}@{app_config.postgres_db_host}:{app_config.postgres_db_port}/{app_config.postgres_db_name}?client_encoding=utf8"

engine = create_engine(
    DATABASE_URL,
    poolclass=QueuePool,
    max_overflow=app_config.postgres_max_overflow,  # Maximum number of connections to allow in connection pool
    pool_size=app_config.postgres_pool_size,  # Number of connections to keep open within the connection pool
    pool_timeout=app_config.postgres_pool_timeout,  # Specifies the number of seconds to wait before giving a connection pool timeout error
    pool_recycle=app_config.postgres_pool_recycle,  # Number of seconds a connection can persist before being recycled. Helps in handling DBAPI connections that are inactive on the server side.
)

SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)


@contextmanager
def db_session():
    """Short-lived DB session for ad-hoc scripts and background helpers.

    Unlike `get_session()` this is a context manager (not a FastAPI-Depends
    generator). Rolls back on exception and always closes the session.
    """
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def get_session():  # noqa: ANN201
    """
    Primary database session dependency with proper cleanup.

    This function ensures:
    - Sessions are always closed via finally block
    - Transactions are rolled back on exceptions
    - Connection pool resources are properly managed
    """
    db = SessionLocal()
    try:
        yield db
    except Exception as e:
        # Rollback on any exception to prevent hanging transactions
        logger.warning("Database session exception, rolling back: %s", e)
        db.rollback()
        raise
    finally:
        # Always close the connection
        db.close()


def get_session_with_timeout(timeout_seconds: int = 600):  # noqa: ANN201
    """
    Database session dependency with timeout protection.

    Args:
        timeout_seconds: Maximum time to wait for database operations

    This prevents hanging connections by setting a statement timeout.
    """
    # Validate timeout_seconds to prevent SQL injection
    if not isinstance(timeout_seconds, int) or timeout_seconds <= 0 or timeout_seconds > 3600:
        timeout_seconds = 600  # Default fallback

    db = SessionLocal()
    try:
        # Set statement timeout to prevent hanging connections
        # Note: PostgreSQL SET commands require literal values, not parameters
        db.execute(text(f"SET statement_timeout = '{timeout_seconds}s'"))
        yield db
    except Exception:
        # Rollback on any exception to prevent hanging transactions
        logger.exception("Database session with timeout exception, rolling back")
        db.rollback()
        raise
    finally:
        # Always close the connection
        db.close()


def initialize_database_tables() -> bool:
    """Initialize database tables if they don't exist"""
    try:
        # Use create_all with checkfirst=True to avoid permission issues with existing tables
        # This checks if tables exist before trying to create them
        try:
            Base.metadata.create_all(bind=engine, checkfirst=True)
            logger.info("Application database tables initialized successfully")
        except SQLAlchemyError as table_error:
            # Log the specific error but continue - tables might already exist
            logger.warning("Table creation encountered issue (tables may already exist): %s", table_error)

            # Try to verify tables exist by checking one critical table
            try:
                with engine.connect() as conn:
                    result = conn.execute(text("SELECT 1 FROM information_schema.tables WHERE table_name = 'conversation_messages' LIMIT 1"))
                    if result.fetchone():
                        logger.info("Critical tables verified as existing - skipping creation")
                    else:
                        logger.error("Tables don't exist and creation failed - this needs manual intervention")
                        return False
            except SQLAlchemyError as verify_error:
                logger.exception("Could not verify table existence: %s", verify_error)
                return False
        else:
            # LangGraph AsyncPostgresSaver will create checkpointer tables automatically on first use
            logger.info("LangGraph AsyncPostgresSaver configured - tables will be created automatically")
            return True

    except SQLAlchemyError:
        logger.exception("Failed to initialize database tables")
        return False
