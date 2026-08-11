# FastAPI — Deep Dive

A staff-level tutorial for **FastAPI 0.136+** (current as of May 2026, with the version-anchored notes flagged inline). Written for someone fluent in another typed language who's intermediate in Python and wants the *idiomatic* way to use FastAPI for production work — not a hello-world tour.

The angle: FastAPI isn't a "Flask with type hints." It's an opinionated stack — Starlette for the ASGI surface, Pydantic for validation, an explicit dependency-injection container — and learning the *opinions* well is what separates novice from senior usage.

---

## Why this tutorial exists

The official FastAPI tutorial is excellent for getting started. It does not, however, cover: how to structure a 50-endpoint app, how the dependency system actually works under the hood, how `async def` interacts with sync code, how to run startup tasks reliably, or how to do error handling at production scale. This tutorial is the layer above hello-world — the things you learn the second time you build a service.

It assumes the [`pydantic-deep-dive/`](../pydantic-deep-dive/) folder is the source of truth for Pydantic-specific topics. We won't re-derive Pydantic here; we'll use it.

For broader Python depth:
- [`../expert-syllabus.md`](../expert-syllabus.md) — Python fundamentals
- [`../tricky-questions.md`](../tricky-questions.md) — Python footguns
- [`../pydantic-deep-dive/`](../pydantic-deep-dive/) — Pydantic v2 (referenced throughout)
- [`../phone-assistant-interview/`](../phone-assistant-interview/) and [`../feature-building-interview/`](../feature-building-interview/) — interview prep that uses FastAPI heavily

---

## Anchor version

This tutorial is anchored to **FastAPI 0.136.1** (April 2026). FastAPI is still pre-1.0; the API is stable in spirit but minor version bumps occasionally introduce small breaking changes. Notes flagged with **[v0.X+]** mark features that landed in a specific version, so you can cross-check if you're on something older.

The major recent shifts to know about (as of May 2026):
- **[v0.95+]** `lifespan` context manager replaced `@app.on_event(...)` for startup/shutdown.
- **[v0.100+]** Pydantic v2 became the only supported Pydantic version (Pydantic v1 is now deprecated and being removed soon).
- **[v0.110+]** `pattern=` parameter replaced `regex=` in Query/Path (`regex=` removed entirely).
- **[v0.115+]** `Annotated[T, Depends(...)]` is the preferred dependency syntax (over the implicit-default style).
- **[v0.130+]** Strict Content-Type checking is now default — JSON requests must have `Content-Type: application/json`. Opt out with `FastAPI(strict_content_type=False)` per app or per route.
- **[v0.135+]** Streaming JSON Lines and binary data via `yield` in path operations.

Migration tips for each are in [`11-pitfalls-and-changes.md`](11-pitfalls-and-changes.md).

---

## Contents

| # | File | What you'll learn |
|---|------|-------------------|
| — | [`README.md`](README.md) | This file |
| 00 | [`00-mental-model.md`](00-mental-model.md) | What FastAPI is, the Starlette + Pydantic stack, vs Flask / Django / Litestar |
| 01 | [`01-routing-and-parameters.md`](01-routing-and-parameters.md) | App, path operations, path/query/body params, response_model, status codes |
| 02 | [`02-pydantic-integration.md`](02-pydantic-integration.md) | Request/response models, OpenAPI doc generation, validation errors as 422 |
| 03 | [`03-dependencies.md`](03-dependencies.md) | `Depends`, sub-dependencies, yield-style cleanup, dependency overrides |
| 04 | [`04-async-and-concurrency.md`](04-async-and-concurrency.md) | `async def` vs `def`, the threadpool, blocking I/O, when each runs |
| 05 | [`05-middleware-and-security.md`](05-middleware-and-security.md) | Request lifecycle, CORS, OAuth2/JWT, custom middleware, request-state context |
| 06 | [`06-errors-and-exceptions.md`](06-errors-and-exceptions.md) | `HTTPException`, custom handlers, RFC 7807-style error bodies, validation errors |
| 07 | [`07-lifespan-and-resources.md`](07-lifespan-and-resources.md) | The lifespan context manager, DB pools, LLM clients, graceful shutdown |
| 08 | [`08-testing.md`](08-testing.md) | `TestClient`, `httpx.AsyncClient`, fixtures, mocking dependencies |
| 09 | [`09-streaming-and-websockets.md`](09-streaming-and-websockets.md) | SSE, JSON Lines streaming **[v0.135+]**, binary streaming, websockets |
| 10 | [`10-production.md`](10-production.md) | uvicorn / granian, observability, structured logging, healthchecks, deploy patterns |
| 11 | [`11-pitfalls-and-changes.md`](11-pitfalls-and-changes.md) | Common mistakes + recent breaking changes + Pydantic v1→v2 implications |

---

## Suggested learning path

**If you're new to FastAPI** (~6–8 hours):
- Day 1: `00`, `01`, `02` — core endpoint mechanics
- Day 2: `03`, `04` — dependencies and async (these compound — read together)
- Day 3: `05`, `06`, `07` — operational concerns
- Day 4: `08`, `09`, `10` — testing, streaming, production
- Day 5: `11` — pitfalls and version-specific notes

**If you've used Flask or Django**: read `00` first to recalibrate, then jump to `03` (dependencies — it's where FastAPI most diverges from what you know).

**If you're updating an old FastAPI app**: skip to `11`, then re-read whichever earlier files cover the gaps.

**If you only have one hour**: read `00` (mental model) + `01` (routing) + `03` (dependencies). That's the minimum viable mental model.

---

## Prerequisites

- Comfort reading Python (functions, classes, decorators, type hints).
- Worked through Pydantic v2 basics, or you'll be reading [`../pydantic-deep-dive/`](../pydantic-deep-dive/) in parallel.
- HTTP fluency: methods, status codes, content types, headers.
- Basic async/await mental model. ([`../expert-syllabus.md`](../expert-syllabus.md) Section 3.3 covers it.)

You do NOT need:
- Existing FastAPI experience.
- ORM experience (we'll mention SQLAlchemy briefly; not required).
- Frontend / OpenAPI client generation experience.

---

## Setup

```bash
python -m pip install 'fastapi[standard]' 'uvicorn[standard]'
```

`fastapi[standard]` includes `pydantic`, `uvicorn`, `httpx` (for testing), `python-multipart` (for forms), and a few other usual extras.

Minimal app to confirm it works:

```python
# main.py
from fastapi import FastAPI

app = FastAPI()

@app.get("/")
def root():
    return {"hello": "world"}
```

Run:

```bash
uvicorn main:app --reload
# or, with the modern fastapi-cli (>= 0.111):
fastapi dev main.py
```

Visit `http://localhost:8000/` — the JSON. Visit `http://localhost:8000/docs` — Swagger UI. Visit `http://localhost:8000/redoc` — ReDoc.

---

## How this tutorial is structured

Each file follows the same shape:

1. **The 60-second summary** — what this file covers, when you'd reach for it.
2. **The mental model** — the *why* before the *what*.
3. **Working code** — runnable, with the *why* in comments.
4. **Tradeoffs and edge cases** — what's it bad at, what to watch for.
5. **An interview-ready checklist** at the bottom — bullets to internalize.

Examples are runnable on FastAPI 0.136+ unless flagged otherwise.

---

**Start here:** [`00-mental-model.md`](00-mental-model.md).
