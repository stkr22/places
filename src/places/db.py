"""Async SQLModel engine and session management.

The engine is created lazily so importing the app (e.g. for OpenAPI generation
or tests) does not require a reachable database.

The app runs on SQLite (aiosqlite). On every connection we enable WAL so
reads and a write can overlap, set a busy timeout to
absorb the single-writer lock under brief contention, and turn on foreign-key
enforcement (off by default in SQLite) so ON DELETE cascades fire.
"""

from collections.abc import AsyncGenerator

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine
from sqlmodel.ext.asyncio.session import AsyncSession

from places.config import get_settings

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def _apply_sqlite_pragmas(engine: AsyncEngine) -> None:
    """Set per-connection SQLite pragmas via a sync-engine connect listener."""

    @event.listens_for(engine.sync_engine, "connect")
    def _set_pragmas(dbapi_connection, _record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        # Longer than a large import takes, so that others wait for it instead of failing.
        cursor.execute("PRAGMA busy_timeout=15000")
        cursor.close()


def get_engine() -> AsyncEngine:
    """Return the process-wide async engine, creating it on first use."""
    global _engine  # noqa: PLW0603 - intentional lazy singleton
    if _engine is None:
        _engine = create_async_engine(get_settings().DATABASE_URL)
        if _engine.dialect.name == "sqlite":
            _apply_sqlite_pragmas(_engine)
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Return the session factory bound to the lazy engine."""
    global _session_factory  # noqa: PLW0603 - intentional lazy singleton
    if _session_factory is None:
        _session_factory = async_sessionmaker(get_engine(), class_=AsyncSession, expire_on_commit=False)
    return _session_factory


async def get_db() -> AsyncGenerator[AsyncSession]:
    """FastAPI dependency yielding a request-scoped database session."""
    async with get_session_factory()() as session:
        yield session


async def in_transaction(session: AsyncSession) -> bool:
    """Tell whether SQLite itself has a transaction open.

    SQLAlchemy's own answer doesn't help: the driver only begins one before the first change, so by default the
    SELECTs before it neither see a common state nor keep others from changing what they read.
    """
    connection = await (await session.connection()).get_raw_connection()
    driver = connection.driver_connection
    return driver is not None and driver.in_transaction


async def begin_read(session: AsyncSession) -> bool:
    """Make the following SELECTs see one state. Returns False if a transaction is open already."""
    if await in_transaction(session):
        return False
    await session.exec(text("BEGIN"))  # ty: ignore[no-matching-overload]
    return True


async def begin_write(session: AsyncSession) -> None:
    """Keep other writers out until the commit.

    Call it before reading what a change depends on. Otherwise two requests at the same time both start from the old
    state, and the second one undoes the first.
    """
    if not await in_transaction(session):
        await session.exec(text("BEGIN IMMEDIATE"))  # ty: ignore[no-matching-overload]


async def dispose_engine() -> None:
    """Dispose the engine on shutdown and reset the lazy singletons (used by tests)."""
    global _engine, _session_factory  # noqa: PLW0603 - intentional lazy singleton
    if _engine is not None:
        await _engine.dispose()
    _engine = None
    _session_factory = None
