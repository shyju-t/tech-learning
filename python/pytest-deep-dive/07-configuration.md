# 07 — Configuration

**The 60-second version:** Configure pytest in `pyproject.toml` (modern preference) or `pytest.ini`. Set `testpaths`, `addopts`, custom markers, async mode. `conftest.py` files share fixtures hierarchically. Use `--strict-markers` and `--strict-config` to catch typos.

---

## `pyproject.toml` — the modern way

```toml
[tool.pytest.ini_options]
# Where to look for tests
testpaths = ["tests"]

# Default arguments to pytest invocations
addopts = [
    "-ra",                       # show short summary for failed/skipped/error
    "--strict-markers",          # error on unknown markers
    "--strict-config",           # error on unknown config options
    "--showlocals",              # show local variables in tracebacks
    "--tb=short",                # short tracebacks
]

# Match these for test discovery
python_files = ["test_*.py", "*_test.py"]
python_classes = ["Test*"]
python_functions = ["test_*"]

# Custom markers (registered)
markers = [
    "slow: tests that take >1s",
    "integration: tests that hit real services",
    "smoke: critical-path tests; always run",
]

# Async (pytest-asyncio)
asyncio_mode = "auto"

# Filter warnings
filterwarnings = [
    "error",                                    # turn all warnings into errors
    "ignore::DeprecationWarning:third_party",  # except for third party
]

# Logging in tests
log_cli = false                          # don't show logs by default
log_cli_level = "INFO"
log_cli_format = "%(asctime)s [%(levelname)8s] %(message)s"

# Min version
minversion = "9.0"

# Coverage (if pytest-cov)
# Configured separately under [tool.coverage.*]
```

This is a sane default config for most projects. Adjust the markers and `addopts` based on your workflow.

### Why `pyproject.toml` over `pytest.ini`

- **Single file**: `pyproject.toml` already exists for packaging (build-system, dependencies). Putting pytest config there keeps tooling consolidated.
- **TOML is readable** and structured (lists, dicts).
- **Modern Python tooling** (ruff, mypy, etc.) all use `pyproject.toml`. Consistent.

`pytest.ini` still works; if you have it, leave it. For new projects, use `pyproject.toml`.

---

## `addopts` — defaults for every run

Things to add to `addopts`:

### `-ra` — show summary

```toml
addopts = ["-ra"]
```

Shows a summary of failed/skipped/error tests at the end. `-rN` for "no summary." `-rA` for "all" (passes too — verbose).

### `--strict-markers` — fail on typos

```toml
addopts = ["--strict-markers"]
```

`@pytest.mark.slowtest` (with a typo) becomes an error instead of a warning. Catches misuse.

### `--strict-config` — same for config

Catches typos in `pyproject.toml` itself.

### `--showlocals` — show variables in tracebacks

When a test fails, show the local variables. Useful for debugging.

### `--tb=short` — short tracebacks

`--tb=long` (default) shows full tracebacks; `--tb=short` is one-line; `--tb=no` is none. Short is usually right.

### `-x` or `--maxfail=N`

```toml
addopts = ["--maxfail=3"]
```

Stop after 3 failures. Speeds up the feedback loop when many tests are broken.

(Don't use `-x` in CI — you want the full picture.)

---

## `testpaths` — where to look

```toml
testpaths = ["tests"]
```

Without this, pytest searches the entire current directory. With it, only the listed paths.

Faster collection; clearer scope.

For monorepo or multi-project layouts:

```toml
testpaths = ["src/tests", "integration"]
```

---

## `filterwarnings` — warnings to errors

By default, warnings (DeprecationWarning, etc.) are shown but don't fail tests. Sometimes you want them to:

```toml
filterwarnings = [
    "error",                                          # all warnings → errors
    "ignore::DeprecationWarning:third_party",        # except this specific one
    "ignore::pytest.PytestUnraisableExceptionWarning",
]
```

Why: deprecation warnings catch upcoming breakage. If your test suite passes despite warnings, you'll get a nasty surprise on the next library upgrade.

---

## `conftest.py` hierarchy

`conftest.py` files share fixtures and hooks across tests. The hierarchy is *additive*:

```
project/
├── pyproject.toml
├── tests/
│   ├── conftest.py            # available to all tests in tests/
│   ├── test_unit.py
│   ├── unit/
│   │   ├── conftest.py         # available only to tests in unit/
│   │   └── test_x.py
│   └── integration/
│       ├── conftest.py
│       └── test_y.py
```

A test in `tests/unit/test_x.py` sees fixtures from:
1. `tests/conftest.py`
2. `tests/unit/conftest.py`

A test in `tests/integration/test_y.py` sees:
1. `tests/conftest.py`
2. `tests/integration/conftest.py`

(NOT `tests/unit/conftest.py` — that's a sibling.)

### What goes in `conftest.py`

- **Shared fixtures**: DB engine, HTTP client, factories.
- **Hooks** (`pytest_collection_modifyitems`, `pytest_addoption`, etc.).
- **Plugin loading**: `pytest_plugins = ["pytest_asyncio"]` (rare).

Don't put:
- Helper *functions* (use a module).
- Test classes/functions (those go in `test_*.py`).
- Imports for tests (those go in the test files).

---

## Hooks via `conftest.py`

Common hooks:

### `pytest_addoption` — custom CLI flags

```python
# conftest.py
def pytest_addoption(parser):
    parser.addoption(
        "--runslow",
        action="store_true",
        default=False,
        help="run slow tests",
    )
```

```python
# Use in a fixture or skip
def pytest_collection_modifyitems(config, items):
    if config.getoption("--runslow"):
        return    # don't skip
    skip_slow = pytest.mark.skip(reason="need --runslow option")
    for item in items:
        if "slow" in item.keywords:
            item.add_marker(skip_slow)
```

Now `pytest --runslow` runs slow tests; default skips them.

### `pytest_collection_modifyitems` — modify the test list

```python
def pytest_collection_modifyitems(config, items):
    """Auto-mark integration tests based on path."""
    for item in items:
        if "/integration/" in str(item.fspath):
            item.add_marker(pytest.mark.integration)
```

Useful for auto-applying markers based on paths or other criteria.

### `pytest_runtest_setup` — pre-test setup

```python
def pytest_runtest_setup(item):
    """Skip tests that require GPU if no GPU."""
    if "gpu" in item.keywords and not has_gpu():
        pytest.skip("No GPU available")
```

Runs before each test. Useful for cross-cutting skip logic.

---

## Logging configuration

```toml
log_cli = false              # don't show logs in test output by default
log_cli_level = "INFO"
log_cli_format = "%(asctime)s [%(levelname)8s] %(name)s: %(message)s"

log_file = "tests.log"        # also write logs to a file
log_file_level = "DEBUG"

# When tests fail, automatically show logs
log_auto_indent = true
```

The `caplog` fixture (built-in) handles per-test log capture; the above options control display.

For most projects: `log_cli = false`, rely on `caplog` for assertions, only enable display when debugging.

---

## Coverage configuration

If using `pytest-cov`:

```toml
[tool.pytest.ini_options]
addopts = ["--cov=src", "--cov-report=term-missing", "--cov-report=html"]

[tool.coverage.run]
source = ["src"]
branch = true                  # measure branch coverage too

[tool.coverage.report]
fail_under = 80               # fail if coverage drops below 80%
exclude_lines = [
    "pragma: no cover",
    "def __repr__",
    "raise NotImplementedError",
    "if TYPE_CHECKING:",
    "if __name__ == .__main__.:",
]
show_missing = true
```

For deeper coverage, see [`09-coverage-and-reporting.md`](09-coverage-and-reporting.md).

---

## Plugin loading

Most plugins are auto-discovered (loaded on `import pytest`). Some require explicit:

```toml
[tool.pytest.ini_options]
required_plugins = ["pytest-asyncio>=0.25", "pytest-cov>=7.0"]
```

`required_plugins` fails if not installed — useful in CI to ensure consistent dependencies.

---

## Environment variables for testing

```toml
[tool.pytest.ini_options]
env = [                            # via pytest-env plugin
    "DATABASE_URL=postgresql://test:test@localhost/test_db",
    "API_KEY=test-key",
    "ENVIRONMENT=test",
]
```

Requires `pip install pytest-env`. Sets env vars before any test runs. Useful for reading config from env.

Or use a `.env.test` file with `python-dotenv`, loaded by your app.

---

## A complete `pyproject.toml` for testing

```toml
[tool.pytest.ini_options]
minversion = "9.0"

testpaths = ["tests"]

addopts = [
    "-ra",
    "--strict-markers",
    "--strict-config",
    "--tb=short",
    "--showlocals",
    "--cov=src",
    "--cov-report=term-missing",
    "--cov-report=html",
]

python_files = ["test_*.py"]
python_classes = ["Test*"]
python_functions = ["test_*"]

asyncio_mode = "auto"
asyncio_default_fixture_loop_scope = "session"

markers = [
    "smoke: critical-path tests; always run",
    "slow: tests that take more than 1s",
    "integration: tests that hit real services",
    "external: tests that hit real third-party services",
]

filterwarnings = [
    "error",
    "ignore::DeprecationWarning:third_party_lib",
    "ignore::pytest.PytestUnraisableExceptionWarning",
]

log_cli = false
log_cli_level = "WARNING"

[tool.coverage.run]
source = ["src"]
branch = true
omit = [
    "*/tests/*",
    "*/__main__.py",
    "*/migrations/*",
]

[tool.coverage.report]
fail_under = 80
exclude_lines = [
    "pragma: no cover",
    "def __repr__",
    "raise NotImplementedError",
    "if TYPE_CHECKING:",
    "if __name__ == .__main__.:",
    "@(abc\\.)?abstractmethod",
]
show_missing = true
skip_covered = false

[tool.coverage.html]
directory = "htmlcov"
```

This is a production-ready config. Adjust the marker list and coverage threshold per project.

---

## CI integration

Typical CI command:

```yaml
# .github/workflows/test.yml
- name: Run tests
  run: |
    pytest --cov=src --cov-report=xml -m "not external"

- name: Upload coverage
  uses: codecov/codecov-action@v4
  with:
    files: ./coverage.xml
```

For tiered tests:

```yaml
- name: Smoke tests
  run: pytest -m smoke

- name: Full unit tests
  run: pytest -m "not slow and not external"

- name: Integration tests
  run: pytest -m "integration and not external"
```

Different jobs, different scopes. See [`04-markers-and-selection.md`](04-markers-and-selection.md).

---

## Local-vs-CI behavior

A common pattern: tests behave differently in CI:

```python
# conftest.py
import os

import pytest

is_ci = os.environ.get("CI") == "true"

def pytest_collection_modifyitems(config, items):
    if not is_ci:
        skip_slow = pytest.mark.skip(reason="skipping slow tests outside CI")
        for item in items:
            if "slow" in item.keywords:
                item.add_marker(skip_slow)
```

Locally: `pytest` runs fast tests only. In CI: runs everything.

Inverse pattern: external tests skipped in CI (because they hit prod):

```python
def pytest_collection_modifyitems(config, items):
    if is_ci:
        skip_external = pytest.mark.skip(reason="external tests don't run in CI")
        for item in items:
            if "external" in item.keywords:
                item.add_marker(skip_external)
```

Pick whichever fits your team's workflow.

---

## Common pitfalls

### Mixing `pytest.ini` and `pyproject.toml`

Don't have both. Pick one. If `pytest.ini` exists, it takes precedence over `pyproject.toml`.

### Forgetting to register markers

```python
@pytest.mark.foo
def test_x():
    ...
```

Without registration in `[tool.pytest.ini_options].markers`, you get a warning. With `--strict-markers`, you get an error.

### `addopts` with shell-specific syntax

```toml
addopts = "--cov=src --cov-report=term"   # OK if shell parses
```

Use the list form to avoid escaping issues:

```toml
addopts = ["--cov=src", "--cov-report=term"]
```

### Putting fixtures in `conftest.py` that should be local

If a fixture is used in only one test file, put it in that file. `conftest.py` is for *shared* fixtures — overcrowding hurts discoverability.

### Hierarchical `conftest.py` confusion

A test in `tests/foo/test_x.py` doesn't see fixtures from `tests/bar/conftest.py`. Some teams accidentally put a fixture in a sibling directory and wonder why tests break.

The hierarchy is parent → child only.

### `filterwarnings = ["error"]` in libraries you don't control

Turning all warnings into errors catches your own deprecation use, *and* third-party deprecations during their own internal use. Filter out the ones you can't control:

```toml
filterwarnings = [
    "error",
    "ignore::DeprecationWarning:some_legacy_lib",
]
```

### Slow test suites due to over-collection

If `testpaths` is too broad, pytest scans many files. Set `testpaths = ["tests"]` to scope it.

---

## Interview-ready checklist

- [ ] You configure pytest in `pyproject.toml` (modern preference).
- [ ] You set `testpaths`, `addopts`, custom markers, `asyncio_mode`.
- [ ] You use `--strict-markers` and `--strict-config`.
- [ ] You understand the `conftest.py` hierarchy.
- [ ] You can use `pytest_addoption` for custom CLI flags.
- [ ] You can use `pytest_collection_modifyitems` to auto-apply markers.
- [ ] You configure `filterwarnings` to escalate deprecations.
- [ ] You have tiered CI runs for fast / slow / external tests.

---

**Next up:** [`08-plugins-and-ecosystem.md`](08-plugins-and-ecosystem.md) — the plugin landscape.
