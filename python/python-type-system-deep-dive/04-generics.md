# 04 — Generics

**The 60-second version:** Python supports generics with the **PEP 695 syntax** (3.12+): `def first[T](items: list[T]) -> T:` and `class Page[T]:`. This is what to write in new code. The legacy syntax with `TypeVar` still works and is everywhere in older code. Use `Self` for "the enclosing class" in method returns. Generic *defaults* (PEP 696, 3.13+) let `class Page[T = int]:` give a default for missing parameters.

---

## The PEP 695 syntax (3.12+)

```python
def first[T](items: list[T]) -> T:
    return items[0]

def pair[T, U](a: T, b: U) -> tuple[T, U]:
    return (a, b)

class Page[T]:
    def __init__(self, items: list[T]):
        self.items = items
    
    def first(self) -> T:
        return self.items[0]
```

The `[T]` after the function or class name declares a type parameter. Inside the function/class body, `T` is a type variable. The type checker substitutes `T` based on the call:

```python
first([1, 2, 3])        # T = int → returns int
first(["a", "b"])       # T = str → returns str
pair("hello", 42)       # T = str, U = int → returns tuple[str, int]
```

This is the modern syntax. Coming from TypeScript or Kotlin, it should feel familiar.

---

## The legacy syntax (`TypeVar`)

Pre-3.12 (still everywhere in libraries and existing codebases):

```python
from typing import TypeVar

T = TypeVar("T")
U = TypeVar("U")

def first(items: list[T]) -> T:
    return items[0]

def pair(a: T, b: U) -> tuple[T, U]:
    return (a, b)
```

The `TypeVar` is declared at module level, then used in the function. Same semantics as PEP 695, more verbose.

For classes:

```python
from typing import TypeVar, Generic

T = TypeVar("T")

class Page(Generic[T]):
    def __init__(self, items: list[T]):
        self.items = items
    
    def first(self) -> T:
        return self.items[0]
```

`Generic[T]` in the bases tells the type system "this class is parameterized by `T`." The PEP 695 form (`class Page[T]:`) avoids needing `Generic[T]`.

### When to use which

- **New code on 3.12+**: PEP 695 syntax.
- **Library code supporting 3.11 or older**: legacy `TypeVar`.
- **Existing 3.12+ codebase using legacy syntax**: stick with what's there for consistency unless you're doing a sweep.

The two are equivalent functionally. Pyright and mypy both handle either. PEP 695 is just cleaner.

---

## Bounded type parameters

Restrict a type parameter to subclasses of some type:

### PEP 695 syntax

```python
class Animal: ...
class Dog(Animal): ...

def make_sound[A: Animal](animal: A) -> str:    # A must be an Animal or subclass
    return animal.sound

make_sound(Dog())     # ok
make_sound("hello")   # type error
```

The `A: Animal` says "A is bounded by Animal."

### Legacy syntax

```python
from typing import TypeVar

A = TypeVar("A", bound=Animal)

def make_sound(animal: A) -> str:
    return animal.sound
```

### Constrained type parameters (multiple specific types)

For "T must be one of these specific types":

```python
def upper[S: (str, bytes)](value: S) -> S:    # S is exactly str or bytes
    return value.upper()    # both have upper()
```

This is different from `S: str | bytes`:
- `S: (str, bytes)` — *constrained*: the function is called with one specific type, never a mix.
- `str | bytes` (without TypeVar) — *union*: can be either, treated polymorphically.

Constraints are rarely needed. Most "bounded" cases use a `bound=...` upper bound.

---

## Type parameter defaults (PEP 696, 3.13+)

Give a default for a type parameter:

```python
class Page[T = int]:    # T defaults to int if not specified
    def __init__(self, items: list[T]):
        self.items = items

def fetch_default() -> Page:    # Page is Page[int]
    return Page([1, 2, 3])

def fetch_users() -> Page[User]:    # explicit
    return Page([User(...)])
```

Useful for:
- Common default cases without forcing every call site to specify.
- Backward compatibility — adding a new type parameter without breaking existing callers.

Defaults must be at the end:

```python
class Pair[T, U = int]: ...        # ok
class Pair[T = int, U]: ...        # error — defaulted before non-defaulted
```

---

## The `Self` type

For methods that return "an instance of this class":

```python
from typing import Self

class Counter:
    def __init__(self, value: int = 0):
        self.value = value
    
    def add(self, n: int) -> Self:
        self.value += n
        return self

c = Counter().add(1).add(2).add(3)    # chaining works; type checker knows Counter
```

Why `Self` instead of `Counter`?

```python
class Counter:
    def add(self, n: int) -> "Counter":
        self.value += n
        return self

class StepCounter(Counter):
    pass

StepCounter().add(1).add(2)    # checker thinks each .add() returns Counter, not StepCounter
```

With `Self`:

```python
class Counter:
    def add(self, n: int) -> Self:    # Self refers to the actual subclass
        self.value += n
        return self

StepCounter().add(1).add(2)    # checker correctly tracks StepCounter
```

`Self` is what you want for fluent APIs / builder patterns / `__enter__` / classmethods that return instances.

`Self` (3.11+) is the modern way. Older code uses generic `TypeVar` bound to the class.

---

## `Self` in classmethods

```python
class User:
    @classmethod
    def from_dict(cls, data: dict) -> Self:
        return cls(**data)
```

The classmethod returns an instance of whatever class it was called on. Subclasses calling `from_dict` get a properly-typed subclass instance.

```python
class Admin(User):
    pass

admin = Admin.from_dict({"name": "Alice"})    # admin is typed Admin, not User
```

---

## Generic classes

A `Page[T]` works the way you'd expect:

```python
class Page[T]:
    def __init__(self, items: list[T], total: int):
        self.items = items
        self.total = total
    
    def map[U](self, fn: Callable[[T], U]) -> "Page[U]":
        return Page([fn(item) for item in self.items], self.total)
```

The `map` method introduces a *second* type parameter `U` — the function's return type, which becomes the new page's element type.

In legacy syntax:

```python
from typing import Callable, TypeVar, Generic

T = TypeVar("T")

class Page(Generic[T]):
    def __init__(self, items: list[T], total: int):
        self.items = items
        self.total = total

    U = TypeVar("U")    # placed inline... actually:
    # Better: declare at module level
```

Inline TypeVars in classes get awkward — PEP 695 cleans this up considerably.

---

## Variance: covariance and contravariance

The advanced bit. Most developers can ignore variance for simple uses. Worth understanding for library design.

The question: if `Dog` is a subtype of `Animal`, is `list[Dog]` a subtype of `list[Animal]`?

**Answer: no, by default.** This is *invariance*. Most Python generics are invariant.

Why? Because `list` is mutable:

```python
def f(animals: list[Animal]) -> None:
    animals.append(Cat())    # legal — Cat is an Animal

dogs: list[Dog] = [Dog()]
f(dogs)    # if list[Dog] were a subtype of list[Animal], this would work — but then dogs would have a Cat!
```

For *immutable* / *read-only* containers, covariance makes sense:

```python
from collections.abc import Sequence

def f(animals: Sequence[Animal]) -> None:
    print(animals[0].name)    # only reads — safe

dogs: list[Dog] = [Dog()]
f(dogs)    # ok — Sequence is covariant in T
```

`Sequence[Dog]` *is* a subtype of `Sequence[Animal]` because `Sequence` is read-only.

### Declaring variance (advanced)

```python
from typing import TypeVar

T = TypeVar("T")              # invariant (default)
T_co = TypeVar("T_co", covariant=True)
T_contra = TypeVar("T_contra", contravariant=True)
```

You'd declare a covariant `T_co` if your generic class only *produces* `T` (returns it from methods). Contravariant `T_contra` if it only *consumes* `T` (takes it as parameters).

For PEP 695 syntax:

```python
class Producer[T]:           # invariant
class ReadOnlyContainer[+T]: # covariant — '+' means "produces T"
class Consumer[-T]:          # contravariant — '-' means "consumes T"
```

(This `+`/`-` syntax is part of PEP 695. Available 3.12+.)

In practice:
- 95% of generics are invariant. Use plain `T`.
- Read-only containers (Sequence, Mapping, AbstractSet) are covariant.
- Function arguments / Callable parameter types are contravariant.

For most application code, you don't need to think about this. For library / framework code that exposes generic types: read up on variance more carefully.

---

## Generic functions and TypeVar inference

```python
def first[T](items: list[T]) -> T: ...

x: int = first([1, 2, 3])    # T inferred as int — ok
x: str = first([1, 2, 3])    # type error — T inferred as int, not str
```

The type checker infers `T` from the arguments. Sometimes inference fails or is too narrow:

```python
result: list[int | str] = []
result.append(1)
result.append("hello")    # ok — list is annotated to accept both
```

vs:

```python
result = []         # checker infers list[Unknown] or list[Any]
result.append(1)
result.append("hello")    # may or may not be flagged depending on checker
```

Annotate the variable when inference is ambiguous.

### Explicit type arguments

For functions, you usually can't pass type arguments explicitly (Python doesn't support `first[int]([1,2,3])` syntax for non-class callables). The workaround:

```python
def parse[T](s: str, kind: type[T]) -> T:
    return kind(s)

x = parse("42", int)    # T = int via the kind parameter
y = parse("hello", str)    # T = str
```

The `kind: type[T]` parameter is a runtime way to pass the type.

---

## TypeVarTuple and ParamSpec (advanced)

Two specialized type parameters:

### `ParamSpec` — capture a callable's parameter list

```python
from typing import Callable, ParamSpec, TypeVar
from functools import wraps

P = ParamSpec("P")
R = TypeVar("R")

def log_calls(fn: Callable[P, R]) -> Callable[P, R]:
    @wraps(fn)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        print(f"calling {fn.__name__}")
        return fn(*args, **kwargs)
    return wrapper

@log_calls
def add(a: int, b: int) -> int:
    return a + b

add(1, 2)     # ok — type checker preserves the (int, int) signature
add("a", "b") # type error
```

`ParamSpec` lets a decorator preserve the wrapped function's signature. Without it, the wrapper would be typed as `Callable[..., int]`, losing parameter types.

In PEP 695 syntax (3.12+):

```python
def log_calls[**P, R](fn: Callable[P, R]) -> Callable[P, R]:
    ...
```

`[**P]` declares a `ParamSpec`.

### `TypeVarTuple` — variadic generics

For shapes like NumPy arrays where the dimension count varies:

```python
from typing import TypeVarTuple, Unpack

Ts = TypeVarTuple("Ts")

class Array(Generic[Unpack[Ts]]):
    ...

# Or in PEP 695:
class Array[*Ts]: ...
```

Used in numerical libraries. Most application code doesn't need it.

---

## Variance examples worth knowing

For application work, the things to remember:

| Type | Variance | Example: `Dog` ≤ `Animal` ⇒ ? |
|------|----------|-------------------------------|
| `Sequence[T]` | covariant | `Sequence[Dog]` ≤ `Sequence[Animal]` (read-only) |
| `list[T]` | invariant | `list[Dog]` is NOT `list[Animal]` (mutable) |
| `Mapping[K, V]` | covariant in V, invariant in K | `Mapping[str, Dog]` ≤ `Mapping[str, Animal]` |
| `Callable[[T], R]` | covariant in R, contravariant in T | `Callable[[Animal], Dog]` ≤ `Callable[[Dog], Animal]` |
| `Iterator[T]` | covariant | only produces T |
| `Generator[Y, S, R]` | covariant in Y/R, contravariant in S | yields and returns; takes S via send |

For function parameters that don't mutate the input, prefer the covariant abstract types (`Sequence`, `Mapping`, `Iterable`) over the concrete invariant ones (`list`, `dict`).

---

## A worked example

A small generic library — a typed cache:

```python
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Self

class TTLCache[K, V]:
    """A simple TTL cache parameterized by key and value types."""

    def __init__(self, ttl_seconds: float = 60):
        self._ttl = timedelta(seconds=ttl_seconds)
        self._store: dict[K, tuple[V, datetime]] = {}

    def get(self, key: K) -> V | None:
        entry = self._store.get(key)
        if entry is None:
            return None
        value, expiry = entry
        if expiry < datetime.now():
            del self._store[key]
            return None
        return value

    def set(self, key: K, value: V) -> Self:
        self._store[key] = (value, datetime.now() + self._ttl)
        return self    # Self-typed return for fluent chaining

    def get_or_compute(self, key: K, compute: Callable[[], V]) -> V:
        if (cached := self.get(key)) is not None:
            return cached
        value = compute()
        self.set(key, value)
        return value


# Usage:
user_cache: TTLCache[int, User] = TTLCache(ttl_seconds=300)
user_cache.set(1, alice).set(2, bob)
user = user_cache.get(1)    # type: User | None

config_cache: TTLCache[str, dict] = TTLCache(ttl_seconds=60)
config_cache.set("db", {"host": "localhost"})
```

What's idiomatic:
- `TTLCache[K, V]` — two type parameters, PEP 695 syntax.
- `Self` for `set()` return — supports chaining and subclassing.
- `Callable[[], V]` for the lazy compute function.
- Internal `_store` is invariant `dict[K, tuple[V, datetime]]`.
- The public methods accept and return correctly-typed values.

---

## Common pitfalls

### Forgetting that `list[T]` is invariant

```python
def add_dogs(animals: list[Animal]) -> None:
    animals.append(Dog())

dogs: list[Dog] = [Dog()]
add_dogs(dogs)    # type error — list[Dog] is NOT list[Animal]
```

Either change the parameter type to `list[Dog]`, or use `Sequence[Animal]` if you only read.

### Returning `T` when you have a `T | None`

```python
def find[T](items: list[T], predicate: Callable[[T], bool]) -> T:
    for item in items:
        if predicate(item):
            return item
    # what if nothing matches?
```

If nothing matches, you need `T | None`:

```python
def find[T](items: list[T], predicate: Callable[[T], bool]) -> T | None:
    ...
```

### Generic methods that should be ordinary

```python
class Cache:
    def get[T](self, key: str) -> T:    # T isn't actually constrained
        ...
```

Without anchoring `T` to something concrete (a parameter or return type that uses it), this method's `T` is unconstrained — every call site would have to specify the type, defeating the point. Either constrain it or make the *class* generic.

### Confusing `Self` and the class name

```python
class Counter:
    def add(self) -> Counter: ...    # subclasses lose specificity
    def add(self) -> Self: ...       # subclasses keep their type
```

For fluent APIs and methods that return self, always `Self`.

### Importing `TypeVar` when PEP 695 would do

For 3.12+ code:

```python
# OLD (still works)
from typing import TypeVar
T = TypeVar("T")
def f(x: T) -> T: ...

# NEW (preferred)
def f[T](x: T) -> T: ...
```

### `Generic[T]` after the class name

```python
class Page[T](Generic[T]):    # redundant! [T] already declares T
    ...
```

In PEP 695 syntax, you don't need `Generic[T]` in bases — `[T]` does it. Drop the redundancy.

### Trying to use generics for runtime polymorphism

```python
def f[T: int | str](x: T) -> T:
    return x

isinstance(f(1), int)    # True at runtime — but T isn't a real "constrained" thing at runtime
```

Generics are erased at runtime. They're a static-checking concept. You can't introspect `T` at runtime to dispatch on it (in most cases — `get_type_hints` and `typing.get_args` give partial introspection).

---

## Interview-ready checklist

- [ ] You can write `def f[T](x: T) -> T:` in PEP 695 syntax (3.12+).
- [ ] You know the legacy `TypeVar` form.
- [ ] You use `Self` for "returns an instance of this class."
- [ ] You can declare a bounded type parameter (`[T: Animal]`).
- [ ] You know `list[T]` is invariant; `Sequence[T]` is covariant.
- [ ] You can write a generic class (`class Page[T]:`).
- [ ] You know `ParamSpec` for decorators preserving signatures.
- [ ] You know type parameter defaults (`[T = int]`) are 3.13+.

---

**Next up:** [`05-protocols-and-structural.md`](05-protocols-and-structural.md) — structural typing with Protocols.
