# 11 — Pitfalls and Recent Changes

**The 60-second version:** This is the "things that bite" file. Common FastAPI mistakes (sync I/O in async, body-in-middleware, dependency overrides leaking between tests, missing response models) plus the *recent* breaking changes (lifespan vs on_event, `pattern=` vs `regex=`, Pydantic v1 deprecation, strict Content-Type default in v0.130+). If you have a legacy app, this is your migration cheatsheet.

---

## The "things that bite" list

### 1. Blocking I/O inside `async def`

```python
@app.get("/x")
async def x():
    response = requests.get(url)    # WRONG — blocks the event loop
```

The most common production performance bug. Fix by using async libraries (`httpx.AsyncClient`, `asyncpg`) or `await asyncio.to_thread(...)` for sync calls. See [`04-async-and-concurrency.md`](04-async-and-concurrency.md).

### 2. Per-request HTTP client / DB connection construction

```python
@app.get("/x")
async def x():
    async with httpx.AsyncClient() as client:    # new client per request
        ...
```

Massive overhead. Set up clients in lifespan, store on `app.state`, expose via dependency. See [`07-lifespan-and-resources.md`](07-lifespan-and-resources.md).

### 3. Mutating `app.dependency_overrides` without cleanup

```python
def test_one():
    app.dependency_overrides[get_db] = fake_db    # never cleared!
    # ...

def test_two():
    # get_db is still overridden — test isolation broken
```

Use a fixture:

```python
@pytest.fixture
def client():
    app.dependency_overrides[get_db] = fake_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
```

### 4. Reading the request body in middleware

```python
@app.middleware("http")
async def my_mw(request, call_next):
    body = await request.body()    # consumes it
    # ...
    response = await call_next(request)    # endpoint sees empty body!
```

Either don't read it in middleware, or use a dependency on the endpoint, or use Starlette's body re-injection patterns (fragile). For HMAC verification, do it in the endpoint via a dep. See [`05-middleware-and-security.md`](05-middleware-and-security.md).

### 5. Missing `response_model` on responses

```python
@app.get("/me")
async def me():
    return user_with_password_hash    # WHOOPS — leaks password
```

Always declare `response_model`. It strips fields and generates OpenAPI doc.

### 6. Same model for input and output

```python
class Patient(BaseModel):
    id: str | None = None    # set on output, optional on input
    name: str
    password: str            # input only — leaks if used as response
```

Two models. Always.

### 7. Forgetting `with TestClient(app):` for lifespan

Tests using `TestClient(app)` directly skip the lifespan. Endpoints relying on `app.state.X` get cryptic errors.

```python
with TestClient(app) as client:    # lifespan runs around this block
    ...
```

### 8. Using `Optional[X]` (or `X | None`) without realizing it's required

```python
class A(BaseModel):
    x: int | None    # REQUIRED — caller must explicitly pass (even None)
    y: int | None = None    # optional, defaults to None
```

The default is what makes a field optional, not the type. Same in Pydantic ([`../pydantic-deep-dive/10-pitfalls-and-migration.md`](../pydantic-deep-dive/10-pitfalls-and-migration.md)).

### 9. Returning a dict when `response_model` requires a model

```python
class PatientResponse(BaseModel):
    id: str
    name: str
    email: str

@app.get("/x", response_model=PatientResponse)
def x() -> dict:
    return {"id": "P-1", "name": "Alice"}    # missing email!
# At runtime: 500 ResponseValidationError
```

Either return the right shape or relax the model.

### 10. Calling the dep function instead of passing it

```python
@app.get("/me")
async def me(user: User = Depends(get_current_user())):    # WRONG — calls it once at definition
    ...
```

`Depends(get_current_user)`, not `Depends(get_current_user())`.

### 11. Trying to use `Depends` for module-level constants

```python
async def get_settings():
    return Settings()

@app.get("/x")
async def x(settings: Annotated[Settings, Depends(get_settings)]):
    ...
```

Works but creates `Settings` per-request. Use `lru_cache`:

```python
@lru_cache(maxsize=1)
def get_settings():
    return Settings()
```

### 12. CORS with `allow_origins=["*"]` and `allow_credentials=True`

Browsers reject this combination. List explicit origins when you need credentials.

### 13. No `--proxy-headers` when behind a load balancer

```python
request.client.host    # returns the LB's IP, not the real client
```

Run with `uvicorn --proxy-headers --forwarded-allow-ips="..."` to read `X-Forwarded-For` from trusted proxies.

### 14. Sync `time.sleep()` instead of `await asyncio.sleep()`

Same as blocking I/O. Blocks the entire event loop.

### 15. Forgetting to `await` an async function

```python
result = some_async_func()    # coroutine, not run
result = await some_async_func()    # right
```

Linter usually catches this. Read your warnings.

### 16. Catching `Exception` too broadly in business logic

```python
try:
    await do_thing()
except Exception:
    return {"error": "..."}    # hides bugs
```

Be specific. Let the exception handler turn unhandled exceptions into 500s with logging.

### 17. Heavy work in `__init__` of a dependency class

```python
class Service:
    def __init__(self):
        self.model = load_huge_model()    # runs per request!
```

Heavy init goes in lifespan. The dep just exposes the loaded resource.

### 18. Leaking PII / secrets in logs

```python
logger.info(f"processing patient {patient.email}: {patient.medical_history}")
```

Healthcare logs end up in log aggregators. Hash IDs, exclude PII fields, log sparingly. See [`../phone-assistant-interview/05-scheduling-domain-primitives.md`](../phone-assistant-interview/05-scheduling-domain-primitives.md) for the regulatory angle.

### 19. Background tasks for things that need durability

```python
background_tasks.add_task(send_critical_email, ...)
```

`BackgroundTasks` is in-process. If the worker dies, the task is lost. For "must complete" work, use a real task queue (Celery, RQ, Dramatiq, ARQ).

### 20. No timeout on external calls

Every `await client.get(...)`, `await llm.complete(...)`, `await db.fetch(...)` should have a timeout. Without one, slow upstream becomes hung downstream.

```python
async with asyncio.timeout(5.0):
    result = await external_call()
```

---

## Recent breaking changes (chronologically)

A timeline of major FastAPI changes that affect upgrade paths.

### v0.95+ (April 2023): Lifespan replaces `@app.on_event`

**Old:**
```python
@app.on_event("startup")
async def startup(): ...

@app.on_event("shutdown")
async def shutdown(): ...
```

**New:**
```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    # startup
    yield
    # shutdown

app = FastAPI(lifespan=lifespan)
```

`@app.on_event` is deprecated and will be removed. Migrate. See [`07-lifespan-and-resources.md`](07-lifespan-and-resources.md).

### v0.100+ (July 2023): Pydantic v2 required

FastAPI 0.100 dropped Pydantic v1. Migration path:
1. Upgrade Pydantic models to v2 (see [`../pydantic-deep-dive/10-pitfalls-and-migration.md`](../pydantic-deep-dive/10-pitfalls-and-migration.md)).
2. Update FastAPI to >= 0.100.

The full v1→v2 cheatsheet is in the Pydantic deep-dive. The most-felt FastAPI-side changes:
- `Config` class → `model_config = ConfigDict(...)`.
- `parse_obj()` → `model_validate()`.
- `dict()` → `model_dump()`.
- `regex=` → `pattern=` (in `Field`, `Query`, `Path`, `Body`).
- `from_orm()` → `model_validate(obj, from_attributes=True)`.
- Validators: `@validator` → `@field_validator`; `@root_validator` → `@model_validator`.

### v0.110+: `regex=` removed in Query/Path

`Query(regex=r"...")` and `Path(regex=r"...")` are gone. Use `pattern=` everywhere:

```python
# OLD (removed)
limit: Annotated[str, Query(regex=r"^\d+$")] = "20"

# NEW
limit: Annotated[str, Query(pattern=r"^\d+$")] = "20"
```

Search-and-replace in your codebase.

### v0.115+: `Annotated` is the recommended dependency syntax

Both syntaxes work, but `Annotated` is now the documented preferred form:

```python
# OLD (still works)
async def x(user: User = Depends(get_current_user)):
    ...

# NEW (preferred)
async def x(user: Annotated[User, Depends(get_current_user)]):
    ...
```

The benefit: type checkers see `User` as the type, ignore the dependency wiring. Composes better with `Annotated[T, Field(), Depends(...)]` chains. Consistent with Pydantic's modern style.

### v0.130+ (early 2026): Strict Content-Type checking by default

JSON request bodies now require `Content-Type: application/json`. Requests with missing or wrong content type are rejected.

To opt out (for legacy clients that don't send the header):

```python
# App-wide
app = FastAPI(strict_content_type=False)

# Per-route
@app.post("/legacy", strict_content_type=False)
async def legacy(body: dict):
    ...
```

If you suddenly see 415 errors on previously-working endpoints after upgrading, this is why. Either fix the clients (preferred) or opt out at the route level (temporary).

### v0.135+: Streaming JSON Lines and binary via `yield`

You can now `yield` from a path operation to stream:

```python
from typing import AsyncIterator

@app.get("/items")
async def stream_items() -> AsyncIterator[Item]:
    async for item in db.iter_items():
        yield item
```

Each yielded item becomes a JSON line. Content-Type: `application/x-ndjson`. See [`09-streaming-and-websockets.md`](09-streaming-and-websockets.md).

### v0.136+ (April 2026): Python 3.14 support, Python 3.8 removed

FastAPI 0.136+ supports Python 3.14. Python 3.8 is no longer supported (you'd be using a 5+ year-old Python anyway).

For new projects in 2026: target Python 3.12 or 3.13 unless you have a reason to be on 3.14 already.

---

## Migration cheatsheets

### `@app.on_event` → lifespan

```python
# BEFORE
@app.on_event("startup")
async def startup():
    app.state.db = await create_pool(...)

@app.on_event("shutdown")
async def shutdown():
    await app.state.db.close()

# AFTER
from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.db = await create_pool(...)
    yield
    await app.state.db.close()

app = FastAPI(lifespan=lifespan)
```

### Pydantic v1 → v2 (FastAPI-relevant changes)

| v1 | v2 |
|----|----|
| `class Config: orm_mode = True` | `model_config = ConfigDict(from_attributes=True)` |
| `class Config: extra = "forbid"` | `model_config = ConfigDict(extra="forbid")` |
| `class Config: allow_population_by_field_name = True` | `model_config = ConfigDict(populate_by_name=True)` |
| `Field(..., regex="...")` | `Field(..., pattern="...")` |
| `Field(..., max_items=10)` | `Field(..., max_length=10)` (for list/set) |
| `@validator("x")` | `@field_validator("x")` + `@classmethod` below |
| `@root_validator` | `@model_validator(mode="after")` |
| `instance.dict()` | `instance.model_dump()` |
| `instance.json()` | `instance.model_dump_json()` |
| `Model.parse_obj(d)` | `Model.model_validate(d)` |
| `Model.parse_raw(b)` | `Model.model_validate_json(b)` |
| `Model.from_orm(obj)` | `Model.model_validate(obj, from_attributes=True)` |
| `pip install fastapi[all]` | now installs Pydantic v2 unconditionally |

For more, see [`../pydantic-deep-dive/10-pitfalls-and-migration.md`](../pydantic-deep-dive/10-pitfalls-and-migration.md). Or run `bump-pydantic` for automated migration.

### `Query(regex=...)` → `Query(pattern=...)`

```python
# BEFORE
@app.get("/x")
def x(q: str = Query(regex=r"^\d+$")):
    ...

# AFTER
@app.get("/x")
def x(q: Annotated[str, Query(pattern=r"^\d+$")]):
    ...
```

(Migration is also a good time to switch to `Annotated`.)

### Dependency: implicit-default → `Annotated`

```python
# BEFORE
async def x(user: User = Depends(get_current_user)):
    ...

# AFTER
async def x(user: Annotated[User, Depends(get_current_user)]):
    ...
```

Both styles still work. Modern code uses `Annotated`.

### Strict Content-Type: handling the v0.130 break

Symptoms after upgrading:
- `415 Unsupported Media Type` on POST endpoints.
- Tests pass, real clients fail.

Diagnosis: check `Content-Type` header on requests. If it's `text/plain`, missing, or anything other than `application/json`, the request is rejected.

Fix:
1. **Best**: fix the clients to send `Content-Type: application/json`.
2. **Temporary**: `app = FastAPI(strict_content_type=False)` to opt out app-wide.
3. **Per-endpoint**: `@app.post("/x", strict_content_type=False)` for specific legacy routes.

Do (1) where possible. (2) and (3) accumulate as tech debt — they exist to ease the migration.

---

## Things to never do

- **Never** use `@app.on_event` in new code. (Deprecated.)
- **Never** mix `regex=` and `pattern=` in the same codebase. Migrate fully.
- **Never** use Pydantic v1 syntax in new code. v2 only.
- **Never** put blocking I/O in `async def`.
- **Never** construct DB connections / HTTP clients per request.
- **Never** trust `X-Forwarded-For` without `--forwarded-allow-ips`.
- **Never** have `allow_origins=["*"]` with `allow_credentials=True`.
- **Never** ship `/docs` enabled in production unless deliberate.
- **Never** log raw PII or secrets.
- **Never** rely on `BackgroundTasks` for durable work.
- **Never** call the dependency function: `Depends(fn())` is wrong; `Depends(fn)` is right.
- **Never** keep a TestClient outside of a `with` block if your app has lifespan.

---

## Things to internalize

The Production-FastAPI mental shortcuts:

- **`async def` is the default.** Sync only when you have a reason.
- **One model for input, another for output.** Always.
- **`response_model` on every route.**
- **Heavy resources go in lifespan.** Per-request work goes in dependencies.
- **`Depends` for per-route concerns; middleware for cross-cutting.**
- **Dependencies override cleanly in tests.**
- **Streaming for unbounded output, regular response for bounded.**
- **Errors raise; handlers translate.**

---

## Debugging by category

When something's wrong, the symptoms point to the layer:

| Symptom | Likely layer |
|---------|--------------|
| 422 with weird `loc` paths | Pydantic validation; check the model |
| 500 with `ResponseValidationError` | Your code returns wrong shape; check `response_model` |
| Endpoint hangs | Blocking I/O in `async def` (most common) |
| All requests slow under load | Threadpool exhaustion (sync endpoints) or DB pool exhaustion |
| OpenAPI doc missing fields | Field has no annotation, or `response_model` is `dict` |
| 415 Unsupported Media Type | Strict content-type check; client sending wrong header |
| Auth dependency loops | Sub-dependencies have a cycle |
| Test affects another test | Forgot to clear `app.dependency_overrides` |
| Dependency runs multiple times per request | Different dep functions; FastAPI only caches by function identity |
| Background task not running | TestClient runs them; production runs them async — check the env |
| Resources not cleaned up on shutdown | Lifespan or AsyncExitStack issue; check ordering |

When in doubt: check the `request.state` (was the middleware ran?), add a `print()` in the dep function (was it called?), check `/openapi.json` (does FastAPI see your route the way you expect?).

---

## Interview-ready checklist

- [ ] You can articulate the v0.95 lifespan migration and why.
- [ ] You can articulate the v0.100 Pydantic v2 break.
- [ ] You know `regex=` is gone, `pattern=` is the replacement.
- [ ] You know `strict_content_type=False` is the v0.130 opt-out.
- [ ] You know the canonical pitfalls: blocking I/O in async, per-request clients, missing response models, mutable test overrides.
- [ ] You can write a checklist of production-readiness for a new FastAPI app.
- [ ] You can debug a 422 / 500 / hung-request by category.

---

## Wrap-up of the tutorial

You've now seen FastAPI from mental model through production hygiene. The core idea is simple: **type-hint-driven endpoints, Pydantic validation, dependency injection, async-native concurrency**. Everything else is in service of those four ideas.

The single most-leverage move from here: take a real codebase, identify each endpoint's request/response models, dependencies, error paths, and lifespan resources. Refactor toward the patterns from this tutorial. The refactor surfaces the *gaps* — places where the codebase is mixing concerns or skipping good patterns — and makes the code base measurably better.

Good luck.
