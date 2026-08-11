# 09 — Coverage and Reporting

**The 60-second version:** `pytest-cov` adds coverage measurement to pytest. Use **branch coverage** (not just line). Set a sensible `fail_under` threshold (80% is a common starting point). Exclude code that doesn't need coverage (`if TYPE_CHECKING:`, `__repr__`). High coverage doesn't mean good tests; low coverage usually means missing tests.

---

## Setup

```bash
pip install pytest-cov
```

```toml
[tool.pytest.ini_options]
addopts = ["--cov=src", "--cov-report=term-missing", "--cov-report=html"]

[tool.coverage.run]
source = ["src"]
branch = true

[tool.coverage.report]
fail_under = 80
show_missing = true
```

Run:

```bash
pytest
```

Output:

```
---------- coverage: platform linux, python 3.13.0 ----------
Name                       Stmts   Miss Branch BrPart   Cover   Missing
--------------------------------------------------------------------------
src/myapp/__init__.py          0      0      0      0  100.0%
src/myapp/auth.py             45      3      8      2   90.6%   23-24, 67
src/myapp/billing.py          120     20     30      6   77.1%   45-50, 88-95
--------------------------------------------------------------------------
TOTAL                         165     23     38      8   83.1%
```

You see line coverage, branch coverage, and which lines are missed.

---

## Line vs branch coverage

```python
def f(x: int) -> int:
    if x > 0:
        return 1
    return 0
```

- **Line coverage**: did each line execute?
- **Branch coverage**: did each branch (true/false of `if`) execute?

A test like:
```python
def test_positive():
    assert f(5) == 1
```

Gives 100% line coverage (every line ran) but only 50% branch (only the True branch).

Branch coverage is stricter. Use `branch = true` in config.

---

## What to exclude

Some code doesn't need coverage:

```toml
[tool.coverage.report]
exclude_lines = [
    "pragma: no cover",                  # explicit opt-out
    "def __repr__",                       # rarely tested directly
    "raise NotImplementedError",          # placeholder methods
    "if TYPE_CHECKING:",                  # type-only imports
    "if __name__ == .__main__.:",         # script entry
    "@(abc\\.)?abstractmethod",            # abstract methods
    "...",                                  # ellipsis (Protocol stubs)
]
```

Standard set. Most projects use this.

For specific files:

```toml
[tool.coverage.run]
omit = [
    "*/tests/*",
    "*/__main__.py",
    "*/migrations/*",       # auto-generated
    "src/myapp/legacy/*",   # untested legacy code
]
```

`omit` removes files entirely. `exclude_lines` removes specific lines / patterns.

---

## Setting a coverage threshold

```toml
[tool.coverage.report]
fail_under = 80
```

If coverage drops below 80%, pytest exits with non-zero — CI fails. This prevents new code being added without tests.

### Choosing a threshold

- **<60%**: testing is opt-in; many gaps.
- **60–75%**: most code tested; some skipped.
- **75–85%**: typical "well-tested" range.
- **85–95%**: high-discipline; everything reasonable is tested.
- **>95%**: perfectionist; diminishing returns.

For most projects, **80%** is a sensible starting threshold. Adjust based on:
- How critical is the code? (Higher for libraries, lower for scripts.)
- What's the team's testing maturity?
- What's the cost of a regression?

For a financial system: 95%+. For an internal CLI: 60% maybe.

### Per-file thresholds

```toml
[tool.coverage.report]
fail_under = 80

# Different thresholds per file (less common):
# Use coverage's "include" or write custom check
```

The simpler approach: set a project-wide threshold and let critical files pull up the average.

---

## Reports

### Terminal report

```bash
pytest --cov=src --cov-report=term-missing
```

`term`: just totals. `term-missing`: shows missing line numbers.

### HTML report

```bash
pytest --cov=src --cov-report=html
```

Generates `htmlcov/` directory with browsable reports. Open `htmlcov/index.html`. Click into files to see which lines aren't covered.

Best for ad-hoc review. Don't commit `htmlcov/` to git (`.gitignore` it).

### XML report (for CI)

```bash
pytest --cov=src --cov-report=xml
```

Generates `coverage.xml`. Upload to Codecov / Coveralls / SonarQube.

```yaml
# .github/workflows/test.yml
- name: Test
  run: pytest --cov=src --cov-report=xml

- name: Upload coverage
  uses: codecov/codecov-action@v4
  with:
    files: ./coverage.xml
```

### JSON report

```bash
pytest --cov=src --cov-report=json
```

Generates `coverage.json` for programmatic processing.

### Combining multiple reports

```bash
pytest --cov=src --cov-report=term-missing --cov-report=html --cov-report=xml
```

Or in `pyproject.toml`:

```toml
addopts = [
    "--cov=src",
    "--cov-report=term-missing",
    "--cov-report=html",
    "--cov-report=xml",
]
```

For CI: term-missing for logs, XML for upload. HTML is for local exploration.

---

## What "100% coverage" actually means

**Coverage measures *execution*, not *correctness*.** A test that runs every line but doesn't assert anything has 100% coverage and zero value.

```python
def divide(a, b):
    return a / b

def test_divide():
    divide(10, 2)    # 100% coverage; no assertion
```

The test passes; coverage is 100%; the function is untested.

**Coverage is necessary but not sufficient.**

What 100% coverage *does* tell you:
- No untested code paths.
- No untouched branches.

What it doesn't:
- Tests have meaningful assertions.
- Edge cases are handled.
- Off-by-one errors caught.
- Concurrency bugs caught.

Use coverage as a *floor*, not a *ceiling*. After 80%, you can have great tests with low gain in coverage; you can have terrible tests at 100%.

---

## Mutation testing — beyond coverage

For tests-as-spec verification, **mutation testing** is more rigorous:

```bash
pip install mutmut
mutmut run
```

mutmut introduces small changes to your code (mutations) and checks if tests catch them. If a mutation survives, it means your tests don't actually verify the corresponding behavior.

Slower than coverage; more useful as a periodic check than a per-commit gate.

For libraries with high quality bars, worth running. For typical apps, coverage + good test discipline covers most needs.

---

## Tracking coverage over time

Coverage trending matters more than any one number.

For tracking:
- **Codecov / Coveralls**: free for open source; paid for private.
- **SonarQube / SonarCloud**: covers more than coverage (also code smells, security issues).

Trends to watch:
- Coverage going down: new code without tests. Investigate.
- Coverage flat over time: no new tests, no new code. Often fine.
- Coverage going up: new tests being added. Good.

In CI, surface coverage diffs on PRs:

```yaml
- name: Coverage diff
  uses: orgoro/coverage@v3
  with:
    coverageFile: coverage.xml
    token: ${{ secrets.GITHUB_TOKEN }}
    thresholdAll: 0.8
    thresholdNew: 0.9    # new code must hit 90% coverage
    thresholdModified: 0.85
```

This is the kind of policy that keeps a 5-year-old codebase from rotting.

---

## Coverage for parametrized / generated tests

```python
@pytest.mark.parametrize("x", [1, 2, 3])
def test_x(x):
    assert process(x) > 0
```

Each parameter counts toward coverage. If `process(3)` exercises a different branch than `process(1)`, both are recorded. Parametrize is great for branch coverage.

For Hypothesis property tests:

```python
@given(st.integers())
def test_property(x):
    ...
```

Hypothesis runs many random examples, often hitting paths your handcrafted tests miss. Combined with branch coverage, often the fastest way to find untested edge cases.

---

## Reading a coverage report

A coverage report typically looks like:

```
Name                Stmts   Miss Branch BrPart   Cover   Missing
-----------------------------------------------------------------
auth.py                45      3      8      2   90.6%   23-24, 67->68, 89
billing.py            120     20     30      6   77.1%   45-50, 88-95
```

Columns:
- **Stmts**: total statements.
- **Miss**: statements not executed.
- **Branch**: branches counted.
- **BrPart**: branches partially covered (only one path taken).
- **Cover**: percentage.
- **Missing**: which lines / branches are uncovered.

`67->68` means "the branch from line 67 to line 68 wasn't taken." Common with `if`/`else`.

---

## A realistic project's coverage setup

```toml
# pyproject.toml

[tool.pytest.ini_options]
addopts = [
    "--cov=src",
    "--cov-report=term-missing",
    "--cov-report=html",
    "--cov-report=xml",
]

[tool.coverage.run]
source = ["src"]
branch = true
parallel = true   # support pytest-xdist

omit = [
    "*/tests/*",
    "*/__main__.py",
    "*/migrations/*",
    "*/scripts/*",
    "src/myapp/legacy_module/*",
]

[tool.coverage.report]
fail_under = 80
show_missing = true
skip_covered = false
exclude_lines = [
    "pragma: no cover",
    "def __repr__",
    "raise NotImplementedError",
    "if TYPE_CHECKING:",
    "if __name__ == .__main__.:",
    "@(abc\\.)?abstractmethod",
    "raise AssertionError",
    "raise ValueError",        # if you want to skip explicit error paths
]

[tool.coverage.html]
directory = "htmlcov"

[tool.coverage.xml]
output = "coverage.xml"
```

`parallel = true` is for `pytest-xdist` (combines results from worker processes).

---

## Common pitfalls

### High coverage with low-quality tests

```python
def test_x():
    result = function_under_test()
    assert result is not None
```

100% coverage; the assertion is meaningless. Coverage doesn't catch this.

Mitigation: code review of tests, not just coverage numbers.

### Excluding too aggressively

```toml
exclude_lines = [
    "raise",   # excludes ALL raise statements
]
```

Now any unreachable error code passes coverage. Be specific:

```toml
exclude_lines = [
    "raise NotImplementedError",
    "pragma: no cover",
]
```

### `# pragma: no cover` for code that should be tested

```python
def critical_function():    # pragma: no cover
    ...
```

If you find yourself adding `pragma: no cover`, ask: "should this be tested?" Often the answer is yes, and you're just avoiding the work.

### Coverage on test files

```toml
[tool.coverage.run]
source = ["."]   # includes tests
```

Tests are 100% covered (they ran). Doesn't add information. Use `omit` or scope `source` to source code only.

### Slow coverage runs

Coverage instrumentation adds overhead — typically ~10–30% slower. For huge test suites, this matters.

Mitigations:
- `coverage run --concurrency=multiprocessing` (with `parallel = true`).
- `pytest-xdist` for parallelism.
- Run coverage only in CI, not on every local save.

### Forgetting to combine xdist worker results

When using `pytest-xdist`, each worker writes its own coverage data. Need to combine:

```bash
pytest -n auto --cov=src
coverage combine    # sometimes needed; pytest-cov often does it automatically
```

`parallel = true` in config helps. If your CI shows 0% coverage with xdist, this is usually why.

### Setting a threshold too high upfront

A new project at 0% can't go to 90% in one PR. Stage the threshold:

- Week 1: set `fail_under = 50`.
- Month 1: `60`.
- Month 3: `75`.
- Month 6: `85`.

Gradual ramps avoid blocking development while pushing the codebase upward.

---

## Coverage isn't the goal

Above 80%, the *type* of tests matters more than the *amount*. Better:
- Test the unhappy paths (errors, edge cases).
- Test invariants (with Hypothesis).
- Test integration points (end-to-end smoke tests).

You can have 100% line coverage and a brittle, useless test suite. You can have 70% and a robust one.

Use coverage as a sanity check, not a target.

---

## Interview-ready checklist

- [ ] You configure `pytest-cov` in `pyproject.toml`.
- [ ] You enable `branch = true` for branch coverage.
- [ ] You set a sensible `fail_under` threshold (typically 80%).
- [ ] You exclude `if TYPE_CHECKING:`, `__repr__`, etc.
- [ ] You generate HTML reports for local review.
- [ ] You upload XML to a CI service for tracking.
- [ ] You can articulate "high coverage ≠ good tests."
- [ ] You ramp coverage thresholds gradually for legacy code.

---

**Next up:** [`10-performance-and-parallel.md`](10-performance-and-parallel.md) — fast tests and parallel execution.
