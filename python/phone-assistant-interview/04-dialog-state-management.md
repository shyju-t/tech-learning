# 04 — Dialog State Management

A phone call is not a chat. Chat lets the user re-read, scroll back, and edit. A call is one-shot, real-time, and bidirectional, with interruptions and silences carrying meaning. You need explicit state — not just message history.

This file covers: why dialog state is different from chat, how to model it as a finite state machine, how to do slot filling, and how to handle the messy edges (barge-in, repeats, abandonment).

---

## Why "just send the history to the LLM" doesn't work

For a low-stakes chatbot, sending the full message history every turn is fine. For a phone agent that has to *do something* — book an appointment, transfer a call, escalate — you need to know:

- Where are we in the conversation? (greeting / collecting info / confirming / done)
- What information do we already have? (doctor: yes, time: no, reason: yes)
- What information is still required to proceed?
- What was the last commitment we made? (e.g., "I'll book that for you" — did we?)
- Is the user still on the line?

None of those are easy to extract from message history every turn. They're cheap to track explicitly. **The LLM is the language interface; the state machine is the system of record.**

---

## A simple finite state machine

```python
from enum import Enum, auto
from dataclasses import dataclass, field
from datetime import datetime

class DialogState(Enum):
    GREETING = auto()
    COLLECTING_INFO = auto()
    CONFIRMING = auto()
    BOOKING = auto()
    COMPLETED = auto()
    FAILED = auto()


@dataclass
class BookingDialog:
    state: DialogState = DialogState.GREETING
    doctor_id: str | None = None
    requested_time: datetime | None = None
    reason: str | None = None
    last_error: str | None = None
    history: list[Message] = field(default_factory=list)

    def has_all_required_info(self) -> bool:
        return all([self.doctor_id, self.requested_time, self.reason])

    def transition(self, target: DialogState) -> None:
        if not self._can_transition(target):
            raise ValueError(f"Illegal transition: {self.state} → {target}")
        self.state = target

    def _can_transition(self, target: DialogState) -> bool:
        return target in _LEGAL_TRANSITIONS[self.state]


_LEGAL_TRANSITIONS = {
    DialogState.GREETING: {DialogState.COLLECTING_INFO, DialogState.FAILED},
    DialogState.COLLECTING_INFO: {DialogState.CONFIRMING, DialogState.FAILED},
    DialogState.CONFIRMING: {DialogState.BOOKING, DialogState.COLLECTING_INFO, DialogState.FAILED},
    DialogState.BOOKING: {DialogState.COMPLETED, DialogState.FAILED, DialogState.COLLECTING_INFO},
    DialogState.COMPLETED: set(),
    DialogState.FAILED: set(),
}
```

Things to talk about while writing this:

- **Transitions are explicit.** A `_LEGAL_TRANSITIONS` table makes illegal transitions impossible — you'd notice immediately if `COMPLETED → COLLECTING_INFO` was attempted. That's a real defense.
- **State and data are in one struct.** Some designers split "state" from "context"; for a small dialog, one dataclass is simpler.
- **No state is `IDLE`.** A call always has a real state; there's no in-between.

For larger state machines, the `transitions` library gives you a declarative setup. For interview code, hand-rolled is fine and shows you understand what's happening.

---

## Hierarchical states (when needed)

If `COLLECTING_INFO` itself has sub-states (collecting doctor, then time, then reason), you can:

1. Add sub-state enum on the dialog: `collecting_substate: CollectingSubstate | None`. Simple, fine for two levels.
2. Or split into a real two-level state machine. Almost always overkill in an interview.

Mention the option, default to the flat enum + sub-state field unless the interviewer asks for nesting.

---

## Slot filling

Slot filling is the workhorse of voice agents: the agent has a set of fields it needs, asks for whatever's missing, and stops asking when full. Pattern:

```python
from dataclasses import dataclass

@dataclass
class Slot:
    name: str
    description: str
    extractor: Callable[[str], object | None]   # parse user text → value
    value: object | None = None

class SlotFiller:
    def __init__(self, slots: list[Slot]):
        self.slots = {s.name: s for s in slots}

    def update_from_utterance(self, utterance: str) -> list[str]:
        """Try to fill any unfilled slot from the latest utterance.
        Returns the names of slots newly filled."""
        filled = []
        for slot in self.slots.values():
            if slot.value is None:
                if (value := slot.extractor(utterance)) is not None:
                    slot.value = value
                    filled.append(slot.name)
        return filled

    def missing(self) -> list[Slot]:
        return [s for s in self.slots.values() if s.value is None]

    def is_complete(self) -> bool:
        return not self.missing()

    def next_question(self) -> str | None:
        if self.is_complete():
            return None
        slot = self.missing()[0]
        return f"What is the {slot.description}?"
```

Two design choices to verbalize:

1. **The extractor is per-slot.** This separates "how do we ask" from "how do we parse the answer". You can swap a regex extractor for an LLM-based extractor without touching the filler.

2. **`update_from_utterance` doesn't care which slot the user just answered.** It tries them all. Real users say "I want Dr. Martin tomorrow at 3" and fill three slots in one breath; this handles that.

In practice, the extractor often *is* an LLM call (or a single LLM call extracts all slots from the utterance and returns a dict). The pattern still holds.

### LLM-driven slot filling

Instead of per-slot extractors, one LLM call returns all the slots it can extract:

```python
class ExtractedSlots(BaseModel):
    doctor_name: str | None = None
    requested_time: datetime | None = None
    reason: str | None = None

async def extract_slots(utterance: str, current: ExtractedSlots) -> ExtractedSlots:
    prompt = f"""Extract fields from this utterance, preserving any already-known values.
Already known: {current.model_dump_json()}
Utterance: {utterance}"""
    return await llm.complete_structured(prompt, response_model=ExtractedSlots)
```

For the interview: start with the extractor-per-slot pattern (it's testable and clear), mention that in production you'd likely use the LLM-based extractor for flexibility, and explain the tradeoff (testability vs. naturalness).

---

## Conversation memory

Three layers worth distinguishing:

### 1. The conversation transcript

Every utterance and agent response, stored append-only. Used for:
- Audit trail (compliance / debugging).
- Building the next LLM message list.
- Post-call analysis.

```python
@dataclass
class Turn:
    timestamp: datetime
    role: Literal["user", "agent", "tool"]
    content: str
    metadata: dict = field(default_factory=dict)
```

### 2. The LLM-visible context

A *slice* of the transcript — recent turns, plus possibly summaries of older turns to fit in the context window. **This is not the same as the transcript.** The transcript is the truth; the LLM context is what we send.

```python
def build_llm_context(transcript: list[Turn], max_turns: int = 10) -> list[Message]:
    if len(transcript) <= max_turns:
        return [_to_message(t) for t in transcript]
    head, tail = transcript[:-max_turns], transcript[-max_turns:]
    summary = _summarize(head)   # async LLM call, cached
    return [
        {"role": "system", "content": f"Summary of earlier conversation:\n{summary}"},
        *(_to_message(t) for t in tail),
    ]
```

### 3. The structured state

The dialog FSM + filled slots + any side-effects-tracked state. **Never** stored as text. This is the source of truth for "what have we done?"

```python
@dataclass
class CallSession:
    call_id: str
    started_at: datetime
    transcript: list[Turn] = field(default_factory=list)
    dialog: BookingDialog = field(default_factory=BookingDialog)
    booking_id: str | None = None      # set after a successful book_appointment call
    metadata: dict = field(default_factory=dict)
```

When the interviewer says "what if the user wants to know what time was booked", the answer is `session.booking.requested_time`, not "search the transcript for the word 'time'".

---

## Turn management and barge-in

A call doesn't have clean "your turn / my turn" boundaries. Patients interrupt; agents pause; both go silent.

### Detecting whose turn it is

```python
class TurnTracker:
    def __init__(self):
        self.user_speaking = False
        self.agent_speaking = False
        self.last_user_audio_at: datetime | None = None

    def on_user_audio(self, has_voice: bool):
        if has_voice:
            self.user_speaking = True
            self.last_user_audio_at = datetime.now(UTC)
        else:
            # Hold "speaking" briefly to avoid flapping on word gaps
            if self.last_user_audio_at and (
                datetime.now(UTC) - self.last_user_audio_at
            ) > timedelta(milliseconds=400):
                self.user_speaking = False

    def on_agent_speaking(self, speaking: bool):
        self.agent_speaking = speaking

    def is_barge_in(self) -> bool:
        return self.user_speaking and self.agent_speaking
```

### Handling barge-in

When the user starts talking while the agent is speaking, the agent should:

1. Stop TTS immediately.
2. Cancel any in-flight LLM call (it was responding to the previous utterance — now stale).
3. Listen for the new utterance.

```python
async def on_barge_in(self):
    await self.tts.stop()
    if self._llm_task and not self._llm_task.done():
        self._llm_task.cancel()
        try:
            await self._llm_task
        except asyncio.CancelledError:
            pass
```

This is a great place to use the cancellation patterns from `02-async-and-streaming-patterns.md`.

### Silence

Silence carries meaning, but you need a timeout to know which:
- < 1.5s: natural pause, do nothing.
- 1.5–5s: prompt a follow-up ("Are you still there?")
- 5–15s: ping again, more concerned.
- > 15s: end the call.

These thresholds are policy, not engineering — but the *engineering* is a per-state silence handler that can be tuned.

---

## Worked example: `AppointmentBookingDialog`

A full example tying it together:

```python
import asyncio
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum, auto

class DialogState(Enum):
    GREETING = auto()
    COLLECTING = auto()
    CONFIRMING = auto()
    BOOKING = auto()
    COMPLETED = auto()
    FAILED = auto()

class AppointmentBookingDialog:
    def __init__(self, llm, booking_backend, tts):
        self.llm = llm
        self.backend = booking_backend
        self.tts = tts
        self.state = DialogState.GREETING
        self.slots = SlotFiller([
            Slot("doctor_id", "doctor's name or specialty", extract_doctor),
            Slot("requested_time", "preferred date and time", extract_time),
            Slot("reason", "reason for the visit", extract_reason),
        ])
        self.transcript: list[Turn] = []
        self.booking_id: str | None = None

    async def run(self) -> None:
        await self._say("Hello, this is MediBook's assistant. How can I help?")
        self.state = DialogState.COLLECTING
        while self.state not in (DialogState.COMPLETED, DialogState.FAILED):
            utterance = await self._listen()
            await self._handle_utterance(utterance)

    async def _handle_utterance(self, utterance: str) -> None:
        self.transcript.append(Turn(datetime.now(UTC), "user", utterance))
        match self.state:
            case DialogState.COLLECTING:
                self.slots.update_from_utterance(utterance)
                if self.slots.is_complete():
                    await self._confirm()
                else:
                    await self._say(self.slots.next_question())
            case DialogState.CONFIRMING:
                if _is_yes(utterance):
                    await self._book()
                elif _is_no(utterance):
                    await self._reset_for_retry()
                else:
                    await self._say("Sorry — was that a yes or a no?")
            case _:
                await self._say("I'm not sure how to handle that.")

    async def _confirm(self) -> None:
        self.state = DialogState.CONFIRMING
        summary = (
            f"To confirm: appointment with {self.slots.slots['doctor_id'].value} "
            f"at {self.slots.slots['requested_time'].value:%A %B %d, %I:%M %p}, "
            f"for {self.slots.slots['reason'].value}. Is that right?"
        )
        await self._say(summary)

    async def _book(self) -> None:
        self.state = DialogState.BOOKING
        try:
            self.booking_id = await self.backend.book(
                doctor_id=self.slots.slots["doctor_id"].value,
                start_time=self.slots.slots["requested_time"].value,
                reason=self.slots.slots["reason"].value,
            )
            await self._say(f"Booked. Your reference is {self.booking_id}.")
            self.state = DialogState.COMPLETED
        except SlotUnavailable:
            await self._say("That slot was just taken. Let me find another time.")
            self.slots.slots["requested_time"].value = None
            self.state = DialogState.COLLECTING
        except BookingError as e:
            await self._say("I'm having trouble booking. Let me transfer you to a human.")
            self.state = DialogState.FAILED

    async def _reset_for_retry(self) -> None:
        await self._say("Okay, let's start over with the details.")
        for slot in self.slots.slots.values():
            slot.value = None
        self.state = DialogState.COLLECTING
        await self._say(self.slots.next_question())

    async def _say(self, text: str) -> None:
        self.transcript.append(Turn(datetime.now(UTC), "agent", text))
        await self.tts.speak(text)

    async def _listen(self) -> str:
        return await self.stt.next_utterance()
```

Things to point out while building:

- **The state machine is explicit.** You can read the file and know exactly which state can transition to which.
- **Each `_handle_utterance` branch is a clear contract.** When extending, you know exactly where the new state's logic goes.
- **`SlotUnavailable` falls back to `COLLECTING`.** State machines need to handle backwards transitions for recoverable errors.
- **The transcript is append-only and separate from state.** Two different systems of record.

### How to extend it

The interviewer will likely say "now add X". Common extensions and where they land:

- **"Add rescheduling support"** → new state `RESCHEDULING`, new transitions, new handler branch. Slot filler may need an existing-booking lookup slot.
- **"Add user-changes-mind mid-flow"** → catch a "wait, actually..." utterance in `_handle_utterance` regardless of state, and re-route. Add a `RESET` event vs. fully re-implementing.
- **"Add resume after disconnect"** → Persist `state`, `slots`, `transcript` to a session store (Redis). On reconnect, look up by phone number. New entry point: `resume(session)`.
- **"Add interruption (barge-in)"** → wrap `_say` in a cancellable task; on user-talking event, cancel that task and `tts.stop()`.

When asked, sketch the change in 30 seconds before typing. The fact that your structure makes the change *small* is the win.

---

## Persisting and resuming

A real call can drop. The patient calls back. You need to pick up where you left off.

```python
@dataclass
class SerializedSession:
    state: str          # enum name as string
    slots: dict[str, Any]
    transcript: list[dict]
    booking_id: str | None

class SessionStore:
    """Persistence for in-progress calls. In production: Redis with TTL."""

    async def save(self, call_id: str, session: AppointmentBookingDialog) -> None:
        ...

    async def load(self, call_id: str) -> SerializedSession | None:
        ...
```

For the interview, an in-memory dict is fine for the v1; mention Redis with TTL for the production form. (See practice problem #8 in [`07-practice-problems.md`](07-practice-problems.md) for a worked design.)

---

## Common dialog-state mistakes

### Letting the LLM remember everything

If you put 50 turns of history into the LLM call, it will start hallucinating "facts" from earlier in the conversation. State should be *yours*, not the LLM's. The LLM gets only the recent turns + a structured summary of state.

### Not having a `FAILED` state

Every dialog needs a "we cannot complete this — escalate" exit. Without it, your loop can spin forever, asking the user the same question.

### Coupling state to UI

If your `_say(text)` is hard-coded to TTS, you can't unit-test the dialog. Make it a method or inject a `Speaker` interface so tests can use a stub.

### Forgetting the user can always say "cancel" / "human"

Two utterances should be honored regardless of state: "I want to talk to a person" → escalate; "cancel" → end the dialog cleanly. Build them as guard clauses at the top of `_handle_utterance`.

```python
async def _handle_utterance(self, utterance: str) -> None:
    if _wants_human(utterance):
        return await self._escalate()
    if _wants_cancel(utterance):
        return await self._end()
    # ... regular state machine ...
```

---

## Interview-ready checklist for dialog code

- [ ] State is a real `Enum`, not a string.
- [ ] Transitions are guarded (or at least all paths are exhaustively handled in `match`).
- [ ] There's a `FAILED` / escape state and a way to reach it.
- [ ] User can interrupt the dialog (cancel / human handoff).
- [ ] Conversation transcript is separate from FSM state.
- [ ] Slot filling tracks "what's still missing" explicitly.
- [ ] LLM context is a *projection* of the transcript, not the whole thing.
- [ ] The dialog can be unit-tested without a real LLM, TTS, or backend.

---

**Next up:** [`05-scheduling-domain-primitives.md`](05-scheduling-domain-primitives.md) — MediBook's home turf.
