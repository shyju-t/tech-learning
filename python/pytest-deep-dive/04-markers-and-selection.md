# 04 — Markers and Selection

**The 60-second version:** Markers tag tests with metadata. Built-in: `skip`, `xfail`, `skipif`, `parametrize`, `usefixtures`. Custom markers (e.g., `slow`, `integration`) let you select subsets via `-m`. `-k` selects by name pattern. Combined, they let you run "everything except slow tests" or "only integration tests on tuesday."

---

## Built-in markers

### `skip` — always skip

```python
import pytest

@pytest.mark.skip(reason="not yet implemented")
def test_future_feature():
    ...
```

Skipped tests show as `s` in default output, `SKIPPED` with `-v`. The reason is shown.

### `skipif` — skip conditionally

```python
import sys

@pytest.mark.skipif(sys.version_info < (3, 12), reason="requires 3.12+")
def test_pep_695_syntax():
    ...

@pytest.mark.skipif("sys.platform == 'win32'", reason="not on Windows")
def test_unix_only():
    ...
```

The condition can be an expression or a string. Strings are evaluated lazily — useful when the condition imports something specific.

### `xfail` — expected failure

```python
@pytest.mark.xfail(reason="known bug, see #1234")
def test_known_buggy():
    assert wrong_function() == correct_value   # currently fails

@pytest.mark.xfail(strict=True)
def test_must_fail():
    raise ValueError()   # if this somehow passes, the test fails
```

`xfail` tests show as `x` (expected fail) or `X` (unexpected pass).

`strict=True`: if the test passes when it shouldn't, mark the test run as failed. Useful for tracking bugs you've fixed but haven't yet flipped the marker on.

### Skip during execution

```python
def test_x():
    if not has_gpu():
        pytest.skip("No GPU available")
    
    # Test code here
```

Useful for runtime conditions you can't determine at decorator time.

### `pytest.fail` and `pytest.exit`

```python
def test_x():
    if bad_state:
        pytest.fail("Setup invalid")    # marks as failed; continues
    if catastrophic:
        pytest.exit("Stopping the run")    # exits the entire pytest run
```

`fail` is rare; `exit` is rare and dramatic.

---

## Custom markers

### Defining markers

You can mark a test with anything:

```python
@pytest.mark.slow
def test_takes_a_while():
    ...

@pytest.mark.integration
def test_real_db():
    ...

@pytest.mark.smoke
def test_critical_path():
    ...
```

But pytest will warn unless you register them. In `pyproject.toml`:

```toml
[tool.pytest.ini_options]
markers = [
    "slow: tests that take more than 1 second",
    "integration: tests that hit real external services",
    "smoke: critical-path tests that should always pass",
]
```

Now `pytest --strict-markers` errors on unknown markers — catches typos.

### Selecting by marker

```bash
pytest -m slow                    # only slow tests
pytest -m "not slow"              # everything except slow
pytest -m "slow and integration"  # both markers
pytest -m "slow or integration"   # either marker
```

Common idioms:
- `pytest -m "not slow"` for fast feedback during development.
- `pytest -m smoke` in deploy pipeline for quick safety check.
- `pytest -m integration` for the integration test job in CI.

### Combining markers with parametrize

Apply markers to specific parametrize cases:

```python
@pytest.mark.parametrize("input,expected", [
    (1, 1),
    (2, 4),
    pytest.param(3, 9, marks=pytest.mark.slow),
    pytest.param(100_000, 10_000_000_000, marks=[pytest.mark.slow, pytest.mark.skip("too slow")]),
])
def test_square(input, expected):
    assert input ** 2 == expected
```

Individual rows can carry their own marks.

---

## Selection by name (`-k`)

```bash
pytest -k "auth"                       # tests whose name contains "auth"
pytest -k "auth and not slow"          # combined logic
pytest -k "test_login or test_logout"  # multiple names
pytest -k "TestUser"                   # match a class name
```

`-k` matches against test name (including class and parametrize ID). It's a Python expression evaluated against test names.

Useful for ad-hoc scoping while debugging:

```bash
pytest -k "create_user" -v
```

---

## `usefixtures` marker

Apply a fixture without taking it as a parameter:

```python
@pytest.fixture
def setup_database(db_session):
    db_session.execute("INSERT ...")

@pytest.mark.usefixtures("setup_database")
def test_query(db_session):
    # setup_database has already run; we don't need it as a parameter
    result = db_session.execute("SELECT ...").scalar()
    assert result == ...
```

Use when you want the *side effects* of a fixture but don't need the value.

For class-level:

```python
@pytest.mark.usefixtures("setup_database")
class TestQueries:
    def test_one(self, db_session):
        ...
    def test_two(self, db_session):
        ...
```

Every method in the class gets `setup_database`. Cleaner than adding it to each method.

---

## Default markers via config

Auto-apply markers based on path or name:

```toml
[tool.pytest.ini_options]
markers = [
    "slow: tests that take >1s",
    "integration: tests that hit real services",
]

# Auto-mark anything in tests/integration as integration
collect_ignore_glob = ["tests/integration/*"]
```

Or via a `conftest.py` hook:

```python
# tests/integration/conftest.py
import pytest

def pytest_collection_modifyitems(items):
    for item in items:
        item.add_marker(pytest.mark.integration)
```

Now everything in `tests/integration/` is auto-marked. Saves repetition.

---

## Skipping in CI but running locally (or vice versa)

Common pattern — slow / external tests run only in CI:

```python
import os

is_ci = os.environ.get("CI") == "true"

@pytest.mark.skipif(not is_ci, reason="only runs in CI")
def test_real_external_api():
    ...

@pytest.mark.skipif(is_ci, reason="don't run in CI")
def test_local_only_thing():
    ...
```

Or via markers + CI config:

```bash
# Locally
pytest -m "not slow"

# In CI
pytest    # runs everything including slow
```

The choice depends on your team's preferences.

---

## A pattern: tiered test runs

```toml
[tool.pytest.ini_options]
markers = [
    "smoke: critical fast tests; always run",
    "fast: unit tests; <100ms each",
    "slow: integration tests; >1s",
    "external: hits real third-party services",
]
```

Tiers:
1. **Smoke** (during development): `pytest -m smoke` — runs in seconds.
2. **Fast** (on every commit): `pytest -m "not slow and not external"` — runs in <1 minute.
3. **Slow** (PR builds): `pytest -m "not external"` — full slow tests, no external calls.
4. **External** (nightly / pre-deploy): `pytest` — everything including external.

Each tier is a different CI job with its own SLA.

---

## A worked example

```python
# test_user_service.py
import pytest
from datetime import datetime, UTC

from myapp.user_service import UserService


# Critical-path smoke test
@pytest.mark.smoke
def test_create_user_returns_user_with_id(make_user_service):
    service = make_user_service()
    user = service.create_user("alice@example.com")
    assert user.id is not None


# Fast unit tests
def test_create_user_normalizes_email(make_user_service):
    service = make_user_service()
    user = service.create_user("  Alice@Example.com  ")
    assert user.email == "alice@example.com"


@pytest.mark.parametrize("email", ["", "no-at", "@example.com"])
def test_create_user_rejects_invalid_email(make_user_service, email):
    service = make_user_service()
    with pytest.raises(ValueError):
        service.create_user(email)


# Slow / integration test
@pytest.mark.integration
def test_user_persists_to_real_database(real_db_service):
    user = real_db_service.create_user("alice@example.com")
    
    # Re-load from DB
    loaded = real_db_service.get_user(user.id)
    assert loaded.email == "alice@example.com"


# External — calls a real email provider
@pytest.mark.external
def test_welcome_email_sends(real_smtp_service):
    service = real_smtp_service
    service.send_welcome_email("test+ci@example.com")
    
    # Check it actually sent (fragile in tests — usually skip or use a mailbox-trap service)
    ...


# Skip on Windows
@pytest.mark.skipif("sys.platform == 'win32'", reason="needs Unix")
def test_signal_handler():
    ...


# Known-broken test
@pytest.mark.xfail(reason="bug #4321")
def test_edge_case_fails_currently():
    assert tricky_function() == "correct"


# Class-level marker
@pytest.mark.integration
class TestUserSearch:
    def test_simple_search(self, real_db_service):
        ...
    
    def test_paginated_search(self, real_db_service):
        ...
```

This file shows: smoke / fast / integration / external / skipif / xfail / class-level marker. A real production test file uses similar variety.

In CI:

```yaml
# .github/workflows/test.yml
- name: Smoke tests
  run: pytest -m smoke

- name: Fast tests
  run: pytest -m "not slow and not external"

- name: Integration tests
  run: pytest -m "integration and not external"

- name: All tests (nightly)
  run: pytest    # runs everything
```

Different jobs, different scopes.

---

## Common pitfalls

### Forgetting to register markers

```python
@pytest.mark.slow
def test_x():
    ...
```

```
Warning: PytestUnknownMarkWarning: Unknown pytest.mark.slow
```

Register in `pyproject.toml`:

```toml
[tool.pytest.ini_options]
markers = ["slow: tests that take a while"]
```

Or use `--strict-markers` to make typos errors:

```toml
addopts = "--strict-markers"
```

### Misusing `xfail` for new features

```python
@pytest.mark.xfail
def test_new_feature_we_havent_implemented():
    ...
```

`xfail` is for *known bugs you intend to fix*. For features you haven't built, use `skip`:

```python
@pytest.mark.skip(reason="feature not yet implemented; see #1234")
def test_new_feature():
    ...
```

`xfail` shows in green when failing — implies "this is expected." Skip is "we know about it; not running."

### Skipping silently

```python
@pytest.mark.skipif(sys.platform == "win32", reason="...")
def test_unix():
    ...
```

If you skip without checking, you might have a wall of skipped tests that no one notices. Periodically check skipped tests:

```bash
pytest -v --no-header | grep SKIPPED
```

Or use `--runxfail` to actually run xfailed tests once a release.

### Marker name collisions

Different teams using the same marker name for different things. Standardize markers in `pyproject.toml` per project; keep names team-meaningful.

### Selection by `-k` matching unintended tests

```bash
pytest -k "user"
```

This matches `test_user_creation`, `test_admin_user`, `TestUserService.test_x` — anything with "user" in the path. Be specific:

```bash
pytest -k "test_user_creation"      # exact name
pytest -k "TestUserService and not test_admin"   # narrow it
```

### Combining `-m` and `-k`

```bash
pytest -m slow -k "auth"
```

This runs tests that have `@pytest.mark.slow` AND match "auth" in name. Make sure that's what you want.

---

## Interview-ready checklist

- [ ] You can use `@pytest.mark.skip`, `skipif`, `xfail`.
- [ ] You define custom markers in `pyproject.toml`.
- [ ] You use `-m marker_name` to select.
- [ ] You use `-k name_pattern` for ad-hoc selection.
- [ ] You apply markers to parametrize cases via `pytest.param(..., marks=...)`.
- [ ] You use `usefixtures` for fixtures that have side effects but no return value needed.
- [ ] You set up tiered CI (smoke / fast / slow / external).
- [ ] You enable `--strict-markers` to catch typos.

---

**Next up:** [`05-mocking-and-faking.md`](05-mocking-and-faking.md) — `monkeypatch`, `pytest-mock`, and the fake-vs-mock discussion.
