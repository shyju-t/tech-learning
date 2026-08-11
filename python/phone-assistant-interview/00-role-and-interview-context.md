# 00 — Role and Interview Context

Before you write a line of code, get clear on **who you are talking to** and **what they are actually measuring**. The biggest mistake at senior-level coding interviews is solving the surface problem perfectly while missing the meta-signal.

---

## What MediBook does

MediBook is the dominant European healthtech platform for booking medical appointments. Patients search for a specialist, see availability, and book a slot. Doctors manage their calendar, prescriptions, and consultations through MediBook's tools. Most engineering happens in Paris, Berlin, and Nantes; the company is regulated under European medical and data-privacy law (GDPR, plus country-specific health data rules).

Two facts shape every conversation you'll have:

1. **The domain is calendars.** Even when the surface problem is "AI agent", the substrate is appointments, slots, doctors, working hours, time zones, recurring availability, and conflicts. Anything you build will eventually touch this model.
2. **It is a regulated healthcare platform.** PII, audit trails, retention, consent, and "what if this fails silently" are real engineering constraints, not abstractions. Mention them when they're relevant — *don't* perform them when they're not.

---

## What the Phone Assistant team likely owns

The Phone Assistant is the AI-powered voice product that handles inbound and outbound phone calls on behalf of medical practices. Common jobs to be done:

- Patient calls the practice, AI answers, AI books an appointment.
- Patient calls to cancel or reschedule, AI handles the slot swap.
- AI calls patients to confirm an upcoming appointment.
- AI triages: "Is this an emergency? Then transfer to a human."

The likely architecture (you can ask in the interview, but assume something like this):

```
[Phone network]
    │  (telephony provider — Twilio, LiveKit, or similar)
    ▼
[Audio in/out streams]
    │
    ▼
[Speech-to-Text]  →  partial transcripts (streaming)
    │
    ▼
[Dialog orchestrator] ── tool calls ──▶ [Booking backend]
    │                                    [EHR / patient lookup]
    ▼
[Text-to-Speech]   ◀── token stream ── [LLM]
    │
    ▼
[Audio out]
```

Real-time, async, latency-sensitive. Every component above can be slow, fail, or return garbage. Senior engineers on this team *design for that*, not against it.

**Likely Python stack:**

- An LLM SDK (Anthropic, OpenAI, or both) — function/tool calling is the core mechanism.
- An orchestration framework — possibly LangGraph, possibly homegrown. (LangGraph reference: [`langgraph/langgraph-master.md`](../../langgraph/langgraph-master.md).)
- `asyncio` end-to-end. Voice agents that aren't async-first don't ship.
- Pydantic for tool schemas and structured outputs.
- pytest for tests; some custom eval framework for non-deterministic output.
- Telephony SDK (Twilio Voice Python SDK, LiveKit Python agents, or similar).

You don't need to know any specific telephony SDK. You *do* need to be fluent with: `asyncio`, `Pydantic`, `pytest`, and dataclasses.

---

## What this interview is actually measuring

At a senior level, a 60–90 minute live coding session measures **five** things, in roughly this order of importance:

### 1. Domain modelling

Can you turn a vague verbal problem into a clean set of types and operations *before* you start typing logic? Senior engineers reach for `@dataclass`, name their entities precisely, and make invalid states unrepresentable. Junior engineers reach for nested dicts and tuples.

> **Signal:** When you hear "slot" or "appointment" or "call session", do you immediately ask "does this entity have an identity, or is it a value object?" That's the question that produces the right structure.

### 2. Extensibility under live extension

The interview will start with a small problem. They will then **extend it** — twice, maybe three times. Each extension is the real test:

- Did your first version assume things that are now wrong?
- Can you add the new requirement without rewriting?
- Did you *over-engineer* for extensions that didn't come?

The goal isn't to predict the extensions. The goal is to write the first version such that you have **clear seams** — small functions, named concepts, no premature coupling — so that *any* reasonable extension lands well.

> **Heuristic:** Before writing the first version, sketch the data model and the function signatures out loud. Resist the urge to put logic in the entity class until you know what other operations exist.

### 3. Communication while coding

You will be talking the whole time. Silence past ~10 seconds is uncomfortable for the interviewer. The cadence to internalize:

1. **Name the choice before making it.** "I'm going to reach for a dataclass here because..." or "Two options — sweep line or sorted list. I'll start with sorted list because the input is small; I'll mention sweep line if we extend to large N."
2. **Ask before assuming.** "Are appointments allowed to overlap in your model? Different practices handle this differently."
3. **Verbalize what you're about to type.** Especially during long stretches. "I'm going to write the overlap check as a free function so I can test it in isolation."
4. **Pause for input at decision points.** "Is that the right structure for what you had in mind?" Senior interviewers will redirect you here if you're off — but only if you give them a chance.

### 4. Willingness to write tests

Most candidates skip this. Doing it naturally — without being asked — separates you. You don't need full coverage. You need:

- One happy-path test.
- One edge case (empty input, boundary, off-by-one).
- A demonstration that you know `pytest.parametrize` exists.

When you write tests early, you'll catch your own bugs before the interviewer points them out. This is the cheapest way to look polished.

### 5. Tradeoff articulation at decision points

When you make a choice, *say what you didn't choose and why*. This is what differentiates "writes working code" from "designs systems".

> "I'm storing sessions in an in-memory dict. For a real deployment we'd want Redis with TTL — the dict gives us O(1) but loses everything on restart and doesn't share across processes. For this exercise the dict is the right call."

That sentence does more for your level signal than 30 lines of correct code.

---

## The "iterative extension" trap, defused

The classic trap: you build an elegant version 1, then the extension reveals that your "elegance" was actually *coupling* to assumptions that are now wrong. To avoid this:

- **Separate data from operations.** Put logic in functions/classes that take data as input, not in methods on the data class. (Use methods on the data class only when there's truly one obvious operation, like `Interval.overlaps(other)`.)
- **Don't put policy in primitives.** A `Slot` shouldn't know about "business hours". A separate `BusinessHours` collaborator should.
- **Default to total functions.** If your function only works when input is sorted, *sort inside the function* (or take it as a precondition you assert), don't push the requirement onto the caller. When the extension comes, the caller doesn't change.
- **Avoid premature optimization.** O(n²) for n<100 is correct code. Premature `IntervalTree` is a maintenance burden when the extension turns out to be "now add a doctor filter", not "now scale to 1M slots".
- **Keep the entry point one function long.** If your "main" function is 80 lines, extensions will scatter changes everywhere. If it's 8 lines that call other functions, extensions land in one place.

---

## Ground rules for behavior

A short checklist to recite to yourself before joining the call:

- [ ] **Repeat the problem back** in your own words before writing anything. Get a "yes" from the interviewer.
- [ ] **Ask 2–3 clarifying questions** even if you think you understand. (They are often the source of partial credit.)
- [ ] **Write the data types first.** Even just as comments or as a stub `@dataclass`. This anchors the conversation.
- [ ] **Keep functions small.** Senior interviewers grade on readability, not cleverness.
- [ ] **Show that you know about the boring concerns.** Logging, errors, timezones, empty inputs, concurrency safety — *mention* them when relevant; you don't have to handle every one.
- [ ] **When stuck, narrate the stuck.** "I'm trying to decide between X and Y; the tradeoff is..." beats silence every time.
- [ ] **Don't argue with the interviewer.** If they nudge you toward a path you didn't pick, follow it briefly and either agree or articulate the disagreement. Don't dig in.

---

## What to *avoid* doing

- **Don't grind leetcode for this interview.** The expected vibe is "design a small system" or "implement a small piece of a real system", not "find the longest substring". Some algorithmic content (interval merging, scheduling) does come up, but it's instrumental, not the point.
- **Don't pretend to know a library you don't.** If you don't remember the exact Twilio API, say "I'd reach for the Twilio SDK; the call would look something like `client.calls.create(...)` with the relevant kwargs — let me know if you want the exact signature." That's *more* credible than guessing.
- **Don't show off.** Metaclasses, `__init_subclass__`, descriptors, asyncio internals — none of these will land well unless they are clearly the right tool. Use them only when boringly correct.
- **Don't skip writing types.** Type hints are *expected* at senior Python level in 2026. Even just `def find_slots(bookings: list[Booking], duration: timedelta) -> list[Slot]:` does work for you.

---

## Your "elevator description" of this role

Write this down (literally) in your own words, and recite it at the start of the interview if asked "tell me about your understanding of the role":

> "Senior AI Engineer on the Phone Assistant team — building real-time AI voice agents that handle patient calls for booking, rescheduling, and triage. The work is async Python, LLM orchestration with tool calling into the booking backend, dialog state management for multi-turn conversations, and the usual healthcare constraints around PII and reliability. I want to design the systems and own them in production, not just prototype."

That sentence telegraphs that you understand the *whole* job, not just one slice.

---

**Next up:** [`01-pythonic-idioms-cheatsheet.md`](01-pythonic-idioms-cheatsheet.md) — the highest-yield file if you're coming from another language.
