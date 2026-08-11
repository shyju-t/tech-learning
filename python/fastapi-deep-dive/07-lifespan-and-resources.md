# 07 — Lifespan and Resources

**The 60-second version:** The `lifespan` async context manager replaces the deprecated `@app.on_event("startup")` / `@app.on_event("shutdown")` decorators (since FastAPI 0.95+). It's the *only* recommended way to manage app-wide resources — DB pools, HTTP clients, LLM clients, model loading. Resources go on `app.state` and are accessed via dependencies. The lifespan guarantees that whatever you set up at startup gets cleaned up at shutdown, even on errors.

---

## Why this matters

Apps need long-lived resources:
- A database connection pool (you don't open a connection per request).
- An async HTTP client (TCP connection reuse).
- An LLM SDK client (connection pooling, auth state).
- A loaded ML model (10MB to 10GB; expensive to load).
- A Redis client.
- Background task schedulers.

These need to be created *once* at startup and torn down at shutdown. The lifespan context manager is FastAPI's mechanism for this.

---

## The basic pattern

```python
from contextlib import asynccontextmanager
from fastapi import FastAPI

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: runs once before the first request
    print("Starting up")
    app.state.shared_value = 42
    yield
    # Shutdown: runs once after the last request (graceful shutdown)
    print("Shutting down")
    # ... cleanup ...

app = FastAPI(lifespan=lifespan)
```

The `yield` separates startup from shutdown. Anything before `yield` runs at startup; anything after runs at shutdown. Set up resources before `yield`, store them on `app.state`, tear them down after.

---

## A real example: DB pool + HTTP client

```python
from contextlib import asynccontextmanager
import asyncpg
import httpx
from fastapi import FastAPI

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    settings = Settings()
    
    app.state.db_pool = await asyncpg.create_pool(
        settings.database_url,
        min_size=5,
        max_size=20,
    )
    app.state.http_client = httpx.AsyncClient(
        timeout=httpx.Timeout(5.0),
        limits=httpx.Limits(max_connections=100, max_keepalive_connections=50),
    )
    app.state.llm_client = anthropic.AsyncAnthropic(
        api_key=settings.llm_api_key.get_secret_value(),
    )

    yield

    # Shutdown — reverse order from startup
    await app.state.llm_client.close()
    await app.state.http_client.aclose()
    await app.state.db_pool.close()

app = FastAPI(lifespan=lifespan)
```

Notice:
- **Startup creates one of each.** Not per-request.
- **`app.state` namespace** is shared across all requests.
- **Reverse-order cleanup** — close LLM client (newest) before DB pool (oldest). Same as exiting nested context managers.
- **`await` on the close calls** — most async clients have async cleanup.

---

## Accessing resources from endpoints

Don't read `app.state` directly in endpoints — wrap it in a dependency for testability:

```python
from typing import Annotated
from fastapi import Depends, Request
import asyncpg

async def get_db_pool(request: Request) -> asyncpg.Pool:
    return request.app.state.db_pool

@app.get("/patients/{patient_id}")
async def get_patient(
    patient_id: str,
    pool: Annotated[asyncpg.Pool, Depends(get_db_pool)],
):
    async with pool.acquire() as conn:
        row = await conn.fetchrow("SELECT * FROM patients WHERE id = $1", patient_id)
    return dict(row) if row else None
```

The dependency is one line. The benefit: in tests, you can override `get_db_pool` to return a fake pool (see [`08-testing.md`](08-testing.md)).

---

## Lifespan with sub-resources (transactional)

Each request often wants its own DB transaction (acquired from the pool). That's not in the lifespan — it's a per-request dependency:

```python
async def get_db_connection(
    pool: Annotated[asyncpg.Pool, Depends(get_db_pool)],
):
    async with pool.acquire() as conn:
        async with conn.transaction():
            yield conn

@app.post("/patients")
async def create_patient(
    body: CreatePatientRequest,
    db: Annotated[asyncpg.Connection, Depends(get_db_connection)],
):
    await db.execute(
        "INSERT INTO patients (name, email) VALUES ($1, $2)",
        body.name, body.email,
    )
```

The pattern:
- **Pool** lives for the app lifetime (lifespan).
- **Connection + transaction** lives for one request (yield-style dependency).
- **Endpoint** uses the connection directly.

---

## Loading ML models at startup

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    print("Loading model... this takes ~10s")
    import sentence_transformers
    app.state.embedder = sentence_transformers.SentenceTransformer("all-MiniLM-L6-v2")
    print("Model loaded")
    yield
    # No cleanup needed for the model
```

For models that take seconds to load, you don't want this happening per request. Lifespan is the right place. Health checks should not return ready until lifespan completes — most ASGI servers handle this correctly.

For very large models (>1 GB), consider:
- **Lazy loading on first request** — but warm up before traffic.
- **Loading once, sharing across workers** — typically requires running a single-worker mode and using async for concurrency, not multiple workers per process.
- **Separate inference service** — your FastAPI app is just a client to a model server.

---

## Background tasks running for the lifetime of the app

Sometimes you want a background loop running continuously:

```python
import asyncio

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Start background task
    background_task = asyncio.create_task(periodic_health_check(app))

    yield

    # Stop on shutdown
    background_task.cancel()
    try:
        await background_task
    except asyncio.CancelledError:
        pass

async def periodic_health_check(app: FastAPI):
    while True:
        try:
            await asyncio.sleep(60)
            await check_dependencies(app)
        except asyncio.CancelledError:
            break
        except Exception:
            logger.exception("health check failed")
```

Use cases: heartbeat, cache refresh, metric flush, periodic cleanup.

For *durable* scheduled jobs, use a real scheduler (Celery beat, APScheduler) or a separate cron container — in-process tasks die with the worker.

---

## Initialization that can fail

If your startup fails (DB unreachable, env var missing), you want the app to crash, not start in a broken state:

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        app.state.db_pool = await asyncpg.create_pool(settings.database_url)
    except Exception as e:
        logger.error(f"Failed to connect to DB: {e}")
        raise    # crashes the app — Kubernetes / systemd will restart
    
    yield
    
    await app.state.db_pool.close()
```

Crashing on startup with a clear error is better than starting and serving 500s. Uvicorn / your orchestrator will handle the restart.

For dependencies that *should* be optional (e.g., a metrics server you'd rather not crash on), wrap differently:

```python
try:
    app.state.metrics = await connect_metrics_server()
except Exception:
    logger.warning("Metrics unavailable; continuing without them")
    app.state.metrics = None
```

Then your code checks `if app.state.metrics:`.

---

## Multiple resources with proper cleanup ordering

When you have many resources, an `AsyncExitStack` keeps cleanup tidy:

```python
from contextlib import AsyncExitStack, asynccontextmanager

@asynccontextmanager
async def lifespan(app: FastAPI):
    async with AsyncExitStack() as stack:
        # Resources entered in order; exited in reverse order automatically
        app.state.db_pool = await stack.enter_async_context(
            create_db_pool(settings.database_url)
        )
        app.state.http = await stack.enter_async_context(
            httpx.AsyncClient(timeout=httpx.Timeout(5.0))
        )
        app.state.cache = await stack.enter_async_context(
            redis.asyncio.from_url(settings.redis_url)
        )
        # If anything above this line raised, already-entered resources cleaned up
        yield
        # On exit, AsyncExitStack closes all in reverse order
```

This pattern is great when you have ~5+ resources to manage. For 1-2, the explicit form is fine.

---

## The deprecated way (don't use)

```python
# OLD (deprecated since 0.95+, removed in future)
@app.on_event("startup")
async def startup():
    app.state.db = await create_db()

@app.on_event("shutdown")
async def shutdown():
    await app.state.db.close()
```

Problems with `on_event`:
- Setup and teardown live in different places.
- No guarantee that what was set up gets cleaned up (decorator order is implicit).
- No try/finally semantics if startup partially succeeds.
- Doesn't compose with `AsyncExitStack`.

The lifespan context manager is strictly better. Migrate any old code.

---

## Lifespan and testing

For tests using `TestClient` (sync tests), the lifespan runs around `with TestClient(app):`:

```python
def test_health():
    with TestClient(app) as client:
        # Lifespan startup runs here
        response = client.get("/health")
        assert response.status_code == 200
    # Lifespan shutdown runs here
```

Without `with`, the lifespan doesn't run. So tests using `TestClient(app)` directly (not in a `with`) will fail if any endpoint relies on `app.state.X` being set up.

For async tests with `httpx.AsyncClient`:

```python
import asyncio
from httpx import AsyncClient, ASGITransport

async def test_health():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # No lifespan run by default!
        ...
```

`httpx.ASGITransport` doesn't run the lifespan. To run it, wrap with `lifespan` manually or use `LifespanManager` from `asgi-lifespan`:

```python
from asgi_lifespan import LifespanManager

async def test_health():
    async with LifespanManager(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/health")
```

For deeper testing patterns, see [`08-testing.md`](08-testing.md).

---

## A worked example: full-featured lifespan

A representative production setup:

```python
import asyncio
import logging
from contextlib import asynccontextmanager, AsyncExitStack
import asyncpg
import httpx
import redis.asyncio
import anthropic
from fastapi import FastAPI

from .config import Settings
from .background import periodic_cache_warmer

logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = Settings()
    logger.info("Starting app", extra={"env": settings.environment})

    async with AsyncExitStack() as stack:
        # Database pool
        try:
            app.state.db_pool = await asyncpg.create_pool(
                settings.database_url,
                min_size=settings.db_pool_min,
                max_size=settings.db_pool_max,
                command_timeout=10,
            )
            stack.push_async_callback(app.state.db_pool.close)
        except Exception as e:
            logger.error(f"DB pool creation failed: {e}")
            raise

        # HTTP client (for outbound calls)
        app.state.http = httpx.AsyncClient(
            timeout=httpx.Timeout(5.0, connect=2.0),
            limits=httpx.Limits(max_connections=200, max_keepalive_connections=50),
        )
        stack.push_async_callback(app.state.http.aclose)

        # Redis (cache + sessions)
        app.state.redis = await redis.asyncio.from_url(
            settings.redis_url,
            decode_responses=True,
            socket_timeout=1.0,
        )
        stack.push_async_callback(app.state.redis.aclose)

        # LLM client
        app.state.llm = anthropic.AsyncAnthropic(
            api_key=settings.llm_api_key.get_secret_value(),
            timeout=httpx.Timeout(8.0),
            max_retries=2,
        )

        # Background tasks
        cache_task = asyncio.create_task(periodic_cache_warmer(app))
        async def stop_cache_task():
            cache_task.cancel()
            try:
                await cache_task
            except asyncio.CancelledError:
                pass
        stack.push_async_callback(stop_cache_task)

        logger.info("App ready")
        yield
        logger.info("Shutting down")
    # AsyncExitStack closes everything in reverse order

app = FastAPI(lifespan=lifespan, title="MediBook Phone Assistant")
```

Things to notice:
- **Settings loaded once.**
- **Startup failures crash the app** (so the orchestrator restarts it).
- **`AsyncExitStack` ensures cleanup** even if a later setup step fails.
- **Background tasks managed explicitly** — created in startup, cancelled in shutdown.
- **Health-check-friendly** — the app isn't ready until the `yield`.

---

## Health checks

Most production apps need `/health` (process is alive) and `/ready` (process is ready to serve):

```python
@app.get("/health", include_in_schema=False)
async def health():
    """Liveness probe — process is responding."""
    return {"status": "ok"}

@app.get("/ready", include_in_schema=False)
async def ready(
    pool: Annotated[asyncpg.Pool, Depends(get_db_pool)],
    redis_client: Annotated[redis.asyncio.Redis, Depends(get_redis)],
):
    """Readiness probe — dependencies are up."""
    try:
        async with pool.acquire() as conn:
            await conn.fetchval("SELECT 1")
        await redis_client.ping()
    except Exception:
        raise HTTPException(503, "Not ready")
    return {"status": "ready"}
```

For Kubernetes, configure `livenessProbe` against `/health` and `readinessProbe` against `/ready`.

---

## Common pitfalls

### Forgetting `lifespan=lifespan` on the FastAPI() call

```python
@asynccontextmanager
async def lifespan(app):
    ...

app = FastAPI()    # lifespan never registered!
```

Easy to miss. Pass it.

### Setting up resources at module level instead of in lifespan

```python
# WRONG — runs at import time, before the event loop
db_pool = asyncio.run(create_pool(...))

# RIGHT — in lifespan
@asynccontextmanager
async def lifespan(app):
    app.state.db_pool = await create_pool(...)
    yield
```

Module-level setup creates the resource before the event loop starts (or in a transient loop), often causing weird "loop is closed" errors.

### Per-request resource creation

```python
@app.get("/x")
async def x():
    client = httpx.AsyncClient()    # new every request — wasteful
    response = await client.get(...)
    await client.aclose()
```

Use a long-lived client from `app.state` via dependency.

### Forgetting cleanup

```python
@asynccontextmanager
async def lifespan(app):
    app.state.client = httpx.AsyncClient()
    yield
    # forgot to close!
```

Symptoms: leaked connections, warnings on shutdown. Use `AsyncExitStack` or remember the close.

### Cleanup order matters

If `db_pool` depends on `redis` (somehow), close `db_pool` first. Reverse-order cleanup is the default — set up in the order resources depend on each other; tear down in reverse.

### Background tasks not cancelled on shutdown

```python
@asynccontextmanager
async def lifespan(app):
    asyncio.create_task(periodic_thing())    # forgotten reference
    yield
    # task lives on, may interfere with cleanup
```

Always store the task and cancel it explicitly. Or use a `TaskGroup` if 3.11+.

### Not handling lifespan failure in tests

If the lifespan raises during startup, tests using `TestClient(app)` without `with` may silently skip the lifespan — and tests "pass" while the app is broken. Always use the `with TestClient(app):` form.

---

## Interview-ready checklist

- [ ] You use the `@asynccontextmanager` lifespan, not the deprecated `@app.on_event`.
- [ ] You create long-lived resources at startup (DB pool, HTTP client, LLM client) and clean up at shutdown.
- [ ] You store resources on `app.state` and access them via dependencies.
- [ ] You can use `AsyncExitStack` for clean multi-resource setup/teardown.
- [ ] You crash on startup failures (don't start in a broken state).
- [ ] You provide `/health` (liveness) and `/ready` (readiness) endpoints.
- [ ] You know how to make the lifespan run in tests (`with TestClient(app):` or `LifespanManager`).
- [ ] You manage long-running background tasks within the lifespan.

---

**Next up:** [`08-testing.md`](08-testing.md) — TestClient, async tests, dependency overrides.
