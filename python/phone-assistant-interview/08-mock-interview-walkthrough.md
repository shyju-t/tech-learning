# 08 — Mock Interview Walkthrough

A 75-minute simulated session, written as a transcript. The base problem is "implement an appointment booking dialog" (Practice Problem 3). The interviewer extends it twice, exercising async (file 02), tool calling (file 03), and scheduling (file 05).

Read it once cold to feel the rhythm. Then run it yourself in a real coderpad with a 75-minute timer. Note where your instincts diverged.

The interviewer's words are in **bold**. Your words are in *italics*. Code is fenced. Annotations of "what's happening behind the scenes" are in [brackets].

---

## t=0 — Setup

**Hi! Thanks for joining. I'm an engineer on the Phone Assistant team. The plan today is to build a small piece of a voice-agent system together. We'll start small and add to it. Sound good?**

*Sounds good. Quick question — when you say "voice agent", do you mean the full pipeline (audio in, audio out) or are we focused on the dialog logic? I'm assuming the latter, but I want to confirm.*

**Yes, dialog logic. Audio is upstream. We just deal with text utterances coming in and text responses going out.**

*Got it. And language — Python, I assume?*

**Python, 3.11+, you can use any libraries that are stdlib or extremely common.**

*Perfect.*

[*Note*: the first 60 seconds are about establishing what's in scope and what's not. You don't have to ask many questions, but asking one or two signals that you don't dive in blindly.]

---

## t=2 — Problem statement

**Okay, so the scenario: a patient calls MediBook, our agent answers, and the agent's job is to book an appointment for them. Pretty narrow scope: book an appointment with a known doctor. Take it from there — design the dialog logic.**

*Okay, let me make sure I understand. The patient is on a phone call. We have a function or method that gets called every time the patient says something — that's the input. We produce text responses — that's the output. The goal is to get enough information to make a booking, then make the booking. Does that match?*

**Yes.**

*Two more questions before I start. First: what info do we need to make a booking — doctor, time, what else?*

**Doctor, time, and a reason for the visit.**

*Second: do we have any backend system to actually make the booking, or do we stub it?*

**Stub it. Assume there's a `booking_backend.book(doctor_id, start_time, reason)` async function that returns a booking ID or raises `SlotUnavailable`.**

*Great. Mind if I sketch out the data model first before writing logic? I find it grounds the conversation.*

**Please do.**

[*Note*: the questions establish the scope precisely. The "mind if I sketch the data model" question is unnecessary — they expect you to do that — but asking signals "I'm working with you, not at you."]

---

## t=5 — Data model sketch

```python
from datetime import datetime
from dataclasses import dataclass, field
from enum import Enum, auto

class DialogState(Enum):
    GREETING = auto()
    COLLECTING = auto()
    CONFIRMING = auto()
    BOOKING = auto()
    COMPLETED = auto()
    FAILED = auto()

@dataclass
class BookingDialog:
    state: DialogState = DialogState.GREETING
    doctor_id: str | None = None
    start_time: datetime | None = None
    reason: str | None = None
    booking_id: str | None = None
```

*Okay so a few choices I'm making here. State is an enum — I want it explicit, not a string, so that downstream code can do exhaustive `match` on it. The fields are optional initially because we collect them across multiple turns. And I'm separating the dialog state machine from the actual booking by keeping `booking_id` here as the result.*

*One thing I'm not doing — I'm not putting the slot extraction inside the dataclass. I'm going to put it in a collaborator. That way, if we want to swap the extractor (regex vs LLM), the dialog stays the same.*

*Sound right?*

**Yes, looks good. Carry on.**

[*Note*: 90 seconds, three sentences, named the design choice and the alternative not chosen. Senior signal.]

---

## t=8 — First version of the handler

```python
class BookingDialog:
    state: DialogState = DialogState.GREETING
    doctor_id: str | None = None
    start_time: datetime | None = None
    reason: str | None = None
    booking_id: str | None = None

    def __init__(self, llm, backend):
        self.llm = llm
        self.backend = backend
        self.state = DialogState.GREETING

    async def respond(self, utterance: str) -> str:
        if self.state == DialogState.GREETING:
            self.state = DialogState.COLLECTING
            return "Hi, this is MediBook. What kind of appointment would you like to book?"

        if self.state == DialogState.COLLECTING:
            await self._extract(utterance)
            if self._has_all_info():
                self.state = DialogState.CONFIRMING
                return self._summarize_for_confirmation()
            return self._next_question()

        if self.state == DialogState.CONFIRMING:
            if _is_yes(utterance):
                return await self._book()
            elif _is_no(utterance):
                self._reset_collection()
                self.state = DialogState.COLLECTING
                return "Okay, let's start over. " + self._next_question()
            return "Sorry — was that a yes or a no?"

        if self.state == DialogState.COMPLETED:
            return "We're all set. Have a great day!"

        return "Something went wrong. Let me transfer you to a human."
```

*A few things to flag while I write the helpers. First, `_extract` is going to call the LLM — I'll pass in the utterance and the current slot state, and it returns a Pydantic model with whatever it could extract. I'll write the structured-output call shortly. Second, `_book` calls the backend; I need to handle `SlotUnavailable` — falling back to collecting again.*

[Now the helpers]:

```python
from pydantic import BaseModel

class ExtractedSlots(BaseModel):
    doctor_id: str | None = None
    start_time: datetime | None = None
    reason: str | None = None

    async def _extract(self, utterance: str) -> None:
        prompt = (
            "Extract the doctor, start time, and reason from this utterance. "
            f"Already known: doctor={self.doctor_id}, time={self.start_time}, reason={self.reason}. "
            f"Utterance: {utterance}"
        )
        new = await self.llm.complete_structured(prompt, response_model=ExtractedSlots)
        self.doctor_id = new.doctor_id or self.doctor_id
        self.start_time = new.start_time or self.start_time
        self.reason = new.reason or self.reason

    def _has_all_info(self) -> bool:
        return all([self.doctor_id, self.start_time, self.reason])

    def _summarize_for_confirmation(self) -> str:
        return (
            f"To confirm: with {self.doctor_id} at "
            f"{self.start_time:%A %B %d at %I:%M %p}, for {self.reason}. Right?"
        )

    def _next_question(self) -> str:
        if self.doctor_id is None: return "Which doctor would you like to see?"
        if self.start_time is None: return "What date and time work for you?"
        return "What's the reason for your visit?"

    def _reset_collection(self) -> None:
        self.doctor_id = self.start_time = self.reason = None

    async def _book(self) -> str:
        self.state = DialogState.BOOKING
        try:
            self.booking_id = await self.backend.book(self.doctor_id, self.start_time, self.reason)
            self.state = DialogState.COMPLETED
            return f"Booked. Your reference is {self.booking_id}."
        except SlotUnavailable:
            self.start_time = None
            self.state = DialogState.COLLECTING
            return "That time was just taken. What other time works?"
        except Exception:
            self.state = DialogState.FAILED
            return "I'm having trouble booking. Let me transfer you to a human."
```

**[Interviewer reads the code for ~30 seconds.]**

[*Note*: be quiet here. Don't fill the silence. They're reading.]

**Looks reasonable. Two questions. First: in `_book`, you catch a generic `Exception`. Why?**

*Yeah, I went broad on purpose for the v1 — I want a backstop so any unexpected failure ends the call gracefully rather than crashing. In a real implementation I'd want to distinguish at least a few cases — `BookingError` for known business failures vs system failures — and probably emit a structured log on the catch-all so we can investigate. Should I refine it now or come back?*

**Come back if we have time. Second question: there's no `__init__` parameter for the conversation history. Should there be?**

*Good catch. The `_extract` LLM call only sees the latest utterance plus the current slot state, so for that specific call we don't need history. But for the dialog in general, we should be saving the history for audit and debugging. Let me add a transcript:*

```python
@dataclass
class Turn:
    timestamp: datetime
    speaker: str   # "user" | "agent"
    text: str

# In __init__:
    self.transcript: list[Turn] = []

# At top of respond:
    self.transcript.append(Turn(datetime.now(UTC), "user", utterance))
# Wrap the return:
    response = ...
    self.transcript.append(Turn(datetime.now(UTC), "agent", response))
    return response
```

*The transcript is separate from the LLM context. The LLM only sees what it needs to extract slots; the transcript is the system of record for everything that happened.*

**Good. Let's add a quick test. Just one or two cases.**

---

## t=22 — Testing

*Sure. Let me write a fake LLM and a fake backend so the test doesn't hit anything real:*

```python
class FakeLLM:
    def __init__(self):
        self.queue: list[ExtractedSlots] = []
    def queue_extraction(self, slots: ExtractedSlots):
        self.queue.append(slots)
    async def complete_structured(self, prompt, response_model):
        return self.queue.pop(0)

class FakeBackend:
    def __init__(self):
        self.bookings: list[tuple] = []
        self.next_id = 1
    async def book(self, doctor_id, start_time, reason):
        bid = f"BK{self.next_id}"
        self.next_id += 1
        self.bookings.append((bid, doctor_id, start_time, reason))
        return bid
```

```python
import pytest
from datetime import datetime, UTC

@pytest.mark.asyncio
async def test_full_booking_flow():
    llm = FakeLLM()
    backend = FakeBackend()
    dialog = BookingDialog(llm=llm, backend=backend)

    r1 = await dialog.respond("hi")
    assert "What kind of appointment" in r1

    llm.queue_extraction(ExtractedSlots(doctor_id="dr_martin"))
    r2 = await dialog.respond("with dr martin")
    assert "date and time" in r2

    llm.queue_extraction(ExtractedSlots(start_time=datetime(2026, 5, 15, 9, tzinfo=UTC)))
    r3 = await dialog.respond("may 15 at 9am")
    assert "reason" in r3

    llm.queue_extraction(ExtractedSlots(reason="checkup"))
    r4 = await dialog.respond("checkup")
    assert "confirm" in r4.lower()

    r5 = await dialog.respond("yes")
    assert "BK1" in r5
    assert dialog.state == DialogState.COMPLETED
    assert backend.bookings == [("BK1", "dr_martin", datetime(2026, 5, 15, 9, tzinfo=UTC), "checkup")]
```

*And one failure case:*

```python
@pytest.mark.asyncio
async def test_falls_back_to_collecting_on_slot_unavailable():
    llm = FakeLLM()
    backend = FakeBackend()
    dialog = BookingDialog(llm=llm, backend=backend)

    # Pre-fill all slots and confirm
    dialog.state = DialogState.CONFIRMING
    dialog.doctor_id = "dr_martin"
    dialog.start_time = datetime(2026, 5, 15, 9, tzinfo=UTC)
    dialog.reason = "checkup"

    # Make the backend fail
    async def failing_book(*args, **kwargs):
        raise SlotUnavailable
    backend.book = failing_book

    r = await dialog.respond("yes")
    assert "just taken" in r
    assert dialog.state == DialogState.COLLECTING
    assert dialog.start_time is None
```

*The second test is doing a bit of "set up the state directly" which isn't great — I'd refactor with a fixture if I had more time. For now, it covers the path.*

**Looks good. Let me extend it. Suppose now you want the agent to actually look up available slots before booking — currently it just trusts the user's requested time. Let's say the backend has a `find_slots(doctor_id, around_time)` method that returns a list of `Interval`s, and we should propose those to the user instead of blindly trying to book whatever they said.**

---

## t=37 — First extension: propose slots before booking

*Okay, let me think about where this lands. This changes the `_book` flow — instead of "have all info → confirm → book", we now have "have all info → look up slots → propose → user picks → confirm → book". So we're inserting two new states: `PROPOSING` and `WAITING_FOR_PICK`.*

*Actually, those might collapse — let me think... `PROPOSING` is just where we present the slots; the next utterance is where they pick. So it's one state: we're waiting for them to pick. Let me call it `PROPOSING_SLOTS`.*

*Also — what counts as "around_time"? Same time of day on the requested date? Whole day? Let me ask:*

*What does `find_slots` return — slots near the requested time, or all slots for that day?*

**Slots within ±2 hours of the requested time, up to 5 of them.**

*Okay. So the change:*

```python
class DialogState(Enum):
    GREETING = auto()
    COLLECTING = auto()
    PROPOSING_SLOTS = auto()       # NEW
    CONFIRMING = auto()
    BOOKING = auto()
    COMPLETED = auto()
    FAILED = auto()
```

```python
    proposed_slots: list[Interval] = field(default_factory=list)

    async def respond(self, utterance: str) -> str:
        ...
        if self.state == DialogState.COLLECTING:
            await self._extract(utterance)
            if self._has_all_info():
                return await self._propose_slots()
            return self._next_question()

        if self.state == DialogState.PROPOSING_SLOTS:
            chosen = self._parse_slot_choice(utterance, self.proposed_slots)
            if chosen is None:
                return "Sorry, I didn't catch which one. Could you say the number?"
            self.start_time = chosen.start
            self.state = DialogState.CONFIRMING
            return self._summarize_for_confirmation()
        ...

    async def _propose_slots(self) -> str:
        self.proposed_slots = await self.backend.find_slots(self.doctor_id, self.start_time)
        if not self.proposed_slots:
            self.start_time = None
            self.state = DialogState.COLLECTING
            return "There are no slots near that time. What other day works?"
        self.state = DialogState.PROPOSING_SLOTS
        options = "; ".join(
            f"{i+1}: {s.start:%H:%M}" for i, s in enumerate(self.proposed_slots)
        )
        return f"Here are some available times: {options}. Which would you like?"
```

*The slot-pick parser is a small helper:*

```python
def _parse_slot_choice(self, utterance: str, slots: list[Interval]) -> Interval | None:
    # Try a number
    text = utterance.lower().strip()
    for i, s in enumerate(slots):
        if str(i+1) in text or text in {"first", "second", "third"}[:i+1]:
            return s
    # Try matching the time
    for s in slots:
        if s.start.strftime("%H:%M") in text:
            return s
    return None
```

*That's a heuristic parser — for the interview it's enough. In production I'd use the LLM to extract the choice ("the second one", "9 am", "the morning one") and just send the proposed slots in the prompt.*

**Why didn't you reach for the LLM here?**

*Speed and cost. This is a per-utterance call on a live phone call — every additional LLM call adds latency. The keyword check covers maybe 80% of cases for free. The LLM extractor would be the fallback when the keyword check returns None.*

```python
async def _parse_slot_choice_with_fallback(self, utterance: str, slots: list[Interval]) -> Interval | None:
    if (cheap := self._parse_slot_choice(utterance, slots)) is not None:
        return cheap
    # Fall back to LLM extraction
    class Pick(BaseModel):
        index: int | None
    result = await self.llm.complete_structured(
        f"Which option did the user pick? Options: {slots}. Utterance: {utterance}",
        response_model=Pick,
    )
    return slots[result.index] if result.index is not None and result.index < len(slots) else None
```

*Cheap-then-expensive is a pattern I'd reach for any time the cheap version is reliable but not perfect.*

**Good. One more extension. The user can interrupt — they might say "actually wait, I want a different doctor" while we're at the proposing stage. Handle that.**

---

## t=58 — Second extension: handle mid-flow change

*Okay, so this is "intent detection on every utterance regardless of state." Let me add a guard at the top of `respond`:*

```python
    async def respond(self, utterance: str) -> str:
        self.transcript.append(Turn(datetime.now(UTC), "user", utterance))

        # Check if the user is changing their mind about something
        change = await self._detect_change_intent(utterance)
        if change is not None:
            response = self._handle_change(change)
            self.transcript.append(Turn(datetime.now(UTC), "agent", response))
            return response

        # Otherwise, dispatch to state-specific handler
        ...
```

*The change detection itself is an LLM call, but a structured one:*

```python
class ChangeIntent(BaseModel):
    field_to_change: Literal["doctor", "time", "reason"] | None = None

    async def _detect_change_intent(self, utterance: str) -> str | None:
        # Cheap keyword first
        text = utterance.lower()
        if "different doctor" in text or "another doctor" in text or "change doctor" in text:
            return "doctor"
        if "different time" in text or "another time" in text:
            return "time"
        # Could escalate to LLM here for "actually let me see Dr. Smith instead"
        return None

    def _handle_change(self, field: str) -> str:
        if field == "doctor":
            self.doctor_id = None
            self.proposed_slots = []
            self.state = DialogState.COLLECTING
            return "No problem — which doctor would you like instead?"
        if field == "time":
            self.start_time = None
            self.proposed_slots = []
            self.state = DialogState.COLLECTING
            return "Okay — what time would you prefer?"
        if field == "reason":
            self.reason = None
            self.state = DialogState.COLLECTING
            return "Sure, what's the reason for the visit?"
        return ""
```

*The structure I'm relying on here is: any change intent puts us back in COLLECTING with the relevant slot cleared. That works because `COLLECTING` already handles "I have some slots filled, ask for the missing one."*

**What if the user changes the doctor mid-CONFIRMING? Does the slot list need to be cleared too?**

*Yes — see my code above, I cleared `proposed_slots`. And clearing the doctor invalidates the `start_time` we'd previously settled on, since slots are doctor-specific. Should I clear `start_time` too when doctor changes?*

**You tell me.**

*Yes — they're coupled. A time chosen for Dr. Martin doesn't make sense for Dr. Smith. Let me fix:*

```python
    def _handle_change(self, field: str) -> str:
        if field == "doctor":
            self.doctor_id = None
            self.start_time = None       # invalidated by doctor change
            self.proposed_slots = []
            self.state = DialogState.COLLECTING
            return "No problem — which doctor would you like instead?"
        ...
```

*Actually, there's a deeper version of this question — what state coupling exists in general? Time depends on doctor; reason might be independent of both. If we had more fields, I'd model the dependency explicitly. For three fields it's manageable inline.*

**Good. We have a few minutes left. Anything you'd want to flag — things you'd improve, things to watch for in production?**

---

## t=68 — Tradeoff discussion

*Yeah, a few things:*

*1. **The change-intent detection is fragile.** Right now it's keyword-based. In production this would be an LLM call on every turn — but that adds latency to every utterance. The way I'd ship this is: keyword-fast-path for the obvious cases ("different doctor"), LLM-fallback for the ambiguous ones. We talked about the same pattern for slot picking.*

*2. **No interruption / barge-in handling.** Right now `respond` is sequential — utterance in, response out. If the agent is mid-response and the user starts talking, we need to cancel the in-flight LLM call. The pattern is: keep `respond` as `asyncio.create_task`'d work, hold the task as `self._current`, and on barge-in `cancel()` it. I'd add that next.*

*3. **No persistence / resume.** If the call drops, we lose everything. I'd serialize the dialog state to Redis on every state transition. The current dataclass is mostly serializable; I'd just need to make sure `Interval` objects round-trip cleanly.*

*4. **No audit logging or PII handling.** MediBook is healthcare — every transcript is PII. I'd want a sanitization pass before logging, retention rules, and access controls. Out of scope for this code, but I'd build it as a transcript sink, not bolted on.*

*5. **No timeouts on LLM or backend calls.** Every external call should have a timeout — even 8 seconds is too long when the patient is on the phone. I'd wrap each `await` with `asyncio.timeout`.*

*6. **No tests for the change-intent path.** I'd add at least one — "user says 'different doctor' mid-confirm, dialog returns to COLLECTING with doctor cleared".*

*7. **The state machine has no `_LEGAL_TRANSITIONS` table.** Right now I'm doing transitions inline. It works but it'd be nice to make illegal transitions impossible. Probably overkill for this size — but I'd add it once the state count grows.*

**Solid. Last thing — if this were going to production, what would worry you most?**

*The LLM extractor returning wrong values silently. If the user says "tomorrow at 9" and the LLM returns May 16 instead of May 15, we'd book the wrong slot. There's no validation that the booking matches what the user actually said. I'd want a confirmation step where we read back the *parsed* values explicitly — which we partly do at `CONFIRMING` — but I'd also want offline evals on the extractor to catch regressions before they ship.*

**Good. Thanks for walking through this. Any questions for me?**

[*Note*: have 2-3 questions ready. Some good ones for this role:]

- *What does "production" look like for the Phone Assistant team — how many calls a day, what's the latency budget?*
- *How do you handle the trade-off between giving the LLM autonomy (more flexible) and constraining it with explicit dialog flows (more predictable)?*
- *What does an on-call rotation look like — what are the most common bug categories?*

---

## Post-mortem: what went well and what to drill

**Things this transcript demonstrates well**:
- Clarifying questions before coding, but not too many.
- Data model first.
- "Senior signals" sprinkled throughout: `match` exhaustively, the cheap-then-expensive pattern, naming what you didn't choose.
- Tests written without being asked.
- Tradeoff discussion at the end, unprompted.

**Where you might struggle in your real run**:
- The interviewer's "you tell me" question on field coupling. The right answer is "yes, they're coupled" — but it requires you to have *understood your data model*, not just typed it.
- The pivot at extension 2 from "static state machine" to "interrupt-able state machine" requires a concept (cross-cutting guards) that isn't obvious. If you didn't know to put a guard at the *top* of `respond`, the alternative is per-state intent checks that quickly become unwieldy.
- Time pressure in the middle. By t=37 you should still have ~30 minutes; if you're at t=55 you've over-spent on v1.

**Drill suggestions**:
- Re-do this with a 75-min timer. Same problem, no looking at the transcript.
- Try the variant: "now the agent should be able to *cancel* an existing appointment, not just book a new one." Where does the new state machine live? Can you reuse any of the booking dialog?
- Try a totally different base problem: "implement a transcript buffer that emits final utterances after silence detection." Same iterative-extension shape, different domain.

---

**Next up:** [`09-system-design-followups.md`](09-system-design-followups.md) — "how would you scale this" patterns.
