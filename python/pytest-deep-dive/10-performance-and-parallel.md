# 10 — Performance and Parallel

**The 60-second version:** Tests should be fast. Use `pytest-xdist` for parallel execution. Profile slow tests with `--durations=10`. Mark slow tests with `@pytest.mark.slow` and skip them locally. Investigate fixtures with high setup cost. For DB tests, prefer per-test transactions over recreating schemas.

---

## Why test speed matters

A test suite you run frequently is one that catches bugs. Slow tests don't get run.

Targets:
- **Unit tests**: full suite < 30 seconds for 1000 tests.
- **Integration tests**: < 5 minutes.
- **Full CI**: < 15 minutes.

Anything slower → tests run less often → bugs slip through.

---

## Diagnosing slowness

### `--durations=N` — show slowest tests

```bash
pytest --durations=10
```

Output:

```
============== slowest 10 durations ==============
2.51s call     tests/test_db_init.py::test_setup_full_schema
1.83s setup    tests/test_query.py::test_complex_query
1.42s call     tests/test_full_pipeline.py::test_end_to_end
0.74s setup    tests/test_complex_fixture.py::TestX::test_y
...
```

Three categories:
- **call**: the test function itself.
- **setup**: fixture setup time.
- **teardown**: fixture cleanup time.

If most slowness is in `setup`, scope-up the fixtures (move from function to session scope).

### `--collect-only` — discovery cost

```bash
pytest --collect-only --quiet
```

If collection itself takes > 5 seconds, you have too many test paths or expensive imports. Scope `testpaths`.

### Test count

```bash
pytest --collect-only --quiet | wc -l
```

For projects with 10,000+ tests, even fast individual tests sum up. Time per-test target: < 30ms for unit tests on average.

---

## Speeding up fixtures

### Move expensive setup to higher scope

```python
# SLOW — engine recreated per test
@pytest.fixture
def engine():
    return create_engine(...)

# FAST — created once per session
@pytest.fixture(scope="session")
def engine():
    return create_engine(...)
```

For DB engines, file servers, ML models, etc., session scope is the right choice.

### Per-test transactions instead of schema recreation

```python
# SLOW — drop and recreate per test (10s+ each)
@pytest.fixture
def db_session():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    session = Session(engine)
    yield session
    session.close()


# FAST — transaction rollback (10ms each)
@pytest.fixture
def db_session(engine):
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection)
    yield session
    session.close()
    transaction.rollback()
    connection.close()
```

The transaction-rollback pattern is dramatically faster. See [`../sqlalchemy-deep-dive/11-testing.md`](../sqlalchemy-deep-dive/11-testing.md).

### Cache expensive computations

```python
@pytest.fixture(scope="session")
def trained_model():
    model = train_expensive_model()    # 30s
    return model
```

Once per session; reused across all tests.

### Lazy imports

If your test files import heavy modules at the top, collection is slow.

```python
# Slow at import
import tensorflow as tf

def test_tf():
    ...

# Faster: import inside the test
def test_tf():
    import tensorflow as tf
    ...
```

For tests that don't use the heavy import, this avoids paying the cost.

---

## `pytest-xdist` — parallel testing

```bash
pip install pytest-xdist
```

```bash
pytest -n auto                # one worker per CPU
pytest -n 4                   # 4 workers
pytest -n 2 --dist=loadfile   # group by file (test files run sequentially within)
```

**`-n auto`** is the typical setting. Spawns one worker per CPU.

### Distribution strategies

- **`--dist=load`** (default): random distribution; balances by speed.
- **`--dist=loadfile`**: tests in the same file run on the same worker. Useful when fixtures are file-scoped.
- **`--dist=loadgroup`**: groups tests by `xdist_group` marker.
- **`--dist=loadscope`**: tests in the same scope (class / module) run on the same worker.

For DB tests with shared session-scoped engine, `loadfile` or `loadscope` avoids cross-worker contention.

### Caveats

#### Shared resources

If tests share state (DB schemas, file paths), parallel runs can collide.

For DB:
- Each worker should have its own DB / schema.
- Or use a per-worker database name: `pytest-postgresql` does this automatically.

For files:
- Use `tmp_path` (per-test, naturally isolated).
- Don't write to shared paths.

#### Output ordering

Parallel runs interleave output. For debugging:
- Use `-n 1` (or omit `-n`) to disable parallelism temporarily.
- Use `--dist=no` for pseudo-parallel single-worker.

#### Coverage

`pytest-cov` works with xdist via `parallel = true` (covered in [`09-coverage-and-reporting.md`](09-coverage-and-reporting.md)).

---

## Marker-based slow test skipping

```toml
markers = [
    "slow: tests that take >1s",
]
```

```python
@pytest.mark.slow
def test_long_running():
    ...
```

Local development:
```bash
pytest -m "not slow"    # fast subset
```

CI runs everything:
```bash
pytest    # all tests
```

For tiered CI: see [`04-markers-and-selection.md`](04-markers-and-selection.md).

---

## Fast-fail patterns

```bash
pytest -x              # stop on first failure
pytest --maxfail=3     # stop after 3 failures
```

Useful when many tests are broken. Avoid in CI (you want the full picture); useful locally for tight feedback.

---

## Test ordering for fast feedback

`pytest-randomly` shuffles test order, which is good for catching order-dependence bugs. But sometimes you want tests in a specific order for fast feedback:

```bash
pytest --last-failed   # only re-run tests that failed last time
pytest --failed-first  # run failing tests first, then pass tests
pytest --new-first     # run new/changed tests first
```

`--last-failed` is the most useful — typical workflow:

1. Run full suite.
2. Some tests fail.
3. Fix the code.
4. Run `pytest --last-failed`. Just the previously-failing tests; faster feedback.
5. Repeat until they pass.
6. Run full suite once to ensure no regressions.

---

## Finding flaky tests

Flaky = passes sometimes, fails sometimes. Common causes:
- Test order dependence (shared state).
- Timing dependence (sleep, async race).
- External service issues.
- Random seeds not pinned.

To detect: use `pytest-randomly` with various seeds and `pytest-rerunfailures`:

```bash
pip install pytest-rerunfailures

pytest --reruns=3    # rerun failed tests up to 3 times
pytest --reruns=3 --reruns-delay=1   # 1s delay between
```

A test that passes on rerun is flaky. Investigate.

For systematic flake detection:

```bash
# Run multiple times with different seeds
for seed in 1 2 3 4 5; do
    pytest --randomly-seed=$seed
done
```

Tests that fail on some seeds but not others are order-dependent.

---

## Profiling individual tests

For deep profiling:

```python
import cProfile
import pstats

def test_x():
    profiler = cProfile.Profile()
    profiler.enable()
    
    # The thing you want to profile
    do_something()
    
    profiler.disable()
    stats = pstats.Stats(profiler).sort_stats("cumulative")
    stats.print_stats(20)
```

Or use `pytest-profiling`:

```bash
pip install pytest-profiling
pytest --profile      # generates a profile per test
pytest --profile-svg  # also as SVG
```

For pure perf benchmarking: `pytest-benchmark` (covered in [`08-plugins-and-ecosystem.md`](08-plugins-and-ecosystem.md)).

---

## Caching with `pytest-cache`

`pytest-cache` is built-in (since pytest 6+). It stores test results between runs.

Used by:
- `--last-failed` / `--lf`
- `--failed-first` / `--ff`
- `--new-first` / `--nf`

The cache is in `.pytest_cache/`. Add to `.gitignore`. Clear with `pytest --cache-clear`.

Custom caching in fixtures:

```python
@pytest.fixture
def cached_data(request):
    cache = request.config.cache
    data = cache.get("expensive_data", None)
    if data is None:
        data = compute_expensive_data()
        cache.set("expensive_data", data)
    return data
```

Useful for expensive setup that's safe to cache across runs (e.g., test fixtures generated from external services).

---

## CI-specific optimizations

### Splitting tests across CI jobs

For very large suites, split across jobs:

```yaml
# .github/workflows/test.yml
strategy:
  matrix:
    chunk: [1, 2, 3, 4]

steps:
  - run: |
      pytest --splits=4 --group=${{ matrix.chunk }}
```

`pytest-split` plugin partitions tests into N chunks; each job runs one. Combined with parallel matrix runs, dramatically speeds up CI.

### Caching dependencies

```yaml
- uses: actions/setup-python@v5
  with:
    python-version: '3.13'
    cache: 'pip'

- run: pip install -r requirements.txt
```

Skips reinstalling unchanged dependencies. Saves minutes.

### Running tests on changed files only

For PR builds:

```bash
pytest $(git diff --name-only main | grep test_ | tr '\n' ' ')
```

Pseudocode — adapt to your tooling. Runs only tests in files changed in this PR. Good for quick feedback; full run still in main branch.

---

## Real-world performance recipe

For a project with ~5000 tests:

```toml
[tool.pytest.ini_options]
addopts = [
    "-n",
    "auto",                  # parallel
    "--dist=loadscope",      # tests in same class on same worker
    "--last-failed",         # rerun failures first
    "-ra",
]
```

Add markers for expensive tests:

```toml
markers = [
    "slow: takes >1s",
    "external: hits real services",
]
```

Default local dev: `pytest -m "not slow and not external"`.

CI runs everything in 4-way matrix split.

---

## Common pitfalls

### Function-scoped expensive fixtures

```python
@pytest.fixture
def expensive_thing():
    return load_huge_file()    # 5s

# 1000 tests × 5s = 1.5 hours
```

Move to `scope="session"` if the fixture's value is safe to share.

### Parallelism with shared DB

Two workers race on inserts. Tests interfere. Solutions:
- Per-worker DB.
- `--dist=loadfile` so file-level fixtures stay on one worker.

### Hidden order dependence

```python
# test_a.py runs first; modifies state
def test_a():
    SHARED.value = 5

# test_b.py runs second; relies on it
def test_b():
    assert SHARED.value == 5
```

Pass with sequential default order; fail with `pytest-randomly` random order. Catches a real bug.

### Slow imports

```python
# tests/test_x.py
from huge_dependency import everything   # imports take 2s

def test_x():
    assert 1 == 1
```

Test takes 2s due to import; the assertion is instant. Use lazy imports inside tests, or scope imports more carefully.

### Profiling without measurement

"Move all fixtures to session scope" — sounds good, may not help. Profile first:

```bash
pytest --durations=20
```

Then optimize what's slow. Don't speculate.

### Coverage-induced slowdown

`--cov` adds 10–30% overhead. For pure dev-loop runs, skip coverage:

```bash
pytest    # no --cov
```

Add `--cov` only in CI or when needed for review.

### Hot path: many DB tests

```python
@pytest.fixture
def db_session():
    # Heavy setup per test
    ...
```

Database setup per test is the most common bottleneck. The transaction-rollback pattern is the standard solution. See [`../sqlalchemy-deep-dive/11-testing.md`](../sqlalchemy-deep-dive/11-testing.md).

### Don't profile in non-representative environment

Local laptop ≠ CI. Tests that run in 10s locally may take 60s in CI (slower CPU, no SSD). Profile in the environment where it matters.

---

## Interview-ready checklist

- [ ] You use `--durations=10` to find slow tests.
- [ ] You scope fixtures to the highest level safely possible.
- [ ] You use per-test DB transactions, not schema recreation.
- [ ] You run tests in parallel with `pytest-xdist`.
- [ ] You separate fast / slow tests with markers.
- [ ] You use `--last-failed` for tight feedback loops.
- [ ] You use `pytest-randomly` to catch order-dependent tests.
- [ ] You configure CI to split tests across jobs for very large suites.

---

**Next up:** [`11-testing-real-systems.md`](11-testing-real-systems.md) — DBs, HTTP, files — when to mock vs use real.
