# 02 — Collections and Containers

**The 60-second version:** For variables and concrete types, use the built-in generics: `list[int]`, `dict[str, int]`, `tuple[int, ...]`, `set[str]`. For function *parameters* that accept any iterable shape, prefer the abstract types from `collections.abc`: `Sequence[int]`, `Mapping[str, int]`, `Iterable[int]`. The rule: **accept widely, return specifically.**

---

## Built-in generic syntax

Since Python 3.9, the built-in collections are generic:

```python
nums: list[int] = [1, 2, 3]
mapping: dict[str, int] = {"a": 1}
unique: set[str] = {"x", "y"}
pair: tuple[int, str] = (1, "a")
fixed_size: tuple[int, str, bool] = (1, "a", True)
variable: tuple[int, ...] = (1, 2, 3)    # any number of ints
```

Pre-3.9 you had to import from `typing`:

```python
# OLD (still works, but dated since 3.9)
from typing import List, Dict, Set, Tuple

nums: List[int] = [1, 2, 3]
```

**Don't write this in new code.** Use lowercase built-ins.

---

## Tuples

Tuples have two distinct shapes in the type system:

### Fixed-length tuples (heterogeneous)

```python
point: tuple[int, int] = (1, 2)
labeled_point: tuple[int, int, str] = (1, 2, "origin")
```

Each position has a specific type. The length is fixed — `(1, 2, 3)` won't satisfy `tuple[int, int]`.

### Variable-length tuples (homogeneous)

```python
many_ints: tuple[int, ...] = (1, 2, 3, 4)
```

The `...` (ellipsis literal) means "any number of `int` items." Functionally similar to `list[int]` but immutable.

### When to use tuple vs list

- **`tuple[T, ...]`**: when the data is naturally immutable (coordinates, ranges, fixed-size buffers).
- **`list[T]`**: when items will be mutated (added, removed, reordered).
- **`tuple[T1, T2, ...]` (fixed)**: when you'd otherwise reach for a small "record" but don't need a class. (Or use a `NamedTuple` / dataclass for clarity.)

### NamedTuple

For tuples with named fields:

```python
from typing import NamedTuple

class Point(NamedTuple):
    x: int
    y: int

p = Point(1, 2)
p.x        # 1
p[0]       # 1 — also works; it's still a tuple
```

`NamedTuple` is a tuple at runtime — supports indexing, unpacking, equality. Useful when you want a tuple shape with named fields. For most cases, a `@dataclass(frozen=True, slots=True)` is more flexible.

---

## Dicts

```python
mapping: dict[str, int] = {"a": 1, "b": 2}
nested: dict[str, list[int]] = {"a": [1, 2]}
```

Both keys and values are uniformly typed. For dicts where *keys* are different shapes (heterogeneous), reach for `TypedDict` (see [`06-typed-dicts.md`](06-typed-dicts.md)) — that's the structural alternative.

### `defaultdict`, `OrderedDict`, `Counter`

```python
from collections import defaultdict, OrderedDict, Counter

d: defaultdict[str, list[int]] = defaultdict(list)
o: OrderedDict[str, int] = OrderedDict()
c: Counter[str] = Counter()
```

These are subclasses of `dict` with their own generic parameters. Use them when their behavior matters; otherwise use `dict`.

---

## Sets and frozensets

```python
unique: set[str] = {"a", "b", "c"}
immutable: frozenset[int] = frozenset({1, 2, 3})
```

`frozenset` is hashable; useful for `dict` keys or `set` elements.

---

## The abstract types: `Sequence`, `Mapping`, `Iterable`, etc.

The single most-impactful type-system rule for clean Python:

> **Accept widely, return specifically.**

For function parameters, you usually want to accept *any* sequence or mapping, not just `list` or `dict`. The abstract types from `collections.abc` express that.

```python
from collections.abc import Sequence, Mapping, Iterable

def first(items: Sequence[int]) -> int | None:
    return items[0] if items else None

def lookup(table: Mapping[str, int], key: str) -> int | None:
    return table.get(key)

def total(numbers: Iterable[int]) -> int:
    return sum(numbers)
```

Why this matters:

```python
def first(items: list[int]) -> int | None:    # too restrictive
    ...

first((1, 2, 3))    # TYPE ERROR — tuple isn't a list
```

vs:

```python
def first(items: Sequence[int]) -> int | None:    # accepts list, tuple, str, etc.
    ...

first([1, 2, 3])    # ok
first((1, 2, 3))    # ok
first("abc")        # ok — str is a Sequence
```

For *return* types, prefer concrete types so callers know what they can do:

```python
def get_users() -> list[User]:    # caller can mutate
    ...

def get_users() -> Sequence[User]:    # caller can only read — also fine, more restrictive
    ...
```

The choice depends on whether you want callers to be able to mutate.

---

## The hierarchy of abstract types

A simplified inheritance tree (from `collections.abc`):

```
Iterable[T]
  └── Iterator[T]
       └── Reversible[T]

Iterable[T]
  └── Container[T]    (supports `in`)
       └── Collection[T]
            ├── Sequence[T]    (indexed, ordered)
            │    └── MutableSequence[T]    (e.g., list)
            ├── Set[T]    (no order, no duplicates)
            │    └── MutableSet[T]    (e.g., set)
            └── Mapping[K, V]    (key-value)
                 └── MutableMapping[K, V]    (e.g., dict)
```

Quick reference for picking the right one:

| Want to support... | Use |
|--------------------|-----|
| Anything you can iterate once (generators, files, etc.) | `Iterable[T]` |
| Anything you can iterate multiple times | `Collection[T]` (or `Iterable[T]` and accept that you can't) |
| Indexed access (`x[0]`, `len(x)`, slicing) | `Sequence[T]` |
| Indexed access + mutation (`x[0] = v`, `append`) | `MutableSequence[T]` (rarely; usually just `list[T]`) |
| Membership test (`x in s`) without order | `Set[T]` |
| Key-value lookup (`x[k]`) read-only | `Mapping[K, V]` |
| Key-value with mutation | `MutableMapping[K, V]` (or `dict[K, V]`) |
| Anything bytes-like (bytes, bytearray, memoryview) | `Buffer` (3.12+) |

### `collections.abc` vs `typing`

In modern Python, the abstract types live in `collections.abc`:

```python
from collections.abc import Sequence, Mapping, Iterable
```

The `typing` module also re-exports them, but those are *deprecated aliases* now. Use `collections.abc`.

```python
# OLD (works, but deprecated)
from typing import Sequence, Iterable

# NEW
from collections.abc import Sequence, Iterable
```

(The exception: `typing.Optional` and `typing.Any` are still in `typing` because they're typing-specific, not collection-specific.)

---

## Iterators vs iterables

```python
from collections.abc import Iterable, Iterator

def numbers() -> Iterator[int]:    # function returns an iterator
    yield 1
    yield 2

def consume(items: Iterable[int]) -> int:    # accepts iterables
    return sum(items)

consume(numbers())    # ok — iterators are iterables
consume([1, 2])       # ok — lists are iterables
consume("abc")        # type error — str is Iterable[str], not Iterable[int]
```

The distinction:
- **`Iterable[T]`**: anything with `__iter__` returning an `Iterator[T]`. Lists, tuples, sets, dicts, generators.
- **`Iterator[T]`**: has `__iter__` (returns self) and `__next__`. Specifically the *iteration protocol* — once exhausted, done.

Generators are iterators. `iter(my_list)` gives you an iterator over the list.

When typing a generator function:

```python
from collections.abc import Iterator

def squares(n: int) -> Iterator[int]:
    for i in range(n):
        yield i ** 2
```

You *can* use `Iterable[int]` here (an iterator is an iterable), but `Iterator[int]` is more precise.

For an `async` generator:

```python
from collections.abc import AsyncIterator

async def stream_data() -> AsyncIterator[bytes]:
    async for chunk in source.read():
        yield chunk
```

---

## Generators with three type parameters

For generators that take values via `.send()` and have a return value (advanced):

```python
from collections.abc import Generator

def echo() -> Generator[int, str, bool]:
    """Yields ints, accepts strs via .send(), returns bool."""
    received = yield 1
    return len(received) > 0
```

`Generator[YieldType, SendType, ReturnType]`. Most generators don't use `.send()` and don't return anything meaningful — for those, `Iterator[YieldType]` is enough.

---

## A note on `Any` for collections

```python
def f(items: list) -> int:    # equivalent to list[Any]
    ...
```

`list` without a type parameter is `list[Any]`. The checker accepts anything inside. Almost always a mistake — be specific.

---

## `tuple[int, ...]` vs `Sequence[int]` vs `list[int]` for parameters

A common point of confusion. When you have a function that doesn't mutate the input:

```python
def total(values: list[int]) -> int:    # too restrictive
    return sum(values)

def total(values: tuple[int, ...]) -> int:    # also restrictive
    return sum(values)

def total(values: Sequence[int]) -> int:    # accepts list, tuple, range, str-like
    return sum(values)

def total(values: Iterable[int]) -> int:    # also accepts generators, sets
    return sum(values)
```

For pure read-only consumption: `Iterable[int]`.
For random access (`values[5]`, `len(values)`): `Sequence[int]`.
For mutation: `list[int]` or `MutableSequence[int]`.

Use the loosest type that supports your operation. Callers with any compatible input can use the function.

---

## Frozen / immutable views

Sometimes you want to return a collection that the caller *cannot* mutate:

```python
from collections.abc import Sequence, Mapping

def get_users() -> Sequence[User]:    # caller sees an immutable view
    return self._users    # internally a list, but interface is read-only
```

The caller can read but can't `.append()`. (At runtime they could cast and mutate — but the static checker rejects mutation through this interface.)

For dicts, similarly:

```python
def get_config() -> Mapping[str, int]:
    return self._config
```

`Mapping[K, V]` doesn't have `__setitem__`; the type checker rejects assignment. Defensive style for "I'm exposing an internal collection."

---

## Annotated containers with constraints

For containers where you want runtime constraints (sizes, value ranges), use Pydantic — see [`../pydantic-deep-dive/01-models-and-fields.md`](../pydantic-deep-dive/01-models-and-fields.md). The type system alone doesn't have "list of at least 1 element" — that's a runtime constraint.

```python
from typing import Annotated
from pydantic import Field

NonEmptyList = Annotated[list[int], Field(min_length=1)]
```

The type checker sees `list[int]`; Pydantic enforces `min_length=1` at validation time. See [`09-special-forms.md`](09-special-forms.md) for the `Annotated` mechanism.

---

## A worked example: a small data-processing function

```python
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime

def aggregate_by_day(
    events: Iterable[Event],
    window_days: int = 30,
) -> Mapping[datetime, int]:
    """Count events per day. Accepts any iterable of events."""
    counts: dict[datetime, int] = {}
    for event in events:
        day = event.timestamp.replace(hour=0, minute=0, second=0, microsecond=0)
        counts[day] = counts.get(day, 0) + 1
    return counts

def top_n_days(
    counts: Mapping[datetime, int],
    n: int = 5,
) -> list[tuple[datetime, int]]:
    """Get the N busiest days, descending."""
    sorted_pairs = sorted(counts.items(), key=lambda x: x[1], reverse=True)
    return sorted_pairs[:n]
```

What's idiomatic:
- **`Iterable[Event]`** for the input — works with lists, generators, anything.
- **`Mapping[datetime, int]`** for the return type — read-only contract.
- **Internal `dict[datetime, int]`** for the actual computation.
- **`list[tuple[datetime, int]]`** as the return for `top_n_days` — concrete because we want the caller to be able to slice / mutate it.

The narrowing from `Iterable` → `dict` → `Mapping` is intentional. Each interface is exactly as wide as it needs to be.

---

## Common pitfalls

### Annotating with `list` when `Sequence` would do

```python
def first(items: list[int]) -> int | None:    # rejects tuples, ranges
```

Don't lock callers into `list` when they don't need it. Use `Sequence`.

### Annotating with `Iterable` when you need to iterate twice

```python
def f(items: Iterable[int]) -> tuple[int, int]:
    n = sum(1 for _ in items)    # consumes the iterable
    s = sum(items)               # iterates again — empty if it's a generator!
    return n, s
```

If your function iterates twice, accept `Sequence[int]` or `Collection[int]`. `Iterable` doesn't promise re-iteration (generators can't).

### Treating `dict` as `Mapping` in callers

```python
config: Mapping[str, int] = {"a": 1}
config["b"] = 2    # type error — Mapping is read-only
```

This is the *expected* behavior. If you want mutation, type as `dict[str, int]` or `MutableMapping[str, int]`.

### Forgetting that `tuple[int]` ≠ `tuple[int, ...]`

```python
x: tuple[int] = (1,)    # ONE int — fixed-size tuple of length 1
x: tuple[int, ...] = (1, 2, 3)    # any number of ints
```

The first is a one-element tuple; the second is a homogeneous variable-length tuple.

### Using `typing.List`, `typing.Dict`, etc. in new code

These work but are deprecated. Use lowercase built-ins. Pyright in strict mode warns; mypy doesn't (yet).

### Importing `Iterable`, `Mapping`, etc. from `typing`

```python
from typing import Iterable    # OLD
from collections.abc import Iterable    # NEW
```

The `typing` versions are deprecated aliases. Use `collections.abc`.

### Returning `Sequence` from a function that internally builds a list

This is fine — but mention to your reader (in the docstring) what they get. Many devs returning `Sequence` are signaling "don't mutate this" — make sure that's actually your intent.

---

## Interview-ready checklist

- [ ] You use lowercase built-ins (`list[int]`, not `List[int]`).
- [ ] You accept abstract types (`Sequence`, `Mapping`, `Iterable`) for parameters; return concrete types when the caller needs to mutate.
- [ ] You distinguish fixed-size vs variable-length tuples (`tuple[int, str]` vs `tuple[int, ...]`).
- [ ] You import from `collections.abc`, not `typing`, for abstract types.
- [ ] You can pick `Iterable` vs `Sequence` based on whether you need re-iteration.
- [ ] You use `Iterator[T]` for generators, `AsyncIterator[T]` for async.
- [ ] You know `Mapping` is read-only; `MutableMapping` allows mutation.

---

**Next up:** [`03-optional-union-and-aliases.md`](03-optional-union-and-aliases.md) — nullable types, unions, and type aliases.
