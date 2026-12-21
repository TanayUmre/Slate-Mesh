import asyncio
import time
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.encoders import jsonable_encoder
from pydantic import Field, TypeAdapter, ValidationError

from .auth import Input, decode, one
from .boards import access, history, snapshot
from .bus import offer, publish, rooms
from .core import Session, instance, origins
from .operations import (
    Batch,
    Conflict,
    HistoryCommand,
    Operation,
    PersonalHistory,
    commit,
)

router = APIRouter()


class Auth(Input):
    type: Literal["auth"]
    token: str = Field(max_length=2048)


class Sync(Input):
    type: Literal["board.sync"]
    after: int | None = Field(None, ge=0, le=2**63 - 1)


class Ping(Input):
    type: Literal["ping"]


class Cursor(Input):
    type: Literal["cursor.move"]
    x: float = Field(ge=-100000, le=100000)
    y: float = Field(ge=-100000, le=100000)


message = TypeAdapter(Sync | Ping | Cursor | Operation | Batch | HistoryCommand)


async def presence(ws, q, b, u, token):
    while True:
        decode(token)
        async with Session.begin() as db:
            await access(db, b, u)
        await publish(b, ws.state.info)
        await asyncio.sleep(5)


async def sender(ws, q, b, u, token):
    personal = ws.state.personal
    while True:
        try:
            event = await asyncio.wait_for(q.get(), 5)
        except TimeoutError:
            event = {"type": "pong"}
        decode(token)
        async with Session.begin() as db:
            board, role = await access(db, b, u)
            if event["type"] == "pong":
                event = dict(event, revision=board.current_revision, role=role)
            elif event["type"] in ("board.event", "board.state"):
                if (
                    event["type"] == "board.event"
                    and event["revision"] == personal.revision + 1
                ):
                    personal.apply(
                        event["revision"], event["actor_id"], event["payload"]
                    )
                else:
                    await personal.catch_up(db, b, event["revision"])
                # The original event is shared by all subscribers.
                event = dict(
                    event, history_revision=personal.revision, **personal.flags()
                )
        await asyncio.wait_for(ws.send_json(jsonable_encoder(event)), 5)


async def receiver(ws, q, b, u, token):
    start = time.monotonic()
    count = 0
    last = 0
    while True:
        raw = await asyncio.wait_for(ws.receive_text(), 45)
        now = time.monotonic()
        if now - start > 1:
            start, count = now, 0
        count += 1
        if count > 60 or len(raw.encode()) > 65536:
            raise HTTPException(429)
        decode(token)
        try:
            msg = message.validate_json(raw, strict=True)
            if isinstance(msg, Sync):
                async with Session.begin() as db:
                    board, _ = await access(db, b, u)
                    if (
                        msg.after is None
                        or not 0 <= board.current_revision - msg.after <= 64
                    ):
                        offer(ws, q, await snapshot(db, b, board))
                    else:
                        for event in await history(db, b, msg.after):
                            offer(ws, q, dict(event, type="board.event"))
                        offer(ws, q, dict(type="pong"))
            elif isinstance(msg, (Operation, Batch, HistoryCommand)):
                rev, event = await commit(b, u, msg)
                offer(
                    ws,
                    q,
                    dict(type="ack", operation_id=str(msg.operation_id), revision=rev),
                )
                if event:
                    await publish(b, event)
            elif isinstance(msg, Ping):
                offer(ws, q, dict(type="pong"))
            elif isinstance(msg, Cursor) and now - last >= 0.05:
                last = now
                async with Session.begin() as db:
                    await access(db, b, u)
                await publish(b, dict(msg.model_dump(), user_id=str(u)))
        except Conflict as exc:
            offer(
                ws,
                q,
                dict(type="error", operation_id=str(msg.operation_id), detail=str(exc)),
            )
        except ValidationError:
            offer(ws, q, dict(type="error", detail="Invalid message"))


@router.websocket("/ws/boards/{b}")
async def socket(ws: WebSocket, b: UUID):
    if ws.headers.get("origin") and ws.headers["origin"] not in origins:
        return await ws.close(1008)
    await ws.accept()
    tasks = []
    try:
        token = Auth.model_validate_json(
            await asyncio.wait_for(ws.receive_text(), 5), strict=True
        ).token
        u = decode(token)
        ws.state.board = b
        ws.state.overflow = asyncio.Event()
        q = asyncio.Queue(128)
        async with Session.begin() as db:
            board, role = await access(db, b, u)
            user = await one(db, "select username from users where id=:u", u=u)
            rooms.setdefault(b, {})[ws] = q
            state = await snapshot(db, b, board)
            ws.state.personal = PersonalHistory(u)
            await ws.state.personal.catch_up(db, b, board.current_revision)
            state.update(
                history_revision=board.current_revision, **ws.state.personal.flags()
            )
        await ws.send_json(
            dict(
                type="auth.success",
                instance=instance,
                role=role,
                user_id=str(u),
                username=user.username,
            )
        )
        await asyncio.wait_for(ws.send_json(jsonable_encoder(state)), 10)
        ws.state.info = dict(
            type="presence.update",
            user_id=str(u),
            username=user.username,
            session=uuid4().hex,
            active=True,
        )
        tasks = [asyncio.create_task(ws.state.overflow.wait())] + [
            asyncio.create_task(fn(ws, q, b, u, token))
            for fn in (sender, receiver, presence)
        ]
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        if ws.state.overflow.is_set():
            await ws.close(1013)
        for task in done:
            task.result()
    except (HTTPException, ValidationError, TimeoutError, KeyError) as e:
        if tasks:
            for task in tasks:
                task.cancel()
            if isinstance(e, HTTPException) and e.status_code == 403:
                await ws.send_json({"type": "access.revoked"})
        await ws.close(
            4401 if isinstance(e, HTTPException) and e.status_code == 401 else 4403
        )
    except WebSocketDisconnect:
        pass
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        rooms.get(b, {}).pop(ws, None)
        if tasks:
            await publish(b, dict(ws.state.info, active=False))
        if not rooms.get(b):
            rooms.pop(b, None)
