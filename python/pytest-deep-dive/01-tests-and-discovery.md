# 01 — Tests and Discovery

**The 60-second version:** A test is a function whose name starts with `test_`, in a file matching `test_*.py` or `*_test.py`. pytest discovers tests automatically — no registration. Use plain `assert`; pytest rewrites assertions for rich failure messages. `pytest.raises` checks for exceptions. Group related tests in classes prefixed `Test` (no inheritance needed).

---

## Test discovery

```bash
pytest                      # run everything in the current dir
pytest tests/               # specific directory
pytest tests/test_auth.py   # specific file
pytest tests/test_auth.py::test_login   # specific test
pytest tests/test_auth.py::TestLogin    # specific class
pytest tests/test_auth.py::TestLogin::test_valid_credentials   # specific method
```

Discovery rules (defaults):
- Files: `test_*.py` or `*_test.py`.
- Classes: `Test*` (no `__init__`; no need to inherit anything).
- Functions / methods: `test_*`.

Files matching are imported and scanned. Each test function gets collected and run.

### Configuring discovery

`pyproject.toml`:

```toml
[tool.pytest.ini_options]
testpaths = ["tests"]
python_files = "test_*.py"
python_classes = "Test*"
python_functions = "test_*"
```

`testpaths` is the entry point — pytest only searches these directories.

`python_files`, `python_classes`, `python_functions` let you override the defaults if your team has different conventions. Most teams stick with defaults.

---

## Test structure conventions

A typical project layout:

```
my_project/
├── pyproject.toml
├── src/
│   └── myapp/
│       ├── __init__.py
│       ├── auth.py
│       └── billing.py
└── tests/
    ├── __init__.py
    ├── conftest.py            # shared fixtures
    ├── test_auth.py
    ├── test_billing.py
    └── integration/
        ├── conftest.py
        └── test_full_flow.py
```

Conventions to internalize:
- **Tests live in `tests/`**, parallel to `src/`. Some teams put tests next to source files; both work.
- **`conftest.py`** lives at the root of `tests/` and contains shared fixtures. See [`02-fixtures.md`](02-fixtures.md) and [`07-configuration.md`](07-configuration.md).
- **Subdirectories** for organization (e.g., `unit/`, `integration/`). Each can have its own `conftest.py`.
- **`__init__.py` in tests/** is optional; modern pytest doesn't require it. But it can affect test isolation in subtle ways.

---

## Plain `assert` and rich failure messages

```python
def test_basic():
    assert 1 + 1 == 2

def test_with_data():
    user = {"name": "Alice", "age": 30}
    assert user["age"] == 30
    assert "Alice" in user.values()
```

When an assertion fails, pytest shows the actual values:

```python
def test_diff():
    expected = {"a": 1, "b": 2}
    actual = {"a": 1, "b": 3, "c": 4}
    assert actual == expected
```

```
>       assert actual == expected
E       AssertionError: assert {'a': 1, 'b': 3, 'c': 4} == {'a': 1, 'b': 2}
E         Common items:
E         {'a': 1}
E         Differing items:
E         {'b': 3} != {'b': 2}
E         Right contains 1 fewer items, has 1 missing item:
E         {'c': 4}
```

The diff is generated automatically. No need to write `self.assertDictEqual(...)`.

### Assertion rewriting

pytest rewrites `assert` statements at import time to capture the surrounding context. So:

```python
assert x == y
```

…becomes (conceptually):

```python
if not x == y:
    raise AssertionError(f"assert {x!r} == {y!r}")
```

This is why you don't need pytest-specific assertion methods. Plain `assert` works everywhere.

**[8.0+]** Improved diffs: in `-vv` mode, diffs are colorized and Python code in error reports is syntax-highlighted.

```bash
pytest -vv      # very verbose, color diffs
```

---

## `pytest.raises` for exceptions

When the expected behavior is to raise:

```python
import pytest

def test_division_by_zero():
    with pytest.raises(ZeroDivisionError):
        1 / 0

def test_with_match():
    with pytest.raises(ValueError, match="invalid literal"):
        int("not a number")

def test_inspect_exception():
    with pytest.raises(KeyError) as excinfo:
        d = {"a": 1}
        d["b"]
    assert "b" in str(excinfo.value)
```

Things to know:
- The `match` argument is a regex matched against `str(exception)`.
- `excinfo.value` is the exception instance.
- `excinfo.type` is the exception class.
- `excinfo.traceback` is the traceback.

**Watch out:** any code *after* the raise inside the `with` block doesn't execute. If you want to verify additional state, do it after the `with` block.

```python
# WRONG — never reaches the second assertion
with pytest.raises(ValueError):
    operation()
    assert state == "expected"   # never runs!

# RIGHT
with pytest.raises(ValueError) as exc:
    operation()
assert exc.match("expected pattern")
assert state == "expected"
```

### Excepting groups (3.11+)

For `ExceptionGroup`, use `pytest.raises` with the group:

```python
def test_exception_group():
    with pytest.raises(ExceptionGroup) as exc:
        raise ExceptionGroup("multiple", [ValueError("a"), KeyError("b")])
    assert len(exc.value.exceptions) == 2
```

Or `pytest.raises(*, group=...)` for matching specific exceptions inside the group:

```python
with pytest.raises(ValueError):
    ...   # whatever raises an ExceptionGroup containing ValueError
```

(pytest 8+ handles ExceptionGroup unwrapping automatically in many cases.)

---

## `pytest.warns` for warnings

```python
import warnings

def test_deprecation_warning():
    with pytest.warns(DeprecationWarning, match="use_x"):
        old_function()
```

Same shape as `pytest.raises`, but for warnings.

---

## `pytest.approx` for float comparisons

Float arithmetic is imprecise. `==` for floats is unsafe.

```python
def test_floats():
    assert 0.1 + 0.2 == 0.3   # FAILS — 0.30000000000000004

def test_floats_correct():
    assert 0.1 + 0.2 == pytest.approx(0.3)
    # or with tolerance:
    assert 0.1 + 0.2 == pytest.approx(0.3, abs=1e-9)
```

For collections:

```python
assert [0.1 + 0.2] == pytest.approx([0.3])
assert {"a": 0.1 + 0.2} == pytest.approx({"a": 0.3})
```

Use `pytest.approx` whenever floats are involved.

---

## Classes for grouping (no inheritance!)

```python
class TestUserCreation:
    def test_creates_user(self, db_session):
        user = create_user("alice@example.com")
        assert user.id is not None
    
    def test_rejects_duplicate_email(self, db_session):
        create_user("alice@example.com")
        with pytest.raises(IntegrityError):
            create_user("alice@example.com")
```

Notes:
- **No inheritance from `unittest.TestCase`.** That changes pytest behavior — fixtures don't work the way you expect on `TestCase` subclasses.
- **`self` is a required first argument.** Methods, not functions.
- **`__init__` is forbidden** — pytest can't instantiate classes with `__init__`. (You'd get a collection error.)
- **Fixtures are wired via parameter name**, same as for functions.

When to use classes:
- Group related tests visually.
- Share class-scoped fixtures.
- Use `setup_method` / `teardown_method` (rare; usually fixtures are better).

When NOT:
- Just because. Plain functions are fine.
- "Setup once, share state across tests" — usually a fixture is cleaner.

### Setup/teardown methods

If you really want them:

```python
class TestSomething:
    def setup_method(self, method):
        """Runs before each test method."""
        self.client = make_client()
    
    def teardown_method(self, method):
        """Runs after each test method."""
        self.client.close()
    
    def test_one(self):
        self.client.do_thing()
```

But fixtures are cleaner:

```python
@pytest.fixture
def client():
    c = make_client()
    yield c
    c.close()

class TestSomething:
    def test_one(self, client):
        client.do_thing()
```

The fixture form is more flexible — different tests can use different fixtures.

---

## Test return values **[8.4+]**

```python
def test_something():
    return 42   # ERROR in pytest 8.4+
```

Tests must return `None` (implicitly). Returning anything else used to warn; now it errors. The reason: returning a value from a test usually means you forgot to assert.

If you want to compute and check:

```python
def test_something():
    result = compute()
    assert result == 42   # don't return; assert
```

---

## Output and verbosity

```bash
pytest                  # default: dots for pass, F for fail, etc.
pytest -v               # verbose: one line per test with name
pytest -vv              # very verbose: more detail in diffs and reports
pytest -q               # quiet: minimal output
pytest -s               # disable output capture (see print() output)
pytest --tb=short       # short tracebacks
pytest --tb=line        # one-line tracebacks
pytest --tb=no          # no tracebacks at all
pytest -x               # stop on first failure
pytest --maxfail=3      # stop after 3 failures
pytest -k "auth"        # only tests whose names match "auth"
pytest -k "auth and not slow"  # combine with logic
pytest -m slow          # only tests with @pytest.mark.slow
pytest --collect-only   # show what would run, don't run it
pytest --co -q          # short for above (cleaner output)
```

For day-to-day work:
- `pytest -v -x` while debugging.
- `pytest` for the full run.
- `pytest -k "..."` to scope to a topic.
- `pytest --co` to see what tests exist.

---

## Print and log capture

By default, pytest captures stdout/stderr per test, only showing on failure:

```python
def test_with_print():
    print("hello")
    assert 1 == 2
```

When this fails:
```
========= Captured stdout =========
hello
```

You see the output, but only on failure. To see it always: `pytest -s`.

For logs (logging module):

```python
import logging

def test_with_log(caplog):
    with caplog.at_level(logging.INFO):
        logging.getLogger().info("hello")
    assert "hello" in caplog.text
```

`caplog` is a built-in fixture that captures log records.

---

## Naming conventions

Good test names are sentences:

```python
# OK but vague
def test_user():

# Better — describes behavior
def test_user_creation_with_valid_email():

# Best — full sentence
def test_user_creation_with_valid_email_returns_201():
```

Patterns to use:
- `test_<unit>_<does_what>_<under_what_condition>`
- `test_<does_what>_when_<condition>`

Examples:
- `test_login_returns_200_with_valid_credentials`
- `test_login_returns_401_with_invalid_password`
- `test_password_reset_creates_one_time_token`

The test name should tell you what the system does in plain English.

---

## A complete file showing patterns

```python
# test_email_validator.py
import pytest
import logging

from myapp.email_validator import is_valid_email, normalize_email, validate_or_raise


# Plain function tests
def test_normalizes_lowercase():
    assert normalize_email("Alice@Example.COM") == "alice@example.com"


def test_normalizes_strips_whitespace():
    assert normalize_email("  alice@example.com  ") == "alice@example.com"


# Parametrized
@pytest.mark.parametrize("email,expected", [
    ("alice@example.com", True),
    ("alice+tag@example.com", True),
    ("not-an-email", False),
    ("@example.com", False),
    ("", False),
])
def test_is_valid_email(email: str, expected: bool):
    assert is_valid_email(email) == expected


# Exception
def test_validate_or_raise_rejects_invalid():
    with pytest.raises(ValueError, match="Invalid email"):
        validate_or_raise("not-an-email")


def test_validate_or_raise_returns_normalized():
    result = validate_or_raise("  Alice@Example.COM  ")
    assert result == "alice@example.com"


# Float comparison
def test_calculates_score():
    score = compute_quality_score("alice@example.com")
    assert score == pytest.approx(0.95, abs=0.01)


# Class for grouping
class TestEdgeCases:
    def test_unicode_local(self):
        assert is_valid_email("名前@example.com")
    
    def test_internationalized_domain(self):
        assert is_valid_email("alice@日本.jp")
    
    def test_max_length(self):
        long_email = "a" * 64 + "@example.com"
        assert is_valid_email(long_email)


# Logging capture
def test_logs_warning_on_unusual_format(caplog):
    with caplog.at_level(logging.WARNING):
        is_valid_email("a@b")    # no TLD; unusual but technically valid
    assert "no TLD" in caplog.text
```

This file shows: plain tests, parametrize, exceptions, approx, classes, log capture. The variety is normal for a real test file.

---

## Common pitfalls

### Subclassing `unittest.TestCase`

```python
import unittest

class TestSomething(unittest.TestCase):
    def test_x(self):
        self.assertEqual(1, 1)
```

This *works* in pytest (it can run unittest tests), but pytest fixtures don't work on `TestCase` subclasses. You're missing pytest's main benefit.

**Migration**: drop `unittest.TestCase`. Replace `self.assertEqual(a, b)` with `assert a == b`.

### Adding `__init__` to a test class

```python
class TestSomething:
    def __init__(self):    # FORBIDDEN
        self.x = 1
```

pytest can't instantiate a test class with `__init__`. You get a collection error.

If you need shared state, use a fixture or `setup_method`.

### Tests with side effects on each other

```python
SHARED_STATE = []

def test_one():
    SHARED_STATE.append(1)
    assert len(SHARED_STATE) == 1

def test_two():
    SHARED_STATE.append(2)
    assert len(SHARED_STATE) == 1   # FAILS if test_one ran first!
```

Tests should be independent. State should not leak between tests. Use fixtures.

### Forgetting to assert

```python
def test_thing():
    result = compute_thing()
    # Forgot to assert!
```

In pytest 8.4+, returning any non-None value from a test errors. But just *running* the function without asserting still "passes" — the test is silently doing nothing.

Mitigation: use a code coverage tool to spot tests with no assertions. Or use mutation testing tools.

### Catching the wrong exception

```python
def test_raises():
    with pytest.raises(Exception):
        operation()
```

`Exception` catches almost anything. If `operation` has a bug that raises `KeyError` instead of the expected `ValueError`, the test still "passes." Always be specific:

```python
with pytest.raises(ValueError, match="invalid"):
    operation()
```

### Code after the `raise` inside `pytest.raises`

```python
with pytest.raises(ValueError):
    do_thing()
    assert state == "expected"    # never runs!
```

The `assert` is unreachable because `do_thing()` raised. Move assertions outside:

```python
with pytest.raises(ValueError):
    do_thing()
assert state == "expected"   # now this runs
```

### Long tests

```python
def test_full_flow():
    # 200 lines of test
    ...
```

Long tests are hard to debug when they fail. Split into smaller, focused tests. Use fixtures to share setup.

---

## Interview-ready checklist

- [ ] You can write tests as plain functions with `assert`.
- [ ] You know the discovery rules (`test_*.py`, `Test*`, `test_*`).
- [ ] You use `pytest.raises(Exception, match="...")` for error path tests.
- [ ] You use `pytest.approx` for float comparisons.
- [ ] You use classes for grouping (without inheriting `TestCase`).
- [ ] You don't add `__init__` to test classes.
- [ ] You name tests as sentences describing what the system does.
- [ ] You configure `testpaths` in `pyproject.toml`.

---

**Next up:** [`02-fixtures.md`](02-fixtures.md) — the killer feature.
