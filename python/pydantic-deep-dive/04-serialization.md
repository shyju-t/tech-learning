# 04 — Serialization

**The 60-second version:** `model_dump()` returns a dict, `model_dump_json()` returns a JSON string. Both have options for which fields to include, exclude, alias, or hide. `computed_field` adds derived fields that show up in serialization but aren't fields you can set. Custom serializers let you control how individual values are formatted (datetimes, secrets, custom types).

---

## The two main methods

```python
from datetime import datetime, UTC
from pydantic import BaseModel

class User(BaseModel):
    id: int
    name: str
    email: str
    is_active: bool = True
    created_at: datetime

u = User(id=1, name="Alice", email="a@b.com", created_at=datetime.now(UTC))

# To dict
u.model_dump()
# {'id': 1, 'name': 'Alice', 'email': 'a@b.com', 'is_active': True, 'created_at': datetime(...)}

# To JSON string
u.model_dump_json()
# '{"id":1,"name":"Alice","email":"a@b.com","is_active":true,"created_at":"2026-05-06T10:00:00Z"}'

# To indented JSON
u.model_dump_json(indent=2)
```

`model_dump()` returns Python objects (datetimes stay as `datetime`). `model_dump_json()` produces JSON-compatible output (datetimes become ISO 8601 strings).

---

## Common serialization options

```python
u.model_dump(
    include={"id", "name"},           # only these
    exclude={"email"},                # not these
    exclude_unset=True,               # only fields explicitly set, not defaults
    exclude_defaults=True,            # skip fields equal to their default
    exclude_none=True,                # skip fields with value None
    by_alias=True,                    # use serialization aliases
    mode="python",                    # default — Python objects in output
    mode="json",                      # JSON-compatible primitives in output (datetime → str etc.)
    round_trip=True,                  # ensure dump → load round trip is safe
    warnings=False,                   # silence warnings on partial success
)
```

The most useful combinations:

### "Just the fields the user set"

```python
class CreateUserRequest(BaseModel):
    name: str
    email: str
    is_admin: bool = False
    notes: str = ""

req = CreateUserRequest(name="Alice", email="a@b.com")    # didn't set is_admin or notes
req.model_dump(exclude_unset=True)
# {'name': 'Alice', 'email': 'a@b.com'}
# is_admin and notes are skipped because they weren't explicitly provided
```

This is critical for **PATCH-style update payloads** — you only want to send fields the caller actually intended to change.

### "Don't leak None or empty fields"

```python
class Profile(BaseModel):
    bio: str | None = None
    interests: list[str] = []

Profile().model_dump(exclude_none=True)
# {'interests': []}    — bio is excluded because it's None
```

Useful for sparse outputs.

### "Use the JSON-friendly names"

```python
class User(BaseModel):
    user_id: Annotated[int, Field(serialization_alias="userId")]
    full_name: Annotated[str, Field(serialization_alias="fullName")]

u = User(user_id=1, full_name="Alice")
u.model_dump(by_alias=True)
# {'userId': 1, 'fullName': 'Alice'}
```

Without `by_alias=True`, the dump uses Python attribute names (`user_id`, not `userId`). Set it consciously based on whether the consumer expects API-style or Python-style keys.

---

## Mode: `python` vs `json`

Two output modes for `model_dump`:

```python
from datetime import datetime, UTC
from uuid import uuid4

class Event(BaseModel):
    id: UUID
    occurred_at: datetime

e = Event(id=uuid4(), occurred_at=datetime.now(UTC))

e.model_dump()                        # mode="python" (default)
# {'id': UUID('...'), 'occurred_at': datetime(...)}
# Python objects — datetime is still a datetime, UUID is still UUID

e.model_dump(mode="json")
# {'id': '...', 'occurred_at': '2026-05-06T10:00:00+00:00'}
# Primitives — UUID and datetime are strings
```

`mode="json"` is what `model_dump_json()` does internally before serializing. Use it directly when you want a JSON-compatible dict (e.g., to pass to a function that doesn't know about Pydantic but takes JSON-shaped data).

---

## `computed_field` — derived fields

Sometimes a field's value is computed from other fields. Don't make it a stored field; declare it as `@computed_field`:

```python
from pydantic import BaseModel, computed_field

class Person(BaseModel):
    first_name: str
    last_name: str

    @computed_field
    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"

p = Person(first_name="Alice", last_name="Smith")
p.model_dump()
# {'first_name': 'Alice', 'last_name': 'Smith', 'full_name': 'Alice Smith'}
```

Things to know:

1. **Order**: `@computed_field` outermost, `@property` next.
2. **Return type annotation is required** — Pydantic uses it for the schema.
3. **It's read-only.** You can't set `p.full_name = ...`.
4. **It shows up in `model_dump()` and the JSON Schema.**
5. **Performance** — computed every time it's accessed. Use `functools.cached_property` for expensive computations:

```python
from functools import cached_property

class Document(BaseModel):
    text: str

    @computed_field
    @cached_property
    def word_count(self) -> int:
        return len(self.text.split())
```

`cached_property` is computed once on first access and cached on the instance.

### Hidden computed fields

If you want the property for code-side access but *not* in the dump:

```python
@computed_field(repr=False)        # hide from __repr__
@property
def derived(self) -> str:
    ...
```

Or use `@property` directly (no `@computed_field`) — that gives you the attribute access without serialization participation.

---

## Custom field serializers

When you need to control how a *single field* is serialized:

```python
from datetime import datetime
from pydantic import BaseModel, field_serializer

class Event(BaseModel):
    occurred_at: datetime

    @field_serializer("occurred_at")
    def serialize_dt(self, dt: datetime) -> str:
        # Custom format instead of ISO 8601
        return dt.strftime("%Y-%m-%d %H:%M")

Event(occurred_at=datetime(2026, 5, 6, 10, 0)).model_dump_json()
# '{"occurred_at":"2026-05-06 10:00"}'
```

When this is useful:
- Custom datetime formats (most APIs use ISO 8601, but legacy ones don't).
- Hiding sensitive fields conditionally.
- Coercing to a specific output type.

### Conditional / context-aware serialization

```python
@field_serializer("api_key", when_used="json")    # only when serializing to JSON
def serialize_key(self, v: SecretStr) -> str:
    return v.get_secret_value()
```

`when_used` can be `"json"`, `"json-unless-none"`, `"unless-none"`, or `"always"`. Useful when you want different output for `mode="python"` vs `mode="json"`.

---

## Custom model serializers

For serializing the whole model to a custom shape:

```python
from pydantic import BaseModel, model_serializer

class Money(BaseModel):
    amount: int    # in cents
    currency: str

    @model_serializer
    def serialize(self) -> str:
        return f"{self.amount / 100:.2f} {self.currency}"

Money(amount=1500, currency="EUR").model_dump_json()
# '"15.00 EUR"'
```

The whole model becomes a string. Useful for value-types that have a canonical text form.

You can also use `mode="wrap"` to wrap the default serializer:

```python
@model_serializer(mode="wrap")
def serialize(self, handler) -> dict:
    result = handler(self)               # default serialization
    result["_metadata"] = "augmented"    # add extra
    return result
```

---

## Round-trip safety

A core question: if you `model_dump()` then `model_validate()`, do you get the same model back?

```python
class A(BaseModel):
    x: int

a = A(x=5)
a2 = A.model_validate(a.model_dump())
assert a == a2   # usually true
```

For most simple cases, yes. Issues to watch for:

- **Custom serializers**: if you serialize `Money` as `"15.00 EUR"` but the validator expects `{"amount": 1500, "currency": "EUR"}`, no round-trip.
- **`exclude_unset=True`**: the dumped dict might be missing fields the validator considers required.
- **Aliases**: dumping with `by_alias=True` produces alias names; validating without `populate_by_name=True` requires alias names. (Usually consistent if you set both.)

To enforce safe round-trip, pass `round_trip=True`:

```python
a.model_dump(round_trip=True)
```

This makes Pydantic check that the output is round-trippable.

---

## `from_attributes` — parsing from arbitrary objects (ORM-style)

When you have an ORM object (SQLAlchemy, etc.) or any object with attributes, you can construct a Pydantic model from it:

```python
from pydantic import BaseModel, ConfigDict

class UserOrm:
    """Pretend this is a SQLAlchemy User model."""
    def __init__(self):
        self.id = 1
        self.name = "Alice"
        self.email = "a@b.com"

class UserDto(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    email: str

orm_user = UserOrm()
dto = UserDto.model_validate(orm_user)
# dto.id == 1, dto.name == "Alice"
```

Without `from_attributes=True`, `model_validate(orm_user)` would fail because `model_validate` expects a dict by default.

This is the canonical pattern: ORM objects in business logic, Pydantic DTOs at the API layer, with `from_attributes=True` to bridge them.

---

## Excluding sensitive fields from serialization

```python
class User(BaseModel):
    id: int
    name: str
    email: str
    password_hash: Annotated[str, Field(exclude=True)]

u = User(id=1, name="Alice", email="a@b.com", password_hash="bcrypt$...")
u.model_dump()
# {'id': 1, 'name': 'Alice', 'email': 'a@b.com'}
# password_hash is excluded
```

`Field(exclude=True)` always excludes the field from `model_dump()`. Combined with `SecretStr`:

```python
from pydantic import SecretStr

class User(BaseModel):
    id: int
    api_key: SecretStr

u = User(id=1, api_key="sk-secret-12345")
print(u)
# id=1 api_key=SecretStr('**********')

u.model_dump()
# {'id': 1, 'api_key': SecretStr('**********')}    # not the real value
u.model_dump(mode="json")
# {'id': 1, 'api_key': '**********'}    # not the real value

u.api_key.get_secret_value()
# 'sk-secret-12345'    # access explicitly
```

`SecretStr` is the better choice for fields like API keys, passwords, tokens — they're hidden in repr, in dumps, in logs (assuming you log the model), and only revealed when explicitly asked.

---

## Serializing dates and times

The default ISO 8601 format is correct for almost everything:

```python
from datetime import datetime, UTC

class A(BaseModel):
    when: datetime

A(when=datetime.now(UTC)).model_dump_json()
# '{"when":"2026-05-06T10:30:00+00:00"}'
```

For tz-naive datetimes, the offset is omitted. For tz-aware, the offset is included.

**Common gotcha**: input format flexibility, output format strictness. Pydantic accepts many input formats (`"2026-05-06"`, `"2026-05-06T10:00:00"`, `"2026-05-06 10:00:00Z"`) but outputs in one canonical form. Don't assume the output equals the input string.

To customize:

```python
@field_serializer("when")
def fmt(self, dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S")
```

---

## Serializing nested models

Nested models recursively serialize:

```python
class Address(BaseModel):
    city: str
    zip: str

class Patient(BaseModel):
    name: str
    address: Address
    backup_addresses: list[Address] = []

p = Patient(
    name="Alice",
    address=Address(city="Paris", zip="75001"),
    backup_addresses=[Address(city="Lyon", zip="69001")],
)

p.model_dump()
# {
#   'name': 'Alice',
#   'address': {'city': 'Paris', 'zip': '75001'},
#   'backup_addresses': [{'city': 'Lyon', 'zip': '69001'}]
# }
```

`include` and `exclude` can be nested:

```python
p.model_dump(include={"name": True, "address": {"city": True}})
# {'name': 'Alice', 'address': {'city': 'Paris'}}
```

Use the `True` / dict pattern: `True` means "this whole field"; a dict means "drill into this field with these include/exclude rules."

---

## A worked example: API response shaping

```python
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, SecretStr, computed_field

class Patient(BaseModel):
    """Internal patient model — has everything."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    first_name: str
    last_name: str
    email: str
    date_of_birth: datetime
    api_key: SecretStr
    created_at: datetime
    last_login_at: datetime | None = None

    @computed_field
    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"

    @computed_field
    @property
    def age(self) -> int:
        from datetime import date
        today = date.today()
        return today.year - self.date_of_birth.year

class PatientPublicResponse(BaseModel):
    """Public API response — only safe fields."""
    id: int
    full_name: str
    email: str
    age: int

# When you have a `Patient` instance and want to return it via API:
def to_public(p: Patient) -> PatientPublicResponse:
    return PatientPublicResponse.model_validate(p)

# Or shape on the fly:
p.model_dump(include={"id", "full_name", "email", "age"})
```

This pattern — separate "internal" and "external" models — is more explicit and safer than relying on `include` / `exclude` arguments at every call site. The presence of `Patient` and `PatientPublicResponse` as distinct types tells future readers that there's a *deliberate* boundary, not an accident.

---

## When NOT to use Pydantic for output

If you're producing huge volumes of JSON (analytics events, log streams), Pydantic's serialization overhead matters. Two escape hatches:

1. **`orjson`** — much faster JSON encoder, drop-in replacement:
   ```python
   import orjson
   data = u.model_dump()
   raw = orjson.dumps(data)    # bytes
   ```

2. **`msgspec`** — for the absolute fastest path, swap the whole library.

For typical web app traffic (~ < 10k RPS per worker), Pydantic is fast enough that you wouldn't notice. Optimize only when measurement says you need to.

---

## Interview-ready checklist

- [ ] You can explain the difference between `model_dump()` and `model_dump_json()`.
- [ ] You can use `exclude_unset=True` for PATCH-style payloads.
- [ ] You can write a `@computed_field` for derived fields.
- [ ] You can write a `@field_serializer` for custom field formatting.
- [ ] You know `SecretStr` keeps secrets out of dumps and reprs.
- [ ] You use separate response models for sensitive endpoints, not just `exclude=...`.
- [ ] You know `from_attributes=True` lets you parse from ORM objects.
- [ ] You can articulate when round-trip safety matters and when it doesn't.

---

**Next up:** [`05-strict-and-coercion.md`](05-strict-and-coercion.md) — when Pydantic coerces, when it shouldn't, and how to control it.
