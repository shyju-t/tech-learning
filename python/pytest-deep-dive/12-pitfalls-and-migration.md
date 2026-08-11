# 12 — Pitfalls and Migration

**The 60-second version:** This is the "things that bite" file plus migration cheatsheets — for upgrading pytest 7→8→9 and for moving off `unittest`. The most common pytest pitfalls are: mocking the wrong import path, function-scoped expensive fixtures, missing `@pytest.mark.asyncio`, sharing state across tests, and assertion-less tests.

---

## The "things that bite" list

### 1. Mocking the wrong import path

```python
# myapp/handler.py
from myapp.client import fetch    # imported here

def handle():
    return fetch("...")            # uses myapp.handler.fetch (a copy)


# WRONG:
mocker.patch("myapp.client.fetch", return_value={"x": 1})
# RIGHT:
mocker.patch("myapp.handler.fetch", return_value={"x": 1})
```

Patch where the function is *used*, not where it's *defined*. The single most common mocking error.

### 2. Function-scoped expensive fixtures

```python
@pytest.fixture
def db_engine():
    return create_engine(...)    # 200ms × N tests = slow
```

For session-safe resources, use `scope="session"`. See [`02-fixtures.md`](02-fixtures.md).

### 3. `if x:` for nullable values

```python
def test_no_results(client):
    result = client.get("/search?q=nothing")
    if result:    # 0-length JSON list is falsy!
        assert ...
```

Use `is not None` or check shape explicitly.

### 4. Assertion-less tests

```python
def test_x():
    user = create_user("a@b.com")
    # forgot to assert!
```

Test "passes" — runs without error — but verifies nothing. **[8.4+]** returning a non-None value fails (catches some cases). For truly missing assertions, code review and mutation testing help.

### 5. Sharing state between tests

```python
SHARED_LIST = []

def test_a():
    SHARED_LIST.append(1)

def test_b():
    assert len(SHARED_LIST) == 1   # passes if test_a ran first; fails otherwise
```

Tests should be independent. Use fixtures for setup, never module-level state.

### 6. Order-dependent tests

Detected by `pytest-randomly` (which shuffles order). If tests fail with random order, they have hidden dependencies.

Fix: don't rely on test order. Each test should be self-contained.

### 7. Forgetting `@pytest.mark.asyncio`

```python
async def test_x():
    ...    # in pytest 8.4+: error. Before: silently skipped.
```

Either set `asyncio_mode = "auto"` in config, or add the marker.

### 8. Subclassing `unittest.TestCase`

```python
class TestSomething(unittest.TestCase):
    def test_x(self):
        self.assertEqual(1, 1)
```

Works in pytest, but pytest fixtures don't compose with `TestCase`. Refactor to plain class:

```python
class TestSomething:
    def test_x(self):
        assert 1 == 1
```

### 9. `__init__` in test classes

```python
class TestSomething:
    def __init__(self):    # forbidden
        self.x = 1
```

pytest can't instantiate. Use a fixture or `setup_method`.

### 10. Forgetting to register markers

```python
@pytest.mark.slow
def test_x():
    ...
```

```
Warning: PytestUnknownMarkWarning
```

Register in `pyproject.toml`:

```toml
markers = ["slow: tests that take >1s"]
```

Use `--strict-markers` to make the warning an error.

### 11. Mutable parameters in parametrize

```python
@pytest.mark.parametrize("data", [{"x": 1}, {"x": 2}])
def test_modify(data):
    data["modified"] = True   # mutates the shared dict!
```

Don't mutate parametrize values. Use a factory fixture.

### 12. Code after the raise inside `pytest.raises`

```python
with pytest.raises(ValueError):
    operation()
    assert state == "expected"   # never runs!
```

Move assertions outside the `with` block:

```python
with pytest.raises(ValueError):
    operation()
assert state == "expected"
```

### 13. Catching too broadly with `pytest.raises`

```python
with pytest.raises(Exception):    # catches almost anything
    operation()
```

Be specific:

```python
with pytest.raises(ValueError, match="invalid"):
    operation()
```

### 14. Forgetting `expire_on_commit=False` for async DB tests

```python
async with AsyncSession(engine) as session:
    user = await session.scalar(...)
    await session.commit()
    print(user.name)    # may fail — fields expired
```

For tests using async sessions, `expire_on_commit=False`. See [`../sqlalchemy-deep-dive/07-async.md`](../sqlalchemy-deep-dive/07-async.md).

### 15. `time.sleep` in tests

```python
async def test_x():
    time.sleep(1)    # blocks the event loop
```

Use `await asyncio.sleep(1)` in async tests; or restructure to avoid sleeping at all.

### 16. Heavy imports at the top of test files

```python
# tests/test_x.py
import tensorflow as tf    # 2s import
import torch                # 3s import
```

Slow collection. Move imports inside tests or fixtures.

### 17. Test that depends on the current time

```python
def test_today_is_tuesday():
    assert datetime.now().weekday() == 1   # tuesday — fails on other days
```

Fix the time:

```python
@freeze_time("2026-05-12")    # tuesday
def test_today_is_tuesday():
    assert datetime.now().weekday() == 1
```

### 18. Patching at the module level outside tests

```python
# At the top of test file
patch("myapp.handler.fetch", lambda: {"x": 1}).start()
```

Don't do this. Patches outside test scope leak across tests. Use `monkeypatch` or `mocker.patch` (which auto-clean).

### 19. Tests that pass on dev fail on CI

Common causes:
- Different Python version.
- Different platform (Windows vs Linux).
- Missing test dependencies in CI.
- Time-dependent (e.g., tests assuming UTC, CI in different TZ).

Reproducer:

```bash
docker run -it python:3.13 bash
# Recreate CI environment
```

Or in `tox.ini` for matrix testing.

### 20. Tests that work alone but not together

```bash
pytest tests/test_x.py    # passes
pytest                    # fails!
```

State leak between tests. Use:
- `pytest-randomly` to detect order dependence.
- Per-test fixtures with cleanup.

---

## pytest 7 → 8 → 9 migration

### From 7.x to 8.0

**Major changes:**

1. **Improved assertion diffs.** Color and syntax-highlighting in `-vv`.
2. **Stricter collection.** Some old behaviors changed.
3. **`verbosity_assertions` config**.

Most code works without changes. Watch for:
- Collection of test directories — slightly different rules.
- Plugin compatibility — check that plugins are 8-compatible.

### From 8.0 to 8.4

**Major changes:**

1. **Async tests fail without plugin.** Previously: silent skip with warning. Now: hard fail.

   Fix: install `pytest-asyncio` and configure.

2. **Tests returning non-None fail.** Previously: warning. Now: error.

   ```python
   # 8.4+ ERROR
   def test_x():
       return 42
   
   # OK
   def test_x():
       assert compute() == 42
   ```

   Fix: replace `return` with `assert`.

### From 8.x to 9.0

**Major changes:**

1. **Python 3.8 dropped.** Need 3.9+.
2. **More strictness in fixture lookup**.
3. **Plugin compatibility checks** more strict.

Most projects: install pytest 9.x; update plugins; check tests pass.

For specific changes, see the [pytest changelog](https://docs.pytest.org/en/stable/changelog.html).

---

## unittest → pytest migration

For codebases moving from `unittest`:

### 1. pytest can run unittest tests as-is

```bash
pytest    # finds and runs unittest.TestCase subclasses
```

Drop pytest into your project; existing tests still work. Migrate gradually.

### 2. Replace `self.assertEqual` etc. with plain `assert`

```python
# OLD
class TestX(unittest.TestCase):
    def test_thing(self):
        self.assertEqual(1, 1)
        self.assertTrue(value)
        self.assertIsNone(other)
        self.assertRaises(ValueError, fn, arg)

# NEW
class TestX:
    def test_thing(self):
        assert 1 == 1
        assert value
        assert other is None
        with pytest.raises(ValueError):
            fn(arg)
```

### 3. Replace `setUp` / `tearDown` with fixtures

```python
# OLD
class TestX(unittest.TestCase):
    def setUp(self):
        self.client = make_client()
    def tearDown(self):
        self.client.close()
    def test_x(self):
        self.client.do_thing()

# NEW
@pytest.fixture
def client():
    c = make_client()
    yield c
    c.close()

class TestX:
    def test_x(self, client):
        client.do_thing()
```

### 4. Drop `unittest.TestCase` inheritance

```python
class TestX(unittest.TestCase):    # OLD
class TestX:                       # NEW
```

### 5. Replace `subTest` with parametrize

```python
# OLD
class TestX(unittest.TestCase):
    def test_thing(self):
        for value in [1, 2, 3]:
            with self.subTest(value=value):
                self.assertGreater(value, 0)

# NEW
@pytest.mark.parametrize("value", [1, 2, 3])
def test_thing(value):
    assert value > 0
```

### 6. Replace mock decorators with `mocker`

```python
# OLD
from unittest.mock import patch

class TestX(unittest.TestCase):
    @patch("myapp.handler.fetch")
    def test_x(self, mock_fetch):
        mock_fetch.return_value = {"x": 1}
        ...

# NEW
def test_x(mocker):
    mock_fetch = mocker.patch("myapp.handler.fetch")
    mock_fetch.return_value = {"x": 1}
    ...
```

### Migration strategy

1. **Drop pytest in.** Run existing unittest tests.
2. **Migrate one file at a time.** New tests use pytest style; old ones gradually convert.
3. **Convert `setUp/tearDown`** to fixtures first (biggest win).
4. **Replace `assertEqual` etc.** with plain `assert` (often a sed script).
5. **Drop `TestCase` inheritance** last (touches every file).

Don't try to migrate the whole codebase at once. Gradual conversion is fine.

---

## Things to never do

- **Never** subclass `unittest.TestCase` in new pytest code.
- **Never** add `__init__` to a test class.
- **Never** rely on test order — use `pytest-randomly` to verify.
- **Never** mutate parametrize values.
- **Never** put assertions inside a `with pytest.raises():` after the raising line.
- **Never** skip writing assertions ("the test runs, that's enough").
- **Never** use `time.sleep` in async tests.
- **Never** patch at module level outside a test scope.
- **Never** share mutable state across tests via module globals.
- **Never** use `pytest.raises(Exception)` — be specific.
- **Never** ignore deprecation warnings — they predict future breaks.
- **Never** commit `htmlcov/`, `.pytest_cache/`, or `__pycache__/`.

---

## Things to internalize

The pytest mental shortcuts:

- **Plain functions over classes** unless you have a reason to group.
- **Plain `assert`** over assertion methods.
- **Fixtures** over `setUp`/`tearDown`.
- **Parametrize** for multiple cases.
- **Markers** for selection (slow, integration, smoke).
- **`monkeypatch` / `mocker`** for patches that auto-clean.
- **Inject dependencies** when possible; mock when must.
- **Per-test isolation** — fresh state every test.
- **Strict markers** + **strict config** to catch typos.
- **Fast tests** — investigate slow ones.

---

## Debugging by category

When something's wrong, the symptoms point to the area:

| Symptom | Likely cause |
|---------|--------------|
| Tests pass alone, fail together | State leak between tests; use `pytest-randomly` to confirm |
| Tests pass on dev, fail on CI | Environment difference (Python version, TZ, dependencies) |
| Tests pass sometimes, fail sometimes | Flaky — order, timing, or external service issue |
| Slow test runs | Profile with `--durations=10`; check fixture scopes |
| Mock not being applied | Patching wrong import path |
| Fixture not found | Missing `conftest.py` or wrong scope |
| Async test silently skipped | Missing `@pytest.mark.asyncio` or `asyncio_mode = "auto"` |
| `__init__` error in collection | Test class has `__init__` |
| Test imports fail | Missing dev dependencies; check `requirements-dev.txt` |
| Coverage at 0% with xdist | Missing `parallel = true` in coverage config |

When in doubt: turn on `-vv` and read the full traceback. pytest's output is usually informative.

---

## A debug recipe

When a test fails mysteriously:

1. **Run only that test**: `pytest tests/test_x.py::test_y -v`.
2. **Add `-s`** to see print output: `pytest tests/test_x.py::test_y -v -s`.
3. **Add `--showlocals`** for variable values: `pytest tests/test_x.py::test_y -v --showlocals`.
4. **Use `breakpoint()`** in the test to drop into pdb: works directly with pytest.
5. **Check if it's order-dependent**: `pytest --randomly-seed=12345` (different seeds).
6. **Check if it's flaky**: `pytest --reruns=3`.

For reproduction in CI:

```bash
pytest --randomly-seed=42 -p no:randomly -p randomly tests/
```

Pin the seed; rerun to reproduce.

---

## Wrap-up

You've now seen pytest from mental model through pitfalls. The arc:

- **pytest is plain Python** — functions, asserts, fixtures.
- **Fixtures are dependency injection** — the killer feature.
- **Plugins do most of the heavy lifting** — coverage, async, parallel, mocking.
- **Real systems testing** is a fidelity vs speed trade-off.
- **Configuration** in `pyproject.toml` keeps tooling consolidated.

The next move from here: take a real project, add pytest if it's not there. Set up sensible config (`addopts`, markers, coverage). Start writing tests in the modern style. Migrate incrementally if there's an existing unittest suite.

Tests are documentation, safety net, and design tool. pytest makes writing them lightweight enough to actually do.

Good luck.
