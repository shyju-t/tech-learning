# 00 — Mental Model

**The 60-second version:** pytest is a test runner that values **plain Python**: no class hierarchies required, plain `assert` statements, fixtures via dependency injection, and a rich plugin ecosystem. Compared to `unittest` (Java-port-style), pytest is more Pythonic — less ceremony, more leverage. The defining feature is the **fixture system**, which is dependency injection for tests.

---

## What pytest actually is

pytest is two things at once:

1. **A test runner**: discovers test files and functions, runs them, reports results.
2. **A test framework**: provides fixtures, parametrize, markers, plugins.

You can use it as just a runner (write tests as plain functions). You can use the full framework (rich fixtures, parameterization, custom plugins). Most teams use somewhere in between.

The core philosophy:

- **Plain functions over classes.** A test is a function whose name starts with `test_`. No need to subclass anything.
- **Plain assertions.** Use `assert x == y`. pytest rewrites assertions to give detailed failure messages.
- **Dependency injection via fixtures.** Test parameters are wired up automatically.
- **Conventions over configuration.** Discovery just works; configuration is opt-in.
- **Plugins for everything.** ~1300+ plugins; pytest core is intentionally small.

---

## pytest vs unittest

`unittest` is Python's stdlib testing framework. It's modeled on Java's JUnit — class-based, ceremony-heavy.

```python
# unittest style
import unittest

class TestMath(unittest.TestCase):
    def setUp(self):
        self.values = [1, 2, 3]
    
    def test_sum(self):
        self.assertEqual(sum(self.values), 6)
    
    def test_max(self):
        self.assertEqual(max(self.values), 3)
    
    def tearDown(self):
        pass
```

```python
# pytest style
def test_sum():
    assert sum([1, 2, 3]) == 6

def test_max():
    assert max([1, 2, 3]) == 3
```

The pytest version is shorter, clearer, and the assertion failure messages are richer (pytest shows the actual values; unittest shows generic messages).

When to use which:

| Use case | Tool |
|----------|------|
| New project | pytest |
| Library targeting wide compatibility | pytest (stdlib usage isn't a real benefit) |
| Existing unittest codebase | pytest can run unittest tests; migrate gradually |
| Embedded use (no pip allowed) | unittest |
| Need rich plugin ecosystem | pytest |

For the rest of this tutorial: pytest only. unittest gets a brief mention in [`12-pitfalls-and-migration.md`](12-pitfalls-and-migration.md).

---

## What pytest gives you

### 1. Test discovery

```bash
pytest
```

Finds test files matching `test_*.py` or `*_test.py`, classes prefixed `Test`, and functions prefixed `test_`. No registration; no boilerplate.

### 2. Plain `assert`

```python
def test_basic():
    x = 5
    assert x == 6   # FAIL: assert 5 == 6
```

The output:
```
>       assert x == 6
E       assert 5 == 6
```

pytest *rewrites* the AST so failing asserts include the actual values. With `unittest`, you'd write `self.assertEqual(x, 6)` to get the same level of detail.

For complex expressions:

```python
def test_dict():
    actual = {"a": 1, "b": 2}
    expected = {"a": 1, "b": 3}
    assert actual == expected
```

```
>       assert actual == expected
E       AssertionError: assert {'a': 1, 'b': 2} == {'a': 1, 'b': 3}
E         Differing items:
E         {'b': 2} != {'b': 3}
```

The diff is the killer feature — much better than `unittest`'s generic "AssertionError."

### 3. Fixtures (the core feature)

```python
import pytest

@pytest.fixture
def some_data():
    return {"id": 1, "name": "Alice"}

def test_uses_data(some_data):
    assert some_data["id"] == 1
```

The argument `some_data` is wired up by name from a fixture function with the matching name. Cleanup, scoping, and dependency chains all flow naturally.

For deeper coverage, see [`02-fixtures.md`](02-fixtures.md).

### 4. Parametrize

```python
@pytest.mark.parametrize("a,b,expected", [
    (1, 2, 3),
    (-1, 1, 0),
    (0, 0, 0),
])
def test_add(a, b, expected):
    assert a + b == expected
```

One test function, three test cases. Each appears as a separate test in output.

For deeper coverage, see [`03-parametrize.md`](03-parametrize.md).

### 5. Markers

```python
@pytest.mark.skip(reason="not yet implemented")
def test_future_feature():
    ...

@pytest.mark.slow
def test_takes_a_while():
    ...
```

Skip, expected-fail, custom tags for selection. See [`04-markers-and-selection.md`](04-markers-and-selection.md).

### 6. Plugins

```bash
pip install pytest-cov pytest-mock pytest-asyncio pytest-xdist
```

The ecosystem is the long-term win. From DB testing (`pytest-postgresql`) to property-based testing (`hypothesis`) to snapshot testing (`syrupy`) — there's a plugin for nearly every use case.

See [`08-plugins-and-ecosystem.md`](08-plugins-and-ecosystem.md).

---

## How a pytest run actually works

When you type `pytest`, the runner:

1. **Reads configuration** from `pyproject.toml`, `pytest.ini`, or `setup.cfg`.
2. **Walks the project tree** for files matching the test name pattern (default: `test_*.py` and `*_test.py`).
3. **Imports each test module**.
4. **Collects tests** (functions prefixed `test_`, methods on classes prefixed `Test`).
5. **Runs `conftest.py`** hooks at appropriate scopes.
6. **For each test, builds a dependency graph** based on fixture parameters.
7. **Runs each test in collection order**, instantiating fixtures as needed.
8. **Reports results.**

Steps 6–7 are the unique pytest moves: the dependency graph for fixtures, and on-demand instantiation per test. This is what makes `db_session` work the way you expect — created fresh per test (or per session, depending on scope), torn down at the right time.

---

## What pytest is NOT

A list of misuses worth pre-vaccinating against:

### Not a mocking library

pytest doesn't ship a built-in mocking system. It has `monkeypatch` for environment-level mocking, but for full mock objects, use `unittest.mock` (stdlib) or `pytest-mock` (which wraps `unittest.mock`). See [`05-mocking-and-faking.md`](05-mocking-and-faking.md).

### Not an assertion library

pytest's assertion is just Python's `assert`. Some people miss the rich `expect(x).to.equal(y).and.contain(z)` style of jasmine/RSpec — that's not pytest. Plain `assert` plus pytest's diff is the equivalent.

### Not a tox or nox replacement

pytest runs *one* test session in *one* environment. For matrix testing across Python versions / dependency versions, use `tox` or `nox` (which both call pytest internally).

### Not a benchmark / profiling tool

pytest has plugins (`pytest-benchmark`) but pytest itself isn't profiler. For real performance work, use `pytest-benchmark` or dedicated tools.

---

## The pytest mindset

If you internalize three things, the rest follows:

### 1. Fixtures replace setUp/tearDown

In `unittest`, `setUp` runs before every test method on the class. In pytest, fixtures are explicitly requested by name. This is more flexible:

- One test wants the DB; another doesn't. Don't pay for unwanted setup.
- Fixtures compose: `db_session` depends on `db_engine`. One fixture; many tests reuse.
- Scopes (function / class / module / session) control how often fixtures rebuild.

### 2. Tests are documentation

pytest tests read like prose:

```python
def test_user_can_create_account_with_valid_email(client):
    response = client.post("/users", json={"email": "alice@example.com"})
    assert response.status_code == 201

def test_user_creation_rejects_invalid_email(client):
    response = client.post("/users", json={"email": "not-an-email"})
    assert response.status_code == 422
```

The test names and bodies tell you what the system is supposed to do. Treat tests like a *specification*, not just a safety net.

### 3. Plugins do most of the work

For 80% of testing concerns, there's a plugin:

- DB: `pytest-postgresql`, `pytest-django`
- HTTP: `respx`, `vcr.py`
- Async: `pytest-asyncio`, `anyio`
- Mocking: `pytest-mock`
- Coverage: `pytest-cov`
- Parallelism: `pytest-xdist`
- Snapshots: `syrupy`
- Property: `hypothesis`

Don't build what already exists.

---

## What "good" pytest tests look like

```python
import pytest
from datetime import datetime, UTC

@pytest.fixture
def now():
    return datetime(2026, 5, 8, 12, 0, tzinfo=UTC)

@pytest.fixture
def user_factory():
    def make(email: str = "default@example.com", **overrides):
        return User(email=email, name="Default", created_at=datetime.now(UTC), **overrides)
    return make

class TestUserCreation:
    def test_default_user_is_active(self, user_factory):
        user = user_factory()
        assert user.is_active is True

    def test_user_with_email(self, user_factory):
        user = user_factory(email="alice@example.com")
        assert user.email == "alice@example.com"

    @pytest.mark.parametrize("invalid_email", ["", "no-at", "@no-local", "trailing.@x"])
    def test_invalid_email_rejected(self, user_factory, invalid_email):
        with pytest.raises(ValueError, match="Invalid email"):
            user_factory(email=invalid_email)
```

What's good:
- **Named clearly**. `test_default_user_is_active` — read it like a sentence.
- **Fixtures**: `user_factory` is reusable across tests.
- **Parametrize**: 4 invalid emails tested in one definition.
- **Class for grouping**: `TestUserCreation` shows related tests.
- **`pytest.raises` with `match`**: tests both the exception type AND message.
- **No setUp/tearDown**: fixtures handle setup; cleanup happens naturally.

---

## The "test pyramid" mindset

Real codebases have a hierarchy of tests:

```
              ╱╲
             ╱  ╲   E2E (few; slow; high confidence)
            ╱────╲
           ╱      ╲  Integration (some; medium; tests real I/O)
          ╱────────╲
         ╱          ╲ Unit (many; fast; tests pure logic)
        ╱────────────╲
```

For pytest:

- **Unit tests**: fast, no I/O, run on every save.
- **Integration tests**: real DB, real HTTP — testcontainers or local services.
- **End-to-end tests**: full system; usually run separately, not on every commit.

Different markers / configurations for each. The patterns for each are covered later in this tutorial.

---

## A concrete starting test file

```python
# test_email_validator.py
import pytest
from myapp.email_validator import is_valid_email, normalize_email


# Tests as plain functions
def test_normalizes_email_lowercase():
    assert normalize_email("Alice@Example.COM") == "alice@example.com"

def test_normalizes_email_strips_whitespace():
    assert normalize_email("  alice@example.com  ") == "alice@example.com"


# Parametrized for many cases
@pytest.mark.parametrize("email,expected", [
    ("alice@example.com", True),
    ("alice+tag@example.com", True),
    ("alice@example.co.uk", True),
    ("not-an-email", False),
    ("@example.com", False),
    ("alice@", False),
    ("", False),
])
def test_is_valid_email(email: str, expected: bool):
    assert is_valid_email(email) == expected


# Test for exception
def test_normalize_rejects_none():
    with pytest.raises(TypeError):
        normalize_email(None)
```

This is a *production-quality* test file:
- Plain functions; no class.
- Real assertions.
- Parametrize for variations.
- `pytest.raises` for error path.
- Type hints in test signatures (modern style).

---

## What you should be able to do after this tutorial

- [ ] Write tests as plain functions with `assert`.
- [ ] Use fixtures to provide test dependencies cleanly.
- [ ] Choose the right scope (function / class / module / session).
- [ ] Parametrize tests for many input variations.
- [ ] Use markers for skip / expected-fail / custom selection.
- [ ] Mock external dependencies via `monkeypatch` and `pytest-mock`.
- [ ] Test async code with `pytest-asyncio`.
- [ ] Configure pytest via `pyproject.toml` for the whole project.
- [ ] Use `pytest-cov` for coverage with sensible thresholds.
- [ ] Run tests in parallel with `pytest-xdist`.
- [ ] Test real systems (DBs, HTTP) with proper isolation.
- [ ] Diagnose common test issues — flaky tests, slow tests, fixture errors.

---

## Where to find authoritative answers

- **Official pytest docs**: [`docs.pytest.org`](https://docs.pytest.org/) — comprehensive, well-organized.
- **Plugin list**: [`docs.pytest.org/en/stable/reference/plugin_list.html`](https://docs.pytest.org/en/stable/reference/plugin_list.html) — the curated list.
- **Test Driven Development with Python (Percival, Gregory)**: a respected applied testing book.

The official docs are the reference. This tutorial is the narrative.

---

## Interview-ready checklist for the mental model

- [ ] You can articulate pytest's philosophy in 30 seconds.
- [ ] You can compare pytest to unittest on at least three axes.
- [ ] You know fixtures replace setUp/tearDown and *why* that's better.
- [ ] You can describe what pytest does between `pytest` invocation and test run.
- [ ] You can name three things pytest does NOT do (and what to use instead).
- [ ] You know pytest 9.x is current; pytest 8.4+ is the floor for plugin compatibility.

---

**Next up:** [`01-tests-and-discovery.md`](01-tests-and-discovery.md) — test structure, naming, discovery, assertions.
