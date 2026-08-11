# 03 — Types Deep Dive

**The 60-second version:** Pydantic supports the full Python typing system: `Optional`, `Union`, generic models, discriminated unions, custom types via `Annotated`. Knowing how to model "this OR that" cleanly — especially with discriminated unions — is what separates idiomatic Pydantic from the basic version. Generic models (`Page[Item]`, `Result[T]`) unlock reusable wrappers.

---

## `Optional` and nullable

Three patterns that look similar but mean different things:

```python
from pydantic import BaseModel

class A(BaseModel):
    x: int                    # required, must be int
    y: int | None             # required, can be int or None (must explicitly pass)
    z: int | None = None      # optional, defaults to None
    w: int = 0                # optional, defaults to 0
```

The most common confusion: `int | None` (without default) is **required, but can be None**. The caller must explicitly pass `None` — they can't omit. This is the "nullable but mandatory" pattern, useful when you want callers to *think about* whether a value exists.

`Optional[X]` is an alias for `X | None` — same thing. Modern code uses `X | None`.

---

## `Union` — "one of these types"

```python
from pydantic import BaseModel

class Event(BaseModel):
    payload: int | str | list[int]
```

When parsing, Pydantic tries the variants in order. **The first one that successfully validates wins.** This bites:

```python
class A(BaseModel):
    value: int | str

A(value="123")
# ValidationError? No — value=123 (int)!
# Because Pydantic tries int first; "123" coerces to 123.
```

In *non-strict mode*, Pydantic happily coerces `"123"` to `int` because `int` came first in the union. To prevent this:

### Option 1: strict mode (no coercion)

```python
class A(BaseModel):
    model_config = {"strict": True}
    value: int | str

A(value="123")    # value="123" (str) — no coercion in strict mode
```

### Option 2: `Field(strict=True)` per field

```python
class A(BaseModel):
    value: Annotated[int | str, Field(strict=True)]
```

### Option 3: `Union` with `mode="left_to_right"` vs `"smart"`

Pydantic v2's default union mode is `"smart"` — it tries variants and picks the best match by some heuristics, not strictly left-to-right. This is usually what you want, but it means union behavior is less predictable than v1.

```python
class A(BaseModel):
    model_config = {"defer_build": False}
    value: Annotated[int | str, Field(union_mode="left_to_right")]
```

Most of the time, **don't use plain unions of similar types**. Use discriminated unions.

---

## Discriminated unions — the gold-standard pattern

When the union variants are *types of things* (events, intents, messages, payloads), use a **discriminator field** to make the union explicit:

```python
from typing import Annotated, Literal
from pydantic import BaseModel, Field, Discriminator, Tag

class CallStartedEvent(BaseModel):
    event_type: Literal["call_started"] = "call_started"
    call_id: str
    started_at: datetime

class TranscriptReceivedEvent(BaseModel):
    event_type: Literal["transcript_received"] = "transcript_received"
    call_id: str
    text: str

class CallEndedEvent(BaseModel):
    event_type: Literal["call_ended"] = "call_ended"
    call_id: str
    duration_seconds: float

CallEvent = Annotated[
    CallStartedEvent | TranscriptReceivedEvent | CallEndedEvent,
    Field(discriminator="event_type"),
]

class EventBatch(BaseModel):
    events: list[CallEvent]

# Parsing — Pydantic uses event_type to pick the right model:
batch = EventBatch.model_validate({
    "events": [
        {"event_type": "call_started", "call_id": "C1", "started_at": "2026-05-01T10:00:00Z"},
        {"event_type": "transcript_received", "call_id": "C1", "text": "Hello"},
        {"event_type": "call_ended", "call_id": "C1", "duration_seconds": 30.0},
    ]
})
# batch.events is list of three different model types, each correctly parsed.
```

Why discriminated unions are better than plain unions:

1. **O(1) dispatch** — Pydantic looks at one field and picks the matching type, not "try all and see which works."
2. **Better errors** — wrong shape says "wrong shape for `call_started` event"; not "didn't match any of these 3."
3. **Smaller JSON Schema** — schema becomes a `oneOf` with discriminator, properly documented.
4. **Pattern-matchable downstream** — `match` statements on the result work cleanly.

### Pattern-matching the result

```python
def handle(event: CallEvent) -> None:
    match event:
        case CallStartedEvent(call_id=cid, started_at=t):
            log_call_start(cid, t)
        case TranscriptReceivedEvent(call_id=cid, text=t):
            persist_transcript(cid, t)
        case CallEndedEvent(call_id=cid, duration_seconds=d):
            log_call_end(cid, d)
```

The combination of **discriminated union for parsing** and **`match` for dispatch** is the most idiomatic 2026 Python pattern for "here are the kinds of things X can be."

### When the discriminator field has a different shape

If you can't change the input format (legacy API, third-party schema), use a discriminator function:

```python
from pydantic import Discriminator, Tag
from typing import Any

def event_discriminator(v: Any) -> str:
    if isinstance(v, dict):
        # Sometimes the field is named "type", sometimes "kind"
        return v.get("type") or v.get("kind")
    return getattr(v, "event_type", None)

CallEvent = Annotated[
    Annotated[CallStartedEvent, Tag("call_started")]
    | Annotated[TranscriptReceivedEvent, Tag("transcript_received")]
    | Annotated[CallEndedEvent, Tag("call_ended")],
    Discriminator(event_discriminator),
]
```

The `Tag(...)` annotation tells Pydantic which discriminator value picks which variant when the field name varies.

---

## Nested models

Models can contain other models. Most real schemas do.

```python
class Address(BaseModel):
    street: str
    city: str
    zip_code: str

class Patient(BaseModel):
    id: str
    name: str
    address: Address
    backup_addresses: list[Address] = []
```

Parsing works recursively — nested dicts become nested models:

```python
Patient.model_validate({
    "id": "P-1",
    "name": "Alice",
    "address": {"street": "1 Rue X", "city": "Paris", "zip_code": "75001"},
    "backup_addresses": [
        {"street": "2 Rue Y", "city": "Lyon", "zip_code": "69001"},
    ],
})
```

Validation errors locate themselves precisely:

```python
# loc=('address', 'zip_code') for an error in the nested address's zip_code
```

### Self-referential models

For tree-shaped data:

```python
from typing import Self

class Comment(BaseModel):
    id: str
    text: str
    replies: list["Comment"] = []     # forward reference
```

`Comment.model_rebuild()` is occasionally needed if Pydantic complains about the forward reference. Usually it just works.

For very deep recursion, consider whether the data really should be tree-shaped — flat tables with parent IDs are often easier to validate and manipulate.

---

## Generic models

Reusable wrappers like "page of X" or "result of T":

```python
from typing import Generic, TypeVar
from pydantic import BaseModel

T = TypeVar("T")

class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    per_page: int

# Use:
class Doctor(BaseModel):
    id: str
    name: str

DoctorPage = Page[Doctor]

DoctorPage.model_validate({
    "items": [{"id": "D-1", "name": "Dr. X"}, {"id": "D-2", "name": "Dr. Y"}],
    "total": 2,
    "page": 1,
    "per_page": 10,
})
```

Common generic shapes:

```python
class Result(BaseModel, Generic[T]):
    """Either a successful result or an error."""
    success: bool
    data: T | None = None
    error: str | None = None

class Envelope(BaseModel, Generic[T]):
    """A request envelope with metadata."""
    request_id: str
    timestamp: datetime
    payload: T
```

The Pydantic JSON Schema generator handles generics correctly — `Page[Doctor]` produces a schema referring to a `Doctor` schema, properly composed.

### Generic with constraints

```python
T = TypeVar("T", bound=BaseModel)    # T must be a BaseModel subclass

class Page(BaseModel, Generic[T]):
    items: list[T]
```

The `bound=BaseModel` constraint prevents you from accidentally creating `Page[int]` (which would be valid Python typing but useless for Pydantic).

---

## `Literal` for closed sets

When a field can be one of a fixed set of strings or values:

```python
from typing import Literal

class Patient(BaseModel):
    locale: Literal["fr-FR", "de-DE", "en-GB", "it-IT"]
    blood_type: Literal["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]
    status: Literal["active", "inactive", "archived"]
```

Validation rejects anything not in the set with a clear error. The JSON Schema becomes `enum: [...]`. Editor autocomplete works.

`Literal` is preferred over `Enum` when:
- You're modeling a closed set in a single place.
- You want the JSON value to be a string literal.
- You don't need methods on the enum.

`Enum` is preferred when:
- The set is reused across many models.
- You want named constants in code (`Status.ACTIVE` reads better than `"active"`).
- You want methods on the enum (`Status.ACTIVE.is_terminal()`).

```python
from enum import Enum

class Status(str, Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    ARCHIVED = "archived"

class Patient(BaseModel):
    status: Status
```

`str, Enum` (string-valued enum) is what you almost always want — JSON-friendly serialization (the value is the string `"active"`, not `Status.ACTIVE`).

---

## `Annotated` types — building a domain vocabulary

Earlier files mentioned `Annotated[T, Field(...)]` for adding constraints. The same machinery lets you build *named domain types*:

```python
from typing import Annotated
from pydantic import BaseModel, Field, AfterValidator, BeforeValidator

# Domain types
PostalCode = Annotated[str, Field(pattern=r"^\d{5}$")]
Currency = Annotated[str, Field(pattern=r"^[A-Z]{3}$")]
NonNegativeInt = Annotated[int, Field(ge=0)]

def normalize_phone(v: str) -> str:
    # remove spaces, dashes, parens
    return "".join(c for c in v if c.isdigit() or c == "+")

PhoneNumber = Annotated[
    str,
    BeforeValidator(normalize_phone),
    Field(pattern=r"^\+?\d{10,15}$"),
]

class Patient(BaseModel):
    name: str
    zip_code: PostalCode
    primary_phone: PhoneNumber
    age: NonNegativeInt
```

This is a powerful pattern. Once you have a small library of types like `PostalCode`, `PhoneNumber`, `Currency`, every model that uses them gets the validation for free. The names tell readers what the field *means*, not just its raw type.

---

## Custom types from scratch

For when `Annotated` isn't enough — you want a real type with methods, custom serialization, etc. Two options:

### Option A: `__get_pydantic_core_schema__` (advanced)

Implement the Pydantic core schema for a custom class:

```python
from typing import Any
from pydantic import GetCoreSchemaHandler
from pydantic_core import CoreSchema, core_schema

class FrenchSiret:
    """A 14-digit French business identifier."""
    def __init__(self, value: str):
        if not (value.isdigit() and len(value) == 14):
            raise ValueError(f"invalid SIRET: {value}")
        self.value = value

    def __str__(self) -> str:
        return self.value

    @classmethod
    def __get_pydantic_core_schema__(
        cls,
        source_type: Any,
        handler: GetCoreSchemaHandler,
    ) -> CoreSchema:
        return core_schema.no_info_after_validator_function(
            cls,                                   # constructor
            core_schema.str_schema(),              # accept a str input
        )

class Business(BaseModel):
    name: str
    siret: FrenchSiret    # validated automatically

b = Business.model_validate({"name": "MediBook", "siret": "53382894900012"})
print(b.siret.value)
```

Use this when you have a domain type that already exists in your codebase and you want it to play nicely with Pydantic. Most teams don't write many of these.

### Option B: Plain function as a type

```python
def parse_siret(v: str) -> str:
    if not (v.isdigit() and len(v) == 14):
        raise ValueError(f"invalid SIRET: {v}")
    return v

Siret = Annotated[str, AfterValidator(parse_siret)]

class Business(BaseModel):
    siret: Siret
```

Simpler, no custom class. Works for 90% of cases. Reach for the full-class approach only when you need methods on the type.

---

## `RootModel` — when the model IS a value, not a record

Sometimes you want to validate a value that isn't a record — a list at the top level, or a primitive, or a mapping. Use `RootModel`:

```python
from pydantic import RootModel

class TagList(RootModel[list[str]]):
    """Validates a list of strings at top level."""
    pass

TagList.model_validate(["alpha", "beta", "gamma"])
# TagList(root=['alpha', 'beta', 'gamma'])

# Access via .root:
t = TagList.model_validate(["alpha", "beta"])
print(t.root[0])   # "alpha"
```

Most useful when an external API returns or accepts a top-level array (a common antipattern in older APIs).

You can also add validators:

```python
class TagList(RootModel[list[str]]):
    @model_validator(mode="after")
    def no_duplicates(self) -> Self:
        if len(set(self.root)) != len(self.root):
            raise ValueError("tags must be unique")
        return self
```

---

## Special types worth knowing

```python
from pydantic import (
    EmailStr, AnyUrl, HttpUrl, AnyHttpUrl, FileUrl, IPvAnyAddress,
    SecretStr, SecretBytes, Json, Base64Bytes, Base64Str,
    UUID1, UUID3, UUID4, UUID5,
    PositiveInt, NegativeInt, NonNegativeInt, NonPositiveInt,
    PositiveFloat, NegativeFloat, NonNegativeFloat,
    PaymentCardNumber,
    PastDate, FutureDate, AwareDatetime, NaiveDatetime,
)
```

A few worth highlighting:

- **`SecretStr` / `SecretBytes`** — wraps a value so its `repr` is `**********`. Useful for API keys, passwords, tokens. `s.get_secret_value()` to access the real value.
- **`Json[T]`** — accepts a *JSON-encoded string* and parses it into `T`. Useful for configuration where a field is JSON inside a string.
- **`AwareDatetime` / `NaiveDatetime`** — explicitly require timezone-aware or timezone-naive datetimes. Catches the most common datetime bug at the boundary.
- **`PastDate` / `FutureDate`** — automatic check that the date is in the past or future at validation time.
- **`PositiveInt`** etc. — saves writing `Annotated[int, Field(gt=0)]`.

---

## A worked example bringing it together

```python
from datetime import datetime
from typing import Annotated, Generic, Literal, TypeVar
from pydantic import (
    BaseModel, ConfigDict, Field, AfterValidator, AwareDatetime,
    EmailStr, NonNegativeInt, SecretStr,
)

# Domain types
def trim_nonempty(v: str) -> str:
    v = v.strip()
    if not v:
        raise ValueError("must be non-empty")
    return v

NonEmptyStr = Annotated[str, AfterValidator(trim_nonempty)]
DoctorId = Annotated[str, Field(pattern=r"^D-\d{3,}$")]
PatientId = Annotated[str, Field(pattern=r"^P-\d{5,}$")]

# Discriminated union for events
class AppointmentScheduled(BaseModel):
    event_type: Literal["scheduled"] = "scheduled"
    appointment_id: str
    doctor_id: DoctorId
    patient_id: PatientId
    scheduled_for: AwareDatetime

class AppointmentCancelled(BaseModel):
    event_type: Literal["cancelled"] = "cancelled"
    appointment_id: str
    cancelled_at: AwareDatetime
    reason: NonEmptyStr | None = None

class AppointmentCompleted(BaseModel):
    event_type: Literal["completed"] = "completed"
    appointment_id: str
    completed_at: AwareDatetime
    notes: str = ""

AppointmentEvent = Annotated[
    AppointmentScheduled | AppointmentCancelled | AppointmentCompleted,
    Field(discriminator="event_type"),
]

# Generic envelope
T = TypeVar("T", bound=BaseModel)

class WebhookEnvelope(BaseModel, Generic[T]):
    model_config = ConfigDict(extra="forbid")

    delivery_id: str
    delivered_at: AwareDatetime
    signature: SecretStr
    payload: T

# A page of events
class EventPage(BaseModel):
    events: list[AppointmentEvent]
    next_cursor: str | None = None
    total: NonNegativeInt
```

What this demonstrates:
- A reusable `NonEmptyStr` and identifier types.
- A discriminated union for events.
- A generic envelope wrapping any payload.
- `AwareDatetime` to require tz-aware times.
- `SecretStr` for the signature.

This is the kind of types-heavy modeling that pays off in production: every shape is documented, every constraint is at the type level, and the code that *uses* these types reads naturally because the types do the work.

---

## Common pitfalls

### Plain unions in non-strict mode

```python
class A(BaseModel):
    value: int | str | bool

A(value="true")
# value=True (bool)? Or "true" (str)? Or 1 (int)? Depends on union mode.
```

Use `Literal`, discriminated unions, or strict mode when the variants overlap.

### Forgetting that `int | None` ≠ `Optional[int]` semantically

(They're the same for typing, but the *required-or-not* distinction is whether you have `= None` at the end.)

### Using `Enum` when `Literal` would do

`Literal` is lighter, simpler, and renders better in JSON Schema. Reach for `Enum` only when you genuinely need a class.

### Self-referential models requiring `model_rebuild()`

If you see "Model not fully built" errors, call `Comment.model_rebuild()` after defining all dependent classes.

### `Optional[list[X]]` defaulting to `None`

```python
class A(BaseModel):
    tags: list[str] | None = None    # vs:
    tags: list[str] = []
```

Two valid choices, but they mean different things downstream:
- `None` says "we don't know the tags."
- `[]` says "we know there are no tags."

Pick deliberately. Often `[]` is what you want — code can iterate without a None check.

### Generic with concrete class names

```python
DoctorPage = Page[Doctor]    # this works for type hints, but...
isinstance(some_obj, DoctorPage)    # ???
```

`Page[Doctor]` isn't a real class at runtime — it's a *type alias*. Use `Page` for `isinstance`, and use the alias only in annotations.

---

## Interview-ready checklist

- [ ] You can explain why discriminated unions are better than plain unions.
- [ ] You can write a discriminated union with a `Literal` discriminator.
- [ ] You can write a generic model and parametrize it (`Page[Doctor]`).
- [ ] You know the difference between `int | None = None` (optional) and `int | None` (required-but-nullable).
- [ ] You use `Literal` for closed string sets unless you really need an `Enum`.
- [ ] You can build domain types with `Annotated[T, AfterValidator(...)]`.
- [ ] You know `AwareDatetime` exists and reach for it when timezone matters.
- [ ] You can name 3 useful Pydantic special types beyond `EmailStr`.

---

**Next up:** [`04-serialization.md`](04-serialization.md) — `model_dump`, `model_dump_json`, computed fields, and custom serializers.
