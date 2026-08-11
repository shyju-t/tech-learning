# 06 — Testing AI Systems

The thing that separates "candidate who codes" from "candidate who ships" in a 60-min interview is **writing tests without being asked**. Most candidates don't. Doing it naturally — even one or two tests — is one of the highest-yield signals.

This file is the fast-track: just enough pytest to be fluent, plus the AI-specific patterns (mocking LLMs, eval-based testing, snapshot tests).

For pytest basics — fixtures, parametrize, `conftest.py` — see [`python/expert-syllabus.md`](../expert-syllabus.md) Section 4.1. This file is the next layer.

---

## pytest essentials in 60 seconds

```python
# test_interval.py
import pytest
from datetime import datetime, UTC

from scheduling import Interval

def test_overlaps_when_intersecting():
    a = Interval(datetime(2026, 5, 5, 9, tzinfo=UTC), datetime(2026, 5, 5, 10, tzinfo=UTC))
    b = Interval(datetime(2026, 5, 5, 9, 30, tzinfo=UTC), datetime(2026, 5, 5, 10, 30, tzinfo=UTC))
    assert a.overlaps(b)

def test_does_not_overlap_when_touching_boundaries():
    """Half-open intervals: [9, 10) and [10, 11) don't overlap."""
    a = Interval(datetime(2026, 5, 5, 9, tzinfo=UTC), datetime(2026, 5, 5, 10, tzinfo=UTC))
    b = Interval(datetime(2026, 5, 5, 10, tzinfo=UTC), datetime(2026, 5, 5, 11, tzinfo=UTC))
    assert not a.overlaps(b)

def test_constructor_rejects_zero_length():
    t = datetime(2026, 5, 5, 9, tzinfo=UTC)
    with pytest.raises(ValueError, match="Empty or negative"):
        Interval(t, t)
```

The four moves to use fluently:

1. **`assert <expression>`** — straight assertions; pytest rewrites them to give you a useful failure message.
2. **`with pytest.raises(ExceptionType, match="regex"):`** — for testing error paths.
3. **`@pytest.mark.parametrize`** — one test, multiple inputs.
4. **Fixtures** — for shared setup.

### Parametrize

```python
@pytest.mark.parametrize(
    "a_start, a_end, b_start, b_end, expected",
    [
        (9, 10, 9, 10, True),     # identical
        (9, 10, 10, 11, False),   # touching
        (9, 11, 10, 12, True),    # partial
        (9, 12, 10, 11, True),    # contains
    ],
)
def test_overlap_cases(a_start, a_end, b_start, b_end, expected):
    base = datetime(2026, 5, 5, tzinfo=UTC)
    a = Interval(base.replace(hour=a_start), base.replace(hour=a_end))
    b = Interval(base.replace(hour=b_start), base.replace(hour=b_end))
    assert a.overlaps(b) == expected
```

This is the highest-density test pattern in Python. Use it whenever you have "the same logic, different inputs" — interval cases, parsing cases, boundary cases.

Add `ids=` for nicer test names if you have time:
```python
@pytest.mark.parametrize(..., ids=["identical", "touching", "partial", "contains"])
```

### Fixtures

```python
@pytest.fixture
def calendar(empty_doctor):
    cal = Calendar(empty_doctor)
    cal.add_template(WEEKDAY_TEMPLATE)
    return cal

def test_finds_slot_in_morning(calendar):
    slots = calendar.find_slots(MONDAY_8AM, timedelta(minutes=30))
    assert slots[0].start == MONDAY_9AM
```

Fixtures with `yield`:

```python
@pytest.fixture
async def session_store():
    store = SessionStore()
    await store.connect()
    yield store
    await store.disconnect()
```

The test gets the value before `yield`; teardown runs after. This is the right pattern for resource setup/teardown.

### Async tests

Add `pytest-asyncio` (or `anyio`) and mark:

```python
@pytest.mark.asyncio
async def test_dialog_completes():
    dialog = AppointmentBookingDialog(...)
    result = await dialog.run()
    assert dialog.state == DialogState.COMPLETED
```

Or set `asyncio_mode = "auto"` in `pyproject.toml` and skip the marker.

### `tmp_path` and `monkeypatch`

```python
def test_writes_transcript(tmp_path):
    path = tmp_path / "transcript.json"
    save_transcript(path, [...])
    assert path.exists()
    assert json.loads(path.read_text()) == [...]

def test_uses_env_var(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "claude-haiku-4-5")
    assert get_model() == "claude-haiku-4-5"
```

`tmp_path` for filesystem; `monkeypatch` for env vars and "patch this attribute on this module."

---

## Mocking the LLM

The core problem: your code calls `await llm.complete(...)`, which costs money, takes seconds, and returns non-deterministic output. You need to replace it.

### Approach 1: Inject the LLM client

The cleanest design — and the one to reach for if you're building from scratch — is dependency injection:

```python
class DialogRunner:
    def __init__(self, llm: LLMClient, ...):
        self.llm = llm
```

Test:

```python
class FakeLLM:
    def __init__(self, responses: list[str]):
        self.responses = list(responses)
        self.calls: list[list[Message]] = []

    async def complete(self, messages, tools=None):
        self.calls.append(messages)
        return MockResponse(text=self.responses.pop(0), stop_reason="end_turn")

@pytest.mark.asyncio
async def test_runner_returns_first_response():
    llm = FakeLLM(["Hello, how can I help?"])
    runner = DialogRunner(llm=llm, ...)
    result = await runner.run([], "hi")
    assert result == "Hello, how can I help?"
    assert len(llm.calls) == 1
```

A `Fake` is more useful than a `Mock` because you can inspect `.calls` and assert on input shape, not just output.

### Approach 2: `monkeypatch` the SDK

When you can't easily inject (legacy code, third-party library):

```python
def test_with_monkeypatched_llm(monkeypatch):
    async def fake_complete(messages, **kwargs):
        return MockResponse(text="canned", stop_reason="end_turn")
    monkeypatch.setattr("dialog.llm_client.complete", fake_complete)
    ...
```

### Approach 3: Record/replay HTTP at the boundary

For integration tests, libraries like `respx` (httpx) or `vcrpy` (requests) can record real LLM calls once and replay them on subsequent runs:

```python
import respx
import httpx

@respx.mock
async def test_real_call_shape():
    respx.post("https://api.anthropic.com/v1/messages").mock(
        return_value=httpx.Response(200, json={"content": [{"type": "text", "text": "hi"}], ...})
    )
    runner = DialogRunner(llm=AnthropicClient())
    result = await runner.run([], "hi")
    assert "hi" in result
```

Use this when you want to test that your code *correctly speaks the SDK's wire protocol*, not just that it handles return values. It's slower than fakes; reserve it for a small set of integration tests.

---

## Mocking time

Phone-agent code is full of "if more than 5 seconds elapse, do X." Hardcoding `time.time()` calls makes tests flaky and slow. Two patterns:

### Inject a clock

```python
class CallSession:
    def __init__(self, clock: Callable[[], datetime] = lambda: datetime.now(UTC)):
        self.clock = clock
        self.started_at = clock()

    def elapsed(self) -> timedelta:
        return self.clock() - self.started_at
```

Test:
```python
def test_elapsed():
    fake_now = datetime(2026, 5, 5, 9, tzinfo=UTC)
    times = [fake_now, fake_now + timedelta(seconds=30)]
    clock = lambda: times.pop(0)
    session = CallSession(clock=clock)
    assert session.elapsed() == timedelta(seconds=30)
```

### `freezegun`

If you can't refactor to inject the clock:

```python
from freezegun import freeze_time

@freeze_time("2026-05-05 09:00:00")
def test_under_frozen_time():
    assert datetime.now() == datetime(2026, 5, 5, 9, 0, 0)

with freeze_time("2026-05-05 09:00:00") as frozen:
    ...
    frozen.tick(timedelta(seconds=30))
    ...
```

`freeze_time` is the common pattern. Mention it in the interview.

---

## Eval-based testing for non-deterministic output

LLM responses are not deterministic. You can't `assert response.text == "Hello"`. You can:

### Test invariants, not exact strings

What you actually care about is rarely the exact text. It's:

- "The agent called the right tool with the right arguments."
- "The response mentions the booking ID."
- "The state transitioned to `CONFIRMING`."
- "The response is in JSON shape that the next step can parse."

```python
@pytest.mark.asyncio
async def test_dialog_calls_book_appointment_tool():
    llm = FakeLLM(responses=[
        MockResponse(stop_reason="tool_use", tool_calls=[
            ToolCall(name="book_appointment", args={
                "doctor_id": "dr_martin",
                "start_time": "2026-05-15T09:00:00Z",
                "duration_minutes": 30,
                "reason": "annual checkup",
            }),
        ]),
        MockResponse(stop_reason="end_turn", text="Booked."),
    ])
    backend = FakeBackend()
    runner = DialogRunner(llm=llm, tools=registry_with(backend))

    await runner.run([], "Book me with Dr. Martin on May 15 at 9am for a checkup")

    assert backend.bookings == [Booking(
        doctor_id="dr_martin",
        start_time=datetime(2026, 5, 15, 9, tzinfo=UTC),
        ...
    )]
```

The fake LLM produces a deterministic tool call; the test asserts on the side effect. This is the bread-and-butter pattern.

### Testing real LLM behavior

When you do need to test that a real prompt works:

```python
EVAL_CASES = [
    {
        "input": "I want to book with Dr. Martin tomorrow at 3pm",
        "expected_intent": "book",
        "expected_doctor": "dr_martin",
    },
    {
        "input": "Cancel my appointment please",
        "expected_intent": "cancel",
    },
]

@pytest.mark.eval   # custom marker, run separately from unit tests
@pytest.mark.parametrize("case", EVAL_CASES, ids=lambda c: c["input"][:30])
async def test_intent_classification(case):
    result = await classify_intent(case["input"])
    assert result.intent == case["expected_intent"]
    if "expected_doctor" in case:
        assert case["expected_doctor"] in result.extracted_doctor_name
```

Mark these with a custom marker so CI runs them separately (they cost money and time). In `pyproject.toml`:

```toml
[tool.pytest.ini_options]
markers = ["eval: tests that call real LLMs"]
```

Run with `pytest -m eval` or skip with `pytest -m "not eval"`.

### Threshold tests for noisy metrics

Some tests are about quality, not correctness. You can't assert exact equality, but you can assert a threshold:

```python
@pytest.mark.eval
async def test_booking_success_rate():
    cases = load_eval_dataset("booking_cases.yaml")
    successes = 0
    for case in cases:
        result = await run_dialog(case.input)
        if result.success:
            successes += 1
    rate = successes / len(cases)
    assert rate >= 0.9, f"Success rate dropped to {rate:.2%}"
```

This is what eval frameworks like `langfuse`, `promptfoo`, and home-grown YAML runners do under the hood. Mentioning the pattern is enough — you don't have to build the framework in 60 minutes.

---

## Snapshot testing for prompts

When you change a prompt, you want to *see* what changed. Snapshot tests are the cheapest way to detect accidental prompt drift:

```python
def test_prompt_for_booking_intent(snapshot):
    prompt = build_intent_prompt("I want to book with Dr. Martin tomorrow")
    assert prompt == snapshot
```

Using `pytest-snapshot` or `syrupy`, the first run records the prompt; later runs compare to the stored snapshot. Any change shows up as a failed test, with the diff.

This is a high-leverage practice in production, low-priority in an interview. Mention it during a tradeoff discussion if prompts come up.

---

## Property-based testing with Hypothesis

For data structure code (especially the scheduling primitives), property tests catch bugs that hand-written tests miss:

```python
from hypothesis import given, strategies as st
from datetime import datetime, timedelta, UTC

@st.composite
def intervals(draw):
    start_offset = draw(st.integers(min_value=0, max_value=10000))
    duration = draw(st.integers(min_value=1, max_value=1000))
    base = datetime(2026, 1, 1, tzinfo=UTC)
    return Interval(
        base + timedelta(seconds=start_offset),
        base + timedelta(seconds=start_offset + duration),
    )

@given(a=intervals(), b=intervals())
def test_overlap_is_symmetric(a, b):
    assert a.overlaps(b) == b.overlaps(a)

@given(a=intervals())
def test_overlap_is_reflexive(a):
    assert a.overlaps(a)

@given(work=intervals(), bookings=st.lists(intervals(), max_size=20))
def test_free_slots_dont_overlap_bookings(work, bookings):
    booked_in_window = [b for b in bookings if b.overlaps(work)]
    free = free_intervals(work, [Booking(...) for b in booked_in_window])
    for f in free:
        for b in booked_in_window:
            assert not f.overlaps(b)
```

Properties to test for scheduling: symmetry, reflexivity, "free slots and bookings cover the whole window with no gaps", "bookings produced by `find_slots` never overlap existing bookings."

Hypothesis is overkill for a 60-min interview — but mentioning it during the "how would you test this thoroughly" discussion is a strong signal.

---

## Worked example: testing the `AppointmentBookingDialog`

```python
import pytest
from datetime import datetime, UTC, timedelta

@pytest.fixture
def fake_llm():
    return FakeLLM(responses=[])

@pytest.fixture
def fake_backend():
    return FakeBackend()

@pytest.fixture
def dialog(fake_llm, fake_backend):
    return AppointmentBookingDialog(
        llm=fake_llm,
        backend=fake_backend,
        tts=NullTTS(),
        stt=ScriptedSTT([]),
    )

@pytest.mark.asyncio
async def test_completes_happy_path(dialog, fake_llm, fake_backend):
    dialog.stt = ScriptedSTT([
        "I'd like to book with Dr. Martin",
        "Tomorrow at 9am",
        "Annual checkup",
        "yes",
    ])
    fake_llm.queue_extractions([
        {"doctor_id": "dr_martin"},
        {"requested_time": "2026-05-06T09:00:00Z"},
        {"reason": "annual checkup"},
    ])

    await dialog.run()

    assert dialog.state == DialogState.COMPLETED
    assert dialog.booking_id is not None
    assert len(fake_backend.bookings) == 1
    assert fake_backend.bookings[0].doctor_id == "dr_martin"

@pytest.mark.asyncio
async def test_re_prompts_on_no_confirmation(dialog, fake_llm):
    dialog.stt = ScriptedSTT([
        "I want Dr. Martin tomorrow at 9 for a checkup",
        "no",
    ])
    fake_llm.queue_extractions([
        {"doctor_id": "dr_martin", "requested_time": "...", "reason": "checkup"},
    ])

    # Run only until COLLECTING after the "no"
    ...

    assert dialog.state == DialogState.COLLECTING
    assert all(s.value is None for s in dialog.slots.slots.values())

@pytest.mark.asyncio
async def test_falls_back_to_collecting_on_slot_unavailable(dialog, fake_backend):
    fake_backend.set_next_book_to_fail(SlotUnavailable(...))
    ...
    assert dialog.state == DialogState.COLLECTING
    assert dialog.slots.slots["requested_time"].value is None
```

What this set demonstrates:

- Happy path tested — agent completes the booking.
- Negative path tested — user says "no", state resets.
- Error path tested — backend fails, dialog falls back gracefully.
- All without a real LLM, real backend, real audio. Tests run in milliseconds.

---

## What to test in an interview specifically

You won't have time for a full test suite. Pick:

1. **One happy path test.** Demonstrates the code works.
2. **One edge case test.** Empty input, boundary, off-by-one — pick whatever is most relevant.
3. **One error/exception test** (if there's an obvious error path).

That's three tests. ~3 minutes if you're fluent. The interviewer notices.

The rule of thumb: **if you have time at the end, write tests; if you finish early, write more tests.** Tests are infinite-yield in this interview format.

---

## Interview-ready checklist for tests

- [ ] At least one test for the happy path.
- [ ] At least one test for an edge case.
- [ ] If there's an exception path, at least one `pytest.raises` test.
- [ ] LLM and backend are mocked / faked, not real.
- [ ] Tests run in <1s; no real network.
- [ ] Async tests use `@pytest.mark.asyncio`.
- [ ] Fixtures used for shared setup; no copy-pasted setup blocks.
- [ ] You can articulate which tests would be added if you had more time (parametrize, property-based, eval).

---

**Next up:** [`07-practice-problems.md`](07-practice-problems.md) — 10 problems to drill.
