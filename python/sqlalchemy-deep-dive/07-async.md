# 07 — Async

**The 60-second version:** Async support is via `create_async_engine()`, `AsyncSession`, and `async_sessionmaker`. Use the **`asyncpg`** driver for Postgres async (`postgresql+asyncpg://...`). Most APIs are the same as sync but with `await`. Critical caveat: lazy loading is *not allowed* in async — you must eagerly load relationships. Set `expire_on_commit=False` on the sessionmaker.

For broader async patterns, see [`../fastapi-deep-dive/04-async-and-concurrency.md`](../fastapi-deep-dive/04-async-and-concurrency.md). This file is SQLAlchemy-specific.

---

## Setup

```python
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker

engine = create_async_engine(
    "postgresql+asyncpg://user:pass@host/db",
    pool_size=20,
    max_overflow=10,
    pool_pre_ping=True,
    pool_recycle=3600,
)

SessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,    # CRITICAL — see below
)
```

The async API mirrors the sync API. The differences:
- `create_async_engine` instead of `create_engine`.
- `AsyncSession` instead of `Session`.
- `async_sessionmaker` instead of `sessionmaker`.
- `await` on every I/O method.
- `expire_on_commit=False` is essentially mandatory.

---

## Basic usage

```python
async def get_user(user_id: int) -> User | None:
    async with SessionLocal() as session:
        return await session.get(User, user_id)

async def list_active_users() -> list[User]:
    async with SessionLocal() as session:
        result = await session.scalars(
            select(User).where(User.is_active)
        )
        return list(result)

async def create_user(email: str, name: str) -> User:
    async with SessionLocal() as session:
        async with session.begin():
            user = User(email=email, name=name)
            session.add(user)
            # commits at end of begin
        await session.refresh(user)    # reload after commit
        return user
```

Most operations are the same as sync, with `await`. The `with` becomes `async with`.

### Common async methods

```python
session.add(obj)              # NOT async — just adds to in-memory state

await session.flush()         # async — emits SQL
await session.commit()        # async
await session.rollback()      # async
await session.close()         # async
await session.refresh(obj)    # async

await session.get(Model, pk)
await session.scalar(stmt)
await session.scalars(stmt)
await session.execute(stmt)
```

Anything that touches the DB is `await`-able. Pure-Python operations (`add`, `delete`, attribute access on already-loaded objects) are not.

---

## `expire_on_commit=False` — why it matters

By default, after `commit()`, all loaded objects are expired (attributes unloaded). Next access re-fetches.

In async code, this is a problem: the session is often *closed* by the time the response is built, so re-fetching errors.

```python
# WRONG — default expire_on_commit=True
async with AsyncSession(engine) as session:
    user = await session.scalar(select(User).where(User.id == 1))
    await session.commit()
    print(user.name)    # tries to lazy-fetch user.name; session may be expired/closed
    # → MissingGreenlet or similar error
```

Fix:

```python
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)
```

Now objects retain their values after commit. The risk: stale data after commit, but for request-scoped sessions, the session ends right after commit anyway.

**Always set `expire_on_commit=False`** for async / FastAPI sessionmakers.

---

## Eager loading is mandatory

Async sessions don't allow lazy loading. Accessing a relationship that wasn't pre-loaded errors.

```python
async with AsyncSession(engine) as session:
    user = await session.scalar(select(User).where(User.id == 1))
    print(user.posts)    # ERROR — lazy load not allowed in async
```

Fix: eagerly load with `selectinload` (or `joinedload`):

```python
from sqlalchemy.orm import selectinload

async with AsyncSession(engine) as session:
    stmt = select(User).options(selectinload(User.posts)).where(User.id == 1)
    user = await session.scalar(stmt)
    for post in user.posts:    # already loaded; works
        print(post.title)
```

For deeper coverage of loading strategies, see [`05-relationships.md`](05-relationships.md).

If you forget eager loading, the error is loud. Better than silent N+1.

### Why this is a feature

Forced eager loading prevents the most common ORM performance bug. Async sessions essentially set `lazy="raise"` for every relationship — making implicit I/O impossible.

If you need to lazy-load *something* in async (rare), use `await session.refresh(obj, ["posts"])` or do an explicit query.

---

## FastAPI integration

The standard pattern:

```python
# db.py
from contextlib import asynccontextmanager
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from typing import AsyncIterator

def make_engine(url: str) -> AsyncEngine:
    return create_async_engine(url, pool_pre_ping=True, pool_recycle=3600)

def make_sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)

# main.py
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends
from .db import make_engine, make_sessionmaker
from .config import Settings

settings = Settings()

@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.engine = make_engine(settings.database_url)
    app.state.SessionLocal = make_sessionmaker(app.state.engine)
    yield
    await app.state.engine.dispose()

app = FastAPI(lifespan=lifespan)

# Dependency
async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    SessionLocal = request.app.state.SessionLocal
    async with SessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise

# Endpoint
from typing import Annotated
SessionDep = Annotated[AsyncSession, Depends(get_session)]

@app.get("/users/{user_id}", response_model=UserResponse)
async def get_user(user_id: int, session: SessionDep):
    user = await session.get(User, user_id)
    if user is None:
        raise HTTPException(404)
    return user
```

Key points:
- Engine + sessionmaker created in lifespan, stored on `app.state`.
- `get_session` dependency yields a session per request, commits on success, rolls back on exception.
- Endpoints declare `session: SessionDep` to receive a session.

For deeper FastAPI patterns, see [`../fastapi-deep-dive/03-dependencies.md`](../fastapi-deep-dive/03-dependencies.md) and [`../fastapi-deep-dive/07-lifespan-and-resources.md`](../fastapi-deep-dive/07-lifespan-and-resources.md).

---

## Transactions in async

```python
async with AsyncSession(engine) as session:
    async with session.begin():    # starts transaction
        session.add(user)
        # commits at end of begin block
```

Or with the `get_session` dependency, the request-scoped session does this implicitly.

For nested:

```python
async with session.begin():
    session.add(a)
    async with session.begin_nested():
        session.add(b)
        # b is in a savepoint
```

Same semantics as sync.

---

## Locking with `for_update`

```python
stmt = select(Account).where(Account.id == 1).with_for_update()
account = await session.scalar(stmt)
account.balance -= 100
await session.commit()
```

Same as sync — the `await`s are around session methods.

---

## Bulk operations

```python
from sqlalchemy import insert

stmt = insert(User).values([
    {"email": "a@b.com", "name": "Alice"},
    {"email": "c@d.com", "name": "Charlie"},
])
await session.execute(stmt)
await session.commit()
```

Bulk INSERT/UPDATE/DELETE work the same way.

For bulk `INSERT ... RETURNING`:

```python
stmt = insert(User).returning(User.id)
result = await session.execute(stmt, [{"email": "...", "name": "..."} for _ in range(100)])
ids = list(result.scalars())
```

---

## A worked example: an async repository

```python
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

class UserRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get(self, user_id: int) -> User | None:
        return await self.session.get(User, user_id)

    async def get_with_posts(self, user_id: int) -> User | None:
        stmt = (
            select(User)
            .options(selectinload(User.posts))
            .where(User.id == user_id)
        )
        return await self.session.scalar(stmt)

    async def get_by_email(self, email: str) -> User | None:
        return await self.session.scalar(
            select(User).where(User.email == email)
        )

    async def list_active(self, limit: int = 100) -> list[User]:
        stmt = select(User).where(User.is_active).limit(limit)
        result = await self.session.scalars(stmt)
        return list(result)

    async def create(self, email: str, name: str) -> User:
        user = User(email=email, name=name)
        self.session.add(user)
        await self.session.flush()    # to get user.id
        return user

    async def delete(self, user_id: int) -> bool:
        user = await self.get(user_id)
        if user is None:
            return False
        await self.session.delete(user)
        return True
```

Used from a FastAPI endpoint:

```python
@app.post("/users", response_model=UserResponse, status_code=201)
async def create_user(
    body: CreateUserRequest,
    session: SessionDep,
) -> UserResponse:
    repo = UserRepository(session)
    
    existing = await repo.get_by_email(body.email)
    if existing:
        raise HTTPException(409, "Email already registered")
    
    user = await repo.create(email=body.email, name=body.name)
    return UserResponse.model_validate(user, from_attributes=True)
```

Clean separation: repository handles persistence; endpoint handles HTTP shape and validation. The session is committed by the dependency (when the endpoint completes successfully).

---

## Async + sync interop

Sometimes you have async code calling into sync libraries that take a Session. SQLAlchemy provides a bridge:

```python
from sqlalchemy.ext.asyncio import AsyncSession

async def call_sync_lib(async_session: AsyncSession):
    # Get the underlying sync Session via run_sync:
    result = await async_session.run_sync(lambda sync_sess: sync_sess.scalar(some_sync_function))
    return result
```

`run_sync(callable)` runs the callable in a thread, with the underlying sync Session. Useful for:
- Calling library code that expects a sync Session.
- Running operations that don't have async equivalents.

Most app code doesn't need this. Reach for it when you have specific interop needs.

---

## Async with `psycopg` (instead of `asyncpg`)

`asyncpg` is the most common async Postgres driver, but `psycopg` 3.x has async support too:

```python
engine = create_async_engine("postgresql+psycopg://user:pass@host/db")
```

Tradeoffs:
- **`asyncpg`**: faster, more battle-tested for async-heavy workloads.
- **`psycopg`** (3.x async): same library as your sync code, simpler dependency tree.

For new async projects: `asyncpg` is the default. For projects mixing sync and async: `psycopg` 3 is convenient (one driver for both).

---

## Common pitfalls

### Forgetting `expire_on_commit=False`

```python
# WRONG
SessionLocal = async_sessionmaker(engine)

# RIGHT
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)
```

Without it, accessing object attributes after commit causes errors.

### Lazy loading attempts

```python
async with SessionLocal() as session:
    user = await session.scalar(select(User).where(User.id == 1))
    print(user.posts)    # ERROR
```

Always eagerly load relationships you'll access. Use `selectinload` or `joinedload`.

### Forgetting `await`

```python
result = session.scalar(stmt)    # forgot await — coroutine, not result!
```

Linters and pyright flag this. Look at warnings.

### Sharing AsyncSession across tasks

```python
async with SessionLocal() as session:
    await asyncio.gather(
        do_thing_1(session),
        do_thing_2(session),    # SAME session — race condition!
    )
```

`AsyncSession` is *not* safe for concurrent use within a single session instance. Each concurrent task needs its own session:

```python
async def do_thing_1():
    async with SessionLocal() as session:
        ...

async def do_thing_2():
    async with SessionLocal() as session:
        ...

await asyncio.gather(do_thing_1(), do_thing_2())
```

For sequential operations within a single task, one session is fine. For concurrent operations, use one session per task.

### Mixing `time.sleep` in async

```python
async def f():
    await session.execute(stmt)
    time.sleep(1)    # blocks the event loop!
    await session.commit()
```

`time.sleep` blocks. Use `await asyncio.sleep(1)`.

### Not closing engine on shutdown

```python
async def main():
    engine = create_async_engine(...)
    # do work
    # forgot await engine.dispose()
```

Connections leak. In FastAPI, the lifespan handles this. In scripts:

```python
async def main():
    engine = create_async_engine(...)
    try:
        # do work
    finally:
        await engine.dispose()
```

### `engine.dispose()` is async

```python
engine.dispose()    # WRONG — returns a coroutine, doesn't run
await engine.dispose()    # RIGHT
```

### Using sync engine with FastAPI

```python
engine = create_engine(...)    # sync!

@app.get("/users")
async def list_users():
    with Session(engine) as session:    # blocks the event loop on every query
        ...
```

Sync DB calls inside async endpoints block the event loop. Use `create_async_engine` and `AsyncSession`. See [`../fastapi-deep-dive/04-async-and-concurrency.md`](../fastapi-deep-dive/04-async-and-concurrency.md).

### Connection pool too small for concurrent requests

```python
engine = create_async_engine(url, pool_size=5)

# 100 concurrent requests, each holds a connection for 100ms — bottleneck.
```

Async + lots of concurrent requests means many sessions in flight. Size the pool generously (`pool_size=20-50` is typical for medium services). Watch DB `max_connections`.

---

## Interview-ready checklist

- [ ] You know `create_async_engine`, `AsyncSession`, `async_sessionmaker`.
- [ ] You always set `expire_on_commit=False` for async sessionmakers.
- [ ] You eagerly load relationships in async; lazy load is forbidden.
- [ ] You use `asyncpg` for Postgres async (or `psycopg` 3.x).
- [ ] You can integrate with FastAPI via `Depends(get_session)`.
- [ ] You know one session per task — don't share across `asyncio.gather`.
- [ ] You always `await engine.dispose()` on shutdown.
- [ ] You can articulate why blocking I/O in async destroys throughput.

---

**Next up:** [`08-migrations.md`](08-migrations.md) — Alembic basics and migration patterns.
