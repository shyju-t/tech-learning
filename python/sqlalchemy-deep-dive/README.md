# SQLAlchemy — Deep Dive

A staff-level tutorial for **SQLAlchemy 2.0+** (current stable as of May 2026: **2.0.49**, with **2.1.0b2** in beta). Anchored to the modern 2.x API: `DeclarativeBase`, `Mapped[T]`, `mapped_column()`, `select()` / `Session`, async support via `AsyncEngine` / `AsyncSession`. Notes flagged with **[2.1+]** mark features in the upcoming release.

Written for someone fluent in another typed language (and ideally familiar with SQL) who's intermediate in Python. The angle: SQLAlchemy is the most powerful Python ORM/DB toolkit, and it's *deep* — Core (low-level expression language), ORM (full object mapping), session lifecycle, async support, migrations. Knowing it well is what separates "writes Python that talks to a DB" from "designs production data layers."

---

## Why this tutorial exists

The official SQLAlchemy docs are encyclopedic but overwhelming — they describe everything. New users get lost in 1.x vs 2.x patterns, sync vs async, Core vs ORM. This tutorial is the narrative layer: which patterns to reach for, when, and why. Modern (2.x) syntax throughout; 1.x patterns mentioned only for migration purposes.

For the broader Python ecosystem this tutorial is part of:
- [`../expert-syllabus.md`](../expert-syllabus.md) — Python fundamentals
- [`../python-type-system-deep-dive/`](../python-type-system-deep-dive/) — type system (SQLAlchemy 2.x relies heavily)
- [`../pydantic-deep-dive/`](../pydantic-deep-dive/) — Pydantic (often paired with SQLAlchemy at boundaries)
- [`../fastapi-deep-dive/`](../fastapi-deep-dive/) — FastAPI (integrates closely)

---

## Anchor versions

This tutorial is anchored to **SQLAlchemy 2.0.49** (April 2026) for stable patterns. Notes flagged **[2.1+]** mark features in **2.1.0b2** — soon to be the new stable.

Major recent shifts:
- **2.0** (January 2023): the new typed declarative API (`DeclarativeBase`, `Mapped[T]`, `mapped_column()`); the unified `select()` API; Python 3.7+ required.
- **2.1.0** (in beta, May 2026): Python 3.10+ required (3.9 dropped); `greenlet` no longer installed by default (only when async is used); `tstring()` construct for Python 3.14 t-strings; minor breaking changes documented in the migration guide.

If you're on 1.4 or earlier, you should migrate. The 1.x → 2.x migration is well-trodden — see [`12-pitfalls-and-2x-migration.md`](12-pitfalls-and-2x-migration.md).

---

## Contents

| # | File | What you'll learn |
|---|------|-------------------|
| — | [`README.md`](README.md) | This file |
| 00 | [`00-mental-model.md`](00-mental-model.md) | Core vs ORM, the Session, the Unit of Work, vs Django ORM / Tortoise / Prisma |
| 01 | [`01-engine-and-connections.md`](01-engine-and-connections.md) | `create_engine`, connection URLs, pooling, drivers (psycopg, asyncpg) |
| 02 | [`02-declarative-models.md`](02-declarative-models.md) | `DeclarativeBase`, `Mapped[T]`, `mapped_column()`, table args, mixins |
| 03 | [`03-sessions-and-units-of-work.md`](03-sessions-and-units-of-work.md) | Session lifecycle, scoped sessions, identity map, flush vs commit |
| 04 | [`04-querying.md`](04-querying.md) | `select()`, filters, joins, subqueries, aggregates, scalar vs result objects |
| 05 | [`05-relationships.md`](05-relationships.md) | One-to-many, many-to-many, `relationship()`, lazy/eager loading, N+1 |
| 06 | [`06-transactions.md`](06-transactions.md) | Commit/rollback, nested, savepoints, isolation levels |
| 07 | [`07-async.md`](07-async.md) | `AsyncEngine`, `AsyncSession`, `asyncpg`, FastAPI integration |
| 08 | [`08-migrations.md`](08-migrations.md) | Alembic basics, autogenerate, env.py, common patterns |
| 09 | [`09-advanced-patterns.md`](09-advanced-patterns.md) | Hybrid attributes, events, custom types, JSON columns, polymorphism |
| 10 | [`10-performance.md`](10-performance.md) | N+1, eager loading, bulk operations, query profiling |
| 11 | [`11-testing.md`](11-testing.md) | Test DB strategies, transaction rollback, factories, testcontainers |
| 12 | [`12-pitfalls-and-2x-migration.md`](12-pitfalls-and-2x-migration.md) | Common mistakes + full 1.x → 2.x migration cheatsheet |

---

## Suggested learning path

**Full path** (~8–10 hours):
- Day 1: `00`, `01`, `02` — core concepts and model definition
- Day 2: `03`, `04` — session and querying (the hardest parts)
- Day 3: `05`, `06` — relationships and transactions
- Day 4: `07` — async (critical for FastAPI work)
- Day 5: `08`, `11` — migrations and testing
- Day 6: `09`, `10`, `12` — advanced topics, performance, pitfalls

**If you've used another ORM** (Django, Prisma, Hibernate, GORM): read `00` to recalibrate, then jump to `02` and `03`. The session lifecycle is the most-different concept.

**If you're upgrading from 1.x**: jump to `12-pitfalls-and-2x-migration.md` first, then read whichever earlier files cover gaps.

**If you only have one hour**: read `00` (mental model) + `02` (declarative models) + `04` (querying) + `07` (async). That's the minimum viable picture.

---

## Prerequisites

- Comfort reading Python (functions, classes, decorators, type hints).
- Familiarity with SQL — joins, foreign keys, transactions. SQLAlchemy is *not* a SQL replacement; it's a SQL toolkit. If you can't read SQL, learn that first.
- Working PostgreSQL or SQLite for hands-on. Examples assume Postgres for production patterns; SQLite for tests.
- Python type hints comfort (see [`../python-type-system-deep-dive/`](../python-type-system-deep-dive/)).

You do NOT need:
- Existing SQLAlchemy 1.x experience (you might be better off without it).
- ORM theory beyond "objects map to rows."
- FastAPI knowledge (the async file uses it as the example, but you can substitute mentally).

---

## Setup

```bash
# Latest stable
pip install 'sqlalchemy>=2.0,<2.1'

# Postgres async
pip install 'asyncpg' 'sqlalchemy[asyncio]'

# Postgres sync
pip install 'psycopg[binary]'    # psycopg3, modern

# Migration tool
pip install alembic
```

A scratch model:

```python
# scratch.py
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, Session

class Base(DeclarativeBase):
    pass

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    email: Mapped[str] = mapped_column(unique=True)

engine = create_engine("sqlite:///scratch.db", echo=True)
Base.metadata.create_all(engine)

with Session(engine) as session:
    session.add(User(name="Alice", email="a@b.com"))
    session.commit()

    user = session.scalars(select(User).where(User.email == "a@b.com")).first()
    print(user.name)
```

If that runs and prints "Alice," you're set up.

---

## How this tutorial is structured

Each file follows the same shape:

1. **The 60-second summary** — what this file covers.
2. **The mental model** — the *why* before the *what*.
3. **Working code** — runnable, idiomatic.
4. **Tradeoffs and edge cases** — where it bites.
5. **An interview-ready checklist** at the bottom.

All examples use **modern 2.x syntax** unless explicitly comparing to 1.x for migration purposes.

---

**Start here:** [`00-mental-model.md`](00-mental-model.md).
