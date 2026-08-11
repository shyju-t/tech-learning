# 09 — Special Forms

**The 60-second version:** A grab-bag of special typing constructs that don't fit other categories. **`Literal`** for closed sets of values. **`Final`** for "don't reassign / don't override." **`Annotated`** for attaching metadata to types. **`NewType`** for distinct types sharing a representation. **`ClassVar`** for class-level attributes. **`@override`** (3.12+) to mark intentional overrides.

---

## `Literal[X]` — exact values

```python
from typing import Literal

def set_log_level(level: Literal["DEBUG", "INFO", "WARNING", "ERROR"]) -> None:
    ...

set_log_level("INFO")     # ok
set_log_level("VERBOSE")  # type error
set_log_level(level)      # type error if `level` is a generic str
```

`Literal[X, Y, ...]` means "this value must be exactly one of these literals." Works with strings, ints, bools, bytes, enums, and `None`.

```python
def f(b: Literal[True]) -> None: ...
f(True)     # ok
f(False)    # type error
```

### Use cases

**Discriminator fields**:

```python
class TextEvent:
    type: Literal["text"]

class ImageEvent:
    type: Literal["image"]

Event = TextEvent | ImageEvent

def handle(e: Event) -> None:
    if e.type == "text":
        # narrowed to TextEvent
        ...
```

**Enum-like sets**:

```python
def sort(items: list, order: Literal["asc", "desc"] = "asc") -> list: ...
```

For closed sets that are part of an API contract, prefer `Literal` over `Enum` when:
- The set is small.
- You don't need the value's name to be a constant in code.
- JSON serialization is the natural form (Literal becomes the string itself).

Prefer `Enum` when:
- The set is reused widely.
- You want named constants (`Status.ACTIVE` vs `"active"`).
- You want methods on the type (`Status.ACTIVE.is_terminal()`).

### `LiteralString`

A special form: "any string that's a literal in source code, not user-derived":

```python
from typing import LiteralString

def execute_query(sql: LiteralString) -> None:
    db.execute(sql)

execute_query("SELECT * FROM users")            # ok
execute_query(f"SELECT * FROM {table_name}")    # type error if table_name is a regular str
```

Useful for SQL injection prevention: the type system rejects strings that may contain user input. Implementation-wise, `LiteralString` is a type that strings inferred-as-literal satisfy, but `str` doesn't (unless cast).

Most apps don't use `LiteralString` directly — but it's why some library functions can be safer than they appear.

---

## `Final` — "don't reassign / don't override"

```python
from typing import Final

MAX_RETRIES: Final = 3
PI: Final[float] = 3.14159

MAX_RETRIES = 5    # type error — Final variables can't be reassigned
```

`Final` says "this is a constant — don't reassign." Useful at module level for constants.

For class attributes:

```python
class Config:
    DATABASE_URL: Final[str]    # subclasses can't override

    def __init__(self, url: str):
        self.DATABASE_URL = url

class ChildConfig(Config):
    DATABASE_URL: Final[str] = "..."    # error — can't override Final
```

`Final` on a class attribute prevents subclasses from overriding it.

For methods (rare):

```python
from typing import Final, final

class Base:
    @final
    def critical_method(self) -> None: ...

class Sub(Base):
    def critical_method(self) -> None: ...    # error
```

`@final` on a method prevents subclasses from overriding it. Use sparingly — most cases want extension, not lockdown.

For classes (also rare):

```python
@final
class Sealed:
    pass

class Sub(Sealed): ...    # error — can't subclass
```

---

## `Annotated[T, ...metadata]`

A way to attach extra metadata to a type. The type checker sees `T`; consumers (libraries) read the metadata.

```python
from typing import Annotated

UserId = Annotated[int, "must be > 0"]
```

The type is still `int` — `Annotated` is a passthrough for type checking. The metadata is for *runtime consumers*.

### Real-world examples

#### Pydantic uses Annotated for field constraints:

```python
from typing import Annotated
from pydantic import BaseModel, Field

class User(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=100)]
    age: Annotated[int, Field(ge=0, le=150)]
```

The type checker sees `name: str`, `age: int`. Pydantic reads the `Field()` metadata for runtime validation.

#### FastAPI uses Annotated for parameter sources:

```python
from fastapi import Path, Query, Depends
from typing import Annotated

@app.get("/users/{user_id}")
def get(
    user_id: Annotated[int, Path(gt=0)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    db: Annotated[Database, Depends(get_db)] = ...,
):
    ...
```

Multiple metadata items can be stacked. The order generally doesn't matter to the type checker.

#### You can define your own metadata:

```python
class Sensitive:
    """Marker for sensitive fields — should be redacted in logs."""
    pass

UserEmail = Annotated[str, Sensitive()]

# In logging code:
def log_safely(value: Any, type_hint: Any) -> str:
    if Sensitive() in get_args(type_hint):
        return "[REDACTED]"
    return str(value)
```

`Annotated` becomes a pluggable metadata mechanism.

### `Annotated` vs `NewType`

```python
UserId = Annotated[int, "user id"]    # same as int for type checker
UserId = NewType("UserId", int)        # distinct type
```

`Annotated[X, ...]` keeps it as `X`. `NewType` makes a distinct type. Different uses.

---

## `NewType` — distinct types from the same representation

```python
from typing import NewType

UserId = NewType("UserId", int)
DoctorId = NewType("DoctorId", int)

def get_user(uid: UserId) -> User: ...

uid: UserId = UserId(42)
get_user(uid)             # ok
get_user(42)              # type error — int is not UserId
get_user(DoctorId(1))     # type error — DoctorId is not UserId
```

`NewType` creates a *distinct* type for static analysis. At runtime, `UserId(42)` is just `42` — no real wrapping. The type checker enforces that you don't mix `UserId` and `DoctorId` even though both are `int` underneath.

Used for *strong distinction* between domain concepts that share a representation:
- `UserId`, `DoctorId`, `BookingId` — all `int` or `str`, but shouldn't be mixed.
- `Celsius`, `Fahrenheit` — both `float`, but shouldn't be mixed.
- `EncryptedString`, `PlainString` — both `str`, but represent different security states.

### Compared to a real subclass

```python
class UserId(int):    # real subclass
    pass

uid = UserId(42)
isinstance(uid, int)        # True
isinstance(uid, UserId)     # True (works at runtime!)
type(uid)                   # UserId
```

A real subclass also works, but has more overhead and shows up in `type(...)`. `NewType` is lighter — runtime is just `int`.

Use `NewType` for type-system-only distinction; subclass when you also need runtime distinction or methods.

---

## `ClassVar` — class-level attributes

```python
from typing import ClassVar

class Counter:
    total: ClassVar[int] = 0    # shared across all instances
    name: str                    # per-instance

    def __init__(self, name: str):
        self.name = name
        Counter.total += 1
```

`ClassVar[T]` says "this is a class attribute, not per-instance." Important when:
- You want class-shared state (counters, registries, caches).
- You're defining `dataclass` fields that *aren't* fields:

```python
from dataclasses import dataclass
from typing import ClassVar

@dataclass
class Animal:
    name: str
    age: int

    LATIN_NAME: ClassVar[str] = "Animalia"   # not a dataclass field; class-level constant
```

Without `ClassVar`, `LATIN_NAME` would become a dataclass field expected in `__init__` — usually wrong.

### `ClassVar` is static-only

At runtime, `ClassVar` is just a hint. You can still mutate it via `self.total = 5` (which creates an instance attribute, shadowing the class one). Type checkers warn; the runtime allows it.

---

## `@override` (PEP 698, 3.12+)

Mark a method as intentionally overriding a parent class:

```python
from typing import override    # 3.12+

class Animal:
    def speak(self) -> str:
        return "..."

class Dog(Animal):
    @override
    def speak(self) -> str:
        return "Woof"
```

If the parent class doesn't have `speak`, the type checker errors at the `@override`. This catches:
- Renamed methods in the parent (`speak` → `say`) — child no longer overrides anything.
- Typos in the child's method name (`speack` instead of `speak`).
- Removing a method from the parent — child becomes a "ghost override."

```python
class Animal:
    def say(self) -> str:    # renamed!
        return "..."

class Dog(Animal):
    @override
    def speak(self) -> str:    # error — Animal no longer has speak
        return "Woof"
```

This is the equivalent of TypeScript's `override` keyword or Java's `@Override`. Use it on every override.

---

## A worked example tying it together

```python
from typing import Annotated, ClassVar, Final, Literal, NewType, override
from pydantic import BaseModel, Field

# NewType for domain distinction
PatientId = NewType("PatientId", str)
DoctorId = NewType("DoctorId", str)

# Final constants
DEFAULT_TIMEOUT_SECONDS: Final = 30
MAX_BOOKINGS_PER_DAY: Final[int] = 50

# Literal for closed sets
type Locale = Literal["fr-FR", "de-DE", "en-GB"]
type Priority = Literal["low", "medium", "high", "urgent"]

# Annotated for Pydantic fields
class CreateBookingRequest(BaseModel):
    patient_id: Annotated[str, Field(pattern=r"^P-\d+$")]
    doctor_id: Annotated[str, Field(pattern=r"^D-\d+$")]
    start_time: Annotated[datetime, Field(description="Appointment start, UTC")]
    duration_minutes: Annotated[int, Field(gt=0, le=240)]
    priority: Priority = "medium"
    locale: Locale = "fr-FR"


# ClassVar for class-level state
class BookingService:
    instances_created: ClassVar[int] = 0    # not an instance field

    timeout_seconds: int

    def __init__(self, timeout: int = DEFAULT_TIMEOUT_SECONDS):
        self.timeout_seconds = timeout
        BookingService.instances_created += 1


# Inheritance with @override
class Notifier:
    def send(self, message: str) -> bool:
        return True

class EmailNotifier(Notifier):
    @override
    def send(self, message: str) -> bool:
        return self._smtp_send(message)

    def _smtp_send(self, message: str) -> bool:
        ...
```

Each special form pulls its weight:
- `NewType` prevents mixing patient and doctor IDs.
- `Final` marks immutable constants.
- `Literal` defines closed sets that get OpenAPI-friendly serialization.
- `Annotated` carries Pydantic constraints.
- `ClassVar` separates class state from instance state.
- `@override` catches inheritance bugs.

---

## Common pitfalls

### Using `Final` for "constant" without intent

```python
class A:
    cache: Final[dict] = {}    # Final won't prevent mutating the dict!
```

`Final` prevents *reassignment*, not *mutation*. The dict can still be added to. For real immutability, use a frozen type (`frozenset`, `tuple`, `MappingProxyType`).

### `ClassVar` confused with Class-vs-Instance distinction

```python
class A:
    x: ClassVar[int] = 0

a = A()
a.x = 5    # creates instance attribute; class attribute unchanged
print(A.x)    # 0 (still)
print(a.x)    # 5 (instance attribute now shadows)
```

Be aware that mutating `instance.x` may not affect the class. Use `A.x = ...` for the class.

### `Literal` with non-literal values

```python
def f(x: Literal["a", "b"]) -> None: ...
y = "a"
f(y)    # type error — y is `str`, not Literal["a"]
```

The checker requires the *exact* literal. To pass a variable:

```python
y: Literal["a"] = "a"    # explicit narrowing
f(y)    # ok
```

Or use `cast(Literal["a"], y)`. For runtime-determined values, `Literal` may not be the right type.

### `NewType` doesn't enforce at runtime

```python
UserId = NewType("UserId", int)
get_user(42)    # type error
get_user(UserId(42))    # ok, but at runtime UserId(42) is just 42
```

The "construction" `UserId(42)` is a no-op at runtime. The check is purely static.

### `Annotated` vs alias confusion

```python
from typing import Annotated, Final

# These look similar but mean different things:
A: Final[int] = 5                              # constant
B = Annotated[int, "must be positive"]          # type alias with metadata
```

`Final` is for variables; `Annotated` is for types.

### Overriding without `@override`

```python
class Base:
    def f(self): ...

class Child(Base):
    def g(self): ...    # was probably meant to override `f`!
```

The type checker doesn't warn (in lax modes). Adding `@override` catches the renamed-or-typo case. **Use `@override` on every intentional override.**

Pyright `strict` mode flags overrides without `@override` (or it can be enabled via `reportImplicitOverride`).

---

## Interview-ready checklist

- [ ] You use `Literal[...]` for closed sets of values (often as discriminators).
- [ ] You use `Final` for module constants and unchangeable class attributes.
- [ ] You know `Annotated[T, ...]` carries metadata that the type checker passes through to libraries.
- [ ] You use `NewType` for distinct types sharing a representation.
- [ ] You use `ClassVar` for class-level attributes (especially in dataclasses).
- [ ] You add `@override` (3.12+) to every intentional method override.
- [ ] You know `LiteralString` exists for SQL-injection-style typing.

---

**Next up:** [`10-runtime-vs-static.md`](10-runtime-vs-static.md) — `from __future__ import annotations`, `get_type_hints`, and PEP 649.
