import asyncio
import json
import logging
from uuid import UUID, uuid4

from redis.exceptions import RedisError

from .core import cache

origin = uuid4().hex
rooms = {}


def offer(ws, q, event):
    if q.full():
        if event["type"] != "cursor.move":
            ws.state.overflow.set()
            rooms.get(ws.state.board, {}).pop(ws, None)
    else:
        q.put_nowait(event)


def local(b, event):
    for ws, q in list(rooms.get(b, {}).items()):
        offer(ws, q, event)


async def publish(b, event):
    local(b, event)
    if cache is None:
        return
    channel = {
        "cursor.move": "cursors",
        "presence.update": "presence",
        "pong": "access",
    }.get(event["type"], "events")
    try:
        await cache.publish(f"board:{b}:{channel}", json.dumps([origin, event]))
    except RedisError:
        logging.warning("publish failed, reconcile via PostgreSQL")


async def subscribe():
    while True:
        try:
            async with cache.pubsub() as sub:
                await sub.psubscribe("board:*")
                while True:
                    message = await sub.get_message(timeout=1)
                    if not message:
                        continue
                    if message["type"] != "pmessage":
                        continue
                    try:
                        source, event = json.loads(message["data"])
                        if source != origin:
                            local(UUID(message["channel"].split(":")[1]), event)
                    except (ValueError, TypeError, IndexError, KeyError):
                        logging.warning("invalid bus event")
        except RedisError:
            logging.warning("subscriber disconnected")
            await asyncio.sleep(1)
