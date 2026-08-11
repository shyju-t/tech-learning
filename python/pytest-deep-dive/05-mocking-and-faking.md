# 05 — Mocking and Faking

**The 60-second version:** pytest's built-in `monkeypatch` fixture handles env vars and attribute patches with auto-cleanup. For mocking objects, use `pytest-mock` (which wraps `unittest.mock`). The choice between **mocks** (record calls), **fakes** (alternative implementations), and **dependency injection** (just pass a different object) is the key design decision. Inject when you can; mock when you must; fake when you need behavior but not real I/O.

---

## The three approaches: mock vs fake vs inject

### Mock — replace with a recording object

```python
from unittest.mock import Mock

mock_db = Mock()
mock_db.fetch.return_value = [1, 2, 3]

result = mock_db.fetch("query")
assert result == [1, 2, 3]
assert mock_db.fetch.called
mock_db.fetch.assert_called_with("query")
```

Mock objects record every call. Cheap to set up. But they don't enforce a real interface — typos pass silently.

### Fake — an alternative implementation

```python
class FakeDB:
    def __init__(self):
        self.users = {}
    
    def add_user(self, user):
        self.users[user.id] = user
    
    def get_user(self, user_id):
        return self.users.get(user_id)
```

A real class with simplified behavior (in-memory dict instead of DB). Behaves like the real thing for the operations tests need.

### Dependency injection — just pass a different object

```python
class UserService:
    def __init__(self, db):
        self.db = db
    
    def create_user(self, email):
        ...

# In tests:
def test_create_user(in_memory_db):
    service = UserService(in_memory_db)
    user = service.create_user("a@b.com")
    assert user.email == "a@b.com"
```

The service takes its dependencies as parameters. In tests, you pass test doubles directly. No mocking needed.

### Decision matrix

| Use case | Approach |
|----------|----------|
| External service (HTTP, LLM, payment) | **Fake** or **mock** |
| Database in unit tests | **Fake** (in-memory) or DB+rollback |
| Database in integration tests | Real DB with cleanup |
| Time / clock | **Inject** a clock; or **fake** with `freezegun` |
| Filesystem | **Fake** with `tmp_path` |
| Random number generators | **Inject** seed |
| Simple boundaries | **Inject** dependency |
| Complex boundaries with many calls | **Fake** |
| Quick verification of "X was called" | **Mock** |

The general rule: **inject > fake > mock**. Each step up the ladder is more flexible and brittler.

---

## `monkeypatch` — pytest's built-in patching

```python
def test_with_env(monkeypatch):
    monkeypatch.setenv("API_KEY", "test-key")
    monkeypatch.setattr("myapp.module.constant", "test-value")
    monkeypatch.setattr(myapp.module, "constant", "test-value")    # also works
    monkeypatch.delattr("myapp.module.something", raising=False)
    monkeypatch.delenv("UNWANTED_VAR", raising=False)
    
    # All patches are auto-undone at end of test
```

`monkeypatch` is a fixture; auto-cleanup. Use for:
- Environment variables.
- Module-level constants.
- Method replacements.

```python
def test_function_with_patched_dep(monkeypatch):
    def fake_fetch(url):
        return {"status": "ok"}
    
    monkeypatch.setattr("myapp.client.fetch", fake_fetch)
    
    # Code that calls myapp.client.fetch now gets fake_fetch
    result = my_function()
    assert result == "ok"
```

The pattern: replace the function in the module where it's *looked up*. If `myapp.handler` does `from myapp.client import fetch`, you may need to patch `myapp.handler.fetch`, not `myapp.client.fetch`.

### The `where to patch` rule

```python
# myapp/client.py
def fetch(url):
    return ...

# myapp/handler.py
from myapp.client import fetch    # imported at module load

def handle():
    return fetch("...")    # uses myapp.handler.fetch (a copy of the reference)
```

To patch what `handle` uses:

```python
# WRONG — patches the original, but handler already has its own reference
monkeypatch.setattr("myapp.client.fetch", fake)

# RIGHT — patches what handler imported
monkeypatch.setattr("myapp.handler.fetch", fake)
```

This is the most common mocking gotcha. Always patch where the function is *used*, not where it's *defined*.

---

## `pytest-mock` — the `mocker` fixture

```bash
pip install pytest-mock
```

```python
def test_with_mock(mocker):
    mock_fetch = mocker.patch("myapp.handler.fetch")
    mock_fetch.return_value = {"status": "ok"}
    
    result = my_function()
    
    assert result == "ok"
    mock_fetch.assert_called_once_with("expected-url")
```

`mocker.patch` is a thin wrapper around `unittest.mock.patch` that works as a fixture (auto-cleanup, no decorator stacking).

Common operations:

```python
# Patch a function/method
mocker.patch("myapp.handler.fetch", return_value={"x": 1})

# Patch with a side_effect (function that runs when called)
mocker.patch("myapp.handler.fetch", side_effect=lambda url: {"url": url})

# Patch with a list of return values (one per call)
mocker.patch("myapp.handler.fetch", side_effect=[{"x": 1}, {"x": 2}])

# Raise an exception when called
mocker.patch("myapp.handler.fetch", side_effect=ConnectionError("oops"))

# Patch an attribute
mocker.patch.object(some_obj, "method", return_value="value")

# Patch multiple at once
mocker.patch.multiple(
    "myapp.handler",
    fetch=mocker.MagicMock(return_value={"x": 1}),
    save=mocker.MagicMock(),
)
```

### `mocker.spy` — observe without replacing

```python
def test_spy(mocker):
    spy = mocker.spy(myapp.handler, "fetch")
    
    my_function()    # calls fetch with real implementation
    
    spy.assert_called_once_with("expected-url")
    assert spy.spy_return == {"actual": "data"}
```

`spy` lets the real function run but records calls and return values. Useful when you want to assert "yes, it was called" without changing behavior.

---

## Async mocks

For async code:

```python
import pytest

@pytest.mark.asyncio
async def test_with_async_mock(mocker):
    mock_fetch = mocker.patch("myapp.client.fetch", new_callable=mocker.AsyncMock)
    mock_fetch.return_value = {"status": "ok"}
    
    result = await my_async_function()
    
    assert result == "ok"
    mock_fetch.assert_awaited_once()
```

`AsyncMock` produces a coroutine when called; `await`ing it returns the configured value.

For deeper async testing, see [`06-async-testing.md`](06-async-testing.md).

---

## When to NOT use a mock

The "I'll mock everything" trap. Mocks are powerful and seductive, but:

### Mocks don't catch interface drift

```python
# Real:
def fetch(url: str, timeout: int = 30) -> dict: ...

# Test:
mocker.patch("myapp.client.fetch", return_value={"x": 1})

# Now refactor: rename `fetch` to `get`. Tests still pass — they're patching a non-existent function!
```

`mocker.patch` doesn't verify the function exists. Use `autospec=True`:

```python
mocker.patch("myapp.client.fetch", autospec=True, return_value={"x": 1})
```

`autospec` checks the signature. Calls with wrong arguments fail at test time.

### Mocks couple to implementation

```python
def my_function():
    fetch("url")
    fetch("other-url")    # implementation detail

def test_my_function(mocker):
    mock_fetch = mocker.patch("myapp.handler.fetch")
    my_function()
    assert mock_fetch.call_count == 2    # tests the implementation, not the behavior
```

The test breaks if you refactor the function to call `fetch` once instead of twice — even if the *behavior* is the same. Mock-heavy tests are tightly coupled to internals.

Better: assert on outputs / side effects, not call counts.

### Mocks cause "test theater"

```python
def test_creates_user(mocker):
    db = mocker.MagicMock()
    db.add.return_value = User(id=1, email="x")
    
    service = UserService(db)
    result = service.create_user("x")
    
    assert result.id == 1   # tautology — the mock returned this
```

The test doesn't verify anything about the real code. Mocks return what you told them to return.

Better: use a fake or a real test DB so the test verifies actual behavior.

---

## Building a fake

For complex dependencies, a hand-rolled fake is often cleaner:

```python
class FakeUserRepo:
    """In-memory implementation of the UserRepo interface."""
    
    def __init__(self):
        self.users: dict[int, User] = {}
        self.next_id = 1
    
    def create(self, email: str, name: str) -> User:
        user = User(id=self.next_id, email=email, name=name)
        self.users[self.next_id] = user
        self.next_id += 1
        return user
    
    def get(self, user_id: int) -> User | None:
        return self.users.get(user_id)
    
    def find_by_email(self, email: str) -> User | None:
        for u in self.users.values():
            if u.email == email:
                return u
        return None
    
    def delete(self, user_id: int) -> bool:
        return self.users.pop(user_id, None) is not None
```

Tests use `FakeUserRepo()` and verify behavior:

```python
def test_create_and_get(fake_user_repo):
    user = fake_user_repo.create("a@b.com", "Alice")
    loaded = fake_user_repo.get(user.id)
    assert loaded.email == "a@b.com"

def test_unique_email_via_business_rule(fake_user_repo):
    service = UserService(fake_user_repo)
    service.create_user("a@b.com")
    with pytest.raises(ValueError, match="already exists"):
        service.create_user("a@b.com")
```

Pros over mocks:
- Tests verify real behavior (what's in the dict).
- Hard to fake "wrong" — implementation makes it consistent.
- Easy to reuse across tests.

Cons:
- More code to maintain.
- Can drift from the real implementation if you don't update both.

**For service interfaces with > 3 methods used in tests, a fake is usually worth it.**

---

## Mocking time — `freezegun` and clock injection

### Inject a clock

```python
class Service:
    def __init__(self, clock=None):
        self.clock = clock or (lambda: datetime.now(UTC))
    
    def is_expired(self, ts):
        return ts < self.clock() - timedelta(hours=1)


def test_expiry():
    fake_now = datetime(2026, 5, 8, 12, 0, tzinfo=UTC)
    service = Service(clock=lambda: fake_now)
    
    old = fake_now - timedelta(hours=2)
    assert service.is_expired(old)
```

Pure: no patching, no monkeypatch. The cleanest approach.

### `freezegun` — patch `datetime.now()` everywhere

```bash
pip install freezegun
```

```python
from freezegun import freeze_time

@freeze_time("2026-05-08 12:00:00")
def test_with_frozen_time():
    assert datetime.now() == datetime(2026, 5, 8, 12, 0)

# Or as context manager:
def test_advancing_time():
    with freeze_time("2026-05-08 12:00:00") as frozen:
        ts1 = datetime.now()
        frozen.tick(timedelta(seconds=30))
        ts2 = datetime.now()
        assert (ts2 - ts1).total_seconds() == 30
```

`freeze_time` patches `datetime.now()`, `time.time()`, etc. Useful when you can't refactor to inject a clock.

For DB-side `NOW()`, freezegun doesn't help — the DB has its own clock. Use a different strategy (insert with explicit timestamps).

---

## Mocking HTTP — `respx`, `vcr.py`, `httpx-mock`

For HTTP-heavy code, dedicated tools beat manual mocking.

### `respx` — route-based mocking for httpx

```python
import respx
import httpx

@respx.mock
async def test_external_api():
    route = respx.get("https://api.example.com/users").mock(
        return_value=httpx.Response(200, json={"users": [{"id": 1}]})
    )
    
    async with httpx.AsyncClient() as client:
        resp = await client.get("https://api.example.com/users")
    
    assert resp.json() == {"users": [{"id": 1}]}
    assert route.called
```

Or as a fixture:

```python
@pytest.fixture
def mock_api():
    with respx.mock:
        yield respx
```

```python
def test_x(mock_api):
    mock_api.get("https://api.example.com/x").mock(return_value=httpx.Response(200))
    ...
```

### `vcr.py` — record once, replay forever

```python
import vcr

@vcr.use_cassette("cassettes/test_api.yaml")
def test_api():
    response = httpx.get("https://api.example.com")
    assert response.status_code == 200
```

The first run hits the real API and saves the response. Subsequent runs replay from the cassette. Useful when:
- You have read-only API calls.
- You want "real-shape" responses without flaky network.

Watch out: cassettes can leak credentials. Scrub them.

### `httpx-mock`

Another option for httpx mocking. Pick whichever fits your team's preferences.

---

## Mocking the LLM (for AI projects)

```python
class FakeLLM:
    """Fake LLM with queued responses."""
    
    def __init__(self):
        self.queue: list[str] = []
        self.calls: list[dict] = []
    
    def queue_response(self, text: str):
        self.queue.append(text)
    
    async def complete(self, prompt: str, **kwargs) -> str:
        self.calls.append({"prompt": prompt, "kwargs": kwargs})
        if not self.queue:
            raise RuntimeError("No queued response")
        return self.queue.pop(0)


# In tests:
@pytest.fixture
def fake_llm():
    return FakeLLM()

@pytest.mark.asyncio
async def test_intent_classification(fake_llm):
    fake_llm.queue_response('{"intent": "book", "confidence": 0.9}')
    
    result = await classify_intent("book a doctor", llm=fake_llm)
    
    assert result.intent == "book"
    assert len(fake_llm.calls) == 1
```

Inject the LLM; queue responses in tests; assert on what was called.

For more on testing LLM-driven systems, see [`../phone-assistant-interview/06-testing-ai-systems.md`](../phone-assistant-interview/06-testing-ai-systems.md).

---

## A worked example: a service layer with multiple test styles

```python
# myapp/user_service.py
from datetime import datetime, UTC

class UserService:
    def __init__(self, repo, email_sender, clock=None):
        self.repo = repo
        self.email_sender = email_sender
        self.clock = clock or (lambda: datetime.now(UTC))
    
    def create_user(self, email: str) -> User:
        if self.repo.find_by_email(email):
            raise ValueError(f"Email {email} already exists")
        user = self.repo.create(email=email, created_at=self.clock())
        self.email_sender.send_welcome(email)
        return user


# tests/conftest.py
import pytest

class FakeRepo:
    def __init__(self):
        self.users = {}
        self.next_id = 1
    
    def create(self, **kwargs):
        user = User(id=self.next_id, **kwargs)
        self.users[user.id] = user
        self.next_id += 1
        return user
    
    def find_by_email(self, email):
        for u in self.users.values():
            if u.email == email:
                return u
        return None


class FakeEmailSender:
    def __init__(self):
        self.sent = []
    
    def send_welcome(self, email):
        self.sent.append(email)


@pytest.fixture
def fake_repo():
    return FakeRepo()

@pytest.fixture
def fake_email():
    return FakeEmailSender()

@pytest.fixture
def fixed_time():
    return datetime(2026, 5, 8, 12, 0, tzinfo=UTC)

@pytest.fixture
def service(fake_repo, fake_email, fixed_time):
    return UserService(fake_repo, fake_email, clock=lambda: fixed_time)


# tests/test_user_service.py
def test_create_user_persists(service, fake_repo, fixed_time):
    user = service.create_user("alice@example.com")
    
    assert user.email == "alice@example.com"
    assert user.created_at == fixed_time
    assert fake_repo.users[user.id] == user


def test_create_user_sends_welcome_email(service, fake_email):
    service.create_user("alice@example.com")
    assert "alice@example.com" in fake_email.sent


def test_create_user_rejects_duplicate(service):
    service.create_user("alice@example.com")
    with pytest.raises(ValueError, match="already exists"):
        service.create_user("alice@example.com")
```

What's good:
- **Dependency injection**: `UserService` takes its dependencies — easy to test.
- **Fakes** for repo and email — they verify real behavior.
- **Clock injection** for fixed time — no `freezegun`, no monkeypatching.
- **Tests verify actual behavior** — not just that mocks were called.

This is the gold standard. When you can structure code this way, do it.

---

## Common pitfalls

### Patching where the function is *defined*, not *used*

The single most common mocking error. Patch where the function is *referenced* by the code under test.

### Mocking too deep

```python
def test_x(mocker):
    db = mocker.MagicMock()
    user = mocker.MagicMock()
    user.email = "x"
    db.fetch.return_value = user
    
    service = Service(db)
    result = service.do_thing()
    
    assert result == "x"
```

Mocking layers of objects gets tangled. Mock the boundary; let the rest run real.

### Forgetting `autospec=True`

Without it, calls with wrong arguments pass silently. With it, signature mismatches fail loudly.

### Mocks that don't reflect reality

```python
mocker.patch("real_db.fetch", return_value=[1, 2, 3])
```

The real `fetch` returns a `RowProxy`, not a list. Tests pass; production fails. Either:
- Use a real DB / fake.
- Use `autospec` with a return type matching the real interface.

### Asserting on call count for invariants that aren't in the contract

```python
mock_fetch.assert_called_once()    # was called exactly once
```

If the implementation reasonably caches and only calls once, fine. If you're asserting "implementation detail," fragile.

### Using mocks as the test rather than the boundary

A test should *test the system under test*, with mocks as the boundary. If most of the test is setting up mock returns and asserting mock calls, the test isn't really exercising real code.

---

## Interview-ready checklist

- [ ] You can use `monkeypatch` for env vars and attribute patches.
- [ ] You can use `pytest-mock`'s `mocker` fixture for full mocking.
- [ ] You know to patch where the function is *used*, not *defined*.
- [ ] You know `autospec=True` enforces interface compatibility.
- [ ] You can build a hand-rolled fake.
- [ ] You can inject dependencies (clock, LLM, DB) for clean testing.
- [ ] You know `respx` / `vcr.py` for HTTP mocking.
- [ ] You know `freezegun` for time mocking.
- [ ] You can articulate inject vs fake vs mock.

---

**Next up:** [`06-async-testing.md`](06-async-testing.md) — `pytest-asyncio` and async fixtures.
