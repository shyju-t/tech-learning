# 06 — TypedDicts

**The 60-second version:** `TypedDict` types a dict by its keys. Useful when you have a dict whose shape you know but don't want a full Pydantic / dataclass model. Modern features (3.11+) include `Required` / `NotRequired` per-key, and (3.13+) `ReadOnly` for immutable fields. For untrusted JSON, prefer Pydantic; for internal trusted dicts, `TypedDict` is lighter.

---

## When to use TypedDict

Three common cases:

1. **Internal dicts whose shape is fixed** — config, intermediate results, structured records that don't cross trust boundaries.
2. **Annotating dicts you don't construct** — JSON parsed from a known source where you don't want full Pydantic overhead.
3. **`**kwargs` typing** (PEP 692, 3.12+) — when a function takes a dict's-worth of keyword arguments.

When NOT to use:
- Untrusted JSON input → use Pydantic. TypedDict doesn't validate at runtime.
- Anything with significant behavior → use a class.
- Anything that needs serialization control / aliases → use Pydantic.

---

## The basic syntax

```python
from typing import TypedDict

class User(TypedDict):
    id: int
    name: str
    email: str

u: User = {"id": 1, "name": "Alice", "email": "a@b.com"}    # ok
u: User = {"id": 1, "name": "Alice"}                        # type error — missing email
u: User = {"id": 1, "name": "Alice", "email": "a@b.com", "extra": True}  # type error — extra key
```

The type checker verifies keys and value types. At runtime, `u` is just a regular dict — `isinstance(u, dict)` is True; `isinstance(u, User)` is False (TypedDicts aren't real classes at runtime).

### Functional syntax (older, less common)

```python
User = TypedDict("User", {"id": int, "name": str, "email": str})
```

Useful when keys aren't valid Python identifiers (`{"user-id": int, ...}`). Class-based syntax is preferred.

---

## Required vs NotRequired

By default, all keys in a TypedDict are required. To mark some optional:

```python
from typing import TypedDict, NotRequired    # 3.11+

class User(TypedDict):
    id: int
    name: str
    email: NotRequired[str]    # may be present or absent

u1: User = {"id": 1, "name": "Alice"}                       # ok
u2: User = {"id": 1, "name": "Alice", "email": "a@b.com"}   # ok
```

`NotRequired[X]` says "this key may or may not be present." Different from `X | None`:

```python
class A(TypedDict):
    x: int | None             # x is REQUIRED, but the value may be None

class B(TypedDict):
    x: NotRequired[int]       # x may be absent; if present, it's int

class C(TypedDict):
    x: NotRequired[int | None]   # x may be absent; if present, it may be None or int
```

These are three distinct contracts. The choice depends on what your JSON / dict can look like.

### `total=False`

The legacy way to mark all keys as optional:

```python
class User(TypedDict, total=False):
    id: int
    name: str
    email: str

# All keys are optional now.
u: User = {}    # ok
```

Combined with `Required`:

```python
from typing import Required

class User(TypedDict, total=False):
    id: Required[int]    # required despite total=False
    name: str            # optional
    email: str           # optional
```

Modern code prefers per-key `NotRequired`/`Required` over `total=False`, because it's local: each key declares its own status.

---

## ReadOnly (PEP 705, 3.13+)

Mark a key as immutable — readers can read, can't write:

```python
from typing import TypedDict, ReadOnly    # 3.13+

class User(TypedDict):
    id: ReadOnly[int]
    name: str
    email: str

u: User = {"id": 1, "name": "Alice", "email": "a@b.com"}
u["name"] = "Bob"     # ok — name is mutable
u["id"] = 2           # type error — id is read-only
```

Useful for:
- Public dict types where IDs shouldn't be reassigned.
- Configuration dicts that callers shouldn't modify.

This is a static-only concept — at runtime, it's a regular dict and can still be mutated. The benefit is type-checker enforcement.

---

## Inheritance

```python
class BaseUser(TypedDict):
    id: int
    email: str

class AdminUser(BaseUser):
    is_admin: bool
    roles: list[str]
```

`AdminUser` inherits keys from `BaseUser`. Subtypes are *strict* — an `AdminUser` is also a valid `BaseUser` (it has the right keys), but a `BaseUser` is not a valid `AdminUser`.

You can also combine multiple TypedDicts via inheritance:

```python
class HasName(TypedDict):
    name: str

class HasEmail(TypedDict):
    email: str

class Person(HasName, HasEmail):
    age: int
```

`Person` requires `name`, `email`, `age`. Multiple inheritance works for TypedDicts the same way.

---

## TypedDict for **kwargs (PEP 692, 3.12+)

Type a function's `**kwargs`:

```python
from typing import TypedDict, Unpack    # 3.12+

class CreatePatientArgs(TypedDict):
    name: str
    email: str
    age: NotRequired[int]

def create_patient(**kwargs: Unpack[CreatePatientArgs]) -> Patient:
    name = kwargs["name"]
    email = kwargs["email"]
    age = kwargs.get("age", 0)
    return Patient(...)


create_patient(name="Alice", email="a@b.com")            # ok
create_patient(name="Alice", email="a@b.com", age=30)    # ok
create_patient(name="Alice")                             # type error — missing email
create_patient(name="Alice", email="a@b.com", x=1)       # type error — extra
```

Before this, typing `**kwargs` was awkward. Now it's clean.

---

## TypedDict vs Pydantic

A common confusion. The distinctions:

| Aspect | TypedDict | Pydantic BaseModel |
|--------|-----------|---------------------|
| Runtime validation | None | Yes |
| Performance | Free (it's a dict) | Slower (validates) |
| OpenAPI / JSON Schema | Manual | Auto |
| Coercion ("30" → 30) | None | Yes (in lax mode) |
| Methods on the type | None | Yes (model_dump, etc.) |
| Discriminated unions | Possible but awkward | First-class |
| For external untrusted input | No | Yes |
| For trusted internal data | Yes | Possible but heavy |

**Rule of thumb**:
- **External boundary (HTTP, queue, file)** → Pydantic (validate it).
- **Internal trusted data** → TypedDict (cheap typing).
- **Returns from typed-but-untrusted libraries** → TypedDict if you trust the lib's types.

---

## A worked example: typing event payloads

You receive events from another internal service. The other service is well-typed; you don't need full validation. TypedDict is right:

```python
from typing import TypedDict, Literal, NotRequired

class BaseEvent(TypedDict):
    event_id: str
    timestamp: str
    user_id: str

class LoginEvent(BaseEvent):
    type: Literal["login"]
    ip: str
    user_agent: NotRequired[str]

class LogoutEvent(BaseEvent):
    type: Literal["logout"]

class PageViewEvent(BaseEvent):
    type: Literal["page_view"]
    url: str
    referer: NotRequired[str]

Event = LoginEvent | LogoutEvent | PageViewEvent

def handle(event: Event) -> None:
    match event["type"]:
        case "login":
            track_login(event["user_id"], event["ip"])
        case "logout":
            track_logout(event["user_id"])
        case "page_view":
            track_view(event["user_id"], event["url"])
```

Discriminated union via `Literal` `type` field. The match narrows automatically.

---

## TypedDict for partial updates (PATCH-style)

A PATCH request often takes a partial subset of fields:

```python
class PatientUpdate(TypedDict, total=False):
    name: str
    email: str
    phone: str

def update_patient(patient_id: str, updates: PatientUpdate) -> Patient:
    ...

update_patient("P-1", {"name": "Bob"})              # ok
update_patient("P-1", {"name": "Bob", "phone": "..."}) # ok
update_patient("P-1", {})                            # ok (no-op)
```

`total=False` makes all keys optional. Caller passes whatever subset they want to update.

---

## Common pitfalls

### Forgetting that TypedDict is a dict at runtime

```python
class User(TypedDict):
    id: int

u: User = {"id": 1}
isinstance(u, dict)    # True
isinstance(u, User)    # False — TypedDict isn't a class at runtime
```

You can't `isinstance(x, MyTypedDict)`. Use `cast` or check keys manually:

```python
def is_user(x: object) -> bool:
    return isinstance(x, dict) and "id" in x and isinstance(x["id"], int)
```

For real runtime validation, use Pydantic or write a `TypeIs` (file [`07-narrowing.md`](07-narrowing.md)).

### Misusing TypedDict for external input

```python
def create_patient(data: PatientDict) -> Patient:
    return Patient(name=data["name"])    # KeyError if "name" missing at runtime!
```

TypedDict doesn't *validate* — it only types. If `data` came from a JSON request, it might be missing `name`. The type checker only knows what you assigned to.

For boundary input, validate first via Pydantic, *then* hand off as TypedDict if needed.

### Treating `total=False` as "default optional"

`total=False` means *all* keys are optional. If most keys should be required, prefer:

```python
class User(TypedDict):
    id: int
    name: str
    nickname: NotRequired[str]
```

Per-key `NotRequired` is local and clear. `total=False` flips the default for the whole class.

### Typing keys with non-`str` types

TypedDict keys are *always* strings — the type system enforces this:

```python
class A(TypedDict):
    1: int    # error — keys must be string identifiers
```

For non-string keys, use `dict[K, V]` (homogeneous) or a `NamedTuple` / dataclass.

### Forgetting that adding extra keys is an error by default

```python
class User(TypedDict):
    id: int
    name: str

u: User = {"id": 1, "name": "Alice", "extra": True}    # type error
```

Most TypedDicts are "closed" — extra keys are errors. PEP 728 (proposed) discusses making this configurable, but as of 3.13 it's the default.

To allow extras, use a regular `dict[str, Any]` or wrap in Pydantic with `extra="allow"`.

### `dict[str, X]` vs `TypedDict`

```python
config: dict[str, str] = {"host": "localhost", "port": "8080"}    # all values are str
config: ServerConfig = {"host": "localhost", "port": 8080}        # mixed types, known keys
```

`dict[K, V]` is for *homogeneous* dicts. `TypedDict` is for *heterogeneous* dicts with known keys. Pick based on which describes your data.

---

## When to escape to Pydantic

Move to Pydantic when:
- Data is untrusted (validate at runtime).
- You need JSON Schema or OpenAPI.
- You want methods on the type (`model_dump`, `model_validate`).
- You want field-level validation rules (regex, min/max, custom validators).
- You want the OpenAPI / FastAPI integration.

A common pattern: TypedDict for *internal* shapes; Pydantic for *boundaries*.

```python
class PatientDict(TypedDict):
    """Internal shape used by repository code."""
    id: str
    name: str
    email: str

class CreatePatientRequest(BaseModel):
    """API boundary — validates input."""
    name: str
    email: EmailStr

class PatientResponse(BaseModel):
    """API boundary — shapes output."""
    id: str
    name: str
    email: EmailStr

def create_patient(req: CreatePatientRequest) -> PatientResponse:
    # Internal logic uses TypedDict shape:
    record: PatientDict = repository.create(req.model_dump())
    return PatientResponse(**record)
```

The TypedDict here is light (no validation overhead per record); Pydantic is at the boundary doing the heavy lifting.

---

## Interview-ready checklist

- [ ] You can write a `TypedDict` and assign a dict literal to it.
- [ ] You use `NotRequired[X]` for optional keys (3.11+).
- [ ] You know `ReadOnly[X]` is 3.13+ for immutable keys.
- [ ] You know TypedDict is a dict at runtime — no `isinstance` check available.
- [ ] You use `Unpack[TypedDict]` for typed `**kwargs` (3.12+).
- [ ] You can choose between TypedDict (internal) and Pydantic (boundary).
- [ ] You know `total=False` is older than per-key `NotRequired`; prefer the latter.
- [ ] You can express discriminated unions with `Literal` discriminators.

---

**Next up:** [`07-narrowing.md`](07-narrowing.md) — `isinstance`, `TypeGuard`, and `TypeIs` (3.13+).
