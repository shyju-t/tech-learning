# 01 — Engine and Connections

**The 60-second version:** The `Engine` is the connection factory + pool — you create it once at app startup. It uses a *driver* (e.g., `psycopg`, `asyncpg`) to talk to the actual database. The connection URL specifies driver, credentials, host, database. Pooling is configured at engine creation. For most apps: one engine per process, sized appropriately.

---

## Connection URLs

The standard form:

```
dialect+driver://user:password@host:port/database?param=value
```

Examples:

```python
from sqlalchemy import create_engine

# PostgreSQL with psycopg3 (recommended for new sync code)
engine = create_engine("postgresql+psycopg://user:pass@localhost:5432/mydb")

# PostgreSQL with psycopg2 (legacy, still common)
engine = create_engine("postgresql+psycopg2://user:pass@localhost:5432/mydb")

# PostgreSQL async (asyncpg)
from sqlalchemy.ext.asyncio import create_async_engine
async_engine = create_async_engine("postgresql+asyncpg://user:pass@localhost:5432/mydb")

# MySQL with PyMySQL
engine = create_engine("mysql+pymysql://user:pass@localhost:3306/mydb")

# SQLite (file)
engine = create_engine("sqlite:///./app.db")

# SQLite (in-memory — for tests)
engine = create_engine("sqlite:///:memory:")

# SQLite async
async_engine = create_async_engine("sqlite+aiosqlite:///./app.db")
```

The `dialect+driver` part: dialect is the database (`postgresql`, `mysql`, `sqlite`); driver is the Python library that talks to it. SQLAlchemy supports a few drivers per dialect.

### Driver choices for PostgreSQL

| Driver | Sync/Async | Notes |
|--------|-----------|-------|
| `psycopg` (psycopg3) | Sync (with limited async) | Recommended for new sync code |
| `psycopg2` | Sync only | Mature, still very common |
| `asyncpg` | Async only | Fastest async driver; what you want for FastAPI |
| `pg8000` | Sync, pure Python | No C dependencies; rare |

For sync apps in 2026, **`psycopg` (3.x)** is the modern default. For async, **`asyncpg`**.

### Loading credentials safely

Don't hardcode credentials. Use environment variables (typically via `pydantic-settings`):

```python
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import create_engine

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MYAPP_")
    database_url: str

settings = Settings()
engine = create_engine(settings.database_url)
```

Then `MYAPP_DATABASE_URL=postgresql+psycopg://user:pass@host/db` in env.

For deeper config patterns, see [`../pydantic-deep-dive/07-settings.md`](../pydantic-deep-dive/07-settings.md).

---

## Connection pool

Every Engine has a connection pool. Connections are expensive (TCP setup, authentication, TLS handshake) — pooling reuses them.

```python
engine = create_engine(
    "postgresql+psycopg://...",
    pool_size=20,             # base pool size (persistent connections)
    max_overflow=10,          # extra connections under load
    pool_timeout=30,          # seconds to wait for a connection
    pool_recycle=3600,        # recycle connections older than 1 hour
    pool_pre_ping=True,       # test connection before use (catches stale ones)
)
```

Defaults:
- `pool_size`: 5 (too small for production)
- `max_overflow`: 10
- `pool_timeout`: 30
- `pool_recycle`: -1 (no recycling)
- `pool_pre_ping`: False

For production apps, override these — defaults are conservative.

### Sizing the pool

Rule of thumb:
- **Small services** (< 100 RPS): `pool_size=10`, `max_overflow=10`.
- **Medium services**: `pool_size=20-50`, `max_overflow=10-20`.
- **Big services**: `pool_size=50-100`, `max_overflow=20-50`. May need PgBouncer in front.

The total pool size × number of workers must not exceed the DB's `max_connections`. Postgres defaults to 100; production setups often have a few hundred. If you have 4 workers × 30 connections = 120, you're already eating most of Postgres's default budget. Either raise `max_connections` or use **PgBouncer** (a connection pooler in front of Postgres) — strongly recommended at scale.

### `pool_pre_ping` — the small fix that prevents many bugs

```python
engine = create_engine(..., pool_pre_ping=True)
```

What it does: before every checkout, runs a tiny `SELECT 1` to verify the connection is alive. If not, recycles it.

Why: connections die — DB restarts, network blips, idle timeouts. Without pre-ping, your app gets a "connection closed" error on the next query. With pre-ping, it transparently retries.

**Always enable `pool_pre_ping` in production.** The latency cost (~1 ms per checkout) is negligible vs. the reliability gain.

### `pool_recycle` — for stale connection handling

```python
engine = create_engine(..., pool_recycle=3600)   # 1 hour
```

Forces connections older than the specified seconds to be recreated. Useful when:
- Network firewalls drop idle connections.
- DB has a `wal_receiver_timeout` or similar.
- You want connections refreshed periodically.

A common production setting is `pool_recycle=3600` (1 hour) plus `pool_pre_ping=True`.

### Pool implementations

The default pool is `QueuePool` — a fixed-size pool with overflow. Other options:

```python
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool, StaticPool

engine = create_engine(..., poolclass=NullPool)    # no pooling — every request opens a new connection
engine = create_engine(..., poolclass=StaticPool)  # one connection, shared (single-threaded)
```

**`NullPool`** is useful when you have a connection-pooling proxy (PgBouncer in transaction mode). The proxy handles pooling; SQLAlchemy doesn't add another layer.

**`StaticPool`** is for SQLite in-memory databases or tests where you want a single shared connection.

For most apps: stick with the default `QueuePool`.

---

## Engine lifecycle

The engine should be created **once per process**, at startup, and disposed at shutdown:

```python
# app startup
engine = create_engine(...)

# app shutdown
engine.dispose()    # close all connections in the pool
```

In FastAPI, this fits in the lifespan:

```python
from contextlib import asynccontextmanager
from fastapi import FastAPI

@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.engine = create_engine(settings.database_url, ...)
    yield
    app.state.engine.dispose()

app = FastAPI(lifespan=lifespan)
```

For multi-process deployments (uvicorn workers), each process creates its own engine. Pool sizes are per-process.

---

## Echoing SQL for development

```python
engine = create_engine(..., echo=True)
```

Logs every SQL statement to stdout. **Useful in dev, never in prod** (logs leak data and tank performance).

For more control:

```python
import logging
logging.basicConfig()
logging.getLogger("sqlalchemy.engine").setLevel(logging.INFO)
```

INFO logs SQL; DEBUG logs SQL + bind parameters + result rows.

For production: log slow queries via the engine's `before_cursor_execute` event hook (see [`09-advanced-patterns.md`](09-advanced-patterns.md)).

---

## Testing connection on startup

For prod readiness, verify the connection at startup:

```python
from sqlalchemy import text

engine = create_engine(...)

# Probe — fail fast if DB is unreachable
with engine.connect() as conn:
    conn.execute(text("SELECT 1"))
```

If the DB is unreachable, this raises immediately. Better to crash on startup than serve 500s.

For health checks (Kubernetes readiness):

```python
def is_db_healthy(engine) -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
```

Probe every few seconds; remove from load balancer if unhealthy.

---

## Connection vs Session

Two distinct concepts:

- **Connection**: a low-level Core construct. Talks SQL. Yielded by `engine.connect()`. No object tracking.
- **Session**: a high-level ORM construct. Manages units of work, identity maps, change tracking. Built on a Connection internally.

Most app code uses Sessions. Use raw Connections for:
- Bulk operations where you don't want object overhead.
- Specialized SQL not expressible in ORM.
- Migrations and DDL.
- Schema introspection.

```python
# Connection (Core)
with engine.connect() as conn:
    result = conn.execute(text("SELECT * FROM users"))
    for row in result:
        print(row.id, row.name)

# Session (ORM)
with Session(engine) as session:
    user = session.scalar(select(User).where(User.id == 1))
    print(user.name)
```

---

## Configuration cheatsheet

A typical production config:

```python
from sqlalchemy import create_engine, event
import logging

engine = create_engine(
    settings.database_url,
    pool_size=20,
    max_overflow=10,
    pool_timeout=30,
    pool_recycle=3600,
    pool_pre_ping=True,
    echo=False,
    echo_pool=False,
    connect_args={
        # Driver-specific, e.g. for psycopg:
        "options": "-c timezone=UTC",
        "application_name": "myapp",
    },
)

# Optional: log slow queries
@event.listens_for(engine, "before_cursor_execute")
def before_cursor_execute(conn, cursor, statement, parameters, context, executemany):
    context._query_start_time = time.perf_counter()

@event.listens_for(engine, "after_cursor_execute")
def after_cursor_execute(conn, cursor, statement, parameters, context, executemany):
    elapsed = time.perf_counter() - context._query_start_time
    if elapsed > 0.5:    # log queries > 500ms
        logging.warning(f"slow query ({elapsed:.2f}s): {statement[:200]}")
```

Adjust pool sizing based on profiling — start conservative (20 + 10), grow as needed.

---

## Async engine

Async-specific:

```python
from sqlalchemy.ext.asyncio import create_async_engine

async_engine = create_async_engine(
    "postgresql+asyncpg://user:pass@host/db",
    pool_size=20,
    max_overflow=10,
    pool_pre_ping=True,
    pool_recycle=3600,
    echo=False,
)
```

Same parameters; same pool semantics. The driver (`asyncpg`) is async-native.

For FastAPI integration, see [`07-async.md`](07-async.md).

### When to use sync vs async engine

| Stack | Recommendation |
|-------|----------------|
| FastAPI, async-native | Async engine + `AsyncSession` |
| Flask, sync | Sync engine + `Session` |
| Django (>= 4.2) | Use Django ORM, not SQLAlchemy directly |
| Background tasks (Celery, RQ) | Sync engine; tasks are usually sync |
| CLI / batch scripts | Sync engine, simpler |

For FastAPI: async all the way. Mixing sync DB with async FastAPI defeats the purpose (see [`../fastapi-deep-dive/04-async-and-concurrency.md`](../fastapi-deep-dive/04-async-and-concurrency.md)).

---

## SSL and authentication

For production Postgres connections over the network:

```python
engine = create_engine(
    "postgresql+psycopg://user:pass@host/db",
    connect_args={
        "sslmode": "require",       # or "verify-full" for cert verification
        "sslrootcert": "/path/to/ca.crt",
    },
)
```

For asyncpg, similar but the kwarg names differ:

```python
async_engine = create_async_engine(
    "postgresql+asyncpg://user:pass@host/db",
    connect_args={
        "ssl": "require",
    },
)
```

Cloud providers (AWS RDS, GCP Cloud SQL, Azure DB) typically require SSL. Their docs spell out the exact `sslmode` and CA cert path.

---

## Metadata and schema

```python
from sqlalchemy import MetaData

metadata = MetaData()
# or, with a naming convention for indexes/FKs:
metadata = MetaData(naming_convention={
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
})
```

The naming convention is *important* for migrations: without it, autogenerated names differ between runs, causing migration noise. Always set it for production projects.

For ORM (Declarative):

```python
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy import MetaData

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
```

Now all your tables get consistent constraint names.

---

## A worked example: a complete engine setup module

```python
# db.py
import logging
import time
from typing import Annotated
from contextlib import asynccontextmanager
from sqlalchemy.ext.asyncio import (
    AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
)
from sqlalchemy import event
from .config import Settings

logger = logging.getLogger(__name__)

def make_engine(settings: Settings) -> AsyncEngine:
    engine = create_async_engine(
        settings.database_url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_recycle=3600,
        pool_pre_ping=True,
        echo=settings.db_echo,
    )

    # Slow query logging via sync engine event (works for async too)
    @event.listens_for(engine.sync_engine, "before_cursor_execute")
    def _before(conn, cursor, statement, parameters, context, executemany):
        context._start_time = time.perf_counter()

    @event.listens_for(engine.sync_engine, "after_cursor_execute")
    def _after(conn, cursor, statement, parameters, context, executemany):
        elapsed = time.perf_counter() - context._start_time
        if elapsed > settings.slow_query_seconds:
            logger.warning(
                "slow query",
                extra={"duration_seconds": elapsed, "statement": statement[:200]},
            )

    return engine


def make_sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(
        engine,
        class_=AsyncSession,
        expire_on_commit=False,    # important for async — see file 03
    )
```

Plug into FastAPI:

```python
# main.py
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends
from .config import Settings
from .db import make_engine, make_sessionmaker

@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = Settings()
    app.state.engine = make_engine(settings)
    app.state.sessionmaker = make_sessionmaker(app.state.engine)
    yield
    await app.state.engine.dispose()

app = FastAPI(lifespan=lifespan)
```

This is the production pattern. Engine + sessionmaker created once; sessions per request via Depends.

---

## Common pitfalls

### Creating an engine per request

```python
@app.get("/users")
async def list_users():
    engine = create_engine(...)    # WRONG — creates pool per request
    ...
```

Engines are expensive to create. One per process, in lifespan.

### Not setting `pool_pre_ping`

Connections die. Without pre-ping, your app eats "connection closed" errors after DB restarts. Always enable it.

### Underestimating pool exhaustion

Production app, 8 workers × `pool_size=20` × `max_overflow=10` = 240 potential connections. If your DB allows 100, you'll hit limits under load. Either raise DB limits or use PgBouncer.

### `echo=True` in production

Logs every query. Massively slow + leaks data into logs. Always `echo=False` in prod.

### Using `psycopg2` for new code

Use `psycopg` (3.x) for new sync code. `psycopg2` is mature but the modernization happened — `psycopg` 3 has better async support, `LIBPQ_PARAMS` style, etc.

### Sharing engines across processes

```python
engine = create_engine(...)   # at module top

if __name__ == "__main__":
    multiprocessing.spawn(worker, args=(engine,))
```

Each worker gets its own copy of the engine *but* the connection pool can't be shared across processes (file descriptors don't survive forks). Each process must create its own engine. The cleanest pattern: each worker creates its engine in its `main`.

### Forgetting `engine.dispose()` on shutdown

Shouldn't leak in practice, but it's good hygiene. Ensures connections are explicitly closed (not just GC'd later).

### Hardcoding credentials in URL

```python
engine = create_engine("postgresql://user:hunter2@host/db")    # WHOOPS — in source
```

Use env vars + Pydantic Settings. Never commit credentials.

---

## Interview-ready checklist

- [ ] You can explain the connection URL format (`dialect+driver://...`).
- [ ] You know `psycopg` (3.x) is modern sync; `asyncpg` is for async.
- [ ] You always set `pool_pre_ping=True` in production.
- [ ] You can size a pool given workers × pool size × DB max_connections.
- [ ] You know to create the engine once per process, in lifespan.
- [ ] You set a `naming_convention` on `MetaData` for migrations.
- [ ] You know `engine.dispose()` is the cleanup at shutdown.
- [ ] You log slow queries via `before_cursor_execute` / `after_cursor_execute` events.

---

**Next up:** [`02-declarative-models.md`](02-declarative-models.md) — `DeclarativeBase`, `Mapped[T]`, `mapped_column()`, and table options.
