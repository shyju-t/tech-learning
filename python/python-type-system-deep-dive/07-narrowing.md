# 07 — Type Narrowing

**The 60-second version:** Narrowing is the process where the type checker refines a value's type based on a condition. `isinstance(x, T)` narrows `x` to `T` inside the `if` branch. For custom narrowing functions, **`TypeIs`** (3.13+, PEP 742) is the modern primitive — narrows in both branches symmetrically. **`TypeGuard`** (3.10+) is the older version that only narrows in the `if` branch.

---

## What narrowing means

```python
def f(x: int | str) -> str:
    if isinstance(x, int):
        return str(x + 1)    # x is narrowed to int here
    return x.upper()         # x is narrowed to str here
```

The type checker sees `int | str`, and based on the `isinstance` check, *narrows* to one branch's type in each branch. This is what makes union types usable.

Narrowing is the unsung hero of Python's type system. Without it, every union access requires `cast(int, x)` boilerplate. With it, code reads as if you're using untyped Python — but with full safety.

---

## Built-in narrowing patterns

### `isinstance`

```python
def f(x: int | str) -> str:
    if isinstance(x, int):
        return str(x + 1)        # x: int
    else:
        return x.upper()          # x: str
```

The most common form. Works for unions, classes, and even Protocols (with `@runtime_checkable`).

### `is`

```python
def f(x: int | None) -> int:
    if x is None:
        return 0
    return x + 1    # x: int
```

`is` and `is not` narrow when the right side is a singleton — `None`, `True`, `False`. The most common case is `is None` / `is not None`.

### `==` / `!=` with literals

```python
from typing import Literal

def f(direction: Literal["left", "right", "up", "down"]) -> int:
    if direction == "left":
        return -1    # direction: Literal["left"]
    elif direction == "right":
        return 1
    else:
        return 0     # direction: Literal["up", "down"]
```

Equality with literals narrows. Useful with discriminated unions.

### `match` statements

```python
def f(x: int | str | None) -> str:
    match x:
        case None:
            return "none"
        case int():
            return f"int: {x}"     # x: int
        case str():
            return f"str: {x}"     # x: str
```

`match` narrows in each `case` arm. The most powerful narrowing tool for nested patterns.

### `assert` and `if not ... raise`

```python
def f(x: int | None) -> int:
    assert x is not None
    return x + 1    # x: int (assertion narrowed)

def g(x: int | None) -> int:
    if x is None:
        raise ValueError()
    return x + 1    # x: int (after the early return)
```

Both work. The `assert` form is concise but disappears under `python -O`; the explicit raise is robust to optimization flags. Use the explicit form for non-test code.

### `getattr` / `hasattr`

```python
def f(x: object) -> str:
    if hasattr(x, "name"):
        return x.name    # type checker may narrow x.name to be accessible
    return "anonymous"
```

`hasattr` narrowing is supported by some checkers but inconsistent. Don't rely on it for safety; prefer `isinstance` against a Protocol.

---

## `TypeGuard` (3.10+)

A *user-defined* narrowing function — for cases where you have your own runtime check that the type checker should trust.

```python
from typing import TypeGuard

def is_string_list(items: list[object]) -> TypeGuard[list[str]]:
    return all(isinstance(item, str) for item in items)

def process(items: list[object]) -> list[str]:
    if is_string_list(items):
        return [s.upper() for s in items]    # items: list[str]
    return []
```

`TypeGuard[T]` says "if this function returns True, the argument is a `T`."

The catch: **`TypeGuard` only narrows in the `if` branch.** In the `else` branch, the type is unchanged.

```python
def is_string_list(items: list[object]) -> TypeGuard[list[str]]: ...

def process(items: list[object]):
    if is_string_list(items):
        # items: list[str]
        ...
    else:
        # items: list[object] — NOT narrowed!
        ...
```

This is asymmetric narrowing. Useful when "True means narrow," "False" means "we don't know."

---

## `TypeIs` (3.13+, PEP 742)

The successor to `TypeGuard`, with **symmetric narrowing**:

```python
from typing import TypeIs    # 3.13+

def is_string(x: object) -> TypeIs[str]:
    return isinstance(x, str)

def process(x: int | str):
    if is_string(x):
        return x.upper()    # x: str
    else:
        return x + 1         # x: int — narrowed in the else branch too!
```

`TypeIs[T]` says "this function returns True if and only if the argument is a `T`." The type checker can narrow in *both* branches:
- True branch: `x` is `T`.
- False branch: `x` is whatever it was, minus `T`.

This makes `TypeIs` the better tool when your check is *exact*. `TypeGuard` is for checks that are "True implies T, False is unclear."

### When to use `TypeIs` vs `TypeGuard`

| Behavior | Use |
|----------|-----|
| Returns True if and only if argument is T | `TypeIs[T]` |
| Returns True implies T; False is ambiguous | `TypeGuard[T]` |
| Returns True implies "narrowing-T" (e.g., a more refined type) | `TypeGuard[T]` |

In practice, **prefer `TypeIs` when possible** — it's more useful (narrowing both branches). Use `TypeGuard` only for checks that don't perfectly correspond to "is the type T."

### `TypeIs` for custom narrowing

```python
from typing import TypeIs

def is_positive(x: int) -> TypeIs[int]:    # narrows int → int (well, no-op)
    return x > 0
```

Hmm — `TypeIs[int]` here doesn't really narrow. To narrow to a sub-type, you need to define one:

```python
from typing import NewType, TypeIs

PositiveInt = NewType("PositiveInt", int)

def is_positive(x: int) -> TypeIs[PositiveInt]:
    return x > 0

def f(x: int) -> int:
    if is_positive(x):
        # x: PositiveInt
        return x * 2
    return 0
```

`NewType` gives a distinct type that the narrower can refine to. This is a powerful pattern for "validated values."

---

## Narrowing with discriminated unions

The `match` + `Literal` discriminator pattern:

```python
from typing import Literal

class Click:
    type: Literal["click"]
    x: int
    y: int

class Key:
    type: Literal["key"]
    key: str

Event = Click | Key

def handle(event: Event) -> None:
    match event.type:
        case "click":
            print(f"clicked at {event.x}, {event.y}")    # event: Click
        case "key":
            print(f"pressed {event.key}")                 # event: Key
```

The type checker narrows based on the literal discriminator. This is the cleanest way to handle "events" / "messages" / "commands."

For Pydantic-based discriminated unions, see [`../pydantic-deep-dive/03-types-deep.md`](../pydantic-deep-dive/03-types-deep.md).

---

## Exhaustiveness checking

When you switch on a closed set (Literal, Enum, sealed class), the type checker can verify you handled every case:

```python
from typing import Literal, Never

def assert_never(value: Never) -> Never:
    raise AssertionError(f"unexpected: {value}")

def handle(direction: Literal["left", "right", "up", "down"]) -> int:
    match direction:
        case "left":
            return -1
        case "right":
            return 1
        case "up":
            return 2
        case "down":
            return -2
        case _:
            assert_never(direction)    # if a new direction is added, type checker complains here
```

The trick: at the point where `_` is reached, the type checker has narrowed `direction` to "all the cases I haven't handled." If you've handled everything, that type is `Never` (no values possible). `assert_never(direction)` accepts `Never`, so it type-checks. If a new case is added to the union, `direction` is no longer `Never` at that point, and the type checker errors.

This is a *huge* maintenance win — adding a new variant becomes a compile error at every dispatch site you forgot to update.

---

## Narrowing with `getattr` / `hasattr`

```python
def f(x: object) -> str:
    if hasattr(x, "name"):
        return x.name    # may or may not narrow, depending on checker
```

Mypy and pyright handle `hasattr` differently. Mypy typically doesn't narrow; pyright sometimes does. Don't rely on it.

The robust pattern is `isinstance` against a Protocol:

```python
class HasName(Protocol):
    name: str

def f(x: object) -> str:
    if isinstance(x, HasName):    # requires @runtime_checkable
        return x.name
    return "anonymous"
```

---

## `cast` — when narrowing isn't possible

```python
from typing import cast

def get_user_id() -> object:
    return some_external_lookup()

x = cast(int, get_user_id())    # tell the checker "trust me, it's int"
```

`cast(T, value)` is "I assert this is of type `T`." It's a lie if you're wrong — the type checker accepts your claim without verification.

Use `cast` when:
- You know the type but the checker can't infer it.
- You're working with `Any` and need to reintroduce typing.
- A library function returns an over-broad type.

Use sparingly. Each `cast` is a *promise* that you're keeping.

---

## A worked example: parsing nested data

```python
from typing import Any, TypeIs

def is_user_dict(x: Any) -> TypeIs[dict[str, str | int]]:
    return (
        isinstance(x, dict)
        and isinstance(x.get("id"), int)
        and isinstance(x.get("name"), str)
    )

def parse_user(raw: Any) -> User:
    if not is_user_dict(raw):
        raise ValueError("not a user dict")
    # raw: dict[str, str | int]
    return User(id=raw["id"], name=raw["name"])
```

`TypeIs` lets you write a custom check, and the checker trusts it. Useful for incremental hardening — you can write narrowing helpers once and reuse them everywhere.

---

## Common pitfalls

### Narrowing inside lambdas / nested closures

```python
def f(x: int | None) -> int:
    if x is None:
        x = 0    # narrowed
    
    def helper() -> int:
        return x + 1    # might still be int | None inside the closure
```

Type narrowing typically doesn't propagate into nested function closures. Save to a local variable in the enclosing scope before defining the closure.

### Using `is True` / `is False`

```python
def f(x: bool) -> int:
    if x is True:    # narrows to Literal[True]
        return 1
    return 0
```

Works, but `if x:` is idiomatic for booleans. Reach for `is True` / `is False` only when distinguishing booleans from other values matters.

### `isinstance` with parameterized generics

```python
isinstance([1, 2, 3], list[int])    # TypeError at runtime!
isinstance([1, 2, 3], list)         # OK
```

Runtime `isinstance` doesn't support generic parameters. Use a `TypeIs` function for the deeper check:

```python
def is_int_list(x: object) -> TypeIs[list[int]]:
    return isinstance(x, list) and all(isinstance(i, int) for i in x)
```

### `TypeGuard` not narrowing in `else`

```python
def is_str(x: object) -> TypeGuard[str]:
    return isinstance(x, str)

def f(x: int | str) -> None:
    if is_str(x):
        x.upper()    # x: str
    else:
        x.bit_count()    # type error — x is still int | str in the else branch with TypeGuard!
```

Switch to `TypeIs` for symmetric narrowing.

### Narrowing dies after a function call

```python
def f(x: int | None) -> int:
    if x is None:
        return 0
    do_something()    # if this could mutate x... but x is a local
    return x + 1    # still narrowed — x is local
```

For local variables, narrowing usually persists. For attributes:

```python
def f(self) -> int:
    if self.value is None:
        return 0
    do_something()    # could call back and modify self.value!
    return self.value + 1    # may not be narrowed — self.value could change
```

Type checkers are conservative about attributes. Save to a local:

```python
def f(self) -> int:
    value = self.value
    if value is None:
        return 0
    do_something()
    return value + 1    # value is local, narrowing persists
```

### Forgetting to check before access

```python
def f(items: list[int | None]) -> int:
    return sum(items)    # type error — None doesn't sum
```

Filter first:

```python
def f(items: list[int | None]) -> int:
    return sum(i for i in items if i is not None)
```

### Misuse of `cast`

```python
result = cast(User, response.json())    # what if json() returns something else?
```

`cast` is a static-only assertion. If wrong at runtime, the bug is silent. Pair with a real validator (Pydantic, manual check) when the data is untrusted.

---

## Interview-ready checklist

- [ ] You know `isinstance` narrows in `if` and `else` branches.
- [ ] You use `is None` / `is not None` for nullable narrowing.
- [ ] You can use `match` statements with `Literal` discriminators.
- [ ] You can write a `TypeIs` function for custom narrowing (3.13+).
- [ ] You know `TypeGuard` narrows only in the `if` branch.
- [ ] You can write exhaustiveness checks with `assert_never`.
- [ ] You don't rely on `hasattr` narrowing.
- [ ] You use `cast` sparingly, only when narrowing isn't possible.

---

**Next up:** [`08-callables-and-overloads.md`](08-callables-and-overloads.md) — `Callable`, `ParamSpec`, `Concatenate`, and `@overload`.
