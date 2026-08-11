# 03 — Dependencies

**The 60-second version:** `Depends(...)` is FastAPI's dependency-injection system. It plumbs values into endpoints — auth context, DB connections, settings, query-derived values — declaratively. Dependencies can have sub-dependencies, run setup/teardown via `yield`, be overridden in tests, and be applied at the route, router, or app level. Mastering this is what separates "scripts in FastAPI" from "production FastAPI."

---

## What problem dependencies solve

Without dependencies, every endpoint that needs auth, DB access, or settings would copy this:

```python
@app.get("/me")
async def me(authorization: str = Header()):
    user = await verify_token(authorization)        # 1. parse + verify token
    if not user:
        raise HTTPException(401)                    # 2. handle missing/bad
    return user

@app.get("/profile")
async def profile(authorization: str = Header()):
    user = await verify_token(authorization)        # same 4 lines
    if not user:
        raise HTTPException(401)
    ...
```

Two endpoints, eight lines of boilerplate per. Now multiply by 50 endpoints. The fix is *one dependency*:

```python
async def get_current_user(authorization: Annotated[str, Header()]) -> User:
    user = await verify_token(authorization)
    if not user:
        raise HTTPException(401)
    return user

@app.get("/me")
async def me(user: Annotated[User, Depends(get_current_user)]):
    return user

@app.get("/profile")
async def profile(user: Annotated[User, Depends(get_current_user)]):
    ...
```

The dependency runs before the endpoint, returns its value, and FastAPI binds it to the parameter. Failures (raising `HTTPException`) short-circuit the request.

---

## The basics

```python
from typing import Annotated
from fastapi import Depends

def common_pagination(limit: int = 20, offset: int = 0) -> dict:
    return {"limit": limit, "offset": offset}

@app.get("/items")
async def list_items(pagination: Annotated[dict, Depends(common_pagination)]):
    # pagination is {"limit": ..., "offset": ...}
    ...
```

Things to notice:

1. **The dependency itself is a function.** It can take its own parameters (parsed from the request the same way endpoint parameters are: query, path, header, body, sub-dependencies).
2. **Whatever the dependency returns becomes the parameter value.**
3. **`Annotated[T, Depends(fn)]`** is the modern syntax (since v0.95+); `param: T = Depends(fn)` is the old way that still works.

### Dependencies can be classes too

```python
class CommonPagination:
    def __init__(self, limit: int = 20, offset: int = 0):
        self.limit = limit
        self.offset = offset

@app.get("/items")
async def list_items(pagination: Annotated[CommonPagination, Depends()]):
    pagination.limit
```

When a class is the dependency, `Depends()` (with no argument) uses the class itself as the callable. Class deps are useful when the dependency has multiple methods or related state.

---

## Sub-dependencies

A dependency can use other dependencies:

```python
async def get_db():
    async with database.transaction() as db:
        yield db

async def get_current_user(
    authorization: Annotated[str, Header()],
    db: Annotated[Database, Depends(get_db)],
) -> User:
    user = await db.find_user_by_token(authorization)
    if user is None:
        raise HTTPException(401)
    return user

@app.get("/me")
async def me(user: Annotated[User, Depends(get_current_user)]):
    return user
```

`get_current_user` depends on `get_db`. FastAPI resolves the chain: `get_db` runs first, gives a `Database`, which is passed to `get_current_user`, which gives a `User`, which is passed to the endpoint.

Sub-dependencies let you compose: `get_admin_user` could depend on `get_current_user` and add an additional check.

```python
async def get_admin_user(
    user: Annotated[User, Depends(get_current_user)],
) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Admin only")
    return user

@app.delete("/users/{user_id}")
async def delete_user(
    user_id: str,
    admin: Annotated[User, Depends(get_admin_user)],
):
    ...
```

Reusable, composable, declarative. This is the pattern.

---

## `yield`-style dependencies (setup + teardown)

For dependencies with cleanup — DB sessions, file handles, locks:

```python
async def get_db():
    async with create_db_session() as db:
        yield db
        # If the endpoint succeeded, transaction commits (depending on session)
    # On exit, the async context manager runs cleanup

async def get_request_id():
    request_id = str(uuid4())
    set_log_context(request_id=request_id)
    yield request_id
    clear_log_context()
```

The pattern:
1. Code before `yield` runs as setup.
2. The yielded value is the dependency's result.
3. Code after `yield` runs as teardown — *after* the endpoint completes (success or failure).

If the endpoint raises, the teardown still runs. This makes `yield` dependencies the right pattern for resource lifecycle.

### Exception handling in yield deps

```python
async def get_db():
    db = await create_session()
    try:
        yield db
        await db.commit()
    except Exception:
        await db.rollback()
        raise
    finally:
        await db.close()
```

Want commit on success, rollback on failure, always close. Standard transactional pattern.

---

## Path-level vs router-level vs app-level dependencies

Apply a dependency to many routes at once:

### Per-route (the basic form)

```python
@app.get("/me", dependencies=[Depends(get_current_user)])
async def me():
    ...
```

The dependency runs but its return value isn't passed to the endpoint. Useful for "side-effect" dependencies — auth checks, rate limits — where you don't need the value but need the check.

### Per-router

```python
admin_router = APIRouter(prefix="/admin", dependencies=[Depends(get_admin_user)])

@admin_router.get("/dashboard")
async def dashboard():
    ...

@admin_router.delete("/users/{user_id}")
async def delete_user(user_id: str):
    ...

app.include_router(admin_router)
```

Every route in `admin_router` runs `get_admin_user` first. Forgetting to add the auth check is no longer possible.

### Per-app

```python
app = FastAPI(dependencies=[Depends(check_app_key)])
```

Every route runs `check_app_key`. Use sparingly — it makes the dependency invisible at the call site.

---

## Caching dependencies within a request

By default, if a dependency is referenced multiple times in a single request, it's only called *once*. Subsequent references get the cached value.

```python
async def get_settings():
    print("loading settings")
    return Settings()

async def get_db(settings: Annotated[Settings, Depends(get_settings)]):
    return create_db(settings)

async def get_user(
    settings: Annotated[Settings, Depends(get_settings)],
    db: Annotated[Database, Depends(get_db)],
):
    ...

@app.get("/x")
async def x(
    user: Annotated[User, Depends(get_user)],
    db: Annotated[Database, Depends(get_db)],
):
    ...
```

Even though `get_settings` is referenced via `get_db`, `get_user`, and indirectly through both, it runs *once* per request. Same for `get_db`. This caching is *per-request* — across requests, dependencies run fresh.

To disable caching for a specific dependency:

```python
@app.get("/x")
async def x(
    user: Annotated[User, Depends(get_user, use_cache=False)],
):
    ...
```

`use_cache=False` forces the dependency to run every time, even within the same request. Rarely needed.

---

## Dependency overrides (for testing)

The killer feature for testing: you can swap a real dependency with a fake one in tests.

```python
# In production code:
async def get_db():
    return real_database()

@app.get("/x")
async def x(db: Annotated[Database, Depends(get_db)]):
    return await db.fetch_all()

# In tests:
def fake_db():
    return FakeDatabase()

app.dependency_overrides[get_db] = fake_db

# Now every request to the app uses fake_db instead.
# After the test:
app.dependency_overrides.clear()
```

Use this in pytest fixtures (see [`08-testing.md`](08-testing.md)). It's the cleanest way to inject test doubles without monkeypatching.

---

## A typical "auth" dependency tree

A real example showing how dependencies compose:

```python
from fastapi import HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

bearer = HTTPBearer()

# Layer 1: extract the token
async def get_token(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(bearer)],
) -> str:
    return credentials.credentials

# Layer 2: verify and load the user
async def get_current_user(
    token: Annotated[str, Depends(get_token)],
    db: Annotated[Database, Depends(get_db)],
) -> User:
    payload = decode_jwt(token)
    if payload is None:
        raise HTTPException(401, "Invalid token")
    user = await db.find_user(payload["sub"])
    if user is None:
        raise HTTPException(401, "User not found")
    return user

# Layer 3a: require admin
async def get_admin_user(
    user: Annotated[User, Depends(get_current_user)],
) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Admin only")
    return user

# Layer 3b: require feature flag
def require_feature(flag: str):
    async def _check(
        user: Annotated[User, Depends(get_current_user)],
        settings: Annotated[Settings, Depends(get_settings)],
    ) -> None:
        if flag not in settings.enabled_features_for(user):
            raise HTTPException(403, f"Feature {flag} not enabled")
    return _check

# Use:
@app.get("/me", response_model=UserResponse)
async def me(user: Annotated[User, Depends(get_current_user)]):
    return user

@app.delete("/users/{u}", dependencies=[Depends(get_admin_user)])
async def delete_user(u: str): ...

@app.post("/beta/x", dependencies=[Depends(require_feature("beta_feature_x"))])
async def beta(): ...
```

The pattern: small, composable dependencies, each with one job. The endpoint signatures stay clean.

### Parametrized dependencies

The `require_feature` example above is a *dependency factory* — a function that returns a dependency. Useful when the dependency needs configuration:

```python
def require_role(role: str):
    async def _check(
        user: Annotated[User, Depends(get_current_user)],
    ) -> None:
        if user.role != role:
            raise HTTPException(403)
    return _check

@app.get("/admin", dependencies=[Depends(require_role("admin"))])
def admin_only(): ...
```

Each call to `require_role(...)` produces a new dependency — they're all cached separately within a request.

---

## Global dependencies via `app.state`

For *request-independent* shared resources (DB pool, LLM client), don't use `Depends`. Put them on `app.state` in the lifespan:

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.db_pool = await create_pool(...)
    yield
    await app.state.db_pool.close()

# In a dependency:
async def get_db_pool(request: Request) -> Pool:
    return request.app.state.db_pool

# Or directly:
@app.get("/x")
async def x(request: Request):
    pool = request.app.state.db_pool
    ...
```

The `app.state` namespace is accessible via `request.app.state` from anywhere. Use a thin dependency to wrap it for testability:

```python
async def get_db_pool(request: Request) -> Pool:
    return request.app.state.db_pool

@app.get("/x")
async def x(pool: Annotated[Pool, Depends(get_db_pool)]):
    ...
```

Now in tests you can override `get_db_pool` to return a fake pool.

For deeper lifespan patterns, see [`07-lifespan-and-resources.md`](07-lifespan-and-resources.md).

---

## Common dependency patterns by concern

A small library of "things you'll write" examples:

### Settings

```python
@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()

@app.get("/health")
def health(settings: Annotated[Settings, Depends(get_settings)]):
    return {"env": settings.environment}
```

### Authentication

```python
async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(HTTPBearer())],
    db: Annotated[Database, Depends(get_db)],
) -> User:
    user = await verify_and_load_user(credentials.credentials, db)
    if not user:
        raise HTTPException(401)
    return user
```

### Authorization (role-based)

```python
def require_role(role: str):
    async def _check(user: Annotated[User, Depends(get_current_user)]):
        if role not in user.roles:
            raise HTTPException(403)
    return _check

@app.delete("/users/{u}", dependencies=[Depends(require_role("admin"))])
async def delete(u: str): ...
```

### Database session per request

```python
async def get_db_session():
    async with create_session() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
```

### Rate limiting (simplified)

```python
import time

async def rate_limit(
    request: Request,
    user: Annotated[User, Depends(get_current_user)],
    redis: Annotated[Redis, Depends(get_redis)],
):
    key = f"rate:{user.id}:{int(time.time() // 60)}"
    count = await redis.incr(key)
    await redis.expire(key, 60)
    if count > 60:
        raise HTTPException(429, "Rate limit exceeded")

@app.post("/expensive", dependencies=[Depends(rate_limit)])
async def expensive_endpoint(): ...
```

### Request ID for tracing

```python
import uuid
from contextvars import ContextVar

request_id_ctx: ContextVar[str] = ContextVar("request_id", default="")

async def request_id_dep(request: Request) -> str:
    rid = request.headers.get("X-Request-Id") or str(uuid.uuid4())
    request_id_ctx.set(rid)
    return rid

# Apply to all routes:
app = FastAPI(dependencies=[Depends(request_id_dep)])
```

Now any logger anywhere in the request can read `request_id_ctx.get()` for the current request's ID. For deeper observability patterns, see [`10-production.md`](10-production.md).

### Pagination

```python
class Pagination(BaseModel):
    limit: int = Field(default=20, gt=0, le=100)
    offset: int = Field(default=0, ge=0)

@app.get("/items")
async def list_items(p: Annotated[Pagination, Depends()]):
    return await db.list_items(limit=p.limit, offset=p.offset)
```

The Pydantic model itself becomes the dependency — FastAPI sees the model has parsable types and parses query params into it.

---

## Common pitfalls

### Forgetting `Annotated` (still works but old style)

```python
# OLD (works, but dated)
async def me(user: User = Depends(get_current_user)):
    ...

# NEW (preferred)
async def me(user: Annotated[User, Depends(get_current_user)]):
    ...
```

The `Annotated` form composes better with type checkers and is the documented current pattern.

### Calling the dependency function instead of passing it

```python
# WRONG — calls the function!
async def me(user: User = Depends(get_current_user())):
    ...

# RIGHT — passes the function
async def me(user: User = Depends(get_current_user)):
    ...
```

`Depends(fn)`, not `Depends(fn())`. The exception is dependency factories — there you call once to get the dependency: `Depends(require_role("admin"))`.

### Forgetting `yield` cleanup runs even on errors

```python
async def get_lock():
    lock = acquire_lock()
    yield lock
    release_lock(lock)    # runs even if endpoint raises
```

If you want different cleanup for success vs failure, use try/except/finally inside.

### Sharing mutable state between requests

```python
shared_cache = {}    # at module level

async def get_data():
    return shared_cache    # SAME instance every request!

@app.post("/store")
async def store(data: Data, cache: Annotated[dict, Depends(get_data)]):
    cache[data.key] = data.value    # leaks across requests
```

Don't do this. Either put the shared state in `app.state` (and acknowledge it's shared), or scope it per-request.

### Heavy work in dependency functions

```python
async def get_user(db: Annotated[Database, Depends(get_db)]):
    return await db.fetch_full_user_profile_with_history(...)    # slow
```

If the endpoint doesn't need the full profile, this is wasted work — and it runs before the endpoint, blocking it. Either make the dependency cheap or make the endpoint fetch what it actually needs.

### Sub-dependencies that re-do work

```python
async def get_user_a(db): ...
async def get_user_b(db): ...    # both fetch the user

# An endpoint that needs both:
async def x(
    a: Annotated[User, Depends(get_user_a)],
    b: Annotated[User, Depends(get_user_b)],
):
    ...
```

These are *different* dependencies, so they're not de-duplicated by FastAPI's caching. Both run, both fetch. Fix by making one depend on the other:

```python
async def get_user_a(db): ...
async def get_user_b(user: Annotated[User, Depends(get_user_a)], ...):
    ...    # reuses user_a's result via cache
```

### Using `Depends()` for things that should be in `lifespan`

A DB connection pool should live for the whole app lifecycle, not be acquired per request. Use `lifespan` to create the pool at startup and store on `app.state`. Then use a *small* dependency to expose it per request.

---

## When NOT to use Depends

- **Pure request data parsing** — use `Annotated[T, Path/Query/Header/Body(...)]` directly. `Depends` is for *derived* values.
- **Static module-level imports** — if you need a logger or constant, just import it.
- **Very simple inline logic** — if the dependency is one line, sometimes it's clearer to just inline it once.

---

## Interview-ready checklist

- [ ] You can write a dependency function and use it via `Annotated[T, Depends(fn)]`.
- [ ] You know dependencies can be classes, functions, or factories.
- [ ] You use `yield`-style dependencies for resources that need cleanup.
- [ ] You can compose dependencies (sub-dependencies) for layered concerns like auth.
- [ ] You can apply dependencies at the route, router, or app level.
- [ ] You know the per-request cache: a dependency runs once per request even if referenced many times.
- [ ] You can override dependencies for testing via `app.dependency_overrides`.
- [ ] You know to put long-lived resources in `lifespan` + `app.state`, not in `Depends`.

---

**Next up:** [`04-async-and-concurrency.md`](04-async-and-concurrency.md) — `async def` vs `def`, the threadpool, and when each runs.
