import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError
from sqlalchemy import text

from . import auth, boards, socket
from .bus import subscribe
from .core import cache, engine, instance, origins


@asynccontextmanager
async def lifespan(app):
    logging.info("startup %s", instance)
    task = None
    if cache is None:
        from .local import initialize

        await initialize(engine)
    else:
        task = asyncio.create_task(subscribe())
    try:
        yield
    finally:
        if task:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            await cache.aclose()
        await engine.dispose()


app = FastAPI(title="Slate Mesh", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"]
)


@app.get("/health/live")
async def live():
    return {"instance": instance}


@app.get("/health/ready")
async def ready():
    try:
        async with asyncio.timeout(4), engine.connect() as conn:
            await conn.execute(text("select 1"))
            if cache is not None:
                await cache.ping()
    except Exception as exc:
        logging.warning("dependency failure %s", type(exc).__name__)
        raise HTTPException(503, "Dependency unavailable")
    return await live()


@app.exception_handler(RedisError)
async def unavailable(request, exc):
    logging.warning("rate limiter unavailable")
    return JSONResponse({"detail": "Service temporarily unavailable"}, 503)


app.include_router(socket.router)
app.include_router(auth.router)
app.include_router(boards.router)


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return JSONResponse(
        {
            "detail": "Invalid fields: "
            + ", ".join(str(e["loc"][-1]) for e in exc.errors())
        },
        422,
    )
