# pytest — Deep Dive

A staff-level tutorial for **pytest 9.x** (current as of May 2026). Anchored to modern patterns: type-aware fixtures, async testing with pytest-asyncio, the plugin ecosystem, and the sensible-defaults configuration via `pyproject.toml`. Notes flagged with **[9.x+]** mark features specific to the current major.

Written for someone fluent in another typed language with at least basic Python testing experience (you've used `assert` somewhere, you know what a unit test is). The angle: pytest's *fixture system* is the unique feature; understand it well and the rest falls into place.

---

## Why this tutorial exists

The official pytest docs are excellent but vast. Most candidates know `pytest test_x.py` and basic fixtures, then hit a wall around scopes, parametrize-with-fixtures, conftest hierarchy, and async testing. This tutorial covers the staff-level layer: how to *design* tests, not just write them.

For broader Python depth:
- [`../expert-syllabus.md`](../expert-syllabus.md) — Python fundamentals
- [`../python-type-system-deep-dive/`](../python-type-system-deep-dive/) — type system (fixtures benefit from typing)
- [`../pydantic-deep-dive/`](../pydantic-deep-dive/) — Pydantic models often appear in tests
- [`../fastapi-deep-dive/08-testing.md`](../fastapi-deep-dive/08-testing.md) — FastAPI-specific testing
- [`../sqlalchemy-deep-dive/11-testing.md`](../sqlalchemy-deep-dive/11-testing.md) — DB testing strategies

---

## Anchor versions

This tutorial is anchored to **pytest 9.2.1** (March 2026 stable). Notes flagged **[9.x+]** mark features specific to the current major. Plugins are anchored to current versions:

- `pytest-asyncio` 0.25+ (requires pytest 8.4+)
- `pytest-cov` 7.1.0 (March 2026)
- `pytest-xdist` 3.6+
- `pytest-mock` 3.14+

Major recent shifts:
- **[8.0]** Improved assertion diffs (color, syntax-highlighted diffs in `-vv`).
- **[8.0]** `verbosity_assertions` config option.
- **[8.0]** Collection changes — directory and package collection updated.
- **[8.4]** Tests returning non-None values *fail* (not warn).
- **[8.4]** Async tests without a plugin *fail* (not silently skip).
- **[9.0]** Python 3.8 dropped.
- **[9.x]** Various stability + speed improvements.

If you're on 7.x or earlier, [`12-pitfalls-and-migration.md`](12-pitfalls-and-migration.md) has the migration cheatsheet.

---

## Contents

| # | File | What you'll learn |
|---|------|-------------------|
| — | [`README.md`](README.md) | This file |
| 00 | [`00-mental-model.md`](00-mental-model.md) | What pytest is, vs unittest, vs nose, the philosophy |
| 01 | [`01-tests-and-discovery.md`](01-tests-and-discovery.md) | Test structure, naming, discovery, plain `assert` magic |
| 02 | [`02-fixtures.md`](02-fixtures.md) | The killer feature — scopes, yields, conftest hierarchy, dependency injection |
| 03 | [`03-parametrize.md`](03-parametrize.md) | `@pytest.mark.parametrize`, ids, indirect, parametrize-fixtures |
| 04 | [`04-markers-and-selection.md`](04-markers-and-selection.md) | `skip`, `xfail`, custom markers, `-k`/`-m` selection |
| 05 | [`05-mocking-and-faking.md`](05-mocking-and-faking.md) | `monkeypatch`, `pytest-mock`, fake-vs-mock, dependency injection |
| 06 | [`06-async-testing.md`](06-async-testing.md) | `pytest-asyncio`, async fixtures, `httpx.AsyncClient`, lifespan |
| 07 | [`07-configuration.md`](07-configuration.md) | `pyproject.toml`, `conftest.py` hierarchy, `addopts`, ini options |
| 08 | [`08-plugins-and-ecosystem.md`](08-plugins-and-ecosystem.md) | The plugin landscape — pytest-cov, pytest-xdist, pytest-django, etc. |
| 09 | [`09-coverage-and-reporting.md`](09-coverage-and-reporting.md) | `pytest-cov`, branch coverage, JUnit XML, HTML reports |
| 10 | [`10-performance-and-parallel.md`](10-performance-and-parallel.md) | `pytest-xdist`, slow tests, profiling, fast-fail |
| 11 | [`11-testing-real-systems.md`](11-testing-real-systems.md) | DBs, HTTP, files — when to mock vs use real (testcontainers) |
| 12 | [`12-pitfalls-and-migration.md`](12-pitfalls-and-migration.md) | Common mistakes + unittest migration + pytest 8/9 changes |

---

## Suggested learning path

**Full path** (~6–8 hours):
- Day 1: `00`, `01`, `02` — core mental model and fixtures (most of the value lives here)
- Day 2: `03`, `04` — parametrize and markers
- Day 3: `05`, `06` — mocking and async
- Day 4: `07`, `08`, `09` — config, plugins, coverage
- Day 5: `10`, `11`, `12` — performance, real-systems testing, pitfalls

**If you've used unittest**: jump to `00` for the philosophy, then `02` (fixtures) — the biggest mental shift. Then `12` for the migration cheatsheet.

**If you've used pytest casually but want depth**: focus on `02` (fixtures), `03` (parametrize), `06` (async). Those are where the leverage is.

**If you only have one hour**: read `00` (mental model) + `02` (fixtures) + `07` (configuration). That's the minimum viable mental model.

---

## Prerequisites

- Comfort reading Python (functions, classes, decorators, type hints).
- Some testing experience — even `assert x == y` somewhere counts.
- A working Python 3.10+ install. Python 3.12+ is recommended.

You do NOT need:
- Existing pytest expertise.
- unittest expertise (we'll mention it for migration; not required).
- Plugin expertise — we'll cover the major ones.

---

## Setup

```bash
# Latest stable
pip install pytest

# Common companions
pip install pytest-cov pytest-mock pytest-asyncio

# More for production projects
pip install pytest-xdist           # parallel testing
pip install pytest-randomly         # randomize test order
pip install pytest-sugar            # nicer output
```

A scratch test:

```python
# test_scratch.py
def add(a: int, b: int) -> int:
    return a + b

def test_add():
    assert add(1, 2) == 3
    assert add(-1, 1) == 0
    assert add(0, 0) == 0
```

Run:

```bash
pytest test_scratch.py -v
```

If you see "1 passed," you're set up.

---

## How this tutorial is structured

Each file follows the same shape:

1. **The 60-second summary** — what this file covers.
2. **The mental model** — the *why* before the *what*.
3. **Working code** — runnable, idiomatic.
4. **Tradeoffs and edge cases** — where it bites.
5. **An interview-ready checklist** at the bottom.

All examples assume modern pytest 9.x unless flagged otherwise.

---

**Start here:** [`00-mental-model.md`](00-mental-model.md).
