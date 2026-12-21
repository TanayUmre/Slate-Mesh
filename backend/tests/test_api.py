import asyncio
import json
import os
from contextlib import AsyncExitStack
from uuid import uuid4

import httpx
import pytest
import websockets


@pytest.fixture
def api():
    with httpx.Client(
        base_url=os.getenv("API", "http://localhost:8000"), timeout=15, trust_env=False
    ) as client:
        yield client


def test_health(api):
    for path in ["/health/live", "/health/ready", "/docs", "/openapi.json"]:
        assert api.get(path).status_code == 200


A = "/api/v1/auth"
B = "/api/v1/boards"


def account(api):
    name = uuid4().hex
    data = dict(email=name + "@example.com", password=uuid4().hex)
    reg = api.post(A + "/register", json=dict(data, username=name))
    assert reg.status_code == 201
    token = api.post(A + "/login", json=data).json()["access_token"]
    return {"Authorization": "Bearer " + token}, reg.json()["id"]


def test_auth(api):
    from app.auth import issue

    h, u = account(api)
    me = api.get(A + "/me", headers=h).json()
    assert me.pop("id") == u
    assert (
        api.post(A + "/register", json=dict(me, password="wrongpass")).status_code
        == 409
    )
    assert (
        api.post(
            A + "/login", json=dict(email=me["email"], password="wrongpass")
        ).status_code
        == 401
    )
    for t in ["fake", issue(u, -1)]:
        assert (
            api.get(A + "/me", headers={"Authorization": "Bearer " + t}).status_code
            == 401
        )


def room(api, h):
    pw = uuid4().hex
    r = api.post(B, headers=h, json=dict(title="Lab", password=pw)).json()
    assert "room_password_hash" not in r
    return B + "/" + r["id"], dict(room_code=r["room_code"], password=pw)


def test_rooms(api):
    h, _ = account(api)
    g, id = account(api)
    b, d = room(api, h)
    m = b + "/members/" + id

    def join(**kw):
        return api.post(B + "/join", headers=g, json={**d, **kw}).status_code

    def patch(path, **kw):
        return api.patch(b + path, headers=h, json=kw).raise_for_status().json()

    assert api.get(b + "/state", headers=g).status_code == 403
    assert join(password="incorrect") == 403
    patch("/room/lock", is_locked=True)
    assert join() == 403
    patch("/room/lock", is_locked=False)
    assert join() == 200
    assert api.delete(b, headers=g).status_code == 403
    assert len(api.get(b + "/members", headers=g).json()) == 2
    patch("/members/" + id, role="viewer")
    patch("/room/password", password="changed123")
    assert join() == 403
    assert api.get(B, headers=g).json()[0]["role"] == "viewer"
    d["password"] = "changed123"
    new = api.post(b + "/room/regenerate-code", headers=h).json()["room_code"]
    assert join() == 403
    d["room_code"] = new
    assert api.post(b + "/leave", headers=g).is_success and join() == 200
    assert api.delete(m, headers=h).is_success and join() == 403
    assert api.get(b, headers=g).status_code == 403
    patch("/members/" + id, role="editor")
    assert api.delete(b + "/members", headers=h).is_success
    assert api.get(b + "/events", headers=g).status_code == 403
    assert patch("", title="new")["title"] == "new"
    assert api.delete(b, headers=h).is_success
    assert api.get(B, headers=h).json() == []
    for _ in range(4):
        status = join()
    assert status == 429


async def receive(ws, kind):
    async with asyncio.timeout(5):
        while True:
            event = json.loads(await ws.recv())
            if event["type"] == kind:
                return event


async def connect(
    stack, b, h, url=os.getenv("API", "http://localhost:8000").replace("http", "ws", 1)
):
    ws = await stack.enter_async_context(
        websockets.connect(url + b.replace("/api/v1", "/ws"))
    )
    await ws.send(json.dumps(dict(type="auth", token=h["Authorization"][7:])))
    info = await receive(ws, "auth.success")
    state = await receive(ws, "board.state")
    return ws, info, state


@pytest.mark.asyncio
async def test_sockets(api):
    users = [account(api)[0] for _ in range(3)]
    b, d = room(api, users[0])
    other, _ = room(api, users[0])
    async with AsyncExitStack() as stack:
        with pytest.raises(websockets.ConnectionClosed):
            await connect(stack, b, users[1])
        with pytest.raises(websockets.ConnectionClosed):
            await connect(stack, b, {"Authorization": "Bearer invalid"})
        for h in users[1:]:
            api.post(B + "/join", headers=h, json=d).raise_for_status()
        clients = [(await connect(stack, b, h))[0] for h in users]
        isolated = (await connect(stack, other, users[0]))[0]
        await clients[0].send("{}")
        await receive(clients[0], "error")
        for i, w in enumerate(clients):
            await w.send(json.dumps(dict(type="cursor.move", x=i, y=0)))
            for c in clients:
                assert (await receive(c, "cursor.move"))["x"] == i
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(receive(isolated, "cursor.move"), 0.2)


def dot():
    return dict(
        type="object.create",
        id=str(uuid4()),
        operation_id=str(uuid4()),
        object_type="rectangle",
        data=dict(x=1, y=2),
    )


async def send(w, msg):
    await w.send(json.dumps(msg))


@pytest.mark.asyncio
async def test_highlighter(api):
    h, _ = account(api)
    b, _ = room(api, h)
    async with AsyncExitStack() as stack:
        w, _, _ = await connect(stack, b, h)
        mark = dict(dot(), object_type="highlighter")
        for value in [0, 1.1, None]:
            await send(
                w, dict(mark, data=dict(x=2, y=3, points=[0, 0, 20, 15], opacity=value))
            )
            await receive(w, "error")
        await send(
            w,
            dict(
                mark,
                data=dict(x=2, y=3, points=[0, 0, 20, 15], opacity=0.35, stroke=30),
            ),
        )
        assert (await receive(w, "ack"))["revision"] == 1
        assert (await receive(w, "board.event"))["payload"]["data"]["opacity"] == 0.35


@pytest.mark.asyncio
async def test_order(api):
    h, _ = account(api)
    b, _ = room(api, h)
    async with AsyncExitStack() as stack:
        a, c = [(await connect(stack, b, h))[0] for _ in range(2)]
        x, y = dot(), dot()
        await asyncio.gather(send(a, x), send(c, y))
        v = (await receive(a, "ack"))["revision"]
        assert {v, (await receive(c, "ack"))["revision"]} == {1, 2}
        await send(a, x)
        assert (await receive(a, "ack"))["revision"] == v
        await send(a, dict(x, id=y["id"]))
        await receive(a, "error")
        update = dict(x, type="object.update", operation_id=str(uuid4()), version=v)
        await send(a, update)
        assert (await receive(a, "ack"))["revision"] == 3
        await send(c, dict(update, operation_id=str(uuid4())))
        assert "changed" in (await receive(c, "error"))["detail"]
        await send(
            a,
            dict(
                type="object.delete", id=x["id"], version=3, operation_id=str(uuid4())
            ),
        )
        assert (await receive(a, "ack"))["revision"] == 4
        assert [e["revision"] for e in api.get(b + "/events", headers=h).json()] == [
            1,
            2,
            3,
            4,
        ]
        assert api.get(b + "/state", headers=h).json()["objects"][0]["id"] == y["id"]


@pytest.mark.asyncio
async def test_recovery(api):
    h, _ = account(api)
    b, _ = room(api, h)
    async with AsyncExitStack() as stack:
        w, _, _ = await connect(stack, b, h)
        for i in range(4):
            await send(w, dot())
            await receive(w, "ack")
        await w.close()
        w, _, state = await connect(stack, b, h)
        assert len(state["objects"]) == state["revision"] == 4
        await send(w, dict(type="board.sync", after=1))
        assert [(await receive(w, "board.event"))["revision"] for _ in range(3)] == [
            2,
            3,
            4,
        ]
        assert (await receive(w, "pong"))["revision"] == 4
        await send(w, dict(type="board.sync", after=99))
        assert (await receive(w, "board.state")) == state


@pytest.mark.asyncio
async def test_replicas(api):
    h, _ = account(api)
    g, id = account(api)
    b, d = room(api, h)
    api.post(B + "/join", json=d, headers=g).raise_for_status()
    async with AsyncExitStack() as stack:
        a, first, _ = await connect(stack, b, h)
        c, second, _ = await connect(stack, b, g, "ws://backend-2:8000")
        assert first["instance"] != second["instance"]
        await send(a, dot())
        assert (await receive(c, "board.event"))["revision"] == 1
        api.patch(
            b + "/members/" + id, json=dict(role="viewer"), headers=h
        ).raise_for_status()
        await send(c, dot())
        assert "Read-only" in (await receive(c, "error"))["detail"]
        api.delete(b + "/members/" + id, headers=h).raise_for_status()
        await receive(c, "access.revoked")


@pytest.mark.asyncio
async def test_batch(api):
    h, _ = account(api)
    b, _ = room(api, h)
    async with AsyncExitStack() as stack:
        w, _, _ = await connect(stack, b, h)
        x, y = dot(), dot()
        for op in [x, y]:
            await send(w, op)
            await receive(w, "ack")
        items = [dict(type="object.delete", id=o["id"], version=1) for o in [x, y]]
        batch = dict(type="objects.edit", changes=items, operation_id=str(uuid4()))
        await send(w, batch)
        assert "changed" in (await receive(w, "error"))["detail"]
        assert len(api.get(b + "/state", headers=h).json()["objects"]) == 2
        items[1]["version"] = 2
        for _ in range(2):
            await send(w, batch)
            assert (await receive(w, "ack"))["revision"] == 3
        assert api.get(b + "/state", headers=h).json()["objects"] == []


@pytest.mark.asyncio
async def test_personal_history(api):
    h, _ = account(api)
    g, guest = account(api)
    b, credentials = room(api, h)
    api.post(B + "/join", json=credentials, headers=g).raise_for_status()

    def history(action):
        return dict(type="history." + action, operation_id=str(uuid4()))

    def state():
        return {
            obj["id"]: obj for obj in api.get(b + "/state", headers=h).json()["objects"]
        }

    async def apply(ws, msg, rev):
        await send(ws, msg)
        assert (await receive(ws, "ack"))["revision"] == rev

    async with AsyncExitStack() as stack:
        a, _, _ = await connect(stack, b, h)
        c, _, _ = await connect(stack, b, g)
        x, y = dot(), dot()
        await apply(a, x, 1)
        await send(c, history("undo"))
        assert "Nothing" in (await receive(c, "error"))["detail"]
        await apply(c, y, 2)
        undo = history("undo")
        await apply(a, undo, 3)
        await apply(a, undo, 3)
        assert set(state()) == {y["id"]}
        await a.close()
        a, _, _ = await connect(stack, b, h)
        await apply(a, history("redo"), 4)
        assert state()[y["id"]]["version"] == 2
        edit = dict(
            x,
            type="object.update",
            version=4,
            operation_id=str(uuid4()),
            data=dict(x=80, y=90),
        )
        await apply(c, edit, 5)
        await send(a, history("undo"))
        assert "Another edit" in (await receive(a, "error"))["detail"]
        assert state()[x["id"]]["data"]["x"] == 80
        await apply(c, history("undo"), 6)
        await apply(a, history("undo"), 7)
        assert set(state()) == {y["id"]}
        await apply(a, dot(), 8)
        await send(a, history("redo"))
        assert "Nothing" in (await receive(a, "error"))["detail"]
        api.patch(
            b + "/members/" + guest, json=dict(role="viewer"), headers=h
        ).raise_for_status()
        await send(c, history("undo"))
        assert "Read-only" in (await receive(c, "error"))["detail"]
