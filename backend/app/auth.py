import asyncio
import time
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPBearer
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from .core import Session, cache, secret

router = APIRouter(prefix="/api/v1/auth")
hasher = PasswordHasher()
slots = asyncio.Semaphore(4)


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Login(Input):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class Registration(Login):
    username: str = Field(pattern=r"^[a-zA-Z0-9_]{3,32}$")


async def hash_password(password):
    async with slots:
        return await asyncio.to_thread(hasher.hash, password)


async def matches(digest, password):
    try:
        async with slots:
            return await asyncio.to_thread(hasher.verify, digest, password)
    except VerifyMismatchError:
        return False


async def one(db, sql, **params):
    return (await db.execute(text(sql), params)).mappings().first()


async def many(db, sql, **params):
    return (await db.execute(text(sql), params)).mappings().all()


windows = {}


async def limit(key, count):
    if cache is None:
        now = time.monotonic()
        for expired in [k for k, (_, until) in windows.items() if now >= until]:
            del windows[expired]
        hits, until = windows.get(key, (0, now + 60))
        if hits >= count:
            raise HTTPException(429, "Try again in a minute")
        windows[key] = (hits + 1, until)
        return
    async with cache.pipeline() as pipe:
        hits, _ = await pipe.incr(key).expire(key, 60, nx=True).execute()
    if hits > count:
        raise HTTPException(429, "Try again in a minute")


def issue(uid, ttl=1800):
    return jwt.encode(
        {"sub": str(uid), "exp": int(time.time()) + ttl}, secret, algorithm="HS256"
    )


def decode(token):
    try:
        return UUID(
            jwt.decode(
                token, secret, algorithms=["HS256"], options={"require": ["exp", "sub"]}
            )["sub"]
        )
    except (jwt.InvalidTokenError, ValueError):
        raise HTTPException(401, "Invalid or expired token")


def identity(credentials=Depends(HTTPBearer())):
    return decode(credentials.credentials)


@router.post("/register", status_code=201)
async def register(body: Registration):
    digest = await hash_password(body.password)
    try:
        async with Session.begin() as db:
            return await one(
                db,
                "insert into users(username,email,password_hash) values(:name,:email,:digest) returning id,username,email",
                name=body.username.lower(),
                email=body.email.lower(),
                digest=digest,
            )
    except IntegrityError:
        raise HTTPException(409, "Username or email taken")


@router.post("/login")
async def login(body: Login):
    await limit("login:" + body.email.lower(), 15)
    async with Session() as db:
        row = await one(
            db,
            "select id,password_hash from users where email=:e",
            e=body.email.lower(),
        )
    if not row or not await matches(row.password_hash, body.password):
        raise HTTPException(401, "Invalid credentials")
    return {"access_token": issue(row.id), "token_type": "bearer"}


@router.get("/me")
async def me(uid=Depends(identity)):
    async with Session() as db:
        return await one(db, "select id,email,username from users where id=:u", u=uid)
