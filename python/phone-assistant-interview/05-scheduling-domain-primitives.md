# 05 — Scheduling Domain Primitives

MediBook is a scheduling platform with AI on top, not the reverse. Even when the surface problem is "AI agent", the substrate underneath is calendars, slots, doctors, time zones, and recurring availability. Expect at least one part of the interview to land here.

This file covers: how to model intervals and slots cleanly, how to detect conflicts and find free time, how to handle time zones and DST without bugs, and how to express recurring availability.

---

## The core types

Start with three small dataclasses. Resist the urge to add methods until you know what other operations exist.

```python
from dataclasses import dataclass
from datetime import datetime, timedelta

@dataclass(frozen=True, slots=True, order=True)
class Interval:
    """Half-open interval: [start, end). End is exclusive."""
    start: datetime
    end: datetime

    def __post_init__(self):
        if self.end <= self.start:
            raise ValueError(f"Empty or negative interval: {self.start} → {self.end}")

    @property
    def duration(self) -> timedelta:
        return self.end - self.start

    def overlaps(self, other: "Interval") -> bool:
        # Half-open: touching boundaries don't overlap
        return self.start < other.end and other.start < self.end

    def contains(self, other: "Interval") -> bool:
        return self.start <= other.start and other.end <= self.end


@dataclass(frozen=True, slots=True)
class Slot:
    """A bookable opening: an interval owned by a doctor."""
    interval: Interval
    doctor_id: str


@dataclass(frozen=True, slots=True)
class Booking:
    """A confirmed appointment."""
    id: str
    interval: Interval
    doctor_id: str
    patient_id: str
    reason: str
```

Why these choices, said out loud:

- **Half-open intervals (`[start, end)`).** This is the *only* sane convention. It means a 9:00 booking and a 10:00 booking don't overlap when both are 1 hour — the first ends at 10:00 (exclusive), the second starts at 10:00. Closed intervals (`[start, end]`) make adjacency ambiguous.
- **`frozen=True`.** Slots and bookings are value objects — you don't mutate them, you replace them. Frozen dataclasses are hashable, safe in sets, and rule out a class of bugs.
- **`__post_init__` validation.** The type system can't enforce "end > start"; the constructor can. Fail loudly at construction, not silently at use.
- **`overlaps` lives on `Interval`.** It's the one operation that's definitely intrinsic to the type. Other operations (free-slot search, booking conflict resolution) live in collaborators, not on the type.

---

## Overlap detection — the canonical formula

```python
def overlaps(a: Interval, b: Interval) -> bool:
    return a.start < b.end and b.start < a.end
```

Memorize this. It's correct for half-open intervals and works regardless of order. If you find yourself writing more than one line, you're overcomplicating it.

The four-cases-of-overlap diagram (handy for explaining):

```
case 1: a starts during b   case 2: a ends during b
       a:    [---)                  a: [----)
       b:  [---)                    b:    [----)

case 3: a contains b         case 4: a inside b
       a: [-------)                 a:    [--)
       b:    [--)                   b: [-------)
```

All four cases satisfy `a.start < b.end and b.start < a.end`. Cases where intervals are disjoint (`a` entirely before `b`, or vice versa) violate one of the conditions.

---

## Free-slot computation — three algorithms

The classic interview problem: given a doctor's working hours and existing bookings, find available slots of duration D.

### Approach 1: O(n) sorted sweep

When the booking list is small (a doctor's day rarely has more than 20 bookings), this is the right choice:

```python
def free_intervals(
    work_window: Interval,
    bookings: list[Booking],
) -> list[Interval]:
    """Return free time within work_window, given existing bookings."""
    booked = sorted(
        (b.interval for b in bookings if b.interval.overlaps(work_window)),
        key=lambda i: i.start,
    )
    free: list[Interval] = []
    cursor = work_window.start
    for b in booked:
        if cursor < b.start:
            free.append(Interval(cursor, b.start))
        cursor = max(cursor, b.end)
    if cursor < work_window.end:
        free.append(Interval(cursor, work_window.end))
    return free


def find_slots(
    work_window: Interval,
    bookings: list[Booking],
    duration: timedelta,
) -> list[Interval]:
    """Find all slots of `duration` that fit in the free time."""
    return [
        Interval(f.start, f.start + duration)
        for f in free_intervals(work_window, bookings)
        if f.duration >= duration
    ]
```

This is O(n log n) for the sort, O(n) for the sweep. For a doctor's day, that's microseconds. **Start here in any interview.**

### Approach 2: incrementally maintained sorted list

If you're booking and unbooking many times across the same calendar (e.g., a long-running call session that holds tentative slots), maintain the bookings as a `SortedList` from `sortedcontainers`:

```python
from sortedcontainers import SortedList

class DoctorCalendar:
    def __init__(self, doctor_id: str):
        self.doctor_id = doctor_id
        self._bookings = SortedList(key=lambda b: b.interval.start)

    def add(self, booking: Booking) -> None:
        self._check_no_conflict(booking)
        self._bookings.add(booking)

    def _check_no_conflict(self, booking: Booking) -> None:
        # Bisect for the rightmost booking that starts before this one ends.
        idx = self._bookings.bisect_right(_BookingKey(booking.interval.end))
        if idx > 0:
            prev = self._bookings[idx - 1]
            if prev.interval.overlaps(booking.interval):
                raise SlotUnavailable(booking.interval)
```

This is O(log n) per add. Mention `sortedcontainers` (third-party, but widely used) in the tradeoff discussion — stdlib has nothing equivalent.

### Approach 3: interval tree

For very large schedules with frequent overlap queries (think: a multi-doctor practice with 10k bookings/day), an interval tree is O(log n) per query. The `intervaltree` package implements one.

```python
from intervaltree import IntervalTree

tree = IntervalTree()
tree.addi(start_ts, end_ts, booking)
overlapping = tree[query_start:query_end]
```

In a 60-min interview, you almost never reach this. Mention it during the "how would this scale?" tradeoff, not in the first implementation.

---

## Time zones — the part that bites

**Three rules** that prevent ~90% of timezone bugs:

### Rule 1: Store UTC, render in user's tz

Every `datetime` in your storage and your business logic is `tzinfo=UTC`. You convert to the user's timezone only at rendering time (TTS, UI, logs that humans read).

```python
from datetime import datetime, timezone, UTC
from zoneinfo import ZoneInfo

# Storage
booking.interval.start  # tzinfo=UTC

# Rendering for a Paris user
paris = ZoneInfo("Europe/Paris")
local = booking.interval.start.astimezone(paris)
print(f"{local:%A %B %d at %H:%M}")
```

### Rule 2: Use `zoneinfo`, not `pytz`

Python 3.9+ has `zoneinfo` in the stdlib. `pytz` predates it and has a confusing `localize()` API. Use `ZoneInfo` always. If you see code passing a `pytz` timezone directly to `datetime(...)`, it has a bug.

```python
# Right
from zoneinfo import ZoneInfo
dt = datetime(2026, 5, 15, 9, 0, tzinfo=ZoneInfo("Europe/Paris"))

# Old / buggy
import pytz
dt = datetime(2026, 5, 15, 9, 0, tzinfo=pytz.timezone("Europe/Paris"))  # wrong offset
```

### Rule 3: Never use naive datetimes

```python
datetime.now()              # naive — has no tzinfo. Don't.
datetime.now(UTC)           # right
datetime.now(ZoneInfo("Europe/Paris"))   # also right
```

`datetime.utcnow()` is *also* naive — it returns the UTC time but with `tzinfo=None`. Avoid it; the Python docs themselves recommend `datetime.now(UTC)` instead.

### DST landmines

Daylight Saving Time is the source of half of all calendar bugs. The two cases:

**Spring forward (gap):**
On 2026-03-29 in Paris, 02:00 → 03:00 (the hour from 02:00 to 03:00 doesn't exist). What's the booking time for "02:30 on March 29 in Paris"?

```python
paris = ZoneInfo("Europe/Paris")
dt = datetime(2026, 3, 29, 2, 30, tzinfo=paris)
print(dt)        # 2026-03-29 02:30:00+01:00 (looks fine, but...)
print(dt.astimezone(UTC))  # 2026-03-29 01:30:00+00:00
# In standard-time terms, that's still in the gap. Most apps treat it as 03:30 wallclock.
```

`zoneinfo` does *not* raise — it gives you a "valid" datetime that's actually in the gap. **Decide your policy** for your app:
- "Reject bookings in the gap" — explicit check.
- "Move them to the start of DST" — explicit shift.
- "Trust the user" — accept and let the underlying datetime do whatever it does (don't recommend).

**Fall back (overlap):**
On 2026-10-25 in Paris, 03:00 → 02:00 (the hour from 02:00 to 03:00 happens twice). "02:30" is ambiguous — first occurrence (CEST) or second (CET)?

```python
dt_first = datetime(2026, 10, 25, 2, 30, tzinfo=paris, fold=0)   # 02:30 CEST
dt_second = datetime(2026, 10, 25, 2, 30, tzinfo=paris, fold=1)  # 02:30 CET
```

The `fold` attribute (PEP 495) disambiguates. Most apps default to `fold=0`. **Mention this in the interview if scheduling is a focus area.**

### Duration vs wall-clock time

A 1-hour appointment that starts at 1:30 AM on a spring-forward day:
- Duration arithmetic: `start + timedelta(hours=1)` → 2:30 AM (gap). The actual elapsed wall-clock time of the appointment will be 0 hours from your perspective, but actually 1 hour elapsed because the clock skipped.
- Wall-clock arithmetic: "1 hour after 1:30 AM by the clock" → 3:30 AM (because the gap consumed an hour).

For appointments, **always reason in UTC + duration**. Render in local time. Do not do `local + timedelta(hours=1)` when DST is possible — it'll be wrong on transition days.

---

## Recurring availability

Doctors have weekly templates: "Mondays 9:00–13:00 and 14:00–18:00, except holidays." The right tool is `dateutil.rrule`:

```python
from dateutil.rrule import rrule, WEEKLY, MO, TU, WE, TH, FR

starts = rrule(
    WEEKLY,
    byweekday=(MO, TU, WE, TH, FR),
    byhour=9,
    byminute=0,
    bysecond=0,
    dtstart=datetime(2026, 5, 5, tzinfo=UTC),
    until=datetime(2026, 6, 5, tzinfo=UTC),
)

for s in starts:
    work_window = Interval(s, s + timedelta(hours=4))
```

For the interview, *don't* implement an rrule from scratch — mention `dateutil.rrule` and write a thin wrapper:

```python
def expand_template(template: AvailabilityTemplate, window: Interval) -> list[Interval]:
    """Materialize the template into concrete intervals within `window`."""
    ...
```

The key tradeoff: **materialize lazily**. A doctor with availability 9–5 every weekday for 5 years is 1300+ intervals; you don't want to compute them all when the user asks for "next available". Compute them on demand, bounded by the query window.

---

## Composing availability and breaks

Real schedules are: `Working hours - Holidays - Breaks - Existing bookings = Free time`.

```python
def compute_free(
    working: list[Interval],
    holidays: list[Interval],
    breaks: list[Interval],
    bookings: list[Interval],
) -> list[Interval]:
    """Subtract holidays, breaks, bookings from working hours."""
    busy = sorted(holidays + breaks + bookings, key=lambda i: i.start)
    busy = _merge(busy)
    free: list[Interval] = []
    for w in working:
        free.extend(_subtract(w, busy))
    return free


def _merge(intervals: list[Interval]) -> list[Interval]:
    """Merge overlapping intervals. Assumes input sorted by start."""
    merged: list[Interval] = []
    for i in intervals:
        if merged and i.start <= merged[-1].end:
            merged[-1] = Interval(merged[-1].start, max(merged[-1].end, i.end))
        else:
            merged.append(i)
    return merged


def _subtract(window: Interval, busy: list[Interval]) -> list[Interval]:
    """Return parts of `window` not covered by `busy` (must be sorted, merged)."""
    free = []
    cursor = window.start
    for b in busy:
        if b.end <= cursor:
            continue
        if b.start >= window.end:
            break
        if b.start > cursor:
            free.append(Interval(cursor, b.start))
        cursor = max(cursor, b.end)
    if cursor < window.end:
        free.append(Interval(cursor, window.end))
    return free
```

Two sub-functions worth pulling out: `_merge` and `_subtract`. They're independently testable and the names tell you what they do. **The fact that you wrote two helpers instead of one nested loop is a senior signal.**

Note `_merge` mutates `merged[-1]` — but `Interval` is frozen, so we replace it instead of mutating in place. That's the dance: immutable values, mutable container.

---

## Worked example: `Calendar.find_slots`

A calendar that answers "give me the next K free slots of duration D for doctor X starting from time T":

```python
class Calendar:
    def __init__(
        self,
        doctor_id: str,
        templates: list[AvailabilityTemplate],
        bookings: list[Booking],
        breaks: list[Interval],
        holidays: list[Interval],
    ):
        self.doctor_id = doctor_id
        self.templates = templates
        self._bookings = sorted(bookings, key=lambda b: b.interval.start)
        self.breaks = breaks
        self.holidays = holidays

    def find_slots(
        self,
        from_time: datetime,
        duration: timedelta,
        *,
        limit: int = 5,
        horizon_days: int = 30,
    ) -> list[Interval]:
        window = Interval(from_time, from_time + timedelta(days=horizon_days))
        working = []
        for template in self.templates:
            working.extend(template.expand(window))
        bookings_in_window = [
            b.interval for b in self._bookings if b.interval.overlaps(window)
        ]
        free = compute_free(
            working,
            [h for h in self.holidays if h.overlaps(window)],
            [b for b in self.breaks if b.overlaps(window)],
            bookings_in_window,
        )
        result: list[Interval] = []
        for f in free:
            cursor = f.start
            while cursor + duration <= f.end and len(result) < limit:
                result.append(Interval(cursor, cursor + duration))
                cursor += duration
            if len(result) >= limit:
                break
        return result
```

Things to notice / verbalize:

- **Lazy materialization.** Templates expand only within `window`, not for all time.
- **Filtering by window early.** We don't iterate over all bookings, just those that overlap the window.
- **Bounded result.** `limit` defaults to 5; we stop slicing free intervals as soon as we have enough.
- **No optimization upfront.** Sorted-list scan; no interval tree. Mention "for ~100 bookings this is microseconds; if we needed to handle a multi-doctor practice with 10k+ bookings, I'd reach for an interval tree."

### Extensions worth being ready for

- "Now find slots across multiple doctors, return the best one per patient preference" → wrap `find_slots` per doctor and rank.
- "Now make booking atomic — two patients can't double-book" → put a lock around the `add` operation, or use a database with a unique constraint on `(doctor_id, interval_start)`.
- "Now handle 'first available within next 2 weeks'" → already handled by `horizon_days`.
- "Now render in patient's timezone" → render intervals through `astimezone(patient_tz)` at the boundary, not in `find_slots`.

---

## Edge cases worth proactively handling

- **Empty inputs**: zero bookings, zero working hours, duration > working hours. Return `[]` cleanly, don't crash.
- **`from_time` in the past**: clamp to "now" or raise — your call, but make it explicit.
- **Zero-length slots**: `__post_init__` validation catches this.
- **Booking that crosses midnight**: works naturally with UTC datetimes; only matters for rendering.
- **Slot at the boundary of a booking**: half-open intervals handle this — a slot ending at 10:00 and a booking starting at 10:00 don't overlap.
- **DST transition mid-slot**: covered above; in UTC + duration this is a non-issue.

Listing these out loud (even if you don't write tests for all of them) is a signal that you've thought about correctness, not just the happy path.

---

## Interview-ready checklist for scheduling code

- [ ] Intervals are half-open (`[start, end)`).
- [ ] Datetimes are tz-aware everywhere; UTC in storage, local in rendering.
- [ ] `zoneinfo`, never `pytz`. Never naive datetimes.
- [ ] DST gaps and overlaps are at least *mentioned* even if not handled.
- [ ] Validation is in the constructor (`__post_init__`).
- [ ] Free-slot computation is O(n log n), not O(n²).
- [ ] Templates are materialized lazily within a query window.
- [ ] At least one helper function (`_merge`, `_subtract`) — not one giant nested loop.
- [ ] Edge cases (empty input, boundary alignment, past times) are at least named.

---

**Next up:** [`06-testing-ai-systems.md`](06-testing-ai-systems.md) — how to test code that calls an LLM.
