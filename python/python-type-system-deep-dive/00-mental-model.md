# 00 — Mental Model

**The 60-second version:** Python's type system is **gradual**, **structural-when-it-matters**, and **static-only**. Type hints don't change runtime behavior — they're advisory annotations consumed by type checkers and IDEs. The runtime ignores them (mostly). What this means in practice: types are *documentation enforced by tooling*, not a runtime guarantee. To get runtime enforcement, use Pydantic at the boundary.

---

## Three things to internalize first

### 1. Python is gradually typed

Every variable can be annotated, but none has to be. Untyped code is treated as `Any` — anything goes. The type checker only flags errors in code it has enough information to reason about.

```python
def add(a: int, b: int) -> int:
    return a + b

def legacy(x):    # no types — checker sees x as Any
    return x.method_that_might_not_exist()    # not flagged

result = add(1, 2)        # checked
result2 = legacy("hello") # not checked
```

This is the trade-off Python made in 2015: keep all existing code valid, allow types to be added piecemeal. Result: any codebase has some typed and some untyped code, and the gap closes over time.

The implication for new code: **err on the side of typing everything**. Untyped functions silently disable checking for their callers.

### 2. Types are static-only (mostly)

```python
def greet(name: str) -> str:
    return f"hello {name}"

greet(123)    # type error per checker; runs fine at runtime
```

The type checker flags this. Python at runtime *does not* — it'll happily call `greet(123)` and produce `"hello 123"`. There's no automatic runtime check.

What does this mean?
- **Type errors are caught at edit/lint time**, not at runtime.
- **Bad data crossing a boundary still hurts you** — if your code reads JSON and assumes a `str`, but the JSON has an `int`, you'll see this only as a downstream bug.
- **For runtime safety at boundaries, use Pydantic** (or `beartype` / `typeguard` for opt-in runtime enforcement).

### 3. Structural over nominal where it matters

```python
class Speaker:
    def speak(self, text: str) -> None: ...

class Dog:
    def speak(self, text: str) -> None: ...

def announce(s: Speaker) -> None:
    s.speak("hello")

announce(Dog())    # type error in nominal mode (Dog is not a Speaker)
```

In **nominal** typing (Java, C#), this is a type error: `Dog` doesn't inherit from `Speaker`. In **structural** typing (TypeScript, Go interfaces), it's fine — `Dog` has the right shape.

Python is **mixed**:
- **By default, classes are nominal.** `Dog` is not `Speaker` unless it inherits.
- **`Protocol` enables structural typing** when you want it.

```python
from typing import Protocol

class Speaker(Protocol):
    def speak(self, text: str) -> None: ...

class Dog:
    def speak(self, text: str) -> None: ...

def announce(s: Speaker) -> None:
    s.speak("hello")

announce(Dog())    # ✓ — Protocol matches structurally
```

The rule of thumb: **classes for "is-a" with shared implementation; Protocols for "shape" without inheritance.** See [`05-protocols-and-structural.md`](05-protocols-and-structural.md).

---

## Why type Python at all

If types are advisory and don't enforce at runtime, why bother?

**For yourself**:
- IDE autocomplete and refactoring work properly.
- Catch bugs at edit time (often before you run the code).
- Documentation that doesn't drift — the signature *is* the doc.

**For your team**:
- Code is readable without running it. New people understand interfaces faster.
- Refactoring is safer — the type checker tells you which call sites broke.
- API boundaries are explicit — what's required, what's optional, what shape comes back.

**For the ecosystem**:
- Library APIs you call have known shapes. Modern libraries (Pydantic, FastAPI, httpx, anthropic, openai) all ship with types.
- Auto-generated client SDKs from typed APIs work better.
- LLM coding tools (Copilot, Cursor) produce better code with types in scope.

What types *don't* give you:
- Runtime safety (use Pydantic for that).
- Guarantees about external data.
- Performance improvements (Python doesn't use type hints for optimization).

---

## How a type checker actually works

When you run `pyright file.py` (or `mypy file.py`), the checker:

1. **Parses your code** into an AST.
2. **Walks every function, expression, attribute access** building a *type environment* — what type every variable has at every point.
3. **For each operation**, asks "does the operand's type support this?" — `x + y` requires both to support `+` with each other; `obj.attr` requires `obj`'s type to have `.attr`.
4. **Flags mismatches** as errors or warnings.

The checker is a *static analyzer*. It doesn't run your code. It can't know what `os.environ["X"]` returns at runtime. It tries to be conservative: if it can't prove safety, it warns.

This is why some perfectly-fine code triggers type errors — the checker can't see what you can. The escape hatches are `# type: ignore` (silence one line) and `cast(...)` (assert a type without proof).

---

## Where types live

Several places, with different trade-offs:

### Inline annotations (the default)

```python
def greet(name: str) -> str:
    return f"hello {name}"

age: int = 30
```

The most common style. Types live with the code. Type checkers see them automatically.

### `.pyi` stub files

For typing third-party libraries that don't ship types, or for stripping types from runtime code:

```python
# my_module.pyi
def greet(name: str) -> str: ...
```

The `.pyi` file is *only* read by type checkers; runtime ignores it. Useful when:
- You're adding types to a library you don't own (typeshed-style).
- The runtime code can't be modified (e.g., generated code).
- You want to type a C extension.

Most modern Python code skips `.pyi` files — inline is preferred.

### `Annotated` and metadata-rich types

```python
from typing import Annotated

UserId = Annotated[int, "must be > 0"]
```

The annotation can carry both type info (`int`) and arbitrary metadata (the string). Type checkers see `int`; libraries (Pydantic, FastAPI) read the metadata. See [`09-special-forms.md`](09-special-forms.md).

---

## How types interact with runtime

By default, type annotations are evaluated at runtime as expressions. So:

```python
def f(x: int) -> str: ...
```

…actually executes `int` and `str` (looking them up as names) when the module is imported. Usually fast, but can be a problem with forward references:

```python
class A:
    def helper(self) -> "A":    # quotes — string annotation, not yet evaluated
        return A()

class B:
    def get_b(self) -> B:    # without quotes — error in 3.13 and earlier; B isn't defined yet
        return B()
```

The classic fix: `from __future__ import annotations` makes *all* annotations lazy strings.

```python
from __future__ import annotations

class B:
    def get_b(self) -> B:    # works — annotation is a string until needed
        return B()
```

**Python 3.14** (PEP 649) makes lazy annotations the default — no `__future__` import needed. See [`10-runtime-vs-static.md`](10-runtime-vs-static.md).

For 2026, `from __future__ import annotations` at the top of files is the safe pattern for 3.12 and 3.13 compatibility. New code on 3.14+ can drop it.

---

## When NOT to bother typing

Pragmatic exceptions to "type everything":

- **Throwaway scripts** — a 20-line script you'll run once and delete.
- **Notebook cells** — exploratory analysis where types add friction.
- **Tests** (sometimes) — test functions don't need full annotation; the bodies are usually obvious.
- **Untyped third-party libraries** — adding types via stubs is more work than benefit if the library is rarely used.

For everything else — production code, libraries, services, anything that lives more than a week — type it.

---

## Comparison to other typed languages

If you're coming from another language, the closest analogies:

| Concept | Python | TypeScript | Java | Kotlin | Go |
|---------|--------|------------|------|--------|-----|
| Gradual typing | ✓ | ✓ | ✗ (must type) | partial | ✗ |
| Structural typing | Protocols | default | interfaces | interfaces | implicit interfaces |
| Type erasure / kept | mostly erased at runtime | erased | reified for classes, erased for generics | erased | reified |
| Type narrowing | `isinstance`, `TypeIs`, `TypeGuard` | type predicates, `is` | `instanceof` | smart casts | type assertions |
| Generics | `class C[T]:` (3.12+) | `class C<T>` | `class C<T>` | `class C<T>` | `[T any]` (1.18+) |
| Union types | `X \| Y` | `X \| Y` | sealed classes | sealed classes | interfaces only |
| Discriminated unions | tagged Pydantic / `match` | discriminated unions | sealed + pattern match | sealed classes | type switches |
| Nullable | `X \| None` | `X \| null \| undefined` | `Optional<X>` | `X?` | pointers / sentinels |

The closest cousin is **TypeScript** — both are gradual, structural-when-Protocols-are-used, with similar union and narrowing concepts. If you know TypeScript well, Python types feel familiar.

---

## The most common mistakes for newcomers

### Treating `Optional[X]` as "optional"

```python
def f(x: Optional[int]) -> None: ...    # x is REQUIRED, may be None
def g(x: Optional[int] = None) -> None: ...    # x is optional
```

`Optional[X]` (or modern `X | None`) means "this can be None." Whether the caller can omit it is a separate question — that's the default value. See [`03-optional-union-and-aliases.md`](03-optional-union-and-aliases.md).

### Using `Any` reflexively

```python
def f(x: Any) -> Any: ...
```

`Any` is "I give up on typing this." It silently disables checking. It's an escape hatch, not a default. Reach for `object` (which has no methods but is a real type) or a `Protocol` instead.

### Importing from `typing` for everything

```python
from typing import List, Dict, Optional, Tuple    # all dated since 3.9+

def f(x: List[int]) -> Dict[str, Optional[Tuple[int, int]]]: ...
```

Modern syntax:

```python
def f(x: list[int]) -> dict[str, tuple[int, int] | None]: ...
```

The lowercase built-ins work since 3.9. The `|` works since 3.10. Modern code uses neither `typing.List` nor `Optional[X]`.

### Confusing `type[X]` and `X`

```python
def make(cls: User) -> User:    # WRONG — cls is annotated as a User instance
    return cls()    # type checker complains

def make(cls: type[User]) -> User:    # right — cls is the class itself
    return cls()
```

`type[User]` means "the class User"; `User` means "an instance of User."

### `from typing import *`

Wildcard imports bring in 50+ names. Most you don't use. Be explicit:

```python
from typing import Annotated, Protocol, TypeVar
```

---

## A small taxonomy

The Python type system, in one diagram:

```
Types of types
├── Concrete types
│   ├── Built-ins: int, str, bool, float, list, dict, set, tuple
│   ├── User-defined classes
│   └── Special forms: Literal[X], Final[X], ClassVar[X], NewType
├── Composite types
│   ├── Container generics: list[T], dict[K,V], etc.
│   ├── Union: X | Y, X | None
│   ├── Tuple: tuple[int, str], tuple[int, ...]
│   ├── Callable: Callable[[A, B], R]
│   └── Generic classes: Page[Item]
├── Abstract types
│   ├── Protocols: structural shape (file 05)
│   ├── ABCs from collections.abc: Sequence, Mapping, Iterable, etc.
│   └── TypedDict: structurally typed dicts
├── Type variables
│   ├── TypeVar (legacy): T = TypeVar("T")
│   ├── PEP 695 syntax: def f[T](...)
│   └── ParamSpec, TypeVarTuple (callable signatures)
└── Special types
    ├── Any (escape hatch — disables checking)
    ├── object (the universal supertype)
    ├── Never (the bottom type — no values)
    ├── Self (the enclosing class — for methods)
    ├── LiteralString (string literals only)
    └── type[X] (the class itself, not an instance)
```

Each branch is covered in detail in subsequent files.

---

## What you should be able to do after this tutorial

- [ ] Annotate functions and variables with idiomatic types.
- [ ] Choose between `list[T]`, `Sequence[T]`, and `Iterable[T]` for parameters.
- [ ] Use `X | None` (not `Optional[X]`) and understand required-vs-optional semantics.
- [ ] Write generic functions and classes using PEP 695 syntax.
- [ ] Define Protocols for structural typing.
- [ ] Use `TypedDict` and know when to reach for `NotRequired` / `ReadOnly`.
- [ ] Narrow types with `isinstance`, `TypeGuard`, and `TypeIs`.
- [ ] Annotate callables, decorators, and overloads.
- [ ] Use special forms: `Literal`, `Final`, `Annotated`, `NewType`, `ClassVar`.
- [ ] Configure mypy or pyright for a project, and understand the strict-mode flags.
- [ ] Migrate legacy code from `typing.List` to `list`, from `Optional[X]` to `X | None`, etc.

---

## Where to look things up

- **Official typing module**: [`docs.python.org/3/library/typing.html`](https://docs.python.org/3/library/typing.html).
- **Type Hints PEPs** for the *why*: PEP 484, 585, 604, 612, 646, 647, 695, 696, 698, 705, 742, 749.
- **mypy docs**: [`mypy.readthedocs.io`](https://mypy.readthedocs.io/) — the most comprehensive narrative.
- **pyright docs**: [`microsoft.github.io/pyright/`](https://microsoft.github.io/pyright/) — concise reference.
- **typing-extensions**: backports new typing features to older Python versions.

---

## Interview-ready checklist for the mental model

- [ ] You can articulate gradual typing in 30 seconds.
- [ ] You know types are static-only — runtime ignores them by default.
- [ ] You know Python is nominal by default, structural via Protocol.
- [ ] You can name three things type hints give you (and don't give you).
- [ ] You know `Optional[X]` ≠ "optional" — it means "may be None."
- [ ] You can name three Python typing PEPs that landed in 3.12+.

---

**Next up:** [`01-basic-annotations.md`](01-basic-annotations.md) — variables, parameters, returns, primitive types.
