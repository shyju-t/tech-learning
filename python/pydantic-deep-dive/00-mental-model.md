# 00 — Mental Model

**The 60-second version:** Pydantic v2 is a runtime data-validation and serialization library, written as a thin Python layer over a Rust core (`pydantic-core`). You declare your data shapes as classes, and Pydantic gives you parsing-from-JSON, validation, error reporting, JSON Schema generation, and serialization. It's the standard "boundary layer" for Python services in 2026 — used by FastAPI, the OpenAI / Anthropic SDKs, LangChain, and most modern Python web frameworks.

It is **not** an ORM, not a `dataclass` replacement for in-memory-only types, and not a general-purpose serializer for Python objects. Pick the right tool by understanding what Pydantic is *for*.

---

## What Pydantic actually is

When data crosses a trust boundary into your Python program — an HTTP request body, a JSON response from an external API, a YAML config file, an LLM's structured output, an environment variable — you have to assume it's malformed until proven otherwise. The work of "prove it's well-formed and turn it into typed Python objects" is **parsing** plus **validation**. Pydantic is the library that does both.

```python
from pydantic import BaseModel

class CreateUserRequest(BaseModel):
    name: str
    age: int
    email: str

# At a boundary, you have a dict from JSON or similar:
incoming = {"name": "Alice", "age": "30", "email": "alice@example.com"}

# Pydantic parses + validates + coerces:
req = CreateUserRequest.model_validate(incoming)

# Now `req` is a real object with real types:
print(type(req.age))    # <class 'int'>  (string "30" was coerced to int)
```

Three things just happened:
1. **Parsing**: the dict was walked according to the model's structure.
2. **Validation**: every field was checked against its declared type.
3. **Coercion**: `"30"` became `30` because `age: int` allowed it.

When parsing/validation fails, Pydantic raises a `ValidationError` containing structured information about *every* problem (not just the first one):

```python
incoming = {"name": "Alice", "age": "thirty"}
req = CreateUserRequest.model_validate(incoming)
# pydantic_core._pydantic_core.ValidationError: 2 validation errors:
# age: Input should be a valid integer ...
# email: Field required ...
```

This is the *boundary value proposition*. Wrong data fails fast, with location-specific errors, before any of your business logic runs.

---

## What Pydantic is NOT

A list of common misuses worth pre-vaccinating against:

### Not an ORM
Pydantic doesn't talk to databases. SQLAlchemy, Django ORM, Tortoise — those are ORMs. Pydantic models often *carry* data to/from ORMs (e.g., `Patient.model_validate(orm_user)` via `from_attributes=True`), but they don't manage persistence themselves. SQLModel is a project that mashes Pydantic and SQLAlchemy together if you want one library for both.

### Not a `dataclass` replacement
For in-memory-only types — events, value objects, internal records — `@dataclass` is *better* than Pydantic. Reasons:
- Construction is ~10× faster (no validation).
- No runtime dependency.
- Easier to subclass cleanly.
- Plays better with mypy.

Use Pydantic when data crosses a boundary or comes from outside. Use `dataclass` for trusted in-process types.

### Not a serializer for arbitrary Python objects
Pydantic serializes its own `BaseModel` instances cleanly. For arbitrary Python objects (a `numpy` array, a `Path` object), you write a custom serializer or use a different tool (`msgspec`, `orjson`, `pickle`). Pydantic isn't trying to be a universal "object → JSON" tool.

### Not a runtime type checker
Pydantic validates *Pydantic models* and the values you assign to them. It doesn't type-check arbitrary function calls. For that, use mypy / pyright at edit time, or `beartype` / `typeguard` at runtime.

---

## Pydantic vs the alternatives

A side-by-side. Pick based on what you actually need.

| Use case | Best tool | Why |
|----------|-----------|-----|
| Validate untrusted JSON (HTTP body, LLM output) | **Pydantic** | What it's designed for; rich errors, JSON Schema |
| In-memory typed records, trusted | **`@dataclass`** | Faster, lighter, simpler |
| Same as above + lots of fields, want `__init__`/`__eq__` | **`@dataclass`** | Same reason |
| In-memory but want frozen + slots + custom converters | **`attrs`** | More flexible than dataclasses, no boundary need |
| Maximum performance JSON ↔ Python | **`msgspec`** | 3–10× faster than Pydantic; smaller surface |
| Schema generation for OpenAPI / FastAPI | **Pydantic** | Built-in; tightly integrated with FastAPI |
| Settings / config from env / dotenv | **`pydantic-settings`** | Same model semantics applied to env vars |
| Tool / function-calling args for LLMs | **Pydantic** | The Anthropic / OpenAI SDKs accept Pydantic schemas directly |

Most senior Python codebases use *both* `@dataclass` and Pydantic, with a clear convention: "Pydantic for boundaries, dataclass for the rest." If you're reaching for Pydantic for a purely internal record, ask why.

### A specific note on `msgspec`

`msgspec` is faster than Pydantic and arguably has a cleaner API. It's the right choice for performance-critical paths (high-throughput services where validation is a bottleneck). However:
- Smaller ecosystem (no FastAPI integration).
- LLM SDKs accept Pydantic, not msgspec.
- Less mature (smaller team, newer).

For most teams in 2026, Pydantic is the right default and `msgspec` is the optimization-when-needed escape hatch.

---

## How v2 is built (and why it matters)

Pydantic v2 (released October 2023) is a from-scratch rewrite of v1, with the validation core in Rust (`pydantic-core`). The Python layer (`pydantic`) declares models and forwards work to Rust. This means:

- **5–50× faster validation** than v1, especially for nested models.
- **Strict separation** between the *schema* (defined by the model class) and the *validator* (compiled from the schema, in Rust).
- **JSON-direct validation**: `model_validate_json(b'{...}')` skips the Python `dict` round-trip — bytes go straight to Rust, then back as a Python object.

Practical implications:
- Many v1 patterns no longer work (`Config` class → `model_config` dict, `validator` → `field_validator`, etc.). If you're updating old code, see [`10-pitfalls-and-migration.md`](10-pitfalls-and-migration.md).
- Pure-Python custom validators are slower than the built-in ones; use built-ins where possible.
- Stack traces for validation errors stop at the Rust boundary — they look slightly different from regular Python exceptions.

You don't need to be a Rust expert to use Pydantic. You should know that the speed comes from Rust, that custom Python validators *can* slow it down, and that v2's API is genuinely different from v1's.

---

## The "model" mental shorthand

A Pydantic *model* (a subclass of `BaseModel`) is best understood as **three things rolled into one**:

1. **A type declaration**: a class with annotated attributes. Like a dataclass.
2. **A validator**: knows how to take a dict (or JSON bytes) and produce a typed instance, raising on bad input.
3. **A serializer**: knows how to turn an instance back into a dict (or JSON), with options for which fields to include, exclude, alias, etc.

```python
class User(BaseModel):       # 1. Type declaration
    id: int
    name: str

User.model_validate({...})    # 2. Validator
user.model_dump()             # 3. Serializer
```

Most of the API surface is one of those three things or a customization knob on one of them.

---

## When you'd reach for each "thing" Pydantic gives you

A taxonomy of what Pydantic does, with the file in this tutorial that covers each:

| Capability | When you need it | File |
|-----------|-------------------|------|
| Define typed records that validate input | Always (the core) | [`01`](01-models-and-fields.md) |
| Custom rules per field (regex, range, "must contain") | Beyond what types alone give you | [`02`](02-validators.md) |
| Cross-field rules ("end > start") | When two fields together must be consistent | [`02`](02-validators.md) |
| Optional, union, discriminated union types | Modeling "this or that" | [`03`](03-types-deep.md) |
| Nested models | Anything beyond the simplest payload | [`03`](03-types-deep.md) |
| Generic models | Reusable wrappers like `Page[Item]` | [`03`](03-types-deep.md) |
| Serialize back to dict / JSON | Any time you write a response or persist | [`04`](04-serialization.md) |
| Computed/derived fields | When some fields are functions of others | [`04`](04-serialization.md) |
| Strict mode (no coercion) | Trusted data; or paranoid validation | [`05`](05-strict-and-coercion.md) |
| Generate OpenAPI / JSON Schema | Documenting an API; LLM tool definition | [`06`](06-json-schema-and-openapi.md) |
| Configure from env vars / dotenv | Application configuration | [`07`](07-settings.md) |
| FastAPI / LLM tool-calling integration | Apps in this domain | [`08`](08-application-patterns.md) |

Each row is a distinct capability you can dip into independently.

---

## A worked example to ground the model

Here's what a real, slightly-complete Pydantic-shaped service looks like:

```python
from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field, EmailStr, field_validator

# Boundary type: incoming HTTP request body
class CreatePatientRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    date_of_birth: datetime
    locale: Literal["fr-FR", "de-DE", "en-GB"] = "fr-FR"

    @field_validator("date_of_birth")
    @classmethod
    def must_be_past(cls, v: datetime) -> datetime:
        if v >= datetime.now(tz=v.tzinfo or None):
            raise ValueError("date_of_birth must be in the past")
        return v

# Boundary type: outgoing HTTP response
class PatientResponse(BaseModel):
    id: int
    name: str
    email: EmailStr
    locale: str
    created_at: datetime

# Internal type: how the application sees a patient
# (notice this is NOT a Pydantic model — pure data, faster)
from dataclasses import dataclass
@dataclass(frozen=True, slots=True)
class Patient:
    id: int
    name: str
    email: str
    date_of_birth: datetime
    locale: str
    created_at: datetime
```

What's happening here:
- **Pydantic on the way in**: validates the incoming request — wrong data fails before business logic runs.
- **`@dataclass` for the internal representation**: trusted, faster, simpler.
- **Pydantic on the way out**: shapes the response, controls what fields are exposed (e.g., `date_of_birth` deliberately omitted from the response).

This shape — Pydantic at the edges, dataclass in the middle — is the most common modern Python service pattern.

---

## What you should be able to do after this tutorial

After reading this folder cover to cover and trying the examples, you should be able to:

- [ ] Choose between Pydantic, `dataclass`, and `attrs` for any given record type.
- [ ] Design a request/response model pair for an HTTP endpoint, with appropriate validation.
- [ ] Define an LLM tool call's args using a Pydantic model and convert it to the SDK's expected schema format.
- [ ] Write field-level and model-level custom validators, knowing when to use `before` vs `after` mode.
- [ ] Discriminated-union your way through "events", "intents", or "messages" types cleanly.
- [ ] Read Pydantic's validation errors fluently and surface them in API responses.
- [ ] Configure an application from env vars + dotenv with `pydantic-settings`.
- [ ] Tell whether Pydantic is the right tool for a performance-critical path (and what to reach for if not).
- [ ] Migrate a v1 model to v2 syntax without breaking the consumers.

---

## Where to find authoritative answers

The official docs are excellent: [`docs.pydantic.dev`](https://docs.pydantic.dev/). They are however a *reference*, not a tutorial. This tutorial is the narrative; the docs are the encyclopedia. Use both.

For Pydantic-specific questions in your code, the most efficient pattern is:
1. Try the obvious thing first.
2. If you hit a `ValidationError` with a confusing message, paste the error into the docs search.
3. If you need a feature you can't find, check `pydantic.types` and `pydantic.functional_validators` — there are many built-in helpers.

---

## Interview-ready checklist for the mental model

- [ ] You can articulate, in 30 seconds, what Pydantic is for.
- [ ] You can name three things Pydantic is *not*, with examples of what to use instead.
- [ ] You can compare Pydantic, `dataclass`, `attrs`, and `msgspec` on at least two axes.
- [ ] You know v2 has a Rust core and what that implies for performance.
- [ ] You can sketch the "Pydantic at boundaries, dataclass in the middle" pattern.

---

**Next up:** [`01-models-and-fields.md`](01-models-and-fields.md) — defining models, declaring fields, the `Field()` function, constraints, and aliases.
