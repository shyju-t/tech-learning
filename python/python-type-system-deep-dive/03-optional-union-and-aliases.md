# 03 — Optional, Union, and Aliases

**The 60-second version:** Use `X | Y` for unions and `X | None` for nullable. Avoid the older `Union[X, Y]` and `Optional[X]` syntaxes — they still work but are dated. For named type aliases, use the `type` statement (Python 3.12+) — `type UserId = str`. The most common mistake: confusing "may be None" with "may be omitted from a function call."

---

## Union types: `X | Y`

```python
def f(value: int | str) -> str:
    return str(value)
```

Means: `value` is either an `int` or a `str`. The type checker requires you to handle both:

```python
def f(value: int | str) -> str:
    return str(value)    # str() works on both — fine

def g(value: int | str) -> int:
    return value + 1    # type error — str doesn't support `+` with int
```

To use the value as a specific type, you have to *narrow* it (file [`07-narrowing.md`](07-narrowing.md)):

```python
def g(value: int | str) -> int:
    if isinstance(value, int):
        return value + 1    # narrowed to int here
    return len(value)       # narrowed to str here
```

### `X | Y` vs `Union[X, Y]`

```python
# OLD (works, but dated)
from typing import Union

def f(value: Union[int, str]) -> str: ...

# NEW (Python 3.10+)
def f(value: int | str) -> str: ...
```

`X | Y` is the modern syntax. Both work; new code uses `|`.

### Multi-way unions

```python
def f(value: int | str | bytes | None) -> str: ...
```

`|` chains naturally. Same as `Union[int, str, bytes, None]` but reads better.

---

## Nullable: `X | None`

```python
def get_user(user_id: int) -> User | None:
    return db.get(user_id)    # may be None if not found

user = get_user(42)
print(user.name)    # type error — user might be None

if user is not None:
    print(user.name)    # narrowed to User; ok
```

`X | None` says "the value can be `X` or `None`." The type checker forces you to handle both.

### `X | None` vs `Optional[X]`

```python
# OLD (works, but dated)
from typing import Optional

def get(id: int) -> Optional[User]: ...

# NEW
def get(id: int) -> User | None: ...
```

`Optional[X]` and `X | None` are exactly equivalent. New code uses `X | None`.

### "Optional" doesn't mean "callers can omit it"

This is the most common misunderstanding. Two distinct concepts:

```python
def f(x: int | None) -> None:    # x is REQUIRED, may be None
def g(x: int | None = None) -> None:    # x is optional (defaults to None)
def h(x: int = 0) -> None:    # x is optional (defaults to 0; never None)
```

`X | None` describes the *type* of the parameter. The default value (or its absence) describes whether the *caller* can omit it.

Common (wrong) intuition: "`Optional[int]` means the parameter is optional." Wrong — it means the value can be None. Whether it's required is determined by whether you have a default.

```python
f()                    # type error — x is required
f(None)                # ok — None is a valid value
f(5)                   # ok

g()                    # ok — uses default None
g(None)                # ok
g(5)                   # ok
```

If you want both semantics — "may be omitted, defaults to None" — write `def f(x: int | None = None):`.

---

## Pattern: returning "value or None"

```python
def find_user(user_id: int) -> User | None:
    for user in users:
        if user.id == user_id:
            return user
    return None

# Caller pattern:
user = find_user(42)
if user is None:
    return "not found"
return user.name
```

The walrus operator (`:=`) shortens this:

```python
if (user := find_user(42)) is None:
    return "not found"
return user.name
```

Or:

```python
if user := find_user(42):    # Note: this is False for falsy User instances too!
    return user.name
return "not found"
```

The bare `if user:` form is *almost always wrong* — it treats `None` and "falsy User" the same. Always `is not None`. (This applies any time the value can be falsy: `0`, `""`, `[]` are all valid non-None values.)

---

## Type aliases

When the same type signature is repeated, give it a name:

```python
# Without alias:
def find_user(id: int) -> dict[str, str | int | bool] | None: ...
def update_user(id: int, data: dict[str, str | int | bool]) -> dict[str, str | int | bool]: ...

# With alias:
type UserDict = dict[str, str | int | bool]    # Python 3.12+

def find_user(id: int) -> UserDict | None: ...
def update_user(id: int, data: UserDict) -> UserDict: ...
```

### The `type` statement (Python 3.12+, PEP 695)

```python
type UserId = int
type UserDict = dict[str, str | int | bool]
type Result[T] = T | Exception    # generic alias
```

`type X = ...` declares a *type alias*. Things to know:
- It's a real statement, not an assignment.
- The right-hand side is *lazily evaluated* — forward references work without strings.
- Pyright and mypy both support it.

The lazy evaluation matters:

```python
type Tree = list[Tree | int]    # works — Tree is referenced before defined
```

Without lazy evaluation (pre-3.12), this would fail because `Tree` isn't defined when the right-hand side runs.

### The older syntax: `TypeAlias` and bare assignment

```python
# Bare assignment (works, but ambiguous)
UserDict = dict[str, str | int | bool]

# TypeAlias (Python 3.10+, explicit)
from typing import TypeAlias
UserDict: TypeAlias = dict[str, str | int | bool]
```

Both still work. The `type` statement is preferred in 3.12+ — it's clearer (no `: TypeAlias` boilerplate) and supports generics naturally.

### Generic type aliases

```python
type Page[T] = list[T] | None    # PEP 695 syntax
type Result[T, E] = T | E

def fetch_page() -> Page[User]: ...
def safe_divide() -> Result[float, ZeroDivisionError]: ...
```

Generic aliases are great for repeating shapes — `Page[T]`, `Cached[T]`, `WithMetadata[T]`.

---

## When to use a type alias vs a class

If the alias has *behavior* (methods), it should be a class:

```python
type EmailAddress = str                          # alias — just a string, no methods
class EmailAddress(str):                         # class — behaves like str, can add methods
    def domain(self) -> str: return self.split("@")[1]
```

Aliases are for "this is a name for this type." Classes are for "this is a thing with methods."

### `NewType` for distinct names

For types that are *distinct* even if they share a representation:

```python
from typing import NewType

UserId = NewType("UserId", int)
DoctorId = NewType("DoctorId", int)

def get_user(uid: UserId) -> User: ...

uid = UserId(42)
get_user(uid)             # ok
get_user(42)              # type error — int is not UserId
get_user(DoctorId(1))     # type error — DoctorId is not UserId
```

`NewType` creates a *distinct* type for the checker — a "tag" that prevents mixing IDs of different domains. At runtime it's just `int`. Useful when you want strong distinction without a real subclass.

When to use which:
- **`type X = Y`**: same type, different name. (Documentation alias.)
- **`NewType("X", Y)`**: distinct type, same representation. (Distinct concepts that happen to share a primitive.)
- **`class X(Y):`**: distinct type with possibly extra behavior. (Real subclass.)

---

## Discriminated unions (briefly)

For unions where the cases are distinguished by a discriminator field:

```python
from typing import Literal

class TextEvent:
    kind: Literal["text"]
    body: str

class ImageEvent:
    kind: Literal["image"]
    url: str

Event = TextEvent | ImageEvent

def render(event: Event) -> str:
    match event.kind:
        case "text":
            return event.body    # narrowed to TextEvent
        case "image":
            return f"<img src={event.url}>"    # narrowed to ImageEvent
```

The `kind` field's `Literal` type lets the type checker narrow inside `match` / `if`. This is the canonical Python pattern for tagged unions.

For deeper coverage (especially with Pydantic), see [`../pydantic-deep-dive/03-types-deep.md`](../pydantic-deep-dive/03-types-deep.md).

---

## Common patterns

### Result types

```python
type Result[T, E: Exception] = T | E    # 3.12+ generic alias

def divide(a: float, b: float) -> Result[float, ZeroDivisionError]:
    if b == 0:
        return ZeroDivisionError("can't divide by zero")
    return a / b

result = divide(10, 0)
if isinstance(result, ZeroDivisionError):
    print(f"error: {result}")
else:
    print(f"result: {result}")
```

A "result" type — return either a success value or an error. Less ceremony than exceptions for known failure modes.

### Loading optional config

```python
def load_setting(key: str, default: str | None = None) -> str | None:
    value = os.environ.get(key)
    if value is None:
        return default
    return value
```

Returns `str | None` — the caller has to handle the missing case.

### Cached value or compute

```python
def get_user(id: int, cache: dict[int, User]) -> User:
    if (cached := cache.get(id)) is not None:
        return cached
    user = fetch_from_db(id)
    cache[id] = user
    return user
```

The `:=` walrus combined with `is not None` is a clean pattern.

---

## Common pitfalls

### `if x:` for nullable values

```python
def f(x: int | None) -> int:
    if x:    # WRONG — fails for 0!
        return x + 1
    return 0
```

`0` is a valid `int` but falsy. Use `if x is not None:`:

```python
def f(x: int | None) -> int:
    if x is not None:
        return x + 1
    return 0
```

This is Python's most common type-related bug. Always `is not None` for nullable primitives.

### `or` for fallbacks on nullable

```python
def f(x: int | None) -> int:
    return x or 0    # x or 0 returns 0 if x is 0 — same problem
```

Use the explicit form:

```python
def f(x: int | None) -> int:
    return x if x is not None else 0
```

For non-falsy types (e.g., custom objects), `x or default` is fine.

### Forgetting `Optional[X]` is required

```python
def book(start: datetime | None) -> None: ...

book()    # type error — start is required
```

If you want optional-with-default-None: `def book(start: datetime | None = None):`.

### Confusing `list[X | None]` and `list[X] | None`

```python
a: list[int | None]    # a list whose elements can be int or None
b: list[int] | None    # an int list, or None
```

Different things. The parens / placement of `| None` matter.

### Not narrowing before use

```python
def f(x: int | str) -> int:
    return x + 1    # type error
```

Either narrow (with `isinstance`) or write a function that's polymorphic enough.

### Mixing `Optional`, `Union`, `X | Y`, `X | None` inconsistently

Pick one style — `X | Y` and `X | None` for new code — and stick to it. A codebase with `Optional[Union[int, str]]` next to `int | str | None` is harder to read.

### Old-style `TypeAlias` with no value

```python
from typing import TypeAlias
UserDict: TypeAlias    # error — no value
```

`TypeAlias` requires a value: `UserDict: TypeAlias = dict[str, str]`. New code uses the `type` statement, which doesn't have this trap.

---

## Migration from old syntax

If you're updating a codebase, the mechanical changes:

| Old | New |
|-----|-----|
| `Optional[X]` | `X \| None` |
| `Union[X, Y]` | `X \| Y` |
| `Union[X, Y, None]` | `X \| Y \| None` |
| `MyAlias: TypeAlias = ...` | `type MyAlias = ...` (3.12+) |
| `MyAlias = ...` (bare assignment) | `type MyAlias = ...` (3.12+) |

For projects supporting older Python (3.10 or 3.11), the old syntax still works. For 3.12+, prefer the new.

You can use `from __future__ import annotations` to use modern syntax (`X | Y`) on Python 3.9+, since annotations become strings — but `X | Y` at runtime still requires 3.10+.

---

## A worked example pulling it together

```python
from typing import Literal
from datetime import datetime

# Type aliases
type UserId = int
type Email = str

# Discriminated union
class EmailNotification:
    kind: Literal["email"]
    recipient: Email
    subject: str

class SMSNotification:
    kind: Literal["sms"]
    phone: str
    message: str

class PushNotification:
    kind: Literal["push"]
    device_token: str
    title: str
    body: str

type Notification = EmailNotification | SMSNotification | PushNotification

# Functions returning union or nullable
def find_user(id: UserId) -> tuple[User, datetime] | None:
    """Returns (user, last_seen) or None if not found."""
    ...

def latest_notification(user: User) -> Notification | None:
    """Returns the most recent notification, or None if none."""
    ...

# Function dispatching on the discriminator
def render(notification: Notification) -> str:
    match notification.kind:
        case "email":
            return f"📧 {notification.subject} → {notification.recipient}"
        case "sms":
            return f"📱 {notification.message} → {notification.phone}"
        case "push":
            return f"🔔 {notification.title}: {notification.body}"
```

What's idiomatic here:
- **Type aliases** for `UserId` and `Email` — adds readability without runtime overhead.
- **`X | None`** for nullable returns.
- **Discriminated union** with `Literal` discriminators — the type checker narrows inside `match`.
- **`type` statement** for the alias — 3.12+ idiom.

---

## Interview-ready checklist

- [ ] You use `X | Y` and `X | None` (not `Union` or `Optional`).
- [ ] You know "Optional" describes nullability, not callable-omission.
- [ ] You use `type X = ...` for aliases (3.12+).
- [ ] You can write a discriminated union with `Literal` discriminators.
- [ ] You use `is not None` (not `if x:`) for nullable checks.
- [ ] You know `NewType` for distinct-but-same-representation types.
- [ ] You can convert `Optional[Union[X, Y]]` to `X | Y | None`.

---

**Next up:** [`04-generics.md`](04-generics.md) — `TypeVar`, the new PEP 695 syntax, `Self`, and variance.
