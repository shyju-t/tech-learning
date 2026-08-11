# Pydantic — Deep Dive

A staff-level tutorial for **Pydantic v2** (current as of May 2026). Written for someone fluent in another typed language (Java, Go, C#, Kotlin, TypeScript) who's intermediate in Python and wants to land the *idiomatic* way to use Pydantic for real backend work — not the toy "BaseModel with two fields" example.

The angle: Pydantic isn't a "data class library." It's the **boundary layer** of any Python service in 2026 — where untrusted data enters the system, gets validated, gets shaped, and gets handed off to trusted code. Understanding it well makes you fluent at the most common contact point in modern Python.

---

## Why this tutorial exists

Most Pydantic content online is either: (1) "here's `BaseModel`, here's a `field`, look how easy" — useless past day one; or (2) the official docs, which are excellent reference but not narrative. This is the narrative middle layer: enough depth that you can design with it, with the trade-offs each design choice carries.

It's also written with a consistent target use case: **LLM applications and FastAPI backends.** Both rely on Pydantic for the same reasons (validation at boundaries, JSON schema generation, structured types), and both are areas where Pydantic skill compounds.

For broader Python depth, this folder is the topical companion to:
- [`../expert-syllabus.md`](../expert-syllabus.md) — Python fundamentals
- [`../internals-deep-dive.md`](../internals-deep-dive.md) — CPython internals
- [`../tricky-questions.md`](../tricky-questions.md) — Python footguns
- [`../phone-assistant-interview/`](../phone-assistant-interview/) and [`../feature-building-interview/`](../feature-building-interview/) — interview prep that uses Pydantic heavily

---

## Contents

| # | File | What you'll learn |
|---|------|-------------------|
| — | [`README.md`](README.md) | This file |
| 00 | [`00-mental-model.md`](00-mental-model.md) | What Pydantic is, what it's not, vs dataclasses / attrs / msgspec, the v2 architecture |
| 01 | [`01-models-and-fields.md`](01-models-and-fields.md) | `BaseModel`, fields, types, `Field()`, constraints, defaults, aliases |
| 02 | [`02-validators.md`](02-validators.md) | `field_validator`, `model_validator`, before / after / wrap / plain modes |
| 03 | [`03-types-deep.md`](03-types-deep.md) | `Optional`, `Union`, discriminated unions, generics, custom types, `Annotated` |
| 04 | [`04-serialization.md`](04-serialization.md) | `model_dump`, `model_dump_json`, `computed_field`, custom serializers, round-trip |
| 05 | [`05-strict-and-coercion.md`](05-strict-and-coercion.md) | Lax vs strict, JSON-mode vs Python-mode, when coercion bites |
| 06 | [`06-json-schema-and-openapi.md`](06-json-schema-and-openapi.md) | Schema generation, customization, FastAPI integration |
| 07 | [`07-settings.md`](07-settings.md) | `pydantic-settings`, env vars, secrets, `.env`, hierarchical config |
| 08 | [`08-application-patterns.md`](08-application-patterns.md) | FastAPI request/response, LLM tool calling, structured outputs, RAG payloads |
| 09 | [`09-performance-and-internals.md`](09-performance-and-internals.md) | The Rust core, `model_construct`, benchmarks, when Pydantic is the bottleneck |
| 10 | [`10-pitfalls-and-migration.md`](10-pitfalls-and-migration.md) | Common mistakes, v1 → v2 migration, gotchas |

---

## Suggested learning path

**If you're new to Pydantic** (full path, ~6–8 hours):
- Day 1: `00`, `01`, `02` — core models and validation
- Day 2: `03`, `04` — types and serialization
- Day 3: `05`, `06`, `07` — operational features
- Day 4: `08`, `10` — application patterns and pitfalls
- Day 5 (optional): `09` — internals

**If you've used v1 and need to update**: skip to `10-pitfalls-and-migration.md`, then re-read whichever earlier files address your gaps.

**If you only have one hour**: read `00` (mental model), then jump to `08-application-patterns.md` (the real-world payoff).

**If you want depth in one specific area**: each file is self-contained enough to dip into, but `00` and `01` are prerequisites for the rest.

---

## Prerequisites

This tutorial assumes:
- You can read Python comfortably (functions, classes, type hints).
- You know what a *type* is (you've worked in a typed language).
- You've used JSON before (parsing, generating).
- You've heard of *something* like Pydantic — a serializer / validator / schema-mapper in another stack (Marshmallow, Jackson, Newtonsoft, Joi). If not, that's fine; `00` covers the mental model from scratch.

You do NOT need:
- Prior Pydantic v1 experience (you might be better off without it; v2 is significantly different).
- FastAPI, but the framework integration file uses it as the example.
- Knowledge of LLMs or tool calling, but the application file walks through both.

---

## Setup, if you want to try things along the way

```bash
python -m pip install 'pydantic>=2.10' 'pydantic-settings>=2.7'
```

Pydantic v2 requires Python 3.9+. Many features in this tutorial use 3.10+ syntax (`X | Y` unions, `match` statements). The Pydantic team supports Python versions for ~5 years; v2 will run on 3.9 through 3.14 as of May 2026.

A scratch file:

```python
# scratch.py
from pydantic import BaseModel

class Hello(BaseModel):
    name: str
    age: int

m = Hello.model_validate({"name": "Alice", "age": 30})
print(m.model_dump_json(indent=2))
```

Run it. If that works, you're set up.

---

## How this tutorial is structured

Each file has the same shape:

1. **The 60-second summary** at the top — what this file is about, when you'd use it.
2. **The mental model** — the *why* before the *what*.
3. **Working examples** — real code, runnable, with comments explaining the *why*.
4. **Tradeoffs and edge cases** — what's it bad at, what to watch for.
5. **An interview-ready checklist** at the bottom — the bullets to internalize.

You'll see runnable code throughout. Every snippet works on Pydantic 2.10+. If something doesn't work for you, check your Pydantic version with `pip show pydantic`.

---

**Start here:** [`00-mental-model.md`](00-mental-model.md).
