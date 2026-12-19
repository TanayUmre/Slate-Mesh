import logging
import os
import sqlite3

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

logging.basicConfig(
    format='{"level":"%(levelname)s","event":"%(message)s"}', level=logging.INFO
)
origins = os.environ["ORIGINS"].split(",")
secret = os.environ["JWT_SECRET"]
if len(secret) < 32:
    raise ValueError("JWT_SECRET too short")
database_url = (
    os.getenv("DATABASE_URL")
    or f"postgresql+asyncpg://postgres:{os.environ['POSTGRES_PASSWORD']}@postgres/postgres"
)
sqlite_mode = database_url.startswith("sqlite+aiosqlite:")
engine = create_async_engine(
    database_url,
    **(
        dict(
            pool_size=1,
            max_overflow=0,
            connect_args={"detect_types": sqlite3.PARSE_DECLTYPES},
        )
        if sqlite_mode
        else {}
    ),
    pool_pre_ping=True,
    hide_parameters=True,
)
if sqlite_mode:
    from .local import configure

    configure(engine)
Session = async_sessionmaker(engine, expire_on_commit=False)
cache = (
    None
    if sqlite_mode
    else Redis.from_url(
        os.getenv("REDIS_URL", "redis://redis"),
        decode_responses=True,
        socket_connect_timeout=2,
        socket_timeout=2,
    )
)
instance = os.getenv("INSTANCE", "local")
