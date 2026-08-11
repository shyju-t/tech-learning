# 03 — Sessions and Units of Work

**The 60-second version:** A `Session` is a workspace that tracks objects and accumulates changes, then *flushes* them to the DB as a single transaction on `commit()`. The defining trick is the **identity map** — the same row, loaded twice, gives you the *same Python object*. The other trick is **change tracking** — you mutate objects, the Session figures out the SQL. Sessions are *not thread-safe*; one Session per request/task.

---

## What a Session does

```python
with Session(engine) as session:
    user = User(name="Alice", email="a@b.com")
    session.add(user)              # 1. add to session — tracked
    
    user.name = "Alice Smith"      # 2. mutate — change tracked
    
    other = session.scalar(select(User).where(User.id == 5))   # 3. load — also tracked
    other.email = "new@b.com"
    
    session.commit()               # 4. flush + commit
```

The Session:
1. Tracks the new `user` (state: pending — will INSERT).
2. Detects the mutation (`user.name = ...`) before flush.
3. Loads `other` from DB; tracks it (state: persistent — already in DB).
4. Detects mutation on `other` (state: dirty — needs UPDATE).
5. On `commit()`: emits `INSERT` for user, `UPDATE` for other, all in one transaction.

This is the **Unit of Work** pattern. You don't write SQL — you describe state changes; the Session figures out the SQL.

---

## Object states

Every ORM-mapped object has a state:

| State | Meaning |
|-------|---------|
| **transient** | New object, not added to a session. No identity, no DB presence. |
| **pending** | Added to session via `add()`. Will INSERT on flush. |
| **persistent** | In session and DB. Identity established. |
| **dirty** | Persistent + has unflushed changes. Will UPDATE on flush. |
| **detached** | Was persistent, but session closed or `expunge()`-ed. |
| **deleted** | Marked for DELETE via `session.delete()`. |

Common transitions:

```python
user = User(name="Alice")          # transient
session.add(user)                  # pending
session.flush()                    # pending → persistent (INSERT happens)
user.name = "Bob"                  # persistent → dirty
session.commit()                   # dirty → persistent (UPDATE happens)
session.close()                    # persistent → detached
```

You usually don't think about states explicitly — the Session manages them. But knowing the model helps debug "why is this not being saved?" issues.

---

## Flush vs Commit

**Flush** = emit pending SQL to the connection (INSERT/UPDATE/DELETE), but *don't* commit the transaction yet. Other transactions can't see it.

**Commit** = flush *plus* commit the transaction. Now durable; visible to others.

```python
session = Session(engine)
session.add(User(name="Alice"))
session.flush()    # SQL emitted; transaction still open
                   # Within the transaction, you can SELECT and see Alice
session.rollback() # transaction rolled back; Alice not actually saved
```

Auto-flush: by default, the Session flushes automatically before queries — so reads see your in-flight writes:

```python
session.add(User(name="Alice"))
result = session.scalars(select(User).where(User.name == "Alice")).first()
# result is Alice (autoflush ran the INSERT before the SELECT)
```

You can disable autoflush for explicit control:

```python
session = Session(engine, autoflush=False)
```

For most app code, autoflush is fine. Disable when you want explicit control over when SQL fires.

---

## Identity map

Loading the same row twice in a session returns the *same* Python object:

```python
with Session(engine) as session:
    a = session.get(User, 1)
    b = session.get(User, 1)
    assert a is b    # True — second call hit the identity map, no SELECT
    
    c = session.scalars(select(User).where(User.id == 1)).first()
    assert c is a    # True — also hit the identity map
```

Implications:
- **Consistency**: you can't have two stale views of the same row.
- **Mutation propagates**: `a.name = "Bob"` is also visible via `b.name` (they're the same object).
- **Memory**: the Session holds references to every loaded object until close.

The identity map is *per-session*. Different sessions have separate maps.

---

## `add`, `delete`, `merge`, `flush`, `commit`, `rollback`, `close`

The Session's main methods:

```python
session.add(obj)            # mark new object for INSERT
session.add_all([o1, o2])   # bulk add

session.delete(obj)         # mark persistent object for DELETE

session.flush()             # emit pending SQL; don't commit
session.commit()            # flush + commit transaction
session.rollback()          # rollback, discard changes

session.close()             # release resources, expunge all

session.refresh(obj)        # re-load obj from DB (overwrite local changes)
session.expire(obj)         # mark obj as stale; next access re-loads from DB
session.expire_all()        # expire everything

session.merge(obj)          # take a detached / external object and put it in the session
session.expunge(obj)        # remove from session (object becomes detached)
```

Most code uses `add`, `delete`, `commit`, `rollback`, `close`. The others come up in specific scenarios.

---

## The standard request pattern

For a web app, one Session per request:

```python
# In a Flask/FastAPI route:
def handler():
    session = Session(engine)
    try:
        # do work
        result = some_query(session)
        session.commit()
        return result
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
```

The `with` syntax is shorthand:

```python
with Session(engine) as session:
    result = some_query(session)
    session.commit()
    return result
# rollback + close happen automatically on exit (rollback only if exception)
```

For FastAPI, this is a dependency:

```python
def get_session():
    with Session(engine) as session:
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
```

For async, the same pattern with `AsyncSession`. See [`07-async.md`](07-async.md).

---

## `expire_on_commit` — the gotcha

By default, after `commit()`, all loaded objects are *expired* — their attributes are unloaded. Next access re-fetches from the DB:

```python
with Session(engine) as session:
    user = session.scalar(select(User).where(User.id == 1))
    print(user.name)    # "Alice"
    session.commit()
    print(user.name)    # triggers a SELECT to re-load user.name!
```

Why: after a commit, the DB state may have changed (other transactions). To be safe, the ORM expires data and re-fetches.

For request-scoped sessions in async code, this is a problem — re-fetching after commit can fail (Session may be closed). Set `expire_on_commit=False`:

```python
session = Session(engine, expire_on_commit=False)
```

Or for `async_sessionmaker`:

```python
session_factory = async_sessionmaker(engine, expire_on_commit=False)
```

This is the recommended setting for FastAPI / async apps — see [`07-async.md`](07-async.md).

The cost: stale data after commit. For most app code, the Session is closed after commit anyway (request done), so it doesn't matter.

---

## `sessionmaker` — factory pattern

In real code, you don't construct `Session(engine)` everywhere. Use `sessionmaker`:

```python
from sqlalchemy.orm import sessionmaker

SessionLocal = sessionmaker(
    bind=engine,
    expire_on_commit=False,
    autoflush=True,
    autocommit=False,
)

# Now to get a session:
with SessionLocal() as session:
    ...
```

The `sessionmaker` is a callable that constructs sessions with consistent config. You typically have one per app.

For async:

```python
from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

async_session_factory = async_sessionmaker(
    bind=async_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)

async with async_session_factory() as session:
    ...
```

In FastAPI, store it on `app.state` in lifespan; expose via dependency.

---

## `scoped_session` — the legacy pattern

Pre-2.0, `scoped_session` was the standard pattern for "one session per thread / request." It works but has issues — implicit per-thread storage, easy to leak, hard to test.

In 2.x, prefer **explicit session injection via dependency injection** (FastAPI's `Depends`, Flask's app context, your own DI). This is cleaner and more testable.

Mention `scoped_session` if working with Flask-SQLAlchemy or older Pyramid apps; otherwise skip.

---

## Querying within a session

The basics; deeper coverage in [`04-querying.md`](04-querying.md):

```python
from sqlalchemy import select

# Load a row by primary key
user = session.get(User, 1)               # returns User | None

# Load with `select()`
user = session.scalar(select(User).where(User.id == 1))

# Load multiple rows
users = session.scalars(select(User).where(User.is_active)).all()

# Iterate (memory-efficient)
for user in session.scalars(select(User)):
    process(user)
```

`session.scalar(...)` returns one column (the model). `session.scalars(...)` returns an iterator over models. `session.execute(...)` returns a `Result` object (multi-column).

---

## Refreshing and expiring

Sometimes you want to *force* a re-fetch:

```python
session.refresh(user)         # re-load this user's columns from DB
session.refresh(user, attribute_names=["email"])    # only specific columns

session.expire(user)          # mark as stale; next access re-loads
session.expire_all()          # mark everything stale
```

`refresh` is "load now"; `expire` is "load on next access."

Use cases:
- After raw SQL that affected the row, re-load the ORM object.
- After a long-running operation where the object might be stale.
- Recovering after a `rollback()` (objects are expired by default).

Most code doesn't need these. They show up in specific scenarios.

---

## Detached objects

When a Session closes, all its objects become *detached*:

```python
def get_user(user_id: int):
    with Session(engine) as session:
        return session.get(User, user_id)
        # session closes; user is now detached

user = get_user(1)
print(user.name)        # ok — name was loaded
print(user.posts)       # ERROR — relationships need a Session for lazy loading
```

Detached objects:
- Have their loaded attributes intact.
- Can't lazy-load relationships (no Session to ask).
- Can't be modified safely (changes go nowhere).

Either:
- Eagerly load what you need before closing the Session.
- Re-attach via `session.merge(user)`.
- Restructure to keep the Session open for the lifetime you need it.

For request-scoped sessions, the detach happens after the response is sent. Make sure your response data doesn't trigger lazy-load on detached objects (use `model_validate(obj, from_attributes=True)` to copy to a Pydantic model while still in the session).

---

## A worked example: a CRUD service

```python
from sqlalchemy import select
from sqlalchemy.orm import Session
from .models import User, Post

class UserService:
    def __init__(self, session: Session):
        self.session = session

    def create(self, email: str, name: str) -> User:
        user = User(email=email, name=name)
        self.session.add(user)
        self.session.flush()    # to get user.id assigned
        return user

    def get(self, user_id: int) -> User | None:
        return self.session.get(User, user_id)

    def get_by_email(self, email: str) -> User | None:
        return self.session.scalar(select(User).where(User.email == email))

    def list_active(self, limit: int = 100) -> list[User]:
        stmt = select(User).where(User.is_active).limit(limit)
        return list(self.session.scalars(stmt))

    def update_name(self, user_id: int, name: str) -> User | None:
        user = self.session.get(User, user_id)
        if user is None:
            return None
        user.name = name    # change tracked
        return user

    def delete(self, user_id: int) -> bool:
        user = self.session.get(User, user_id)
        if user is None:
            return False
        self.session.delete(user)
        return True
```

The service takes a Session in its constructor. Methods don't commit — that's the *caller's* responsibility:

```python
with Session(engine) as session:
    service = UserService(session)
    user = service.create("alice@example.com", "Alice")
    service.update_name(user.id, "Alice Smith")
    session.commit()    # caller decides when to commit
```

This pattern — services take a Session, callers commit — keeps transaction boundaries explicit. The caller decides what's atomic; the service just describes the operations.

---

## Common pitfalls

### Sharing a Session across requests/threads

```python
# WRONG — module-level session
session = Session(engine)

@app.route("/users")
def list_users():
    return session.execute(...)
```

Sessions are *not* thread-safe. Each request needs its own. The dependency-injection pattern handles this.

### Committing after every operation

```python
def create_user_and_post(session, email, name, post_title):
    user = User(email=email, name=name)
    session.add(user)
    session.commit()    # commit 1

    post = Post(title=post_title, author_id=user.id)
    session.add(post)
    session.commit()    # commit 2
```

Two commits = two transactions. If the second fails, the first remains. For atomicity:

```python
def create_user_and_post(session, ...):
    user = User(email=email, name=name)
    session.add(user)
    session.flush()    # get user.id without committing

    post = Post(title=post_title, author_id=user.id)
    session.add(post)
    # let the caller commit
```

One transaction. All-or-nothing.

### Forgetting to handle exceptions

```python
session = Session(engine)
session.add(user)
session.commit()
session.close()
# If commit() fails, close never runs — connection leaked!
```

Use `with`:

```python
with Session(engine) as session:
    session.add(user)
    session.commit()
# rollback on exception, close always
```

### Mutating detached objects

```python
def get_user(user_id):
    with Session(engine) as session:
        return session.get(User, user_id)

user = get_user(1)
user.name = "Bob"    # detached; change goes nowhere when next saved
```

Either keep the session open or re-attach:

```python
with Session(engine) as session:
    user = session.merge(detached_user)
    user.name = "Bob"
    session.commit()
```

### Using `expire_on_commit=True` in async

The default is `True`. After commit, objects are expired. Next access re-fetches — which fails if Session is closed. Set `expire_on_commit=False` for async sessions.

### Calling `commit()` when you should `flush()`

Flush gets you the IDs of inserted rows without committing. Useful when you need the ID for subsequent inserts:

```python
session.add(user)
session.flush()
# user.id is now set
session.add(Post(author_id=user.id, ...))
session.commit()
```

If you `commit()` after each `add()`, you can't roll back partially.

### Forgetting `session.close()` for non-`with` patterns

```python
def f():
    session = Session(engine)
    return session.get(User, 1)
    # session never closes — leaked!
```

Always `with` (or finally `close`).

### Object reference confusion across sessions

```python
def get_user(): 
    with Session(engine) as s:
        return s.get(User, 1)

u1 = get_user()
u2 = get_user()
assert u1 is u2    # FALSE — different sessions, different objects!
```

Identity is per-session. Across sessions, the same row may yield different Python objects.

---

## Interview-ready checklist

- [ ] You can articulate the Unit of Work pattern in 30 seconds.
- [ ] You know `flush()` emits SQL but doesn't commit; `commit()` does both.
- [ ] You know the Session is not thread-safe; one per request.
- [ ] You set `expire_on_commit=False` for async / FastAPI.
- [ ] You use the `with Session(...)` pattern, not manual close.
- [ ] You know detached objects can't lazy-load.
- [ ] You commit at the request boundary, not after every operation.
- [ ] You know the identity map prevents two stale views of the same row.

---

**Next up:** [`04-querying.md`](04-querying.md) — `select()`, filters, joins, aggregates.
