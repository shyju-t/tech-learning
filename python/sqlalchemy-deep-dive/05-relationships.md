# 05 — Relationships

**The 60-second version:** `relationship()` declares a Python-side accessor for related rows. Loading strategies decide *when* the related rows are fetched: lazy (on access — risky for N+1), `selectinload` (one extra query that fetches all related), `joinedload` (one query with a JOIN). For production code, **eager-load explicitly** with `selectinload` (the safest default).

---

## One-to-many

The most common shape:

```python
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

User → many Posts (`Mapped[list["Post"]]`). Post → one User (`Mapped[User]`). The FK is on the "many" side.

`back_populates="author"` pairs the two relationships — modifying one updates the other.

---

## Many-to-one

The other side of one-to-many — usually declared together. `Post.author` above is the many-to-one side.

For nullable many-to-one (post can be unauthored):

```python
class Post(Base):
    author_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    author: Mapped[User | None] = relationship(back_populates="posts")
```

The `None` in both the FK type and relationship type signals optional.

---

## Many-to-many (with association table)

```python
from sqlalchemy import Column, Table

# Association table (no extra columns)
post_tags = Table(
    "post_tags",
    Base.metadata,
    Column("post_id", ForeignKey("posts.id"), primary_key=True),
    Column("tag_id", ForeignKey("tags.id"), primary_key=True),
)

class Post(Base):
    __tablename__ = "posts"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str]
    tags: Mapped[list["Tag"]] = relationship(secondary=post_tags, back_populates="posts")

class Tag(Base):
    __tablename__ = "tags"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)
    posts: Mapped[list[Post]] = relationship(secondary=post_tags, back_populates="tags")
```

The `secondary=...` argument tells SQLAlchemy "the link is through this table." For pure many-to-many with no extra info on the link, this is the simple form.

### Many-to-many with extra columns

If the association has its own columns (like "added_at" or "added_by"), use an association *class*:

```python
class PostTag(Base):
    __tablename__ = "post_tags"
    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id"), primary_key=True)
    tag_id: Mapped[int] = mapped_column(ForeignKey("tags.id"), primary_key=True)
    added_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(UTC))
    
    post: Mapped["Post"] = relationship(back_populates="post_tags")
    tag: Mapped["Tag"] = relationship(back_populates="post_tags")

class Post(Base):
    __tablename__ = "posts"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str]
    post_tags: Mapped[list[PostTag]] = relationship(back_populates="post")
    
    # Convenient access to tags directly:
    tags: AssociationProxy[list["Tag"]] = association_proxy("post_tags", "tag")

class Tag(Base):
    __tablename__ = "tags"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)
    post_tags: Mapped[list[PostTag]] = relationship(back_populates="tag")
```

Now you can access `post.tags` (via the proxy) but the underlying relationship has full info per link. The association proxy gives you "shortcut" access without losing the extra data.

---

## One-to-one

Almost the same as one-to-many but `uselist=False`:

```python
class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    profile: Mapped["Profile"] = relationship(back_populates="user", uselist=False)

class Profile(Base):
    __tablename__ = "profiles"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)
    bio: Mapped[str]
    user: Mapped[User] = relationship(back_populates="profile")
```

The unique constraint on `user_id` enforces "one profile per user" at the DB level. `uselist=False` says "Python side, this is a single object, not a list."

---

## Loading strategies

When you access `user.posts`, SQLAlchemy has to fetch them. Different strategies fetch at different times:

### Lazy load (default for sync)

```python
class User(Base):
    posts: Mapped[list["Post"]] = relationship(back_populates="author")    # default: lazy
```

`user.posts` triggers a SELECT *when accessed*. Convenient but dangerous — leads to **N+1 queries**:

```python
users = session.scalars(select(User)).all()    # 1 query
for user in users:
    print(len(user.posts))    # N queries — one per user!
```

For 100 users: 1 + 100 = 101 queries. This is the canonical N+1 problem.

### `selectinload` (recommended default)

```python
from sqlalchemy.orm import selectinload

stmt = select(User).options(selectinload(User.posts))
users = session.scalars(stmt).all()
# 1 query for users + 1 query for all their posts = 2 queries total
for user in users:
    print(len(user.posts))    # already loaded; no extra queries
```

`selectinload` issues *one* additional query that fetches all the related rows (`WHERE author_id IN (1, 2, 3, ...)`). Constant 2 queries regardless of N.

This is the **production default** for one-to-many relationships.

### `joinedload`

```python
from sqlalchemy.orm import joinedload

stmt = select(User).options(joinedload(User.profile))
users = session.scalars(stmt).all()
# 1 query with LEFT OUTER JOIN — gets users + profiles in one
```

`joinedload` does a SQL JOIN. One query total. Best for many-to-one and one-to-one where the JOIN is small.

For one-to-many, `joinedload` can multiply rows (Cartesian product) — `selectinload` is usually better.

### `subqueryload` (less common)

Like `selectinload` but uses a subquery. Slightly different SQL plan; rarely the right choice in modern code.

### `raiseload` — fail loud on lazy load

```python
from sqlalchemy.orm import raiseload

stmt = select(User).options(raiseload(User.posts))
user = session.scalar(stmt.where(User.id == 1))
print(user.posts)    # InvalidRequestError — not loaded
```

Useful in tests and async contexts: forbids implicit lazy loads. Forces you to think about loading explicitly.

### Choosing the strategy

| Relationship | Recommended |
|--------------|-------------|
| Many-to-one (one parent per child) | `joinedload` |
| One-to-one | `joinedload` |
| One-to-many (many children per parent) | `selectinload` |
| Many-to-many | `selectinload` (or `joinedload` for small) |
| Don't need it loaded | Default lazy (sync) or `noload` |

For async code: **always use eager loading** (`selectinload` or `joinedload`). Lazy load fires SQL on attribute access — but in async, that's blocking I/O outside an `await`. SQLAlchemy raises an error in async sessions on lazy load attempts (good — forces explicit loading).

---

## Per-relationship loading defaults

You can set the default loading strategy on the relationship itself:

```python
class User(Base):
    posts: Mapped[list["Post"]] = relationship(back_populates="author", lazy="selectin")
```

`lazy="selectin"` means "selectinload by default whenever User is loaded." Useful for relationships you almost always want eagerly loaded.

Other values:
- `"select"` — default lazy (one SELECT per access).
- `"selectin"` — `selectinload` strategy by default.
- `"joined"` — `joinedload` strategy by default.
- `"noload"` — never auto-load (always returns empty).
- `"raise"` — error on access if not pre-loaded.
- `"raise_on_sql"` — error if access would require SQL.

Setting `lazy="raise_on_sql"` on every relationship is a strong production-defensive default — every load is explicit, no surprises.

---

## Loading nested relationships

```python
# User → posts → comments
stmt = (
    select(User)
    .options(
        selectinload(User.posts).selectinload(Post.comments)
    )
)
```

Chain `.selectinload()` calls to go deeper. Each level adds a query.

For mixed strategies:

```python
stmt = (
    select(User)
    .options(
        joinedload(User.profile),                                  # one-to-one: JOIN
        selectinload(User.posts).selectinload(Post.comments),      # one-to-many: separate queries
    )
)
```

You can mix and match per relationship.

---

## Filtering related collections

### Loading only some related rows

```python
from sqlalchemy.orm import selectinload, contains_eager

# Method 1: filter in the related load
stmt = (
    select(User)
    .options(
        selectinload(User.posts.and_(Post.is_published))    # only published posts
    )
)
```

This loads only published posts.

### Filtering parent based on child existence

```python
# Users who have at least one post
stmt = select(User).where(User.posts.any())

# Users who have at least one published post
stmt = select(User).where(User.posts.any(Post.is_published))

# Users who have NO posts
stmt = select(User).where(~User.posts.any())
```

The `.any()` and `.has()` methods are subquery-based. Easier than writing explicit subqueries for "has at least one related row matching X."

### `has()` for many-to-one

```python
# Posts whose author is active
stmt = select(Post).where(Post.author.has(User.is_active))
```

`.has()` for "to-one" side; `.any()` for "to-many" side.

---

## Cascades

```python
class User(Base):
    posts: Mapped[list["Post"]] = relationship(
        back_populates="author",
        cascade="all, delete-orphan",
    )
```

Cascade options (most common):

- **`save-update`** (default): Persist child when parent is added.
- **`merge`** (default): Merge child when parent is merged.
- **`delete`**: Delete children when parent is deleted.
- **`delete-orphan`**: Delete children removed from the collection (orphaned).
- **`refresh-expire`**: Refresh / expire children when parent is.
- **`expunge`**: Remove children from session when parent is.
- **`all`**: Shorthand for save-update + merge + refresh-expire + expunge + delete.

Common patterns:

```python
# Parent owns children (deleting parent removes children)
relationship(cascade="all, delete-orphan")

# Children are independent (deleting parent leaves children)
relationship(cascade="save-update")    # default

# Reference only (no auto-add)
relationship(cascade="")
```

For most parent-child relationships (Posts owned by User, Comments owned by Post), `cascade="all, delete-orphan"` is right. For loose references (Tags shared across Posts), no cascade.

Combine with **DB-level `ondelete="CASCADE"`** for robustness — see [`02-declarative-models.md`](02-declarative-models.md).

---

## The N+1 problem in detail

The classic ORM bug. Looks like this:

```python
users = session.scalars(select(User)).all()
for user in users:
    for post in user.posts:    # lazy load — one query per user!
        print(post.title)
```

For 100 users: 1 + 100 = 101 queries. Each is fast (~1ms), but 101 queries × 1ms = 100ms latency just on DB roundtrips.

### Detection

- `echo=True` shows every query — N+1 is obvious.
- Query analyzers (Datadog APM, Honeycomb) flag repeating queries.
- Tests with query counters: assert query count is bounded.

### Fix

Use `selectinload`:

```python
stmt = select(User).options(selectinload(User.posts))
users = session.scalars(stmt).all()
for user in users:
    for post in user.posts:    # already loaded
        print(post.title)
```

Or set the default at the relationship:

```python
class User(Base):
    posts: Mapped[list["Post"]] = relationship(lazy="selectin")
```

Now `select(User)` always loads posts; no N+1 even without explicit options.

### Defensive: `raise_on_sql`

```python
class User(Base):
    posts: Mapped[list["Post"]] = relationship(lazy="raise_on_sql")
```

Now if you forget to eagerly load, accessing `user.posts` errors loudly. Forces you to think about loading at the call site. Excellent for production code.

In async, this is essentially the default — async sessions error on lazy loads.

---

## Polymorphic relationships

For class hierarchies (file 02), relationships work transparently:

```python
class Animal(Base):
    __tablename__ = "animals"
    id: Mapped[int] = mapped_column(primary_key=True)
    type: Mapped[str]
    name: Mapped[str]
    owner_id: Mapped[int] = mapped_column(ForeignKey("owners.id"))
    owner: Mapped["Owner"] = relationship(back_populates="animals")
    
    __mapper_args__ = {"polymorphic_on": "type", "polymorphic_identity": "animal"}

class Dog(Animal):
    breed: Mapped[str | None] = None
    __mapper_args__ = {"polymorphic_identity": "dog"}

class Cat(Animal):
    is_indoor: Mapped[bool] = mapped_column(default=True)
    __mapper_args__ = {"polymorphic_identity": "cat"}

class Owner(Base):
    __tablename__ = "owners"
    id: Mapped[int] = mapped_column(primary_key=True)
    animals: Mapped[list[Animal]] = relationship(back_populates="owner")
    # animals is a mix of Dog and Cat instances
```

Accessing `owner.animals` returns the right concrete subclass per row.

---

## A worked example

A typical blog post → comments → author setup with loading strategies:

```python
class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    posts: Mapped[list["Post"]] = relationship(
        back_populates="author",
        cascade="all, delete-orphan",
        lazy="raise_on_sql",    # defensive: must eagerly load
    )

class Post(Base):
    __tablename__ = "posts"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str]
    body: Mapped[str]
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    author: Mapped[User] = relationship(back_populates="posts", lazy="raise_on_sql")
    comments: Mapped[list["Comment"]] = relationship(
        back_populates="post",
        cascade="all, delete-orphan",
        lazy="raise_on_sql",
    )

class Comment(Base):
    __tablename__ = "comments"
    id: Mapped[int] = mapped_column(primary_key=True)
    body: Mapped[str]
    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id"))
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    post: Mapped[Post] = relationship(back_populates="comments", lazy="raise_on_sql")
    author: Mapped[User] = relationship(lazy="raise_on_sql")


# Querying:
def get_post_with_comments(session, post_id: int) -> Post | None:
    stmt = (
        select(Post)
        .options(
            joinedload(Post.author),                                # one-to-one-ish: JOIN
            selectinload(Post.comments).joinedload(Comment.author), # one-to-many → many-to-one
        )
        .where(Post.id == post_id)
    )
    return session.scalar(stmt)
```

The query loads:
- Post (1 query)
- + Post.author via JOIN (same query)
- + Post.comments via separate selectin query (1 query)
- + Comment.author for each comment via JOIN in the selectin query

Total: 2 queries, no N+1.

Without the explicit `options`, the `lazy="raise_on_sql"` would error on access — making the loading explicit at the call site, where it belongs.

---

## Common pitfalls

### Lazy loading in async without thinking

```python
async with AsyncSession(engine) as session:
    user = await session.scalar(select(User).where(User.id == 1))
    print(user.posts)    # LazyLoadAttributeError or similar
```

Async sessions don't lazy-load by default. Eagerly load with `selectinload`.

### N+1 in production

The biggest performance bug. Use `selectinload` / `joinedload`. For paranoia: `lazy="raise_on_sql"` so forgetting fails loud.

### `joinedload` for one-to-many causing duplicate rows

```python
stmt = select(User).options(joinedload(User.posts))
# SELECT user.*, post.* FROM users JOIN posts ON ...
# Returns one row per User × Post. ORM dedupes, but inefficient.
```

For one-to-many, prefer `selectinload`. `joinedload` is for many-to-one and one-to-one.

### Forgetting `back_populates`

```python
class User(Base):
    posts: Mapped[list["Post"]] = relationship()    # no back_populates

class Post(Base):
    author: Mapped[User] = relationship()    # no back_populates
```

Modifying one side doesn't update the other. Always use `back_populates` for bi-directional relationships.

### Cascades that delete too much

```python
class Owner(Base):
    pets: Mapped[list[Pet]] = relationship(cascade="all, delete-orphan")
```

If you `session.delete(owner)`, all pets go too. If you didn't intend that... default to weaker cascades and add as needed.

### Using `.any()` / `.has()` for "exists" when JOIN would do

For simple "users with at least one post":

```python
# Fine
stmt = select(User).where(User.posts.any())

# Also fine, sometimes faster
stmt = select(User).join(User.posts).distinct()
```

EXISTS subqueries (`.any()`) are usually fine. Profile if performance matters.

### Loading collections you'll filter in Python

```python
posts = list(user.posts)
recent = [p for p in posts if p.created_at >= cutoff]    # in Python!
```

Filter at the DB:

```python
recent = session.scalars(
    select(Post)
    .where(Post.author_id == user.id, Post.created_at >= cutoff)
).all()
```

---

## Interview-ready checklist

- [ ] You can declare one-to-many, many-to-one, one-to-one, many-to-many.
- [ ] You use `selectinload` for one-to-many and many-to-many; `joinedload` for many-to-one and one-to-one.
- [ ] You can articulate the N+1 problem and how to detect/fix it.
- [ ] You set `lazy="raise_on_sql"` defensively in production code.
- [ ] You combine cascades (`"all, delete-orphan"`) with DB-level `ondelete`.
- [ ] You use `.any()` / `.has()` for "exists" checks in queries.
- [ ] You know `back_populates` makes relationships bi-directional.
- [ ] You can chain eager loads for nested relationships.

---

**Next up:** [`06-transactions.md`](06-transactions.md) — commit, rollback, savepoints, isolation levels.
