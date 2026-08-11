# 02 — Async and Streaming Patterns

Voice agents are async-first. Audio arrives in frames, transcripts arrive partial, LLM responses arrive token-by-token, TTS goes back as a stream. If you can't reason about asyncio under pressure, this interview will be hard.

This file assumes you know the *basics* (coroutines, `async def`, `await`, `asyncio.run`). For the basics, see [`python/expert-syllabus.md`](../expert-syllabus.md) Section 3.3. This file is the next layer up: **patterns specific to streaming, real-time, partially-failing systems**.

---

## Mental model in 60 seconds

- **Coroutine**: `async def f(): ...` — calling `f()` returns a coroutine object; **nothing runs** until something awaits it.
- **Task**: a coroutine scheduled on the loop. `task = asyncio.create_task(f())` — runs in the background, returns a handle.
- **Event loop**: single thread; switches between tasks at `await` points. There is **no preemption** — a task that doesn't await will block every other task.
- **Future**: lower-level building block; you mostly interact via Tasks.

The single most important consequence: **CPU-heavy code in a coroutine starves the loop**. If you call a sync function that takes 200ms, *every* concurrent call hangs for 200ms.

```python
# WRONG — blocks the loop
async def transcribe(audio):
    return slow_sync_whisper(audio)   # 500ms of CPU

# Right — offload to thread pool
async def transcribe(audio):
    return await asyncio.to_thread(slow_sync_whisper, audio)
```

Use `asyncio.to_thread(fn, *args)` (3.9+) for sync I/O. Use `loop.run_in_executor(executor, fn, ...)` with a `ProcessPoolExecutor` for CPU-bound work.

---

## Streaming: `async for` and async generators

Async generators are the natural shape for "data arrives over time".

```python
async def transcript_stream(audio_frames):
    """Consume audio frames, yield partial transcripts as they stabilize."""
    buffer = []
    async for frame in audio_frames:
        buffer.append(frame)
        if frame.is_silence:
            text = await stt.transcribe(b"".join(buffer))
            buffer.clear()
            yield text
```

The consumer:

```python
async for partial in transcript_stream(audio_frames):
    await process(partial)
```

Use async generators when:
- The producer naturally yields results over time.
- The consumer can short-circuit (only need the first stable transcript, etc.).
- You don't want to buffer the whole stream in memory.

**Don't** use one when the consumer needs all the data anyway and the producer is naturally batch — just `await` and return a list.

---

## Concurrency primitives

### `asyncio.gather` — fan out and wait for all

```python
results = await asyncio.gather(
    fetch_doctor(doctor_id),
    fetch_calendar(doctor_id),
    fetch_patient_history(patient_id),
)
doctor, calendar, history = results
```

By default, if any one fails, `gather` cancels the others and re-raises. Pass `return_exceptions=True` to get exceptions back as values instead.

### `asyncio.as_completed` — fan out, process as each finishes

```python
async for coro in asyncio.as_completed([fetch_a(), fetch_b(), fetch_c()]):
    result = await coro
    process(result)
```

Use when downstream processing is independent and you want to start as soon as the first result lands.

### `asyncio.TaskGroup` (3.11+) — structured concurrency

```python
async with asyncio.TaskGroup() as tg:
    t1 = tg.create_task(fetch_a())
    t2 = tg.create_task(fetch_b())
# tasks are awaited at exit; if any raises, the others are cancelled
```

`TaskGroup` is the modern replacement for `gather` when you want **all-or-nothing** semantics with proper cancellation. Reach for it in 3.11+ code.

### `asyncio.Queue` — backpressure between producers and consumers

```python
queue: asyncio.Queue[AudioFrame] = asyncio.Queue(maxsize=100)

async def producer():
    async for frame in mic_stream():
        await queue.put(frame)   # blocks if queue is full → backpressure

async def consumer():
    while True:
        frame = await queue.get()
        await process(frame)
        queue.task_done()
```

`maxsize` is the backpressure knob. Without it, a fast producer + slow consumer eats memory until OOM. **In an interview, mentioning the maxsize and what happens when it's hit is a strong signal.**

---

## Cancellation: the part everyone gets wrong

When a phone call ends mid-LLM-response, you need to stop the LLM call, the TTS stream, the transcript buffer — everything. Cancellation is how.

### How cancellation works

`task.cancel()` schedules a `CancelledError` to be raised inside the task at the next `await`. The task gets one chance to clean up:

```python
async def long_thing():
    try:
        await something()
    except asyncio.CancelledError:
        await cleanup()       # ok
        raise                 # re-raise so caller knows it cancelled
```

**Three rules** that catch most candidates out:

1. **Re-raise `CancelledError`.** If you catch it and don't re-raise, the task pretends it finished normally. The cancellation is silently lost.

2. **Don't blanket-catch `Exception`.** In 3.7 and earlier, `CancelledError` was an `Exception`. In 3.8+ it's a `BaseException` and `except Exception` won't catch it — but legacy code still does. Be explicit: catch `CancelledError` separately if you need it.

3. **Cleanup that awaits can itself be cancelled.** If the loop is shutting down, your `finally` block can be interrupted. Use `asyncio.shield(...)` to protect critical cleanup:
   ```python
   try:
       ...
   finally:
       await asyncio.shield(release_resource())
   ```

### Timeouts

```python
# 3.11+
async with asyncio.timeout(5.0):
    response = await llm.complete(prompt)
# raises TimeoutError if not done in 5s

# Older
try:
    response = await asyncio.wait_for(llm.complete(prompt), timeout=5.0)
except asyncio.TimeoutError:
    ...
```

Reach for `asyncio.timeout` (the context-manager form) in 3.11+ — it's cleaner and composes better. **Interview signal: every external call should have a timeout. State that out loud when you write one.**

### Cancellation propagation in TaskGroup

```python
async with asyncio.TaskGroup() as tg:
    tg.create_task(stt_loop())
    tg.create_task(llm_loop())
    tg.create_task(tts_loop())
```

If any of these raise, the others are cancelled. If the outer code cancels the surrounding task, all three are cancelled. This is the "structured concurrency" win — there's a single point of supervision.

---

## Producer / consumer pattern for voice

The canonical voice-agent pipeline is three loops connected by queues:

```
mic ─▶ AudioFrame queue ─▶ STT loop ─▶ Transcript queue ─▶ Dialog loop ─▶ TTS Token queue ─▶ TTS loop ─▶ speaker
```

Sketch:

```python
class CallPipeline:
    def __init__(self):
        self.audio_in: asyncio.Queue[AudioFrame] = asyncio.Queue(maxsize=200)
        self.transcripts: asyncio.Queue[str] = asyncio.Queue(maxsize=20)
        self.tts_tokens: asyncio.Queue[str] = asyncio.Queue(maxsize=200)

    async def stt_loop(self):
        async for partial in stt.stream(self._audio_iter()):
            if partial.is_final:
                await self.transcripts.put(partial.text)

    async def dialog_loop(self):
        while True:
            user_text = await self.transcripts.get()
            async for token in llm.stream(user_text):
                await self.tts_tokens.put(token)
            await self.tts_tokens.put(SENTINEL)   # marks end of utterance

    async def tts_loop(self):
        while True:
            token = await self.tts_tokens.get()
            if token is SENTINEL:
                await tts.flush()
                continue
            await tts.feed(token)

    async def run(self):
        async with asyncio.TaskGroup() as tg:
            tg.create_task(self.stt_loop())
            tg.create_task(self.dialog_loop())
            tg.create_task(self.tts_loop())

    async def _audio_iter(self):
        while True:
            yield await self.audio_in.get()
```

This is the kind of code the interview might walk you through. Things to notice:
- Queues with `maxsize` provide backpressure.
- `TaskGroup` provides structured cancellation.
- A sentinel value (`SENTINEL = object()`) marks "end of one logical unit" inside a continuous queue.
- `_audio_iter` adapts a queue to an async iterator.

---

## Worked example: `StreamingDialog` with interruption

This is the kind of thing an interviewer might ask you to build incrementally. We'll go in three steps.

### Step 1: just stream

```python
import asyncio
from dataclasses import dataclass
from collections.abc import AsyncIterator

@dataclass
class Token:
    text: str
    is_final: bool = False

class StreamingDialog:
    def __init__(self, llm, tts):
        self.llm = llm
        self.tts = tts

    async def respond(self, user_text: str) -> None:
        async for token in self.llm.stream(user_text):
            await self.tts.feed(token.text)
        await self.tts.flush()
```

### Step 2: add cancellation (interruption)

The interviewer says: "Now add support for the user interrupting the agent mid-response. When you detect the user started talking, stop talking."

```python
class StreamingDialog:
    def __init__(self, llm, tts):
        self.llm = llm
        self.tts = tts
        self._current: asyncio.Task | None = None

    async def respond(self, user_text: str) -> None:
        # Cancel any in-flight response before starting a new one
        if self._current is not None and not self._current.done():
            self._current.cancel()
            try:
                await self._current
            except asyncio.CancelledError:
                pass

        self._current = asyncio.create_task(self._stream(user_text))
        try:
            await self._current
        except asyncio.CancelledError:
            await self.tts.stop()
            raise

    async def _stream(self, user_text: str) -> None:
        try:
            async for token in self.llm.stream(user_text):
                await self.tts.feed(token.text)
            await self.tts.flush()
        except asyncio.CancelledError:
            await self.tts.stop()
            raise

    async def interrupt(self) -> None:
        if self._current is not None and not self._current.done():
            self._current.cancel()
```

### Step 3: add a per-response timeout

The interviewer says: "What if the LLM hangs? We can't keep a patient on hold forever."

```python
async def _stream(self, user_text: str) -> None:
    try:
        async with asyncio.timeout(10.0):
            async for token in self.llm.stream(user_text):
                await self.tts.feed(token.text)
            await self.tts.flush()
    except TimeoutError:
        await self.tts.feed("Sorry, I'm having trouble — let me try again.")
        await self.tts.flush()
    except asyncio.CancelledError:
        await self.tts.stop()
        raise
```

Things to verbalize at each step:
- Step 1 → "I'm assuming `llm.stream` is an async iterator and `tts.feed` accepts incremental text. Tell me if that's wrong."
- Step 2 → "Cancellation is the right primitive — calling `task.cancel()` raises `CancelledError` at the next `await` inside the task. I need to re-raise after cleanup so the caller sees it."
- Step 3 → "Every external call should have a timeout. 10 seconds is a placeholder; the real number depends on the SLO."

---

## Common asyncio mistakes (and how to avoid them in the interview)

### Forgetting to await

```python
result = some_async_func()       # WRONG — result is a coroutine, not the value
result = await some_async_func() # right
```

A bare unawaited coroutine doesn't run; you get a `RuntimeWarning` and silently broken code. If you write `gather(coro1, coro2)` and forget the `await`, same thing.

### Mixing sync and async naively

```python
async def handler():
    response = requests.get(url)   # WRONG — blocks the loop for the whole HTTP call
```

Either: use an async HTTP client (`httpx.AsyncClient`, `aiohttp`), or wrap with `asyncio.to_thread`:

```python
response = await asyncio.to_thread(requests.get, url)
```

### Spawning a task and dropping the reference

```python
asyncio.create_task(background_thing())   # task may be GC'd, work may not complete
```

Either store it (`self._bg = create_task(...)`), or use a `TaskGroup`. Python 3.11+ keeps a strong reference internally, but it's still bad form to lose track of work.

### Using `time.sleep` instead of `asyncio.sleep`

```python
async def poll():
    while True:
        check()
        time.sleep(1)         # WRONG — blocks the entire event loop
        await asyncio.sleep(1)  # right
```

### Catching `BaseException` blindly

```python
try:
    await thing()
except BaseException:    # WRONG — catches CancelledError, KeyboardInterrupt
    pass
```

`Exception` (not `BaseException`) is the right wide net — and even then, only at outer boundaries.

### Sharing a mutable structure between tasks without a lock

Tasks on a single event loop don't preempt each other arbitrarily — they only switch at `await` points. So `count += 1` is safe between awaits. But:

```python
async def increment():
    current = await fetch_count()
    await save_count(current + 1)   # race: another task may have saved between
```

Two tasks running this concurrently can both read 5, both write 6. Use `asyncio.Lock()`:

```python
async with self._lock:
    current = await fetch_count()
    await save_count(current + 1)
```

---

## When to choose threading / multiprocessing instead

| Workload | Tool | Why |
|----------|------|-----|
| Many concurrent I/O calls (HTTP, DB) | `asyncio` | Single-thread; no GIL contention; backpressure built in. |
| One slow sync library call you can't replace | `asyncio.to_thread` | Lets the loop keep running. |
| CPU-heavy work (audio resample, ML inference) | `multiprocessing` or a separate service | Bypasses the GIL. Don't put CPU work in the loop. |
| Simple parallel I/O without `async/await` | `concurrent.futures.ThreadPoolExecutor` | Acceptable for scripts; voice agents need asyncio. |

For Phone Assistant code, the answer is overwhelmingly `asyncio` end-to-end, with `to_thread` for sync libraries that don't have async equivalents.

---

## Interview-ready checklist

When you're writing async code in front of someone, scan for:

- [ ] Every external call has a timeout (`asyncio.timeout` or `wait_for`).
- [ ] Every `Queue` has a `maxsize` (or you've justified why not).
- [ ] Every `create_task` either has its reference stored or is in a `TaskGroup`.
- [ ] Every `try` around `await` re-raises `CancelledError` if it catches it.
- [ ] No `time.sleep`, `requests.get`, or other sync-blocking call in a coroutine.
- [ ] No mutable default arg, no shared mutable state without a lock.
- [ ] The function name and signature make it obvious it's async (`async def`, types use `Awaitable` or async iterators).

---

**Next up:** [`03-llm-orchestration-patterns.md`](03-llm-orchestration-patterns.md) — tool calling, structured outputs, retries, prompt assembly.
