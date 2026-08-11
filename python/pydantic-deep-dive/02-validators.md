# 02 — Validators

**The 60-second version:** When type + `Field()` constraints aren't enough, you write validators. Pydantic v2 has two decorators (`@field_validator` for one field, `@model_validator` for the whole model) and four modes (`before`, `after`, `wrap`, `plain`). The default mode is `after` — Pydantic validates the field first, then your code runs on the validated value. Use `before` for parsing weird input shapes, `after` for business rules, `wrap` rarely, `plain` rarely.

---

## When you need a custom validator

Anything beyond:
- Type matching
- Numeric / string / collection size constraints (`gt`, `min_length`, etc.)
- Regex patterns
- Built-in Pydantic types (`EmailStr`, `HttpUrl`, etc.)

Real triggers:
- "Must be a valid French phone number" (regex isn't enough — country variants).
- "End time must be after start time" (cross-field).
- "Trim whitespace and normalize case" (input cleanup before validation).
- "Reject if the date is in the past."
- "Auto-convert legacy formats — strings like 'YYYY-MM-DD HH:MM' to datetime."

Your code lives in a `@field_validator` or `@model_validator` decorated method.

---

## `field_validator` — validate one field

```python
from pydantic import BaseModel, field_validator

class User(BaseModel):
    name: str
    email: str

    @field_validator("email")
    @classmethod
    def email_must_have_at_sign(cls, v: str) -> str:
        if "@" not in v:
            raise ValueError("email must contain @")
        return v
```

Things to notice:

1. **`@classmethod` decorator is required.** Pydantic asks you to explicitly mark it; the decorator order matters (`@field_validator` outermost, `@classmethod` next).
2. **Return the value.** Whatever you return is what the field gets set to. If you don't return, you've just set the field to `None`.
3. **Raise `ValueError`** (or `AssertionError` or `TypeError`) on failure — Pydantic catches these and packages them as `ValidationError`.
4. **The first argument is `cls`**, not `self` — these run during construction, before `self` is fully formed.

You can mutate the value in the validator (this is the "after" mode pattern):

```python
@field_validator("email")
@classmethod
def normalize_email(cls, v: str) -> str:
    return v.strip().lower()
```

---

## Validating multiple fields with one decorator

```python
class Account(BaseModel):
    primary_email: str
    backup_email: str

    @field_validator("primary_email", "backup_email")
    @classmethod
    def must_have_at(cls, v: str) -> str:
        if "@" not in v:
            raise ValueError("must contain @")
        return v
```

Or use `"*"` for "every field":

```python
@field_validator("*")
@classmethod
def no_swearing(cls, v):
    # check all fields for forbidden words
    if isinstance(v, str) and any(bad in v.lower() for bad in BANNED):
        raise ValueError("contains banned word")
    return v
```

(Use sparingly — usually you want field-specific rules, not blanket ones.)

---

## The four validation modes

```python
@field_validator("name", mode="before")    # raw input, before type coercion
@field_validator("name", mode="after")     # default — value already typed
@field_validator("name", mode="wrap")      # wraps the inner validator
@field_validator("name", mode="plain")     # replaces all validation (no type check)
```

### Mode `after` (default)

Pydantic validates and coerces the field first; your validator gets the already-typed value.

```python
class Patient(BaseModel):
    age: int

    @field_validator("age")             # mode="after" implicitly
    @classmethod
    def age_must_be_realistic(cls, v: int) -> int:
        if v < 0 or v > 150:
            raise ValueError("unrealistic age")
        return v
```

When `age` reaches the validator, it's already an `int`. Use `after` for **business rules** that operate on validated typed values.

### Mode `before`

Your validator gets the *raw* input value, before type coercion. Use this for:
- Parsing weird input formats (string → list, JSON-encoded string → dict, etc.).
- Pre-processing untrusted input before standard validation.

```python
from typing import Annotated
from pydantic import BaseModel, field_validator

class CommaSeparated(BaseModel):
    tags: list[str]

    @field_validator("tags", mode="before")
    @classmethod
    def split_if_string(cls, v):
        if isinstance(v, str):
            return [t.strip() for t in v.split(",")]
        return v

CommaSeparated.model_validate({"tags": "alpha, beta, gamma"})
# tags=['alpha', 'beta', 'gamma']
```

The `before` validator transformed `"alpha, beta, gamma"` into a list, then standard validation confirmed it's a `list[str]`.

### Mode `wrap`

The most powerful and rarely-needed. Your validator gets a `handler` callable that runs the inner validation. You can do work before, after, or instead of it:

```python
from pydantic import BaseModel, field_validator
from pydantic_core.core_schema import ValidatorFunctionWrapHandler

class Cached(BaseModel):
    value: int

    @field_validator("value", mode="wrap")
    @classmethod
    def with_logging(cls, v, handler: ValidatorFunctionWrapHandler):
        try:
            result = handler(v)
            log.info(f"validated {v} -> {result}")
            return result
        except ValueError as e:
            log.warning(f"validation failed: {e}")
            raise
```

Use cases: caching, conditional validation, custom error transformation. Most teams never need `wrap`.

### Mode `plain`

Replaces all validation. Pydantic doesn't run any type check; your function is the validator.

```python
class Custom(BaseModel):
    payload: object

    @field_validator("payload", mode="plain")
    @classmethod
    def custom_parse(cls, v):
        # entirely custom; no type check
        return parse_custom_format(v)
```

Use when: you have a fully custom format that's awkward to express through Pydantic's type system. Avoid otherwise.

---

## `model_validator` — validate the whole model

For rules that span multiple fields:

```python
from datetime import datetime
from pydantic import BaseModel, model_validator
from typing import Self

class TimeRange(BaseModel):
    start: datetime
    end: datetime

    @model_validator(mode="after")
    def end_after_start(self) -> Self:
        if self.end <= self.start:
            raise ValueError("end must be after start")
        return self
```

Notice the differences from `field_validator`:
- It's `self`, not `cls` (in `mode="after"`).
- Return type is `Self` (the model itself).
- Can access all fields via `self`.

This is the right way to express "if A is set, B is required" or "X and Y must be consistent" or "the sum of these can't exceed Z."

### `model_validator` modes

```python
@model_validator(mode="before")    # gets the raw dict input, returns a dict (or your data)
@model_validator(mode="after")     # gets the constructed instance, returns it
@model_validator(mode="wrap")      # wraps inner validation
```

`mode="before"` is `cls`-based (no instance yet) and gets the raw input dict:

```python
class LegacyShape(BaseModel):
    name: str
    age: int

    @model_validator(mode="before")
    @classmethod
    def upgrade_legacy_shape(cls, data):
        # Old format had a single "info" string
        if isinstance(data, str):
            parts = data.split(",")
            return {"name": parts[0], "age": int(parts[1])}
        return data

LegacyShape.model_validate("Alice,30")
# LegacyShape(name='Alice', age=30)
```

This pattern is great for accepting legacy input formats while presenting a clean model interface.

`mode="after"` is `self`-based (instance exists) and is what you use 90% of the time.

---

## Common validator patterns

### Normalize on input

```python
class User(BaseModel):
    email: str

    @field_validator("email", mode="after")
    @classmethod
    def normalize(cls, v: str) -> str:
        return v.strip().lower()
```

### Cross-field consistency

```python
class Booking(BaseModel):
    start: datetime
    end: datetime
    duration_minutes: int

    @model_validator(mode="after")
    def consistent(self) -> Self:
        actual_minutes = (self.end - self.start).total_seconds() / 60
        if abs(actual_minutes - self.duration_minutes) > 0.1:
            raise ValueError(
                f"duration_minutes ({self.duration_minutes}) doesn't match "
                f"end - start ({actual_minutes})"
            )
        return self
```

### Conditional requirement (one of multiple)

```python
class ContactInfo(BaseModel):
    email: str | None = None
    phone: str | None = None

    @model_validator(mode="after")
    def at_least_one(self) -> Self:
        if self.email is None and self.phone is None:
            raise ValueError("at least one of email or phone is required")
        return self
```

### Validate only when another field has a value

```python
class Subscription(BaseModel):
    plan: Literal["free", "pro", "enterprise"]
    seats: int = 1

    @model_validator(mode="after")
    def seats_consistent_with_plan(self) -> Self:
        if self.plan == "free" and self.seats > 1:
            raise ValueError("free plan supports only 1 seat")
        if self.plan == "enterprise" and self.seats < 5:
            raise ValueError("enterprise plan requires at least 5 seats")
        return self
```

### Auto-set one field from another

```python
class FullName(BaseModel):
    first: str
    last: str
    full: str = ""    # will be computed

    @model_validator(mode="after")
    def compute_full(self) -> Self:
        self.full = f"{self.first} {self.last}"
        return self
```

(This works, but `computed_field` is cleaner — see [`04-serialization.md`](04-serialization.md).)

---

## `Annotated` validators (the modern approach)

Pydantic v2 has reusable validator helpers you compose with `Annotated`:

```python
from typing import Annotated
from pydantic import BaseModel, AfterValidator, BeforeValidator

def must_be_positive(v: int) -> int:
    if v <= 0:
        raise ValueError("must be positive")
    return v

def strip_lower(v: str) -> str:
    return v.strip().lower()

PositiveInt = Annotated[int, AfterValidator(must_be_positive)]
NormalizedEmail = Annotated[str, BeforeValidator(strip_lower)]

class User(BaseModel):
    age: PositiveInt
    email: NormalizedEmail
```

This style:
- **Reusable**: `PositiveInt` works in any model.
- **Composable**: stack multiple `Annotated[X, A, B, C]`.
- **Locality**: the validation logic lives next to the type definition, not embedded in classes.

Reach for this when:
- The same validation rule applies in multiple models.
- You want a *named type* like "PostalCode" that carries its rules.
- You're building a small library of domain types.

`AfterValidator` and `BeforeValidator` are the equivalents of `field_validator(mode="after")` and `field_validator(mode="before")` but as objects you can attach to a type.

There's also `WrapValidator` for the wrap mode and `PlainValidator` for plain mode.

---

## Validation context

Sometimes you need extra information during validation that isn't part of the model — a current user, a feature flag, a database connection. The `context` parameter on `model_validate()` gets passed through:

```python
from pydantic import BaseModel, model_validator
from typing import Self, Any

class Booking(BaseModel):
    doctor_id: str

    @model_validator(mode="after")
    def doctor_is_active(self, info) -> Self:
        # info.context contains whatever was passed to model_validate
        ctx = info.context or {}
        active_ids = ctx.get("active_doctor_ids", set())
        if active_ids and self.doctor_id not in active_ids:
            raise ValueError(f"doctor {self.doctor_id} not active")
        return self

# Use:
active = {"D-100", "D-200", "D-300"}
Booking.model_validate(
    {"doctor_id": "D-100"},
    context={"active_doctor_ids": active},
)
```

You'll need to switch the validator signature slightly:

```python
@model_validator(mode="after")
def doctor_is_active(self, info: ValidationInfo) -> Self:
    ...
```

For `field_validator`, the same:

```python
@field_validator("doctor_id")
@classmethod
def is_active(cls, v: str, info: ValidationInfo) -> str:
    ctx = info.context or {}
    if v not in ctx.get("active_doctor_ids", set()):
        raise ValueError(...)
    return v
```

Use sparingly — context creates implicit dependencies. Most validations should be self-contained on the model's fields.

---

## Error handling and ValidationError

When validation fails, you get a `ValidationError` with structured detail:

```python
from pydantic import ValidationError

try:
    User.model_validate({"id": "not-a-number", "name": ""})
except ValidationError as e:
    print(e.errors())
    # [
    #   {'type': 'int_parsing', 'loc': ('id',), 'msg': '...', 'input': 'not-a-number', 'url': '...'},
    #   {'type': 'string_too_short', 'loc': ('name',), 'msg': '...', 'input': '', 'ctx': {...}, 'url': '...'},
    # ]
    print(e.json())  # JSON-serializable list of errors
```

Critical things to know:

1. **All errors are reported, not just the first.** Pydantic accumulates errors and raises one `ValidationError` at the end.
2. **`loc` is a tuple of locations** — for nested models it might be `('user', 'address', 'zip')`.
3. **`type` is a stable identifier** — useful for matching specific error kinds programmatically.
4. **`ctx` carries context** — like `{'limit_value': 1}` for a min_length error.
5. **`url`** is a link to the docs explaining the error type. Helpful for users.

In a FastAPI app, this becomes a 422 response automatically. In your own code, you decide how to surface them — typically by `e.json()` straight to the client, or `e.errors()` if you need to translate / filter.

### Custom error messages

You can raise `ValueError` with your own message:

```python
@field_validator("phone")
@classmethod
def french_phone(cls, v: str) -> str:
    if not v.startswith("+33") and not v.startswith("0"):
        raise ValueError("phone must be a French number (starting with +33 or 0)")
    return v
```

For more structured errors (programmatically matchable types), use `pydantic_core.PydanticCustomError`:

```python
from pydantic_core import PydanticCustomError

@field_validator("phone")
@classmethod
def french_phone(cls, v: str) -> str:
    if not v.startswith(("+33", "0")):
        raise PydanticCustomError(
            "french_phone_format",
            "phone must be a French number, got {value}",
            {"value": v},
        )
    return v
```

The `type` in the resulting error becomes `"french_phone_format"`, which you can match in error-handling code.

---

## Order of operations

When you call `model_validate(data)`, Pydantic does:

1. **Pre-validation** — `model_validator(mode="before")`, gets raw input, returns a dict.
2. **Field-level "before" validators** — `field_validator(..., mode="before")` per field.
3. **Type coercion + Field constraints** — built-in checks (`min_length`, `gt`, etc.).
4. **Field-level "after" validators** — `field_validator(..., mode="after")`.
5. **Post-validation** — `model_validator(mode="after")`, gets the constructed instance.

If any step raises, validation halts at *that* step (other fields' validators may still run; errors accumulate). The order matters: a `before` validator runs *before* type coercion, so it gets the raw input; an `after` validator runs *after*.

If you need the raw input, use `before`. If you need the typed value, use `after`.

---

## Common mistakes

### Forgetting `@classmethod`

```python
@field_validator("email")
def normalize(cls, v: str) -> str:    # forgot @classmethod!
    return v.lower()
```

In v2 this raises a `TypeError` at class definition time. (In v1 it was implicit; v2 made it explicit.)

### Not returning a value

```python
@field_validator("email")
@classmethod
def normalize(cls, v: str) -> str:
    v.strip().lower()    # didn't return!
# email becomes None
```

Easy mistake; the linter often misses it because the body is "valid" Python. Always return.

### Mutating in `mode="before"`

In `mode="before"`, the value isn't typed yet — mutating with type-specific operations may fail:

```python
@field_validator("count", mode="before")
@classmethod
def double(cls, v):
    return v * 2    # if v is "5", returns "55" (string concat), not 10
```

Decide what kind of input you expect; cast or check.

### Cross-field rules in `field_validator`

```python
@field_validator("end")
@classmethod
def must_be_after_start(cls, v, info):
    start = info.data.get("start")    # only works for fields validated *before* this one
    if start and v <= start:
        raise ValueError("end <= start")
    return v
```

This *works* but is fragile — depends on field declaration order. Prefer `model_validator(mode="after")`:

```python
@model_validator(mode="after")
def end_after_start(self) -> Self:
    if self.end <= self.start:
        raise ValueError("end must be after start")
    return self
```

`model_validator(mode="after")` runs *after* all fields are populated. Always cleaner for cross-field rules.

### Doing I/O in a validator

```python
@field_validator("user_id")
@classmethod
def user_exists(cls, v):
    if not db.user_exists(v):     # DB call inside a validator!
        raise ValueError("user not found")
    return v
```

Don't. Validators should be pure functions of their inputs (and maybe context). Adding I/O makes them slow, untestable, and surprising. Validate the *shape* in Pydantic; validate *existence* in your business logic.

---

## A worked example tying it together

```python
from datetime import datetime, timedelta, UTC
from typing import Annotated, Self
from pydantic import (
    BaseModel, ConfigDict, Field, EmailStr,
    field_validator, model_validator, AfterValidator,
)

# Reusable validator
def trim_and_check_nonempty(v: str) -> str:
    v = v.strip()
    if not v:
        raise ValueError("must be non-empty after trimming")
    return v

NonEmptyStr = Annotated[str, AfterValidator(trim_and_check_nonempty)]

class CreateAppointmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    patient_email: EmailStr
    doctor_id: NonEmptyStr
    reason: NonEmptyStr
    start_time: datetime
    end_time: datetime

    @field_validator("start_time")
    @classmethod
    def must_be_future(cls, v: datetime) -> datetime:
        if v <= datetime.now(UTC):
            raise ValueError("start_time must be in the future")
        return v

    @field_validator("doctor_id")
    @classmethod
    def doctor_id_format(cls, v: str) -> str:
        if not v.startswith("D-"):
            raise ValueError("doctor_id must start with 'D-'")
        return v

    @model_validator(mode="after")
    def reasonable_duration(self) -> Self:
        duration = self.end_time - self.start_time
        if duration <= timedelta(0):
            raise ValueError("end_time must be after start_time")
        if duration > timedelta(hours=4):
            raise ValueError("appointment cannot be longer than 4 hours")
        if duration < timedelta(minutes=10):
            raise ValueError("appointment cannot be shorter than 10 minutes")
        return self
```

What this demonstrates:
- A reusable `AfterValidator` for "trim and check non-empty."
- Single-field validation for "must start with D-".
- Single-field validation that calls into the runtime (current time).
- Cross-field validation for duration consistency.
- Multiple errors accumulate on bad input.

This pattern — built-in types and constraints first, custom validators only for what's truly needed — is what idiomatic v2 looks like.

---

## Interview-ready checklist

- [ ] You know `@field_validator` requires `@classmethod` decorator below it.
- [ ] You know to *return* the value from a validator, not mutate-and-forget.
- [ ] You can choose between `before` and `after` mode by what you need (raw input vs typed).
- [ ] You use `model_validator(mode="after")` for cross-field rules, not `field_validator` with `info.data`.
- [ ] You know `Annotated[T, AfterValidator(...)]` is the modern, reusable way.
- [ ] You don't do I/O inside validators.
- [ ] You can read a `ValidationError`'s `errors()` list and surface it appropriately.

---

**Next up:** [`03-types-deep.md`](03-types-deep.md) — optional, union, discriminated union, generic, and custom types.
