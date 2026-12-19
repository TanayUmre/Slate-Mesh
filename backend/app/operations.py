import json
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, model_validator
from sqlalchemy import text

from .auth import Input, one
from .boards import access
from .core import Session, sqlite_mode


def json_bind(name):
    return ":" + name if sqlite_mode else f"cast(:{name} as jsonb)"


Coordinate = Annotated[float, Field(ge=-100000, le=100000)]


class Drawing(Input):
    x: Coordinate
    y: Coordinate
    w: Coordinate = 100
    h: Coordinate = 100
    color: str = Field(default="#262940", pattern="^#[0-9a-fA-F]{6}$")
    stroke: float = Field(default=3, ge=1, le=40)
    points: list[Coordinate] = Field(default_factory=list, max_length=4000)
    text: str = Field(default="", max_length=1000)
    sx: float = Field(default=1, ge=0.01, le=100)
    sy: float = Field(default=1, ge=0.01, le=100)

    @model_validator(mode="after")
    def valid(self):
        if chr(0) in self.text:
            raise ValueError("Invalid text")
        return self


class Operation(Input):
    type: Literal["object.create", "object.update", "object.delete"]
    id: UUID
    operation_id: UUID
    object_type: (
        Literal["pen", "rectangle", "circle", "line", "arrow", "text", "sticky"] | None
    ) = None
    data: Drawing | None = None
    version: int | None = Field(None, ge=1, le=2**63 - 1)

    @model_validator(mode="after")
    def valid(self):
        if (self.type == "object.create") != (self.version is None):
            raise ValueError("Version mismatch")
        if self.type == "object.delete":
            if self.data or self.object_type:
                raise ValueError("Delete by ID")
        elif not self.data or not self.object_type:
            raise ValueError("Missing data")
        elif self.object_type == "pen":
            if len(self.data.points) < 4 or len(self.data.points) % 2:
                raise ValueError("Invalid path")
        elif self.data.points or (
            self.object_type in ("text", "sticky") and not self.data.text
        ):
            raise ValueError("Invalid attributes")
        return self


class Conflict(Exception):
    pass


async def commit(b, u, msg):
    payload = msg.model_dump(mode="json", exclude_none=True)
    async with Session.begin() as db:
        board, role = await access(db, b, u, write=True)
        if role == "viewer":
            raise Conflict("Read-only board")
        prior = await one(
            db,
            "select * from board_events where board_id=:b and operation_id=:op",
            b=b,
            op=msg.operation_id,
        )
        if prior:
            if prior.actor_id != u or prior.payload != payload:
                raise Conflict("Operation ID already used")
            return prior.revision, None
        obj = await one(
            db,
            "select version,object_type from board_objects where board_id=:b and id=:id",
            b=b,
            id=msg.id,
        )
        if (obj.version if obj else None) != msg.version or (
            obj and msg.object_type and obj.object_type != msg.object_type
        ):
            raise Conflict("Object changed. Sync and retry.")
        rev = board.current_revision + 1
        args = dict(
            b=b, id=msg.id, r=rev, k=msg.object_type, d=json.dumps(payload.get("data"))
        )
        if msg.type == "object.delete":
            sql = "delete from board_objects where board_id=:b and id=:id"
        elif obj:
            sql = f"update board_objects set data={json_bind('d')},version=:r,updated_at=now() where board_id=:b and id=:id"
        else:
            sql = f"insert into board_objects(board_id,id,object_type,data,version) values(:b,:id,:k,{json_bind('d')},:r)"
        await db.execute(text(sql), args)
        await db.execute(
            text("update boards set current_revision=:r,updated_at=now() where id=:b"),
            args,
        )
        await db.execute(
            text(
                f"insert into board_events(board_id,actor_id,operation_id,revision,event_type,payload) values(:b,:u,:op,:r,:t,{json_bind('p')})"
            ),
            dict(
                b=b, u=u, op=msg.operation_id, r=rev, t=msg.type, p=json.dumps(payload)
            ),
        )
    return rev, dict(type="board.event", revision=rev, actor_id=str(u), payload=payload)
