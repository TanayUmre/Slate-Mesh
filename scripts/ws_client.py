"""Run with a board UUID. Use /dot for a quick durable operation."""

import asyncio
import getpass
import json
import os
import random
import sys
from uuid import uuid4

import httpx
import websockets

base = os.getenv("API", "http://localhost:8080")


async def session(ws, token):
    await ws.send(json.dumps(dict(type="auth", token=token)))
    revision = 0
    pending = {}
    while True:
        try:
            msg = json.loads(await asyncio.wait_for(ws.recv(), 8))
        except TimeoutError:
            await ws.send('{"type":"ping"}')
            continue
        print(msg)
        kind = msg["type"]
        if kind == "board.state":
            revision = msg["revision"]
            pending.clear()
        if kind == "board.event" and msg["revision"] > revision:
            pending[msg["revision"]] = msg
            while revision + 1 in pending:
                revision += 1
                print("Applied", pending.pop(revision))
        if pending or msg.get("revision", 0) > revision:
            await ws.send(json.dumps(dict(type="board.sync", after=revision)))


async def heartbeat(ws):
    while True:
        await asyncio.sleep(10)
        await ws.send('{"type":"ping"}')


async def main():
    body = dict(email=input("Email: "), password=getpass.getpass())
    token = (
        httpx.post(base + "/api/v1/auth/login", json=body)
        .raise_for_status()
        .json()["access_token"]
    )
    delay = 1
    line = asyncio.create_task(asyncio.to_thread(input))
    while True:
        tasks = []
        try:
            async with websockets.connect(
                base.replace("http", "ws", 1) + "/ws/boards/" + sys.argv[1],
                max_size=None,
            ) as ws:
                tasks = [
                    asyncio.create_task(session(ws, token)),
                    asyncio.create_task(heartbeat(ws)),
                ]
                while True:
                    done, _ = await asyncio.wait(
                        [*tasks, line], return_when=asyncio.FIRST_COMPLETED
                    )
                    for task in done:
                        task.result()
                    if line in done:
                        raw = line.result()
                        line = asyncio.create_task(asyncio.to_thread(input))
                        if raw == "/dot":
                            raw = json.dumps(
                                dict(
                                    type="object.create",
                                    operation_id=str(uuid4()),
                                    id=str(uuid4()),
                                    object_type="circle",
                                    data=dict(x=100, y=100, w=20, h=20),
                                )
                            )
                        await ws.send(raw)
                        delay = 1
        except (websockets.WebSocketException, OSError) as exc:
            if getattr(exc, "code", None) in (4401, 4403):
                print("Access ended. Press Enter to quit.")
                return
            print("Reconnecting", type(exc).__name__)
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
        await asyncio.sleep(delay + random.random())
        delay = min(20, 2 * delay)


if __name__ == "__main__":
    asyncio.run(main())
