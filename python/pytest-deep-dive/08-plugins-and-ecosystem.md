# 08 — Plugins and Ecosystem

**The 60-second version:** pytest's strength is the plugin ecosystem — 1300+ plugins available. The most-used: **pytest-cov** (coverage), **pytest-asyncio** (async), **pytest-mock** (mocking), **pytest-xdist** (parallel), **pytest-randomly** (test order randomization). For domain-specific: **pytest-django**, **hypothesis**, **respx**, **freezegun**. Pick what you need; resist over-installing.

---

## The top tier — what most projects need

### pytest-cov — coverage

```bash
pip install pytest-cov
```

```bash
pytest --cov=src --cov-report=term-missing --cov-report=html
```

Adds coverage measurement to test runs. Generates terminal output, HTML reports, XML for CI. See [`09-coverage-and-reporting.md`](09-coverage-and-reporting.md).

### pytest-asyncio — async test support

```bash
pip install pytest-asyncio
```

Required for async tests. See [`06-async-testing.md`](06-async-testing.md).

### pytest-mock — `mocker` fixture

```bash
pip install pytest-mock
```

Wraps `unittest.mock` as a pytest fixture with auto-cleanup. See [`05-mocking-and-faking.md`](05-mocking-and-faking.md).

### pytest-xdist — parallel testing

```bash
pip install pytest-xdist
```

```bash
pytest -n 4              # 4 worker processes
pytest -n auto           # one per CPU core
pytest -n auto --dist=loadfile   # group by file
pytest -n auto --dist=loadgroup  # group by xdist_group marker
```

Distributes tests across multiple processes for speed. See [`10-performance-and-parallel.md`](10-performance-and-parallel.md).

### pytest-randomly — randomize test order

```bash
pip install pytest-randomly
```

Auto-installed effect: shuffles test execution order. Catches tests that depend on order (a real bug class).

```bash
pytest --randomly-seed=12345    # reproducible random order
pytest -p no:randomly             # disable for one run (debugging)
```

Strong recommendation for any non-trivial codebase. Catches "test A pollutes state used by test B" bugs.

---

## The second tier — useful for many projects

### hypothesis — property-based testing

```bash
pip install hypothesis
```

Generates random inputs to test properties. See [`03-parametrize.md`](03-parametrize.md) for the pattern.

```python
from hypothesis import given, strategies as st

@given(st.integers(), st.integers())
def test_addition_commutative(a, b):
    assert a + b == b + a
```

For data structures with invariants (interval libraries, parsers, encoders), invaluable. For business logic, less common.

### freezegun — time mocking

```bash
pip install freezegun
```

Patches `datetime.now()` / `time.time()` system-wide. Useful when you can't refactor to inject a clock. See [`05-mocking-and-faking.md`](05-mocking-and-faking.md).

### respx — HTTP mocking for httpx

```bash
pip install respx
```

```python
import respx
import httpx

@respx.mock
async def test_api():
    respx.get("https://api.example.com/x").mock(
        return_value=httpx.Response(200, json={"x": 1})
    )
    async with httpx.AsyncClient() as client:
        r = await client.get("https://api.example.com/x")
    assert r.json() == {"x": 1}
```

Pattern-based HTTP mocking. Cleaner than monkeypatching the client.

For `requests` (sync), use `responses` instead.

### vcr.py — record and replay HTTP

```bash
pip install vcrpy
```

```python
import vcr

@vcr.use_cassette("cassettes/test_api.yaml")
def test_api():
    response = httpx.get("https://api.example.com")
    assert response.status_code == 200
```

First run hits the real API; saves the response. Subsequent runs replay. For testing against unstable APIs.

Watch out: cassettes can leak credentials. Use `filter_headers` to scrub.

### pytest-env — env vars from config

```bash
pip install pytest-env
```

```toml
[tool.pytest.ini_options]
env = [
    "DATABASE_URL=postgresql://test/test",
    "API_KEY=test-key",
]
```

Sets env before any test runs. Alternative to `monkeypatch.setenv` in fixtures.

### pytest-sugar — nicer output

```bash
pip install pytest-sugar
```

Auto-installed effect: progress bar, colored output, instant failure display. Cosmetic but pleasant.

---

## Domain-specific plugins

### pytest-django — Django integration

```bash
pip install pytest-django
```

Provides:
- `db` fixture (transactional DB).
- `client` fixture (Django test client).
- `settings` fixture (override settings).
- Auto-configuration for Django.

For Django projects, essential.

### pytest-postgresql — managed Postgres for tests

```bash
pip install pytest-postgresql
```

Spins up a Postgres instance for tests; provides `postgresql` fixture. Alternative to testcontainers.

### pytest-redis — managed Redis

```bash
pip install pytest-redis
```

Same idea, for Redis.

### pytest-docker — manage Docker compose for integration tests

```bash
pip install pytest-docker
```

Starts/stops `docker-compose` services around tests. Alternative to testcontainers.

### testcontainers (Python lib, not pytest plugin)

```bash
pip install testcontainers
```

```python
from testcontainers.postgres import PostgresContainer

@pytest.fixture(scope="session")
def postgres_container():
    with PostgresContainer("postgres:16") as pg:
        yield pg
```

Spins up real services in Docker. The most flexible option for integration testing.

For deeper DB testing patterns, see [`../sqlalchemy-deep-dive/11-testing.md`](../sqlalchemy-deep-dive/11-testing.md).

### pytest-snapshot / syrupy — snapshot testing

```bash
pip install syrupy
```

```python
def test_response_shape(client, snapshot):
    response = client.get("/users/1")
    assert response.json() == snapshot
```

First run records the snapshot. Later runs compare. Useful for:
- Prompt templates (catch unintended changes).
- API responses (catch schema drift).
- Generated configurations.

Update snapshots: `pytest --snapshot-update` (review the diff before committing).

### pytest-benchmark — performance tests

```bash
pip install pytest-benchmark
```

```python
def test_perf(benchmark):
    result = benchmark(my_function, arg1, arg2)
    assert result == expected
```

Measures execution time across many runs; flags regressions. Useful for libraries where performance matters.

### pytest-html — HTML reports

```bash
pip install pytest-html
```

```bash
pytest --html=report.html --self-contained-html
```

For sharing test results with non-engineers. Alternative: JUnit XML for CI dashboards.

---

## Plugins to install per use case

For typical projects:

### Web app (FastAPI / Django / Flask)

```bash
pip install pytest pytest-cov pytest-asyncio pytest-mock pytest-randomly respx
```

For Django:
```bash
pip install pytest-django
```

### Data / ML project

```bash
pip install pytest pytest-cov pytest-mock pytest-randomly hypothesis
```

Add `freezegun` if time-related logic.

### Library

```bash
pip install pytest pytest-cov pytest-mock hypothesis pytest-benchmark
```

Plus `pytest-xdist` for fast feedback.

### Service with external integrations

```bash
pip install pytest pytest-cov pytest-asyncio pytest-mock respx vcrpy
pip install testcontainers       # for real DB / Redis
```

---

## How to find a plugin

Official plugin list: [docs.pytest.org/en/stable/reference/plugin_list.html](https://docs.pytest.org/en/stable/reference/plugin_list.html). Curated.

Search PyPI for `pytest-*`. Most active plugins have recent releases (last year).

Stack Overflow: search "pytest [your problem]." Common needs have established solutions.

---

## When NOT to install a plugin

For some concerns, plugins add friction without much value:

### Simple time mocking

If you can inject a clock, do it. `freezegun` is for cases where you can't.

### Simple HTTP mocking

For one or two HTTP calls, `monkeypatch` or `mocker.patch` may suffice. `respx` shines when you have many calls or complex routing.

### Coverage in tiny projects

For a 200-line script, manual review of test coverage may be enough. `pytest-cov` makes sense once tests are organized and there are real coverage gaps to surface.

### Specialized libraries with built-in test helpers

Some libraries (Django, Flask, SQLAlchemy) ship with test helpers. Use those instead of inventing.

---

## Writing your own plugin (briefly)

A plugin is a Python package that registers hooks:

```python
# mypytestplugin/__init__.py
import pytest

def pytest_addoption(parser):
    parser.addoption("--my-flag", action="store_true")

def pytest_collection_modifyitems(config, items):
    if config.getoption("--my-flag"):
        for item in items:
            item.add_marker(pytest.mark.special)

@pytest.fixture
def my_fixture():
    return SomethingShared()
```

Distribute via `setup.py` / `pyproject.toml` with an entry point:

```toml
[project.entry-points."pytest11"]
my_plugin = "mypytestplugin"
```

Other people `pip install mypytestplugin` and the plugin auto-loads.

For most teams, a `conftest.py` at the repo root achieves the same thing without packaging. Reserve real plugins for cross-project sharing.

---

## A typical `pyproject.toml` with plugins

```toml
[project]
dependencies = ["fastapi", "sqlalchemy", "..."]

[project.optional-dependencies]
test = [
    "pytest>=9.0",
    "pytest-cov>=7.0",
    "pytest-asyncio>=0.25",
    "pytest-mock>=3.14",
    "pytest-randomly",
    "respx>=0.20",
    "freezegun",
    "hypothesis",
    "testcontainers",
]

[tool.pytest.ini_options]
required_plugins = [
    "pytest-cov",
    "pytest-asyncio",
    "pytest-mock",
]
addopts = ["-ra", "--strict-markers", "--cov=src"]
asyncio_mode = "auto"
```

Install with `pip install -e ".[test]"`.

The `required_plugins` list ensures CI fails if dependencies aren't installed.

---

## Interview-ready checklist

- [ ] You know `pytest-cov`, `pytest-asyncio`, `pytest-mock` are the table-stakes plugins.
- [ ] You use `pytest-xdist` for parallel test execution.
- [ ] You use `pytest-randomly` to catch order-dependent tests.
- [ ] You can use `respx` / `vcr.py` for HTTP mocking.
- [ ] You can use `hypothesis` for property-based testing.
- [ ] You can use `freezegun` for time mocking.
- [ ] You know `testcontainers` for real-DB testing.
- [ ] You can list `required_plugins` in `pyproject.toml`.

---

**Next up:** [`09-coverage-and-reporting.md`](09-coverage-and-reporting.md) — coverage measurement and reporting.
