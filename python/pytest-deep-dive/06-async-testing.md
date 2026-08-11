# 06 — Async Testing

**The 60-second version:** `pytest-asyncio` adds async support to pytest. Mark async tests with `@pytest.mark.asyncio` (or set `asyncio_mode = "auto"` in config). Async fixtures use `@pytest_asyncio.fixture`. Use `httpx.AsyncClient` for FastAPI tests; pair with `LifespanManager` if you need the app's lifespan to run. **[8.4+]** async tests without a plugin now *fail* (not silently skip).

---

## Setup

```bash
pip install pytest-asyncio
```

In `pyproject.toml`:

```toml
[tool.pytest.ini_options]
asyncio_mode = "auto"    # treat all async test functions as async tests
```

Without `asyncio_mode = "auto"`, you must mark each test:

```python
import pytest

@pytest.mark.asyncio
async def test_x():
    result = await some_async_func()
    assert result == "ok"
```

With `auto` mode:

```python
async def test_x():    # no marker needed
    result = await some_async_func()
    assert result == "ok"
```

`auto` is the modern preference for codebases that are async-heavy.

---

## **[8.4+] Behavior change**

Before pytest 8.4: async test functions without `pytest-asyncio` were silently skipped (with a warning).

In 8.4+: they *fail* with a clear error. You must install and configure `pytest-asyncio` (or `anyio`).

This is a good change — silent skips were a real bug.

---

## Basic async tests

```python
import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_basic():
    result = await some_async_func()
    assert result == "expected"


@pytest.mark.asyncio
async def test_with_concurrency():
    results = await asyncio.gather(
        fetch("url1"),
        fetch("url2"),
    )
    assert len(results) == 2
```

Just `await` whatever you need. The same `assert`, `pytest.raises`, etc. work.

---

## Async fixtures

```python
import pytest_asyncio

@pytest_asyncio.fixture
async def db_connection():
    conn = await create_async_connection()
    try:
        yield conn
    finally:
        await conn.close()


@pytest.mark.asyncio
async def test_query(db_connection):
    result = await db_connection.execute("SELECT 1")
    assert result == 1
```

The fixture function is async; uses `@pytest_asyncio.fixture` (not `@pytest.fixture`). The yielded value goes to the test.

For `asyncio_mode = "auto"`, you can use `@pytest.fixture`:

```python
@pytest.fixture
async def db_connection():
    conn = await create_async_connection()
    try:
        yield conn
    finally:
        await conn.close()
```

Auto mode treats async fixtures as async automatically.

### Scope considerations

```python
@pytest_asyncio.fixture(scope="session")
async def db_engine():
    engine = await create_async_engine(...)
    yield engine
    await engine.dispose()
```

Session-scoped async fixtures work but each scope has its own event loop unless you configure shared loop scope.

```toml
[tool.pytest.ini_options]
asyncio_mode = "auto"
asyncio_default_fixture_loop_scope = "session"   # share event loop across session
```

For long-lived resources (DB engines, HTTP clients), session-scoped + shared loop is the right pattern.

---

## Testing FastAPI async endpoints

```python
import pytest
from httpx import AsyncClient, ASGITransport
from asgi_lifespan import LifespanManager
from myapp import app


@pytest_asyncio.fixture
async def client():
    async with LifespanManager(app):
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as c:
            yield c


@pytest.mark.asyncio
async def test_health(client):
    response = await client.get("/health")
    assert response.status_code == 200
```

Things to know:
- **`AsyncClient` with `ASGITransport`**: talks to your FastAPI app in-process, no network.
- **`LifespanManager`**: runs the app's `lifespan` context manager — needed if your endpoints depend on `app.state.X`.
- For sync tests, use `TestClient` (simpler) — see [`../fastapi-deep-dive/08-testing.md`](../fastapi-deep-dive/08-testing.md).

For async-side patterns specific to FastAPI: dependency overrides, mocked LLMs, etc., see the FastAPI tutorial.

---

## Async mocking

### `AsyncMock`

```python
from unittest.mock import AsyncMock

@pytest.mark.asyncio
async def test_with_async_mock():
    mock = AsyncMock(return_value={"x": 1})
    
    result = await mock("arg")
    
    assert result == {"x": 1}
    mock.assert_awaited_once_with("arg")
```

`AsyncMock` is awaitable; `await mock()` returns the configured `return_value`.

### `mocker.patch` with async

```python
@pytest.mark.asyncio
async def test_with_patched_async(mocker):
    mock_fetch = mocker.patch(
        "myapp.client.fetch",
        new_callable=AsyncMock,
        return_value={"x": 1},
    )
    
    result = await my_async_function()
    
    assert result == "ok"
    mock_fetch.assert_awaited_once()
```

For pytest-mock 3.6+, the cleaner form:

```python
@pytest.mark.asyncio
async def test_x(mocker):
    mock_fetch = mocker.patch("myapp.client.fetch", AsyncMock(return_value={"x": 1}))
    ...
```

---

## Common async fixtures

### Async DB session (SQLAlchemy)

```python
@pytest_asyncio.fixture(scope="session")
async def async_engine():
    engine = create_async_engine(TEST_DB_URL)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest_asyncio.fixture
async def async_session(async_engine):
    async with async_engine.connect() as connection:
        async with connection.begin() as transaction:
            session = AsyncSession(bind=connection, expire_on_commit=False)
            try:
                yield session
            finally:
                await session.close()
                await transaction.rollback()
```

Per-test transaction; rolled back at end. Same pattern as sync, with `async with` and `await`.

For deeper SQLAlchemy patterns: [`../sqlalchemy-deep-dive/11-testing.md`](../sqlalchemy-deep-dive/11-testing.md).

### Async HTTP client (long-lived)

```python
@pytest_asyncio.fixture(scope="session")
async def async_http_client():
    async with httpx.AsyncClient(timeout=httpx.Timeout(5.0)) as client:
        yield client


@pytest.mark.asyncio
async def test_external_call(async_http_client, respx_mock):
    respx_mock.get("https://api.example.com/x").mock(
        return_value=httpx.Response(200, json={"x": 1})
    )
    response = await async_http_client.get("https://api.example.com/x")
    assert response.json() == {"x": 1}
```

Reusable across tests within the same async loop.

---

## Concurrent async tests

```python
@pytest.mark.asyncio
async def test_concurrent_creation(client):
    """Three concurrent users created — verify uniqueness constraint."""
    
    async def create_user(email):
        return await client.post("/users", json={"email": email})
    
    responses = await asyncio.gather(
        create_user("alice@example.com"),
        create_user("bob@example.com"),
        create_user("charlie@example.com"),
    )
    
    assert all(r.status_code == 201 for r in responses)


@pytest.mark.asyncio
async def test_concurrent_duplicate(client):
    """Two simultaneous create-user with same email — only one succeeds."""
    async def create_user(email):
        try:
            return await client.post("/users", json={"email": email})
        except Exception as e:
            return e
    
    results = await asyncio.gather(
        create_user("dup@example.com"),
        create_user("dup@example.com"),
        return_exceptions=True,
    )
    
    success_count = sum(1 for r in results if hasattr(r, "status_code") and r.status_code == 201)
    assert success_count == 1
```

`asyncio.gather` lets you run truly concurrent operations within a test. Useful for testing race conditions, locking, idempotency.

---

## Timeout for async tests

```python
@pytest.mark.asyncio
@pytest.mark.timeout(5)    # via pytest-timeout plugin
async def test_with_timeout():
    await some_potentially_slow_thing()
```

Or per-call:

```python
@pytest.mark.asyncio
async def test_x():
    async with asyncio.timeout(5):    # Python 3.11+
        result = await something()
```

For tests that hang: a timeout is essential. Without one, a deadlocked test holds the runner indefinitely.

---

## Anyio mode (alternative to pytest-asyncio)

```bash
pip install anyio[trio]
```

```toml
[tool.pytest.ini_options]
anyio_backends = ["asyncio", "trio"]
```

`anyio` lets you write tests once that run against both `asyncio` and `trio`. Useful for libraries that support both. For application code, `pytest-asyncio` is fine.

---

## A complete async test file

```python
# test_user_api.py
import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from asgi_lifespan import LifespanManager
from sqlalchemy.ext.asyncio import AsyncSession

from myapp import app
from myapp.deps import get_session


@pytest_asyncio.fixture
async def async_session(async_engine):
    async with async_engine.connect() as connection:
        async with connection.begin() as transaction:
            session = AsyncSession(bind=connection, expire_on_commit=False)
            try:
                yield session
            finally:
                await session.close()
                await transaction.rollback()


@pytest_asyncio.fixture
async def client(async_session):
    async def override_get_session():
        yield async_session
    
    app.dependency_overrides[get_session] = override_get_session
    
    async with LifespanManager(app):
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as c:
            yield c
    
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_create_user(client):
    response = await client.post("/users", json={
        "email": "alice@example.com",
        "name": "Alice",
    })
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "alice@example.com"
    assert "id" in body


@pytest.mark.asyncio
async def test_get_user_not_found(client):
    response = await client.get("/users/99999")
    assert response.status_code == 404


@pytest.mark.asyncio
@pytest.mark.parametrize("invalid_email", [
    "",
    "no-at",
    "@example.com",
    "alice@",
])
async def test_invalid_email_rejected(client, invalid_email):
    response = await client.post("/users", json={
        "email": invalid_email,
        "name": "Alice",
    })
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_concurrent_create_same_email(client):
    """Two simultaneous creates with same email — only one succeeds."""
    
    async def create():
        return await client.post("/users", json={
            "email": "dup@example.com",
            "name": "X",
        })
    
    results = await asyncio.gather(create(), create(), return_exceptions=True)
    successes = sum(1 for r in results if hasattr(r, "status_code") and r.status_code == 201)
    assert successes == 1
```

This is a real-world async test file:
- Per-test DB transaction.
- FastAPI client wired to the test session.
- Dependency overrides cleared between tests.
- Parametrize for invalid input cases.
- Concurrent test for race conditions.

---

## Common pitfalls

### Forgetting `@pytest.mark.asyncio` (without auto mode)

```python
async def test_x():
    await something()
```

In pytest 8.4+: this fails with a clear error. Before: silently skipped.

Either set `asyncio_mode = "auto"` or add the marker.

### Mixing sync and async in fixtures

```python
@pytest.fixture
async def session():
    sync_session = sync_create_session()    # sync inside async
    yield sync_session
```

The fixture is async but does sync work. Either make the work async or the fixture sync.

### Wrong fixture decorator

```python
@pytest.fixture    # without auto mode, this is sync
async def db_session():    # but the body is async
    ...
```

Use `@pytest_asyncio.fixture` for async fixtures (in non-auto mode), or set `asyncio_mode = "auto"`.

### Forgetting `LifespanManager`

```python
@pytest_asyncio.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app)) as c:
        yield c
```

If your endpoints depend on `app.state.engine` (set in lifespan), this fails — lifespan didn't run. Wrap with `LifespanManager`:

```python
async with LifespanManager(app):
    async with AsyncClient(...) as c:
        yield c
```

### `time.sleep` in async tests

```python
async def test_x():
    time.sleep(1)    # blocks the event loop!
```

Use `await asyncio.sleep(1)`. Same rule as application code.

### Sharing async sessions across tests

If a fixture is module-scoped and your tests do `await session.commit()` — that change is visible across tests. Not isolated.

For DB sessions: function-scoped with rollback.

### Event loop closure issues

```python
@pytest_asyncio.fixture(scope="session")
async def big_thing():
    ...

@pytest.fixture(scope="session")
def small_thing():
    ...
```

Mixing session-scoped fixtures of different types (some async, some sync) can produce "event loop is closed" errors at the end of the session.

Fix: configure shared loop scope (`asyncio_default_fixture_loop_scope = "session"`).

---

## Interview-ready checklist

- [ ] You can write async tests with `@pytest.mark.asyncio` or `asyncio_mode = "auto"`.
- [ ] You can write async fixtures with `@pytest_asyncio.fixture`.
- [ ] You know to use `LifespanManager` for FastAPI tests that depend on lifespan.
- [ ] You can use `AsyncClient` with `ASGITransport` for in-process FastAPI testing.
- [ ] You can mock async functions with `AsyncMock`.
- [ ] You can write per-test transaction fixtures for async SQLAlchemy.
- [ ] You know pytest 8.4+ fails on async tests without a plugin.
- [ ] You don't use `time.sleep` in async tests.

---

**Next up:** [`07-configuration.md`](07-configuration.md) — `pyproject.toml`, `conftest.py`, `addopts`.
