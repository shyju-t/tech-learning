# 02 — Declarative Models

**The 60-second version:** Models inherit from `DeclarativeBase`. Columns are declared as `Mapped[T] = mapped_column(...)`. The type annotation drives the SQL column type and nullability. `relationship()` declares foreign-key links to other tables. Mixins for shared columns (timestamps, soft-delete) are common. This is the modern 2.x pattern; the old `declarative_base()` function is legacy.

---

## The base class

```python
from sqlalchemy.orm import DeclarativeBase

class Base(DeclarativeBase):
    pass
```

`DeclarativeBase` is a class you subclass — modern, type-checker-friendly, no metaclass magic. Every ORM model in your app inherits from your `Base`.

You can customize:

```python
from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
```

Set the naming convention for clean migration names. For deeper config, see [`01-engine-and-connections.md`](01-engine-and-connections.md).

---

## A simple model

```python
from datetime import datetime, UTC
from sqlalchemy.orm import Mapped, mapped_column

class User(Base):
    __tablename__ = "users"
    
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(UTC))
```

The pattern:
- `__tablename__` — the SQL table name.
- `id: Mapped[int] = mapped_column(primary_key=True)` — primary key.
- Other columns: `name: Mapped[type]` with optional `mapped_column()` for column-specific options.

The `Mapped[T]` annotation is **load-bearing**:
- `Mapped[int]` → NOT NULL int column.
- `Mapped[int | None]` → nullable int column.
- `Mapped[str]` → NOT NULL string column.

The type system *and* the database schema both use this annotation.

### Inferred SQL types

| Python type | SQL type |
|-------------|----------|
| `int` | INTEGER |
| `str` | VARCHAR / TEXT (depends on dialect) |
| `bool` | BOOLEAN |
| `float` | FLOAT |
| `datetime` | TIMESTAMP / DATETIME |
| `date` | DATE |
| `time` | TIME |
| `bytes` | BYTEA / BLOB |
| `Decimal` | NUMERIC |
| `UUID` | UUID (Postgres native) |
| `dict` / `list` | JSON / JSONB (with `JSON` / `JSONB` type) |
| `Enum` (subclass) | ENUM |

For specific SQL types, override:

```python
from sqlalchemy import String, Text, Numeric

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))    # VARCHAR(200)
    bio: Mapped[str] = mapped_column(Text, default="")    # TEXT
    balance: Mapped[Decimal] = mapped_column(Numeric(10, 2))    # NUMERIC(10, 2)
```

For Postgres-specific types:

```python
from sqlalchemy.dialects.postgresql import JSONB, ARRAY, UUID

class Document(Base):
    __tablename__ = "documents"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    metadata: Mapped[dict] = mapped_column(JSONB, default=dict)
    tags: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
```

---

## Nullability and defaults

```python
class User(Base):
    __tablename__ = "users"
    
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str]                                              # NOT NULL
    nickname: Mapped[str | None]                                    # NULL allowed
    is_active: Mapped[bool] = mapped_column(default=True)           # default value
    created_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(UTC)                            # callable default
    )
    updated_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),                          # auto-updated on UPDATE
    )
    deleted_at: Mapped[datetime | None] = None                       # nullable, default None
```

Things to know:
- **`Mapped[X]`**: NOT NULL.
- **`Mapped[X | None]`**: NULL allowed.
- **`default=...`**: Python-side default (filled in by SQLAlchemy on INSERT if not provided).
- **`server_default=...`**: SQL-side default (DEFAULT clause in CREATE TABLE).
- **`onupdate=...`**: filled in on UPDATE.
- **`server_onupdate=...`**: SQL-side ON UPDATE clause.

For timestamps, prefer `default=lambda: datetime.now(UTC)` — pure Python, but works.

For server-side defaults that you want enforced at the DB level (so DB inserts from anywhere also get the default):

```python
from sqlalchemy import func

class User(Base):
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
```

`func.now()` becomes `NOW()` in Postgres — server fills in the timestamp.

---

## Primary keys

```python
class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)    # autoincrement int
```

For UUIDs:

```python
import uuid
from sqlalchemy.dialects.postgresql import UUID

class User(Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
```

For composite primary keys:

```python
class UserRole(Base):
    __tablename__ = "user_roles"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id"), primary_key=True)
```

For integer PKs, the default is autoincrement on most dialects.

---

## Foreign keys and relationships

### Foreign key column

```python
from sqlalchemy import ForeignKey

class Post(Base):
    __tablename__ = "posts"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str]
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
```

`ForeignKey("users.id")` — the string refers to the target table.column. SQLAlchemy resolves it during table definition.

### Relationship

```python
from sqlalchemy.orm import relationship

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    posts: Mapped[list["Post"]] = relationship(back_populates="author")

class Post(Base):
    __tablename__ = "posts"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str]
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    author: Mapped[User] = relationship(back_populates="posts")
```

`relationship()` is *not* a column — it's a Python-side accessor that loads related objects. Things to know:

- **`Mapped[list["Post"]]`**: a one-to-many. Loading `user.posts` fetches all posts.
- **`Mapped[User]`**: a many-to-one. Loading `post.author` fetches one user.
- **`back_populates=...`**: bi-directional — both sides know about each other.
- **String reference (`"Post"`)**: forward reference, resolved later.

For deeper relationship patterns (loading strategies, secondary tables, cascades), see [`05-relationships.md`](05-relationships.md).

---

## Cascade and delete behavior

```python
class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    posts: Mapped[list["Post"]] = relationship(
        back_populates="author",
        cascade="all, delete-orphan",
    )
```

`cascade="all, delete-orphan"` says: when a `User` is deleted, also delete its `Post`s. Common cascades:

- **`save-update`**: default — when you `add()` a User, also add its posts.
- **`delete`**: when User is deleted, delete posts.
- **`delete-orphan`**: when a post is removed from `user.posts`, delete it.
- **`all`**: shorthand for `save-update, merge, refresh-expire, expunge, delete`.

Cascade is *Python-side* (the Session does the deletes). For DB-side cascade, use `ondelete` on the foreign key:

```python
class Post(Base):
    __tablename__ = "posts"
    id: Mapped[int] = mapped_column(primary_key=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
```

Now even direct SQL `DELETE FROM users WHERE id = 1` cascades to posts.

The two work differently:
- **Python cascade**: the ORM does it. Hooks fire (e.g., `before_delete`). Slower.
- **DB cascade**: DB does it. Hooks don't fire. Fast.

For most cases, DB-side `ondelete="CASCADE"` is what you want for cleanup; Python cascade `delete-orphan` is for object-graph integrity.

---

## Mixins for cross-cutting concerns

Common pattern: shared columns (timestamps, soft delete, audit fields) extracted into mixins:

```python
from datetime import datetime, UTC
from sqlalchemy.orm import Mapped, mapped_column

class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(UTC))
    updated_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

class SoftDeleteMixin:
    deleted_at: Mapped[datetime | None] = None
    
    @property
    def is_deleted(self) -> bool:
        return self.deleted_at is not None

class User(Base, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
```

`User` now has `id`, `name`, `created_at`, `updated_at`, `deleted_at`, `is_deleted` — without copy-pasting.

The mixins are plain classes (not `Base` subclasses). The model inherits from `Base, ...mixins`.

---

## Indexes and constraints

### Single-column index

```python
from sqlalchemy import Index

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(unique=True, index=True)    # both unique constraint and index
    name: Mapped[str] = mapped_column(index=True)
```

`unique=True` creates a unique constraint (and an index, since unique constraints need indexes). `index=True` creates a regular index.

### Composite index

```python
from sqlalchemy import Index

class Post(Base):
    __tablename__ = "posts"
    id: Mapped[int] = mapped_column(primary_key=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime]
    
    __table_args__ = (
        Index("ix_posts_author_created", "author_id", "created_at"),
    )
```

`__table_args__` is a tuple of additional table-level arguments. For multi-column indexes, unique constraints, check constraints, etc.

### Unique constraint (multi-column)

```python
from sqlalchemy import UniqueConstraint

class UserRole(Base):
    __tablename__ = "user_roles"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id"))
    
    __table_args__ = (
        UniqueConstraint("user_id", "role_id", name="uq_user_roles_user_role"),
    )
```

### Check constraint

```python
from sqlalchemy import CheckConstraint

class Product(Base):
    __tablename__ = "products"
    id: Mapped[int] = mapped_column(primary_key=True)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    
    __table_args__ = (
        CheckConstraint("price >= 0", name="ck_products_price_nonneg"),
    )
```

DB enforces; ORM lets you express it inline.

---

## Enum columns

```python
from enum import Enum
from sqlalchemy import Enum as SQLEnum

class Status(Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    SUSPENDED = "suspended"

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    status: Mapped[Status] = mapped_column(SQLEnum(Status))
```

For Postgres, this creates a real ENUM type. For SQLite, a CHECK constraint.

If you'd rather store as a string (less type-safe but simpler):

```python
class User(Base):
    status: Mapped[str] = mapped_column(default="active")    # rely on app-side checks
```

The `Status` enum gives you the safety; the ENUM type is the DB-side constraint.

---

## JSON columns

```python
from sqlalchemy.dialects.postgresql import JSONB

class Document(Base):
    __tablename__ = "documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    metadata: Mapped[dict] = mapped_column(JSONB, default=dict)
    
    # Or with a typed shape (using JSON for cross-DB):
    settings: Mapped[dict[str, str]] = mapped_column(JSON, default=dict)
```

`JSONB` is Postgres-specific and indexable. `JSON` is the cross-database fallback (text-stored).

For querying JSON:

```python
from sqlalchemy import select

# Postgres JSON path
session.execute(
    select(Document).where(Document.metadata["author"].astext == "Alice")
)
```

JSON columns are flexible but reduce schema clarity. Use them for genuinely-variable data, not as a default for everything.

---

## Polymorphism

For class hierarchies in one table:

```python
class Animal(Base):
    __tablename__ = "animals"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    type: Mapped[str]    # discriminator
    
    __mapper_args__ = {
        "polymorphic_identity": "animal",
        "polymorphic_on": "type",
    }

class Dog(Animal):
    breed: Mapped[str | None] = None
    __mapper_args__ = {"polymorphic_identity": "dog"}

class Cat(Animal):
    is_indoor: Mapped[bool] = mapped_column(default=True)
    __mapper_args__ = {"polymorphic_identity": "cat"}
```

This is "single-table inheritance" — all subclasses in one table, distinguished by `type`. Other styles (joined-table inheritance, concrete-table) are also supported. See [`09-advanced-patterns.md`](09-advanced-patterns.md).

For most apps, you don't need polymorphism. Reach for it only when you genuinely have a class hierarchy.

---

## A worked example: a richer model

```python
from datetime import datetime, UTC
from decimal import Decimal
from enum import Enum
from sqlalchemy import ForeignKey, Index, Numeric, UniqueConstraint, CheckConstraint, func, Enum as SQLEnum
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        server_default=func.now(),
        onupdate=lambda: datetime.now(UTC),
    )

class AppointmentStatus(Enum):
    SCHEDULED = "scheduled"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"
    COMPLETED = "completed"

class Patient(Base, TimestampMixin):
    __tablename__ = "patients"
    
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(unique=True, index=True)
    name: Mapped[str]
    date_of_birth: Mapped[datetime]
    metadata: Mapped[dict] = mapped_column(JSONB, default=dict)
    
    appointments: Mapped[list["Appointment"]] = relationship(
        back_populates="patient",
        cascade="all, delete-orphan",
    )
    
    __table_args__ = (
        CheckConstraint("date_of_birth < CURRENT_DATE", name="ck_patient_dob_past"),
    )


class Doctor(Base, TimestampMixin):
    __tablename__ = "doctors"
    
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    specialty: Mapped[str] = mapped_column(index=True)
    consultation_fee: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    
    appointments: Mapped[list["Appointment"]] = relationship(back_populates="doctor")


class Appointment(Base, TimestampMixin):
    __tablename__ = "appointments"
    
    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"))
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id", ondelete="RESTRICT"))
    scheduled_for: Mapped[datetime]
    duration_minutes: Mapped[int]
    status: Mapped[AppointmentStatus] = mapped_column(
        SQLEnum(AppointmentStatus),
        default=AppointmentStatus.SCHEDULED,
    )
    notes: Mapped[str | None] = None
    
    patient: Mapped[Patient] = relationship(back_populates="appointments")
    doctor: Mapped[Doctor] = relationship(back_populates="appointments")
    
    __table_args__ = (
        UniqueConstraint(
            "doctor_id", "scheduled_for",
            name="uq_appointments_doctor_time",
        ),
        Index(
            "ix_appointments_doctor_date",
            "doctor_id", "scheduled_for",
        ),
        CheckConstraint(
            "duration_minutes > 0 AND duration_minutes <= 240",
            name="ck_appointments_duration",
        ),
    )
```

What this demonstrates:
- `TimestampMixin` for shared columns.
- `Enum` integration with `SQLEnum`.
- `JSONB` for flexible metadata.
- Foreign keys with `ondelete` semantics.
- Composite uniqueness (one doctor can't have two appointments at the same time).
- Check constraints (DOB in the past, duration sensible).
- Indexes for query performance.
- Bi-directional relationships with cascades.

---

## Common pitfalls

### `Mapped[str]` instead of `Mapped[str | None]`

```python
class User(Base):
    bio: Mapped[str]    # NOT NULL — caller must provide bio every time
```

If you intended optional, use `Mapped[str | None] = None`.

### Forgetting `__tablename__`

```python
class User(Base):
    id: Mapped[int] = mapped_column(primary_key=True)
    # no __tablename__ — error at runtime
```

Always set it.

### Mutable defaults

```python
class Document(Base):
    metadata: Mapped[dict] = mapped_column(default={})    # WRONG — shared dict!
```

Use `default=dict` (the callable) or `default_factory`-style:

```python
metadata: Mapped[dict] = mapped_column(default=dict)
metadata: Mapped[dict] = mapped_column(default=lambda: {})    # also fine
```

For lists: `default=list`.

### `default` vs `server_default`

```python
created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(UTC))
# vs
created_at: Mapped[datetime] = mapped_column(server_default=func.now())
```

Both work but differ:
- `default`: SQLAlchemy fills in if the field isn't set on INSERT. Direct DB inserts (from migrations, other clients) won't get the default.
- `server_default`: DDL adds `DEFAULT NOW()`. DB fills in on any insert. More robust.

For app-side defaults that should *always* be set: `server_default`. For Python-only logic: `default`.

### Forgetting bi-directional `back_populates`

```python
class User(Base):
    posts: Mapped[list["Post"]] = relationship()    # one-way

class Post(Base):
    author: Mapped[User] = relationship()    # also one-way

# Modifying user.posts doesn't update post.author and vice versa
```

Use `back_populates` (or the older `backref`):

```python
class User(Base):
    posts: Mapped[list["Post"]] = relationship(back_populates="author")

class Post(Base):
    author: Mapped[User] = relationship(back_populates="posts")
```

Now they're synchronized.

### Putting business logic in models

```python
class User(Base):
    def send_welcome_email(self):    # business logic in the model
        smtp.send(...)
```

Keep models lean — they describe shape, not behavior. Domain logic belongs in services / use cases. The exception: read-only computed properties (`@property` for `full_name`, `is_active`), which are fine.

### Not setting indexes on FK columns

Foreign keys aren't automatically indexed in many databases. If you query by FK frequently (e.g., "all posts for this user"), add an index:

```python
class Post(Base):
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
```

For Postgres, FK columns get an index for the constraint, but it's a *bitmap-friendly* one for FK validation, not always optimal for queries. Explicit index is safer.

### Using `Text` when you need length limits

```python
name: Mapped[str] = mapped_column(Text)    # unbounded
# vs
name: Mapped[str] = mapped_column(String(200))    # VARCHAR(200)
```

For columns where length matters (bio, name, title), use `String(N)` to set a limit at the DB level. Prevents oversized data and gives index scans a hint.

### `ondelete="CASCADE"` vs Python `cascade="..."`

```python
class Post(Base):
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))    # default: ON DELETE NO ACTION

class User(Base):
    posts: Mapped[list["Post"]] = relationship(cascade="all, delete-orphan")    # Python-side
```

If you `DELETE FROM users WHERE id = 1` directly in SQL, the Python cascade doesn't fire — Postgres errors with an FK violation.

For robust cleanup, set `ondelete="CASCADE"` on the FK *and* `cascade="all, delete-orphan"` on the relationship. Both layers handle different scenarios.

---

## Interview-ready checklist

- [ ] You can write a model with `DeclarativeBase`, `Mapped[T]`, `mapped_column()`.
- [ ] You know `Mapped[X]` is NOT NULL; `Mapped[X | None]` is nullable.
- [ ] You use `default=lambda: ...` or `default=dict` for callable defaults.
- [ ] You use `server_default=func.now()` for DB-enforced defaults.
- [ ] You can declare relationships with `back_populates`.
- [ ] You set `__table_args__` for indexes and constraints.
- [ ] You use mixins for shared columns.
- [ ] You set `ondelete` on FK + `cascade` on relationship for proper cleanup.

---

**Next up:** [`03-sessions-and-units-of-work.md`](03-sessions-and-units-of-work.md) — Session lifecycle, identity map, flush vs commit.
