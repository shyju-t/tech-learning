# 05 — Protocols and Structural Typing

**The 60-second version:** A `Protocol` is a class declaring a *shape* (methods + attributes). Any class with that shape satisfies the protocol — no inheritance required. This is **structural typing**: "if it walks like a duck, it's a duck." Protocols are the cleanest way in Python to express "anything that has these methods" — much better than abstract base classes (ABCs) for non-inheritance cases.

---

## What problem Protocols solve

Without Protocols, "anything with these methods" is awkward. Two classic Python approaches:

### 1. Inheritance from an ABC (nominal)

```python
from abc import ABC, abstractmethod

class Speaker(ABC):
    @abstractmethod
    def speak(self, text: str) -> None: ...

class Dog(Speaker):
    def speak(self, text: str) -> None:
        print(f"Dog: {text}")

def announce(s: Speaker) -> None:
    s.speak("hello")
```

This works but requires `Dog` to inherit from `Speaker`. If `Dog` came from a third-party library, you can't make it a `Speaker` retroactively.

### 2. Just relying on duck typing (untyped)

```python
def announce(s) -> None:    # what is `s`? unclear
    s.speak("hello")
```

It works at runtime but the type system can't help you.

### Protocols: the answer

```python
from typing import Protocol

class Speaker(Protocol):
    def speak(self, text: str) -> None: ...

class Dog:    # no inheritance from Speaker!
    def speak(self, text: str) -> None:
        print(f"Dog: {text}")

def announce(s: Speaker) -> None:
    s.speak("hello")

announce(Dog())    # ✓ — Dog has the right shape
```

Any class with a `speak(self, text: str) -> None` method satisfies `Speaker`. No inheritance. Type-checked.

This is **structural typing** — the type relationship is determined by structure (shape), not declaration. TypeScript and Go interfaces work this way; Java doesn't.

---

## Defining a Protocol

```python
from typing import Protocol

class Drawable(Protocol):
    width: int
    height: int

    def draw(self, x: int, y: int) -> None: ...

class Circle:
    width: int
    height: int

    def __init__(self, w: int, h: int):
        self.width = w
        self.height = h

    def draw(self, x: int, y: int) -> None:
        print(f"Circle at ({x}, {y})")

def render(d: Drawable) -> None:
    d.draw(0, 0)

render(Circle(10, 10))    # ok — Circle has the protocol shape
```

Things to know:
- The methods in the protocol are *signatures only* — bodies are `...` (or empty).
- Attributes can be declared with type annotations.
- The class doesn't need to inherit from the protocol.
- Type checkers verify shape match at the call site.

### Properties in Protocols

```python
class HasName(Protocol):
    @property
    def name(self) -> str: ...
```

Or simpler:

```python
class HasName(Protocol):
    name: str    # both attribute access and property work
```

The second form is more permissive — accepts both an attribute and a `@property`.

### Class methods, static methods, regular methods

```python
class Buildable(Protocol):
    @classmethod
    def from_dict(cls, data: dict) -> "Buildable": ...

    @staticmethod
    def is_valid(value: str) -> bool: ...

    def serialize(self) -> str: ...
```

All work. Each method is a part of the protocol's shape.

---

## Common Protocols in the standard library

The `collections.abc` types are essentially Protocols at heart (the type system treats them so). You're already using them:

```python
from collections.abc import Iterable, Sized, Hashable, Container

def f(x: Iterable[int]) -> int: ...    # x has __iter__
def g(x: Sized) -> int: return len(x)  # x has __len__
def h(x: Hashable) -> int: return hash(x)  # x has __hash__
```

The fundamental "shape" types in `typing`:

```python
from typing import (
    SupportsAbs, SupportsBytes, SupportsComplex,
    SupportsFloat, SupportsInt, SupportsRound,
    SupportsIndex,
)

def f(x: SupportsInt) -> int:
    return int(x)
```

`SupportsInt` is "any object with `__int__`." Pre-Protocol, this was harder to express. Now any user-defined Protocol works the same way.

---

## When to use Protocol vs ABC

Modern Python has two mechanisms for "abstract interfaces":
- **`abc.ABC` + `@abstractmethod`** — nominal, requires inheritance.
- **`Protocol`** — structural, no inheritance.

Decision matrix:

| Scenario | Use |
|----------|-----|
| You want to provide a base class with shared implementation | ABC |
| You want to type "anything with these methods" | Protocol |
| You want to retrofit typing onto third-party classes | Protocol |
| You want runtime enforcement of "must implement X" | ABC |
| You want to support unrelated classes structurally | Protocol |
| You're typing a third-party API that expects "duck types" | Protocol |

In practice: **Protocols for typing, ABCs for shared implementation.** If you find yourself writing an ABC just to type "anything with this method," switch to Protocol.

---

## `runtime_checkable` Protocols

By default, `isinstance(x, MyProtocol)` raises `TypeError` — Protocols are static-only. To allow runtime checks:

```python
from typing import Protocol, runtime_checkable

@runtime_checkable
class Speaker(Protocol):
    def speak(self, text: str) -> None: ...

class Dog:
    def speak(self, text: str) -> None: ...

isinstance(Dog(), Speaker)    # True (because Dog has speak)
isinstance(42, Speaker)       # False
```

`@runtime_checkable` adds runtime structural checks. Uses:
- Conditional logic at runtime ("if this object is a Speaker, do X").
- Pattern matching with `case Speaker():`.

Cost: the `isinstance` check has runtime overhead (it inspects the object's methods). For hot paths, consider whether you need it.

**Important:** `isinstance` for Protocols only checks for *method presence*, not signatures. A class with a `speak` method that takes wrong arguments still passes `isinstance(x, Speaker)`. The static checker catches the signature mismatch; runtime doesn't.

---

## Generic Protocols

Protocols can be generic:

```python
from typing import Protocol

class Comparable[T](Protocol):
    def compare(self, other: T) -> int: ...

class Number:
    def compare(self, other: "Number") -> int:
        return self.value - other.value

# Generic Protocol matches when concrete types align:
def sort_things[T: Comparable[T]](items: list[T]) -> list[T]:
    return sorted(items, key=lambda x: x.compare)
```

This is Python's version of "Comparable" interfaces — but structural rather than nominal.

---

## Method-only vs attribute-bearing Protocols

```python
class HasDoFirst(Protocol):
    def do_first(self) -> None: ...

class HasFirst(Protocol):
    first: str
```

Both legal. The first matches any class with `do_first()`; the second matches any class with a `first: str` attribute.

When designing a Protocol, prefer **methods over attributes** when possible. Methods are more flexible — they can be implemented as `@property`, lazy attributes, computed values. An attribute Protocol forces consumers to expose a real attribute.

---

## Default methods in Protocols (3.12+)

You can give default implementations:

```python
class Greeter(Protocol):
    name: str

    def greet(self) -> str:
        return f"Hello, {self.name}"
```

Classes that satisfy `Greeter` get the default implementation if they don't override. This works because Protocols can be *inherited from* (not required, but allowed):

```python
class FormalGreeter(Greeter, Protocol):
    def greet(self) -> str:
        return f"Good day, {self.name}"
```

Useful for "interface with sensible default behavior." Less common; mostly mention if you want a specific default.

---

## Protocols and runtime introspection

`get_type_hints` and `inspect` work on Protocols, but the *runtime* doesn't enforce them by default. The "structure" is purely a static-checking concept.

For runtime enforcement, use `@runtime_checkable` (above) or libraries like `beartype`:

```python
from beartype import beartype

@beartype
def announce(s: Speaker) -> None:
    s.speak("hello")
```

`beartype` adds a runtime decorator that validates at every call. Different concern than Protocols themselves.

---

## A worked example: a typed plugin system

A real use case for Protocols — a plugin system where plugins don't need to inherit from anything:

```python
from typing import Protocol, runtime_checkable

@runtime_checkable
class Plugin(Protocol):
    """Any class with this shape can be a plugin."""

    name: str
    version: str

    def setup(self, config: dict) -> None: ...
    def run(self) -> str: ...
    def teardown(self) -> None: ...


# Plugins don't import anything from the host:

class EmailPlugin:
    name = "email"
    version = "1.0"

    def setup(self, config):
        self.smtp = config["smtp"]

    def run(self):
        return f"sent via {self.smtp}"

    def teardown(self):
        self.smtp.close()


class DatabasePlugin:
    name = "db"
    version = "1.0"

    def setup(self, config):
        self.conn = config["url"]

    def run(self):
        return f"querying {self.conn}"

    def teardown(self):
        pass


# Host code accepts any Plugin:

def run_plugin(plugin: Plugin, config: dict) -> str:
    plugin.setup(config)
    try:
        return plugin.run()
    finally:
        plugin.teardown()


# Use:
result = run_plugin(EmailPlugin(), {"smtp": "..."})
result = run_plugin(DatabasePlugin(), {"url": "..."})
```

What this shows:
- Plugins don't import anything from the host.
- The host doesn't import the plugins.
- Type-checked: forgetting a method on a plugin is caught at edit time.
- Runtime check via `isinstance(plugin, Plugin)` (because `@runtime_checkable`).

This is more flexible than ABCs — plugins from third-party packages, plugins generated dynamically, plugins that already have their own class hierarchies all work.

---

## Protocols vs `Any`

A common pattern when you don't quite know the shape:

```python
def f(x: Any) -> None:    # too permissive
    x.method()    # checker won't help

def f(x: object) -> None:   # too restrictive
    x.method()    # type error — object doesn't have method
```

Protocols solve this:

```python
class HasMethod(Protocol):
    def method(self) -> None: ...

def f(x: HasMethod) -> None:
    x.method()
```

Now you have a typed contract without locking the caller into a specific class.

---

## Common Protocols you'll write

The shapes that come up repeatedly in application code:

### Identifiable

```python
class Identifiable(Protocol):
    id: str
```

For "anything with an id" — useful in repositories, caches.

### Disposable / context manager

```python
class SupportsClose(Protocol):
    def close(self) -> None: ...

class AsyncCloseable(Protocol):
    async def aclose(self) -> None: ...
```

For typing arguments to "release this resource" helpers.

### Storer

```python
class KVStore[T](Protocol):
    def get(self, key: str) -> T | None: ...
    def set(self, key: str, value: T) -> None: ...
    def delete(self, key: str) -> None: ...
```

For abstracting "anything that can act as a key-value store" — Redis, in-memory dict, file-backed, etc.

### Observable

```python
class Subscribable[T](Protocol):
    def subscribe(self, callback: Callable[[T], None]) -> "Unsubscribe": ...
```

For typing a publish/subscribe interface.

---

## Common pitfalls

### Forgetting `Protocol` in the bases

```python
class Speaker:    # NOT a Protocol — just a class
    def speak(self, text: str) -> None: ...

class Dog:
    def speak(self, text: str) -> None: ...

def f(s: Speaker) -> None: ...

f(Dog())    # type error — Dog is not a Speaker (nominal)
```

Without `(Protocol)` in the bases, `Speaker` is a regular class — nominal typing applies. Always:

```python
class Speaker(Protocol):
    def speak(self, text: str) -> None: ...
```

### Trying to instantiate a Protocol

```python
class Speaker(Protocol):
    def speak(self, text: str) -> None: ...

s = Speaker()    # at runtime: works (Protocols are subclasses of typing.Protocol)
                 # at type-check time: error in some checkers
```

Protocols aren't meant to be instantiated. If you need a default implementation, use a class with `Protocol` *and* concrete methods, then instantiate that class — but it's usually a sign you want an ABC.

### Subclasses inheriting Protocol unintentionally

```python
class Speaker(Protocol):
    def speak(self, text: str) -> None: ...

class TextSpeaker(Speaker):    # this makes TextSpeaker a Protocol too!
    def speak(self, text: str) -> None:
        print(text)
```

Inheriting from a Protocol makes the subclass also a Protocol (with default implementations). Usually you want a regular class implementing the Protocol — but you don't need to inherit from it for the type system. So:

```python
class TextSpeaker:    # plain class
    def speak(self, text: str) -> None:
        print(text)
```

`TextSpeaker` automatically satisfies `Speaker` structurally.

### `runtime_checkable` slowness

`isinstance(x, Protocol)` walks the object's methods at runtime — slower than `isinstance(x, ConcreteClass)`. In hot paths (millions of checks), this matters. Otherwise it's negligible.

### `runtime_checkable` doesn't check signatures

```python
@runtime_checkable
class Speaker(Protocol):
    def speak(self, text: str) -> None: ...

class BadSpeaker:
    def speak(self):    # no parameter!
        ...

isinstance(BadSpeaker(), Speaker)    # True — only method name checked
```

The runtime check looks at method *names* only. Signatures are checked statically. Don't rely on `isinstance` for Protocols if signature correctness matters at runtime.

### Mixing Protocols and inheritance ambiguity

```python
class Speaker(Protocol):
    def speak(self, text: str) -> None: ...

class Animal(ABC):
    @abstractmethod
    def make_sound(self) -> str: ...

class Dog(Speaker, Animal):    # Dog is both — but the meaning of each base differs
    ...
```

This works but is confusing. Prefer using one mechanism (Protocol or ABC) per "interface," not both.

---

## Interview-ready checklist

- [ ] You can articulate structural vs nominal typing.
- [ ] You can write a `Protocol` with methods and attributes.
- [ ] You know any class with the matching shape satisfies the Protocol — no inheritance needed.
- [ ] You use `@runtime_checkable` for runtime `isinstance` checks (and know its limits).
- [ ] You can write a generic Protocol (`class Comparable[T](Protocol):`).
- [ ] You choose Protocol over ABC for "anything with these methods" cases.
- [ ] You know Protocols + `Sequence`, `Mapping`, etc. are the two main idioms for "accept this shape."

---

**Next up:** [`06-typed-dicts.md`](06-typed-dicts.md) — `TypedDict`, `NotRequired`, `ReadOnly`, and friends.
