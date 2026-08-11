# 04 — Querying

**The 60-second version:** The unified `select()` API is the entry point. Filter with `.where()`, sort with `.order_by()`, paginate with `.limit().offset()`. Use `session.scalars(stmt).first()` for "load one or None," `session.scalars(stmt).all()` for "load list." Joins are explicit; aggregates use `func.count()`, `func.sum()`. The legacy `Query` API still works in 2.x but is deprecated.

---

## The basics

```python
from sqlalchemy import select

# All users
stmt = select(User)
users = session.scalars(stmt).all()    # list[User]

# Filtered
stmt = select(User).where(User.is_active)
active_users = session.scalars(stmt).all()

# Single row by PK (shortcut)
user = session.get(User, 42)    # User | None

# Single row by criterion
user = session.scalar(select(User).where(User.email == "a@b.com"))

# First match (allows multiple)
user = session.scalars(select(User).where(User.is_active)).first()

# All matches
users = list(session.scalars(stmt))    # iterator → list
```

The pattern:
1. **Build** a `select()` statement.
2. **Execute** via `session.scalars()` (single column / model) or `session.execute()` (multi-column / row).
3. **Iterate** results — `.first()`, `.one()`, `.all()`, or just iterate.

---

## `scalar`, `scalars`, `execute` — what's the difference?

| Method | Returns | When to use |
|--------|---------|-------------|
| `session.execute(stmt)` | `Result` (rows of N-column tuples) | Multi-column SELECT (joins, aggregates) |
| `session.scalars(stmt)` | iterator of one column (or model) | Loading models, single-column results |
| `session.scalar(stmt)` | one value or None | Single-row, single-column queries |
| `session.get(Model, pk)` | Model or None | Lookup by primary key |

```python
# Loading a User (one column = User model)
session.scalar(select(User).where(User.id == 1))    # User | None

# Multi-column query
result = session.execute(
    select(User.name, User.email).where(User.id == 1)
)
row = result.one()
print(row.name, row.email)

# Aggregate
total = session.scalar(select(func.count(User.id)))    # int
```

`session.scalar(...)` is shorthand for "first row's first column." Use it when you know there's exactly one value to return.

---

## Result methods

```python
result = session.scalars(stmt)

result.first()         # first row or None
result.one()           # exactly one row; raises if 0 or >1
result.one_or_none()   # one row or None; raises if >1
result.all()           # list of all rows
list(result)           # also iterates

for user in result:    # iterate (memory-efficient)
    process(user)
```

| Method | Behavior |
|--------|----------|
| `.first()` | One or None; doesn't error on multiple |
| `.one()` | Exactly one; raises `NoResultFound` or `MultipleResultsFound` |
| `.one_or_none()` | Exactly one or None; raises if >1 |
| `.all()` | List of all rows |

Use `.one()` when you *expect* exactly one (and want to fail loud if not). `.first()` for "give me what's there or None."

---

## Filtering

```python
from sqlalchemy import select, and_, or_, not_

# Equality
stmt = select(User).where(User.email == "a@b.com")

# Multiple conditions (implicit AND)
stmt = select(User).where(User.is_active, User.email.like("%@example.com"))

# Explicit AND / OR
stmt = select(User).where(and_(User.is_active, User.email.endswith("@example.com")))
stmt = select(User).where(or_(User.is_admin, User.is_owner))

# NOT
stmt = select(User).where(not_(User.is_admin))
# Or:
stmt = select(User).where(~User.is_admin)

# Comparisons
stmt = select(User).where(User.age >= 18)
stmt = select(User).where(User.created_at < datetime(2026, 1, 1))

# IN
stmt = select(User).where(User.id.in_([1, 2, 3]))

# NOT IN
stmt = select(User).where(~User.id.in_([1, 2, 3]))
# Or:
stmt = select(User).where(User.id.not_in([1, 2, 3]))

# IS NULL / IS NOT NULL
stmt = select(User).where(User.deleted_at.is_(None))
stmt = select(User).where(User.deleted_at.is_not(None))

# Substring / pattern
stmt = select(User).where(User.name.like("Alice%"))
stmt = select(User).where(User.name.ilike("alice%"))    # case-insensitive (Postgres, MySQL)

# BETWEEN
stmt = select(User).where(User.age.between(18, 65))
```

Conditions chain naturally. `and_` and `or_` are explicit logical operators (Python's `and` / `or` *don't* work — they evaluate boolean truth, not SQL).

### Building dynamic filters

```python
def find_users(*, email: str | None = None, is_active: bool | None = None):
    stmt = select(User)
    if email is not None:
        stmt = stmt.where(User.email == email)
    if is_active is not None:
        stmt = stmt.where(User.is_active == is_active)
    return session.scalars(stmt).all()
```

Each `.where()` chains another condition (AND). Build up the statement based on what's provided.

---

## Ordering

```python
from sqlalchemy import desc, asc

stmt = select(User).order_by(User.created_at.desc())
stmt = select(User).order_by(User.created_at.desc(), User.id.asc())
stmt = select(User).order_by(desc(User.created_at))    # alternate syntax

# By computed expression
stmt = select(User).order_by(func.lower(User.name))
```

Multi-key ordering: pass multiple expressions to `order_by`.

---

## Pagination

```python
stmt = select(User).order_by(User.id).limit(20).offset(40)    # page 3 of 20-per-page
```

For *real* pagination at scale, **avoid `OFFSET`** — it scans skipped rows. Use **keyset pagination** (cursor-based):

```python
# First page:
stmt = select(User).order_by(User.id).limit(20)

# Next page (after seeing user with id=42):
stmt = select(User).where(User.id > 42).order_by(User.id).limit(20)
```

Keyset doesn't scan; just uses the index. For high-traffic paginated APIs, this is the production pattern.

---

## Joins

```python
from sqlalchemy import select

# Implicit join via FK + relationship
stmt = select(Post).where(Post.author.has(User.is_active))    # subquery

# Explicit join
stmt = (
    select(Post)
    .join(Post.author)
    .where(User.is_active)
)

# Or:
stmt = (
    select(Post)
    .join(User, Post.author_id == User.id)
    .where(User.is_active)
)

# Outer join
stmt = (
    select(Post)
    .outerjoin(User, Post.author_id == User.id)
)

# Multi-column return
stmt = (
    select(User.name, Post.title)
    .join(Post, User.id == Post.author_id)
    .where(User.is_active)
)
result = session.execute(stmt)
for row in result:
    print(row.name, row.title)
```

Things to know:
- `.join(Post.author)` uses the relationship — clean.
- `.join(User, Post.author_id == User.id)` is explicit ON.
- `.outerjoin(...)` for LEFT OUTER JOIN.
- Multi-column returns use `session.execute()` (not `scalars`).

### Eager loading vs joining for SELECT

A common confusion: joining tables to *load* related objects is different from joining to *filter*.

```python
# Filter on related: just join
stmt = (
    select(Post)
    .join(Post.author)
    .where(User.is_active)
)

# Eagerly load related: use loading strategies (see file 05)
from sqlalchemy.orm import selectinload

stmt = (
    select(Post)
    .options(selectinload(Post.author))
    .where(Post.title.ilike("%foo%"))
)
```

For loading, use `options(selectinload(...))` or `options(joinedload(...))`. For filtering, use `.join()` directly. See [`05-relationships.md`](05-relationships.md).

---

## Aggregates

```python
from sqlalchemy import func, select

# Count
total = session.scalar(select(func.count(User.id)))

# Sum, avg, min, max
total_revenue = session.scalar(select(func.sum(Order.amount)))
avg_age = session.scalar(select(func.avg(User.age)))

# Group by
result = session.execute(
    select(User.country, func.count(User.id).label("user_count"))
    .group_by(User.country)
    .order_by(func.count(User.id).desc())
)
for row in result:
    print(row.country, row.user_count)

# Having
result = session.execute(
    select(User.country, func.count(User.id).label("count"))
    .group_by(User.country)
    .having(func.count(User.id) > 10)
)
```

`func.X(...)` is the way to call any SQL function — `count`, `sum`, `avg`, `min`, `max`, plus dialect-specific ones (`func.now()`, `func.json_extract_path(...)`).

`.label("name")` gives the result column a name (otherwise it's auto-named like `count_1`).

### COUNT idioms

```python
# Total rows
total = session.scalar(select(func.count(User.id)))

# Without column reference (works but less idiomatic):
total = session.scalar(select(func.count()).select_from(User))

# Unique values
distinct_emails = session.scalar(select(func.count(func.distinct(User.email))))
```

---

## Subqueries

```python
from sqlalchemy import select

# Subquery as a column expression
post_count = (
    select(func.count(Post.id))
    .where(Post.author_id == User.id)
    .scalar_subquery()
)

stmt = select(User, post_count.label("post_count"))
result = session.execute(stmt)
for row in result:
    print(row.User.name, row.post_count)

# Subquery as a from-clause
recent_posts = (
    select(Post.author_id, func.max(Post.created_at).label("last_posted"))
    .group_by(Post.author_id)
    .subquery()
)

stmt = (
    select(User.name, recent_posts.c.last_posted)
    .join(recent_posts, User.id == recent_posts.c.author_id)
    .order_by(recent_posts.c.last_posted.desc())
)
```

Two flavors:
- **`.scalar_subquery()`** — single-value subquery used in column expressions.
- **`.subquery()`** — multi-row subquery used as a derived table.

Subqueries are powerful but readable code prefers explicit joins or CTEs when they fit.

---

## CTEs (Common Table Expressions)

```python
from sqlalchemy import select

# Recursive CTE for hierarchy:
top_level = (
    select(Category.id, Category.parent_id, Category.name)
    .where(Category.parent_id.is_(None))
    .cte("category_tree", recursive=True)
)

descendants = top_level.union_all(
    select(Category.id, Category.parent_id, Category.name)
    .join(top_level, Category.parent_id == top_level.c.id)
)

stmt = select(descendants).order_by(descendants.c.name)
result = session.execute(stmt)
```

CTEs are great for:
- Recursive queries (hierarchies, graph traversals).
- Breaking complex queries into named pieces.
- Performance tuning (Postgres often plans CTEs better than subqueries).

For simple queries, CTEs are overkill. Reach for them when the query is genuinely complex.

---

## Bulk operations

For large-scale inserts/updates, the ORM's row-by-row mode is slow. Use bulk operations:

```python
# Bulk insert via Core (fastest)
from sqlalchemy import insert

stmt = insert(User).values([
    {"email": "a@b.com", "name": "Alice"},
    {"email": "c@d.com", "name": "Charlie"},
    # ... 10000 more
])
session.execute(stmt)
session.commit()

# Bulk update
from sqlalchemy import update

stmt = update(User).where(User.is_active == False).values(deleted_at=datetime.now(UTC))
session.execute(stmt)
session.commit()

# Bulk delete
from sqlalchemy import delete

stmt = delete(User).where(User.deleted_at.is_not(None))
session.execute(stmt)
session.commit()
```

These bypass the ORM's per-row handling — much faster for thousands of rows.

For massive imports (millions of rows), use `COPY` (Postgres) or LOAD DATA INFILE (MySQL) directly via raw SQL or a specialized library — even bulk SQL gets slow at that scale.

---

## ORM bulk insert

If you want ORM behavior but bulk performance:

```python
session.scalars(insert(User).returning(User), [{"email": "...", "name": "..."} for _ in range(1000)]).all()
```

This is the "ORM bulk insert with returning" pattern — efficient but still get back ORM objects.

---

## Existence checks

```python
# Check if exists
exists = session.scalar(select(User.id).where(User.email == "a@b.com").limit(1)) is not None

# Or with EXISTS
from sqlalchemy import exists
exists = session.scalar(select(exists().where(User.email == "a@b.com")))
```

For "is there at least one row matching this," the EXISTS form is most efficient.

---

## Returning clauses

INSERT/UPDATE/DELETE can return rows:

```python
from sqlalchemy import insert

stmt = insert(User).values(email="a@b.com", name="Alice").returning(User.id, User.created_at)
result = session.execute(stmt)
row = result.one()
print(row.id, row.created_at)
```

`.returning(...)` is supported in Postgres and SQLite; not all dialects. Useful for inserting and getting back generated values without a follow-up SELECT.

---

## Common patterns

### Get-or-create

```python
def get_or_create_user(session, email: str, name: str) -> User:
    user = session.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(email=email, name=name)
        session.add(user)
        session.flush()
    return user
```

For atomicity in concurrent code, use a unique constraint + retry, or `INSERT ... ON CONFLICT` (Postgres):

```python
from sqlalchemy.dialects.postgresql import insert as pg_insert

stmt = pg_insert(User).values(email=email, name=name)
stmt = stmt.on_conflict_do_nothing(index_elements=["email"])
session.execute(stmt)
session.commit()

user = session.scalar(select(User).where(User.email == email))
```

### Pagination response

```python
def paginate_users(session, page: int = 1, per_page: int = 20):
    offset = (page - 1) * per_page
    stmt = select(User).order_by(User.id).limit(per_page).offset(offset)
    items = list(session.scalars(stmt))
    total = session.scalar(select(func.count(User.id))) or 0
    return {"items": items, "total": total, "page": page, "per_page": per_page}
```

(For high-traffic, switch to keyset pagination as discussed above.)

### Search with multiple optional filters

```python
def search_users(
    session,
    *,
    name: str | None = None,
    email: str | None = None,
    is_active: bool | None = None,
    created_after: datetime | None = None,
):
    stmt = select(User)
    
    if name:
        stmt = stmt.where(User.name.ilike(f"%{name}%"))
    if email:
        stmt = stmt.where(User.email == email)
    if is_active is not None:
        stmt = stmt.where(User.is_active == is_active)
    if created_after:
        stmt = stmt.where(User.created_at >= created_after)
    
    return session.scalars(stmt).all()
```

Each filter chains; conditions are AND.

---

## A worked example

```python
from datetime import datetime, timedelta, UTC
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

class AppointmentService:
    def __init__(self, session: Session):
        self.session = session

    def upcoming_for_doctor(
        self, doctor_id: int, days: int = 7,
    ) -> list[Appointment]:
        end = datetime.now(UTC) + timedelta(days=days)
        stmt = (
            select(Appointment)
            .options(selectinload(Appointment.patient))    # eager load patient
            .where(
                Appointment.doctor_id == doctor_id,
                Appointment.scheduled_for >= datetime.now(UTC),
                Appointment.scheduled_for < end,
                Appointment.status != AppointmentStatus.CANCELLED,
            )
            .order_by(Appointment.scheduled_for)
        )
        return list(self.session.scalars(stmt))

    def stats_by_doctor(self) -> list[tuple[int, int]]:
        """Return (doctor_id, appointment_count) tuples."""
        stmt = (
            select(
                Appointment.doctor_id,
                func.count(Appointment.id).label("count"),
            )
            .where(Appointment.status == AppointmentStatus.COMPLETED)
            .group_by(Appointment.doctor_id)
            .order_by(func.count(Appointment.id).desc())
        )
        return [(row.doctor_id, row.count) for row in self.session.execute(stmt)]

    def search(self, *, doctor_id: int | None = None, status: AppointmentStatus | None = None) -> list[Appointment]:
        stmt = select(Appointment)
        if doctor_id is not None:
            stmt = stmt.where(Appointment.doctor_id == doctor_id)
        if status is not None:
            stmt = stmt.where(Appointment.status == status)
        return list(self.session.scalars(stmt))
```

What's idiomatic:
- `selectinload` for eager loading (file 05 covers this).
- Filtering with `where(...)` taking multiple conditions (implicit AND).
- Aggregating with `func.count()` + `group_by`.
- Result objects: `scalars` for models, `execute` for tuples.
- Builder-style query construction for optional filters.

---

## Common pitfalls

### Using Python `and` / `or`

```python
# WRONG
stmt = select(User).where(User.is_active and User.is_admin)
```

Python's `and` evaluates truthiness of `User.is_active` (the Column object) — always truthy. Use `&` / `|` or `and_` / `or_`:

```python
stmt = select(User).where(and_(User.is_active, User.is_admin))
# Or:
stmt = select(User).where(User.is_active & User.is_admin)
```

Or implicit AND with multiple `.where()`:

```python
stmt = select(User).where(User.is_active).where(User.is_admin)
```

### Comparing to None with `==`

```python
# WRONG (works in some cases but bad)
stmt = select(User).where(User.email == None)

# RIGHT
stmt = select(User).where(User.email.is_(None))
```

`==` produces `email = NULL` which always evaluates NULL (i.e., not true) in SQL. `IS NULL` is the right operator. Same for `is_not(None)`.

### Forgetting `select()` is the start

```python
# OLD 1.x style (deprecated)
session.query(User).filter(User.id == 1).first()

# NEW 2.x style
session.scalar(select(User).where(User.id == 1))
```

The `query()` method still works during 1.x → 2.x migration but is deprecated.

### Loading then filtering in Python

```python
# WRONG — loads everything, filters in memory
all_users = session.scalars(select(User)).all()
active = [u for u in all_users if u.is_active]

# RIGHT — filter in SQL
active = session.scalars(select(User).where(User.is_active)).all()
```

Always push filters to the DB. Loading then filtering loads massive amounts unnecessarily.

### `.all()` when iteration would do

```python
# Loads everything into memory
users = session.scalars(stmt).all()
for user in users:
    process(user)

# Iterates one at a time (memory efficient)
for user in session.scalars(stmt):
    process(user)
```

For large result sets, iterate. For small (< few hundred rows), `.all()` is fine.

### N+1 in queries

```python
posts = session.scalars(select(Post)).all()
for post in posts:
    print(post.author.name)    # one SELECT per post for author!
```

Use eager loading. See [`05-relationships.md`](05-relationships.md).

### Forgetting `RETURNING` for assigned IDs

```python
session.add(user)
session.commit()
print(user.id)    # works, but requires a SELECT after INSERT in some cases

# Alternative:
session.execute(insert(User).values(...).returning(User.id))
```

For ORM, `add()` + `flush()` does this implicitly.

### Building queries with f-strings (SQL injection!)

```python
# DANGEROUS
session.execute(text(f"SELECT * FROM users WHERE name = '{name}'"))
```

Use parameter binding:

```python
session.execute(text("SELECT * FROM users WHERE name = :name"), {"name": name})
```

Or, almost always better, use ORM expressions:

```python
session.scalars(select(User).where(User.name == name))
```

The `where(User.name == name)` form is parameterized automatically. Never f-string user input into raw SQL.

---

## Interview-ready checklist

- [ ] You can write `select(...)` queries with `.where()`, `.order_by()`, `.limit()`, `.offset()`.
- [ ] You distinguish `session.scalar`, `session.scalars`, `session.execute`.
- [ ] You use `.where(a, b)` (implicit AND) or `and_/or_` for combinations.
- [ ] You use `.is_(None)` / `.is_not(None)` for NULL checks.
- [ ] You can write joins (explicit and via `.join(rel)`).
- [ ] You can write aggregates with `func.count`, `group_by`, `having`.
- [ ] You know keyset pagination is preferred over OFFSET at scale.
- [ ] You use bulk INSERT/UPDATE/DELETE for thousands of rows.
- [ ] You parameterize values; never f-string user input.

---

**Next up:** [`05-relationships.md`](05-relationships.md) — relationships, eager loading, and the N+1 problem.
