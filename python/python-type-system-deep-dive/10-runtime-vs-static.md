# 10 — Runtime vs Static

**The 60-second version:** Type annotations are evaluated at runtime by default — they're real Python expressions. This causes forward-reference issues. The fix has been `from __future__ import annotations` (lazy stringification). **Python 3.14 (PEP 649)** makes annotations lazy data descriptors *by default* — no `__future__` import needed, no stringification problems. For 2026: 3.13 and earlier need `__future__`; 3.14+ doesn't.

---

## How annotations work at runtime

By default, type annotations are evaluated as Python expressions when the module is imported:

```python
def greet(name: str) -> str:
    return f"hello {name}"

print(greet.__annotations__)
# {'name': <class 'str'>, 'return': <class 'str'>}
```

`str` is looked up as a name; `__annotations__` stores the result. Most of the time this is fine.

The problem: forward references.

```python
class Tree:
    def add_child(self, child: Tree) -> None:    # error — `Tree` isn't defined yet!
        ...
```

When the class body runs, `Tree` is mid-definition — referencing it errors.

---

## The classic fix: `from __future__ import annotations`

```python
from __future__ import annotations

class Tree:
    def add_child(self, child: Tree) -> None:    # works! annotations are strings
        ...
```

This `__future__` import (PEP 563) makes *all* annotations *strings* at runtime. The type checker still sees them correctly (it parses strings); but at runtime, `__annotations__` contains strings, not types.

```python
print(Tree.add_child.__annotations__)
# {'child': 'Tree', 'return': 'None'}
```

This solves forward refs and makes annotations cheap (no expression evaluation at import time). It's been the recommended pattern since Python 3.7.

### Catches with `__future__ import annotations`

It comes with quirks:
- **Runtime annotation consumers see strings**, not types. Pydantic, dataclasses, FastAPI, anything that introspects annotations needs to *resolve* the strings.
- **`get_type_hints(obj)`** is the standard way to evaluate annotations to real types. Most libraries call this internally.
- **Imports needed for annotations** must still happen — Pydantic resolving `User` needs `User` to be importable when validation runs.

```python
from __future__ import annotations
from typing import get_type_hints

class User:
    age: int
    name: str

print(User.__annotations__)
# {'age': 'int', 'name': 'str'}    — strings

print(get_type_hints(User))
# {'age': <class 'int'>, 'name': <class 'str'>}    — resolved
```

---

## Python 3.14 and PEP 649: lazy by default

Python 3.14 (released October 2025; current as of 2026) lands **PEP 649**: annotations are stored as *deferred* values that evaluate lazily on access. Effectively, `from __future__ import annotations` becomes the default — without the stringification.

Implications:
- **No more `from __future__ import annotations` needed** in 3.14+.
- **No more forward-reference workarounds** (`"User"` quoted strings) for self-references.
- **`__annotations__` works as before**, but the values are computed on access (memoized after first read).
- **Libraries** like Pydantic continue to use `get_type_hints` — that still works.

For new code on 3.14+, drop the `__future__` import. For code supporting 3.13 and earlier, keep it.

---

## `get_type_hints` — the canonical annotation reader

```python
from typing import get_type_hints

class User:
    name: str
    age: int

hints = get_type_hints(User)
# {'name': <class 'str'>, 'age': <class 'int'>}
```

`get_type_hints(obj)`:
- Resolves string annotations (from `__future__`) to real types.
- Strips `Annotated[T, ...]` to just `T` by default (use `include_extras=True` for the metadata).
- Resolves forward references using the appropriate scope.

Most type-introspection libraries (Pydantic, dataclasses, FastAPI) use `get_type_hints` internally. You usually don't need to call it directly.

### `Annotated` metadata

```python
from typing import Annotated, get_type_hints

class A:
    x: Annotated[int, "metadata"]

get_type_hints(A)                    # {'x': int}
get_type_hints(A, include_extras=True)  # {'x': Annotated[int, 'metadata']}
```

`include_extras=True` preserves `Annotated` so you can read the metadata (this is how Pydantic / FastAPI find their `Field()` info).

---

## Forward references explicitly

If you can't use `from __future__ import annotations` (because of the runtime-string side effect), use *string annotations* selectively:

```python
class Tree:
    def add_child(self, child: "Tree") -> None:    # quote the forward reference
        ...
```

Mixing styles:
- **No `__future__` import**: most annotations evaluate eagerly; quote forward refs.
- **With `__future__` import**: all annotations are strings; quoting is unnecessary.

For 3.14+: neither needed in most cases; the runtime handles forward refs natively.

---

## Why this distinction matters

Several real-world cases where it bites:

### 1. Dataclasses with self-references

```python
from dataclasses import dataclass

@dataclass
class Node:
    value: int
    next: "Node | None" = None    # quoted forward reference
```

Without quotes, `Node` isn't defined when the class body evaluates — error at definition time.

### 2. Pydantic with circular references

```python
from pydantic import BaseModel

class User(BaseModel):
    name: str
    posts: "list[Post]"

class Post(BaseModel):
    title: str
    author: "User"

User.model_rebuild()    # explicitly re-resolve forward refs
```

Pydantic supports this via `model_rebuild()` (formerly `update_forward_refs`).

### 3. Typing within `if TYPE_CHECKING:`

```python
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from heavy_module import HeavyClass

def f(x: "HeavyClass") -> None:    # type-check only; not imported at runtime
    ...
```

`TYPE_CHECKING` is `False` at runtime, `True` for type checkers. This avoids importing modules that are only needed for typing — useful for circular imports or for skipping heavy imports.

The annotation has to be quoted (because `HeavyClass` doesn't exist at runtime), or `from __future__ import annotations` does it for you.

### 4. Pydantic / FastAPI evaluation timing

Pydantic resolves annotations at *model class definition time*. If your model references something not yet imported, you get an error at import — not at runtime. Either order imports correctly or use `model_rebuild()`.

---

## Avoiding circular imports

The most common reason to need `if TYPE_CHECKING:`:

```python
# patient.py
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .doctor import Doctor

class Patient:
    primary_doctor: "Doctor"


# doctor.py
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .patient import Patient

class Doctor:
    patients: "list[Patient]"
```

At runtime, the imports inside `if TYPE_CHECKING:` don't run — no circular import. The type checker still sees the types because it processes the file with `TYPE_CHECKING = True`.

Alternative (modern): refactor so the types live in a third module that both can import. Cleaner, no `TYPE_CHECKING` needed.

---

## Annotations as runtime data

Some libraries (Pydantic, dataclasses, attrs, beartype) read annotations at runtime to drive behavior. The mechanism:

1. The library iterates `cls.__annotations__` (or calls `get_type_hints`).
2. For each annotated field, the library does something (validate, generate `__init__`, etc.).

This is why annotations *can't* be entirely free — at least at module load time, the library has to read them. PEP 649's lazy evaluation defers the cost: annotations are computed when first accessed, not eagerly.

For Pydantic specifically: `model_validate(...)` uses the model's compiled validator, which was compiled once when the class was defined. The annotations matter at class-definition time, after which they're cached as a Rust validator (see [`../pydantic-deep-dive/09-performance-and-internals.md`](../pydantic-deep-dive/09-performance-and-internals.md)).

---

## When you need to introspect annotations yourself

Rare in application code. Common in framework / library code. The recipe:

```python
from typing import get_type_hints, get_origin, get_args

def describe_annotation(cls: type, attr: str) -> str:
    hints = get_type_hints(cls)
    annotation = hints.get(attr)
    if annotation is None:
        return f"{attr}: unannotated"
    
    origin = get_origin(annotation)    # the "outer" type (list, dict, Union...)
    args = get_args(annotation)        # the type arguments
    
    return f"{attr}: {annotation} (origin={origin}, args={args})"

class A:
    items: list[int]
    name: str | None

describe_annotation(A, "items")    # items: list[int] (origin=<class 'list'>, args=(<class 'int'>,))
describe_annotation(A, "name")     # name: str | None (origin=<class 'types.UnionType'>, args=(str, NoneType))
```

Useful when building libraries that consume types.

---

## `__future__ import annotations` — should you still use it?

For 2026:

| Python version | Recommendation |
|----------------|----------------|
| 3.13 and earlier | `from __future__ import annotations` at the top of every file |
| 3.14+ | Not needed — drop it for new code |
| Library supporting both | Keep `from __future__ import annotations` |

The future-proof move: keep the import for now if you support multiple versions; drop it once your minimum Python is 3.14.

There's a subtle point: with `__future__`, annotations are *always strings*. Without it on 3.14+, annotations are *lazy values* that look like strings to most consumers. They behave similarly but have different mechanics. For most code, the difference is invisible.

---

## A worked example

```python
# Modern style for 3.14+ (no __future__ needed)

class Tree:
    def __init__(self, value: int):
        self.value = value
        self.children: list[Tree] = []    # works without quotes!

    def add_child(self, child: Tree) -> None:    # works without quotes!
        self.children.append(child)


# Style for 3.13 and earlier (with __future__)
from __future__ import annotations

class Tree:
    def __init__(self, value: int):
        self.value = value
        self.children: list[Tree] = []    # works because annotations are lazy strings

    def add_child(self, child: Tree) -> None:
        self.children.append(child)
```

Both work for type checking. The difference is what `Tree.__annotations__` contains at runtime — lazy values (3.14+) or strings (3.13- with `__future__`).

---

## Interaction with `inspect.signature`

`inspect.signature(fn)` reads a function's signature including annotations:

```python
import inspect

def greet(name: str = "world") -> str:
    return f"hello {name}"

sig = inspect.signature(greet)
print(sig.parameters)
# OrderedDict([('name', <Parameter "name: str = 'world'">)])

print(sig.return_annotation)
# <class 'str'>
```

In 3.14+, this works seamlessly with lazy annotations. In 3.13-, with `__future__`, the annotations are strings — `inspect.signature` resolves them via the same mechanism as `get_type_hints`.

---

## `dataclass` and runtime annotations

Dataclasses read annotations at decoration time:

```python
from dataclasses import dataclass

@dataclass
class User:
    name: str
    age: int = 0
```

The decorator iterates `User.__annotations__` to:
- Generate `__init__(self, name: str, age: int = 0)`.
- Generate `__repr__`, `__eq__`.

It needs to read the *types*, not strings. With `__future__ import annotations`, dataclass calls `get_type_hints` internally to resolve. For `ClassVar` exclusion (file 09), dataclass needs to recognize the form.

In 3.14+, lazy annotations work transparently — dataclass reads them on demand.

For self-referential types in dataclasses, use string forms or modern lazy semantics:

```python
@dataclass
class Tree:
    value: int
    children: "list[Tree]" = field(default_factory=list)    # quoted on 3.13-
```

Or in 3.14+:

```python
@dataclass
class Tree:
    value: int
    children: list[Tree] = field(default_factory=list)    # works
```

---

## Common pitfalls

### Mixing eager and lazy annotations

```python
class A:
    x: ExpensiveModelLoader()    # called at class-definition time!
```

If you use eager annotations and put a function call in the type, it runs at module load. Almost always a bug.

### Forgetting `model_rebuild()` for circular Pydantic models

```python
class A(BaseModel):
    b: "B"

class B(BaseModel):
    a: "A | None" = None

# Required to resolve the string forward refs:
A.model_rebuild()
B.model_rebuild()
```

If you skip `model_rebuild()`, you'll get errors when validating that mention "model has not been built."

### Stringifying types unnecessarily

```python
def f(x: "int") -> "str":    # quotes don't help here
    ...
```

Quotes are for forward references. Built-ins and already-imported types don't need them. Excessive quoting is just visual noise.

### Forgetting that `from __future__ import annotations` makes annotations strings

```python
from __future__ import annotations

class A:
    x: int

isinstance(A.__annotations__["x"], str)    # True!
```

Don't directly compare `A.__annotations__["x"]` to `int` — it's a string. Use `get_type_hints(A)` to resolve.

### Annotating with private types from `if TYPE_CHECKING`

```python
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .private import HeavyType

def f(x: HeavyType) -> None: ...
```

Without `from __future__ import annotations`, this errors at import (`HeavyType` isn't defined). Either add `__future__`, or quote: `def f(x: "HeavyType")`.

---

## A useful debug snippet

When something's weird about annotations:

```python
import typing

def debug(obj):
    print(f"Object: {obj}")
    print(f"  __annotations__: {obj.__annotations__}")
    print(f"  get_type_hints: {typing.get_type_hints(obj)}")
    print(f"  get_type_hints(include_extras): {typing.get_type_hints(obj, include_extras=True)}")
```

Useful for debugging Pydantic / FastAPI / dataclass issues — see what the runtime actually sees.

---

## Interview-ready checklist

- [ ] You can articulate why `from __future__ import annotations` exists.
- [ ] You know `get_type_hints` resolves string annotations to real types.
- [ ] You know `include_extras=True` preserves `Annotated[T, ...]` metadata.
- [ ] You can quote forward references when not using `__future__`.
- [ ] You use `if TYPE_CHECKING:` for imports that are only for type hints.
- [ ] You know PEP 649 (3.14) makes annotations lazy by default.
- [ ] You know Pydantic / dataclass read annotations at definition time.
- [ ] You can use `model_rebuild()` to resolve circular Pydantic refs.

---

**Next up:** [`11-tooling.md`](11-tooling.md) — mypy, pyright, ty, and configuring strict mode.
