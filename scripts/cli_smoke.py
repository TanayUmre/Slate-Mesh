"""Exercise three interactive clients using generated accounts on an isolated local demo."""

import asyncio
import os
import sys
from pathlib import Path
from uuid import uuid4

import httpx


async def until(proc, value):
    async with asyncio.timeout(15):
        while True:
            line = await proc.stdout.readline()
            if not line:
                raise RuntimeError("CLI exited")
            if value in line.decode():
                return


async def main():
    clients = []
    base = os.environ.get("API", "http://backend-1:8000")
    try:
        with httpx.Client(base_url=base + "/api/v1/") as api:
            password = uuid4().hex
            for i in range(3):
                name = uuid4().hex
                login = dict(email=name + "@example.com", password=uuid4().hex)
                api.post(
                    "auth/register", json=dict(login, username=name)
                ).raise_for_status()
                token = (
                    api.post("auth/login", json=login)
                    .raise_for_status()
                    .json()["access_token"]
                )
                headers = {"Authorization": "Bearer " + token}
                if i == 0:
                    board = (
                        api.post(
                            "boards",
                            headers=headers,
                            json=dict(title="CLI demo", password=password),
                        )
                        .raise_for_status()
                        .json()
                    )
                else:
                    api.post(
                        "boards/join",
                        headers=headers,
                        json=dict(room_code=board["room_code"], password=password),
                    ).raise_for_status()
                proc = await asyncio.create_subprocess_exec(
                    sys.executable,
                    "-u",
                    str(Path(__file__).with_name("ws_client.py")),
                    board["id"],
                    env=dict(os.environ, API=base),
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                )
                clients.append(proc)
                proc.stdin.write(
                    (login["email"] + "\n" + login["password"] + "\n").encode()
                )
                await until(proc, "'type': 'board.state'")
        for i, client in enumerate(clients, 1):
            client.stdin.write(b"/dot\n")
            await asyncio.gather(
                *(
                    until(p, f"Applied {{'type': 'board.event', 'revision': {i},")
                    for p in clients
                )
            )
        print("Three CLI processes each applied revisions 1, 2 and 3")
    finally:
        for proc in clients:
            if proc.returncode is None:
                proc.terminate()
            await proc.wait()


asyncio.run(main())
