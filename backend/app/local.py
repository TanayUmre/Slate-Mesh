"""Single-process SQLite support for the local demo."""

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import event


def configure(engine):
    sqlite3.register_adapter(UUID, str)
    sqlite3.register_converter("UUID_TEXT", lambda value: UUID(value.decode()))
    sqlite3.register_converter("JSON_TEXT", json.loads)
    sqlite3.register_converter("BOOLEAN", lambda value: value == b"1")

    @event.listens_for(engine.sync_engine, "connect")
    def connect(conn, _):
        conn.isolation_level = None
        conn.create_function("gen_random_uuid", 0, lambda: str(uuid4()))
        conn.create_function("now", 0, lambda: datetime.now(timezone.utc).isoformat())
        cur = conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    @event.listens_for(engine.sync_engine, "begin")
    def begin(conn):
        # Reserve the writer before reading a revision. SQLite has no row locks.
        conn.exec_driver_sql("BEGIN IMMEDIATE")


async def initialize(engine):
    schema = Path(__file__).with_name("local.sql").read_text()
    async with engine.begin() as conn:
        for statement in schema.split(";"):
            if statement.strip():
                await conn.exec_driver_sql(statement)
