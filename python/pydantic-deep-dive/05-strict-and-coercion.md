# 05 — Strict and Coercion

**The 60-second version:** Pydantic by default coerces values: `"30"` becomes `int(30)`, `"true"` becomes `True`, `1.0` becomes `int(1)`. This is "lax mode." It's helpful for HTTP (form data is all strings) and harmful when you actually want type errors to surface (e.g., from JSON, where types are explicit). Strict mode disables coercion. The key distinction is **JSON-mode validation** (where coercion makes sense for some types) vs **Python-mode validation** (where you usually want types to match).

---

## What "coercion" means

When Pydantic encounters a value that doesn't *exactly* match the declared type but is "close enough," it tries to convert it. By default:

```python
from pydantic import BaseModel

class A(BaseModel):
    x: int
    y: bool
    z: float

A.model_validate({"x": "30", "y": "true", "z": "3.14"})
# A(x=30, y=True, z=3.14)    — all coerced
```

Coercions Pydantic does in default (lax) mode:

| Target type | Accepts |
|-------------|---------|
| `int` | `str` of digits, `float` whose value is integer (`1.0`), `bool` |
| `float` | `str` of a number, `int`, `Decimal` |
| `bool` | `"true"`, `"True"`, `"yes"`, `"on"`, `"1"`, `1`, etc. |
| `str` | `int`, `float`, `bool`, `bytes` (decoded UTF-8) |
| `bytes` | `str` (encoded UTF-8) |
| `datetime` | ISO 8601 string, Unix timestamp int/float |
| `Decimal` | `str`, `int`, `float` |
| `list` | `tuple`, `set`, `frozenset`, generator |
| `set` | `list`, `tuple`, generator |
| `Path` | `str` |
| `UUID` | `str` |
| `Enum` | the enum's *value* (e.g., the string `"active"` becomes `Status.ACTIVE`) |

Coercions Pydantic does NOT do:

- `dict` ↔ `list` (incompatible shapes)
- Random string → arbitrary object
- `None` → primitives (e.g., `None` to `int`)

---

## Why coercion exists

Originally, Pydantic was built for HTTP-shaped input. HTTP form data is *all strings*. Query parameters are all strings. Even some JSON consumers send numbers as strings. Without coercion:

```python
class CreateUserRequest(BaseModel):
    age: int

# Form data arrives as: {"age": "30"}
CreateUserRequest.model_validate({"age": "30"})
# Without coercion: error. With coercion: works.
```

For HTTP form / query strings: coercion is convenient. For JSON: it can hide bugs. The right setting depends on where the data comes from.

---

## Strict mode

Disable coercion entirely:

### Per-model

```python
from pydantic import BaseModel, ConfigDict

class A(BaseModel):
    model_config = ConfigDict(strict=True)
    x: int

A.model_validate({"x": "30"})
# ValidationError: Input should be a valid integer
```

### Per-field

```python
from typing import Annotated
from pydantic import BaseModel, Field

class A(BaseModel):
    strict_int: Annotated[int, Field(strict=True)]
    lax_int: int    # coerces normally

A.model_validate({"strict_int": "30", "lax_int": "30"})
# ValidationError on strict_int; lax_int works
```

### Per-call

```python
A.model_validate({"x": "30"}, strict=True)    # one-off strict
```

Use whichever scope matches your need:
- Per-model when the whole model is for trusted-typed data (post-deserialization).
- Per-field when one specific field shouldn't be coerced (e.g., an ID that must be a string, never a number).
- Per-call when you have one boundary that should be strict but the model is reused elsewhere.

---

## JSON-mode vs Python-mode validation

This is the subtle distinction worth internalizing:

| | JSON mode | Python mode |
|--|-----------|-------------|
| Input | JSON bytes / string | Python dict |
| Triggered by | `model_validate_json()` | `model_validate()` |
| Coercion | More aggressive (input was always strings) | Less aggressive (Python types are explicit) |
| Strict mode applies | Some coercions still allowed (datetime parsing) | All coercions disabled |

For example:

```python
class A(BaseModel):
    when: datetime

# Python mode, strict
A.model_validate({"when": "2026-05-06T10:00:00Z"}, strict=True)
# ValidationError? Yes — strict mode rejects str → datetime in Python mode.

# JSON mode, strict
A.model_validate_json('{"when": "2026-05-06T10:00:00Z"}', strict=True)
# Works! JSON has no datetime type, so the string is the canonical representation.
```

The distinction: in JSON mode, "string for a datetime" is expected because JSON doesn't have datetime. In Python mode, you should be passing a real `datetime` object.

This is why `strict=True` is *not* the same as "no coercion ever" — it's "no surprising coercions for the input mode you're using."

For most production code: use `model_validate_json()` directly on your JSON bytes. It bypasses the `dict` round-trip *and* gives you the right validation semantics.

```python
@app.post("/query")
async def query(request: Request):
    body = await request.body()
    parsed = QueryRequest.model_validate_json(body)    # bytes straight to Rust
    ...
```

---

## When strict mode is the right default

| Context | Default mode | Why |
|---------|--------------|-----|
| HTTP request body (JSON) | Lax via `model_validate_json` | JSON-native types are correct; coercion for datetime etc. is fine |
| HTTP form / query string | Lax | All strings; coercion is necessary |
| Internal service-to-service messages | Strict | Both sides are typed; mismatch is a real bug |
| LLM tool call args | Lax | LLM may produce slightly off-shape JSON |
| Configuration files (YAML/JSON) | Lax | Same reason as JSON |
| Database rows (via ORM) | Strict | Types are known and stable |

The default is lax. Move to strict when:
- The input is from a typed source.
- You'd rather see errors than silently accept weird input.
- The performance gain matters (strict is slightly faster — less work).

---

## Specific gotchas

### `bool` from string is permissive

```python
class A(BaseModel):
    flag: bool

A.model_validate({"flag": "yes"})    # flag=True
A.model_validate({"flag": "y"})      # flag=True
A.model_validate({"flag": "n"})      # flag=False
A.model_validate({"flag": "anything else"})    # ValidationError
```

The accepted truthy strings: `"true"`, `"True"`, `"yes"`, `"on"`, `"1"`, `1`. Falsy: `"false"`, `"False"`, `"no"`, `"off"`, `"0"`, `0`.

**Use strict mode** if you don't want this — receiving `"yes"` for a JSON `bool` field is suspicious.

### `int` from float

```python
class A(BaseModel):
    x: int

A.model_validate({"x": 5.0})       # x=5    (lossless float → int)
A.model_validate({"x": 5.5})       # ValidationError    (lossy)
```

Pydantic accepts integer-valued floats. Strict mode rejects all floats.

### `str` from non-string

```python
class A(BaseModel):
    name: str

A.model_validate({"name": 123})    # name="123"    (lax: ints become strings)
```

If you're surprised by this, use strict mode. *Most* of the time you don't want a number to become a string silently — a numeric `name` field is suspicious.

### `Decimal` for financial values

```python
from decimal import Decimal

class Money(BaseModel):
    amount: Decimal

Money.model_validate({"amount": "10.50"})    # works
Money.model_validate({"amount": 10.50})      # works, but careful
# float → Decimal can introduce float-precision errors
```

For financial values, prefer **input as string** to avoid float-precision issues. Strict mode rejects float-to-Decimal:

```python
class Money(BaseModel):
    model_config = {"strict": True}
    amount: Decimal

Money.model_validate({"amount": 10.50})    # error — must be str or Decimal
Money.model_validate({"amount": "10.50"})  # works
```

### `datetime` parsing

Pydantic accepts many datetime input formats:

```python
from datetime import datetime

class A(BaseModel):
    when: datetime

A.model_validate({"when": "2026-05-06"})                       # midnight
A.model_validate({"when": "2026-05-06T10:00:00"})              # naive
A.model_validate({"when": "2026-05-06T10:00:00Z"})             # tz-aware
A.model_validate({"when": "2026-05-06T10:00:00+02:00"})        # tz-aware
A.model_validate({"when": 1715000000})                         # unix timestamp
A.model_validate({"when": 1715000000.5})                       # unix timestamp w/ ms
```

If you want to forbid any specific form:

```python
from pydantic import AwareDatetime    # require tz info
from pydantic import NaiveDatetime    # forbid tz info
from pydantic import PastDatetime, FutureDatetime
```

`AwareDatetime` is what you want for almost any modern app. Naive datetimes are a footgun.

---

## Strict per-field, lax-per-model: the common pattern

A pragmatic compromise:

```python
class A(BaseModel):
    # Lax for things that are forgivable
    age: int                  # OK to coerce "30" → 30
    name: str                 # OK to coerce 123 → "123"... actually no, never that

    # Strict for things where coercion would hide bugs
    user_id: Annotated[str, Field(strict=True)]    # must be string, not int
    is_admin: Annotated[bool, Field(strict=True)]  # must be real bool, not "yes"
```

Mark the *important* fields strict; leave the rest lax for forgiveness on user input.

---

## Validation aliases vs serialization aliases

A subtle point that intersects with strict/lax: you can have *different* names for input and output:

```python
class User(BaseModel):
    user_id: Annotated[
        int,
        Field(
            validation_alias="userId",          # input
            serialization_alias="id",           # output
        ),
    ]

User.model_validate({"userId": 1}).model_dump(by_alias=True)
# {'id': 1}
```

Useful when input and output APIs differ in conventions.

---

## When validation surprises bite

The most common way Pydantic coercion bites in practice:

### "It worked locally, not in prod"

```python
# Test:
A.model_validate({"x": 5})        # int — works
# Prod:
A.model_validate({"x": "5"})      # str — also works (coerced)
# Then someone changes:
class A(BaseModel):
    x: int | str                  # hmm, which is it now?
```

The union resolution rules now apply. With `strict=False`, integer-y strings prefer `int`. With `strict=True`, they stay as `str`. Test both.

### "The bool didn't behave like I expected"

```python
class FeatureFlag(BaseModel):
    enabled: bool

FeatureFlag.model_validate({"enabled": "TRUE"})    # True
FeatureFlag.model_validate({"enabled": "TruE"})    # True
FeatureFlag.model_validate({"enabled": ""})        # ValidationError
FeatureFlag.model_validate({"enabled": "perhaps"}) # ValidationError
```

The truthy-string list is fixed. Don't expect "any non-empty string is True" behavior.

### "Numeric strings became numbers and broke my comparison"

```python
class A(BaseModel):
    code: str | int

a = A.model_validate({"code": "12345"})
print(a.code == "12345")    # False! a.code is 12345 (int) due to smart union
```

Either reorder the union (`int | str`), use a discriminator, or set `strict=True` on the field.

---

## A practical pattern for HTTP APIs

For a typical FastAPI / Flask service, this is the pragmatic setup:

```python
from typing import Annotated
from pydantic import BaseModel, ConfigDict, Field, AwareDatetime

class CreateAppointmentRequest(BaseModel):
    """Boundary type — accept lax coercion (input may be form/JSON)."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    patient_id: str                            # ok if int comes in
    doctor_id: str
    start_time: AwareDatetime                  # require tz-aware
    duration_minutes: int                      # ok if "30" comes in
    is_first_visit: Annotated[bool, Field(strict=True)]    # don't accept "yes"
    notes: str = ""
```

The mix:
- Lax for things that are commonly mis-typed at the wire (`int` from string is harmless).
- Strict for things where wrong-type would hide a real bug (`bool` should be `bool`).
- `AwareDatetime` for any datetime — naive datetime is almost always a bug.
- `extra="forbid"` to catch typos.

---

## Performance angle

Strict mode is *slightly* faster than lax — Pydantic skips the coercion attempts. For most apps the difference is negligible. For benchmarking-sensitive paths (say, processing 100k records), strict can be measurably faster.

But the bigger win is from `model_validate_json(bytes)` instead of `json.loads()` then `model_validate(dict)`. The former goes straight from bytes to Rust; the latter has a Python `dict` round-trip. For high-throughput JSON ingest, prefer the bytes path.

---

## Strict vs validation modes — which when

Quick reference:

| Use case | Recommendation |
|----------|----------------|
| Validating an HTTP JSON body | `model_validate_json(bytes)`, lax (default) |
| Validating Python `dict` from a config loader | `model_validate(dict)`, lax for forgiveness |
| Validating from another typed Python service | `model_validate(dict, strict=True)` |
| Parsing LLM structured output | `model_validate_json(bytes)`, lax |
| Validating a single boolean field strictly | Per-field `Field(strict=True)` |
| Validating a `Decimal` from a financial input | Per-field `Field(strict=True)` to reject float |
| Reading from a database row via ORM | `from_attributes=True`, strict |

---

## Interview-ready checklist

- [ ] You can explain why Pydantic coerces by default.
- [ ] You can name 3 coercions Pydantic does (and 1 it doesn't).
- [ ] You know the difference between strict mode and Python-mode/JSON-mode.
- [ ] You can apply strict mode per-model, per-field, and per-call.
- [ ] You reach for `AwareDatetime` to avoid naive datetime bugs.
- [ ] You understand the `bool` accepts truthy strings — and use strict to forbid it when needed.
- [ ] You know `model_validate_json(bytes)` is the fastest path for JSON ingest.
- [ ] You can explain why `Decimal` from `float` is risky.

---

**Next up:** [`06-json-schema-and-openapi.md`](06-json-schema-and-openapi.md) — generating schemas and integrating with OpenAPI / FastAPI.
