import asyncio

from alembic import context
from app.core import engine


def run(conn):
    context.configure(connection=conn)
    with context.begin_transaction():
        context.run_migrations()


async def main():
    async with engine.connect() as conn:
        await conn.run_sync(run)
    await engine.dispose()


asyncio.run(main())
