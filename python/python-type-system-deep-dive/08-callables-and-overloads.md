# 08 — Callables and Overloads

**The 60-second version:** `Callable[[A, B], R]` types a function with positional args. `ParamSpec` (3.10+) captures a function's full signature for decorators. `Concatenate` adds parameters in front of a `ParamSpec`. `@overload` declares multiple signatures for one function — useful when return type depends on argument shape.

---

## Basic Callable typing

```python
from collections.abc import Callable

def apply(f: Callable[[int], int], x: int) -> int:
    return f(x)

apply(lambda x: x + 1, 5)    # 6
apply(abs, -3)                # 3
```

`Callable[[args], return_type]`:
- `[args]` is a list of positional argument types.
- `return_type` is what it returns.

For no parameters:

```python
factory: Callable[[], int]    # takes nothing, returns int
```

For any signature (escape hatch):

```python
any_callable: Callable[..., int]    # any args, returns int
```

`...` is the ellipsis literal — "I don't care about the parameters." Useful but loose; the type checker can't verify call-site arguments.

### `collections.abc.Callable` vs `typing.Callable`

```python
from collections.abc import Callable    # preferred (Python 3.9+)
from typing import Callable             # also works, dated
```

Same as the abstract types in file 02 — use `collections.abc`.

---

## Limitations of basic `Callable`

`Callable[[int, str], R]` only describes positional arguments. It can't express:
- Keyword arguments.
- Optional arguments.
- `*args` / `**kwargs`.
- Decorators that preserve signatures.

For all of those, you need `ParamSpec`.

---

## `ParamSpec` (3.10+)

A `ParamSpec` captures a callable's *whole* parameter list — positional, keyword, defaults, etc.

```python
from typing import ParamSpec, TypeVar
from collections.abc import Callable
from functools import wraps

P = ParamSpec("P")
R = TypeVar("R")

def with_logging(fn: Callable[P, R]) -> Callable[P, R]:
    @wraps(fn)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        print(f"calling {fn.__name__}")
        return fn(*args, **kwargs)
    return wrapper

@with_logging
def add(a: int, b: int = 0) -> int:
    return a + b

add(1, 2)             # ok
add(1, b=2)           # ok — keyword args preserved
add("a", "b")         # type error — preserves int constraint
```

The trick: `P.args` and `P.kwargs` are special — they refer to the captured args. Inside the wrapper, you forward them with `*args, **kwargs`.

This is the canonical pattern for decorators that wrap functions while preserving their signatures.

### PEP 695 syntax

```python
def with_logging[**P, R](fn: Callable[P, R]) -> Callable[P, R]:
    @wraps(fn)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        return fn(*args, **kwargs)
    return wrapper
```

`[**P, R]` declares both a `ParamSpec` and a `TypeVar`. The `**` prefix marks `P` as a `ParamSpec`.

---

## `Concatenate` — adding parameters

When a decorator *adds* a parameter to the wrapped function:

```python
from typing import Concatenate, ParamSpec, TypeVar
from collections.abc import Callable
from functools import wraps

P = ParamSpec("P")
R = TypeVar("R")

def with_request_id(
    fn: Callable[Concatenate[str, P], R],
) -> Callable[P, R]:
    @wraps(fn)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        request_id = generate_id()
        return fn(request_id, *args, **kwargs)
    return wrapper

@with_request_id
def handle(request_id: str, data: dict) -> str:
    return f"{request_id}: {data}"

handle({"key": "value"})    # ok — request_id supplied by decorator
```

`Concatenate[str, P]` says "a callable that takes a `str` first, then `P`'s parameters." The decorator turns it into "just `P`'s parameters" — the `str` is supplied internally.

This is the typing for decorators that *inject* an argument (like dependency injection).

---

## Function vs method types

```python
from collections.abc import Callable

class Handler:
    def process(self, x: int) -> int: ...

# As a method
handler = Handler()
m: Callable[[int], int] = handler.process    # bound method — `self` is captured
```

Bound methods are callables. The `self` is hidden. Static checkers handle this naturally.

For an *unbound* method (the function on the class):

```python
m: Callable[[Handler, int], int] = Handler.process
```

The type includes `Handler` as the first parameter.

---

## `@overload` — multiple signatures

When a function's return type depends on its arguments:

```python
from typing import overload

@overload
def parse(value: str) -> str: ...
@overload
def parse(value: bytes) -> bytes: ...

def parse(value: str | bytes) -> str | bytes:
    if isinstance(value, str):
        return value.strip()
    return value.strip()
```

The `@overload`-decorated stubs declare multiple signatures. The actual implementation (the last one, no `@overload`) handles all cases.

```python
parse("hello")     # type checker sees return type as str
parse(b"hello")    # type checker sees return type as bytes
```

Without overloads, you'd have `str | bytes` as the return type — caller has to narrow. With overloads, the checker picks the right return type per call.

### Practical example: `dict.get`

```python
@overload
def get(key: str) -> str | None: ...    # one-arg form: returns Optional
@overload
def get(key: str, default: T) -> str | T: ...    # two-arg form: returns str or default's type

def get(key: str, default: T = None) -> str | T:
    ...
```

This is roughly how the standard library's `dict.get` is typed. Different return types based on whether `default` is supplied.

### Use overloads for:
- Different return types based on argument types.
- Different return types based on argument count.
- Discriminating "default vs no default" semantics.

### Don't use overloads for:
- Cases where the return type is a union — let the caller narrow.
- Cases where overloads would be many-many — readability suffers.

---

## A pattern: typing decorators with arguments

```python
from collections.abc import Callable
from typing import ParamSpec, TypeVar
from functools import wraps

P = ParamSpec("P")
R = TypeVar("R")

def repeat(n: int) -> Callable[[Callable[P, R]], Callable[P, R]]:
    """Decorator factory: run fn n times, return the last result."""
    def decorator(fn: Callable[P, R]) -> Callable[P, R]:
        @wraps(fn)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            result = None
            for _ in range(n):
                result = fn(*args, **kwargs)
            return result    # type: ignore[return-value]    # technically R, not None
        return wrapper
    return decorator

@repeat(3)
def greet(name: str) -> str:
    print(f"hello {name}")
    return f"greeted {name}"
```

The decorator factory takes config (`n`), returns a decorator. The decorator takes a function, returns a wrapped function. Each layer is typed.

---

## Async callables

For async functions, the type is `Callable[..., Awaitable[R]]` or use `Coroutine[Any, Any, R]`:

```python
from collections.abc import Awaitable, Callable

async def fetch(url: str) -> str: ...

# Type:
f: Callable[[str], Awaitable[str]] = fetch
```

`Awaitable[R]` is the cleaner version. `Coroutine[Y, S, R]` is more specific (yield, send, return types) but rarely needed.

For PEP 695 syntax:

```python
def with_retry[**P, R](fn: Callable[P, Awaitable[R]]) -> Callable[P, Awaitable[R]]:
    async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        for attempt in range(3):
            try:
                return await fn(*args, **kwargs)
            except Exception:
                if attempt == 2:
                    raise
        raise RuntimeError("unreachable")
    return wrapper
```

The wrapper preserves the async signature.

---

## A worked example: a typed event dispatcher

```python
from collections.abc import Callable
from typing import Protocol, TypeVar

class Event(Protocol):
    type: str

E = TypeVar("E", bound=Event)
Handler = Callable[[E], None]

class Dispatcher:
    def __init__(self):
        self._handlers: dict[type[Event], list[Handler]] = {}

    def register[E: Event](
        self,
        event_type: type[E],
        handler: Handler[E],
    ) -> None:
        self._handlers.setdefault(event_type, []).append(handler)

    def dispatch[E: Event](self, event: E) -> None:
        for handler in self._handlers.get(type(event), []):
            handler(event)


# Usage:
class Click:
    type = "click"
    x: int
    y: int

class Key:
    type = "key"
    key: str

dispatcher = Dispatcher()
dispatcher.register(Click, lambda e: print(f"click at {e.x}, {e.y}"))
dispatcher.register(Key, lambda e: print(f"key {e.key}"))

dispatcher.dispatch(Click(x=10, y=20))
dispatcher.dispatch(Key(key="enter"))
```

What's idiomatic:
- `Handler = Callable[[E], None]` — type alias for clarity.
- Generic methods (`register[E]`) preserve the relationship between event type and handler.
- `dispatch` is also generic — type-checks at call site.

---

## Common pitfalls

### Forgetting that `Callable[..., R]` is loose

```python
f: Callable[..., int] = some_complex_function
result: int = f("hello", x=1, y=2)    # all valid; checker can't verify
```

`...` means "any signature." For typed decorators, use `ParamSpec` instead.

### Mixing `Callable` and method bindings

```python
class A:
    def m(self, x: int) -> int: ...

f: Callable[[int], int] = A().m         # bound method — self is captured
f: Callable[[int], int] = A.m            # ERROR — A.m takes (self, x)
f: Callable[[A, int], int] = A.m         # ok — unbound; self included
```

Bound methods drop `self` from the signature; unbound (class-level) methods include it.

### Overusing `@overload`

```python
@overload
def f(x: int, y: int) -> int: ...
@overload
def f(x: str, y: str) -> str: ...

# vs simply:
def f[T](x: T, y: T) -> T: ...
```

The generic version is shorter and equivalent. Reach for overloads when generics aren't enough (e.g., return type changes shape based on argument).

### `ParamSpec` only at function boundaries

```python
P = ParamSpec("P")

class Foo:
    def m(self, *args: P.args) -> None: ...    # error
```

`ParamSpec` works on functions, not as a class-level type variable. (Generic classes use `TypeVar`, not `ParamSpec`.)

### Forgetting `@wraps` in decorators

```python
def decorator(fn):
    def wrapper(*args, **kwargs):
        return fn(*args, **kwargs)
    return wrapper    # loses fn's __name__, __doc__, signature
```

Always:

```python
from functools import wraps

def decorator(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        return fn(*args, **kwargs)
    return wrapper
```

`@wraps` preserves the wrapped function's identity. Some type checkers also use it to preserve types.

### Using `Callable` when a Protocol would be clearer

```python
# Less clear:
processor: Callable[[Event], dict[str, str]]

# Clearer:
class Processor(Protocol):
    def __call__(self, event: Event) -> dict[str, str]: ...

processor: Processor
```

`Protocol` with `__call__` lets you give the callable a name and add additional attributes if needed. For long-lived types, prefer this.

---

## Interview-ready checklist

- [ ] You can type a callback with `Callable[[A, B], R]`.
- [ ] You use `ParamSpec` for decorators that preserve signatures.
- [ ] You know `Concatenate` for decorators that *add* parameters.
- [ ] You can write `@overload` for functions with different return types based on argument shape.
- [ ] You import `Callable` from `collections.abc`, not `typing`.
- [ ] You always use `@wraps(fn)` in decorators.
- [ ] You know async callables are `Callable[..., Awaitable[R]]`.
- [ ] You know to reach for a Protocol with `__call__` for named callable types.

---

**Next up:** [`09-special-forms.md`](09-special-forms.md) — `Literal`, `Final`, `Annotated`, `NewType`, `ClassVar`, `@override`.
