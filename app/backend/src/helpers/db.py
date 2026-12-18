# ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.

import asyncio
import os
from collections.abc import AsyncIterator, Callable
from contextlib import AsyncExitStack

import anyio
import anyio.to_thread
from fastapi import HTTPException, status
from fastapi.requests import HTTPConnection
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, declarative_base, sessionmaker
from sqlalchemy.pool import QueuePool

Base = declarative_base()

db_url = f"postgresql://{os.environ['APP_DB_USER']}:{os.environ['APP_DB_PASSWORD']}@db/{os.environ['APP_DB_NAME']}"


def _build_options_string() -> str:
    """Build the libpq `options` connect arg from per-connection server settings.

    `0` disables a given timeout. Both default to 30s to cap pathological queries
    and transactions that block connection-pool slots.
    """
    parts: list[str] = []
    statement_timeout_ms = int(os.environ.get("DB_STATEMENT_TIMEOUT_MS", "30000"))
    idle_tx_timeout_ms = int(os.environ.get("DB_IDLE_IN_TRANSACTION_TIMEOUT_MS", "30000"))
    if statement_timeout_ms > 0:
        parts.append(f"-c statement_timeout={statement_timeout_ms}")
    if idle_tx_timeout_ms > 0:
        parts.append(f"-c idle_in_transaction_session_timeout={idle_tx_timeout_ms}")
    return " ".join(parts)


connect_args: dict = {}
options = _build_options_string()
if options:
    connect_args["options"] = options

engine = create_engine(
    db_url,
    echo=os.environ.get("DB_ECHO", "false").lower() == "true",
    poolclass=QueuePool,
    pool_size=int(os.environ.get("DB_POOL_SIZE", "5")),
    max_overflow=int(os.environ.get("DB_MAX_OVERFLOW", "10")),
    pool_timeout=int(os.environ.get("DB_POOL_TIMEOUT", "30")),
    pool_recycle=int(os.environ.get("DB_POOL_RECYCLE", "1800")),
    pool_pre_ping=True,
    connect_args=connect_args,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def create_db_and_tables():
    Base.metadata.create_all(engine)


# Left to code that opens its own sessions: background tasks, a second session inside a request (access-code login),
# scheduled jobs. A cluster-locked job holds 2 (its lock and its session), and 2 jobs may overlap (core's billing at
# 3:00 running late into the backup at 4:00). Apps add 2 per job that can overlap.
RESERVED_CONNECTIONS = int(os.environ.get("DB_RESERVED_CONNECTIONS", "4"))
# Past it a request gets a 503 instead of queuing behind a backlog it can't see the end of.
SLOT_WAIT = float(os.environ.get("DB_SLOT_WAIT_SECONDS", "30"))
_GIVE_BACK = "give_back_slot"


def slot_count() -> int:
    overflow = int(os.environ.get("DB_MAX_OVERFLOW", "10"))
    if overflow < 0:
        # Unlimited overflow: the pool never runs out, so nothing to limit.
        return 1_000_000
    return max(1, int(os.environ.get("DB_POOL_SIZE", "5")) + overflow - RESERVED_CONNECTIONS)


def slotted_sessions(make: Callable[[], Session], slots: int, wait: float = SLOT_WAIT):
    """A get_session that first waits, on the event loop, for one of `slots`.

    Sync dependencies, the endpoint and the response check run in separate thread pool hops and a session keeps its
    connection between them. Without a limit, a burst leaves every connection held by a request waiting for a thread
    and every thread waiting for a connection, until pool_timeout.
    """
    # Not a CapacityLimiter: anyio < 4.16 can lose its token when a wait times out just as another request frees one.
    slots_left = anyio.Semaphore(slots, max_value=slots)

    async def close(session: Session) -> None:
        # Own limiter, as FastAPI does for exits: a close never waits for a busy thread pool. Shielded, or a cancelled
        # request would leave its connection checked out.
        with anyio.CancelScope(shield=True):
            await anyio.to_thread.run_sync(session.close, limiter=anyio.CapacityLimiter(1))

    async def session_in_a_slot(request: HTTPConnection) -> AsyncIterator[Session]:
        held = True

        def release() -> None:
            nonlocal held
            if held:
                held = False
                slots_left.release()

        try:
            with anyio.fail_after(wait):
                await slots_left.acquire()
        except TimeoutError:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="The site is busy. Try again in a moment.",
                headers={"Retry-After": "5"},
            ) from None
        async with AsyncExitStack() as stack:
            stack.callback(release)
            session = make()
            # give_back may run in any thread, but the semaphore isn't thread-safe: release on its loop.
            loop = asyncio.get_running_loop()
            session.info[_GIVE_BACK] = lambda: loop.call_soon_threadsafe(release)
            stack.push_async_callback(close, session)
            # Given back once the response is ready, before background tasks run (FastAPI's function-scoped exit
            # stack). Falls back to the end of the request if FastAPI renames it.
            if (done := request.scope.get("fastapi_function_astack")) is not None:
                done.push_async_callback(stack.aclose)
            yield session

    return session_in_a_slot


def give_back(session: Session) -> None:
    """Closes the request's session and frees its slot, for an endpoint about to wait on an outside service. The
    session mustn't be used after. Does nothing on a session from elsewhere (tests, scripts)."""
    if (release := session.info.pop(_GIVE_BACK, None)) is None:
        return
    session.close()
    release()


# A closed session raises instead of quietly taking a new connection outside the slots (background task, streaming).
# SessionLocal is looked up per request so tests can patch it.
get_session = slotted_sessions(lambda: SessionLocal(close_resets_only=False), slot_count())
