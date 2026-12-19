"""Destructive to local demo availability only. Run from the project root."""

import asyncio
import subprocess
import sys
from contextlib import AsyncExitStack
from pathlib import Path

import httpx

sys.path.insert(0, str(Path("backend/tests").resolve()))
from test_api import account, connect, dot, receive, room, send  # noqa: E402


async def compose(action, service):
    await asyncio.to_thread(
        subprocess.run, ["docker", "compose", action, service], check=True
    )


async def run():
    with httpx.Client(base_url="http://localhost:8080", trust_env=False) as api:
        h, _ = account(api)
        b, _ = room(api, h)
    async with AsyncExitStack() as stack:

        async def open_socket():
            return await connect(stack, b, h, "ws://localhost:8080")

        a, first, _ = await open_socket()
        c, second, _ = await open_socket()
        assert first["instance"] != second["instance"]
        try:
            await compose("stop", "redis")
            await send(a, dot())
            assert (await receive(a, "ack"))["revision"] == 1
            await send(c, dict(type="board.sync", after=0))
            assert (await receive(c, "board.event"))["revision"] == 1
            print("SQL recovery during Redis outage passed")
        finally:
            await compose("start", "redis")
        await asyncio.sleep(5)
        await send(a, dot())
        assert (await receive(c, "board.event"))["revision"] == 2
        service = "backend-1" if first["instance"] == "one" else "backend-2"
        try:
            await compose("stop", service)
            await asyncio.wait_for(a.wait_closed(), 10)
            w, third, state = await open_socket()
            assert third["instance"] == second["instance"] and state["revision"] == 2
            await send(w, dot())
            assert (await receive(c, "board.event"))["revision"] == 3
            print("Subscriber reconnect and API failover passed")
        finally:
            await compose("start", service)


asyncio.run(run())
