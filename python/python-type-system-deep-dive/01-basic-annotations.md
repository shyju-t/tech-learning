# 01 — Basic Annotations

**The 60-second version:** Annotations attach types to variables, parameters, and return values via `:` and `->`. The basic types are `int`, `str`, `bool`, `float`, `bytes`, plus `None` for "returns nothing." `Any` is an escape hatch (disables checking). For someone fluent in another language, this file is mostly familiar territory — the file's value is the small Python-specific quirks.

---

## Function signatures

```python
def add(a: int, b: int) -> int:
    return a + b

def greet(name: str, greeting: str = "Hello") -> str:
    return f"{greeting}, {name}"

def log(message: str) -> None:
    print(message)
```

The form: `parameter: type`, then `-> return_type`. Default values come after the annotation.

`-> None` means "doesn't return a meaningful value" (the function may still execute side effects). It's the correct annotation for procedures.

### What if a function has no return statement?

```python
def f():
    print("hi")
```

The implicit return value is `None`. Annotating:

```python
def f() -> None:
    print("hi")
```

This is the *correct* annotation. Some folks omit `-> None`; type checkers won't complain because untyped return is `Any`. But `-> None` is the explicit form.

### What if a function never returns (it always raises or loops forever)?

```python
from typing import Never

def crash() -> Never:
    raise RuntimeError("boom")

def event_loop() -> Never:
    while True:
        process()
```

`Never` (3.11+) means "this function does not return normally." Useful for:
- Functions that always raise.
- Infinite loops.
- Helper functions that abort execution.

The type checker uses `Never` for control-flow analysis — code after a call to a `Never`-returning function is unreachable.

`NoReturn` (older) is an alias for `Never`. Either works; modern code prefers `Never`.

---

## Variable annotations

```python
name: str = "Alice"
age: int = 30
is_active: bool = True
ratio: float = 0.5
data: bytes = b"raw"
```

The annotation is optional for variables — the right-hand side already implies the type. Use annotations for:

- **Type narrowing**: when the inferred type is too broad.
- **Documentation**: when the type isn't obvious from context.
- **Forward declaration**: when there's no value yet.

```python
# Inferred type would be Any (mypy) or list[Unknown] (pyright)
results: list[str] = []
results.append("ok")    # works; checker knows results contains str

# Without the annotation:
results = []    # checker may not know what goes in
```

### Variables without an immediate value

```python
result: int    # no value yet; the variable is forward-declared

if condition:
    result = 1
else:
    result = 2

print(result)
```

This is rarely needed — usually you either assign immediately or use a sentinel like `None`. But it's the syntax for "I'll fill this in later."

---

## Class attributes

```python
class User:
    id: int
    name: str
    is_active: bool = True

    def __init__(self, id: int, name: str):
        self.id = id
        self.name = name
```

Class-level annotations declare attributes the instance will have. `is_active` has both annotation and default — instances inherit it unless overridden.

For dataclasses:

```python
from dataclasses import dataclass

@dataclass
class User:
    id: int
    name: str
    is_active: bool = True
```

The `@dataclass` decorator reads the annotations and generates `__init__`, `__repr__`, `__eq__`. Modern Python's primary "record type" mechanism. (For Pydantic-style boundary validation, see [`../pydantic-deep-dive/`](../pydantic-deep-dive/).)

### Distinguishing instance vs class attributes

```python
class Counter:
    total: int = 0    # ambiguous — class or instance?
```

Without further hints, the type checker may interpret this either way. To be explicit:

```python
from typing import ClassVar

class Counter:
    total: ClassVar[int] = 0    # explicit: class-level (shared across instances)
    name: str                   # instance attribute (no default)

    def __init__(self, name: str):
        self.name = name
```

`ClassVar[int]` means "this is a class variable, shared, not per-instance." See [`09-special-forms.md`](09-special-forms.md).

---

## Primitive types

```python
x: int = 1
y: float = 1.5
z: complex = 1 + 2j

s: str = "hello"
b: bytes = b"raw"

flag: bool = True
nothing: None = None    # rare — usually just absence
```

Specifics worth knowing:

### `int` and `float` interaction

```python
def double(x: float) -> float:
    return x * 2

double(3)       # works — int is "compatible" with float
double(3.0)     # works
```

By Python typing convention (PEP 484), `int` is acceptable where `float` is expected (and `float` where `complex`). It's a special-case promotion, not real subclassing — `bool` is also acceptable for `int`. This is the *only* implicit conversion in the type system.

### `bool` is a subtype of `int`

```python
def f(x: int) -> int:
    return x + 1

f(True)    # works — bool is a subtype of int (True is 1, False is 0)
```

`bool` extends `int` at the runtime level. The type checker accepts this. If you want to reject `bool` in an `int` context, you have to do it manually (or via Pydantic constraints).

### `bytes`, `bytearray`, `memoryview`

```python
b: bytes = b"raw"
ba: bytearray = bytearray(b)
mv: memoryview = memoryview(b)
```

`bytes` is immutable; `bytearray` is mutable; `memoryview` is a zero-copy view. They're *not* the same type — annotate accurately.

The pattern often seen in I/O code:

```python
from collections.abc import Buffer    # 3.12+

def read_data(buf: Buffer) -> int:
    ...
```

`Buffer` (3.12+) is the abstract type covering anything bytes-like (bytes, bytearray, memoryview, certain numpy arrays). Use it for parameters that accept "bytes-shaped data."

For 3.11 and earlier: `bytes | bytearray | memoryview`.

---

## Type checker behavior with annotations

The checker reads your annotations and *trusts* them in many cases:

```python
def get_user_id() -> int:
    return some_external_lookup()    # if this returns str, the type system can't tell

user_id = get_user_id()
print(user_id + 1)    # checker thinks this is fine
```

The annotation `-> int` is the contract. If the implementation returns something else, the type checker won't catch it (it doesn't run the function). The checker assumes the implementation matches the annotation.

This is why type errors in *call sites* are often easier to spot than type errors in *implementations* — the checker can verify call sites against signatures, but it has limited ability to verify that the implementation actually matches.

---

## `Any`, `object`, and choosing between them

### `Any` — the escape hatch

```python
from typing import Any

def f(x: Any) -> Any:
    return x.anything().you_want()    # checker shrugs
```

`Any` says "I give up on typing this." Operations on `Any` produce `Any`. It's contagious.

When to use:
- Calling poorly-typed third-party code.
- Truly dynamic data (e.g., the result of `eval()`).
- Migration scenarios — turn off checking for one tricky function while you fix the rest.

When **not** to use:
- "I don't know what type this is" — figure it out.
- "It could be many types" — use `X | Y` or a Protocol.
- Function parameters where you'll do `isinstance` checks anyway.

### `object` — the universal supertype

```python
def f(x: object) -> str:
    return repr(x)    # only methods on `object` are callable: __repr__, __str__, etc.
```

`object` is the parent of all Python objects. Any value is acceptable. But you can only use what's defined on `object` (`__repr__`, `__hash__`, `==`).

`object` is *much* safer than `Any` because it forces you to narrow before doing anything specific:

```python
def f(x: object) -> int:
    if isinstance(x, int):
        return x + 1    # narrowed to int; ok
    return 0
```

**Rule of thumb**: `object` for "I accept anything but I'll narrow"; `Any` for "I really mean any type, no checking."

### `type[X]` — the class itself

```python
def make(cls: type[User]) -> User:
    return cls()

class Admin(User): ...

make(User)    # ok
make(Admin)   # ok — Admin is a subclass
make(int)     # error — int isn't a subclass of User
```

`type[User]` means "the class User or any subclass." Use this when a parameter is the class itself, not an instance.

For "any class":

```python
def info(cls: type) -> str:
    return cls.__name__
```

`type` (without parameter) means "any class."

---

## `None` and "no value"

`None` shows up as both:
- A type: `def f() -> None`.
- A value: `x = None`.

Type-check distinguishes them:

```python
def f(x: None) -> None: ...    # x must be the value None
f(None)    # ok
f(0)       # type error
```

In practice, you almost never annotate a parameter as just `None` — it's usually `X | None`:

```python
def f(name: str | None) -> str:
    return name or "anonymous"
```

`None` as a parameter type is the rare "this function only takes None" — pretty much pointless. But `-> None` as a return type is everyday.

---

## Reading and writing typed code: signature first

A pattern worth internalizing — when you write a function, write the **signature** before the body:

```python
def find_first_active(users: list[User]) -> User | None:
    ...
```

This forces you to think about:
- What does it accept? (`list[User]`)
- What does it return? (`User | None` — could be None if no active user)
- The return type drives the function body.

Type-first development catches design issues early. The signature is the contract; the body is the implementation.

---

## Putting basic annotations together

A small but realistic example:

```python
from datetime import datetime
from typing import ClassVar

class TaskQueue:
    """In-memory FIFO task queue."""

    DEFAULT_CAPACITY: ClassVar[int] = 100

    name: str
    capacity: int
    _tasks: list[str]
    _created_at: datetime

    def __init__(self, name: str, capacity: int = DEFAULT_CAPACITY):
        self.name = name
        self.capacity = capacity
        self._tasks = []
        self._created_at = datetime.now()

    def enqueue(self, task: str) -> bool:
        """Returns True if added, False if queue is full."""
        if len(self._tasks) >= self.capacity:
            return False
        self._tasks.append(task)
        return True

    def dequeue(self) -> str | None:
        """Returns next task or None if empty."""
        if not self._tasks:
            return None
        return self._tasks.pop(0)

    def size(self) -> int:
        return len(self._tasks)
```

What's typed:
- `DEFAULT_CAPACITY` is a `ClassVar[int]` — class-level constant.
- Instance attributes declared at the class level for clarity.
- Methods have parameter types and return types.
- `dequeue` returns `str | None` — explicit nullable.

Without annotations, this code works the same. With them: IDE autocomplete works, callers know the contract, and refactoring is safer.

---

## When to skip annotations

The "everything must be typed" rule has exceptions:

### Lambdas

```python
sorted(items, key=lambda x: x.score)    # don't annotate x
```

Lambdas can't easily be annotated; the inference works fine.

### Test functions

```python
def test_my_function():    # no -> None needed; pytest knows
    assert my_function(1) == 2
```

Tests are usually obvious. Some teams do annotate them; both are defensible.

### Local variables with clear types

```python
def process():
    items = [1, 2, 3]    # type clearly inferred as list[int]
    return sum(items)
```

Annotating `items: list[int] = [1, 2, 3]` is redundant. Skip it.

### `__init__` self attributes that match parameters

```python
class User:
    def __init__(self, name: str):
        self.name = name    # inferred from the assignment; no need to annotate self.name
```

If your class doesn't *also* declare attributes at the class level (which you should, for clarity), the type checker still infers `self.name` from the assignment.

---

## A common mistake: missing return annotation

```python
def get_user(user_id: int):    # forgot -> User
    return db.fetch(user_id)
```

The checker treats this as `-> Any`. The caller can do *anything* with the result (no checking). The fix:

```python
def get_user(user_id: int) -> User | None:
    return db.fetch(user_id)
```

Strict mode (mypy `--strict` or pyright `strict`) flags missing return annotations. Turn it on and your codebase becomes a forcing function for completeness.

---

## Interview-ready checklist

- [ ] You can write functions with parameter and return type annotations.
- [ ] You know `-> None` is the correct annotation for procedures.
- [ ] You know `Never` is for "doesn't return."
- [ ] You can annotate variables when the inferred type is too broad.
- [ ] You use `ClassVar[X]` for class-level shared attributes.
- [ ] You prefer `object` over `Any` when narrowing is possible.
- [ ] You know `type[X]` is "the class," not "instance of X."
- [ ] You skip annotations on lambdas and obvious local variables.

---

**Next up:** [`02-collections-and-containers.md`](02-collections-and-containers.md) — `list`, `dict`, `Sequence`, `Mapping`, and the abstract types.
