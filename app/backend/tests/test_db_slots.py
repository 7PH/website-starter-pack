# ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.
"""get_session waits for a slot, so a burst of requests can't deadlock threads against pool connections."""

import asyncio

import anyio
import anyio.from_thread
import anyio.to_thread
import httpx
import pytest
from fastapi import BackgroundTasks, Depends, FastAPI
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import QueuePool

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

    later = anyio.Event()

    @app.post("/finish")
    def finish(tasks: BackgroundTasks, session: Session = Depends(get_session)):
        session.execute(text("SELECT 3"))
        session.commit()
        tasks.add_task(anyio.from_thread.run, later.wait)
        return {}

    @app.post("/think")
    def think(session: Session = Depends(get_session)):
        # Reads, then waits on an outside service.
        session.execute(text("SELECT 4"))
        give_back(session)
        anyio.from_thread.run(later.wait)
        return {}

    @app.post("/hold")
    def hold(session: Session = Depends(get_session)):
        anyio.from_thread.run(later.wait)
        return {}

    app.dependency_overrides[get_session] = slotted_sessions(make, slots, wait) if slots else plain
    return app, later


async def _burst(app, n: int):
    # Fewer threads than requests, like 40 threads against 100 requests.
    anyio.to_thread.current_default_thread_limiter().total_tokens = 4
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as client:
        responses = await asyncio.gather(*(client.get("/items") for _ in range(n)))
    return [r.status_code for r in responses], [r.json().get("one_session") for r in responses if r.status_code == 200]


async def test_without_slots_a_burst_jams_on_the_pool(make):
    app, _ = _app(make, None)
    codes, _ = await _burst(app, 30)
    assert 500 in codes


async def test_with_slots_the_same_burst_goes_through(make):
    app, _ = _app(make, POOL)
    codes, shared = await _burst(app, 30)
    assert codes == [200] * 30
    assert all(shared)


async def test_a_background_task_gives_its_slot_back_first(make):
    app, later = _app(make, 1)
    async with (
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client,
        anyio.create_task_group() as tg,
    ):
        tg.start_soon(client.post, "/finish")
        await anyio.sleep(0.3)
        # The background task still waits, and the only slot serves another request.
        with anyio.fail_after(3):
            assert (await client.get("/items")).status_code == 200
        later.set()


async def test_an_endpoint_waiting_on_an_outside_service_gives_its_slot_back(make):
    """The end of the request then gives nothing back twice (that raises)."""
    app, later = _app(make, 1)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
        async with anyio.create_task_group() as tg:
            tg.start_soon(client.post, "/think")
            await anyio.sleep(0.3)
            with anyio.fail_after(3):
                assert (await client.get("/items")).status_code == 200
            later.set()
        with anyio.fail_after(3):
            assert (await client.get("/items")).status_code == 200


async def test_give_back_returns_the_connection_to_the_pool(make):
    # A freed slot alone isn't enough: the next request would find the pool short of the connection it still holds.
    app, later = _app(make, 1)
    async with (
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client,
        anyio.create_task_group() as tg,
    ):
        tg.start_soon(client.post, "/think")
        await anyio.sleep(0.3)
        assert make.kw["bind"].pool.checkedout() == 0
        later.set()


async def test_a_request_that_waits_too_long_for_a_slot_gets_a_503(make):
    app, later = _app(make, 1, wait=0.5)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
        async with anyio.create_task_group() as tg:
            tg.start_soon(client.post, "/hold")
            await anyio.sleep(0.3)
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


def test_the_default_get_session_is_the_slotted_one():
    # Apps' tests override get_session, so a regression back to a plain generator would go unnoticed there.
    assert get_session.__name__ == "session_in_a_slot"
