# 02 — Fixtures

**The 60-second version:** Fixtures are pytest's killer feature — dependency injection for tests. Define a function with `@pytest.fixture`; tests that take a parameter with the matching name receive its return value. Use `yield` for setup-then-teardown. Pick the right scope (`function`/`class`/`module`/`session`) based on cost vs isolation. `conftest.py` shares fixtures across files.

---

## What a fixture is

```python
import pytest

@pytest.fixture
def some_data():
    return {"id": 1, "name": "Alice"}

def test_uses_data(some_data):
    assert some_data["id"] == 1
```

Behavior:
1. The fixture function (`some_data`) is registered.
2. The test function takes a parameter named `some_data`.
3. pytest matches the name; calls the fixture; passes its return value.

This is **dependency injection**: pytest is wiring up your dependencies based on parameter names. You don't call `some_data()` yourself.

### Why fixtures over setUp / direct construction

Compare three approaches:

```python
# unittest-style: setUp on every test method
class TestSomething(unittest.TestCase):
    def setUp(self):
        self.data = {"id": 1, "name": "Alice"}
    
    def test_uses_data(self):
        self.assertEqual(self.data["id"], 1)
```

```python
# Direct construction in each test
def test_uses_data():
    data = {"id": 1, "name": "Alice"}
    assert data["id"] == 1

def test_other():
    data = {"id": 1, "name": "Alice"}
    assert "name" in data
```

```python
# Fixture
@pytest.fixture
def some_data():
    return {"id": 1, "name": "Alice"}

def test_uses_data(some_data):
    assert some_data["id"] == 1

def test_other(some_data):
    assert "name" in some_data
```

The fixture form:
- Reusable across tests without copy-paste.
- Pay-as-you-go: tests that don't need `some_data` don't run the setup.
- Can be parametrized, scoped, composed.
- Can do setup-then-teardown via `yield`.

---

## Yield-based fixtures (setup + teardown)

For resources needing cleanup:

```python
@pytest.fixture
def db_session():
    session = create_session()
    try:
        yield session
    finally:
        session.close()

def test_uses_db(db_session):
    db_session.execute("SELECT 1")
```

The pattern:
1. Code before `yield` runs as setup.
2. The yielded value is what the test receives.
3. Code after `yield` runs as teardown — even if the test raises.

Multiple resources:

```python
@pytest.fixture
def temp_dir_with_file():
    import tempfile, pathlib
    with tempfile.TemporaryDirectory() as td:
        path = pathlib.Path(td) / "data.txt"
        path.write_text("content")
        yield path
    # tempfile cleans itself up via context manager
```

The `with` block's exit handles cleanup; the `yield` happens inside.

---

## Scopes

Default scope is `function` — the fixture re-runs for every test. For expensive setup (DB connections, ML models), use a higher scope:

```python
@pytest.fixture(scope="function")     # default — fresh per test
@pytest.fixture(scope="class")        # one per class
@pytest.fixture(scope="module")       # one per module / file
@pytest.fixture(scope="package")      # one per package (rare)
@pytest.fixture(scope="session")      # one for the whole pytest run
```

Example: a session-scoped DB engine, function-scoped session:

```python
@pytest.fixture(scope="session")
def db_engine():
    engine = create_engine(TEST_DB_URL)
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()

@pytest.fixture
def db_session(db_engine):
    """Per-test session inside a transaction."""
    connection = db_engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection)
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()
```

The engine is created *once* per pytest run (expensive). Each test gets a fresh session that rolls back at the end (cheap; isolated).

### Scope decision tree

When picking a scope:

1. **Does each test need a fresh value?** Yes → `function`.
2. **Is the setup expensive (>100ms) and the value safely shareable?** Yes → `module` or `session`.
3. **Is it shareable across one class only?** Yes → `class`.
4. **In doubt?** Default to `function`. Optimize later if profiling shows fixture cost.

### Composition with mixed scopes

```python
@pytest.fixture(scope="session")
def engine(): ...

@pytest.fixture(scope="function")
def session(engine):    # mixed — function scope depends on session scope
    ...
```

This works. Lower-scoped fixtures can depend on higher-scoped ones, but not vice versa. (You can't have a session-scoped fixture depending on a function-scoped one.)

---

## `conftest.py` — sharing fixtures

Fixtures defined in a test file are only visible there. To share across files, put them in `conftest.py`:

```
tests/
├── conftest.py            # fixtures available to all tests in tests/
├── test_auth.py
├── test_billing.py
└── integration/
    ├── conftest.py         # additional fixtures for tests/integration/
    └── test_full_flow.py
```

`conftest.py` files compose hierarchically — a test in `tests/integration/test_full_flow.py` sees fixtures from both `tests/conftest.py` and `tests/integration/conftest.py`.

```python
# tests/conftest.py
import pytest

@pytest.fixture(scope="session")
def db_engine():
    engine = create_engine(TEST_DB_URL)
    yield engine
    engine.dispose()

@pytest.fixture
def db_session(db_engine):
    ...
```

```python
# tests/integration/conftest.py
import pytest

@pytest.fixture
def http_client(db_session):    # uses the parent conftest's fixture
    return TestClient(app, db_session=db_session)
```

```python
# tests/integration/test_full_flow.py
def test_full_flow(http_client):
    response = http_client.get("/health")
    assert response.status_code == 200
```

The fixture hierarchy is implicit — pytest finds fixtures by walking up the conftest tree.

---

## Fixture composition (one fixture using another)

```python
@pytest.fixture
def user_factory():
    def make(email: str = "default@example.com", **overrides):
        return User(email=email, name="Default", **overrides)
    return make

@pytest.fixture
def admin_user(user_factory):
    return user_factory(role="admin")

@pytest.fixture
def regular_user(user_factory):
    return user_factory(role="user")
```

`admin_user` depends on `user_factory`; pytest wires them automatically. Composition like this is very common — build a small library of factories and combine them.

---

## Factory fixtures

Returning a callable lets tests parameterize the fixture:

```python
@pytest.fixture
def make_user(db_session):
    """Factory: returns a callable to create users on demand."""
    created_users = []
    def factory(email: str = "default@example.com", **overrides):
        user = User(email=email, **overrides)
        db_session.add(user)
        db_session.flush()
        created_users.append(user)
        return user
    yield factory
    # Optional: explicit cleanup
    for user in created_users:
        db_session.delete(user)

def test_user_lookup(make_user):
    alice = make_user(email="alice@example.com")
    bob = make_user(email="bob@example.com", role="admin")
    assert alice.email != bob.email
```

This pattern (factory fixture + tracking) is very flexible. Tests get exactly the data they need without bloating the fixture itself.

---

## Built-in fixtures

pytest ships with several useful fixtures:

### `tmp_path` — a temporary directory per test

```python
def test_writes_file(tmp_path):
    file_path = tmp_path / "data.txt"
    file_path.write_text("hello")
    assert file_path.read_text() == "hello"
```

`tmp_path` is a `pathlib.Path` to a directory unique to the test. Auto-cleanup after the test.

For session-shared temp: `tmp_path_factory` (callable factory that produces tmp dirs).

### `monkeypatch` — temporary patches

```python
def test_with_env(monkeypatch):
    monkeypatch.setenv("API_KEY", "test-key")
    monkeypatch.setattr("myapp.module.constant", "test-value")
    monkeypatch.delenv("UNWANTED_VAR", raising=False)
    
    # Run code that depends on the env / attr
    assert os.environ["API_KEY"] == "test-key"
    
    # No cleanup needed — monkeypatch undoes everything at test end
```

For mocking via patches, see [`05-mocking-and-faking.md`](05-mocking-and-faking.md).

### `capsys` / `capfd` / `capsysbinary` — capturing output

```python
def test_captured_output(capsys):
    print("hello")
    captured = capsys.readouterr()
    assert "hello" in captured.out
```

`capfd` for file descriptor (deeper level — captures output from C extensions too). `capsysbinary` for bytes output.

### `caplog` — log capture

```python
import logging

def test_logs_warning(caplog):
    with caplog.at_level(logging.WARNING):
        my_function_that_warns()
    assert "expected message" in caplog.text
    assert any("expected" in r.message for r in caplog.records)
```

### `request` — meta information about the test

```python
@pytest.fixture
def some_fixture(request):
    print(f"Running for {request.node.name}")
    yield ...
```

`request.node.name` gives the test's name, etc. Used in advanced fixture logic.

---

## Autouse fixtures

A fixture that runs without being explicitly requested:

```python
@pytest.fixture(autouse=True)
def reset_database(db_session):
    yield
    db_session.execute("TRUNCATE table1, table2")
```

Every test gets this fixture, even if not in the parameters. Useful for:
- Cross-cutting cleanup (clearing caches, resetting state).
- Mock injection that's needed everywhere.
- Logging setup.

Use sparingly — autouse hides what's happening. Prefer explicit fixtures unless the cleanup truly applies to every test.

---

## Indirect parametrization (parametrize-fixtures)

You can parametrize a fixture itself:

```python
@pytest.fixture(params=["postgres", "mysql", "sqlite"])
def db_url(request):
    return DB_URLS[request.param]

def test_query(db_url):
    # Runs three times, once per param
    engine = create_engine(db_url)
    ...
```

`request.param` gives the current parameter. Each test using `db_url` runs once per param value. Useful for "run this test against each DB."

For deeper parametrize patterns, see [`03-parametrize.md`](03-parametrize.md).

---

## Fixture errors

Common error scenarios:

### Missing fixture

```python
def test_x(undefined_fixture):    # error
    ...
```

```
ERROR test_x.py::test_x - fixture 'undefined_fixture' not found
```

Fix: define the fixture or fix the typo.

### Fixture returning the wrong thing

```python
@pytest.fixture
def x():
    return 1

def test_x(x):
    x()    # error — x is 1, not callable
```

The fixture *returns* a value; the test parameter *is* the value.

### Yield without using `yield`

```python
@pytest.fixture
def db():
    return create_db()    # OK if no cleanup needed
    yield create_db()      # ERROR — `yield` after `return` is unreachable
```

Either return (for no cleanup) or yield (for setup/cleanup). Don't mix.

### Cycle in fixture dependencies

```python
@pytest.fixture
def a(b): return ...

@pytest.fixture
def b(a): return ...
```

pytest detects this and errors at collection time. Refactor to break the cycle.

---

## A worked example: a complete fixture setup

```python
# tests/conftest.py
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from myapp.db import Base
from myapp.models import User
from myapp.app import app

TEST_DB_URL = "postgresql://test:test@localhost/test_db"


@pytest.fixture(scope="session")
def engine():
    """One engine for the whole test session."""
    e = create_engine(TEST_DB_URL)
    Base.metadata.create_all(e)
    yield e
    Base.metadata.drop_all(e)
    e.dispose()


@pytest.fixture
def db_session(engine):
    """Per-test session inside a transaction that rolls back."""
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, expire_on_commit=False)
    
    # Savepoint trick for handling internal commits in tests
    nested = session.begin_nested()
    
    @event.listens_for(session, "after_transaction_end")
    def restart_savepoint(s, t):
        nonlocal nested
        if not nested.is_active:
            nested = s.begin_nested()
    
    yield session
    
    session.close()
    transaction.rollback()
    connection.close()


@pytest.fixture
def make_user(db_session):
    """Factory: creates users on demand."""
    def factory(email: str = "default@example.com", **overrides):
        user = User(email=email, **overrides)
        db_session.add(user)
        db_session.flush()
        return user
    return factory


@pytest.fixture
def authed_user(make_user):
    """A regular authenticated user."""
    return make_user(email="user@example.com", role="user")


@pytest.fixture
def admin_user(make_user):
    """An admin user."""
    return make_user(email="admin@example.com", role="admin")


@pytest.fixture
def client(db_session):
    """FastAPI test client wired to the test DB session."""
    from fastapi.testclient import TestClient
    
    def override_get_db():
        yield db_session
    
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def authed_client(client, authed_user):
    """Client with auth token set."""
    token = make_token(authed_user)
    client.headers["Authorization"] = f"Bearer {token}"
    return client


@pytest.fixture
def admin_client(client, admin_user):
    """Client with admin token set."""
    token = make_token(admin_user)
    client.headers["Authorization"] = f"Bearer {token}"
    return client
```

This is a real-world fixture setup:
- **Session-scoped engine** (created once).
- **Per-test session** with rollback for isolation.
- **Factories** for test data.
- **Pre-rolled users** for common scenarios.
- **Pre-configured clients** for auth/admin scenarios.

Tests then become:

```python
def test_anonymous_cannot_create_user(client):
    response = client.post("/users", json={...})
    assert response.status_code == 401

def test_user_can_view_own_profile(authed_client, authed_user):
    response = authed_client.get(f"/users/{authed_user.id}")
    assert response.status_code == 200

def test_admin_can_delete_user(admin_client, make_user):
    target = make_user()
    response = admin_client.delete(f"/users/{target.id}")
    assert response.status_code == 204
```

Fixtures do the lift; tests are short and clear.

---

## Common pitfalls

### Wrong scope for shared state

```python
@pytest.fixture(scope="session")
def db_session():
    return create_session()
```

Session-scoped session means tests share state. Tests aren't isolated. Race conditions in CI.

For DB sessions: function scope (per-test); maybe with rollback.

### Function-scoped fixtures for expensive resources

```python
@pytest.fixture
def big_model():
    return load_huge_ml_model()    # 30s to load
```

Re-runs for every test — slow test suite. Use higher scope when possible.

### Fixtures with side effects in setup

```python
@pytest.fixture(scope="session")
def setup():
    requests.post("https://prod.example.com/cleanup", ...)    # WHOOPS
```

Don't make calls to production during tests. Verify the URL.

### Modifying test state through autouse fixtures

```python
@pytest.fixture(autouse=True)
def setup_globals():
    SomeModule.GLOBAL_STATE = {}
    yield
```

Hidden setup. Tests behave differently than expected. Only autouse for genuine cross-cutting concerns.

### Not using `yield` when cleanup is needed

```python
@pytest.fixture
def temp_file():
    f = open("/tmp/file.txt", "w")
    return f    # never closed!
```

Use `yield` so cleanup runs after the test:

```python
@pytest.fixture
def temp_file():
    with open("/tmp/file.txt", "w") as f:
        yield f
    # auto-closed by `with` context manager
```

### Forgetting that `yield` value goes to the test, not "before yield"

```python
@pytest.fixture
def thing():
    setup_value = "this is setup"
    actual_value = "this is what tests get"
    yield actual_value
    # tests get `actual_value`, not `setup_value`
```

Whatever's after `yield <value>` is teardown. The test receives `<value>`.

### Sharing mutable state across tests via session-scoped fixture

```python
@pytest.fixture(scope="session")
def shared_list():
    return []   # tests can mutate this; state leaks across tests
```

Even at session scope, returning a mutable default is risky if tests mutate. Either use function scope or document the immutability expectation.

---

## Interview-ready checklist

- [ ] You can write a fixture with `@pytest.fixture` and use it in a test.
- [ ] You use `yield` for setup-then-teardown.
- [ ] You can pick the right scope (function/class/module/session).
- [ ] You compose fixtures (one fixture using another).
- [ ] You write factory fixtures for parameterized data creation.
- [ ] You put shared fixtures in `conftest.py` at the right level.
- [ ] You know `tmp_path`, `monkeypatch`, `capsys`, `caplog` exist.
- [ ] You use `autouse` only for genuine cross-cutting concerns.
- [ ] You understand fixtures are dependency injection.

---

**Next up:** [`03-parametrize.md`](03-parametrize.md) — testing many cases with one definition.
