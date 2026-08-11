# 01 — Pythonic Idioms Cheatsheet

For someone fluent in another language (Java, Go, JS, Ruby, C#, Kotlin, Scala…), the gap to *looking like a senior Python engineer in live coding* is mostly about **which idiom you reach for first**. The interviewer reads code from top to bottom, in real time. If your first instinct is the most-Pythonic version, you save 30 seconds of mental rewriting *and* signal fluency.

This file is organized as **"instinct from another language → Pythonic version"**, with a one-line note on *when not* to reach for it.

For Python footguns (the things that bite even fluent Python users), see [`python/tricky-questions.md`](../tricky-questions.md). This file is about *positive idioms*, not gotchas.

---

## Collections and iteration

### Loops that build a list → comprehensions

```python
# Instinct from another language
result = []
for s in slots:
    if s.is_free:
        result.append(s.start)

# Pythonic
result = [s.start for s in slots if s.is_free]
```

When *not* to: when the body has more than one operation, or you'd want to break out, or the comprehension would exceed ~80 chars. Then a real loop is more readable. The line is: "can a fluent Python reader parse this in one glance?"

### Dict from key/value pairs → dict comprehension

```python
# Instinct
mapping = {}
for s in slots:
    mapping[s.id] = s

# Pythonic
mapping = {s.id: s for s in slots}
```

### Counting things → `Counter`

```python
# Instinct
counts = {}
for word in words:
    counts[word] = counts.get(word, 0) + 1

# Pythonic
from collections import Counter
counts = Counter(words)
counts.most_common(3)   # bonus: ranked
```

### Grouping by key → `defaultdict` (or `itertools.groupby` if input is sorted)

```python
from collections import defaultdict

bookings_by_doctor = defaultdict(list)
for b in bookings:
    bookings_by_doctor[b.doctor_id].append(b)
```

`itertools.groupby` looks tempting but **only groups consecutive elements** — it's the wrong tool unless your input is already sorted by the key.

### Two iterables in lockstep → `zip`

```python
for slot, booking in zip(slots, bookings, strict=True):
    ...
```

The `strict=True` (3.10+) raises if they're different lengths. Use it. Silent length mismatches are a great way to mask bugs.

### Index *and* value → `enumerate`

```python
for i, slot in enumerate(slots):
    print(f"slot {i}: {slot}")
```

Never `for i in range(len(slots)):` followed by `slots[i]`. That's a code smell in any review.

### "Is at least one true" / "are all true" → `any` / `all`

```python
has_conflict = any(b.overlaps(new) for b in bookings)
all_free = all(s.is_free for s in slots)
```

Both short-circuit. Use the generator expression form (no surrounding `[ ]`) — it lets `any` stop as soon as it finds the first hit.

### Chunking an iterable → `itertools.batched` (3.12+) or a small helper

```python
from itertools import batched   # 3.12+

for chunk in batched(slots, 100):
    bulk_insert(chunk)
```

Pre-3.12, write the helper inline; everyone has done it:
```python
def chunked(iterable, n):
    it = iter(iterable)
    while batch := list(islice(it, n)):
        yield batch
```

### Flattening a list of lists → `chain.from_iterable`

```python
from itertools import chain
flat = list(chain.from_iterable(nested))
```

`sum(nested, [])` works but is O(n²). Don't write it.

---

## Choosing the right collection type

When the interviewer asks "which data structure would you use?" — these are the right defaults to reach for.

| You need... | Reach for | Why |
|---|---|---|
| Ordered, mutable list | `list` | Default. |
| Ordered, immutable record | `tuple` or `@dataclass(frozen=True)` | Tuple for ad-hoc, dataclass when fields have names. |
| Unique items, fast membership | `set` | O(1) `in`. |
| Stable insertion order, key→value | `dict` | Ordered since 3.7. |
| Append/pop from both ends | `collections.deque` | O(1) at both ends. `list.pop(0)` is O(n). |
| Counter-style aggregation | `collections.Counter` | Built-in `most_common`. |
| Dict with default values | `collections.defaultdict` | Less ceremony than `setdefault`. |
| Heap / priority queue | `heapq` (operates on a `list`) | No `Heap` class — `heapq.heappush(a_list, item)`. |
| Sorted container | `sortedcontainers.SortedList` (3rd party) | Stdlib has nothing — mention it if the interview asks. |

**Key distinction:** `list` vs `tuple` is *not* mutable vs immutable in spirit. It's "homogeneous sequence of unknown length" (list, like `list[Slot]`) vs "heterogeneous fixed-size record" (tuple, like `(name, age)`). Use `@dataclass` once the tuple has more than 2–3 fields — names beat positions.

---

## Records and value objects

### Instinct from Java/C# (POJO/POCO) → `@dataclass`

```python
from dataclasses import dataclass, field
from datetime import datetime

@dataclass(frozen=True, slots=True)
class Slot:
    start: datetime
    end: datetime
    doctor_id: str
    metadata: dict = field(default_factory=dict)
```

- `frozen=True` → immutable, hashable, safe in `set` and as `dict` keys.
- `slots=True` (3.10+) → no per-instance `__dict__`, lower memory, faster attribute access.
- `field(default_factory=...)` for mutable defaults. **Never** `metadata: dict = {}` — that's the classic mutable-default-arg footgun (see `tricky-questions.md`).

### When to use `NamedTuple` instead

```python
from typing import NamedTuple

class Point(NamedTuple):
    x: float
    y: float
```

Use when you want positional unpacking and tuple-compatibility. Otherwise `@dataclass` is more idiomatic and more flexible.

### When to use `pydantic.BaseModel` instead

When the data crosses a trust boundary — incoming JSON from an LLM, a request body, a config file. Pydantic validates and coerces; dataclasses do not.

```python
from pydantic import BaseModel, Field

class BookAppointmentArgs(BaseModel):
    doctor_id: str
    start_time: datetime
    duration_minutes: int = Field(gt=0, le=240)
```

Inside the codebase between trusted modules: `@dataclass`. At edges: `pydantic.BaseModel`.

### "Tagged union" (sealed interface in Kotlin / sum type in Rust) → `Union` of dataclasses + `match`

```python
@dataclass(frozen=True)
class CallStarted:
    call_id: str

@dataclass(frozen=True)
class TranscriptReceived:
    call_id: str
    text: str

@dataclass(frozen=True)
class CallEnded:
    call_id: str
    reason: str

CallEvent = CallStarted | TranscriptReceived | CallEnded

def handle(event: CallEvent) -> None:
    match event:
        case CallStarted(call_id):
            ...
        case TranscriptReceived(call_id, text):
            ...
        case CallEnded(call_id, reason):
            ...
```

This is the *most idiomatic 2026-era Python pattern* for modelling events / states / messages. Reach for it whenever the interview problem has "different kinds of X". It signals: I think in types, I know `match`, I write exhaustive handlers.

---

## Strings

### Always f-strings

```python
# Idiomatic
print(f"Slot at {slot.start:%H:%M} for {slot.duration.total_seconds() / 60:.0f} min")

# Debug-style (3.8+) — useful in interviews
print(f"{slot=}")   # prints "slot=Slot(start=..., end=...)"
```

`%`-formatting and `.format()` are tolerated but read as dated. Stick to f-strings.

### Joining

```python
", ".join(s.id for s in slots)        # ✓
"".join([str(x) for x in items])      # for a tight inner loop
```

Building a string with `+=` in a loop is O(n²). It works for small inputs and an interviewer probably won't call it out, but it's a cheap signal to do `"".join(...)` instead.

---

## Functions and dispatch

### `match/case` for closed-set dispatch

```python
def to_audio_format(codec: str) -> str:
    match codec:
        case "opus":
            return "audio/ogg"
        case "pcm" | "wav":
            return "audio/wav"
        case _:
            raise ValueError(f"unknown codec {codec!r}")
```

Reach for `match` over a chain of `if/elif` once you have ≥3 cases or are pattern-matching on shape (tuples, dataclasses).

### Single dispatch on type → `functools.singledispatch`

```python
from functools import singledispatch

@singledispatch
def render(event):
    raise TypeError(f"no renderer for {type(event)}")

@render.register
def _(event: TranscriptReceived) -> str:
    return f"User said: {event.text}"

@render.register
def _(event: CallEnded) -> str:
    return f"Call ended: {event.reason}"
```

Cleaner than `isinstance` chains. Most interviews won't reach for it, but mentioning it during a tradeoff discussion is a level signal.

### Partial application → `functools.partial`

```python
from functools import partial
log_warning = partial(logger.log, level="WARNING")
```

Common in tests and in "wire this callback up" code.

### Default arguments — never mutable

```python
# WRONG — bites everyone once
def add_event(event, history=[]):
    history.append(event)
    return history

# Right
def add_event(event, history=None):
    if history is None:
        history = []
    history.append(event)
    return history
```

See `tricky-questions.md` for the full explanation. In an interview, write the `None` form by reflex — interviewers *will* notice if you don't.

---

## Type hints that read well

Type hints are expected at senior level in 2026. A few small choices make them read cleanly:

### Use built-in generics, not `typing.List` etc.

```python
# 3.9+
def find_slots(bookings: list[Booking], horizon: timedelta) -> list[Slot]: ...

# 3.10+ unions
def parse(value: str | int) -> Slot | None: ...
```

`from typing import List, Optional, Union` is dated. Use `list`, `|`, and `T | None`.

### `Sequence` / `Mapping` / `Iterable` for parameters, concrete types for returns

```python
from collections.abc import Sequence, Iterable, Mapping

def find_slots(bookings: Sequence[Booking]) -> list[Slot]:
    ...
```

Why: callers can pass a list, tuple, or any sequence. The function returns specifically a list, so the caller knows they can mutate it. This is the **"accept widely, return specifically"** rule. Mentioning it in an interview is a strong signal.

### `TypedDict` for "I have to use a dict but I want shape-checking"

```python
from typing import TypedDict, NotRequired

class CallContext(TypedDict):
    call_id: str
    caller_phone: str
    locale: NotRequired[str]
```

Useful for incoming JSON when you don't want to reach for Pydantic.

### `Protocol` for duck typing with structure

```python
from typing import Protocol

class Speaks(Protocol):
    def say(self, text: str) -> None: ...

def greet_all(speakers: Iterable[Speaks]) -> None:
    for s in speakers:
        s.say("Hello")
```

Better than ABCs for "anything that has these methods". Usually overkill in a 60-min interview, but mention it if asked "how would you decouple this?".

---

## Resources and lifecycle

### `with` over manual cleanup

```python
# Always
with open("transcript.txt") as f:
    data = f.read()

# Multiple resources (3.10+ parens are nice)
with (
    open("input.txt") as src,
    open("output.txt", "w") as dst,
):
    dst.write(src.read())
```

### Custom context managers — use `@contextmanager`

```python
from contextlib import contextmanager
from time import perf_counter

@contextmanager
def timer(label: str):
    start = perf_counter()
    try:
        yield
    finally:
        print(f"{label}: {perf_counter() - start:.3f}s")

with timer("find_slots"):
    slots = find_slots(bookings, horizon)
```

For voice-agent code, the natural `with`-shaped concept is the **call session**: open at start, close at end, cleanup guaranteed even on exception. Reach for `@contextmanager` whenever you see "open / close" symmetry.

### Async version → `@asynccontextmanager`

```python
from contextlib import asynccontextmanager

@asynccontextmanager
async def call_session(call_id: str):
    session = await acquire(call_id)
    try:
        yield session
    finally:
        await session.close()

async with call_session(call_id) as s:
    ...
```

---

## Iterators and generators

### Lazy chains — when you don't need the whole list

```python
def transcripts(call):
    for frame in call.frames():       # iterator
        yield frame.transcript        # generator

# Caller pulls only what it needs
first_three = list(islice(transcripts(call), 3))
```

Memory-stable for large streams. Reach for generators when:
- The producer is naturally lazy (file, stream, paginated API).
- The consumer might short-circuit.
- The intermediate list would be wasteful.

### `yield from` to delegate

```python
def all_slots(calendars):
    for cal in calendars:
        yield from cal.free_slots()
```

### Exhaustion warning

A generator can only be iterated *once*. If the interviewer's code does:
```python
gen = (s for s in slots if s.is_free)
print(list(gen))  # all slots
print(list(gen))  # empty — gen is exhausted
```
…that's a real bug in the wild. If you need to iterate twice, materialize: `slots_free = list(s for s in slots if s.is_free)`.

---

## Errors

### Be specific in `except`

```python
# Lazy — swallows everything, hides bugs
try:
    do_thing()
except Exception:
    pass

# Better
try:
    do_thing()
except (ValueError, KeyError) as e:
    logger.warning("retrying after %s", e)
```

`except Exception` is acceptable as the *outermost* boundary of a long-running task (so a bug doesn't kill the whole call). It's never acceptable around three lines of business logic.

### Custom exception types — small hierarchy

```python
class BookingError(Exception):
    """Base for booking-related failures."""

class SlotUnavailable(BookingError): ...
class DoctorUnknown(BookingError): ...
```

Callers can catch the base or a specific subtype. Don't subclass `Exception` for trivial cases — bare `ValueError` is fine when there's no semantic add. The bar: "would a caller want to handle this differently from a generic error?"

### `raise ... from ...` to preserve the cause

```python
try:
    appointment = backend.book(slot)
except backend.HttpError as e:
    raise BookingError(f"failed to book slot {slot.id}") from e
```

Preserves the chain in tracebacks. Senior signal.

---

## Truthiness gotchas

### `if value:` vs `if value is not None:`

```python
# These are NOT the same thing
if booking_id:                # False for "", 0, [], {}, None
    ...
if booking_id is not None:    # only False for None
    ...
```

When the value can legitimately be `0`, `""`, `[]`, etc., **always** use `is not None`. MediBook has `appointment_count: int` fields where `0` is a valid value, not "missing" — `if count:` is wrong.

### Don't compare to True / False

```python
if x == True:    # don't
if x is True:    # don't
if x:            # do
```

### Use `is None` not `== None`

```python
if value is None:    # do
if value == None:    # don't (and pylint will yell)
```

`None` is a singleton; identity is the right check.

---

## Sorting and comparison

```python
sorted(slots, key=lambda s: s.start)
sorted(bookings, key=lambda b: (b.doctor_id, b.start))   # multi-key

from operator import attrgetter
sorted(slots, key=attrgetter("start"))    # marginally faster, more readable for senior code
```

For descending: `reverse=True`. For "sort by start ASC, then by duration DESC", use a tuple with negation — but for objects, define a key function or use `sorted(..., key=lambda s: (s.start, -s.duration))`.

Stable sort: `sorted` and `list.sort` are stable since Python 2.3. You can rely on this.

---

## "Pythonic" smell checklist

Before you submit a function in the interview, scan for:

- [ ] Any `for i in range(len(...))` — replace with `enumerate` or direct iteration.
- [ ] Any mutable default arg — switch to `None`.
- [ ] Any `+= ""` building a string in a loop — switch to `"".join`.
- [ ] Any nested `if x: if y:` — use `and`.
- [ ] Any `isinstance` chain on types you control — use `match` or `singledispatch`.
- [ ] Any return tuple with >3 fields — make it a `@dataclass`.
- [ ] Any `try: ... except: pass` — be specific or remove.
- [ ] Any function returning `None` *and* a value depending on path — split the function.
- [ ] Any unbounded list growing forever — does it need pagination, generators, or a max?

That checklist takes 30 seconds and catches most "this candidate is fine but not senior" signals.

---

**Next up:** [`02-async-and-streaming-patterns.md`](02-async-and-streaming-patterns.md) — async/await for voice agents.
