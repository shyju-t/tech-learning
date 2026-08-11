# 11 — Testing Real Systems

**The 60-second version:** For DBs, HTTP, files, and external services, decide between **mocking** (fastest, lowest fidelity), **fakes** (good middle), and **real with isolation** (slowest, highest fidelity). Most projects mix all three: unit tests with fakes; integration tests with real services in `testcontainers` or local Docker; E2E tests against staging.

---

## The fidelity vs speed tradeoff

```
Fidelity           Speed
─────────────────────────
mock      <-->    fastest (μs)
fake      <-->    fast (ms)
real      <-->    slow (10ms-1s)
```

Higher fidelity catches more bugs. Lower fidelity is faster.

For most codebases: ~80% with mocks/fakes, ~15% with real services in isolation, ~5% E2E.

The pyramid:

```
        E2E              (few; slow; staging environment)
       ─────
      Integration         (some; medium; real DB / HTTP via testcontainers)
     ──────────
    Unit                  (many; fast; fakes/mocks for boundaries)
   ────────────
```

Each tier catches different bugs. None is sufficient alone.

---

## Database testing strategies

### Strategy 1: SQLite in-memory

```python
@pytest.fixture
def engine():
    return create_engine("sqlite:///:memory:")
```

Pros:
- Zero setup.
- Instant.

Cons:
- SQLite ≠ Postgres in subtle ways (JSONB, ARRAY, locking).
- Tests pass with SQLite; production fails on Postgres.

Good for: pure logic tests where SQL features don't differ.

### Strategy 2: Real Postgres with transaction rollback

```python
@pytest.fixture(scope="session")
def engine():
    e = create_engine("postgresql://test:test@localhost/test_db")
    Base.metadata.create_all(e)
    yield e
    e.dispose()

@pytest.fixture
def db_session(engine):
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection)
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()
```

Pros:
- Real Postgres semantics.
- Fast (no truncate/recreate).
- Tests are isolated.

Cons:
- Requires running Postgres.
- Some tests can't use this (multi-transaction tests).

Good for: most integration tests.

### Strategy 3: Testcontainers — managed Postgres in Docker

```python
import pytest
from testcontainers.postgres import PostgresContainer

@pytest.fixture(scope="session")
def postgres_container():
    with PostgresContainer("postgres:16") as pg:
        yield pg

@pytest.fixture(scope="session")
def engine(postgres_container):
    e = create_engine(postgres_container.get_connection_url())
    Base.metadata.create_all(e)
    yield e
    e.dispose()
```

Pros:
- Real Postgres.
- Self-contained — no external setup.
- Same DB version across machines.

Cons:
- Slower startup (~2–5s).
- Requires Docker.

Good for: CI environments; tests that need specific DB versions.

### When to use which

| Scenario | Recommendation |
|----------|----------------|
| Logic test, no DB-specific features | SQLite or full mock |
| DB-specific SQL (JSONB, FOR UPDATE) | Real Postgres + rollback |
| CI without pre-existing DB | Testcontainers |
| E2E tests | Staging DB |

For deeper coverage, see [`../sqlalchemy-deep-dive/11-testing.md`](../sqlalchemy-deep-dive/11-testing.md).

---

## HTTP testing strategies

### Strategy 1: Mock the client

```python
def test_with_mock(mocker):
    mock = mocker.patch("myapp.client.fetch", return_value={"x": 1})
    result = my_function()
    assert result == "ok"
```

Pros:
- Fastest.
- No network.

Cons:
- Doesn't verify wire-protocol correctness.
- Mock can drift from real API.

### Strategy 2: respx (or similar) for httpx

```python
@respx.mock
async def test_with_respx():
    respx.get("https://api.example.com/x").mock(
        return_value=httpx.Response(200, json={"x": 1})
    )
    async with httpx.AsyncClient() as client:
        r = await client.get("https://api.example.com/x")
    assert r.json() == {"x": 1}
```

Pros:
- Tests the actual httpx code paths.
- Pattern-based — clean.

Cons:
- Mock data still drifts.

### Strategy 3: VCR cassettes — record once

```python
@vcr.use_cassette("cassettes/test_api.yaml")
def test_api():
    response = httpx.get("https://api.example.com")
    assert response.status_code == 200
```

Pros:
- Real-shape responses.
- Replayable.

Cons:
- Cassettes get stale.
- Can leak credentials.

### Strategy 4: Real API in tests

For testing a third-party SDK, sometimes you really want to hit the real API:

```python
@pytest.mark.external
def test_real_stripe_api():
    response = stripe.Customer.create(...)
    assert response.id
```

Run only in dedicated test environment with test credentials. Mark explicitly so they're not run in CI.

### When to use which

| Scenario | Recommendation |
|----------|----------------|
| Function under test does HTTP | mocker.patch (fast) |
| HTTP integration code (httpx with retries, timeouts) | respx |
| Testing against unstable third-party | VCR |
| Verifying SDK behavior | Real, with `@pytest.mark.external` |

---

## File system testing

### `tmp_path` fixture

```python
def test_writes_file(tmp_path):
    file_path = tmp_path / "data.txt"
    file_path.write_text("hello")
    assert file_path.read_text() == "hello"
```

`tmp_path` is the universal answer for filesystem tests:
- Per-test directory.
- Auto-cleanup.
- Real filesystem (so tests verify real behavior).

For session-scoped temp:

```python
@pytest.fixture(scope="session")
def shared_tmp(tmp_path_factory):
    return tmp_path_factory.mktemp("shared")
```

### `pyfakefs` — virtual filesystem

```bash
pip install pyfakefs
```

```python
def test_with_fake_fs(fs):    # fs is the fake filesystem fixture
    fs.create_file("/some/path/file.txt", contents="hello")
    
    with open("/some/path/file.txt") as f:
        assert f.read() == "hello"
```

Pros:
- Truly isolated — no real filesystem touched.
- Faster than real filesystem.

Cons:
- Some libraries hit the FS in ways pyfakefs can't intercept.
- Adds complexity.

Most projects: `tmp_path` is enough. Reach for `pyfakefs` only if you have specific needs (filesystem isolation in containers, no-disk environments).

---

## External services (Redis, Elasticsearch, etc.)

### Real services via testcontainers

```python
from testcontainers.redis import RedisContainer

@pytest.fixture(scope="session")
def redis_container():
    with RedisContainer() as redis:
        yield redis

@pytest.fixture
def redis_client(redis_container):
    import redis
    return redis.Redis(
        host=redis_container.get_container_host_ip(),
        port=redis_container.get_exposed_port(6379),
    )
```

Same pattern as Postgres. Available containers: Redis, Elasticsearch, Kafka, MongoDB, more.

### Fakes / in-memory

For Redis specifically:

```bash
pip install fakeredis
```

```python
import fakeredis

@pytest.fixture
def redis_client():
    return fakeredis.FakeRedis()
```

In-memory Redis simulator. Good enough for most cases; misses some edge cases (cluster, replication).

---

## LLM and external AI testing

### Inject the LLM client

The cleanest pattern. Tests pass a fake; production passes the real client.

```python
class FakeLLM:
    def __init__(self):
        self.queue = []
        self.calls = []
    
    async def complete(self, prompt: str) -> str:
        self.calls.append(prompt)
        return self.queue.pop(0)


@pytest.mark.asyncio
async def test_classify(make_classifier):
    fake = FakeLLM()
    fake.queue.append('{"intent": "book", "confidence": 0.9}')
    
    classifier = make_classifier(llm=fake)
    result = await classifier.classify("I want to book")
    
    assert result.intent == "book"
    assert "I want to book" in fake.calls[0]
```

For deeper LLM testing patterns, see [`../phone-assistant-interview/06-testing-ai-systems.md`](../phone-assistant-interview/06-testing-ai-systems.md).

### Eval-based testing

For non-deterministic outputs:

```python
@pytest.mark.eval
@pytest.mark.parametrize("question,expected_topic", [
    ("How do I cancel?", "cancellation"),
    ("Where's my order?", "shipping"),
    ("Can I return?", "returns"),
])
async def test_intent_classification(question, expected_topic):
    result = await classify(question)
    assert result.topic == expected_topic
```

Mark eval-based tests with `@pytest.mark.eval`. Run separately from unit tests (they cost money / time).

---

## Email / external services

### Mailpit / MailHog

For testing email sending without actually delivering:

```python
@pytest.fixture(scope="session")
def mailpit():
    # Runs Mailpit in Docker; captures all SMTP traffic
    with MailpitContainer() as mp:
        yield mp

def test_welcome_email_sent(mailpit, app_client):
    app_client.post("/users", json={"email": "alice@example.com"})
    
    messages = mailpit.get_messages()
    assert any("Welcome" in m.subject for m in messages)
```

Mailpit captures SMTP traffic; you assert against it.

### Mock SMTP server

For simpler:

```python
@pytest.fixture
def mock_smtp(mocker):
    mock = mocker.patch("smtplib.SMTP")
    instance = mock.return_value.__enter__.return_value
    return instance

def test_email_sent(mock_smtp):
    send_email("a@b.com", "subject", "body")
    mock_smtp.send_message.assert_called_once()
```

Mocked SMTP — simpler but lower fidelity.

---

## Time-dependent tests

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

Pure: no patching. Cleanest approach.

### freezegun

When you can't refactor:

```python
from freezegun import freeze_time

@freeze_time("2026-05-08 12:00:00")
def test_function_using_now():
    assert datetime.now() == datetime(2026, 5, 8, 12, 0)
```

For DB-side `NOW()`, freezegun doesn't work. Insert with explicit timestamps.

For deeper, see [`05-mocking-and-faking.md`](05-mocking-and-faking.md).

---

## A real-world test layout

```
tests/
├── conftest.py                    # session-scoped DB engine, common fixtures
├── unit/
│   ├── conftest.py                # fast fixtures (in-memory)
│   ├── test_email_validator.py
│   ├── test_user_service.py
│   └── test_calculator.py
├── integration/
│   ├── conftest.py                # real services (testcontainers)
│   ├── test_user_repository.py
│   ├── test_full_create_flow.py
│   └── test_external_api_integration.py
└── e2e/
    ├── conftest.py                # staging-environment fixtures
    └── test_full_journey.py
```

`pyproject.toml`:

```toml
markers = [
    "unit: pure logic, no I/O",
    "integration: real DB, external services",
    "e2e: full system, staging",
]
```

CI:

```yaml
- run: pytest -m unit                # fast, every commit
- run: pytest -m integration         # PR builds
- run: pytest -m e2e                 # nightly
```

---

## Common pitfalls

### "Real" tests that aren't isolated

```python
def test_a(real_db):
    real_db.insert("users", {"id": 1})

def test_b(real_db):
    user = real_db.get("users", 1)    # depends on test_a having run
    assert user is not None
```

Tests should be independent. Use rollback or per-test cleanup.

### Mocks that drift from reality

```python
# Real API now returns {"data": {...}, "pagination": {...}}
# But test mocks the old shape:
mocker.patch("client.fetch", return_value={"items": [...]})
```

Tests pass; production fails. Mitigations:
- Periodic real API tests (mark `external`).
- VCR cassettes that get refreshed.
- Pact / Schemathesis (contract testing).

### Heavy fixtures pulled into unit tests

```python
@pytest.fixture(scope="session")
def db_engine():
    return create_engine(...)

def test_pure_function(db_engine):    # doesn't need it!
    assert add(1, 2) == 3
```

Even though `db_engine` is session-scoped, it gets created the first time it's referenced. Don't include it as a parameter unless you need it.

### Slow CI due to per-test schema recreation

```python
@pytest.fixture
def db_session():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    ...
```

Drop/create takes seconds. Per test = unbearable. Use transaction rollback.

### Real third-party calls in CI

```python
def test_stripe():
    stripe.Customer.create(...)    # uses test credentials, but still hits real API
```

CI runs may break when third-party has issues. Either:
- Mark `external`, run separately.
- Mock for CI; run real-API tests pre-deploy.

### Forgetting `tmp_path` and using `/tmp` directly

```python
def test_writes(tmp_path):
    open("/tmp/data.txt", "w").write("hello")    # writes to global /tmp
```

Tests collide if run in parallel. Use `tmp_path`:

```python
def test_writes(tmp_path):
    (tmp_path / "data.txt").write_text("hello")
```

---

## Interview-ready checklist

- [ ] You can pick the right testing strategy (mock / fake / real) for each layer.
- [ ] You use `tmp_path` for filesystem tests.
- [ ] You use transaction rollback for DB tests.
- [ ] You use testcontainers for real DB / Redis / etc. in CI.
- [ ] You inject dependencies (clock, LLM, DB) for clean testing.
- [ ] You separate unit / integration / E2E with markers.
- [ ] You don't run `external` tests in regular CI runs.
- [ ] You know `pyfakefs`, `fakeredis`, `freezegun`, `mailpit` for specific needs.

---

**Next up:** [`12-pitfalls-and-migration.md`](12-pitfalls-and-migration.md) — common mistakes and migration cheatsheets.
