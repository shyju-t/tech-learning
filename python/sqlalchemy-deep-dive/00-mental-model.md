# 00 — Mental Model

**The 60-second version:** SQLAlchemy is **two libraries in one**: **Core** (a SQL expression language — build queries as Python objects) and **ORM** (object-relational mapper — Python classes ↔ database rows). The ORM is built *on top of* Core. Understanding both layers — and especially the **Session** (the unit-of-work pattern) — is what separates "uses SQLAlchemy" from "designs with it."

---

## Two libraries: Core and ORM

### Core — SQL as Python objects

```python
from sqlalchemy import create_engine, Table, Column, Integer, String, MetaData, select

engine = create_engine("postgresql://...")
metadata = MetaData()

users = Table(
    "users", metadata,
    Column("id", Integer, primary_key=True),
    Column("name", String),
)

with engine.connect() as conn:
    result = conn.execute(select(users).where(users.c.name == "Alice"))
    for row in result:
        print(row.id, row.name)
```

Core gives you: connection pooling, query construction, result handling, schema definition — everything you need to talk to a database without an ORM.

This is what gets used when:
- You need fine-grained SQL control.
- You want to issue raw SELECTs without object overhead.
- You're working with non-mappable structures (analytical queries, ad-hoc).
- You want maximum performance.

### ORM — classes ↔ rows

```python
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, Session

class Base(DeclarativeBase):
    pass

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]

with Session(engine) as session:
    user = session.scalar(select(User).where(User.name == "Alice"))
    user.name = "Alice (updated)"
    session.commit()
```

The ORM:
- Maps classes to tables.
- Tracks changes to objects (the "unit of work").
- Loads related objects via relationships.
- Manages transactions through the Session.

This is what most application code uses. The ORM gives you object-shaped data with type-checked attributes.

### Which to use when

| Use case | Layer |
|----------|-------|
| Application CRUD (most code) | ORM |
| Complex analytical queries | Core (or ORM with `select()`) |
| Bulk inserts of millions of rows | Core (faster, no object overhead) |
| Rich domain logic on entities | ORM |
| Migrations (Alembic) | Core (ORM is built on it) |
| Mostly read-only with object structure | ORM |
| Specialized SQL features (CTEs, window functions) | Either, but Core is more direct |

The ORM is built on Core — there's no "switch modes." You can mix freely. ORM-mapped objects are still backed by Core constructs.

---

## The Session — Unit of Work

The defining concept of the ORM. The Session is *not* a database connection — it's a **workspace** that:

1. **Tracks** every object you `session.add()` or load.
2. **Detects** changes you make to those objects.
3. **Flushes** changes to the database (translating dirty objects into INSERT/UPDATE/DELETE).
4. **Commits** the underlying transaction (or rolls back).

```python
with Session(engine) as session:
    user = User(name="Alice", email="a@b.com")
    session.add(user)              # tracked, but no SQL yet

    user.name = "Alice Smith"      # change detected

    other = session.scalar(...)    # loaded from DB, also tracked
    other.email = "new@b.com"

    session.commit()               # flush + commit: 2 INSERTs/UPDATEs in one transaction
```

You don't manually write `INSERT` or `UPDATE`. The Session figures out what changed and emits the right SQL.

### Identity Map

A key Session feature: it remembers every object it's loaded. Loading the same row twice gives you the *same Python object*:

```python
with Session(engine) as session:
    a = session.get(User, 1)
    b = session.get(User, 1)
    assert a is b    # True — same object, the second call hit the identity map
```

This guarantees consistency: you can't have two stale views of the same row in one Session. It also lets the ORM avoid redundant SELECTs.

### Lifecycle: open → work → commit/rollback → close

```python
session = Session(engine)
try:
    do_work(session)
    session.commit()
except Exception:
    session.rollback()
    raise
finally:
    session.close()
```

The `with` block above is shorthand for the same flow.

For most applications: **a Session per request** is the standard pattern (in FastAPI, via dependencies; in Flask, via Flask-SQLAlchemy's `db.session`). See [`07-async.md`](07-async.md).

---

## SQLAlchemy vs the alternatives

| ORM | Style | Async support | Type integration | Best for |
|-----|-------|--------------|------------------|----------|
| **SQLAlchemy 2.x** | Unit of Work, declarative + imperative | First-class (since 1.4) | Excellent (`Mapped[T]`) | Production Python apps with serious data layers |
| Django ORM | Active Record, ActiveQuery-flavored | Limited (Django 4.1+ async ORM is partial) | OK (Django types, less rich than SQLA 2.0) | Django apps; "framework + ORM bundled" |
| Tortoise ORM | Django-inspired, async-native | First-class | Decent | Async-first apps; smaller scale |
| Peewee | Simple ActiveRecord | None (peewee-async exists) | Limited | Small projects, scripts |
| SQLModel | Pydantic + SQLAlchemy hybrid | First-class | Best for Pydantic boundary | FastAPI apps where you want one model both for API and DB |
| Prisma | Generated client, schema-first | Yes | Excellent | Multi-language teams, schema-first preference |

For Python production work in 2026, **SQLAlchemy 2.x** is the default for serious data layers. Django ORM if you're in a Django shop. SQLModel if your API and DB are tightly coupled. Tortoise / Peewee for niche cases.

---

## Where SQLAlchemy is opinionated

It's worth knowing *what* SQLAlchemy assumes:

### Imperative SQL

SQLAlchemy doesn't pretend SQL doesn't exist. You write something close to SQL, in Python syntax. JOIN, GROUP BY, subqueries, CTEs — all expressed directly. Compare to "ActiveRecord-style" ORMs that hide SQL — SQLAlchemy makes the SQL visible.

### The Session is your friend

Many newcomers fight the Session — calling `commit()` after every operation, sharing Sessions across threads, etc. The right model is "Session per logical unit of work" — usually a request or a script run. Once you internalize this, things click.

### Migrations are external

SQLAlchemy doesn't include a migration tool. Use Alembic (which is by the same author and integrates cleanly). Migrations are first-class — don't skip them. See [`08-migrations.md`](08-migrations.md).

### Lazy loading is opt-in (in 2.x)

SQLAlchemy 1.x defaulted to "lazy loading" relationships — accessing `user.posts` would trigger a SELECT. In 2.x async mode, this is *disabled* by default (no implicit I/O). You must explicitly load relationships via `selectinload` / `joinedload`. This avoids the classic N+1 problem.

For sync code, lazy loading still works — but treat it as a performance footgun and prefer eager loading.

---

## SQLAlchemy 2.0+ design philosophy

The 2.0 release was a major rethink. Highlights:

### Type-driven mapping

```python
class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    email: Mapped[str | None]
```

The annotations *are* the schema. Python's type system infers nullability (`str` vs `str | None`), pyright/mypy verify access, and IDE autocomplete works. This is the biggest improvement over 1.x.

### Unified `select()` API

```python
# 1.x style — Query
session.query(User).filter(User.id == 1).first()

# 2.x style — select()
session.scalar(select(User).where(User.id == 1))
```

`select()` works for both Core and ORM. The 1.x `Query` object is deprecated in 2.x (still works during migration).

### Async support

```python
async with AsyncSession(async_engine) as session:
    user = await session.scalar(select(User).where(User.id == 1))
    user.name = "updated"
    await session.commit()
```

First-class async via `AsyncEngine`, `AsyncSession`, `await` for I/O. See [`07-async.md`](07-async.md).

---

## What you should be able to do after this tutorial

- [ ] Define typed models with `DeclarativeBase` + `Mapped[T]`.
- [ ] Create an engine with proper connection-pool config.
- [ ] Manage a Session through a request (sync or async).
- [ ] Write `select()` queries with filters, joins, aggregations.
- [ ] Use relationships and avoid the N+1 problem with eager loading.
- [ ] Manage transactions cleanly (commit, rollback, savepoints).
- [ ] Set up async with `asyncpg` and integrate into FastAPI.
- [ ] Write Alembic migrations with autogenerate.
- [ ] Test data layers without external DB dependencies (mostly).
- [ ] Diagnose performance issues (N+1, missing indexes, slow plans).
- [ ] Migrate 1.x patterns to 2.x patterns confidently.

---

## A small worked example

A complete tiny CRUD slice in modern SQLAlchemy:

```python
from datetime import datetime, UTC
from sqlalchemy import create_engine, ForeignKey, select
from sqlalchemy.orm import (
    DeclarativeBase, Mapped, mapped_column, relationship, Session,
)

# Base
class Base(DeclarativeBase):
    pass

# Models
class User(Base):
    __tablename__ = "users"
    
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(unique=True)
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(UTC))
    
    posts: Mapped[list["Post"]] = relationship(back_populates="author")

class Post(Base):
    __tablename__ = "posts"
    
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str]
    body: Mapped[str]
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(UTC))
    
    author: Mapped[User] = relationship(back_populates="posts")

# Engine
engine = create_engine("postgresql://...", echo=True)
Base.metadata.create_all(engine)

# Use
with Session(engine) as session:
    # Insert
    alice = User(email="alice@example.com")
    alice.posts.append(Post(title="Hello", body="First post"))
    session.add(alice)
    session.commit()
    
    # Query
    user = session.scalar(select(User).where(User.email == "alice@example.com"))
    print(user.id, user.email)
    print([p.title for p in user.posts])    # lazy load
    
    # Update
    user.email = "alice@new.com"
    session.commit()
    
    # Delete
    session.delete(user)
    session.commit()
```

Things to notice:
- `DeclarativeBase` subclass for all models.
- `Mapped[T]` annotations everywhere — the type system knows the shape.
- `relationship(back_populates=...)` for bi-directional links.
- The `with Session(...)` pattern — open, work, commit, close.
- No raw SQL — but you could see what's emitted via `echo=True`.

---

## Where to look things up

- **Official docs**: [`docs.sqlalchemy.org/en/20/`](https://docs.sqlalchemy.org/en/20/) — comprehensive, the canonical reference.
- **What's New in 2.0**: [`docs.sqlalchemy.org/en/20/changelog/whatsnew_20.html`](https://docs.sqlalchemy.org/en/20/changelog/whatsnew_20.html) — the migration guide.
- **2.1 Beta**: [`docs.sqlalchemy.org/en/21/`](https://docs.sqlalchemy.org/en/21/) — for the upcoming release.
- **Mike Bayer's blog** (the author): occasionally posts deep-dives on architecture decisions.

The official docs are *the* reference. This tutorial is the narrative.

---

## Interview-ready checklist for the mental model

- [ ] You can articulate Core vs ORM in 30 seconds.
- [ ] You can explain the Session as a Unit of Work.
- [ ] You know the identity map prevents two stale views of the same row.
- [ ] You can compare SQLAlchemy to Django ORM, Tortoise, and SQLModel.
- [ ] You know 2.x's typed declarative API is the modern style; 1.x's `declarative_base()` is legacy.
- [ ] You know lazy loading exists but eager loading is the production-safe default.
- [ ] You know Alembic is the migration tool (separate package, same author).

---

**Next up:** [`01-engine-and-connections.md`](01-engine-and-connections.md) — `create_engine`, connection URLs, pooling, and drivers.
