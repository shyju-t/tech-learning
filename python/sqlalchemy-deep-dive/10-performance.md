# 10 — Performance

**The 60-second version:** The biggest SQLAlchemy performance wins are: (1) **eager-load relationships** to avoid N+1; (2) **bulk operations** (`insert(...).values([...])`) for thousands of rows; (3) **proper indexes** at the DB level; (4) **query profiling** with `EXPLAIN` and slow-query logs. Most performance issues are at the SQL layer, not the ORM. Profile before optimizing.

---

## The N+1 problem

By far the most common ORM perf bug.

```python
users = session.scalars(select(User)).all()    # 1 query
for user in users:
    print(len(user.posts))    # one query per user — N more queries!
```

For 100 users: 1 + 100 = 101 queries. Each takes a few ms — total can easily be 200ms+.

### Detection

- **`echo=True`** in dev shows every query — N+1 is glaringly obvious.
- **APM tools** (Datadog, New Relic, Honeycomb) flag repeating queries.
- **Test query counts**:
  ```python
  from sqlalchemy import event
  
  query_count = 0
  
  @event.listens_for(engine, "after_cursor_execute")
  def count(*args, **kwargs):
      nonlocal query_count
      query_count += 1
  
  # Run code
  assert query_count <= 5, f"Too many queries: {query_count}"
  ```

### Fix: eager loading

```python
from sqlalchemy.orm import selectinload

users = session.scalars(
    select(User).options(selectinload(User.posts))
).all()
# 2 queries total: one for users, one for all posts in IN clause
```

For more, see [`05-relationships.md`](05-relationships.md). The summary:
- **`selectinload`** for one-to-many — 2 queries total, scales linearly.
- **`joinedload`** for many-to-one and one-to-one — 1 query with JOIN.
- **`raiseload`** in defensive code — error on lazy load.
- For async, lazy load isn't even allowed — must always eager-load.

### Defensive default: `lazy="raise_on_sql"`

```python
class User(Base):
    posts: Mapped[list["Post"]] = relationship(lazy="raise_on_sql")
```

Forgetting to eagerly load now errors — better than silent N+1 in production.

---

## Bulk operations

Row-by-row INSERT through ORM is slow:

```python
# SLOW — one INSERT per row
for data in records:
    user = User(**data)
    session.add(user)
session.commit()
```

For 10,000 rows: each INSERT is ~1ms → 10 seconds.

Bulk via Core:

```python
from sqlalchemy import insert

stmt = insert(User).values([{"email": "...", "name": "..."} for _ in range(10000)])
session.execute(stmt)
session.commit()
# Single INSERT with all rows; takes ~50ms
```

### `add_all` vs Core insert

```python
# ORM bulk (still tracks objects)
session.add_all([User(**d) for d in data])
session.commit()

# Core bulk (no ORM object overhead)
session.execute(insert(User), data)
session.commit()
```

The Core version is significantly faster — no Python object creation, no identity map. For loading large datasets without needing the resulting objects, prefer Core.

### Bulk update

```python
from sqlalchemy import update

stmt = update(User).where(User.is_active == False).values(deleted_at=datetime.now(UTC))
session.execute(stmt)
session.commit()
```

Single UPDATE statement affects all matching rows; vastly faster than loading + mutating + flushing.

### Bulk delete

```python
from sqlalchemy import delete

stmt = delete(User).where(User.deleted_at.is_not(None))
session.execute(stmt)
session.commit()
```

### Massive imports: COPY (Postgres) or LOAD DATA INFILE (MySQL)

For millions of rows, even bulk SQL is slow. Use the database's native bulk loader:

```python
import csv
import io
from sqlalchemy import create_engine

engine = create_engine(...)

# Postgres COPY
with engine.connect() as conn:
    with conn.connection.cursor() as cursor:
        cursor.copy_expert("COPY users (email, name) FROM STDIN WITH CSV", csv_file)
    conn.commit()
```

`COPY` is 10x faster than batched INSERTs for large data. For CSVs from external sources, use it.

---

## Indexes

The DB-level performance lever. Without indexes:

```sql
SELECT * FROM users WHERE email = 'alice@example.com';
-- Sequential scan: O(N) for N rows
```

With an index on `email`:

```sql
-- Index scan: O(log N)
```

Add indexes:

```python
class User(Base):
    email: Mapped[str] = mapped_column(unique=True, index=True)    # both unique and indexed
    last_login_at: Mapped[datetime] = mapped_column(index=True)
    
    __table_args__ = (
        Index("ix_users_status_email", "status", "email"),
    )
```

### When to index

- **Foreign key columns** (often queried).
- **Columns in `WHERE` clauses** of frequent queries.
- **Columns used in `ORDER BY`** (especially with `LIMIT`).
- **Multi-column indexes** for composite filters.
- **Unique columns** (already indexed by the unique constraint).

### When NOT to index

- **Tiny tables** (< 1000 rows). Sequential scan is fine.
- **Columns rarely queried**. Indexes cost write performance.
- **Heavily-updated columns**. Each update updates the index.

Profile first. Adding an index that's never used is pure cost.

### Postgres-specific indexes

```python
from sqlalchemy import Index
from sqlalchemy.dialects.postgresql import JSONB

class Document(Base):
    metadata: Mapped[dict] = mapped_column(JSONB)
    
    __table_args__ = (
        # GIN index on JSONB for `@>` (contains) queries
        Index("ix_documents_metadata", "metadata", postgresql_using="gin"),
        # Partial index — only active rows
        Index("ix_documents_active", "id", postgresql_where=text("deleted_at IS NULL")),
    )
```

GIN, GIST, BRIN, partial, expression indexes — Postgres has many specialized index types. Reach for them when query plans show seq scans on filterable conditions.

---

## EXPLAIN and query plans

For any slow query, check the plan:

```sql
EXPLAIN ANALYZE SELECT * FROM users WHERE email = 'alice@example.com';
```

In SQLAlchemy:

```python
from sqlalchemy import text

result = session.execute(
    text("EXPLAIN ANALYZE SELECT * FROM users WHERE email = :email"),
    {"email": "alice@example.com"}
)
for row in result:
    print(row)
```

What to look for:
- **Seq Scan**: bad if filtering — needs an index.
- **Index Scan**: good.
- **Bitmap Heap Scan**: ok for many matching rows.
- **Nested Loop**: bad for big joins; consider hash/merge join indexes.

For deep query analysis, dump the plan to a tool like `pgmustard` or `explain.depesz.com` — they visualize hotspots.

---

## Slow query logging

Production monitoring:

```python
import time
import logging
from sqlalchemy import event

@event.listens_for(engine, "before_cursor_execute")
def before_cursor_execute(conn, cursor, statement, parameters, context, executemany):
    context._start_time = time.perf_counter()

@event.listens_for(engine, "after_cursor_execute")
def after_cursor_execute(conn, cursor, statement, parameters, context, executemany):
    elapsed = time.perf_counter() - context._start_time
    if elapsed > 0.1:    # log queries > 100ms
        logging.warning(
            "slow query",
            extra={"duration_seconds": elapsed, "statement": statement[:200]},
        )
```

Plus `pg_stat_statements` (Postgres extension) for query-level stats:

```sql
SELECT query, calls, total_time, mean_time, rows
FROM pg_stat_statements
ORDER BY mean_time DESC
LIMIT 20;
```

Shows the slowest queries by average duration.

---

## Connection pool tuning

```python
engine = create_engine(
    url,
    pool_size=20,           # base
    max_overflow=10,        # extra under load
    pool_timeout=30,        # wait for a connection
    pool_recycle=3600,      # recycle connections older than 1h
    pool_pre_ping=True,     # validate before use
)
```

Symptoms of exhausted pool:
- Requests time out waiting for a connection.
- `QueuePool limit of size X overflow Y reached` errors.

Fix: raise `pool_size` (and verify DB `max_connections` allows it). For high-concurrency apps, consider PgBouncer.

For sizing rules of thumb, see [`01-engine-and-connections.md`](01-engine-and-connections.md).

---

## Streaming large result sets

Don't load 1M rows into memory:

```python
# WRONG
all_rows = session.scalars(select(User)).all()    # 1M Python objects

# RIGHT — iterate
for user in session.scalars(select(User)):
    process(user)
```

For async:

```python
result = await session.stream_scalars(select(User))
async for user in result:
    process(user)
```

`stream_scalars` doesn't load everything; the cursor stays open and rows arrive in batches.

For Core results:

```python
result = session.execute(select(User).execution_options(yield_per=1000))
for partition in result.partitions():
    for row in partition:
        process(row)
```

`yield_per` controls batch size. Combined with `partitions()`, you process in chunks.

---

## `model_construct` for trusted data (skipping validation)

Pydantic side-note: when loading from your own DB into Pydantic models, skip validation for speed:

```python
from .models import User    # SQLAlchemy
from .schemas import UserResponse    # Pydantic

users = session.scalars(select(User)).all()
responses = [UserResponse.model_construct(**user.__dict__) for user in users]
```

`model_construct` skips validation — much faster than `model_validate`. Safe if the DB data is trusted.

For more, see [`../pydantic-deep-dive/09-performance-and-internals.md`](../pydantic-deep-dive/09-performance-and-internals.md).

---

## Profiling SQLAlchemy

For app-level profiling:

```python
import cProfile

cProfile.run("my_db_function()", "prof.out")

# Then:
# pip install snakeviz
# snakeviz prof.out
```

Look for time in:
- `sqlalchemy.engine` — connection overhead.
- `sqlalchemy.orm.query` — query construction.
- `sqlalchemy.orm.loading` — result hydration.
- `sqlalchemy.dialects.X.cursor` — DB driver.

Common findings:
- **Result hydration is slow**: too many ORM objects. Use Core or `model_construct`.
- **Query construction is slow**: complex queries; consider raw SQL.
- **Driver is slow**: switch to a faster driver (psycopg → asyncpg).

For DB-level profiling, use `pg_stat_statements` and `EXPLAIN`.

---

## Read replicas

For read-heavy workloads, route reads to a replica:

```python
write_engine = create_async_engine("postgresql+asyncpg://primary/db")
read_engine = create_async_engine("postgresql+asyncpg://replica/db")

WriteSession = async_sessionmaker(write_engine, expire_on_commit=False)
ReadSession = async_sessionmaker(read_engine, expire_on_commit=False)

# Use ReadSession for reads:
async with ReadSession() as session:
    users = await session.scalars(select(User))

# Use WriteSession for writes:
async with WriteSession() as session, session.begin():
    session.add(User(...))
```

Caveats:
- **Replica lag**: replica may be milliseconds behind. Read-after-write may show stale data.
- **Connection overhead**: separate pool per engine.

For most apps, sticking with one DB is simpler. Reach for replicas when you have measured load issues.

---

## Caching

Caching beats query optimization for hot reads. Patterns:

### Application-level cache

```python
from functools import lru_cache

@lru_cache(maxsize=1000)
def get_user_role(user_id: int) -> str:
    with Session(engine) as session:
        return session.scalar(select(User.role).where(User.id == user_id))
```

For per-process caching of small, mostly-static data.

### Redis cache

```python
async def get_user(user_id: int) -> User | None:
    cached = await redis.get(f"user:{user_id}")
    if cached:
        return User.model_validate_json(cached)
    
    user = await session.get(User, user_id)
    if user:
        await redis.set(f"user:{user_id}", user.model_dump_json(), ex=3600)
    return user
```

For shared cache across instances. Add invalidation logic on writes.

### Query result cache

For idempotent expensive queries (analytics dashboards), cache the result.

```python
from cachetools import TTLCache

dashboard_cache = TTLCache(maxsize=100, ttl=300)

def get_dashboard(date: date):
    if date in dashboard_cache:
        return dashboard_cache[date]
    result = expensive_dashboard_query(date)
    dashboard_cache[date] = result
    return result
```

For broader caching strategies, see ETag / HTTP-level caching too — they're often easier and as effective.

---

## Anti-patterns to avoid

### Loading then filtering in Python

```python
# Loads all, filters in Python
users = session.scalars(select(User)).all()
active = [u for u in users if u.is_active]
```

Always push to SQL:

```python
active = session.scalars(select(User).where(User.is_active)).all()
```

### Counting via Python

```python
count = len(session.scalars(select(User)).all())    # loads all rows!
```

Use `func.count`:

```python
from sqlalchemy import func, select

count = session.scalar(select(func.count(User.id)))
```

### Calling `commit()` in a loop

```python
for user in users:
    session.add(user)
    session.commit()    # one transaction per user — slow!
```

Batch:

```python
for user in users:
    session.add(user)
session.commit()    # one transaction
```

### Implicit conversions in WHERE

```python
session.scalars(select(User).where(User.created_at > "2026-01-01"))
```

The string gets cast in Python; some dialects can't optimize this. Use a real `datetime`:

```python
session.scalars(select(User).where(User.created_at > datetime(2026, 1, 1, tzinfo=UTC)))
```

### Building queries with f-strings

```python
session.execute(text(f"SELECT * FROM users WHERE name = '{name}'"))
```

SQL injection. Use parameter binding (already covered in [`04-querying.md`](04-querying.md)).

### Using `func.lower(...)` to ignore case (instead of indexing)

```python
session.scalars(select(User).where(func.lower(User.email) == email.lower()))
```

This bypasses any index on `email`. Add a functional index, or store emails lowercased.

### Selecting columns you don't need

```python
session.scalars(select(User)).all()    # all columns
```

For large tables with rarely-used columns, select specific columns:

```python
result = session.execute(select(User.id, User.name)).all()
```

Or use `defer()` for the ORM:

```python
from sqlalchemy.orm import defer

session.scalars(select(User).options(defer(User.bio))).all()    # don't load bio
```

---

## Performance checklist (production-ready)

- [ ] Eager-load relationships you'll access (no N+1).
- [ ] Set `lazy="raise_on_sql"` defensively.
- [ ] Index foreign keys, query-filter columns, ORDER BY columns.
- [ ] Bulk operations for >100 rows.
- [ ] Use COPY / LOAD DATA for >10k rows.
- [ ] Pool sized appropriately for workload.
- [ ] Slow query logging in place.
- [ ] `EXPLAIN ANALYZE` slow queries.
- [ ] Streaming for huge result sets.
- [ ] Cache hot reads.
- [ ] Profile before optimizing — don't guess.

---

## Common pitfalls

### Premature optimization

The biggest performance traps come from speculation, not measurement. Add an N+1 guard test, then deal with profiled bottlenecks.

### Adding indexes blindly

Each index slows writes and uses disk. Only add indexes that demonstrably speed up a real query.

### Hot-row contention

A counter row updated by every request is a contention point. Either:
- Atomic UPDATE: `UPDATE counters SET value = value + 1 WHERE id = 1`.
- Move to Redis / dedicated counter service.
- Use `SKIP LOCKED` patterns for queue-style work.

### Long-running transactions

Hold a transaction during a slow operation → blocks others, table bloat. Get in, get out:

```python
def process(user_id):
    with Session(engine) as session:
        user = session.get(User, user_id)
        data = extract(user)
    
    result = expensive_compute(data)    # outside transaction
    
    with Session(engine) as session, session.begin():
        user = session.get(User, user_id)
        user.result = result
```

### Forgetting `pool_pre_ping`

After DB restart, every connection in your pool is dead. Without pre-ping, every request errors. Always enable.

### Using ORM for ETL / bulk pipelines

For batch jobs processing millions of rows, the ORM's per-row overhead dominates. Use Core, raw SQL, or specialized tools (Dask, polars).

---

## Interview-ready checklist

- [ ] You can articulate the N+1 problem and how to detect/fix it.
- [ ] You use bulk INSERT/UPDATE/DELETE for thousands of rows.
- [ ] You can read an `EXPLAIN ANALYZE` plan.
- [ ] You set up slow-query logging.
- [ ] You know when to add an index and when not to.
- [ ] You stream large result sets instead of loading them all.
- [ ] You profile before optimizing.
- [ ] You know connection pool sizing affects DB max_connections.

---

**Next up:** [`11-testing.md`](11-testing.md) — DB testing strategies and patterns.
