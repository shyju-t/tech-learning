# 08 — Testing

**The 60-second version:** FastAPI ships `TestClient` (a sync HTTP client built on `httpx`) for endpoint tests. For async tests, use `httpx.AsyncClient` with `ASGITransport`. The killer feature is `app.dependency_overrides` — swap any dependency for a fake in tests, no monkeypatching required. Combine with pytest fixtures and you have a clean, fast test suite.

For broader testing patterns (mocking LLMs, async tests, eval-based testing), see [`../phone-assistant-interview/06-testing-ai-systems.md`](../phone-assistant-interview/06-testing-ai-systems.md). This file is FastAPI-specific.

---

## TestClient — the basics

```python
# test_basic.py
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

def test_root():
    response = client.get("/")
    assert response.status_code == 200
    assert response.json() == {"hello": "world"}

def test_create_patient():
    response = client.post(
        "/patients",
        json={"name": "Alice", "email": "alice@example.com"},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Alice"
    assert "id" in body
```

`TestClient` is a `requests`-style HTTP client that talks to your FastAPI app **in-process** (no network). It's synchronous, even for async endpoints — internally it bridges to the event loop.

Common methods:

```python
client.get("/path", headers={...}, params={...})
client.post("/path", json={...})
client.put("/path", json={...})
client.patch("/path", json={...})
client.delete("/path")
client.post("/upload", files={"file": open("...", "rb")})
client.post("/form", data={"key": "value"})    # form-encoded
```

The response object behaves like `requests.Response`:

```python
response.status_code
response.json()
response.text
response.headers
response.cookies
```

---

## Lifespan in tests

If your app has a `lifespan`, use `with TestClient(app):` so the lifespan runs:

```python
def test_with_lifespan():
    with TestClient(app) as client:
        # Lifespan startup runs here (DB pool created, etc.)
        response = client.get("/health")
        assert response.status_code == 200
    # Lifespan shutdown runs here
```

Without `with`, the lifespan **does not run** — endpoints depending on `app.state.X` will fail. For tests using fixtures, the canonical shape:

```python
import pytest

@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c

def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
```

---

## Dependency overrides

The killer feature. Swap any dependency for a test double:

```python
# In production:
async def get_db():
    return real_database()

@app.get("/patients/{p_id}")
async def get(p_id: str, db: Annotated[Database, Depends(get_db)]):
    return await db.get_patient(p_id)

# In tests:
class FakeDB:
    async def get_patient(self, p_id: str):
        if p_id == "P-1":
            return {"id": "P-1", "name": "Alice"}
        return None

def fake_get_db():
    return FakeDB()

@pytest.fixture
def client():
    app.dependency_overrides[get_db] = fake_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()    # important for test isolation

def test_get_patient(client):
    response = client.get("/patients/P-1")
    assert response.json()["name"] == "Alice"
```

The override replaces `get_db` *for this test*. Real production code doesn't change. After the test, `clear()` removes overrides so other tests aren't affected.

This is cleaner than monkeypatching because:
- The dependency itself defines the contract.
- Multiple tests can share the same fake.
- No reliance on import paths.
- Works for sub-dependencies too — overriding a dependency overrides anywhere it's used.

### Override with parametrized fakes

```python
def fake_get_db_with_data(data: dict):
    """Factory: returns a fake DB pre-loaded with `data`."""
    class _Fake:
        async def get_patient(self, p_id):
            return data.get(p_id)
    return lambda: _Fake()

def test_patient_found(client):
    app.dependency_overrides[get_db] = fake_get_db_with_data({"P-1": {"id": "P-1", "name": "Alice"}})
    response = client.get("/patients/P-1")
    assert response.status_code == 200

def test_patient_not_found(client):
    app.dependency_overrides[get_db] = fake_get_db_with_data({})
    response = client.get("/patients/P-999")
    assert response.status_code == 404
```

You build a small library of factories. Each test sets up exactly the fake it needs.

---

## Async tests with httpx.AsyncClient

For tests where the *test code* itself needs to be async (e.g., to inspect background work, or because your fixtures are async):

```python
import pytest
from httpx import AsyncClient, ASGITransport

@pytest.mark.asyncio
async def test_health():
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/health")
        assert response.status_code == 200
```

This works without lifespan — and that's a problem if your endpoint relies on `app.state`. Use `asgi-lifespan`:

```bash
pip install asgi-lifespan
```

```python
from asgi_lifespan import LifespanManager
from httpx import AsyncClient, ASGITransport

@pytest.fixture
async def async_client():
    async with LifespanManager(app):
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            yield client

@pytest.mark.asyncio
async def test_with_lifespan(async_client):
    response = await async_client.get("/health")
    assert response.status_code == 200
```

`LifespanManager` runs the lifespan around the test, the same way `with TestClient(app):` does for sync tests.

### When to use sync TestClient vs async AsyncClient

| Use case | Tool |
|----------|------|
| Most endpoint tests | `TestClient` (simpler) |
| Tests that need to await alongside the request | `AsyncClient` |
| Tests inspecting background tasks | `AsyncClient` |
| Tests reading from a real (test) DB asynchronously | `AsyncClient` |
| Quick smoke tests | `TestClient` |

For most tests, `TestClient` is fine even for async endpoints. Reach for `AsyncClient` when the test logic needs `await`.

---

## pytest fixtures for FastAPI

A typical test setup:

```python
# conftest.py
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from main import app
from .deps import get_db_pool

@pytest.fixture(scope="session")
def test_engine() -> AsyncEngine:
    return create_async_engine("postgresql+asyncpg://test:test@localhost/test")

@pytest.fixture
async def db(test_engine):
    """Per-test transaction; rolled back at the end."""
    async with test_engine.connect() as conn:
        async with conn.begin() as transaction:
            yield conn
            await transaction.rollback()

@pytest.fixture
def client(db):
    """TestClient with overridden DB."""
    async def fake_get_db_pool():
        return db
    app.dependency_overrides[get_db_pool] = fake_get_db_pool
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
```

The pattern:
- **Session-scoped engine** (created once per test run).
- **Per-test connection + transaction** (rolled back so tests are isolated).
- **TestClient with the test DB overridden in.**

Each test gets a clean DB state without truncating tables — much faster than recreating fixtures per test.

For very fast unit tests (no DB), use a fully fake `get_db_pool`:

```python
class InMemoryDB:
    def __init__(self):
        self.patients = {}
    async def get_patient(self, p_id):
        return self.patients.get(p_id)

@pytest.fixture
def client():
    app.dependency_overrides[get_db_pool] = lambda: InMemoryDB()
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
```

Faster, no real DB, sufficient for many tests.

---

## Testing auth-protected endpoints

```python
# Real auth dependency:
async def get_current_user(...) -> User: ...

# Fake user for tests:
def fake_get_current_user():
    return User(id="U-1", email="test@example.com", role="user")

def fake_get_admin_user():
    return User(id="U-1", email="admin@example.com", role="admin")

@pytest.fixture
def authenticated_client(client):
    """Client with a regular user logged in."""
    app.dependency_overrides[get_current_user] = fake_get_current_user
    yield client
    del app.dependency_overrides[get_current_user]

@pytest.fixture
def admin_client(client):
    """Client with an admin user logged in."""
    app.dependency_overrides[get_current_user] = fake_get_admin_user
    yield client
    del app.dependency_overrides[get_current_user]

def test_normal_user_cannot_delete(authenticated_client):
    response = authenticated_client.delete("/users/U-2")
    assert response.status_code == 403

def test_admin_can_delete(admin_client):
    response = admin_client.delete("/users/U-2")
    assert response.status_code == 200
```

Override the auth dependency, not the entire request. The dependency override is the single seam.

For testing the auth logic itself, test it as a unit (just call `get_current_user(token)` directly with a known token). That's separate from endpoint tests.

---

## Testing validation

422 errors are easy to test — Pydantic's structured detail makes assertions clean:

```python
def test_create_patient_missing_email(client):
    response = client.post("/patients", json={"name": "Alice"})
    assert response.status_code == 422
    body = response.json()
    # FastAPI's default shape:
    assert any(err["loc"] == ["body", "email"] for err in body["detail"])

def test_create_patient_invalid_email(client):
    response = client.post("/patients", json={"name": "Alice", "email": "not-an-email"})
    assert response.status_code == 422
```

If you've customized the 422 shape (file 06), assert against your custom shape:

```python
def test_create_patient_validation(client):
    response = client.post("/patients", json={"name": ""})
    assert response.status_code == 422
    body = response.json()
    assert body["error_code"] == "validation_error"
    assert any(e["field"] == "name" for e in body["errors"])
```

---

## Testing background tasks

`BackgroundTasks` (file 04) runs tasks after the response. To test them:

```python
sent_emails = []

async def fake_send_email(to: str):
    sent_emails.append(to)

@app.post("/welcome")
async def welcome(email: str, background_tasks: BackgroundTasks):
    background_tasks.add_task(fake_send_email, email)
    return {"status": "ok"}

def test_welcome_sends_email(client):
    sent_emails.clear()
    response = client.post("/welcome?email=alice@example.com")
    assert response.status_code == 200
    # TestClient runs background tasks synchronously after the response
    assert sent_emails == ["alice@example.com"]
```

`TestClient` actually waits for background tasks to finish before returning — convenient for tests. (In production they run after the response, async to the client.)

For mocking the email sender via dependencies (cleaner):

```python
async def get_email_sender() -> EmailSender:
    return real_sender

class FakeEmailSender:
    def __init__(self):
        self.sent = []
    async def send(self, to, subject, body):
        self.sent.append((to, subject, body))

def test_welcome():
    fake_sender = FakeEmailSender()
    app.dependency_overrides[get_email_sender] = lambda: fake_sender
    with TestClient(app) as client:
        response = client.post("/welcome?email=alice@example.com")
    assert fake_sender.sent[0][0] == "alice@example.com"
```

---

## Testing with mocked HTTP / LLM clients

For endpoints that call external APIs:

```python
from unittest.mock import AsyncMock

class FakeLLM:
    def __init__(self):
        self.queue = []
    def queue_response(self, text: str):
        self.queue.append(text)
    async def complete(self, prompt: str) -> str:
        return self.queue.pop(0)

@pytest.fixture
def fake_llm():
    return FakeLLM()

@pytest.fixture
def client(fake_llm):
    app.dependency_overrides[get_llm_client] = lambda: fake_llm
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()

def test_question_endpoint(client, fake_llm):
    fake_llm.queue_response("This is the answer.")
    response = client.post("/question", json={"text": "What is..."})
    assert response.json()["answer"] == "This is the answer."
```

For HTTP clients, libraries like `respx` (`httpx`) intercept at the wire level:

```python
import respx
import httpx

def test_external_api_call(client):
    with respx.mock:
        respx.get("https://api.example.com/data").mock(
            return_value=httpx.Response(200, json={"key": "value"})
        )
        response = client.get("/proxy")
        assert response.json() == {"key": "value"}
```

For deeper mocking patterns (LLM-specific, eval-based), see [`../phone-assistant-interview/06-testing-ai-systems.md`](../phone-assistant-interview/06-testing-ai-systems.md).

---

## Testing exceptions

You can assert on the response, not by catching the exception:

```python
def test_patient_not_found(client):
    response = client.get("/patients/P-DOES-NOT-EXIST")
    assert response.status_code == 404
    assert response.json()["error_code"] == "not_found"
```

`TestClient` doesn't propagate `HTTPException` — it's translated to the response, just like in production.

For *unhandled* exceptions (real bugs, 500s), `TestClient` does propagate them by default — useful for catching bugs in tests:

```python
def test_endpoint_doesnt_crash():
    response = client.get("/buggy-endpoint")
    # If the endpoint raises an uncaught exception, this raises here
    assert response.status_code == 200
```

To override and have it act like production (return 500), pass `raise_server_exceptions=False`:

```python
client = TestClient(app, raise_server_exceptions=False)
```

---

## Smoke tests vs unit tests vs integration tests

A pyramid for FastAPI testing:

### Unit tests
Test functions in isolation. No FastAPI involved. Fast, abundant.

```python
def test_calculate_age():
    assert calculate_age(date(1990, 1, 1), today=date(2026, 5, 6)) == 36
```

### Endpoint tests with mocked dependencies
Use `TestClient` with all external deps overridden. Test the endpoint's logic, not its dependencies.

```python
def test_create_patient_returns_201(client_with_fake_db):
    response = client_with_fake_db.post("/patients", json={...})
    assert response.status_code == 201
```

### Integration tests with real DB / Redis (testcontainers)
Run a real Postgres / Redis in Docker, real DB queries, real flow. Slower, fewer, but catch issues mocks don't.

```python
@pytest.fixture(scope="session")
def postgres_container():
    from testcontainers.postgres import PostgresContainer
    with PostgresContainer() as c:
        yield c

@pytest.fixture
async def real_db(postgres_container):
    pool = await asyncpg.create_pool(postgres_container.get_connection_url())
    yield pool
    await pool.close()
```

### End-to-end smoke tests
Hit a deployed staging environment. Few, slow, but catch real-deployment issues.

A 500-test suite typically: 80% unit, 15% endpoint with mocks, 4% integration, 1% smoke. Adjust to taste.

---

## A worked example: complete test setup

```python
# tests/conftest.py
import pytest
from fastapi.testclient import TestClient
from main import app
from main.deps import get_db_pool, get_current_user
from .fakes import FakeDB, FakeUser

@pytest.fixture
def fake_db():
    return FakeDB()

@pytest.fixture
def fake_user():
    return FakeUser(id="U-1", role="user")

@pytest.fixture
def fake_admin():
    return FakeUser(id="U-A", role="admin")

@pytest.fixture
def client(fake_db):
    app.dependency_overrides[get_db_pool] = lambda: fake_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()

@pytest.fixture
def auth_client(client, fake_user):
    app.dependency_overrides[get_current_user] = lambda: fake_user
    yield client
    del app.dependency_overrides[get_current_user]

@pytest.fixture
def admin_client(client, fake_admin):
    app.dependency_overrides[get_current_user] = lambda: fake_admin
    yield client
    del app.dependency_overrides[get_current_user]
```

```python
# tests/test_patients.py
def test_create_patient_unauth(client):
    response = client.post("/patients", json={"name": "A", "email": "a@b.com"})
    assert response.status_code == 401

def test_create_patient_auth(auth_client, fake_db):
    response = auth_client.post(
        "/patients",
        json={"name": "Alice", "email": "alice@example.com"},
    )
    assert response.status_code == 201
    assert len(fake_db.patients) == 1

def test_get_patient_not_found(auth_client):
    response = auth_client.get("/patients/P-DOES-NOT-EXIST")
    assert response.status_code == 404

def test_admin_can_delete(admin_client, fake_db):
    fake_db.patients["P-1"] = Patient(id="P-1", name="X", email="x@y.com")
    response = admin_client.delete("/patients/P-1")
    assert response.status_code == 204
    assert "P-1" not in fake_db.patients

def test_user_cannot_delete(auth_client):
    response = auth_client.delete("/patients/P-1")
    assert response.status_code == 403

@pytest.mark.parametrize("invalid_email", ["", "no-at", "@no-local", "spaces in@email.com"])
def test_create_patient_invalid_email(auth_client, invalid_email):
    response = auth_client.post(
        "/patients",
        json={"name": "Alice", "email": invalid_email},
    )
    assert response.status_code == 422
```

What this demonstrates:
- Composable fixtures (`client` → `auth_client` → `admin_client`).
- Override at the dependency level, not via monkeypatch.
- Each test is isolated — `dependency_overrides.clear()` between tests.
- Edge cases parametrized.
- Auth, validation, business logic all tested.

---

## Common pitfalls

### Forgetting `with TestClient(app):` for lifespan

If your endpoints depend on `app.state.X` (set in lifespan), tests that don't use `with` get cryptic errors. Always use the `with` form when lifespan matters.

### Not clearing `dependency_overrides`

```python
def test_one(client):
    app.dependency_overrides[X] = fake_x
    # ... test ...
    # Forgot to clear!

def test_two(client):
    # X is still overridden — test isolation broken
```

Fixture cleanup (with `yield` and `.clear()`) prevents this. Always go through fixtures.

### Testing private internal logic via the API

If your business logic has bugs, find them via unit tests on the logic itself, not via 100 endpoint tests. Endpoints test integration; unit tests test logic.

### Not testing failure paths

Most teams test the happy path. Test failure paths too — 404, 403, 422, 409. They're often where bugs hide.

### Tests that depend on order

Each test should be independent. Don't rely on `test_one` running before `test_two`. Pytest doesn't guarantee order.

### Slow test suite

If your test suite is slow (>30s for 100 tests), check:
- Are you creating real DB connections per test? Use a session-scoped engine + per-test transaction.
- Are you running real network calls? Mock them.
- Are you using real LLM calls? Mock them.

A 100-test suite should be under 10 seconds for unit + endpoint tests. If it's not, you're testing too much real infrastructure.

### Forgetting `httpx.AsyncClient` doesn't run lifespan by default

For async tests, wrap with `LifespanManager`. Otherwise, lifespan-dependent tests silently break.

---

## Interview-ready checklist

- [ ] You can write tests with `TestClient` for sync test code.
- [ ] You know to use `with TestClient(app):` to run the lifespan.
- [ ] You can override dependencies via `app.dependency_overrides`.
- [ ] You compose fixtures (basic client → authenticated client → admin client).
- [ ] You test auth, validation, and business logic separately.
- [ ] You use parametrize for edge cases.
- [ ] You know `httpx.AsyncClient` is the async path, with `LifespanManager` for lifespan.
- [ ] You can assert on response status, body, headers without catching exceptions.
- [ ] Your test suite runs fast (no real network, no real DB except in integration tests).

---

**Next up:** [`09-streaming-and-websockets.md`](09-streaming-and-websockets.md) — SSE, JSON Lines (new in 0.135+), binary streaming, and websockets.
