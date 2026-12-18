# ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.
"""get_session waits for a slot, so a burst of requests can't deadlock threads against pool connections."""

import asyncio
import threading

import anyio
import anyio.from_thread
import anyio.to_thread
import httpx
import pytest
from fastapi import BackgroundTasks, Depends, FastAPI
from sqlalchemy import create_engine, text
from sqlalchemy.exc import InvalidRequestError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import QueuePool

from src.helpers import db
from src.helpers.db import get_session, give_back, slotted_sessions

POOL = 2


@pytest.fixture
def make(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'db.sqlite'}",
        poolclass=QueuePool,
        pool_size=POOL,
        max_overflow=0,
        pool_timeout=1,
        connect_args={"check_same_thread": False},
    )
    yield sessionmaker(bind=engine, autocommit=False, autoflush=False)
    engine.dispose()


def _app(make, slots: int | None, wait: float = 30):
    app = FastAPI()

    def plain():
        with make() as session:
            yield session

    def current_user(session: Session = Depends(get_session)) -> int:
        # Reads and leaves its transaction open, like get_current_user.
        session.execute(text("SELECT 1"))
        return id(session)

    @app.get("/items")
    def items(user: int = Depends(current_user), session: Session = Depends(get_session)):
        session.execute(text("SELECT 2"))
        return {"one_session": user == id(session)}

    # The test waits for `entered` instead of sleeping, then lets the endpoint finish with `later`.
    entered, later = anyio.Event(), anyio.Event()

    def wait_in_thread():
        anyio.from_thread.run_sync(entered.set)
        anyio.from_thread.run(later.wait)

    @app.post("/finish")
    def finish(tasks: BackgroundTasks, session: Session = Depends(get_session)):
        session.execute(text("SELECT 3"))
        session.commit()
        tasks.add_task(wait_in_thread)
        return {}

    # Read, then wait on an outside service. They give back only once the test has queued another request. A plain
    # threading.Event so nothing wakes the event loop after give_back but give_back itself.
    replied = threading.Event()

    @app.post("/think")
    def think(session: Session = Depends(get_session)):
        session.execute(text("SELECT 4"))
        wait_in_thread()
        give_back(session)
        replied.wait()
        return {}

    @app.post("/think-async")
    async def think_async(session: Session = Depends(get_session)):
        session.execute(text("SELECT 5"))
        entered.set()
        await later.wait()
        give_back(session)
        await anyio.to_thread.run_sync(replied.wait)
        return {}

    @app.post("/hold")
    def hold(session: Session = Depends(get_session)):
        session.execute(text("SELECT 6"))
        wait_in_thread()
        return {}

    app.dependency_overrides[get_session] = slotted_sessions(make, slots, wait) if slots else plain
    app.state.replied = replied
    return app, entered, later


async def _burst(app, n: int):
    # Fewer threads than requests, like 40 threads against 100 requests.
    anyio.to_thread.current_default_thread_limiter().total_tokens = 4
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as client:
        responses = await asyncio.gather(*(client.get("/items") for _ in range(n)))
    return [r.status_code for r in responses], [r.json().get("one_session") for r in responses if r.status_code == 200]


BURST = 10


async def test_without_slots_a_burst_jams_on_the_pool(make):
    # Shows the burst below reproduces the jam, so the next test means something.
    app, _, _ = _app(make, None)
    codes, _ = await _burst(app, BURST)
    assert 500 in codes


async def test_with_slots_the_same_burst_goes_through(make):
    app, _, _ = _app(make, POOL)
    codes, shared = await _burst(app, BURST)
    assert codes == [200] * BURST
    assert all(shared)


async def test_a_background_task_gives_its_slot_back_first(make):
    app, entered, later = _app(make, 1)
    async with (
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client,
        anyio.create_task_group() as tg,
    ):
        tg.start_soon(client.post, "/finish")
        await entered.wait()
        # The background task still waits, and the only slot serves another request.
        with anyio.fail_after(3):
            assert (await client.get("/items")).status_code == 200
        later.set()


@pytest.mark.parametrize("path", ["/think", "/think-async"])
async def test_an_endpoint_waiting_on_an_outside_service_gives_its_slot_back(make, path):
    """From a worker thread or the event loop, with a request already waiting on the slot."""
    app, entered, later = _app(make, 1)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
        async with anyio.create_task_group() as tg:
            tg.start_soon(client.post, path)
            await entered.wait()
            codes = []

            async def items():
                codes.append((await client.get("/items")).status_code)

            try:
                # A release from the wrong thread doesn't wake the loop, so the queued request would wait past this.
                with anyio.fail_after(1):
                    async with anyio.create_task_group() as queued:
                        queued.start_soon(items)
                        await anyio.wait_all_tasks_blocked()
                        later.set()
                # Served while the first request still waits, and that one holds no connection either.
                assert codes == [200]
                assert make.kw["bind"].pool.checkedout() == 0
            finally:
                app.state.replied.set()
        # The end of the request then gives nothing back twice (that raises).
        with anyio.fail_after(3):
            assert (await client.get("/items")).status_code == 200


async def test_a_cancelled_request_still_returns_its_connection(make):
    app, entered, later = _app(make, 1)
    async with (
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client,
        anyio.create_task_group() as tg,
    ):
        tg.start_soon(client.post, "/hold")
        await entered.wait()
        tg.cancel_scope.cancel()
        later.set()
    assert make.kw["bind"].pool.checkedout() == 0


async def test_a_request_that_waits_too_long_for_a_slot_gets_a_503(make):
    app, entered, later = _app(make, 1, wait=0.5)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
        async with anyio.create_task_group() as tg:
            tg.start_soon(client.post, "/hold")
            await entered.wait()
            with anyio.fail_after(3):
                busy = await client.get("/items")
            assert busy.status_code == 503 and busy.json()["detail"] == "The site is busy. Try again in a moment."
            later.set()
        # Nothing kept by the one that gave up.
        with anyio.fail_after(3):
            assert (await client.get("/items")).status_code == 200


def test_give_back_leaves_other_sessions_alone(make):
    with make() as session:
        give_back(session)
        assert session.execute(text("SELECT 1")).scalar() == 1


async def test_the_default_get_session_can_t_be_used_once_closed(make, monkeypatch):
    """Else a background task or a stream using it would quietly take a connection outside the slots."""
    # Also checks get_session looks SessionLocal up per request, so apps' tests can patch it.
    monkeypatch.setattr(db, "SessionLocal", make)
    app = FastAPI()

    @app.post("/reuse")
    def reuse(session: Session = Depends(get_session)):
        give_back(session)
        with pytest.raises(InvalidRequestError):
            session.execute(text("SELECT 1"))
        return {}

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
        assert (await client.post("/reuse")).status_code == 200
    assert make.kw["bind"].pool.checkedout() == 0
