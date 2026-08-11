# 09 — Advanced Patterns

**The 60-second version:** This file covers the SQLAlchemy features you'll reach for occasionally — hybrid attributes (computed properties that work in queries), event hooks (run code on commit/flush), custom types (column types beyond built-ins), JSON column patterns, polymorphism (single-table / joined-table inheritance). Skip if you're new; come back when you need them.

---

## Hybrid attributes

A `@hybrid_property` is a Python property that *also* works in SQL queries:

```python
from sqlalchemy import select
from sqlalchemy.ext.hybrid import hybrid_property

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    first_name: Mapped[str]
    last_name: Mapped[str]
    
    @hybrid_property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"

# At Python level:
user.full_name    # "Alice Smith"

# In SQL:
session.scalar(select(User).where(User.full_name == "Alice Smith"))
# SELECT * FROM users WHERE first_name || ' ' || last_name = 'Alice Smith'
```

The hybrid is *both* a Python property and a SQL expression. SQLAlchemy generates the right SQL when you use it in a query.

For more control, define the SQL expression separately:

```python
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy import func

class User(Base):
    first_name: Mapped[str]
    last_name: Mapped[str]
    
    @hybrid_property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"
    
    @full_name.expression
    @classmethod
    def full_name(cls):
        return func.concat(cls.first_name, " ", cls.last_name)
```

The `@full_name.expression` defines what to use in a query (vs the property which is for instance access).

Useful when:
- The Python and SQL versions differ significantly.
- The Python uses methods that don't translate directly.

For most cases, the simple form is enough.

---

## Event hooks

SQLAlchemy emits events you can hook into. Common ones:

```python
from sqlalchemy import event

@event.listens_for(User, "before_insert")
def before_insert(mapper, connection, target):
    target.created_at = datetime.now(UTC)

@event.listens_for(User, "before_update")
def before_update(mapper, connection, target):
    target.updated_at = datetime.now(UTC)
```

Common events:
- **`before_insert` / `after_insert`**: per-row INSERT.
- **`before_update` / `after_update`**: per-row UPDATE.
- **`before_delete` / `after_delete`**: per-row DELETE.
- **Session events**: `before_flush`, `after_flush`, `before_commit`, `after_commit`, etc.
- **Engine / connection events**: `before_cursor_execute`, `after_cursor_execute` (for query timing — see [`01-engine-and-connections.md`](01-engine-and-connections.md)).

### When to use

- **Audit trails**: log every change to certain tables.
- **Auto-set timestamps**: `created_at`, `updated_at`.
- **Cascade non-DB side effects**: invalidate cache, send notifications.
- **Soft delete**: intercept DELETE, set `deleted_at` instead.

### When not to

- **Business logic**: keep it in the service layer.
- **Cross-cutting validation**: better as Pydantic at the boundary.
- **Heavy work**: events run synchronously and slow down the DB layer.

For audit and timestamp use cases, events are great. For everything else, prefer explicit code.

---

## Custom column types

SQLAlchemy lets you define custom types — wrappers around existing column types with custom logic:

```python
from sqlalchemy.types import TypeDecorator, String

class StringEnum(TypeDecorator):
    """Stores Python Enum as a string column."""
    impl = String
    cache_ok = True
    
    def __init__(self, enum_class, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.enum_class = enum_class
    
    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        return value.value    # Enum → string
    
    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return self.enum_class(value)    # string → Enum
```

Use:

```python
class Status(Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"

class User(Base):
    status: Mapped[Status] = mapped_column(StringEnum(Status, length=20))
```

Custom types are powerful but rarely needed — the built-in types and `Enum` cover most cases.

Common custom-type uses:
- **Money**: store as `Numeric` but expose as `Decimal` with currency.
- **Phone numbers**: validate / normalize on the way in.
- **Encrypted columns**: encrypt on `process_bind_param`, decrypt on `process_result_value`.

For PostgreSQL JSONB with typed access, see below.

---

## JSON columns

```python
from sqlalchemy.dialects.postgresql import JSONB

class Document(Base):
    __tablename__ = "documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    metadata: Mapped[dict] = mapped_column(JSONB, default=dict)
```

### Querying JSON

```python
# Get a key
session.scalar(
    select(Document).where(Document.metadata["author"].astext == "Alice")
)

# Path query
session.scalar(
    select(Document).where(Document.metadata["nested"]["key"].astext == "value")
)

# Type cast
session.scalar(
    select(Document).where(
        Document.metadata["age"].astext.cast(Integer) > 18
    )
)

# JSON operators (Postgres-specific)
session.scalars(
    select(Document).where(Document.metadata.has_key("tag"))
)

session.scalars(
    select(Document).where(Document.metadata.contains({"status": "active"}))
)
```

### Mutation tracking

JSON columns are tricky — by default, mutating the *contents* doesn't trigger an UPDATE:

```python
doc = session.get(Document, 1)
doc.metadata["new_key"] = "value"    # change not tracked!
session.commit()                      # nothing happens
```

The fix: replace the whole dict, or use `MutableDict`:

```python
# Option 1: replace
doc.metadata = {**doc.metadata, "new_key": "value"}    # tracked
session.commit()

# Option 2: use MutableDict
from sqlalchemy.ext.mutable import MutableDict

class Document(Base):
    metadata: Mapped[dict] = mapped_column(MutableDict.as_mutable(JSONB), default=dict)

doc.metadata["new_key"] = "value"    # now tracked
session.commit()
```

`MutableDict.as_mutable()` wraps the JSON to detect mutations. Slight overhead but avoids surprises.

### When to use JSON columns

- **Truly variable shapes**: data that legitimately doesn't fit fixed columns.
- **Configuration**: per-row settings that vary.
- **External integration data**: webhook payloads, third-party metadata.

When NOT:
- **Anything you'll query frequently**: relational columns are faster, indexed naturally.
- **Anything with stable shape**: use real columns; the schema is documentation.
- **Anything you'd want to enforce constraints on**: JSON makes constraints hard.

JSON is the relational antipattern's escape hatch. Use deliberately.

---

## Polymorphism (inheritance)

Three styles:

### Single-table inheritance

All subclasses in one table, distinguished by a discriminator:

```python
class Animal(Base):
    __tablename__ = "animals"
    id: Mapped[int] = mapped_column(primary_key=True)
    type: Mapped[str]    # discriminator
    name: Mapped[str]
    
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

All in one table; subclass-specific columns are nullable. Pros: simple, fast queries. Cons: nullable columns for subclass-specific fields.

### Joined-table inheritance

Each subclass has its own table, joined on the parent's PK:

```python
class Animal(Base):
    __tablename__ = "animals"
    id: Mapped[int] = mapped_column(primary_key=True)
    type: Mapped[str]
    name: Mapped[str]
    __mapper_args__ = {"polymorphic_identity": "animal", "polymorphic_on": "type"}

class Dog(Animal):
    __tablename__ = "dogs"
    id: Mapped[int] = mapped_column(ForeignKey("animals.id"), primary_key=True)
    breed: Mapped[str]
    __mapper_args__ = {"polymorphic_identity": "dog"}
```

Each subclass has its own table. Pros: clean schema, no nullable subclass columns. Cons: queries do JOINs.

### Concrete-table inheritance

Each subclass has its own complete table; no join:

Less common; rarely the right choice in modern apps.

### When to use polymorphism

Most apps don't need it. Reach for it when:
- You have a clear class hierarchy with shared columns.
- Subclasses share enough behavior to warrant a base class.
- The polymorphic dispatch (loading the right subclass) is useful.

When not:
- "I have many types of users" → use a `type` column without polymorphism, dispatch in code.
- "I have many event types" → use discriminated unions in Pydantic instead, or one table per event type.

Polymorphism is conceptually elegant but adds complexity. Use sparingly.

---

## Soft deletes

Pattern: mark deleted with a column instead of actually deleting:

```python
class SoftDeleteMixin:
    deleted_at: Mapped[datetime | None] = None

class User(Base, SoftDeleteMixin):
    ...
```

To exclude deleted by default, add a query filter:

```python
from sqlalchemy.orm import with_loader_criteria

# Or via event:
@event.listens_for(Session, "do_orm_execute")
def filter_deleted(execute_state):
    if execute_state.is_select and not execute_state.execution_options.get("include_deleted"):
        execute_state.statement = execute_state.statement.options(
            with_loader_criteria(SoftDeleteMixin, lambda cls: cls.deleted_at.is_(None), include_aliases=True)
        )
```

Or simpler: filter explicitly in queries.

```python
def list_active_users(session):
    return session.scalars(
        select(User).where(User.deleted_at.is_(None))
    ).all()
```

The explicit form is less magical. The auto-filter form is convenient but can hide deleted rows in unexpected places (use `include_deleted=True` execution option to bypass).

---

## Multi-tenancy

Common patterns:

### Schema per tenant

Each tenant has its own DB schema (`tenant_a.users`, `tenant_b.users`). SQLAlchemy supports schema switching:

```python
class User(Base):
    __tablename__ = "users"
    __table_args__ = {"schema": "tenant_a"}    # or set dynamically
```

For dynamic schemas, you'd reflect tables per tenant or set a translate map.

### Row-level (tenant_id column)

Each table has a `tenant_id`; queries filter by it:

```python
class User(Base):
    tenant_id: Mapped[int] = mapped_column(index=True)
    ...

class TenantSession:
    def __init__(self, session: Session, tenant_id: int):
        self.session = session
        self.tenant_id = tenant_id
    
    def query_users(self):
        return self.session.scalars(
            select(User).where(User.tenant_id == self.tenant_id)
        )
```

Combined with a `with_loader_criteria` filter for safety (so you can't accidentally cross tenants).

For simple multi-tenancy, row-level is the default. For strict isolation (regulatory), consider schema or DB per tenant.

---

## Connection pool tuning

For specialized workloads:

### Read replicas

```python
from sqlalchemy.orm import sessionmaker

primary_engine = create_engine("postgresql://primary/db")
replica_engine = create_engine("postgresql://replica/db")

# Different sessions for read vs write
WriteSession = sessionmaker(bind=primary_engine)
ReadSession = sessionmaker(bind=replica_engine)
```

For automatic routing, `Session.bind_mapper` lets you bind specific tables to specific engines.

### Per-tenant DB

```python
def get_engine_for_tenant(tenant_id: int):
    return engines[tenant_id]    # mapping from tenant to engine

def get_session(tenant_id: int):
    return Session(bind=get_engine_for_tenant(tenant_id))
```

For "DB per tenant" architectures.

---

## Async-specific advanced

### Read-only sessions

```python
from sqlalchemy.ext.asyncio import async_sessionmaker

ReadOnlySession = async_sessionmaker(
    engine,
    expire_on_commit=False,
    autoflush=False,
)
```

`autoflush=False` prevents accidental writes; combine with read-only routes.

### Streaming results

For huge result sets:

```python
async with AsyncSession(engine) as session:
    result = await session.stream_scalars(select(User))
    async for user in result:
        process(user)
```

`stream_scalars` returns rows one at a time without loading all into memory. Useful for batch processing of millions of rows.

---

## A worked example: an audited model

Combining several patterns:

```python
from datetime import datetime, UTC
from sqlalchemy import event
from sqlalchemy.orm import Session

class Audit(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    table_name: Mapped[str]
    row_id: Mapped[int]
    operation: Mapped[str]    # INSERT / UPDATE / DELETE
    changes: Mapped[dict] = mapped_column(JSONB, default=dict)
    user_id: Mapped[int | None] = None
    occurred_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(UTC))


def audit_event(table_name: str, operation: str):
    def hook(mapper, connection, target):
        # Emit audit row in the same connection (same transaction)
        connection.execute(
            insert(Audit.__table__).values(
                table_name=table_name,
                row_id=target.id,
                operation=operation,
                changes={"...": "..."},    # extract changed columns
                occurred_at=datetime.now(UTC),
            )
        )
    return hook


# Register for User model:
event.listen(User, "after_insert", audit_event("users", "INSERT"))
event.listen(User, "after_update", audit_event("users", "UPDATE"))
event.listen(User, "after_delete", audit_event("users", "DELETE"))
```

Now every change to `User` writes an audit row in the same transaction. Auditing comes for free; the service code doesn't know.

For a production version: wire in user context (via context vars), batch audit events, handle bulk operations differently.

---

## Common pitfalls

### Hybrid attribute that doesn't translate to SQL

```python
class User(Base):
    @hybrid_property
    def is_recent(self):
        return self.created_at > datetime.now() - timedelta(days=7)
```

`datetime.now()` evaluates in Python — at query time, the SQL would have a stale value. Define the `expression` separately:

```python
@is_recent.expression
@classmethod
def is_recent(cls):
    return cls.created_at > func.now() - timedelta(days=7)
```

Now SQL sees `NOW() - interval`.

### Event hooks with side effects that can fail

```python
@event.listens_for(User, "after_insert")
def send_welcome_email(mapper, connection, target):
    smtp.send(target.email, "Welcome!")    # network call!
```

If SMTP fails, the transaction rolls back — but the SMTP attempt happened. Worse, slow SMTP makes every INSERT slow.

Better: use `after_commit` event + queue:

```python
@event.listens_for(Session, "after_commit")
def trigger_emails(session):
    for obj in session.identity_map.values():
        if isinstance(obj, User) and obj._just_inserted:
            queue.enqueue(send_welcome_email, obj.email)
```

Even better: don't use events for this. Service-layer code is clearer.

### JSON column mutation not detected

Use `MutableDict.as_mutable()` or replace the dict whole.

### Polymorphism complexity

Single-table inheritance with many subclasses leads to wide tables with mostly-null columns. Joined-table inheritance leads to JOINs on every query. Pick deliberately; both have tradeoffs.

### Custom types you can't reverse

If `process_bind_param` does X and `process_result_value` doesn't perfectly invert it, your data is corrupted. Test the round-trip.

---

## Interview-ready checklist

- [ ] You can use `@hybrid_property` for properties that work in queries.
- [ ] You can write a `before_insert` / `after_insert` event hook.
- [ ] You know `MutableDict.as_mutable()` for tracking JSON column mutations.
- [ ] You can choose between single-table and joined-table inheritance.
- [ ] You can implement soft delete via a mixin + query filter.
- [ ] You know event-based audit trails are a valid pattern.
- [ ] You don't put I/O in event hooks.

---

**Next up:** [`10-performance.md`](10-performance.md) — N+1, eager loading, bulk operations, profiling.
