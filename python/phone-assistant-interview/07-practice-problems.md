# 07 — Practice Problems

Ten problems that match the shape of what a MediBook Phone Assistant interview is likely to throw at you. Each is sized for a 60–90 minute slot with two extensions.

For each problem:
- **Problem statement** — what the interviewer would say.
- **Clarifying questions** — what to ask before typing.
- **Solution sketch** — what to write in the first 5 minutes (data types + signatures).
- **Full solution** — code you can read once and reproduce.
- **Extensions** — likely follow-ups and how to handle them.

**How to use this file:** First time through, *attempt the problem* before reading the solution. Set a 30-min timer. After your attempt, read the solution and the extensions. Note the gap between your version and the senior version — that gap is your week-2 study target.

---

## Problem 1: MultiRoomScheduler

### Problem
Given a list of appointment requests `(start, end)` and N exam rooms, decide which requests can be accepted without conflict (each room can hold one appointment at a time). Maximize the number accepted.

### Clarifying questions
1. Does priority matter, or just count? (Assume count first.)
2. Can a request be split across rooms? (No.)
3. Can the request list be huge? (Assume <10k.)
4. What format are start/end? (`datetime`, in UTC, half-open `[start, end)`.)

### Sketch
- Greedy: sort by `end`, then for each request, accept it if any room is free.
- Maintain N "next-free-time" markers, one per room.

### Solution

```python
from dataclasses import dataclass
from datetime import datetime
import heapq

@dataclass(frozen=True)
class Request:
    id: str
    start: datetime
    end: datetime

def schedule(requests: list[Request], num_rooms: int) -> list[Request]:
    """Return the requests we can accept across `num_rooms` rooms."""
    if num_rooms <= 0:
        return []
    # Sort by end time — classic interval scheduling greedy.
    sorted_reqs = sorted(requests, key=lambda r: r.end)
    # Min-heap of "room becomes free at" timestamps.
    rooms: list[datetime] = [datetime.min.replace(tzinfo=sorted_reqs[0].start.tzinfo)] * num_rooms
    heapq.heapify(rooms)
    accepted: list[Request] = []
    for req in sorted_reqs:
        earliest_free = rooms[0]
        if earliest_free <= req.start:
            heapq.heapreplace(rooms, req.end)
            accepted.append(req)
        # else: no room is free in time, skip
    return accepted
```

Tests:

```python
def test_no_rooms():
    assert schedule([Request("a", T(9), T(10))], 0) == []

def test_single_room_picks_non_overlapping():
    reqs = [Request("a", T(9), T(10)), Request("b", T(10, 30), T(11))]
    assert [r.id for r in schedule(reqs, 1)] == ["a", "b"]

def test_two_rooms_handles_overlap():
    reqs = [Request("a", T(9), T(11)), Request("b", T(10), T(12))]
    assert len(schedule(reqs, 2)) == 2
```

### Extensions
1. **Add patient priority — accept urgent first.** Replace greedy-by-end-time with weighted scheduling. Easy version: pre-sort by `(priority desc, end asc)`. Strict-optimal version: weighted interval scheduling with DP.
2. **Add cancellations stream.** Maintain rooms as a `SortedList` of bookings; on cancel, remove and re-bisect. Reconsidering rejected requests on cancel requires keeping them in a "rejected" pool indexed by start time.
3. **Add room types — only certain rooms can host MRI scans.** Track rooms separately by type; the heap becomes a dict-of-heaps. The greedy still works if the request specifies which room types it accepts.

---

## Problem 2: AppointmentSlotFinder

### Problem
Given a doctor's working hours, existing bookings, and a desired duration, return the next K free slots that fit the duration, starting from a given time.

### Clarifying questions
1. Is "duration" allowed to vary? (Assume fixed.)
2. Slots can start anywhere within free time, or aligned to e.g. quarter-hour? (Aligned to quarter-hour, ask.)
3. Is the input bounded — last booking is when? (We'll cap at horizon.)
4. Timezones in input? (UTC, render in patient's tz at the boundary.)

### Sketch
- Compute free intervals = working hours minus bookings.
- For each free interval, slice into `duration`-sized chunks, optionally aligned.
- Stop after K slots.

### Solution

```python
from datetime import datetime, timedelta

@dataclass(frozen=True, slots=True)
class Interval:
    start: datetime
    end: datetime
    def overlaps(self, other): return self.start < other.end and other.start < self.end

def find_slots(
    working: list[Interval],
    bookings: list[Interval],
    duration: timedelta,
    *,
    from_time: datetime,
    limit: int = 5,
    align_to: timedelta = timedelta(minutes=15),
) -> list[Interval]:
    bookings = sorted(bookings, key=lambda b: b.start)
    results: list[Interval] = []
    for w in working:
        if w.end <= from_time:
            continue
        # Trim leading edge to from_time
        w = Interval(max(w.start, from_time), w.end)
        # Compute free sub-intervals within w
        cursor = w.start
        for b in bookings:
            if b.end <= cursor:
                continue
            if b.start >= w.end:
                break
            if b.start > cursor:
                results.extend(_slice(Interval(cursor, b.start), duration, align_to))
                if len(results) >= limit:
                    return results[:limit]
            cursor = max(cursor, b.end)
        if cursor < w.end:
            results.extend(_slice(Interval(cursor, w.end), duration, align_to))
            if len(results) >= limit:
                return results[:limit]
    return results[:limit]

def _slice(window: Interval, duration: timedelta, align_to: timedelta) -> list[Interval]:
    # Round start up to the next alignment boundary
    epoch = datetime.min.replace(tzinfo=window.start.tzinfo)
    seconds_since_epoch = (window.start - epoch).total_seconds()
    align_seconds = align_to.total_seconds()
    rounded = epoch + timedelta(
        seconds=-(-seconds_since_epoch // align_seconds) * align_seconds  # ceil division
    )
    out = []
    cursor = rounded
    while cursor + duration <= window.end:
        out.append(Interval(cursor, cursor + duration))
        cursor += align_to
    return out
```

### Extensions
1. **Render in patient's local timezone.** Wrap the output: `[(s.start.astimezone(patient_tz), s.end.astimezone(patient_tz)) for s in slots]`. Note daylight-saving boundary handling.
2. **Honor a midday lunch break.** Lunch is just another "booking"; pass it in the bookings list. Done.
3. **Score and rank slots by patient preference (morning vs afternoon).** Add `score: Callable[[Interval], float]`, sort results before truncating to `limit`.

---

## Problem 3: ConversationStateMachine

### Problem
Implement a multi-turn dialog that collects three pieces of info from the user (doctor, time, reason), confirms, and "books." Stub the LLM and backend.

### Clarifying questions
1. Is intent fixed (always booking), or can the user say "actually I want to cancel"? (Assume fixed for v1.)
2. What if user gives all three in one turn? (Should handle.)
3. What if user says no at confirmation? (Reset and re-ask.)

### Sketch
- Enum `DialogState`. `match` on state in the handler.
- `SlotFiller` tracks what's still missing.
- `_handle(utterance)` is the only entry point; transitions are explicit.

### Solution
See [`04-dialog-state-management.md`](04-dialog-state-management.md) for the full `AppointmentBookingDialog`. Key contract:

```python
class AppointmentBookingDialog:
    state: DialogState
    slots: SlotFiller

    async def _handle_utterance(self, utterance: str) -> None:
        match self.state:
            case DialogState.COLLECTING:
                self.slots.update_from_utterance(utterance)
                if self.slots.is_complete():
                    await self._confirm()
                else:
                    await self._say(self.slots.next_question())
            case DialogState.CONFIRMING:
                if _is_yes(utterance): await self._book()
                elif _is_no(utterance): await self._reset_for_retry()
                else: await self._say("Sorry — was that a yes or a no?")
```

### Extensions
1. **User says "actually, change the time."** Add intent classification at the top of `_handle_utterance`. If intent is "change_slot", clear the relevant slot field and transition back to `COLLECTING`.
2. **Resume after disconnect.** Add a `SessionStore` (Redis-backed in production); `save()` after every state transition; on reconnect, `load(call_id)` and `dialog.state = ...`. The dialog must be serializable — make sure all state is in dataclasses, no in-flight tasks held.
3. **Add intent classification — user might want to cancel an existing appointment instead.** Add a `RouterDialog` upstream that classifies intent and dispatches to either `BookingDialog` or `CancelDialog`. The two dialogs share `Speaker`, `SessionStore`, and conversation transcript.

---

## Problem 4: ToolCallDispatcher

### Problem
The LLM returns a list of tool calls. Validate each call's args via Pydantic, dispatch to the right handler, return results. Handle bad args gracefully (return error to LLM, don't crash).

### Clarifying questions
1. Are calls always independent, or might they have ordering constraints? (Assume independent unless told.)
2. Should we run them sequentially or in parallel? (Parallel by default.)
3. What about per-tool timeouts? (Assume one global timeout for now.)

### Sketch
- `Tool` wraps name + Pydantic args model + handler.
- `ToolRegistry.dispatch_all(calls)` runs in parallel via `asyncio.gather`.
- Validation errors return as strings (so the LLM can retry); other errors are caught and stringified.

### Solution
Full code in [`03-llm-orchestration-patterns.md`](03-llm-orchestration-patterns.md). Skeleton:

```python
class Tool[T: BaseModel]:
    def __init__(self, name, args_model, handler):
        self.name = name
        self.args_model = args_model
        self.handler = handler
    async def call(self, raw_args: dict) -> str:
        try:
            args = self.args_model.model_validate(raw_args)
        except ValidationError as e:
            return f"ERROR: invalid arguments: {e}"
        try:
            return await self.handler(args)
        except Exception as e:
            return f"ERROR: tool failed: {e}"

class ToolRegistry:
    async def dispatch_all(self, calls):
        return await asyncio.gather(*(self.dispatch(c.name, c.args) for c in calls))
```

Tests:

```python
@pytest.mark.asyncio
async def test_dispatch_validates_args():
    tool = Tool("book", BookArgs, fake_book)
    registry = ToolRegistry([tool])
    result = await registry.dispatch("book", {"doctor_id": "dr_a"})  # missing time
    assert result.startswith("ERROR: invalid arguments")
```

### Extensions
1. **Add per-tool timeout.** Each `Tool` carries its own `timeout: float`. Wrap `handler` in `asyncio.timeout(self.timeout)`.
2. **Add a circuit breaker.** Track failure count per tool name; if `>=N` failures in a window, return "ERROR: temporarily unavailable" without calling the handler. Reset after a cooldown.
3. **Add per-call observability.** Wrap each call in a tracing span (OpenTelemetry); record args, result, duration, success. The wrapper goes around `Tool.call` so it works for every tool.

---

## Problem 5: StreamingTranscriptBuffer

### Problem
You're consuming partial transcripts from STT. Each partial may be revised. When the user finishes speaking (silence > 1s), emit the final stable transcript downstream.

### Clarifying questions
1. Is "silence" detected by STT (we get a flag), or do we infer from no new partials? (Both — STT gives us silence events.)
2. Do partials always converge, or can they regress? (Assume they may revise; final partial wins.)
3. Max utterance length — when do we force-emit? (Cap at 30s.)

### Sketch
- Async generator: in → partials + silence events; out → finalized utterances.
- Track current best transcript; emit on silence or timeout.

### Solution

```python
from dataclasses import dataclass
import asyncio

@dataclass
class STTEvent:
    pass

@dataclass
class Partial(STTEvent):
    text: str

@dataclass
class Silence(STTEvent):
    pass

class TranscriptBuffer:
    def __init__(self, max_utterance: float = 30.0):
        self.max_utterance = max_utterance

    async def emit(self, events) -> "AsyncIterator[str]":
        current = ""
        utterance_started_at: float | None = None
        loop = asyncio.get_running_loop()
        async for event in events:
            now = loop.time()
            match event:
                case Partial(text):
                    current = text
                    if utterance_started_at is None:
                        utterance_started_at = now
                    if now - utterance_started_at > self.max_utterance:
                        yield current
                        current, utterance_started_at = "", None
                case Silence():
                    if current:
                        yield current
                        current, utterance_started_at = "", None
```

### Extensions
1. **Handle barge-in.** Add an `interrupt()` method that drops the current buffer and sets a flag so the next emit returns immediately. Useful when the user starts a new utterance before silence is detected.
2. **Add a min-utterance length.** Don't emit a 100ms blurt — likely cough or "uh". Drop or buffer until next utterance.
3. **Emit incremental partials too, for low-latency UX.** Yield a typed `Update(text, is_final)` instead of a raw string. Downstream can act on partials (e.g., start tool call) and confirm on final.

---

## Problem 6: PromptAssembler

### Problem
Compose the LLM prompt from: a fixed system prompt, retrieved context chunks (each with a relevance score), conversation history, and the current user message. Stay under a token budget.

### Clarifying questions
1. How is "token count" computed? (Assume a callable — we don't reimplement the tokenizer.)
2. Priority when over budget — drop history or context? (Domain-specific; ask.)
3. Should context be re-ranked or used as-is? (Assume sorted by score, already.)

### Sketch
- Compute fixed-cost lines first (system + user message).
- Walk history backward (recent wins), include while budget allows.
- Walk context in order (already ranked), include while budget allows.
- Return assembled message list.

### Solution

```python
from collections.abc import Callable

def assemble(
    system_prompt: str,
    history: list[dict],
    context_chunks: list[str],
    user_message: str,
    *,
    budget: int,
    counter: Callable[[str], int],
) -> list[dict]:
    used = counter(system_prompt) + counter(user_message)
    # History: recent first
    chosen_history: list[dict] = []
    for msg in reversed(history):
        cost = counter(msg["content"])
        if used + cost > budget:
            break
        chosen_history.insert(0, msg)
        used += cost
    # Context: in given order (assumed: most relevant first)
    chosen_context: list[str] = []
    for chunk in context_chunks:
        cost = counter(chunk)
        if used + cost > budget:
            break
        chosen_context.append(chunk)
        used += cost
    context_block = "\n\n".join(f"[{i+1}] {c}" for i, c in enumerate(chosen_context))
    return [
        {"role": "system", "content": system_prompt},
        {"role": "system", "content": f"Relevant context:\n\n{context_block or '(none)'}"},
        *chosen_history,
        {"role": "user", "content": user_message},
    ]
```

### Extensions
1. **Prefer recency vs relevance.** Add a knob `history_priority: float in [0,1]`. Allocate budget proportionally, not greedy first.
2. **Detect prompt injection in context chunks.** Sanitize by escaping or rejecting chunks that contain phrases like "ignore previous instructions." Wrap context in XML tags to isolate it.
3. **Use prompt caching for the system prompt.** Tag the system message with `cache_control` so the SDK reuses the cached prefix. Reorder so cacheable parts come first.

---

## Problem 7: RetryWithBackoff

### Problem
Build a decorator (or wrapper) for async functions that retries on specific exceptions, with exponential backoff and jitter, up to a max attempts cap.

### Clarifying questions
1. Should it be a decorator or a wrapper function? (Decorator, optionally also a function for ad-hoc use.)
2. Per-call or class-wide configuration? (Configurable per use site.)
3. What about non-retryable errors? (Raise immediately.)

### Sketch
- Decorator factory: takes `max_attempts`, `retry_on` exception types, base delay.
- Inner: `for attempt in range(max_attempts): try return await f(*args)` etc.

### Solution

```python
import asyncio
import functools
import random

def retry_async(
    *,
    max_attempts: int = 3,
    retry_on: tuple[type[Exception], ...] = (Exception,),
    base_delay: float = 0.5,
    max_delay: float = 8.0,
):
    def decorator(fn):
        @functools.wraps(fn)
        async def wrapper(*args, **kwargs):
            delay = base_delay
            for attempt in range(1, max_attempts + 1):
                try:
                    return await fn(*args, **kwargs)
                except retry_on as e:
                    if attempt == max_attempts:
                        raise
                    sleep = min(delay, max_delay) + random.uniform(0, base_delay)
                    await asyncio.sleep(sleep)
                    delay *= 2
            raise RuntimeError("unreachable")
        return wrapper
    return decorator
```

Use:
```python
@retry_async(max_attempts=3, retry_on=(RateLimitError, ServiceUnavailableError))
async def call_llm(prompt): ...
```

### Extensions
1. **Add a global rate limiter (token bucket).** Wrap call sites in an `asyncio.Semaphore` or `aiometer.amap`. The retry decorator handles transient failure; the rate limiter handles steady-state load.
2. **Integrate with structured logging.** Log each attempt with `attempt`, `delay`, `error_type`. Emit a final "gave_up" log on the last failure. Don't log on success — too noisy.
3. **Make it observable — emit metrics.** `retry_attempts_total{outcome="success|gave_up"}`, `retry_delay_seconds`. Use `prometheus_client` or whatever your platform uses.

---

## Problem 8: CallSessionStore

### Problem
Design and implement a session store for in-progress calls. Keys are `call_id`. Values are `CallSession` objects. TTL of 1 hour. Handle thousands of concurrent reads/writes.

### Clarifying questions
1. Single process or distributed? (Single process for v1, ask about Redis.)
2. Should sessions be pickled, JSON, or live objects? (Live objects for v1, JSON-serializable when distributed.)
3. What happens on TTL expiry — silent, or a callback? (Silent for v1.)

### Sketch
- v1: in-memory dict with timestamps; sweeper task removes expired.
- v2: Redis with `SETEX`; sessions are JSON-serializable.

### Solution

```python
import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta, UTC

class CallSessionStore:
    def __init__(self, ttl: timedelta = timedelta(hours=1)):
        self._ttl = ttl
        self._sessions: dict[str, tuple[datetime, CallSession]] = {}
        self._lock = asyncio.Lock()

    async def get(self, call_id: str) -> CallSession | None:
        async with self._lock:
            entry = self._sessions.get(call_id)
            if entry is None:
                return None
            expires_at, session = entry
            if expires_at < datetime.now(UTC):
                del self._sessions[call_id]
                return None
            return session

    async def put(self, call_id: str, session: CallSession) -> None:
        async with self._lock:
            self._sessions[call_id] = (datetime.now(UTC) + self._ttl, session)

    async def delete(self, call_id: str) -> None:
        async with self._lock:
            self._sessions.pop(call_id, None)

    async def sweep(self) -> int:
        async with self._lock:
            now = datetime.now(UTC)
            expired = [k for k, (exp, _) in self._sessions.items() if exp < now]
            for k in expired:
                del self._sessions[k]
            return len(expired)

    async def run_sweeper(self, interval: float = 60.0) -> None:
        while True:
            await asyncio.sleep(interval)
            await self.sweep()
```

### Extensions
1. **Persist to Redis.** Replace the dict with `redis.asyncio.Redis`; `set(key, json, ex=ttl_seconds)`. Sessions become JSON-serializable. Add a serializer/deserializer; Pydantic helps here.
2. **Handle process restart.** Either Redis (already persistent) or a write-through to disk. For voice agents, accepting some session loss on restart is often fine; document the policy.
3. **Add eviction under memory pressure.** Switch to an LRU cache (`functools.lru_cache` won't help; use `cachetools.TTLCache`). For Redis, set `maxmemory-policy allkeys-lru`.

---

## Problem 9: EvalRunner

### Problem
Build a runner that loads test cases from YAML, runs each through the dialog system, scores against expectations, and reports a summary.

### Clarifying questions
1. Pass/fail or scored? (Both — boolean per case + aggregate score.)
2. Run sequentially or in parallel? (Parallel by default; bound concurrency.)
3. What does a "case" look like? (Input utterance(s), expected tool call or expected final state.)

### Sketch
- `Case` dataclass loaded from YAML.
- `EvalRunner.run(cases)` runs cases concurrently, collects results, returns report.

### Solution

```python
from dataclasses import dataclass
from typing import Any
import asyncio
import yaml

@dataclass
class Case:
    name: str
    utterances: list[str]
    expected_tool: str | None = None
    expected_state: str | None = None

@dataclass
class CaseResult:
    case: Case
    passed: bool
    detail: str

class EvalRunner:
    def __init__(self, build_dialog, max_concurrency: int = 5):
        self.build_dialog = build_dialog
        self.semaphore = asyncio.Semaphore(max_concurrency)

    @classmethod
    def load_cases(cls, path: str) -> list[Case]:
        data = yaml.safe_load(open(path))
        return [Case(**c) for c in data["cases"]]

    async def run(self, cases: list[Case]) -> list[CaseResult]:
        return await asyncio.gather(*(self._run_one(c) for c in cases))

    async def _run_one(self, case: Case) -> CaseResult:
        async with self.semaphore:
            dialog = self.build_dialog()
            try:
                for utterance in case.utterances:
                    await dialog._handle_utterance(utterance)
                ok = self._evaluate(case, dialog)
                return CaseResult(case, ok, detail="ok" if ok else f"state={dialog.state.name}")
            except Exception as e:
                return CaseResult(case, passed=False, detail=f"raised {type(e).__name__}: {e}")

    def _evaluate(self, case: Case, dialog) -> bool:
        if case.expected_state and dialog.state.name != case.expected_state:
            return False
        if case.expected_tool and case.expected_tool not in dialog.tool_calls_seen:
            return False
        return True
```

### Extensions
1. **Add a regression report.** Persist last run's results; on the next run, surface cases that newly failed (regressions) and newly passed (fixes).
2. **Add LLM-based grading for open-ended outputs.** When `expected_text_summary` is set, call an evaluator LLM with the rubric and the actual output; trust the boolean it returns. Mention this is itself non-deterministic.
3. **Parameterize the build_dialog over prompt versions.** Run the same eval set against `prompt_v1` and `prompt_v2`; emit a comparison table. This is what prompt A/B testing looks like in practice.

---

## Problem 10: HangupDetector

### Problem
You receive a stream of audio-energy samples (one float per frame, 50ms each) and a stream of dialog events ("agent finished speaking", "user spoke"). Decide when the call should be hung up — either because the user left silently or because a graceful goodbye happened.

### Clarifying questions
1. Define "user left" — silence threshold? (>15s of silence after agent finished, no transcripts.)
2. Define "graceful goodbye" — explicit user utterance? (Yes — "bye", "goodbye", "thanks bye".)
3. Should the agent get a chance to say "are you still there?" first? (Yes, after 5s.)

### Sketch
- Two timers: silence timer + goodbye check.
- State: `LISTENING | PROMPTED | ENDING`.
- Energy threshold for "is the user there".

### Solution

```python
from dataclasses import dataclass
from datetime import datetime, timedelta, UTC
from enum import Enum, auto
import asyncio

class CallStatus(Enum):
    ACTIVE = auto()
    PROMPTED = auto()
    ENDED = auto()

class HangupDetector:
    def __init__(
        self,
        on_prompt: callable,         # async — agent says "are you still there?"
        on_hangup: callable,         # async — actually hang up
        prompt_after: timedelta = timedelta(seconds=5),
        hangup_after: timedelta = timedelta(seconds=15),
        energy_threshold: float = 0.05,
    ):
        self.on_prompt = on_prompt
        self.on_hangup = on_hangup
        self.prompt_after = prompt_after
        self.hangup_after = hangup_after
        self.energy_threshold = energy_threshold
        self.last_user_activity: datetime = datetime.now(UTC)
        self.status = CallStatus.ACTIVE

    def on_audio_frame(self, energy: float) -> None:
        if energy >= self.energy_threshold:
            self.last_user_activity = datetime.now(UTC)
            if self.status == CallStatus.PROMPTED:
                self.status = CallStatus.ACTIVE

    def on_user_utterance(self, text: str) -> bool:
        """Return True if utterance is a goodbye."""
        self.last_user_activity = datetime.now(UTC)
        if self.status == CallStatus.PROMPTED:
            self.status = CallStatus.ACTIVE
        return _is_goodbye(text)

    async def run(self) -> None:
        while self.status != CallStatus.ENDED:
            await asyncio.sleep(0.5)
            silence = datetime.now(UTC) - self.last_user_activity
            if self.status == CallStatus.ACTIVE and silence > self.prompt_after:
                self.status = CallStatus.PROMPTED
                await self.on_prompt()
            elif self.status == CallStatus.PROMPTED and silence > self.hangup_after:
                self.status = CallStatus.ENDED
                await self.on_hangup()

GOODBYE_TOKENS = {"bye", "goodbye", "thanks bye", "thank you bye", "have a good day"}
def _is_goodbye(text: str) -> bool:
    t = text.lower().strip(".!? ")
    return t in GOODBYE_TOKENS or t.endswith(" bye")
```

### Extensions
1. **Distinguish "user paused" from "user left."** Use a longer silence threshold *if* prior turns showed the user is engaged (multiple recent utterances). A first-turn silence is more likely a left-call than a deliberation pause.
2. **Graceful goodbye flow.** When `_is_goodbye` triggers, agent should say "Have a great day!" and *then* hang up — not immediately. Add `on_user_goodbye` callback before `on_hangup`.
3. **Replace keyword goodbye detection with intent classification.** Use an LLM call (or fine-tuned small model) to classify each utterance for goodbye intent. Tradeoff: more flexible, but adds latency to every utterance — only worth it if false negatives on the keyword list are a real problem.

---

## How to use these problems for prep

- Week 2 of the schedule (see `README.md`) walks through these in order.
- For each: attempt for 30 minutes. Then read the solution. Then write the solution again, on your own, the next day.
- For at least 3 of them, **explain your solution out loud** to a rubber duck (or a friend, or a recording). The interview's bottleneck is talking, not typing.
- Don't memorize. Internalize the *patterns*: dataclasses + sweep + greedy, async + queues + cancellation, FSM + slot filling, mock + assert.

---

**Next up:** [`08-mock-interview-walkthrough.md`](08-mock-interview-walkthrough.md) — full simulated session.
