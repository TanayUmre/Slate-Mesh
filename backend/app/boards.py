import secrets
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field
from sqlalchemy import text

from .auth import Input, hash_password, identity, limit, many, matches, one
from .bus import publish
from .core import Session, sqlite_mode

router = APIRouter(prefix="/api/v1/boards")
User = Annotated[UUID, Depends(identity)]


class Title(Input):
    title: str = Field(min_length=1, max_length=100, pattern=r"\S")


class Password(Input):
    password: str = Field(min_length=8, max_length=128)


class Create(Title, Password):
    description: str | None = Field(None, max_length=500)


class Join(Password):
    room_code: str = Field(min_length=1, max_length=32)


class Lock(Input):
    is_locked: bool


class Role(Input):
    role: Literal["editor", "viewer"]


def code():
    return secrets.token_hex(6).upper()


async def membership(db, b, u):
    return await one(
        db,
        "select role from board_members where board_id=:b and user_id=:u and membership_status='active'",
        b=b,
        u=u,
    )


def lock_clause(write):
    if sqlite_mode:
        return ""
    return " for update" if write else " for share"


async def access(db, b, u, owner=False, write=False):
    board = await one(
        db,
        "select * from boards where id=:b " + lock_clause(write),
        b=b,
    )
    member = await membership(db, b, u)
    if not board or not member or (owner and board.owner_id != u):
        raise HTTPException(403, "Access denied")
    return board, member.role


def public(row, role):
    return {
        k: v
        for k, v in dict(row, role=role).items()
        if k != "room_password_hash" and (role == "owner" or k != "room_code")
    }


@router.post("")
async def create(data: Create, u: User):
    digest = await hash_password(data.password)
    async with Session.begin() as db:
        board = await one(
            db,
            "insert into boards(owner_id,title,description,room_code,room_password_hash) values(:u,:t,:d,:c,:h) returning *",
            u=u,
            t=data.title,
            d=data.description,
            c=code(),
            h=digest,
        )
        await db.execute(
            text(
                "insert into board_members(board_id,user_id,role) values(:b,:u,'owner')"
            ),
            dict(b=board.id, u=u),
        )
        return public(board, "owner")


@router.get("")
async def boards(u: User):
    async with Session() as db:
        return [
            public(r, r.role)
            for r in await many(
                db,
                "select b.*,m.role from boards b join board_members m on m.board_id=b.id where m.user_id=:u and membership_status='active' order by b.updated_at desc",
                u=u,
            )
        ]


@router.post("/join")
async def join(data: Join, u: User):
    await limit("join:" + str(u), 10)
    async with Session() as db:
        old = await one(
            db, "select * from boards where room_code=:c", c=data.room_code.upper()
        )
    if not old or not await matches(old.room_password_hash, data.password):
        raise HTTPException(403, "Invalid room credentials")
    async with Session.begin() as db:
        row = await one(
            db, "select * from boards where id=:b " + lock_clause(True), b=old.id
        )
        if (
            not row
            or row.is_locked
            or row.room_code != old.room_code
            or row.room_password_hash != old.room_password_hash
        ):
            raise HTTPException(403, "Room unavailable")
        await db.execute(
            text(
                "insert into board_members(board_id,user_id,role) values(:b,:u,'editor') on conflict do nothing"
            ),
            dict(b=row.id, u=u),
        )
        return public(*(await access(db, row.id, u)))


@router.get("/{b}")
async def detail(b: UUID, u: User):
    async with Session() as db:
        return public(*(await access(db, b, u)))


async def change(b, u, field, value):
    async with Session.begin() as db:
        await access(db, b, u, True, True)
        return public(
            await one(
                db,
                f"update boards set {field}=:v,updated_at=now() where id=:b returning *",
                v=value,
                b=b,
            ),
            "owner",
        )


@router.patch("/{b}")
async def rename(b: UUID, u: User, data: Title):
    return await change(b, u, "title", data.title)


@router.patch("/{b}/room/password")
async def password(b: UUID, u: User, data: Password):
    return await change(b, u, "room_password_hash", await hash_password(data.password))


@router.patch("/{b}/room/lock")
async def lock(b: UUID, u: User, data: Lock):
    return await change(b, u, "is_locked", data.is_locked)


@router.post("/{b}/room/regenerate-code")
async def rotate(b: UUID, u: User):
    return await change(b, u, "room_code", code())


@router.get("/{b}/members")
async def members(b: UUID, u: User):
    async with Session() as db:
        await access(db, b, u)
        return await many(
            db,
            "select user_id,username,role from board_members join users on users.id=user_id where board_id=:b and membership_status='active'",
            b=b,
        )


async def manage(b, u, sql, **params):
    async with Session.begin() as db:
        await access(db, b, u, sql != LEAVE, True)
        if params.get("target") == u or (
            sql == LEAVE and (await membership(db, b, u)).role == "owner"
        ):
            raise HTTPException(403, "Cannot remove or change owner")
        result = await db.execute(text(sql), dict(b=b, u=u, **params))
        if not result.rowcount and "target" in params:
            raise HTTPException(404, "Unknown member")
    await publish(b, dict(type="pong"))
    return {"ok": True}


LEAVE = "delete from board_members where board_id=:b and user_id=:u"
BLOCK = "update board_members set membership_status='blocked',updated_at=now() where board_id=:b and user_id<>:u"


@router.delete("/{b}")
async def delete(b: UUID, u: User):
    return await manage(b, u, "delete from boards where id=:b")


@router.post("/{b}/leave")
async def leave(b: UUID, u: User):
    return await manage(b, u, LEAVE)


@router.delete("/{b}/members")
async def revoke(b: UUID, u: User):
    return await manage(b, u, BLOCK)


@router.delete("/{b}/members/{target}")
async def remove(b: UUID, u: User, target: UUID):
    return await manage(b, u, BLOCK + " and user_id=:target", target=target)


@router.patch("/{b}/members/{target}")
async def role(b: UUID, u: User, target: UUID, data: Role):
    return await manage(
        b,
        u,
        "update board_members set role=:role,membership_status='active',updated_at=now() where board_id=:b and user_id=:target",
        role=data.role,
        target=target,
    )


async def snapshot(db, b, board):
    return dict(
        type="board.state",
        revision=board.current_revision,
        objects=await many(
            db,
            "select id,object_type,data,version from board_objects where board_id=:b order by created_at,id",
            b=b,
        ),
    )


@router.get("/{b}/state")
async def state(b: UUID, u: User):
    async with Session.begin() as db:
        board, _ = await access(db, b, u)
        return await snapshot(db, b, board)


async def history(db, b, after):
    return await many(
        db,
        "select revision,actor_id,payload from board_events where board_id=:b and revision>:r order by revision limit 200",
        b=b,
        r=after,
    )


@router.get("/{b}/events")
async def events(b: UUID, u: User, after: int = Query(0, ge=0, le=2**63 - 1)):
    async with Session.begin() as db:
        await access(db, b, u)
        return await history(db, b, after)
