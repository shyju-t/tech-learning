# 09 — Performance and Internals

**The 60-second version:** Pydantic v2's validation core is in Rust (`pydantic-core`), making it 5–50× faster than v1. Most apps never need to optimize Pydantic itself. When you do — high-throughput services, batch validators of 100k+ records — the levers are: `model_construct()` for trusted data, `model_validate_json(bytes)` instead of dict-roundtrip, fewer custom Python validators, switching to `msgspec` for the hot path.

---

## How Pydantic v2 is built

A simplified architecture:

```
                ┌────────────────────────────────────────┐
                │           Your code (Python)            │
                │  class User(BaseModel): name: str       │
                └──────────────────┬─────────────────────┘
                                   │ class definition
                                   ▼
                ┌────────────────────────────────────────┐
                │          pydantic (Python)             │
                │  Reads annotations, builds CoreSchema  │
                └──────────────────┬─────────────────────┘
                                   │ schema dict
                                   ▼
                ┌────────────────────────────────────────┐
                │       pydantic-core (Rust)             │
                │   Compiles schema into a validator     │
                │   Runs validation on every call        │
                └────────────────────────────────────────┘
```

When you define a `BaseModel`, the Python side parses the annotations and produces a *core schema* (a deeply nested dict describing the model's structure). The Rust side compiles this into an efficient validator. When you call `model_validate(data)`, the data goes straight to Rust, which validates against the compiled schema and returns a Python object.

What this means in practice:
- **Class definition is slightly slower** than a dataclass (the schema build).
- **Validation per call is much faster** than v1.
- **Custom Python validators interrupt the Rust path** and add overhead.

You can see the core schema if you're curious:

```python
from pydantic import BaseModel

class User(BaseModel):
    name: str
    age: int

# The compiled schema (stored on the class)
print(User.__pydantic_core_schema__)
```

Most of the time you don't need to look — but knowing it exists helps when debugging weird behavior.

---

## Benchmarks (rough numbers)

Approximate validation throughput on a 2024 laptop, validating a typical small model from a Python dict:

| Library | Throughput | Notes |
|---------|-----------|-------|
| Plain class (no validation) | ~10M/s | The "free" baseline |
| `@dataclass` | ~5M/s | No validation either |
| Pydantic v2 | ~1–2M/s | Full validation in Rust |
| Pydantic v1 | ~50–200K/s | Pure-Python validation |
| `msgspec` | ~5M/s | Faster than Pydantic v2 |
| `attrs` | ~3M/s | With `validators=` |

So Pydantic v2 is ~10–40× faster than v1 but still ~5× slower than raw construction. For most workloads this is irrelevant — even a slow Pydantic call is microseconds. For 100k records being validated in batch, it adds up.

---

## When Pydantic is the bottleneck

Signs to watch for:

- Profiles show > 5% time in `pydantic_core` or `model_validate`.
- Batch jobs validating thousands of records take measurably long.
- A high-throughput service is CPU-bound and the profile points at validation.

If you don't see one of these, don't optimize.

---

## Optimization 1: `model_construct()` for trusted data

When the data is *guaranteed* valid (e.g., loaded from your own database, computed by your own code), skip validation:

```python
class User(BaseModel):
    id: int
    name: str
    email: str

# Slow path — validates
u = User.model_validate({"id": 1, "name": "Alice", "email": "a@b.com"})

# Fast path — no validation, blind construction
u = User.model_construct(id=1, name="Alice", email="a@b.com")
```

`model_construct()` is *almost free* — it bypasses Rust validation entirely. Trade-off: if the data is wrong, you get garbage in your model with no error. Use only when:
- You loaded the data from a trusted source (your own DB, your own service).
- Validation has already happened upstream.

A common pattern in services:

```python
async def get_user_from_db(user_id: int) -> User:
    row = await db.fetch_one("SELECT id, name, email FROM users WHERE id = $1", user_id)
    # row is from your DB — types are guaranteed
    return User.model_construct(**dict(row))
```

vs:

```python
async def get_user_from_external_api(user_id: int) -> User:
    response = await external_api.get(f"/users/{user_id}")
    # response is from outside — must validate
    return User.model_validate(response.json())
```

DB-loaded? Construct. External-API? Validate. Easy heuristic.

---

## Optimization 2: `model_validate_json(bytes)` over `dict` roundtrip

This is the most common Pydantic perf foot-gun:

```python
# SLOW
import json
raw = await request.body()
data = json.loads(raw)             # bytes → Python dict
user = User.model_validate(data)   # Python dict → User

# FAST
raw = await request.body()
user = User.model_validate_json(raw)    # bytes → User, all in Rust
```

The `model_validate_json` path skips the Python `dict` intermediate — bytes go straight to Rust, get parsed and validated, return as a Python object. For larger JSON payloads, the speedup is significant (often 2–3×).

In FastAPI, this is the default — it uses `model_validate_json` under the hood. But if you're calling Pydantic manually (e.g., from a queue consumer that already has bytes), this matters.

---

## Optimization 3: Skip custom Python validators where possible

Custom validators have to leave the Rust path and call into Python. Each one adds overhead.

```python
# SLOWER — Python callback per field per validation
class A(BaseModel):
    name: str

    @field_validator("name")
    @classmethod
    def normalize(cls, v: str) -> str:
        return v.strip().lower()
```

Where possible, use built-in Pydantic features:

```python
# FASTER — Rust handles it
class A(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, str_to_lower=True)
    name: str
```

Other Rust-native features that replace Python validators:
- `Field(min_length=, max_length=, pattern=)` instead of custom checks.
- `Field(strict=True)` instead of "raise if not int."
- `EmailStr` instead of regex check.
- `AwareDatetime` instead of "raise if no tz."

Reserve custom validators for things that genuinely can't be expressed in built-ins.

---

## Optimization 4: Avoid `validate_assignment`

`validate_assignment=True` re-validates the model on every attribute assignment:

```python
class User(BaseModel):
    model_config = ConfigDict(validate_assignment=True)
    age: int = Field(ge=0)

u = User(age=30)
u.age = -5    # ValidationError
u.age = 31    # validates again — costs CPU
```

Useful for safety-critical mutable models. Not free. If you have many assignments per second, the overhead matters. Default is `False`; turn on deliberately.

For long-lived mutable models, prefer `frozen=True` + `model_copy(update=...)` — replace, don't mutate.

---

## Optimization 5: `Annotated` over `Field(...)` defaults

Class-level `Field(...)` defaults are slightly slower at construction time than `Annotated[T, Field(...)]`. The difference is small but real for very high-throughput cases.

```python
# Slightly slower
class A(BaseModel):
    x: int = Field(ge=0)

# Slightly faster
class A(BaseModel):
    x: Annotated[int, Field(ge=0)]
```

Negligible for most code. Consistent style is more important than this micro-optimization.

---

## Optimization 6: Avoid generating JSON Schema repeatedly

`model_json_schema()` is moderately expensive. Don't call it per-request:

```python
# WRONG — generates schema on every call
@app.post("/query")
async def query(req: QueryRequest):
    schema = QueryRequest.model_json_schema()    # don't!
    ...

# RIGHT — generate once at module level
QUERY_REQUEST_SCHEMA = QueryRequest.model_json_schema()

@app.post("/query")
async def query(req: QueryRequest):
    schema = QUERY_REQUEST_SCHEMA
    ...
```

Cache schemas at module load time. For LLM tool calling, the schema is part of the static configuration — generate once, reuse forever.

---

## Optimization 7: TypeAdapter for non-model types

Sometimes you want to validate a raw type (a list, a dict, a primitive) without wrapping it in a `BaseModel`. Use `TypeAdapter`:

```python
from typing import Annotated
from pydantic import TypeAdapter, Field

# Validate a list of ints
IntListAdapter = TypeAdapter(list[Annotated[int, Field(ge=0)]])

valid_ints = IntListAdapter.validate_python([1, 2, 3, 4])
# [1, 2, 3, 4]

IntListAdapter.validate_python([1, -1, 3])
# ValidationError: Input should be greater than or equal to 0
```

`TypeAdapter` is the right tool when:
- You don't need a class.
- You want to validate a one-off shape.
- You want JSON Schema for a non-class type.

It uses the same Rust core, so it's the same speed as `model_validate` on a class.

---

## Memory considerations

Pydantic models have some overhead vs raw classes:
- The Rust validator (shared across instances of the same class).
- A few extra attributes per instance (e.g., `__pydantic_fields_set__`).

For most workloads this doesn't matter. For very-high-instance-count caches (millions of models in memory), consider:
- `__slots__` (dataclasses support slots; Pydantic models support `__slots__` via `model_config = ConfigDict(slots=True)` since v2.5+ — *but* not all features work with slots; check the docs for the v2.x version you're on).
- Switching to plain dataclasses with `slots=True, frozen=True` for the in-memory representation, and using Pydantic only at the boundary.

The "Pydantic at boundaries, dataclass internally" pattern from `00-mental-model.md` exists partly for this reason.

---

## When to switch to `msgspec`

`msgspec` is faster than Pydantic by 3–10× for most workloads. The cost: smaller ecosystem, no FastAPI integration, no LLM SDK support.

Reach for `msgspec` when:
- You have a CPU-bound service where validation is profiled as a top cost.
- You have a high-throughput data pipeline (>10k records/sec).
- You don't need OpenAPI / FastAPI / LLM tool-calling integration.

Don't switch when:
- You're doing typical web app traffic (< 5k RPS per worker).
- You need FastAPI / LLM integration.
- The team isn't comfortable maintaining two libraries.

A common pattern: Pydantic for the boundary (small per-request cost), `msgspec` for any large-volume internal data path.

---

## When to switch to `orjson`

`orjson` is a faster JSON encoder/decoder than the stdlib `json`. Pydantic v2 supports a `mode="json"` for serialization that goes through Rust, but if you're producing JSON outside of Pydantic (e.g., serving cached responses), `orjson` is still useful:

```python
import orjson

# Pydantic to dict, orjson to JSON
data = user.model_dump(mode="json")
raw = orjson.dumps(data)

# vs the slower:
raw = user.model_dump_json().encode()
```

For most cases the speed difference doesn't matter. For high-throughput JSON output (analytics, log streams), it adds up.

---

## Profiling Pydantic in practice

Two ways to find Pydantic hotspots:

### Quick: cProfile + snakeviz

```python
import cProfile
cProfile.run("for _ in range(100000): User.model_validate(data)", "prof.out")

# Then:
# pip install snakeviz
# snakeviz prof.out
```

Look for time in `pydantic_core` modules. If it's a big slice, optimize. If it's tiny, don't.

### Production: structured timing

```python
import time

start = time.perf_counter()
user = User.model_validate(data)
elapsed = time.perf_counter() - start
metrics.observe("user_validation_seconds", elapsed)
```

Track p50, p95, p99 over time. Sudden spikes mean a model schema or data shape changed.

---

## Common perf misconceptions

### "Pydantic is slow"

It was, in v1. v2 is fast enough that for most apps you'll never notice. If your app is slow, profile *before* assuming Pydantic is the cause.

### "I should write everything as Pydantic for safety"

No. Internal data should be `dataclass` or plain classes. Pydantic is for boundaries.

### "More validators = safer"

Each validator adds latency. Validators are good for catching real shape errors; they're not free for "extra paranoia."

### "Caching `model_validate` results"

You'd think caching is a win, but Pydantic validation is so fast that the cache lookup often costs more than the validation. Don't bother unless you've measured.

### "model_dump() is the slow part"

Validation is usually faster than serialization (the Rust side has to walk the object graph and build a dict). For high-output throughput, look at serialization paths first.

---

## Worked example: a high-throughput validation pipeline

A queue consumer processing thousands of events per second:

```python
import asyncio
from typing import Literal
from pydantic import BaseModel, Field, AwareDatetime

class IncomingEvent(BaseModel):
    """Validate at boundary — events come from other services."""
    event_id: str
    event_type: Literal["click", "view", "submit"]
    timestamp: AwareDatetime
    user_id: str
    metadata: dict = Field(default_factory=dict)

async def process_events(queue: asyncio.Queue) -> None:
    while True:
        raw_bytes = await queue.get()
        try:
            # Fast path: bytes → Rust → typed model
            event = IncomingEvent.model_validate_json(raw_bytes)
        except ValidationError as e:
            log.warning("invalid event", extra={"error": str(e)})
            continue

        # Hot path: trusted internal model from validated event
        # (Skipping validation on the internal type — already checked)
        await handle_event(event)
```

For the *internal* representation, you might use a frozen dataclass:

```python
from dataclasses import dataclass

@dataclass(frozen=True, slots=True)
class HandledEvent:
    event_id: str
    type_: str
    user_id: str
    timestamp: datetime
```

Construction of `HandledEvent(...)` is ~5× faster than even a fast Pydantic model. The boundary — `IncomingEvent` — does the heavy lifting; the internal type is lean.

---

## What's coming in future Pydantic versions

As of May 2026, the team is working on:
- More serialization paths in Rust (faster `model_dump`).
- Better support for slots and immutability.
- Improvements to `Annotated` validator composition.
- Additional built-in types (specific date/time formats, geographic types, etc.).

Don't bet your perf strategy on un-shipped features. The current performance is already very good for typical web apps.

---

## Interview-ready checklist

- [ ] You know Pydantic v2's validation runs in Rust via `pydantic-core`.
- [ ] You can name 3 ways to make Pydantic faster (`model_construct`, `model_validate_json` from bytes, fewer custom validators).
- [ ] You know `model_construct()` skips validation — and when that's safe.
- [ ] You can articulate when to switch to `msgspec` (and when not to).
- [ ] You don't add validators for paranoia; you measure first.
- [ ] You cache `model_json_schema()` if you call it often.
- [ ] You use `TypeAdapter` for non-model validations.
- [ ] You don't optimize without profiling.

---

**Next up:** [`10-pitfalls-and-migration.md`](10-pitfalls-and-migration.md) — common mistakes and v1 → v2 migration.
