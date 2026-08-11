# Python Type System — Deep Dive

A staff-level tutorial for **Python's static type system as of May 2026**. Anchored to **Python 3.13** for the practical default and **Python 3.12+** as the modern syntax baseline. Notes on Python 3.14's PEP 649 (lazy annotations) where they affect the patterns.

Written for someone fluent in another typed language (TypeScript, Kotlin, Java, Go, C#, Scala) who's intermediate in Python. The angle: Python's type system has *evolved into* something coherent over the last decade. If you learned it in 2018, half of what you know is now suboptimal. This tutorial is the modern version.

---

## Why this tutorial exists

Python type hints are well-documented at the reference level (`docs.python.org/typing`). But they're easy to misuse — the language gives you many ways to express "a list of strings," some better than others, and the official docs are *describing* not *recommending*. This tutorial is the recommendations: which features are idiomatic, which are legacy, which to reach for in production code, and which to skip entirely.

It's written specifically for typed-language people because the most common failure mode is *carrying patterns from another language* into Python. Generic syntax, structural typing, `Optional`/`Union`, runtime vs static — Python has its own answers, often diverging from the obvious instinct.

For broader Python depth:
- [`../expert-syllabus.md`](../expert-syllabus.md) — Python fundamentals
- [`../tricky-questions.md`](../tricky-questions.md) — Python footguns
- [`../pydantic-deep-dive/`](../pydantic-deep-dive/) — Pydantic v2 (uses types extensively)
- [`../fastapi-deep-dive/`](../fastapi-deep-dive/) — FastAPI (also type-heavy)

---

## Anchor versions

This tutorial is anchored to **Python 3.13** (the practical default in 2026). Notes flagged with **[3.X+]** mark features that landed in a specific Python version, so older code is recognizable.

Major recent additions to internalize (newest to oldest):

- **[3.14]** **PEP 649**: annotations are now lazy data descriptors by default. `from __future__ import annotations` is no longer needed.
- **[3.13]** **PEP 742**: `TypeIs` for symmetric type narrowing (better than `TypeGuard` in most cases).
- **[3.13]** **PEP 696**: type parameter defaults: `class Page[T = int]:`.
- **[3.13]** **PEP 705**: `ReadOnly` for immutable `TypedDict` fields.
- **[3.12]** **PEP 695**: new generic syntax: `def first[T](xs: list[T]) -> T:`. The `type` statement for aliases.
- **[3.12]** **PEP 698**: `@override` decorator.
- **[3.11]** `Self`, `Never`, `LiteralString`, `Required` / `NotRequired`.
- **[3.10]** `X | Y` union, `ParamSpec`, `TypeGuard`, `TypeAlias`.
- **[3.9]** Built-in generics: `list[int]` instead of `List[int]`.

For the version-by-version timeline, see [`12-pitfalls-and-pep-timeline.md`](12-pitfalls-and-pep-timeline.md).

---

## Contents

| # | File | What you'll learn |
|---|------|-------------------|
| — | [`README.md`](README.md) | This file |
| 00 | [`00-mental-model.md`](00-mental-model.md) | Gradual typing, runtime vs static, why type Python at all |
| 01 | [`01-basic-annotations.md`](01-basic-annotations.md) | Variables, parameters, returns, basic types |
| 02 | [`02-collections-and-containers.md`](02-collections-and-containers.md) | `list[T]`, `dict[K,V]`, `Sequence`, `Mapping`, the abstract types |
| 03 | [`03-optional-union-and-aliases.md`](03-optional-union-and-aliases.md) | `X \| None`, `X \| Y`, `type` statement, `TypeAlias` |
| 04 | [`04-generics.md`](04-generics.md) | PEP 695 syntax + legacy `TypeVar`, `Self`, defaults, variance |
| 05 | [`05-protocols-and-structural.md`](05-protocols-and-structural.md) | `Protocol`, structural typing, `runtime_checkable` |
| 06 | [`06-typed-dicts.md`](06-typed-dicts.md) | `TypedDict`, `NotRequired`, `ReadOnly` **[3.13+]**, `total` |
| 07 | [`07-narrowing.md`](07-narrowing.md) | `isinstance` narrowing, `TypeGuard`, `TypeIs` **[3.13+]** |
| 08 | [`08-callables-and-overloads.md`](08-callables-and-overloads.md) | `Callable`, `ParamSpec`, `Concatenate`, `@overload` |
| 09 | [`09-special-forms.md`](09-special-forms.md) | `Literal`, `Final`, `NewType`, `Annotated`, `ClassVar`, `@override` |
| 10 | [`10-runtime-vs-static.md`](10-runtime-vs-static.md) | `from __future__ import annotations`, `get_type_hints`, PEP 649 |
| 11 | [`11-tooling.md`](11-tooling.md) | mypy, pyright, ty, strict configs, gradual adoption |
| 12 | [`12-pitfalls-and-pep-timeline.md`](12-pitfalls-and-pep-timeline.md) | Common mistakes + version-by-version timeline |

---

## Suggested learning path

**Full path** (~6–8 hours):
- Day 1: `00`, `01`, `02` — fundamentals
- Day 2: `03`, `04` — unions and generics (the hardest parts)
- Day 3: `05`, `06`, `07` — structural types, TypedDicts, narrowing
- Day 4: `08`, `09`, `10` — callables, special forms, runtime semantics
- Day 5: `11`, `12` — tooling and migration

**If you've used types in TypeScript / Kotlin / Java**: read `00`, `01`, `04`, `05`, `07`. Most of the basics map; the interesting parts are Python-specific (Protocols, narrowing, the `Annotated` mechanism).

**If you're updating an old codebase**: jump to `12-pitfalls-and-pep-timeline.md` first, then read whichever earlier files cover specific gaps you have (e.g., generics if you're still using `TypeVar`).

**If you only have one hour**: read `00` (mental model) + `04` (generics, especially PEP 695) + `11` (tooling). That's the minimum viable update for someone returning to Python after a few years.

---

## Prerequisites

- Comfort reading Python (functions, classes, decorators, basic syntax).
- Familiarity with at least one statically-typed language (TS, Kotlin, Java, Go, etc.).
- A working Python 3.12+ install. **Some examples require 3.13+** for `TypeIs` and ReadOnly TypedDict — they're flagged.
- A type checker installed: `pip install mypy` or `pip install pyright`. We recommend pyright for new work; mypy if you have an existing mypy config.

You do NOT need:
- Prior typing experience in Python.
- Familiarity with `typing` module specifically.
- mypy or pyright expertise.

---

## A bit of history

Python type hints were added in 3.5 (2015) as a *purely optional* feature. The "gradual typing" promise: any Python code remains valid; types are added incrementally. This is unlike Kotlin or Rust where types are mandatory — Python's type system is *opt-in advisory*.

Over the years, hints have gone from "interesting for IDEs" (2017) to "expected at API boundaries" (2020) to "expected throughout in serious codebases" (2024+). In 2026, every modern Python library ships with types. Type checkers run in CI. IDE support is nearly perfect. The transition is essentially complete for new code.

What's *not* settled:
- Some edge cases differ between mypy and pyright.
- Older syntax (pre-PEP 695) coexists with new syntax in most codebases.
- Python's runtime behavior is still dynamic — types are checked statically, not enforced at runtime (unless you opt in via Pydantic / beartype / similar).

---

## Setup

```bash
# Python 3.12+ is required for most modern syntax in this tutorial.
# Python 3.13+ is required for some examples (TypeIs, ReadOnly).
python --version

# Pick a type checker. We recommend pyright for new work.
pip install pyright

# Or, if you prefer mypy:
pip install mypy

# Quick scratch file:
cat > scratch.py <<EOF
def greet(name: str) -> str:
    return f"hello {name}"

result: int = greet("world")  # type error: assigning str to int
EOF

pyright scratch.py
# or:
mypy scratch.py
```

You should see one type error. If you don't, the type checker isn't running.

---

## How this tutorial is structured

Each file follows the same shape:

1. **The 60-second summary** — what this file covers.
2. **The mental model** — the *why* before the *what*.
3. **Working examples** — runnable, with explanations.
4. **Tradeoffs and edge cases** — what's it bad at.
5. **An interview-ready checklist** at the bottom.

Examples assume Python 3.12+ unless flagged. Some require 3.13+ — those are explicit.

---

**Start here:** [`00-mental-model.md`](00-mental-model.md).
