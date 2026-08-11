# 01 — Models and Fields

**The 60-second version:** A Pydantic model is a `BaseModel` subclass with type-annotated attributes. Each attribute becomes a field with parsing + validation. The `Field()` function adds constraints, defaults, descriptions, aliases. In modern Pydantic v2, prefer `Annotated[T, Field(...)]` over `T = Field(...)` — it composes better with type checkers.

---

## Defining a model

```python
from pydantic import BaseModel

class User(BaseModel):
    id: int
    name: str
    email: str
    is_active: bool = True
```

What you get for free:
- An `__init__` that accepts those fields as kwargs.
- Validation: `User(id="not an int", name="x", email="x")` raises `ValidationError`.
- A `model_validate(dict_or_instance)` classmethod for parsing arbitrary input.
- A `model_dump()` method to convert back to a dict.
- A `model_dump_json()` to serialize to JSON.
- A `model_json_schema()` for JSON Schema generation.
- `__eq__` and `__repr__` are defined for you.

Construction:

```python
# All three of these work:
u1 = User(id=1, name="Alice", email="a@b.com")              # direct kwargs
u2 = User.model_validate({"id": 1, "name": "Alice", "email": "a@b.com"})
u3 = User.model_validate_json('{"id": 1, "name": "Alice", "email": "a@b.com"}')
```

`User(...)` and `User.model_validate({...})` do the same thing for plain dicts. The classmethod form is preferred for "I don't know what shape I have, make it a User":

```python
def from_request_body(body: dict) -> User:
    return User.model_validate(body)   # raises ValidationError on bad shape
```

---

## Field types: what's supported out of the box

Most of what you'd type-annotate works:

```python
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from enum import Enum
from pathlib import Path
from uuid import UUID
from typing import Literal

class Many(BaseModel):
    a_str: str
    a_int: int
    a_float: float
    a_bool: bool
    a_bytes: bytes
    a_list: list[int]
    a_dict: dict[str, int]
    a_set: set[str]
    a_tuple: tuple[int, str]
    a_none: None              # rare — usually `int | None`
    a_date: date
    a_datetime: datetime
    a_time: time
    a_timedelta: timedelta
    a_decimal: Decimal
    a_uuid: UUID
    a_path: Path
    a_literal: Literal["red", "green", "blue"]
```

Plus useful Pydantic-specific types:

```python
from pydantic import EmailStr, AnyUrl, HttpUrl, IPvAnyAddress, SecretStr, Json

class Account(BaseModel):
    email: EmailStr            # validates email format (requires `email-validator` extra)
    homepage: HttpUrl          # validates http(s)://...
    ip: IPvAnyAddress          # IPv4 or IPv6
    api_key: SecretStr         # str-like, but repr is "**********"
    config_json: Json[dict]    # parses a JSON-encoded *string* into a dict
```

**Install the email extras** if you use `EmailStr`:
```bash
pip install 'pydantic[email]'
```

---

## Defaults

```python
class Booking(BaseModel):
    id: int
    notes: str = ""                        # plain default
    tags: list[str] = []                   # WARNING — see below
    created_at: datetime = datetime.now()  # WARNING — see below
```

### The mutable-default problem (different from the regular Python footgun)

Pydantic v2 does the right thing for mutable defaults — it deep-copies them per instance. So `tags: list[str] = []` does not share state across instances. **However**, this only works for *literal* mutable defaults. For computed or non-deepcopy-able defaults, use `Field(default_factory=...)`:

```python
from pydantic import BaseModel, Field
from datetime import datetime, UTC
import uuid

class Booking(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    tags: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
```

Without `default_factory`, every model instance would share the same `created_at` (the moment the class was defined), which is almost certainly wrong.

**Rule of thumb**: if the default involves "compute now" or "fresh instance", use `default_factory`. If it's a constant primitive like `0` or `""`, plain default is fine.

---

## The `Field()` function

`Field()` is how you add metadata to a field — defaults, constraints, descriptions, aliases. Two equivalent forms:

```python
from typing import Annotated
from pydantic import BaseModel, Field

# Old form (still works)
class A(BaseModel):
    name: str = Field(min_length=1, max_length=100, description="User's display name")

# Modern preferred form
class A(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=100, description="User's display name")]
```

**Why `Annotated` is preferred:**
- It composes — you can stack multiple metadata pieces (`Annotated[str, Field(...), AfterValidator(...)]`).
- It plays better with type checkers — they see `str` as the type and ignore the rest.
- It separates "type" from "metadata" cleanly.

For simple cases the difference is cosmetic. For complex cases, `Annotated` is significantly cleaner. Use `Annotated` by default.

### Common `Field()` arguments

```python
class Patient(BaseModel):
    # String constraints
    name: Annotated[str, Field(min_length=1, max_length=200)]
    bio: Annotated[str, Field(max_length=10_000, default="")]

    # Numeric constraints
    age: Annotated[int, Field(ge=0, le=150)]            # 0 <= age <= 150
    weight_kg: Annotated[float, Field(gt=0)]
    appointments_count: Annotated[int, Field(ge=0)]

    # Pattern (regex)
    phone: Annotated[str, Field(pattern=r"^\+?\d{10,15}$")]

    # Default
    is_active: bool = True

    # Default factory (computed per instance)
    id: Annotated[str, Field(default_factory=lambda: str(uuid.uuid4()))]

    # Description (shows up in JSON Schema)
    notes: Annotated[str, Field(default="", description="Internal admin notes")]

    # Alias (different name in input/output)
    user_id: Annotated[int, Field(alias="userId")]
```

The constraint kwargs cover most common needs:
- **Numeric**: `gt`, `ge`, `lt`, `le`, `multiple_of`
- **String**: `min_length`, `max_length`, `pattern`
- **List/set/tuple**: `min_length`, `max_length`
- **Decimal**: `max_digits`, `decimal_places`

For anything not covered by these, write a `field_validator` (see [`02-validators.md`](02-validators.md)).

---

## Required vs optional

```python
from typing import Annotated
from pydantic import BaseModel, Field

class A(BaseModel):
    required_field: str                                  # required, no default
    optional_with_default: str = "hello"                 # optional, default value
    optional_can_be_none: str | None = None              # optional, default None
    required_but_nullable: str | None                    # required (must explicitly provide None)
```

The most-confused pair: `str | None = None` (optional, defaults to None) vs `str | None` (required, but can be None).

```python
A(required_field="x")
# A(required_field='x', optional_with_default='hello', optional_can_be_none=None, ...)
# Wait — required_but_nullable is missing!
# ValidationError: Field required
```

If you want "the caller may omit this; default is None", you must write `= None`. If you write only `str | None`, the caller has to pass it explicitly (even as `None`). The type alone doesn't make a field optional in the *required-or-not* sense.

---

## Aliases — when input field names differ

External APIs often use different names than internal Python conventions. Aliases let you map between them:

```python
class User(BaseModel):
    user_id: Annotated[int, Field(alias="userId")]
    full_name: Annotated[str, Field(alias="fullName")]

# Input uses the aliases:
user = User.model_validate({"userId": 42, "fullName": "Alice"})
print(user.user_id)       # 42 (Python name)
print(user.full_name)     # "Alice"

# But you can also accept the Python name:
class User(BaseModel):
    model_config = {"populate_by_name": True}
    user_id: Annotated[int, Field(alias="userId")]

User.model_validate({"user_id": 42})    # works because of populate_by_name
```

By default, when an alias is set, only the *alias* name is accepted — not the Python attribute name. `populate_by_name=True` accepts both. Useful for migration scenarios.

### Validation alias vs serialization alias

```python
from pydantic import BaseModel, Field

class User(BaseModel):
    user_id: Annotated[int, Field(
        validation_alias="userId",      # name expected in input
        serialization_alias="userIdOut" # name produced in output
    )]
```

Useful when input and output conventions differ. Rare but real (e.g., a wrapping API that renames fields).

### Multiple aliases — `AliasChoices` and `AliasPath`

```python
from pydantic import BaseModel, Field, AliasChoices, AliasPath

class User(BaseModel):
    user_id: Annotated[int, Field(validation_alias=AliasChoices("userId", "user_id", "uid"))]

# Any of these work:
User.model_validate({"userId": 1})
User.model_validate({"user_id": 1})
User.model_validate({"uid": 1})
```

`AliasChoices` for "any of these names." `AliasPath` for "look at `data["user"]["id"]`":

```python
class User(BaseModel):
    name: Annotated[str, Field(validation_alias=AliasPath("user", "profile", "name"))]

User.model_validate({"user": {"profile": {"name": "Alice"}}})
# user.name == "Alice"
```

Useful for unwrapping nested input without writing a pre-validator.

---

## `model_config` — model-level configuration

Pydantic v1 used a nested `class Config:`. Pydantic v2 uses a `model_config` dict (or `ConfigDict` for typing):

```python
from pydantic import BaseModel, ConfigDict

class StrictUser(BaseModel):
    model_config = ConfigDict(
        strict=True,                      # no string-to-int coercion etc.
        extra="forbid",                   # reject unknown fields
        frozen=True,                      # instances are immutable
        populate_by_name=True,            # accept Python names AND aliases
        str_strip_whitespace=True,        # auto-strip strings
        from_attributes=True,             # parse from arbitrary objects (ORM-style)
        validate_assignment=True,         # re-validate on attribute set after init
        json_schema_extra={"example": {"id": 1, "name": "Alice"}},
    )
    id: int
    name: str
```

The most-used keys:

| Key | Effect |
|-----|--------|
| `strict` | Disable type coercion (`"30"` → `int` no longer works) |
| `extra` | `"ignore"` (default), `"allow"` (keep extras), `"forbid"` (reject extras) |
| `frozen` | Make the model immutable (good for value objects) |
| `populate_by_name` | Accept both Python attribute and alias names |
| `str_strip_whitespace` | Auto-strip leading/trailing whitespace from strings |
| `str_to_lower` / `str_to_upper` | Auto case-fold |
| `from_attributes` | Allow `model_validate(orm_user)` reading `.attribute` access |
| `validate_assignment` | Re-validate when you set attributes after construction |
| `arbitrary_types_allowed` | Allow non-Pydantic-native types as fields (escape hatch) |
| `json_schema_extra` | Extra fields/examples to inject into the generated JSON Schema |

`extra="forbid"` is worth highlighting — it catches typos in input. `{"naem": "Alice"}` (typo) silently becomes a default-name model with a default `id` if `extra="allow"` or `"ignore"`. With `extra="forbid"`, it's a clear validation error.

---

## A worked example: a request body with everything

```python
from datetime import date
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, EmailStr, Field

class CreateAppointmentRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        populate_by_name=True,
        json_schema_extra={
            "example": {
                "patientId": "P-12345",
                "doctorId": "D-678",
                "scheduledFor": "2026-06-15T09:00:00Z",
                "reason": "Annual checkup",
                "preferredLocale": "fr-FR",
            }
        },
    )

    patient_id: Annotated[
        str,
        Field(
            alias="patientId",
            min_length=1,
            max_length=50,
            pattern=r"^P-\d{5,}$",
            description="Patient identifier in the form P-12345",
        ),
    ]
    doctor_id: Annotated[
        str,
        Field(alias="doctorId", min_length=1, max_length=50, pattern=r"^D-\d{3,}$"),
    ]
    scheduled_for: Annotated[
        date,
        Field(alias="scheduledFor", description="Appointment start, ISO 8601"),
    ]
    reason: Annotated[
        str,
        Field(min_length=1, max_length=500, description="Patient's stated reason"),
    ]
    preferred_locale: Annotated[
        Literal["fr-FR", "de-DE", "en-GB"],
        Field(default="fr-FR", alias="preferredLocale"),
    ]
    contact_email: Annotated[EmailStr | None, Field(default=None, alias="contactEmail")]
```

This one model captures: aliases, constraints, regex patterns, literal types, optional fields with defaults, descriptions for documentation, and example data for the OpenAPI schema. It's a realistic boundary type — not toy, not over-engineered.

---

## Inheritance

Pydantic models support inheritance, with all the usual Python semantics:

```python
class Animal(BaseModel):
    name: str
    age: int

class Dog(Animal):
    breed: str
    is_good_boy: bool = True

d = Dog(name="Rex", age=5, breed="Shepherd")
# Dog(name='Rex', age=5, breed='Shepherd', is_good_boy=True)
```

Subclasses inherit fields and validators from parents. You can override fields:

```python
class StrictDog(Dog):
    age: Annotated[int, Field(ge=0, le=30)]   # narrowed
```

**Mixins for cross-cutting concerns** are common:

```python
class Timestamped(BaseModel):
    created_at: Annotated[datetime, Field(default_factory=lambda: datetime.now(UTC))]
    updated_at: datetime | None = None

class Identified(BaseModel):
    id: int

class User(Timestamped, Identified):
    name: str
```

`User` has `created_at`, `updated_at`, `id`, and `name`.

### When NOT to use inheritance

- For "this OR that" relationships — use `Union` types or discriminated unions, not inheritance. (See [`03-types-deep.md`](03-types-deep.md).)
- For "this is composed of that" — embed a model as a field, not inherit.
- For deep hierarchies — Pydantic's metaclass dance gets weird past 3 levels. Prefer composition.

---

## Working with model instances

```python
class User(BaseModel):
    id: int
    name: str
    email: str

u = User(id=1, name="Alice", email="a@b.com")

# Access fields
u.id          # 1
u.name        # "Alice"

# Mutate (by default; see model_config below)
u.name = "Bob"
print(u.name) # "Bob"

# Iteration
for field_name, value in u:
    print(field_name, value)
# id 1
# name Bob
# email a@b.com

# Convert to dict / JSON
u.model_dump()                  # {"id": 1, "name": "Bob", "email": "a@b.com"}
u.model_dump_json()             # '{"id":1,"name":"Bob","email":"a@b.com"}'

# Compare
u == User(id=1, name="Bob", email="a@b.com")    # True — field-by-field equality

# Copy with changes
u2 = u.model_copy(update={"name": "Charlie"})

# Inspect schema
User.model_json_schema()        # full JSON Schema dict
User.model_fields               # {field_name: FieldInfo} dict
```

**Frozen instances** for value-object semantics:

```python
class Coord(BaseModel):
    model_config = ConfigDict(frozen=True)
    lat: float
    lon: float

c = Coord(lat=48.8, lon=2.3)
c.lat = 0    # raises ValidationError: Instance is frozen
hash(c)      # works (frozen → hashable)
{c}          # works (frozen → set-able)
```

---

## When to NOT use a Pydantic model

Reminder: not everything should be a model. Use a `dataclass` or plain class when:

- The data never crosses a boundary (purely internal).
- You need maximum performance (Pydantic validation is fast but not free).
- You don't need JSON Schema, validation, or serialization.
- The class has significant *behavior* (methods doing work) — those tend to be unwieldy as `BaseModel` because of the dunder customization.

Use a Pydantic model when *any* of:
- The data comes from outside (HTTP, JSON, env, LLM, file).
- You're documenting an API or generating schemas.
- You need validation rules richer than the type system gives you.
- You want serialization control (aliases, exclude, etc.).

---

## Interview-ready checklist

- [ ] You can define a `BaseModel` with mixed required and optional fields.
- [ ] You know `Annotated[T, Field(...)]` is preferred over `T = Field(...)`.
- [ ] You know to use `default_factory` for any default that involves "compute now."
- [ ] You can configure `extra="forbid"`, `frozen`, `strict`, and `populate_by_name`.
- [ ] You can declare aliases for input/output mapping.
- [ ] You know the difference between `str | None = None` (optional) and `str | None` (nullable but required).
- [ ] You can articulate when to use Pydantic vs `dataclass` vs `attrs`.

---

**Next up:** [`02-validators.md`](02-validators.md) — `field_validator`, `model_validator`, and the four validation modes.
