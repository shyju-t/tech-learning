# 12 — Pitfalls and PEP Timeline

**The 60-second version:** This is the "things that bite" file plus the version-by-version timeline of typing PEPs. The timeline is the migration cheatsheet — when you hit older code, look up what year/version the surrounding patterns came from. The pitfalls list is the morning-of-interview refresh.

---

## The "things that bite" list

### 1. `Optional[X]` ≠ "may be omitted"

```python
def f(x: int | None) -> None: ...    # x is REQUIRED, may be None
def g(x: int | None = None) -> None: ...    # x is optional
```

The most common confusion. The type alone doesn't make a parameter optional — the *default* does.

### 2. `if x:` for nullable values that can be falsy

```python
def f(count: int | None) -> int:
    if count:    # WRONG — fails for 0
        return count + 1
    return 0
```

Use `if count is not None:`. Only the truly-non-None branch is safe.

### 3. Using `Optional` and `Union` instead of `|`

```python
# OLD (still works, dated)
from typing import Optional, Union
def f(x: Optional[Union[int, str]]) -> str: ...

# NEW
def f(x: int | str | None) -> str: ...
```

Modern code uses `|`. The `typing.Optional` and `typing.Union` are legacy.

### 4. `typing.List`, `typing.Dict`, etc.

```python
# OLD (works, dated)
from typing import List, Dict
def f(x: List[int]) -> Dict[str, int]: ...

# NEW
def f(x: list[int]) -> dict[str, int]: ...
```

Lowercase built-in generics work since 3.9.

### 5. `typing.Iterable`, `typing.Mapping`, etc.

```python
# OLD (works, dated)
from typing import Iterable, Mapping

# NEW
from collections.abc import Iterable, Mapping
```

Same names, different module. Modern code imports from `collections.abc`.

### 6. Forgetting `Generic[T]` (legacy syntax) or PEP 695

```python
# Pre-3.12:
from typing import TypeVar, Generic
T = TypeVar("T")
class Page(Generic[T]):    # need Generic[T] in bases
    ...

# 3.12+:
class Page[T]:    # no Generic; use PEP 695 syntax
    ...
```

In modern code, the PEP 695 form is cleaner. Don't forget to drop `Generic[T]` if you migrate.

### 7. `Self` for "returns this class"

```python
class Counter:
    def add(self, n: int) -> "Counter":    # subclass loses specificity
        ...
    def add(self, n: int) -> Self:    # 3.11+, modern
        ...
```

For fluent APIs, `__enter__`, `from_dict`, etc. — always `Self`.

### 8. `list[T]` is invariant; `Sequence[T]` is covariant

```python
def f(animals: list[Animal]) -> None: ...

dogs: list[Dog] = [Dog()]
f(dogs)    # type error — list is invariant

def g(animals: Sequence[Animal]) -> None: ...
g(dogs)    # ok — Sequence is covariant
```

For read-only parameters, prefer `Sequence`. For mutable, `list` or `MutableSequence`.

### 9. Forgetting `@override` on overrides (3.12+)

```python
class Base:
    def f(self) -> None: ...

class Child(Base):
    @override    # 3.12+
    def f(self) -> None: ...
```

`@override` catches renames in the parent. Use it on every intentional override.

### 10. `Literal` not narrowing

```python
from typing import Literal

def f(direction: Literal["left", "right"]) -> int:
    d = direction
    if d == "left":
        return -1
    return 1    # checker correctly narrows d here
```

`Literal` types narrow with `==`. Useful for discriminator fields.

### 11. `Annotated[T, ...]` ignored by type checker

```python
UserId = Annotated[int, "user id"]
f(uid: UserId)
f(123)    # ok — Annotated[int, ...] is just int for type-check
```

`Annotated` is metadata for libraries (Pydantic, FastAPI). The type checker sees only `int`. Don't expect runtime enforcement from `Annotated` alone.

### 12. `NewType` doesn't enforce at runtime

```python
UserId = NewType("UserId", int)

def f(uid: UserId) -> None: ...

f(UserId(42))    # ok
f(42)            # type error
```

`NewType` is a static-only distinction. At runtime, `UserId(42)` is just `42`. The type checker gives you the safety; the runtime doesn't.

### 13. `cast` is a static lie

```python
from typing import cast

x = cast(User, get_thing())    # tell checker "trust me"
```

`cast` doesn't validate. If the cast is wrong, you have a silent bug. Use sparingly.

### 14. `Any` propagates

```python
def f(x: Any) -> None:
    y = x.something()    # y: Any
    z = y.something_else()    # z: Any (still!)
```

Every operation on `Any` produces `Any`. Avoid `Any` unless really necessary.

### 15. `object` is restrictive but safe

```python
def f(x: object) -> str:
    return repr(x)    # only methods on `object` are usable
    return x.upper()  # error — object doesn't have upper()
```

For "I accept anything but I'll narrow," use `object` (you must narrow before doing anything specific). Beats `Any` because the checker forces narrowing.

### 16. `dict[X, Y]` for known keys is clunky

```python
config: dict[str, str] = {"host": "localhost", "port": "8080"}    # values are str, even when they should be int
```

Use a `TypedDict` or Pydantic model when keys are known. Reserve `dict[K, V]` for truly homogeneous mappings.

### 17. Forgetting `from __future__ import annotations` for forward refs (pre-3.14)

```python
class Tree:
    def add_child(self, child: Tree) -> None:    # error pre-3.14 without __future__
        ...
```

Either add `from __future__ import annotations`, quote the reference (`"Tree"`), or use Python 3.14+.

### 18. `TypeGuard` only narrows in `if` branch

```python
def is_str(x: object) -> TypeGuard[str]:
    return isinstance(x, str)

def f(x: int | str) -> None:
    if is_str(x):
        x.upper()    # ok, narrowed
    else:
        x.bit_count()    # error — x is still int | str!
```

For symmetric narrowing (3.13+), use `TypeIs[T]`.

### 19. Mixing `Protocol` and inheritance unintentionally

```python
class Speaker(Protocol):
    def speak(self) -> None: ...

class Dog(Speaker):    # Dog is also a Protocol now!
    def speak(self) -> None:
        print("woof")
```

Inheriting from a Protocol makes you a Protocol. Usually you want a regular class:

```python
class Dog:    # plain class — automatically satisfies Speaker structurally
    def speak(self) -> None:
        print("woof")
```

### 20. Forgetting to type `**kwargs`

```python
def f(**kwargs):    # kwargs: Any
    user_id = kwargs["user_id"]    # type: Any
```

Use `Unpack[TypedDict]` (3.12+):

```python
class Args(TypedDict):
    user_id: int

def f(**kwargs: Unpack[Args]) -> None:
    user_id = kwargs["user_id"]    # type: int
```

### 21. Per-attribute mutability and narrowing

```python
class A:
    x: int | None = None

def f(a: A) -> int:
    if a.x is not None:
        do_something()    # could call back and modify a.x!
        return a.x + 1    # a.x may not be narrowed anymore
```

Save to a local for stable narrowing:

```python
def f(a: A) -> int:
    x = a.x
    if x is not None:
        do_something()
        return x + 1    # local, narrowed
```

### 22. Confusion between `int | None = None` and required

```python
def f(x: int | None) -> None: ...    # required, may be None
def g(x: int | None = None) -> None: ...    # optional
```

These are different. Set the default explicitly when you mean optional.

---

## The version-by-version PEP timeline

A quick reference. Use this to date-tag patterns when reading old code.

### Python 3.5 (2015) — initial typing

- **PEP 484**: type hints in function signatures.
- **PEP 526** (3.6): variable annotations.
- The `typing` module introduced.

```python
from typing import List, Dict, Optional

def f(items: List[int], lookup: Dict[str, int], name: Optional[str] = None) -> int: ...
```

### Python 3.8 (2019)

- **PEP 544**: `Protocol` (structural typing).
- **PEP 586**: `Literal[X]`.
- **PEP 589**: `TypedDict`.
- **PEP 591**: `Final`, `@final`.

```python
from typing import Protocol, Literal, TypedDict, Final

class HasName(Protocol):
    name: str

def f(x: Literal["a", "b"]) -> None: ...

MAX: Final = 100

class User(TypedDict):
    id: int
    name: str
```

### Python 3.9 (2020) — built-in generics

- **PEP 585**: lowercase built-ins are generic. `list[int]` instead of `List[int]`.
- `Annotated[T, ...]` as a class.

```python
def f(x: list[int]) -> dict[str, int]: ...    # 3.9+
```

The `typing.List`, `typing.Dict`, etc. become deprecated aliases. They still work, but new code should use built-ins.

### Python 3.10 (2021) — union syntax + more

- **PEP 604**: `X | Y` union syntax.
- **PEP 612**: `ParamSpec`, `Concatenate`.
- **PEP 613**: `TypeAlias` annotation.
- **PEP 647**: `TypeGuard`.
- **PEP 634**: structural pattern matching (`match` statement).

```python
def f(x: int | str) -> str: ...                          # PEP 604
T = TypeVar("T"); P = ParamSpec("P")                     # PEP 612
def deco(fn: Callable[P, T]) -> Callable[P, T]: ...
type UserId = int                                         # NOT this; this is PEP 695 (3.12)
UserId: TypeAlias = int                                   # PEP 613 (3.10) — explicit TypeAlias
def is_str(x) -> TypeGuard[str]: return isinstance(x, str)  # PEP 647

match x:                                                 # PEP 634
    case (a, b):
        ...
```

### Python 3.11 (2022)

- **PEP 646**: `TypeVarTuple` (variadic generics).
- **PEP 655**: `Required`, `NotRequired` for TypedDict.
- **PEP 673**: `Self` type.
- **PEP 675**: `LiteralString`.
- **PEP 681**: `dataclass_transform`.
- **PEP 692**: TypedDict for `**kwargs` (actually 3.12, slight discrepancy in some references).

```python
from typing import Self, NotRequired, LiteralString

class Counter:
    def add(self, n: int) -> Self: ...    # PEP 673

class User(TypedDict):
    id: int
    name: str
    nickname: NotRequired[str]    # PEP 655
```

### Python 3.12 (2023) — major typing release

- **PEP 695**: new generic syntax. `def f[T](...)`, `class C[T]:`, `type X = ...`.
- **PEP 698**: `@override` decorator.
- **PEP 692**: `TypedDict` for `**kwargs` via `Unpack`.

```python
def f[T](x: list[T]) -> T: ...                  # PEP 695
type ItemList[T] = list[T] | None              # PEP 695

class Dog(Animal):
    @override                                    # PEP 698
    def speak(self) -> str: ...

def f(**kwargs: Unpack[Args]) -> None: ...      # PEP 692
```

### Python 3.13 (2024)

- **PEP 696**: type parameter defaults.
- **PEP 705**: `ReadOnly` for TypedDict.
- **PEP 742**: `TypeIs` (better narrowing).
- **PEP 702**: `@deprecated` decorator.

```python
from typing import TypeIs, ReadOnly

class Page[T = int]: ...                         # PEP 696

class User(TypedDict):
    id: ReadOnly[int]                            # PEP 705

def is_str(x) -> TypeIs[str]:                   # PEP 742
    return isinstance(x, str)

@deprecated("Use new_function instead")          # PEP 702
def old_function(): ...
```

### Python 3.14 (2025) — annotation runtime semantics

- **PEP 649**: lazy evaluation of annotations by default. No more `from __future__ import annotations` needed.

```python
class Tree:
    def add_child(self, child: Tree) -> None:    # works without __future__ in 3.14+
        ...
```

`__annotations__` no longer contains strings (or expressions evaluated eagerly) — they're lazy data descriptors that compute on demand.

---

## The "what to use when" cheatsheet

Quick reference for picking a feature:

| You want... | Use |
|-------------|-----|
| A union of two types | `X \| Y` (3.10+) |
| Nullable | `X \| None` |
| Closed set of values | `Literal["a", "b", "c"]` |
| Distinct type for an int / str | `NewType("UserId", int)` |
| Constant that can't be reassigned | `Final` |
| Class-level attribute | `ClassVar[T]` |
| Reusable type pattern | `type X = ...` (3.12+) |
| Generic function | `def f[T](...)` (3.12+) |
| Generic class | `class C[T]:` (3.12+) |
| Generic with default | `class C[T = int]:` (3.13+) |
| "Returns this class" | `Self` (3.11+) |
| Doesn't return | `Never` (3.11+) |
| Anything (escape hatch) | `Any` |
| Anything but I'll narrow | `object` |
| Dict with known keys | `TypedDict` |
| Optional dict key | `NotRequired[T]` (3.11+) |
| Read-only dict key | `ReadOnly[T]` (3.13+) |
| Structural shape | `Protocol` |
| Decorator preserving signature | `ParamSpec` + `@wraps` |
| Type narrowing function | `TypeIs[T]` (3.13+) or `TypeGuard[T]` (3.10+) |
| Override marker | `@override` (3.12+) |
| Carry metadata on a type | `Annotated[T, metadata]` |

---

## Things to never do

- **Never** use `Any` reflexively. Reach for `object` or a Protocol.
- **Never** quote forward references on 3.14+ (unnecessary).
- **Never** use `from typing import List, Dict, Optional` in new code (use lowercase built-ins + `|`).
- **Never** use `Union[X, Y]` in new code (use `X | Y`).
- **Never** rely on `Annotated[T, "rule"]` for runtime enforcement (it's metadata).
- **Never** treat `# type: ignore` as a permanent solution.
- **Never** ship code without running a type checker.
- **Never** use bare `Any` as a return type (use the actual type or a Protocol).

---

## Migration checklists

### From `typing` legacy syntax

```python
# OLD
from typing import List, Dict, Tuple, Set, Optional, Union, Iterable, Mapping, Sequence

# NEW
from collections.abc import Iterable, Mapping, Sequence
# (drop List, Dict, Tuple, Set, Optional, Union — use built-ins and |)
```

### From `Optional` and `Union`

| OLD | NEW |
|-----|-----|
| `Optional[int]` | `int \| None` |
| `Union[int, str]` | `int \| str` |
| `Optional[Union[int, str]]` | `int \| str \| None` |

### From legacy `TypeVar` to PEP 695

```python
# OLD
from typing import TypeVar, Generic
T = TypeVar("T")

class Page(Generic[T]):
    def __init__(self, items: list[T]): ...

def first(items: list[T]) -> T: ...

# NEW
class Page[T]:
    def __init__(self, items: list[T]): ...

def first[T](items: list[T]) -> T: ...
```

### From TypeGuard to TypeIs

```python
# OLD (works, less useful)
def is_str(x: object) -> TypeGuard[str]:
    return isinstance(x, str)

# NEW (3.13+, narrows symmetrically)
def is_str(x: object) -> TypeIs[str]:
    return isinstance(x, str)
```

If your check is exact ("returns True iff x is T"), TypeIs is better. TypeGuard is for cases where True implies T but False is ambiguous.

---

## A real-world migration example

Old code:

```python
from typing import Optional, Union, List, Dict, TypeVar, Generic
from typing_extensions import override    # was needed pre-3.12

T = TypeVar("T")

class Container(Generic[T]):
    def __init__(self, items: List[T]):
        self._items = items

    @override
    def __repr__(self) -> str:
        return f"Container({self._items})"

    def first(self) -> Optional[T]:
        return self._items[0] if self._items else None

    def find(self, predicate) -> Optional[T]: ...


def process(items: Union[List[int], List[str]]) -> Dict[str, int]:
    return {}
```

Modernized:

```python
from typing import override
from collections.abc import Callable

class Container[T]:
    def __init__(self, items: list[T]):
        self._items = items

    @override
    def __repr__(self) -> str:
        return f"Container({self._items})"

    def first(self) -> T | None:
        return self._items[0] if self._items else None

    def find(self, predicate: Callable[[T], bool]) -> T | None: ...


def process(items: list[int] | list[str]) -> dict[str, int]:
    return {}
```

Changes:
- `Optional[X]` → `X | None`.
- `Union[X, Y]` → `X | Y`.
- `List[X]` → `list[X]`, `Dict[K, V]` → `dict[K, V]`.
- `class Container(Generic[T])` + `T = TypeVar("T")` → `class Container[T]`.
- `from typing_extensions import override` → `from typing import override` (3.12+).
- `predicate` got a real type (`Callable[[T], bool]`) — was implicit `Any`.

The migrated code is shorter, clearer, and uses modern semantics throughout.

---

## A quick "is this code modern?" smell test

Things that mark code as 2024+ vs older:

- ✓ `X | Y` instead of `Union[X, Y]`.
- ✓ `X | None` instead of `Optional[X]`.
- ✓ `list[int]`, `dict[K, V]` instead of `List[int]`, `Dict[K, V]`.
- ✓ `from collections.abc import Sequence` instead of `from typing import Sequence`.
- ✓ `def f[T](...)` (PEP 695) instead of `def f(x: T) -> T:` with module-level `TypeVar`.
- ✓ `Self` instead of `"ClassName"`.
- ✓ `@override` on overrides.
- ✓ `TypeIs` instead of `TypeGuard` (3.13+).
- ✓ No `from __future__ import annotations` (3.14+).

If you're seeing legacy patterns in 2026 code, suggest a sweep.

---

## Wrap-up

You've now seen Python's type system from the mental model through tooling. The arc of the language has been *toward* full type safety: more features, less syntax, better narrowing, smarter checkers. In 2026, modern Python looks like statically-typed Python.

The next move from here: take a real codebase you've worked on, run pyright in strict mode, and see what surfaces. The errors are an audit of the codebase's clarity — places where types are too loose, places where logic is muddled, places where the abstraction is wrong. Type errors are often *design* errors waiting to be discovered.

Good luck.
