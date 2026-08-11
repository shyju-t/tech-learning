# 04 — Async and Concurrency

**The 60-second version:** FastAPI is async-native. `async def` endpoints run on the event loop; plain `def` endpoints run on a threadpool. Mixing the two is fine — but doing blocking I/O inside an `async def` is the #1 production performance bug. Pick `async def` whenever your endpoint awaits anything; pick `def` only for purely synchronous code.

For the broader async mental model, see [`../phone-assistant-interview/02-async-and-streaming-patterns.md`](../phone-assistant-interview/02-async-and-streaming-patterns.md). This file is FastAPI-specific.

---

## How FastAPI runs your code

When a request hits an endpoint, FastAPI looks at whether it's `async def` or `def`:

| Endpoint shape | Where it runs | Concurrency model |
|----------------|--------------|-------------------|
| `async def f(...)` | Directly on the event loop | Cooperative — must `await` to yield |
| `def f(...)` | On a threadpool (via `run_in_threadpool`) | Preemptive — can do blocking work |

This matters because:

- **Async endpoints** can serve thousands of concurrent requests on a single worker (each request's I/O wait is handled cooperatively).
- **Sync endpoints** are limited by threadpool size (default ~40 threads).
- **Async endpoints with blocking calls** block the *entire* event loop — every other request hangs.

So the rule:
- **`async def` is the default.** Use it for anything that awaits.
- **`def` is acceptable** if your code is genuinely synchronous and CPU-bound or uses non-async libraries.
- **Never mix** — i.e., don't do blocking I/O inside `async def`.

---

## The "blocking inside async" footgun

The single most common production bug:

```python
import requests

@app.get("/external")
async def external():
    response = requests.get("https://api.example.com/data")    # BLOCKS THE LOOP
    return response.json()
```

`requests.get` is synchronous — it blocks the calling thread (which is the event loop's only thread!) for the entire HTTP call. While that one request is waiting, *every other request* on this worker is stuck.

Fix: use an async HTTP client.

```python
import httpx

@app.get("/external")
async def external():
    async with httpx.AsyncClient() as client:
        response = await client.get("https://api.example.com/data")
    return response.json()
```

In production, you'd reuse a long-lived `httpx.AsyncClient` instance via lifespan + `Depends` — see [`07-lifespan-and-resources.md`](07-lifespan-and-resources.md).

### Other libraries to watch out for

| Sync library | Async equivalent |
|--------------|-------------------|
| `requests` | `httpx.AsyncClient` |
| `psycopg2` | `asyncpg`, `psycopg3` (async mode) |
| `redis` (sync) | `redis.asyncio.Redis` |
| `boto3` | `aioboto3` |
| `pymongo` | `motor` |
| `time.sleep()` | `await asyncio.sleep()` |
| `open(...).read()` | `aiofiles.open(...)` (or accept it; reading a config file once is fine) |

When you can't avoid sync code in async context, wrap it:

```python
import asyncio

@app.get("/legacy")
async def legacy():
    result = await asyncio.to_thread(some_sync_function, arg1, arg2)
    return result
```

`asyncio.to_thread` (3.9+) runs the sync function in a thread, freeing the event loop. Useful for occasional sync calls; for high-traffic paths, switch to a real async library.

---

## Choosing `async def` vs `def`

The decision tree:

```
Does your endpoint await anything (DB, HTTP, etc.)?
├── Yes → async def
└── No → does it do CPU work or call sync libraries?
        ├── CPU work → def is fine, but consider extracting to a worker
        └── Sync I/O → def is fine, runs in threadpool
```

Examples:

```python
# Pure sync — def is fine
@app.get("/now")
def now() -> dict:
    return {"now": datetime.now(UTC).isoformat()}

# Sync I/O via legacy library — def, runs in threadpool
@app.get("/from-legacy-db")
def from_legacy(db: Annotated[LegacySyncDB, Depends(get_legacy_db)]):
    return db.fetch_all()

# Async I/O — async def
@app.get("/from-async-db")
async def from_async(db: Annotated[AsyncDB, Depends(get_async_db)]):
    return await db.fetch_all()

# Mixed — async def + asyncio.to_thread for the sync part
@app.post("/process")
async def process(file: UploadFile):
    content = await file.read()
    result = await asyncio.to_thread(cpu_heavy_processing, content)
    await store_result(result)    # async DB
    return {"ok": True}
```

When in doubt: **prefer `async def`**. The cost of an unnecessary async function is tiny; the cost of accidentally blocking the loop is huge.

---

## Threadpool sizing

By default, FastAPI runs sync endpoints on Starlette's threadpool. The default size is **40 threads** (as of recent Starlette versions). If you have many sync endpoints handling slow I/O, the threadpool becomes a bottleneck.

To change it:

```python
import anyio
from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(app: FastAPI):
    limiter = anyio.to_thread.current_default_thread_limiter()
    limiter.total_tokens = 100    # raise the limit
    yield

app = FastAPI(lifespan=lifespan)
```

Or use `asyncio.to_thread` with your own custom executor for full control.

Most apps don't need to tune this. If you're seeing threadpool exhaustion (requests piling up, p99 latency spiking under load), it's a signal to migrate sync endpoints to async.

---

## Background tasks

For "do this after responding" work — sending an email, kicking off a long process — FastAPI has `BackgroundTasks`:

```python
from fastapi import BackgroundTasks

@app.post("/welcome")
async def welcome(
    email: str,
    background_tasks: BackgroundTasks,
):
    background_tasks.add_task(send_welcome_email, email)
    return {"status": "ok"}
```

The endpoint returns immediately; `send_welcome_email` runs after the response is sent. The function can be sync or async — FastAPI handles it correctly.

**Caveats:**
- Background tasks run *in-process*. If the worker dies, the task is lost.
- They block worker shutdown until done.
- Not a real task queue — use Celery / RQ / Dramatiq / ARQ for jobs that must complete or retry.

Use background tasks for:
- Fast, fire-and-forget side effects (logging, metrics, cache invalidation).
- One-shot notifications where loss is acceptable.

Use a real task queue for:
- Anything that must complete (sending an email, processing an order).
- Anything that needs retry / scheduling.
- Long-running tasks (>10 seconds).

---

## Concurrent calls from one endpoint

If your endpoint needs to call multiple external services, do it concurrently:

```python
import asyncio

@app.get("/dashboard")
async def dashboard(user: Annotated[User, Depends(get_current_user)]):
    appointments, billing, notifications = await asyncio.gather(
        fetch_appointments(user.id),
        fetch_billing(user.id),
        fetch_notifications(user.id),
    )
    return {
        "appointments": appointments,
        "billing": billing,
        "notifications": notifications,
    }
```

`asyncio.gather` runs them in parallel — total latency = max of the three, not sum. For 3 calls × 200ms each, that's 200ms instead of 600ms. Big win.

If any one fails, `gather` cancels the rest and raises by default. To get all results regardless:

```python
results = await asyncio.gather(
    fetch_appointments(...), fetch_billing(...), fetch_notifications(...),
    return_exceptions=True,
)
for r in results:
    if isinstance(r, Exception):
        # handle each independently
        ...
```

For 3.11+, prefer `asyncio.TaskGroup` for cleaner structured concurrency:

```python
async with asyncio.TaskGroup() as tg:
    appointments_task = tg.create_task(fetch_appointments(user.id))
    billing_task = tg.create_task(fetch_billing(user.id))
# After the with block, all tasks are done
appointments = appointments_task.result()
billing = billing_task.result()
```

If any task raises, the others are cancelled and the exception propagates.

---

## Timeouts

Every external call should have a timeout. Without one, a hung upstream blocks your endpoint indefinitely.

```python
import asyncio

@app.get("/slow-thing")
async def slow_thing():
    try:
        async with asyncio.timeout(5.0):
            result = await external_api.call()
    except TimeoutError:
        raise HTTPException(504, "Upstream timeout")
    return result
```

`asyncio.timeout(seconds)` (Python 3.11+) is the modern syntax. For earlier Python, use `asyncio.wait_for(coro, timeout=5.0)`.

`httpx.AsyncClient` has its own per-request timeout:

```python
async with httpx.AsyncClient(timeout=httpx.Timeout(5.0)) as client:
    response = await client.get(url)
```

Different timeouts for connect vs read vs write are configurable in `httpx.Timeout`. Default to a tight timeout (a few seconds) and tune up only when needed.

---

## Cancellation

When a client disconnects mid-request, FastAPI cancels the in-flight task. Your endpoint receives `asyncio.CancelledError` at its next `await` point.

```python
@app.get("/long-thing")
async def long_thing():
    try:
        result = await long_running_call()
    except asyncio.CancelledError:
        # cleanup if needed
        await release_resources()
        raise
    return result
```

For most endpoints you don't need to handle this — the default propagation does the right thing. But if you have side effects (DB writes, external calls), you may need cleanup.

To check if the client disconnected explicitly:

```python
from fastapi import Request

@app.get("/check")
async def check(request: Request):
    while True:
        if await request.is_disconnected():
            break
        ...
```

Useful for long-polling or SSE endpoints.

---

## Async dependencies

Dependencies (file 03) work the same way — `async def` deps run on the loop, `def` deps run on the threadpool:

```python
async def get_db_async() -> AsyncDB:
    ...    # awaits internally

def get_legacy_db_sync() -> LegacyDB:
    ...    # blocking
```

Both are fine. FastAPI handles them correctly. The general rule still applies: don't do blocking I/O inside `async def` deps.

---

## Streaming responses

FastAPI's `StreamingResponse` works with both sync and async generators:

```python
from fastapi.responses import StreamingResponse

@app.get("/stream-async")
async def stream_async():
    async def generator():
        for i in range(100):
            await asyncio.sleep(0.01)
            yield f"data: {i}\n\n".encode()
    return StreamingResponse(generator(), media_type="text/event-stream")

@app.get("/stream-sync")
def stream_sync():
    def generator():
        for i in range(100):
            time.sleep(0.01)    # OK in a sync endpoint
            yield f"data: {i}\n\n".encode()
    return StreamingResponse(generator(), media_type="text/event-stream")
```

For deeper streaming patterns (SSE, JSON Lines, websockets), see [`09-streaming-and-websockets.md`](09-streaming-and-websockets.md).

---

## A worked example: an async-correct endpoint

A real-feeling endpoint that does it all right:

```python
import asyncio
import httpx
from typing import Annotated
from fastapi import APIRouter, HTTPException, Depends

router = APIRouter()

# Long-lived async client, set up in lifespan, exposed via dependency:
async def get_http_client(request: Request) -> httpx.AsyncClient:
    return request.app.state.http_client

# The endpoint:
@router.get("/patient-summary/{patient_id}")
async def patient_summary(
    patient_id: str,
    db: Annotated[AsyncDB, Depends(get_db)],
    http: Annotated[httpx.AsyncClient, Depends(get_http_client)],
    user: Annotated[User, Depends(get_current_user)],
) -> dict:
    # Authorization
    if not user.can_view_patient(patient_id):
        raise HTTPException(403)

    # Fan out three concurrent calls
    try:
        async with asyncio.timeout(5.0):
            patient, appointments, ehr_data = await asyncio.gather(
                db.get_patient(patient_id),
                db.list_appointments(patient_id, limit=10),
                http.get(f"https://ehr.example/api/patients/{patient_id}"),
            )
    except TimeoutError:
        raise HTTPException(504, "Timeout fetching patient summary")
    except httpx.HTTPError as e:
        raise HTTPException(502, f"Upstream error: {e}")

    if patient is None:
        raise HTTPException(404, "Patient not found")

    return {
        "patient": patient,
        "appointments": appointments,
        "ehr": ehr_data.json(),
    }
```

What's idiomatic:
- `async def` everything.
- Long-lived HTTP client from `app.state` via dependency.
- Concurrent fan-out with `asyncio.gather`.
- Outer timeout via `asyncio.timeout`.
- Specific exception types caught (timeout vs upstream error vs not found).
- 502 / 504 used correctly for upstream issues vs 5xx blanket.

---

## Common pitfalls

### `time.sleep` in async code

```python
@app.get("/wait")
async def wait():
    time.sleep(2)        # WRONG — blocks the loop for 2 seconds
    await asyncio.sleep(2)    # right
    return {"done": True}
```

If you see `time.sleep`, `requests.get`, sync DB calls, or sync file I/O in an `async def`, it's a bug.

### Forgetting to `await`

```python
@app.get("/x")
async def x():
    result = some_async_func()    # WRONG — never executed
    result = await some_async_func()    # right
```

Pyright / mypy catches this. So does the runtime warning. But it still happens, especially in complex code.

### Spawning tasks and dropping the reference

```python
@app.post("/process")
async def process():
    asyncio.create_task(slow_background_thing())    # task may be GC'd
    return {"started": True}
```

Use `BackgroundTasks` (proper FastAPI mechanism) or store the task somewhere (in `app.state`) — but generally for "fire and forget" within FastAPI, use `BackgroundTasks`.

### Mixing async and threadpool deps unintentionally

```python
def get_legacy() -> LegacyDB:
    return create_legacy_connection()    # blocking

@app.get("/x")
async def x(legacy: Annotated[LegacyDB, Depends(get_legacy)]):
    # legacy was created on the threadpool — fine
    # but now we're in an async context and using a sync DB:
    return legacy.query("...")    # BLOCKS the event loop
```

The dependency is fine in either context, but using a sync object inside async still blocks. Either move the use into `asyncio.to_thread`, or migrate to an async DB library.

### Per-request HTTP client construction

```python
@app.get("/x")
async def x():
    async with httpx.AsyncClient() as client:    # new client per request
        response = await client.get("...")
```

This works but is wasteful — TCP connection pool isn't reused. For high traffic, create one client at startup and reuse:

```python
@asynccontextmanager
async def lifespan(app):
    app.state.http = httpx.AsyncClient(timeout=httpx.Timeout(5.0))
    yield
    await app.state.http.aclose()
```

### Long-running async work without timeout

Every external call should have a timeout. Always.

### Misusing `BackgroundTasks` for things that need durability

`BackgroundTasks` runs in-process, not durably. If you need "send this email no matter what," use Celery / RQ / Dramatiq.

---

## When to drop down to raw asyncio

For most FastAPI apps, you don't need to think about asyncio internals — `async def`, `await`, `gather`, and `timeout` cover 95%. You'd reach for raw asyncio when:

- Building a streaming endpoint with backpressure (`asyncio.Queue`).
- Handling websocket connections that fan out internally.
- Coordinating multiple concurrent operations with complex error handling.
- Implementing custom cancellation flows.

When you do, the patterns from [`../phone-assistant-interview/02-async-and-streaming-patterns.md`](../phone-assistant-interview/02-async-and-streaming-patterns.md) apply.

---

## Interview-ready checklist

- [ ] You can articulate why `async def` is the default for endpoints.
- [ ] You can name 3 sync libraries and their async equivalents.
- [ ] You wrap sync calls in `asyncio.to_thread()` when you can't avoid them inside async.
- [ ] You use `asyncio.gather` for concurrent independent calls.
- [ ] You use `asyncio.timeout()` for every external call.
- [ ] You know `BackgroundTasks` is in-process, not durable.
- [ ] You don't construct HTTP clients per request.
- [ ] You handle `asyncio.CancelledError` only when you have side effects to clean up.

---

**Next up:** [`05-middleware-and-security.md`](05-middleware-and-security.md) — request lifecycle, CORS, auth, and custom middleware.
