# 00 — Mental Model

**The 60-second version:** FastAPI is a thin layer that gives you (1) declarative endpoint definitions via decorators, (2) automatic request validation and OpenAPI doc generation through Pydantic, and (3) a dependency-injection system. Underneath it's **Starlette** (the ASGI framework) plus **Pydantic** (validation). FastAPI itself is mostly orchestration — knowing what's *Starlette* vs *Pydantic* vs *FastAPI* clarifies what to look up where.

---

## What FastAPI actually is

FastAPI is a **convention layer** on top of two well-established libraries:

- **Starlette**: a minimal ASGI framework. Handles HTTP plumbing, routing, middleware, websockets, request/response objects, the event loop. Sync-friendly and async-native.
- **Pydantic** (v2 only as of FastAPI 0.100+): runtime data validation. Handles request body validation, response model serialization, JSON Schema generation.

FastAPI itself adds:
1. **Decorator-based path operations** (`@app.get(...)`).
2. **Type-hint-driven parameter parsing** — `def f(user_id: int)` automatically reads `user_id` from the path.
3. **Pydantic-driven request/response validation** — model classes become request bodies / response models.
4. **A dependency-injection system** — `Depends(...)` plumbs values into endpoints.
5. **Automatic OpenAPI generation** from your code (`/docs`, `/redoc`).

Most of "what FastAPI does" reduces to one of those two underlying libraries plus FastAPI's glue. Knowing this matters when you debug:
- Routing weird? It's likely Starlette.
- Validation weird? It's Pydantic.
- Dependency injection weird? It's FastAPI itself.

---

## What's in the box vs what you bring

FastAPI is intentionally *small*. It does not include:
- An ORM (use SQLAlchemy, Tortoise, or SQLModel).
- A migrations tool (use Alembic).
- A task queue (use Celery, RQ, Dramatiq, ARQ, or Procrastinate).
- A logging setup (use stdlib `logging`, `structlog`, or `loguru`).
- A config loader (use Pydantic Settings — see [`../pydantic-deep-dive/07-settings.md`](../pydantic-deep-dive/07-settings.md)).
- A user/auth system (use FastAPI Users, Authlib, or roll your own with the OAuth2 building blocks).

This is by design — FastAPI is a web framework, not a stack. You compose it with whatever fits your problem.

This also means: every "production-grade" FastAPI app looks pretty similar in shape, even though FastAPI doesn't dictate the shape. Conventions emerge.

---

## FastAPI vs the Python web framework field

The thing that lets you place FastAPI well:

| Framework | Sync/Async | Validation | DI | OpenAPI | Best for |
|-----------|------------|-----------|-----|---------|----------|
| **FastAPI** | Async-native, sync OK | Pydantic | Yes (`Depends`) | Auto | Modern API services, especially with LLMs |
| **Litestar** | Async-native | Pydantic / msgspec / attrs | Yes | Auto | Same target as FastAPI; faster, smaller community |
| **Flask** | Sync (Quart for async) | Manual / Marshmallow | Manual | Manual / Flask-RESTX | Mature ecosystem, simple needs |
| **Django** | Mostly sync (DRF) | Manual / DRF serializers | Manual | DRF Spectacular plugin | Full-stack web apps with DB-heavy domain |
| **Starlette** | Async-native | None | None | None | Underlying ASGI when you don't need FastAPI's opinions |
| **Sanic** / **Quart** | Async-native | None / manual | None | Manual | Async Flask-likes; less popular than FastAPI |

The one to watch is **Litestar** — explicitly built as a FastAPI alternative with similar philosophy, faster startup, and msgspec support out of the box. As of May 2026, FastAPI still dominates the ecosystem (more docs, more libraries, more stack-overflow answers, all the LLM SDKs build with it in mind). Litestar is the strong second choice when performance matters.

**For modern Python AI / API work** — especially anything LLM-flavored — FastAPI is the default for good reason: every relevant LLM SDK assumes Pydantic, every code example online uses FastAPI, every tutorial integrates with the FastAPI dependency system.

---

## Why type hints drive everything

The defining FastAPI move is using Python type hints to drive both *runtime behavior* and *documentation*. A toy example:

```python
from fastapi import FastAPI

app = FastAPI()

@app.get("/users/{user_id}")
def get_user(user_id: int, include_archived: bool = False) -> dict:
    return {"user_id": user_id, "include_archived": include_archived}
```

What FastAPI infers from those signatures:
- `user_id` is a path parameter (because `{user_id}` appears in the path).
- `user_id: int` → "parse as int; validate; reject if not parseable."
- `include_archived: bool = False` → "query parameter, optional, default False."
- Return type is `dict` (FastAPI doesn't validate dicts strictly; for that, use a Pydantic response_model).

The OpenAPI doc generated from this includes:
- The path with `{user_id}` parameter (type integer, required).
- The query parameter `include_archived` (type boolean, optional, default false).
- A successful response.

You wrote four lines; FastAPI did all the routing, parsing, validation, and documentation. **This is the value proposition.** It compounds: every endpoint you write costs less than the one in Flask, and every endpoint you read is more self-documenting.

---

## The request lifecycle

When a request hits FastAPI, here's the sequence:

```
HTTP request
   ↓
ASGI server (uvicorn / granian)
   ↓
ASGI middleware chain (CORS, GZip, custom...)
   ↓
Starlette routing (find matching path operation)
   ↓
FastAPI parameter parsing (path, query, body via Pydantic)
   ↓
Dependencies resolved (Depends, sub-deps, yield-style setup)
   ↓
Path operation function runs (your async def or def)
   ↓
Yield-style cleanup runs (in reverse dependency order)
   ↓
Response serialization (Pydantic if response_model)
   ↓
ASGI middleware (post-response)
   ↓
HTTP response
```

This sequence is worth memorizing — when something behaves weirdly, you can ask "which step is this happening in?" and narrow the search.

The interesting one is **dependencies**: they're resolved before your endpoint runs, can do their own setup (e.g., open a DB connection, validate auth), and (with `yield`) clean up after the endpoint returns.

The other interesting one is **async vs sync**: FastAPI handles both, but they run in different places (event loop vs threadpool). See [`04-async-and-concurrency.md`](04-async-and-concurrency.md).

---

## What FastAPI is NOT

A list of misconceptions worth pre-vaccinating against:

### Not a "fast Flask"

It's not "Flask with types." The dependency system, the Pydantic-everywhere stance, and the strict request validation make it conceptually different. Habits from Flask can hurt — e.g., reaching for `request.json` directly instead of declaring a Pydantic body model.

### Not for HTML rendering

You *can* render HTML with FastAPI (using `Jinja2Templates`), but the framework is API-first. For server-side-rendered apps, Django is usually better. For "API + minimal HTML" use cases, FastAPI is fine but you'll feel the friction.

### Not a frontend framework

Obvious but worth saying. FastAPI gives you the `/docs` UI free. For real frontend work, your frontend (React, Vue, etc.) calls the FastAPI backend over HTTP.

### Not the only way to write Python web services

For high-performance or non-API workloads, alternatives exist (Litestar, Starlette directly, msgspec-based stacks). FastAPI's strength is *productivity* in the typical API + Pydantic + LLM space, not raw throughput. For tight perf budgets, profile.

### Not a security framework

It gives you primitives (OAuth2 password flow helper, JWT helpers via dependencies). It does not give you a full identity/auth system. Use Authlib, FastAPI Users, or a real OAuth provider.

---

## What FastAPI optimizes for

Worth being explicit about the design priorities:

1. **Developer ergonomics** — type-driven, decorators, sensible defaults. Most decisions favor "easy to write" over "infinite flexibility."
2. **Documentation generation** — OpenAPI is a first-class output, not an afterthought.
3. **Validation by default** — bad input never reaches your business logic.
4. **Async-native concurrency** — designed for I/O-bound services from day one.
5. **Pydantic synergy** — every layer uses Pydantic, including the SDK ecosystem (LLM tools, settings, etc.).

What it doesn't optimize for:
- Raw req/sec throughput (Litestar and msgspec-based stacks are faster).
- Sync-first workflows (it works, but the async paths are the design center).
- Pluggability of Starlette internals (you can drop down to Starlette, but that's leaving FastAPI's contract).

---

## A worked tour: a complete tiny service

Here's the shape of a small but real FastAPI service. Don't worry about understanding everything — the rest of the tutorial breaks each piece down. Read it for the *vibe*.

```python
# main.py
from contextlib import asynccontextmanager
from typing import Annotated
from datetime import datetime
from fastapi import FastAPI, Depends, HTTPException
from pydantic import BaseModel, Field, EmailStr, AwareDatetime, ConfigDict
from pydantic_settings import BaseSettings, SettingsConfigDict


# 1. Settings (loaded from env)
class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MYAPP_", env_file=".env")
    database_url: str
    api_key: str

# 2. Lifespan: startup and shutdown
@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = Settings()
    app.state.db = await create_database_pool(settings.database_url)
    app.state.llm_client = create_llm_client(settings.api_key)
    yield
    await app.state.db.close()
    await app.state.llm_client.close()

app = FastAPI(
    title="MediBook Patient Service",
    version="1.0.0",
    lifespan=lifespan,
)

# 3. Pydantic models — boundary types
class CreatePatientRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Annotated[str, Field(min_length=1, max_length=200)]
    email: EmailStr
    date_of_birth: AwareDatetime

class PatientResponse(BaseModel):
    id: str
    name: str
    email: EmailStr
    created_at: AwareDatetime

# 4. Dependencies
async def get_db_pool():
    # see file 03 for the full pattern; placeholder here
    ...

async def get_current_user(token: Annotated[str, Header(alias="authorization")]):
    # see file 05 for auth dependencies
    ...

# 5. Endpoints
@app.post("/patients", response_model=PatientResponse, status_code=201)
async def create_patient(
    body: CreatePatientRequest,
    db: Annotated[Pool, Depends(get_db_pool)],
    user: Annotated[User, Depends(get_current_user)],
) -> PatientResponse:
    if not user.can_create_patients:
        raise HTTPException(403, "Forbidden")
    new_id = await db.create_patient(body.model_dump())
    return PatientResponse(
        id=new_id,
        name=body.name,
        email=body.email,
        created_at=datetime.now(UTC),
    )

@app.get("/patients/{patient_id}", response_model=PatientResponse)
async def get_patient(
    patient_id: Annotated[str, Field(pattern=r"^P-\d+$")],
    db: Annotated[Pool, Depends(get_db_pool)],
    user: Annotated[User, Depends(get_current_user)],
) -> PatientResponse:
    record = await db.get_patient(patient_id)
    if record is None:
        raise HTTPException(404, "Patient not found")
    return PatientResponse.model_validate(record, from_attributes=True)
```

What's happening:
- **Settings** loaded from env at startup.
- **Lifespan** opens DB pool and LLM client at startup, closes them on shutdown.
- **Pydantic models** for request body and response shape.
- **Dependencies** for shared resources (DB pool) and auth.
- **Endpoints** declared as type-hinted async functions.
- **OpenAPI docs** auto-generated from all of the above.

You write your domain logic; FastAPI handles the rest.

---

## What you should be able to do after this tutorial

After reading this folder cover to cover and trying the examples:

- [ ] Build a FastAPI app with multiple endpoints, request/response Pydantic models, and proper status codes.
- [ ] Use `Depends` for shared dependencies (DB pools, auth, settings).
- [ ] Choose between `async def` and `def` for an endpoint and explain why.
- [ ] Set up startup/shutdown via the lifespan context manager.
- [ ] Write tests with `TestClient` (sync) or `httpx.AsyncClient` (async) and override dependencies for tests.
- [ ] Stream responses (SSE, JSON Lines, binary) when needed.
- [ ] Diagnose 422 validation errors and customize their shape.
- [ ] Add CORS, custom middleware, and structured logging.
- [ ] Migrate code from `@app.on_event` to lifespan, from `regex=` to `pattern=`, from Pydantic v1 to v2 in a FastAPI context.

---

## Where to find authoritative answers

- **Official docs**: [`fastapi.tiangolo.com`](https://fastapi.tiangolo.com/) — the best framework docs in the Python ecosystem.
- **Release notes**: [`fastapi.tiangolo.com/release-notes/`](https://fastapi.tiangolo.com/release-notes/) — track breaking changes.
- **GitHub Discussions**: surprisingly active; the maintainer answers questions personally.

The official docs are excellent for *reference* — looking up "how do I add a header dependency?" The narrative below is for *understanding* — knowing why dependencies exist, what `async def` vs `def` actually means, what to reach for in production.

---

## Interview-ready checklist for the mental model

- [ ] You can articulate, in 30 seconds, what FastAPI is: type-driven, Starlette + Pydantic, with `Depends`.
- [ ] You can name the layers: ASGI server → middleware → Starlette routing → param parsing → dependencies → endpoint.
- [ ] You know FastAPI is async-native but supports sync, and you can name where the difference matters.
- [ ] You know FastAPI 0.100+ requires Pydantic v2.
- [ ] You can name three things FastAPI does NOT include (ORM, migrations, task queue, etc.).
- [ ] You can compare FastAPI to Litestar, Flask, and Django on at least two axes.

---

**Next up:** [`01-routing-and-parameters.md`](01-routing-and-parameters.md) — endpoints, path/query/body parameters, response models, status codes.
