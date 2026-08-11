# 10 — Pitfalls and Migration

**The 60-second version:** This is the "things that bite" file. The most common mistakes (mutable defaults, wrong validator decorators, alias confusion, `int | None` vs `int | None = None`, plain unions) plus the v1 → v2 migration cheatsheet for working in older codebases. If you only read one section, make it the v1→v2 cheatsheet — even greenfield work pulls in legacy code.

---

## The "things that bite" list

### 1. Forgetting the `@classmethod` on validators

```python
class User(BaseModel):
    name: str

    @field_validator("name")
    def normalize(cls, v: str) -> str:    # WRONG — missing @classmethod
        return v.lower()
```

In v2, this raises a `TypeError` at class definition time. Always:

```python
@field_validator("name")
@classmethod
def normalize(cls, v: str) -> str:
    return v.lower()
```

Order matters: `@field_validator` outermost, `@classmethod` next.

### 2. Forgetting to return from a validator

```python
@field_validator("email")
@classmethod
def lowercase(cls, v: str) -> str:
    v.strip().lower()    # not returned!
# email becomes None
```

Linter often misses this. Always check the return.

### 3. Mutable default arg as `[]`

```python
class A(BaseModel):
    tags: list[str] = []
```

In v2, this *works* — Pydantic deep-copies the default per instance. But:

```python
class A(BaseModel):
    history: list[Turn] = []     # ok at the model level
    
    def add(self, t: Turn) -> None:
        self.history.append(t)
```

Two `A` instances each have their *own* list. Good. But if you do this:

```python
def make_a(history=[]):     # plain Python function
    return A(history=history)
```

Now `make_a()` shares state. The Pydantic-fixed mutable default applies *inside* a model; outside (in regular Python code), the v1 footgun is back.

For computed defaults, always use `default_factory`:

```python
from datetime import datetime, UTC
class A(BaseModel):
    tags: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
```

### 4. `int | None` vs `int | None = None`

```python
class A(BaseModel):
    a: int | None             # required (caller must pass, even if None)
    b: int | None = None      # optional (caller may omit, default None)

A(a=5)
# ValidationError: Field 'a' required... wait, b is missing? No — b has default None.
# Actually: a is missing? No, you passed a=5. So error about... nothing? Wait.
```

Let me redo. `A(a=5)` works because `a=5` provides `a`; `b` defaults to None. The confusing case:

```python
A()
# ValidationError: Field 'a' required (b uses default None)
```

If you want both optional:

```python
class A(BaseModel):
    a: int | None = None
    b: int | None = None
```

If you want callers to *think about* whether `a` is None:

```python
class A(BaseModel):
    a: int | None       # required, but can be None
```

### 5. Plain unions in lax mode

```python
class A(BaseModel):
    value: int | str

A(value="42")      # value=42 (int) — coerced!
A(value="hello")   # value="hello" (str) — int failed, fell back to str
```

If you want str preserved when it's str-shaped, use:
- A discriminated union, or
- `Field(strict=True)` per field, or
- Reorder the union (`str | int` — but smart mode may still pick int).

### 6. `Optional` ≠ optional

`Optional[int]` is `int | None` — that's about *nullability*, not *required-or-not*. Adding it doesn't make a field optional; it makes it allow None.

### 7. Using `Optional` instead of `X | None`

```python
from typing import Optional

class A(BaseModel):
    x: Optional[int]    # works, but dated
    x: int | None       # preferred
```

Both are equivalent. Modern code uses `|`.

### 8. Alias confusion

```python
class User(BaseModel):
    user_id: Annotated[int, Field(alias="userId")]

User.model_validate({"user_id": 1})    # ValidationError — alias is required by default
User.model_validate({"userId": 1})     # works
```

To accept *both*:

```python
model_config = ConfigDict(populate_by_name=True)
```

Now both `user_id` and `userId` work in input.

### 9. `extra="allow"` is rarely what you want

```python
class A(BaseModel):
    model_config = ConfigDict(extra="allow")
    name: str
```

This *accepts* unknown fields and stores them on the model. Sometimes useful; usually not. The defaults:
- `"ignore"` (default) — drop unknown silently. Reasonable for forward-compat.
- `"forbid"` — reject unknown. Best for catching typos in trusted input.
- `"allow"` — keep unknown on the model. Useful for proxying / passthrough.

For most boundaries, `"forbid"` is the right choice.

### 10. Nested validation error confusion

When validation fails on a nested field, the `loc` is a path:

```python
class Address(BaseModel):
    zip: str

class User(BaseModel):
    address: Address

User.model_validate({"address": {"zip": 12345}})    # zip is int, not str
# ValidationError:
#   address.zip: Input should be a valid string
```

In strict mode, this fails. In lax mode, `12345` becomes `"12345"`. Be aware which mode you're in when reading errors.

### 11. Validating an instance of the model

```python
u = User(id=1, name="Alice")
User.model_validate(u)    # what happens?
```

In v2, `model_validate` accepts an existing instance and returns a *new* instance with the same data (a re-validation). It doesn't error. If you want to copy without re-validating, use `model_copy()`.

### 12. Overriding fields in subclasses without `Annotated`

```python
class Base(BaseModel):
    age: int = Field(ge=0)

class Child(Base):
    age: int = Field(ge=18)    # override — works, but loses other field info
```

For complex overrides, prefer `Annotated`:

```python
class Child(Base):
    age: Annotated[int, Field(ge=18)]
```

Subtle but cleaner.

### 13. `model_config` override in subclass merges, doesn't replace

```python
class Base(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

class Child(Base):
    model_config = ConfigDict(extra="allow")
```

`Child` has `extra="allow"` but `frozen=True` is *inherited*. Configs merge. Be aware when subclassing.

### 14. Forgetting timezone when comparing datetimes

```python
class A(BaseModel):
    when: datetime

A(when=datetime.now())             # naive datetime accepted in lax mode
# Now if you compare with datetime.now(UTC), TypeError.
```

Use `AwareDatetime` to require timezone:

```python
from pydantic import AwareDatetime

class A(BaseModel):
    when: AwareDatetime
```

### 15. `BaseModel` as a return type from a function with circular imports

If `User` and `Account` reference each other, you'll hit `ForwardRef` issues. Use string annotations:

```python
class User(BaseModel):
    accounts: list["Account"] = []

class Account(BaseModel):
    user: User

User.model_rebuild()    # call after both are defined
```

`model_rebuild()` resolves forward references. Usually unnecessary, but for circular cases it's the fix.

### 16. Custom validator I/O

```python
@field_validator("user_id")
@classmethod
def must_exist(cls, v: int) -> int:
    if not db.user_exists(v):    # I/O in validator — DON'T
        raise ValueError("user not found")
    return v
```

Validators should be pure. I/O makes them slow, untestable, and surprising. Validate the *shape* in Pydantic; validate *existence* in business logic.

### 17. Trying to use `match` on a `Union` without discriminator

```python
def handle(event: TextMessage | ImageMessage):
    match event:
        case TextMessage(body=b): ...
        case ImageMessage(url=u): ...
```

This works for matching, but parsing a plain union of these (without a discriminator) can be fuzzy. The fix is making it a discriminated union (see [`03-types-deep.md`](03-types-deep.md)).

### 18. `model_dump_json()` then `json.loads()` instead of `model_dump(mode="json")`

```python
# WRONG — pointless round-trip
data = json.loads(user.model_dump_json())

# RIGHT — directly produces JSON-compatible dict
data = user.model_dump(mode="json")
```

If you need a JSON-shape dict (e.g., to pass to a non-Pydantic JSON encoder), `mode="json"` is direct.

### 19. Forgetting `email-validator` is an extra

```python
from pydantic import EmailStr
# ImportError on first use unless you've installed `pydantic[email]`
```

Install: `pip install 'pydantic[email]'`. The error message in v2 is clear, but it's still a "wait, what" moment for new users.

### 20. Treating `model_dump()` as serialization that handles arbitrary types

```python
class A(BaseModel):
    x: SomeRandomType    # not a Pydantic-supported type
    model_config = ConfigDict(arbitrary_types_allowed=True)

a = A(x=SomeRandomType())
a.model_dump()    # may include the SomeRandomType in the output dict
a.model_dump_json()    # JSON encoding fails — SomeRandomType isn't JSON-serializable
```

`arbitrary_types_allowed=True` is the escape hatch for using non-Pydantic types as fields. It works for validation but breaks JSON serialization. Add a `field_serializer` for the field, or wrap the type properly.

---

## v1 → v2 migration cheatsheet

If you encounter v1 code, here's the mapping. Pydantic v2 is a *significant* API change.

### Class methods

| v1 | v2 |
|----|----|
| `Model.parse_obj(d)` | `Model.model_validate(d)` |
| `Model.parse_raw(b)` | `Model.model_validate_json(b)` |
| `Model.parse_file(p)` | `Model.model_validate_json(open(p).read())` |
| `instance.dict()` | `instance.model_dump()` |
| `instance.json()` | `instance.model_dump_json()` |
| `Model.schema()` | `Model.model_json_schema()` |
| `Model.schema_json()` | `json.dumps(Model.model_json_schema())` |
| `instance.copy()` | `instance.model_copy()` |
| `Model.construct(**d)` | `Model.model_construct(**d)` |
| `Model.update_forward_refs()` | `Model.model_rebuild()` |

### Configuration

```python
# v1
class A(BaseModel):
    class Config:
        extra = "forbid"
        allow_mutation = False
        orm_mode = True
        validate_all = True

# v2
class A(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        frozen=True,                  # was allow_mutation = False
        from_attributes=True,         # was orm_mode = True
        validate_default=True,        # was validate_all = True
    )
```

### Validators

```python
# v1
from pydantic import validator, root_validator

class A(BaseModel):
    name: str
    @validator("name")
    def must_have_letter(cls, v):
        if not any(c.isalpha() for c in v):
            raise ValueError("must contain a letter")
        return v

    @root_validator
    def check_consistency(cls, values):
        return values

# v2
from pydantic import field_validator, model_validator

class A(BaseModel):
    name: str
    @field_validator("name")
    @classmethod
    def must_have_letter(cls, v: str) -> str:
        if not any(c.isalpha() for c in v):
            raise ValueError("must contain a letter")
        return v

    @model_validator(mode="after")
    def check_consistency(self) -> Self:
        return self
```

Note: v1's `@validator(pre=True)` becomes v2's `@field_validator(mode="before")`. v1's `@root_validator(pre=True)` becomes v2's `@model_validator(mode="before")` with `@classmethod`.

### Field aliases

```python
# v1
from pydantic import Field
class A(BaseModel):
    user_id: int = Field(..., alias="userId")
    class Config:
        allow_population_by_field_name = True

# v2
from typing import Annotated
class A(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    user_id: Annotated[int, Field(alias="userId")]
```

### Settings

```python
# v1
from pydantic import BaseSettings

# v2
# pip install pydantic-settings
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")
    api_key: str
```

### Generic models

```python
# v1
from pydantic.generics import GenericModel
from typing import TypeVar

T = TypeVar("T")
class Page(GenericModel, Generic[T]):
    items: list[T]

# v2
from typing import Generic, TypeVar
from pydantic import BaseModel

T = TypeVar("T")
class Page(BaseModel, Generic[T]):
    items: list[T]
```

`GenericModel` is gone in v2 — `BaseModel` supports generics directly.

### Custom types

```python
# v1 — a custom type with validation
class CustomType:
    @classmethod
    def __get_validators__(cls):
        yield cls.validate

    @classmethod
    def validate(cls, v):
        ...

# v2 — entirely different mechanism
from pydantic import GetCoreSchemaHandler
from pydantic_core import core_schema

class CustomType:
    @classmethod
    def __get_pydantic_core_schema__(cls, source_type, handler: GetCoreSchemaHandler):
        return core_schema.no_info_after_validator_function(
            cls,
            core_schema.str_schema(),
        )
```

The custom-type machinery is the most-changed area between v1 and v2. If you maintain a library with custom Pydantic types, this is the bulk of migration work.

### Field defaults

```python
# v1
class A(BaseModel):
    when: datetime = Field(default_factory=datetime.utcnow)

# v2
class A(BaseModel):
    when: datetime = Field(default_factory=lambda: datetime.now(UTC))
    # datetime.utcnow() is deprecated in 3.12+; prefer datetime.now(UTC)
```

`utcnow()` is deprecated. Use `datetime.now(UTC)` everywhere.

### Strict / lax behavior changes

V2's union resolution is "smart" by default — it picks the best matching variant. V1 was strictly left-to-right. If you have unions like `int | str` that worked in v1, double-check the v2 behavior. Often you want a discriminated union now anyway.

### Removed features

- `Schema()` (renamed to `Field()`).
- `validate_arguments` (renamed to `validate_call`).
- Various `pydantic.types` types renamed or removed (mostly the financial/networking ones — check the migration guide).

### Deprecated but still working

For a smoother migration, Pydantic v2 keeps some v1 methods working with deprecation warnings:
- `.dict()`, `.json()`, `.parse_obj()`, `.parse_raw()` still work but warn.

Don't rely on these. Modernize at your earliest opportunity — v3 will remove them.

### `bump-pydantic` tool

For automated v1 → v2 migration, the official `bump-pydantic` tool fixes most mechanical changes:

```bash
pip install bump-pydantic
bump-pydantic mypackage/
```

It handles renames, configuration migration, etc. Does ~80% of the work; you finish the rest by hand. Strongly recommended for any non-trivial v1 codebase.

---

## What v2 added that v1 never had

Even after migration, v2 is genuinely better. Worth knowing:

- **Discriminated unions** with `Field(discriminator=...)`.
- `model_construct()` for fast unsafe construction.
- `Annotated[T, Field(...)]` style.
- Better `Generic[T]` support directly on `BaseModel`.
- `computed_field` for derived fields.
- `TypeAdapter` for non-class validation.
- Strict mode per-field, per-model, per-call.
- 5–50× speedup from Rust.
- `model_validate_json(bytes)` direct path.
- More flexible `model_validator` modes.

If you're starting greenfield, you're getting all of this. If you're maintaining v1, the migration pays off in code clarity and performance.

---

## Common debugging patterns

When something feels wrong:

### Inspect the core schema

```python
print(MyModel.__pydantic_core_schema__)
```

This is the dict Pydantic uses internally. Long, but you can usually spot the issue (wrong type, missing constraint, etc.).

### Print the JSON schema

```python
import json
print(json.dumps(MyModel.model_json_schema(), indent=2))
```

If a field doesn't show up the way you expected (e.g., missing description), this is the truth.

### Inspect the field info

```python
print(MyModel.model_fields)
# {'name': FieldInfo(annotation=str, required=True, ...), ...}
```

Each field's `FieldInfo` has its constraints, default, alias, description, etc.

### Look at the actual validation error

```python
try:
    MyModel.model_validate(data)
except ValidationError as e:
    print(e)                    # human-readable
    print(e.errors())           # structured list of dicts
    print(e.json())             # JSON-serializable
```

`e.errors()` gives you `loc`, `type`, `msg`, `input`, `ctx`, `url` for each problem. The `url` links to the docs explaining the error type.

### When a validator silently fails

If a validator runs but doesn't seem to raise:
- Check that you're returning a value (the most common cause).
- Check that the validator is on the right field (typo).
- Check that the mode is what you expect (`before` vs `after`).
- Check that `@classmethod` is below `@field_validator`.

---

## Things to never do

- **Never** use `Pydantic` for ORM persistence (use SQLAlchemy or Django ORM).
- **Never** put I/O inside validators.
- **Never** subclass `BaseModel` more than 2 levels deep without strong reason.
- **Never** trust LLM JSON output without `model_validate_json` checking it.
- **Never** use `model_construct()` on untrusted data.
- **Never** keep `email-validator` out of your dependencies if you use `EmailStr` (you'll learn at first request).
- **Never** put secrets in fields without `SecretStr`.

---

## Interview-ready checklist

- [ ] You can recite the v1 → v2 cheatsheet for the most common methods (`parse_obj` → `model_validate`, etc.).
- [ ] You know `@field_validator` requires `@classmethod` directly below it.
- [ ] You know to always return from a validator.
- [ ] You can explain `int | None` vs `int | None = None`.
- [ ] You use `default_factory` for any computed default.
- [ ] You don't put I/O in validators.
- [ ] You know `bump-pydantic` exists for automated migration.
- [ ] You know how to inspect `model_fields`, `model_json_schema`, and `__pydantic_core_schema__` for debugging.

---

## Wrap-up of the tutorial

You've now seen Pydantic from the mental model to the deepest application patterns. The core idea — **Pydantic is the boundary layer of modern Python** — is what to internalize. Everything else (types, validators, serialization, schema, settings, perf) is in service of that idea.

The single most-leverage move from here: take a real codebase, find the boundaries (HTTP handlers, queue consumers, file readers, LLM calls), and rewrite them with idiomatic Pydantic. The patterns from this tutorial — discriminated unions, `Annotated[T, AfterValidator(...)]` for domain types, separate request/response models, `pydantic-settings` for config, Pydantic-as-tool-args for LLMs — should feel natural after one or two real applications.

Good luck.
