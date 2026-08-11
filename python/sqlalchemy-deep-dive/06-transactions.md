# 06 — Transactions

**The 60-second version:** A SQLAlchemy Session is always inside a transaction. `commit()` ends it durably; `rollback()` discards it. Use `with session.begin():` for nested transactions (savepoints in most DBs). Isolation levels (READ COMMITTED, REPEATABLE READ, SERIALIZABLE) trade consistency for concurrency. For most apps: trust the default; understand the trade-offs.

---

## The Session is always in a transaction

```python
with Session(engine) as session:
    # transaction starts implicitly on first DB I/O
    session.add(User(name="Alice"))
    session.commit()    # transaction ends
    
    # next DB op starts a new transaction:
    session.add(User(name="Bob"))
    session.commit()
```

There's no explicit "begin transaction." The Session begins one when you first touch the DB; commit/rollback ends it.

For explicit control:

```python
with Session(engine) as session:
    with session.begin():
        # explicit transaction block
        session.add(User(...))
    # commits at the end of the with block
```

This is useful for nested transactions and for clarity about boundaries.

---

## Commit and rollback

```python
session.commit()      # durable; visible to other transactions
session.rollback()    # undo all pending changes; back to where we were

# Common pattern with try/except:
try:
    session.add(user)
    session.commit()
except Exception:
    session.rollback()
    raise
```

The `with` form (Session as a context manager) handles rollback on exception:

```python
with Session(engine) as session:
    session.add(user)
    session.commit()
# If an exception is raised in the block, session is rolled back automatically
# (and closed)
```

But note: `with Session(engine)` alone does *not* commit on successful exit — you have to call `commit()` explicitly. The `with` only manages cleanup.

If you want auto-commit on success:

```python
with Session(engine) as session, session.begin():
    session.add(user)
# auto-commits on successful exit; auto-rollbacks on exception
```

`session.begin()` is the explicit transaction context manager.

---

## Nested transactions (savepoints)

```python
with Session(engine) as session, session.begin():
    session.add(User(name="Alice"))
    
    try:
        with session.begin_nested():    # savepoint
            session.add(User(name="ConflictingEmail"))
            # imagine this raises a constraint error
    except IntegrityError:
        # outer transaction continues; only the savepoint is rolled back
        pass
    
    session.add(User(name="Bob"))
# both Alice and Bob committed; ConflictingEmail rolled back
```

`session.begin_nested()` creates a savepoint (in databases that support them — Postgres, SQLite, MySQL InnoDB). Inside the nested block, you have a sub-transaction that can be rolled back without affecting the outer one.

Use cases:
- Try-an-operation; if it fails, fall back to plan B without losing earlier work.
- Per-item processing where some items might fail (collect failures, continue with others).

For most app code, you don't nest — one transaction per request. Nesting is for specific scenarios.

---

## Isolation levels

SQL standard isolation levels, ordered weakest to strongest:

| Level | Read uncommitted | Non-repeatable read | Phantom read |
|-------|------------------|---------------------|--------------|
| **READ UNCOMMITTED** | Possible | Possible | Possible |
| **READ COMMITTED** | No | Possible | Possible |
| **REPEATABLE READ** | No | No | Possible (Postgres: no) |
| **SERIALIZABLE** | No | No | No |

Defaults:
- **PostgreSQL**: READ COMMITTED.
- **MySQL InnoDB**: REPEATABLE READ.
- **SQLite**: SERIALIZABLE (effectively, due to its locking).

### Setting isolation level

Per-engine:

```python
engine = create_engine(
    "postgresql+psycopg://...",
    isolation_level="REPEATABLE READ",
)
```

Per-connection (inside a Session):

```python
with engine.connect().execution_options(isolation_level="SERIALIZABLE") as conn:
    ...
```

Per-Session:

```python
with Session(engine) as session:
    with session.connection().execution_options(isolation_level="SERIALIZABLE"):
        ...
```

### When to change isolation

- **READ COMMITTED** (default): fine for most CRUD apps.
- **REPEATABLE READ**: when you read the same row multiple times in a transaction and need consistency.
- **SERIALIZABLE**: when you need full transactional consistency (banking, ledger, financial). Higher chance of `SerializationError` — you must retry.

For most app code: stick with READ COMMITTED. Reach for higher isolation only when you have specific consistency requirements.

---

## Locking (FOR UPDATE)

For "select and modify safely under concurrency":

```python
from sqlalchemy import select

stmt = select(User).where(User.id == 1).with_for_update()
user = session.scalar(stmt)
user.balance -= 100
session.commit()
```

`with_for_update()` adds `FOR UPDATE` to the SELECT — locks the row until commit. Other transactions reading the same row block until you commit.

Variants:
- **`with_for_update()`** — exclusive lock, blocks other readers.
- **`with_for_update(read=True)`** — shared lock (FOR SHARE in Postgres).
- **`with_for_update(skip_locked=True)`** — skip rows already locked.
- **`with_for_update(nowait=True)`** — fail immediately if row is locked.

Use cases:
- **Worker queues**: `SELECT ... FOR UPDATE SKIP LOCKED` to claim a job atomically.
- **Decrement counters**: lock to prevent races.
- **Multi-step state changes**: lock the row, validate, update.

```python
# Atomic "claim a job from queue":
job = session.scalar(
    select(Job)
    .where(Job.status == "pending")
    .order_by(Job.created_at)
    .with_for_update(skip_locked=True)
    .limit(1)
)
if job:
    job.status = "running"
    session.commit()
    process(job)
```

---

## Optimistic locking (version column)

Alternative to row-level locking: use a version column. Each UPDATE increments it; mismatches signal concurrent changes.

```python
class Account(Base):
    __tablename__ = "accounts"
    id: Mapped[int] = mapped_column(primary_key=True)
    balance: Mapped[Decimal]
    version: Mapped[int] = mapped_column(default=0)
    
    __mapper_args__ = {"version_id_col": version}
```

With `version_id_col`, every UPDATE includes `WHERE version = N` in the WHERE clause. If another transaction updated first, your UPDATE affects 0 rows → SQLAlchemy raises `StaleDataError`. You catch and retry.

Pros: no blocking, scales well.
Cons: contention failures bubble up to app code as exceptions.

Use for high-concurrency hot rows where you'd rather retry than block.

---

## Connection-level transactions (Core)

For lower-level control:

```python
from sqlalchemy import create_engine, text

engine = create_engine(...)

with engine.begin() as conn:
    conn.execute(text("INSERT INTO ..."))
    # commits at end of with block; rollback on exception
```

`engine.begin()` opens a connection and starts a transaction. Auto-commits on exit (or rollback on exception).

Vs `engine.connect()`:

```python
with engine.connect() as conn:
    conn.execute(text("INSERT INTO ..."))
    conn.commit()    # explicit
```

`engine.connect()` is autocommit-style by default in 2.0+ (each statement in its own transaction unless you explicitly begin).

For ORM code, use Sessions; the Connection API is for migrations and Core-only code.

---

## Distributed transactions (XA)

Across multiple DBs, two-phase commit (XA) coordinates a transaction. SQLAlchemy supports it via `begin_twophase()`:

```python
with Session(engine, twophase=True) as session:
    ...
    session.prepare()    # phase 1
    session.commit()     # phase 2
```

Most apps don't need this. Distributed transactions are slow, complex, and have failure modes. Modern designs prefer **eventual consistency** with sagas / outbox patterns. Use XA only if you genuinely need atomic commit across separate databases (rare).

---

## Common transaction patterns

### Atomic multi-step operation

```python
def transfer(session, from_id: int, to_id: int, amount: Decimal):
    with session.begin():
        from_account = session.scalar(
            select(Account).where(Account.id == from_id).with_for_update()
        )
        to_account = session.scalar(
            select(Account).where(Account.id == to_id).with_for_update()
        )
        if from_account.balance < amount:
            raise InsufficientFunds()
        from_account.balance -= amount
        to_account.balance += amount
        # commit at end of `with`
```

The `with session.begin()` block makes both updates atomic. `with_for_update()` prevents concurrent transfers from creating inconsistencies.

### Try-then-fallback

```python
def add_user(session, email: str, name: str):
    try:
        with session.begin_nested():    # savepoint
            user = User(email=email, name=name)
            session.add(user)
        return user
    except IntegrityError:
        # email already exists; load the existing user
        return session.scalar(select(User).where(User.email == email))
```

The savepoint lets us recover from constraint violations without rolling back the outer transaction.

### Per-request transaction

```python
@contextmanager
def transactional_session():
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
```

The standard "request scope" pattern. Used as:

```python
with transactional_session() as session:
    do_work(session)
# auto-commits on success; rolls back on exception
```

### Read-only transaction

For reports / queries where you don't need write capability:

```python
with engine.connect().execution_options(isolation_level="REPEATABLE READ", postgresql_readonly=True) as conn:
    # read-only operations
    ...
```

`postgresql_readonly=True` (Postgres-specific) signals the connection is read-only. Some DBs optimize for this. Useful for analytical queries that need snapshot isolation.

---

## Auto-commit mode

In 2.x, autocommit-style at the *connection* level is the default for the Core engine:

```python
with engine.connect() as conn:
    conn.execute(text("INSERT ..."))    # implicit transaction
    conn.commit()    # required to make durable
```

Each `execute()` doesn't auto-commit; you must explicitly call `commit()`. (This is *different* from the truly-autocommit mode where each statement is its own transaction.)

For Sessions, transactions are always managed by the Session — you don't think about connection-level autocommit.

To force true autocommit (each statement durable immediately), use:

```python
with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
    conn.execute(text("INSERT ..."))    # auto-committed
```

Useful for:
- Single-statement DDL.
- Operations that need to be visible to other transactions immediately.
- Some Postgres-specific commands (`VACUUM`, `CREATE INDEX CONCURRENTLY`).

---

## Transaction errors and recovery

After an error, the transaction is in a "failed" state. You *must* rollback before issuing more SQL:

```python
session = Session(engine)
try:
    session.add(User(email=existing_email, ...))    # IntegrityError
    session.commit()
except IntegrityError:
    pass    # didn't rollback!

session.add(another_user)    # ERROR — transaction is already failed
session.commit()    # ERROR
```

Always rollback after failure:

```python
try:
    session.add(...)
    session.commit()
except IntegrityError:
    session.rollback()    # required
    # now safe to issue more SQL
```

The `with` patterns handle this automatically.

---

## A worked example: a money-transfer service

```python
from decimal import Decimal
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError, OperationalError

class TransferError(Exception): pass
class InsufficientFundsError(TransferError): pass
class AccountNotFoundError(TransferError): pass

class TransferService:
    def __init__(self, session: Session):
        self.session = session

    def transfer(
        self,
        from_id: int,
        to_id: int,
        amount: Decimal,
        memo: str = "",
    ) -> Transfer:
        if amount <= 0:
            raise ValueError("amount must be positive")
        if from_id == to_id:
            raise ValueError("cannot transfer to self")

        # Lock both accounts (in canonical order to prevent deadlock)
        first, second = sorted([from_id, to_id])
        accounts = self.session.scalars(
            select(Account)
            .where(Account.id.in_([first, second]))
            .with_for_update()
            .order_by(Account.id)
        ).all()
        
        if len(accounts) != 2:
            raise AccountNotFoundError()
        
        accounts_by_id = {a.id: a for a in accounts}
        from_account = accounts_by_id[from_id]
        to_account = accounts_by_id[to_id]
        
        if from_account.balance < amount:
            raise InsufficientFundsError()
        
        from_account.balance -= amount
        to_account.balance += amount
        
        transfer = Transfer(
            from_account_id=from_id,
            to_account_id=to_id,
            amount=amount,
            memo=memo,
        )
        self.session.add(transfer)
        # Caller commits.
        return transfer
```

Key things:

- **Locking in canonical order** (lowest ID first) prevents deadlocks when two concurrent transfers cross paths.
- **`with_for_update()`** ensures no concurrent modification.
- **Validation errors raised explicitly** (insufficient funds, missing account).
- **Caller commits** — the service describes the operation; the caller decides the transaction boundary.

The caller:

```python
with Session(engine) as session, session.begin():
    transfer_service = TransferService(session)
    transfer = transfer_service.transfer(from_id=1, to_id=2, amount=Decimal("100"))
    # commits at end of begin block
```

---

## Common pitfalls

### Forgetting `session.rollback()` after error

```python
try:
    session.add(...)
    session.commit()
except IntegrityError:
    pass    # session is now in failed state
```

Subsequent operations error. Always rollback.

### Two `commit()` calls when one would do

```python
session.add(parent)
session.commit()    # parent saved; got id
session.add(Child(parent_id=parent.id))
session.commit()    # child saved
```

If the child save fails, the parent is already committed. Use `flush` to get the parent ID without committing:

```python
session.add(parent)
session.flush()
session.add(Child(parent_id=parent.id))
session.commit()    # both saved atomically
```

### Race conditions without locking

```python
account = session.get(Account, 1)
account.balance -= 100    # check + decrement
session.commit()
```

Two concurrent transactions can both load the account, both subtract, both commit — the result is wrong. Either:
- Lock with `with_for_update()`.
- Use atomic UPDATE: `UPDATE accounts SET balance = balance - 100 WHERE id = 1 AND balance >= 100`.

### Lock ordering (deadlocks)

```python
# Transaction A:
acct_a = session.get(Account, 1).with_for_update()
acct_b = session.get(Account, 2).with_for_update()

# Transaction B (concurrent):
acct_b = session.get(Account, 2).with_for_update()
acct_a = session.get(Account, 1).with_for_update()

# Deadlock — A holds 1, waits for 2; B holds 2, waits for 1.
```

Always lock in the same order (e.g., lowest ID first) across all transactions. Postgres detects deadlocks and aborts one — but it's better to avoid them.

### Holding transactions too long

```python
with Session(engine) as session, session.begin():
    user = session.get(User, 1)
    # do CPU-heavy processing for 30 seconds
    user.processed = True
    # transaction has been open the whole time, holding locks
```

Hold transactions only as long as needed. Do CPU work outside, then re-open the transaction:

```python
def process(user_id):
    with Session(engine) as session:
        user = session.get(User, user_id)
        # extract data, then close session
    
    # CPU work here, no DB transaction
    result = heavy_compute(...)
    
    with Session(engine) as session, session.begin():
        user = session.get(User, user_id)
        user.result = result
```

### Changing isolation level mid-session

Don't. Set it at engine creation or session start, not partway through. Mid-transaction changes are undefined behavior.

### Using `pool_pre_ping=False` in production

A connection that died due to network blip causes the next transaction to fail with "connection lost." `pool_pre_ping=True` avoids this. See [`01-engine-and-connections.md`](01-engine-and-connections.md).

### Long-running transactions blocking VACUUM

In Postgres, long-running transactions prevent `VACUUM` from cleaning up dead tuples → table bloat. Avoid transactions that span minutes (long batch jobs). For analytics, use a separate read-only connection.

---

## Interview-ready checklist

- [ ] You know `commit()` vs `rollback()` vs `flush()`.
- [ ] You can use `with session.begin():` for explicit transaction blocks.
- [ ] You know `begin_nested()` creates a savepoint.
- [ ] You can articulate the standard isolation levels.
- [ ] You use `with_for_update()` for explicit row locking.
- [ ] You know to lock in canonical order to prevent deadlocks.
- [ ] You know optimistic locking (`version_id_col`) is an alternative for hot rows.
- [ ] You always rollback after an error before issuing more SQL.

---

**Next up:** [`07-async.md`](07-async.md) — `AsyncEngine`, `AsyncSession`, FastAPI integration.
