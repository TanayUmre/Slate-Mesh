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
    opacity: float | None = Field(None, ge=0.01, le=1)
    points: list[Coordinate] = Field(default_factory=list, max_length=8000)
    breaks: list[int] | None = Field(None, max_length=1999)
    text: str = Field(default="", max_length=1000)
    sx: float = Field(default=1, ge=0.01, le=100)
    sy: float = Field(default=1, ge=0.01, le=100)

    @model_validator(mode="after")
    def valid(self):
        if chr(0) in self.text:
            raise ValueError("Invalid text")
        return self


class Change(Input):
    type: Literal["object.create", "object.update", "object.delete"]
    id: UUID
    object_type: (
        Literal[
            "pen",
            "highlighter",
            "rectangle",
            "circle",
            "line",
            "arrow",
            "text",
            "sticky",
        ]
        | None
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
        elif (self.object_type == "highlighter") != (self.data.opacity is not None):
            raise ValueError("Only highlighter strokes require opacity")
        elif self.object_type in ("pen", "highlighter"):
            if len(self.data.points) < 4 or len(self.data.points) % 2:
                raise ValueError("Invalid path")
            start = 0
            for end in [*(self.data.breaks or []), len(self.data.points)]:
                if end % 2 or end - start < 4:
                    raise ValueError("Invalid pen fragment")
                start = end
        elif (
            self.data.points
            or self.data.breaks is not None
            or (self.object_type in ("text", "sticky") and not self.data.text)
        ):
            raise ValueError("Invalid attributes")
        return self


class Operation(Change):
    operation_id: UUID


class Batch(Input):
    type: Literal["objects.edit"]
    operation_id: UUID
    changes: list[Change] = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def unique_targets(self):
        if len({item.id for item in self.changes}) != len(self.changes):
            raise ValueError("Duplicate target")
        return self


class Conflict(Exception):
    pass


class HistoryCommand(Input):
    type: Literal["history.undo", "history.redo"]
    operation_id: UUID


class PersonalHistory:
    """Track logical edits, retaining drawing data only for actual commands."""

    def __init__(self, actor, *, keep_data=False):
        self.actor = str(actor)
        self.keep_data = keep_data
        self.undo = []
        self.redo = []
        self.state = {}
        self.revision = 0

    async def catch_up(self, db, board_id, through):
        if through <= self.revision:
            return
        rows = await db.stream(
            text(
                "select revision,actor_id,payload from board_events "
                "where board_id=:board and revision>:start and revision<=:end order by revision"
            ),
            {"board": board_id, "start": self.revision, "end": through},
        )
        async for row in rows:
            self.apply(*row)

    def apply(self, revision, author, payload):
        changes = payload.get("changes", [payload])
        direction = payload.get("history")
        if str(author) == self.actor:
            if direction == "history.undo":
                self.redo.append(self.undo.pop())
            elif direction == "history.redo":
                self.undo.append(self.redo.pop())
            else:
                before = {
                    c["id"]: self.state.get(c["id"], (0, None, None)) for c in changes
                }
                self.undo.append(
                    (revision, before, changes if self.keep_data else None)
                )
                self.redo.clear()
        for change in changes:
            key = change["id"]
            origin = payload["origins"][key] if direction else revision
            content = (
                change if self.keep_data and change["type"] != "object.delete" else None
            )
            self.state[key] = (origin, revision, content)
        self.revision = revision

    def available(self, reversing):
        stack = self.undo if reversing else self.redo
        if not stack:
            return False
        target, before, _ = stack[-1]
        return all(
            self.state[key][0] == (target if reversing else old[0])
            for key, old in before.items()
        )

    def flags(self):
        return dict(can_undo=self.available(True), can_redo=self.available(False))


async def history_edit(db, board_id, actor, command, revision):
    history = PersonalHistory(actor, keep_data=True)
    await history.catch_up(db, board_id, revision)

    reversing = command.type == "history.undo"
    stack = history.undo if reversing else history.redo
    if not stack:
        raise Conflict("Nothing to undo" if reversing else "Nothing to redo")
    if not history.available(reversing):
        raise Conflict("Another edit affects this object. History action cancelled.")
    target, before, changes = stack[-1]
    result, origins = [], {}
    for change in changes:
        key = change["id"]
        previous, _, old = before[key]
        _, version, current = history.state[key]
        desired = (
            old
            if reversing
            else (None if change["type"] == "object.delete" else change)
        )
        origins[key] = previous if reversing else target
        if desired is None:
            result.append(Change(type="object.delete", id=key, version=version))
        else:
            result.append(
                Change(
                    type="object.update" if current else "object.create",
                    id=key,
                    version=version if current else None,
                    object_type=desired["object_type"],
                    data=desired["data"],
                )
            )
    batch = Batch(
        type="objects.edit", operation_id=command.operation_id, changes=result
    )
    payload = batch.model_dump(mode="json", exclude_none=True)
    payload.update(history=command.type, origins=origins)
    return result, payload


async def apply_change(db, b, rev, change):
    args = dict(
        b=b,
        id=change.id,
        v=change.version,
        r=rev,
        k=change.object_type,
        d=change.data.model_dump_json(exclude_none=True) if change.data else None,
    )
    if change.type == "object.delete":
        sql = "delete from board_objects where board_id=:b and id=:id and version=:v"
    elif change.type == "object.update":
        sql = f"update board_objects set data={json_bind('d')},version=:r,updated_at=now() where board_id=:b and id=:id and version=:v and object_type=:k"
    else:
        sql = f"insert into board_objects(board_id,id,object_type,data,version) values(:b,:id,:k,{json_bind('d')},:r) on conflict do nothing"
    # A failed precondition rolls back every preceding change in this gesture.
    if not await one(db, sql + " returning id", **args):
        raise Conflict("Object changed. Sync and retry.")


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
            matches = (
                prior.payload.get("history") == msg.type
                if isinstance(msg, HistoryCommand)
                else prior.payload == payload
            )
            if prior.actor_id != u or not matches:
                raise Conflict("Operation ID already used")
            return prior.revision, None
        rev = board.current_revision + 1
        if isinstance(msg, HistoryCommand):
            changes, payload = await history_edit(db, b, u, msg, board.current_revision)
        else:
            changes = msg.changes if isinstance(msg, Batch) else [msg]
        for change in changes:
            await apply_change(db, b, rev, change)
        args = dict(b=b, r=rev)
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
