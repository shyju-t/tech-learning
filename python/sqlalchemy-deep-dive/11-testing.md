# 11 — Testing

**The 60-second version:** Three approaches to DB tests — **in-memory SQLite** (fastest, but differs from prod), **transaction-rollback** (real Postgres, fast, isolated), **testcontainers** (real Postgres in Docker, slower, full integration). Most teams use a mix: SQLite for fast unit tests, Postgres + transaction rollback for integration. Use factories (`factory_boy`, `factories`) for test data generation.

---

## Three approaches

### 1. In-memory SQLite

```python
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

engine = create_engine("sqlite:///:memory:")
Base.metadata.create_all(engine)

def test_create_user():
    with Session(engine) as session:
        user = User(email="a@b.com", name="Alice")
        session.add(user)
        session.commit()
        assert user.id is not None
```

Pros:
- Zero setup.
- Microseconds per test.
- No external dependencies.

Cons:
- SQLite ≠ Postgres. Different SQL features (JSONB, ARRAY, advanced types).
- No real concurrency / locking.
- Schema differences (Postgres-specific column types may not work).

Good for: pure logic tests where SQL features don't differ.

### 2. Real Postgres + transaction rollback

```python
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

@pytest.fixture(scope="session")
def engine():
    e = create_engine("postgresql://test:test@localhost/test_db")
    Base.metadata.create_all(e)
    yield e
    e.dispose()

@pytest.fixture
def session(engine):
    """Per-test session inside a transaction that rolls back."""
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection)
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()    # discard any test changes
        connection.close()
```

Each test gets a fresh transaction; rollback at the end. The DB is never modified — instant cleanup.

Pros:
- Real Postgres semantics.
- Fast (no truncate / recreate).
- Tests are isolated.

Cons:
- Requires a running Postgres.
- Some tests can't use this (multi-transaction tests, tests of `commit` behavior).

Good for: most integration tests.

### 3. Testcontainers

```python
import pytest
from testcontainers.postgres import PostgresContainer
from sqlalchemy import create_engine

@pytest.fixture(scope="session")
def postgres_container():
    with PostgresContainer("postgres:16") as pg:
        yield pg

@pytest.fixture(scope="session")
def engine(postgres_container):
    engine = create_engine(postgres_container.get_connection_url())
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()
```

Spins up a real Postgres in Docker for the test session.

Pros:
- Real Postgres.
- Self-contained — no external setup.
- Same DB across test runs.

Cons:
- Slower startup (~2-5 seconds).
- Requires Docker.

Good for: CI environments where you can't rely on a pre-existing Postgres; tests that need very specific DB versions.

---

## Choosing the right strategy

For most projects:

- **Unit tests** (pure logic, no DB): no DB needed.
- **Service-layer tests**: SQLite or Postgres + rollback. Postgres + rollback if tests use Postgres-specific features.
- **Integration tests** (full request → DB): Postgres + rollback or testcontainers.
- **End-to-end tests**: testcontainers or staging DB.

A typical CI:
- 80% of tests: unit / service-layer with SQLite or rollback.
- 15%: integration with Postgres + rollback.
- 5%: E2E with testcontainers.

Speed:
- SQLite: ~10ms per test.
- Postgres + rollback: ~30ms per test.
- Testcontainers: ~50ms per test (after one-time setup).

For 1000 tests: 10s vs 30s vs 50s — all are tolerable. Pick based on fidelity, not speed.

---

## The transaction-rollback fixture in depth

```python
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

@pytest.fixture(scope="session")
def engine():
    """One engine for the whole test session."""
    e = create_engine("postgresql://test:test@localhost/test_db")
    Base.metadata.create_all(e)
    yield e
    e.dispose()

@pytest.fixture
def db_connection(engine):
    """One connection per test; transaction rolled back at the end."""
    connection = engine.connect()
    transaction = connection.begin()
    yield connection
    transaction.rollback()
    connection.close()

@pytest.fixture
def session(db_connection):
    """Session bound to the rollback connection."""
    session = Session(bind=db_connection, expire_on_commit=False)
    try:
        yield session
    finally:
        session.close()
```

Each test gets a fresh transaction. Whatever the test inserts/updates is discarded at the end.

### Handling `session.commit()` in tests

If your code under test calls `session.commit()`, the rollback at the end won't undo committed work — committed transactions are durable.

The trick: nested savepoint:

```python
@pytest.fixture
def session(db_connection):
    """Session that rolls back even on internal commits."""
    session = Session(bind=db_connection, expire_on_commit=False)
    
    # Begin a savepoint; commits become savepoint releases
    session.begin_nested()
    
    @event.listens_for(session, "after_transaction_end")
    def restart_savepoint(session, transaction):
        if transaction.nested and not transaction._parent.nested:
            session.begin_nested()
    
    try:
        yield session
    finally:
        session.close()
```

This is a known SQLAlchemy pattern for "always run inside a savepoint, restart on commit." The outer transaction (on the connection) rolls back at the end, discarding everything.

---

## Async testing

For async, similar pattern:

```python
import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession

@pytest_asyncio.fixture(scope="session")
async def async_engine():
    engine = create_async_engine("postgresql+asyncpg://test:test@localhost/test_db")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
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

Same shape as sync, with `await`s.

For FastAPI integration tests, override `get_session` dependency in `app.dependency_overrides`:

```python
@pytest.fixture
def client(async_session):
    async def override_get_session():
        yield async_session
    
    app.dependency_overrides[get_session] = override_get_session
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
```

For more on FastAPI test patterns, see [`../fastapi-deep-dive/08-testing.md`](../fastapi-deep-dive/08-testing.md).

---

## Test data factories

For complex objects, hand-built test data is tedious. Use **factory_boy** or **polyfactory**:

```python
import factory
from factory.alchemy import SQLAlchemyModelFactory

class UserFactory(SQLAlchemyModelFactory):
    class Meta:
        model = User
        sqlalchemy_session_persistence = "commit"
    
    email = factory.Sequence(lambda n: f"user{n}@example.com")
    name = factory.Faker("name")
    is_active = True

# Use in tests:
def test_active_user(session):
    UserFactory._meta.sqlalchemy_session = session    # bind to test session
    user = UserFactory()
    assert user.is_active
```

`factory_boy` generates realistic data; `Faker` provides faker-style fakes. Cleaner than manual `User(email=..., name=...)`.

For Pydantic-typed factories: **polyfactory** is a modern alternative.

---

## Mocking specific queries

Sometimes you don't want to hit a DB at all — just stub the repository:

```python
class FakeUserRepository:
    def __init__(self):
        self.users: dict[int, User] = {}
    
    def get(self, user_id: int) -> User | None:
        return self.users.get(user_id)
    
    def create(self, **kwargs) -> User:
        user = User(id=len(self.users) + 1, **kwargs)
        self.users[user.id] = user
        return user

def test_user_creation():
    repo = FakeUserRepository()
    service = UserService(repo)
    user = service.create_user(email="a@b.com", name="Alice")
    assert user.email == "a@b.com"
```

Trades fidelity for speed. Use when:
- The test focuses on logic, not DB behavior.
- You want sub-millisecond tests.
- The repository has a clean interface.

The tradeoff: fakes drift from reality. If `FakeUserRepository.create` doesn't enforce uniqueness but the real one does, tests pass while production fails.

For business-logic tests, fakes are fine. For "does it actually persist correctly" — use a real DB.

---

## Migration tests

Verify migrations apply cleanly:

```python
import pytest
from alembic.config import Config
from alembic import command

@pytest.fixture
def alembic_config(tmp_db_url):
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", tmp_db_url)
    return config

def test_migrations_apply(alembic_config):
    """Run all migrations from base to head."""
    command.upgrade(alembic_config, "head")

def test_migrations_can_downgrade_one(alembic_config):
    """Verify the most recent migration can be rolled back."""
    command.upgrade(alembic_config, "head")
    command.downgrade(alembic_config, "-1")
    command.upgrade(alembic_config, "head")    # back up
```

CI runs these. Catches:
- Migration that doesn't apply (syntax error, missing reference).
- Migration that doesn't roll back correctly.
- Schema drift between code and migrations.

---

## Schema drift detection

```python
def test_models_match_migrations(engine):
    """Verify the live schema matches the model definitions."""
    from alembic.autogenerate import compare_metadata
    from alembic.runtime.migration import MigrationContext
    
    with engine.connect() as conn:
        context = MigrationContext.configure(conn)
        diff = compare_metadata(context, Base.metadata)
        assert not diff, f"Schema drift detected: {diff}"
```

If models change without a migration, this test fails. Run in CI to prevent forgotten migrations.

---

## A complete test setup

A typical project structure:

```python
# tests/conftest.py
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from app.db import Base

@pytest.fixture(scope="session")
def engine():
    e = create_engine("postgresql://test:test@localhost/test_db")
    Base.metadata.create_all(e)
    yield e
    e.dispose()

@pytest.fixture
def db(engine):
    """Test session that rolls back internal commits via savepoint."""
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, expire_on_commit=False)
    
    nested = session.begin_nested()
    
    @event.listens_for(session, "after_transaction_end")
    def restart_nested(session, transaction):
        nonlocal nested
        if not nested.is_active:
            nested = session.begin_nested()
    
    yield session
    
    session.close()
    transaction.rollback()
    connection.close()

# tests/test_users.py
def test_user_creation(db):
    user = User(email="alice@example.com", name="Alice")
    db.add(user)
    db.commit()
    assert user.id is not None

def test_unique_email_constraint(db):
    db.add(User(email="alice@example.com", name="Alice 1"))
    db.commit()
    
    with pytest.raises(IntegrityError):
        db.add(User(email="alice@example.com", name="Alice 2"))
        db.commit()
```

Each test gets a clean DB state via the fixture. Tests can call `db.commit()` and the changes are still rolled back at the end (because of the savepoint trick).

---

## Tests that legitimately need real commits

Some scenarios need real cross-transaction visibility — concurrent reads after commit, etc. For these:

```python
@pytest.fixture
def real_db(engine):
    """Test session that actually commits — clean up at the end manually."""
    session = Session(engine, expire_on_commit=False)
    yield session
    session.close()
    
    # Truncate test tables
    with engine.connect() as conn:
        conn.execute(text("TRUNCATE users, posts, comments CASCADE"))
        conn.commit()
```

Slower (truncate every test) but the only way to test certain real-world behaviors.

Use sparingly — most tests are fine with the rollback fixture.

---

## Common pitfalls

### Test pollution from shared session

```python
@pytest.fixture(scope="session")
def session(engine):
    return Session(engine)    # SHARED across all tests!
```

State from one test leaks into the next. Use per-test sessions.

### Forgetting `expire_on_commit=False` in tests

After `commit()`, objects expire — accessing fields after commit fails. Set `expire_on_commit=False`.

### SQLite tests for Postgres-specific features

```python
class Document(Base):
    metadata: Mapped[dict] = mapped_column(JSONB, default=dict)    # JSONB
```

Tests on SQLite use `JSON` (not `JSONB`); behavior differs subtly. For `JSONB`-specific queries, use Postgres in tests.

### Not running migrations in tests

```python
@pytest.fixture(scope="session")
def engine():
    e = create_engine(...)
    Base.metadata.create_all(e)    # creates from models, not migrations!
    yield e
```

If your DB is created from models, you bypass migrations. Bugs in migrations don't fail tests. Better:

```python
from alembic.config import Config
from alembic import command

@pytest.fixture(scope="session")
def engine():
    e = create_engine(...)
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", str(e.url))
    command.upgrade(config, "head")
    yield e
```

Now tests run against the migration-created schema.

### Tests that depend on order

```python
def test_one(session):
    session.add(User(...))
    session.commit()
    # leaves data behind
def test_two(session):
    users = session.scalars(select(User)).all()
    assert len(users) == 1    # depends on test_one running first!
```

Pytest doesn't guarantee order. Each test should be independent — the rollback fixture enforces this.

### Shared `factory_boy` factory across tests

```python
class UserFactory(SQLAlchemyModelFactory):
    class Meta:
        model = User
        sqlalchemy_session = SHARED_SESSION    # leaked!
```

Bind the factory to the per-test session inside each test, or use a fixture-scoped pattern.

---

## Interview-ready checklist

- [ ] You can choose between SQLite, Postgres + rollback, and testcontainers.
- [ ] You use a fixture-scoped engine and per-test session.
- [ ] You use the savepoint trick to handle internal commits.
- [ ] You bind FastAPI tests to the test session via `dependency_overrides`.
- [ ] You use factories (`factory_boy`) for realistic test data.
- [ ] You run migrations in tests, not just `create_all`.
- [ ] You verify schema drift in CI.
- [ ] You don't share session state across tests.

---

**Next up:** [`12-pitfalls-and-2x-migration.md`](12-pitfalls-and-2x-migration.md) — common mistakes + 1.x → 2.x migration cheatsheet.
