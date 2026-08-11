# 05 — Incremental Feature Building

You have ~40 minutes for the coding phase. The brief from MediBook is explicit: *"Time management matters. We look for the ability to prioritize requirements and deliver working code within constraints. We value a thoughtful, incremental approach over speed alone."* And: *"Completion isn't expected."*

The candidate who lands one feature cleanly with tests and discusses the second beats the candidate who half-builds three. This file is the playbook for that.

---

## The cadence

A 40-minute coding phase, sliced into four blocks:

| Block | Time | What happens |
|------|------|--------------|
| Plan | 0–4 min | Read the requirements, ask questions, sketch the approach out loud |
| Build v1 | 4–18 min | Smallest version that delivers the feature end-to-end |
| Test v1 | 18–24 min | Add 1–2 tests; run them; fix anything broken |
| Extend | 24–35 min | Add the next-most-important thing; or harden v1 if better |
| Wrap | 35–40 min | Stop coding; talk through what you'd do next |

These are guidelines. Real interviewers will throw extensions at you mid-way — that's fine, the rhythm is robust to it. The point is: have a sense of where you are in the budget at all times.

---

## The "smallest end-to-end version" rule

When you start building, your v1 should be the **smallest version that touches every layer**. If the feature is "add semantic FAQ matching", v1 is:

- Hard-coded list of 3 FAQs.
- Naive embedding (or even keyword for v1).
- Wired into the existing flow.
- One test that proves it works on a known query.

Then v2 adds: real embeddings, proper threshold, real FAQ source.

This is the opposite of: "first I'll build the perfect embedding pipeline, then the matcher, then wire it up at the end." That approach has you at minute 35 with three half-built pieces and nothing working.

**Senior signal:** verbalize this approach. *"My plan is to get an end-to-end version working first — even with placeholders — then layer in the real components."*

---

## Prioritization framework

When the interviewer presents extensions, you have to choose. The criteria:

1. **Impact**: which extension is most relevant to a real user / business value?
2. **Risk**: which one tests skills you're confident in vs. ones you'd struggle with?
3. **Time fit**: can you actually finish it well, or will you half-build it?
4. **Showcase value**: does this extension let you demonstrate a senior-level concern (testing, error handling, observability)?

Often #2 and #4 conflict. The senior move: **pick the one that best lets you demonstrate judgment, then say what you didn't pick and why.**

> *"You've given me three extensions. The most interesting product-wise is the multi-language support, but the cleanest fit for the time we have is the FAQ caching — I can land it well in 10 minutes with a test. If we have time, I'd come back to the language support second. Sound good?"*

That out-loud reasoning is *itself* part of the assessment.

---

## Patterns for shipping under time pressure

### Pattern: stub then implement

If a feature requires multiple new pieces, stub the easy ones and implement the interesting one first.

```python
# stub for now
def detect_language(text: str) -> str:
    return "en"   # TODO: real detection

# real implementation we want to focus on
def assemble_prompt_for_language(question: str, language: str) -> list[Message]:
    ...
```

Then if time permits, replace the stub. If not, you've still wired the right shape.

### Pattern: types first, then logic

Define the data shapes before the logic. Then the logic writes itself.

```python
class FAQMatch(BaseModel):
    question: str
    answer: str
    similarity: float

class FAQMatcher:
    def match(self, query: str) -> FAQMatch | None: ...
```

The shape is a contract. Now writing the body is filling in a known target.

### Pattern: write the test first

For non-trivial logic, write the test before the implementation. Often the test takes 90 seconds and the implementation reveals itself.

```python
def test_returns_none_when_no_faq_above_threshold():
    matcher = FAQMatcher([("How do I cancel?", "Click cancel in your account.")], embedder=fake_embedder)
    result = matcher.match("What's the weather?", threshold=0.8)
    assert result is None
```

Now you know exactly what the function signature is and what the contract is.

### Pattern: AI for boilerplate, you for design

Use AI to generate the boilerplate (Pydantic models, test fixtures, exception classes). Use yourself for the design (which fields, what the threshold should be, how it composes with the existing code).

### Pattern: extract small functions

Don't put everything in one big handler. Extract small, testable functions:

```python
async def handle_query(request: QueryRequest) -> QueryResponse:
    if (faq_match := faq_matcher.match(request.question)) is not None:
        return _faq_response(faq_match)
    if _is_urgent(request.question):
        return await _escalate(request)
    return await _llm_response(request)
```

Each `_helper` is independently testable. Each one is named. The handler reads top-to-bottom like prose.

### Pattern: don't refactor what's not blocking

The starter code may have issues. Resist the urge to refactor it as part of the feature build — that's what the critique phase was for. Build *on top of* the starter code; only refactor what's actively blocking your feature.

> *"I notice the existing function does too much — but for this feature I'll add my code alongside without touching it. If we have time at the end, I'd consolidate."*

---

## Time-management micro-rituals

Things to do without thinking:

- **Every 10 minutes, glance at the clock.** Are you on track? Adjust.
- **Before any prompt, say what you're trying to achieve.** Out loud, in one sentence. If you can't, the prompt won't be good either.
- **After every chunk of code, run it.** Don't accumulate untested AI output.
- **Every time you finish a piece, check in.** *"Okay that's working. Moving on to the test."*
- **At minute 30, check in with the interviewer.** *"How are we for time? Want me to keep extending or wrap up?"*

---

## What "working code" actually looks like

The brief: *"deliver working code within constraints."* "Working" means:

- It runs without errors when called with reasonable input.
- The happy path produces the expected output.
- At least one test passes.
- It's wired into the rest of the codebase (you can call it from `handle()` or wherever the entry point is).

It does NOT need to:
- Handle every edge case.
- Have full type annotations.
- Pass mypy or ruff.
- Have docstrings on everything.
- Be optimized.

If you can choose between "fully polished v1" and "working v1 + half-started v2", choose **working v1 + ability to articulate what v2 would be**. The articulation is part of the assessment.

---

## How to handle "now make it handle X"

The interviewer will extend. Common extensions and how to handle them:

### "Now add error handling"

Don't try to handle every error path. Pick the most likely:
- LLM call timeout → retry once, then fall back to a graceful message.
- Backend unavailable → return a 503 with a structured error.

```python
try:
    async with asyncio.timeout(8.0):
        return await llm.complete(prompt)
except (asyncio.TimeoutError, RateLimitError):
    return FALLBACK_RESPONSE
```

Mention the others (*"I'd also add per-tool-call error handling, and structured logging on every catch — but for now this covers the most common failure"*).

### "Now make it concurrent"

Two paths:
- If it's I/O-bound (multiple LLM calls): `asyncio.gather` the independent ones.
- If it's CPU-bound (rare in this domain): mention `multiprocessing` but probably defer.

```python
results = await asyncio.gather(
    classify_intent(question),
    fetch_user_history(user_id),
    fetch_doctor_options(),
)
```

### "Now make it scale to 10k QPS"

Don't try to design a distributed system in 5 minutes. The right answer is a 60-second sketch:

> *"Stateless workers, horizontal scaling. The bottleneck would be the LLM provider rate limit — would need rate-limit-aware retry and possibly multiple API keys. Cache aggressively in front of the LLM. Session state in Redis. I wouldn't try to build all that now, but those are the four things I'd think through."*

### "Now make it support multi-turn conversation"

Add a `session_id` to the request. Store conversation history per session. Build the LLM context from recent turns. Mention: in production, store sessions in Redis with TTL.

```python
@dataclass
class Session:
    id: str
    user_id: str
    history: list[Turn] = field(default_factory=list)

class SessionStore:
    def __init__(self):
        self._store: dict[str, Session] = {}
    def get_or_create(self, session_id: str, user_id: str) -> Session:
        if session_id not in self._store:
            self._store[session_id] = Session(session_id, user_id)
        return self._store[session_id]
```

In-memory dict for the exercise; Redis for production. Always say both.

### "Now add tests"

You should already have written one. Add 1–2 more covering edge cases the interviewer might prompt you toward.

---

## What to do when stuck

Stuck happens. Don't panic.

### If stuck on syntax / API

Ask AI. That's literally what it's for. *"What's the right way to add a request validator in FastAPI?"*

### If stuck on logic

Walk through an example out loud. *"Let me trace through with input X. The function gets called with X, then…"*

Often the bug is visible the moment you trace.

### If stuck on design

Talk to the interviewer. *"I'm trying to decide whether to put this logic in the matcher or the handler. The argument for the matcher is X, the argument for the handler is Y. Do you have a preference for the codebase style?"* They may give you the answer; even if not, the question is a senior signal.

### If totally stuck

Move on. *"I'm spending too long on this. Let me come back if I have time."* Then start the next feature.

The worst thing you can do is grind silently for 10 minutes on a stuck point.

---

## The "I have 5 minutes left" play

When the interviewer signals time's almost up, don't try to finish the half-built thing. Instead:

1. **Stop coding.**
2. **Run what you have one more time** to make sure nothing's broken.
3. **Walk through what you'd do next**, in 2 minutes:
   - "v1 of the second feature is partly done — I'd finish it by adding X and Y."
   - "If I had more time, I'd add: error handling around Z, a test for the multi-language case, observability."
   - "The thing I'd watch for in production is W — I'd want to monitor it from day 1."

This is the *senior wrap-up*. It tells the interviewer you understand the gap between "demo" and "production-ready" and have specific opinions about both.

---

## Anti-patterns under time pressure

| Anti-pattern | What you're really doing | Fix |
|--------------|--------------------------|-----|
| Refactoring before adding the new feature | Procrastinating on the harder problem | Build on top of what's there; refactor at the end if time |
| Writing zero tests | Hoping it works | Even one assertion is better than none |
| Spending 10 min on a 30-line feature | Over-engineering | Set a 5-min budget per chunk; if longer, simplify |
| Asking AI for the whole solution | Outsourcing your job | Plan first; prompt for chunks |
| Trying to make every line pretty | Avoiding the next feature | Ship rough working code, polish if time |
| Long silences | Communication breakdown | Talk while you think; even "I'm stuck on X right now" is data |
| Saying "let me just clean this up" repeatedly | Stalling on next decision | Decide the next move out loud |
| Apologizing for not finishing | Lowering your own signal | "Given the time, I'd prioritize X next" — confident, forward-looking |

---

## A sample 40-minute trajectory

Concrete example. Suppose the interviewer says: *"Here's the starter code. Your job is to add: (1) FAQ matching using embeddings, (2) urgent-symptom escalation, and (3) multi-language support. Take it from there."*

| Time | Activity |
|------|----------|
| 0–2 | Read the starter code. Confirm understanding. |
| 2–4 | Plan out loud: *"I'll start with FAQ matching since it's the most concrete. Then escalation. Multi-language is biggest scope so I'd defer if running short."* Confirm with interviewer. |
| 4–8 | Sketch FAQ matcher class signature; AI-generate Pydantic models and the matcher skeleton. |
| 8–14 | Wire the matcher into the existing handler. Get end-to-end working with hardcoded FAQs. |
| 14–18 | Write 2 tests: positive match, negative no-match. Run them. |
| 18–25 | Add escalation: keyword check (cheap), function for notifying, route to escalation response. Test. |
| 25–32 | Multi-language: add `language` field to request; pass to system prompt template; quick test. Don't build full LLM-based language detection — note as follow-up. |
| 32–35 | Run everything end-to-end one more time. Fix anything broken. |
| 35–40 | Wrap: walk through what's done, what'd come next (LLM-based language detection, FAQ caching, embedding model load at startup vs lazy, observability), what to watch for in production (PII in escalation messages, latency on the embedding call, cold-start). |

That's a senior 40 minutes. Three features touched, two well-tested, third functional, and the wrap shows judgment.

---

## Mental model: ship like you'd ship a real PR

The trick that helps most: imagine you're shipping a PR. The interviewer is the reviewer. What would the reviewer want to see?

- A clear description of what changed and why.
- Tests for the new behavior.
- No collateral damage to existing code.
- Reasonable error handling.
- Code that other people can read.

Not:
- Complete coverage.
- Perfect performance.
- Every edge case handled.
- Refactor of unrelated code.

Build like that. Talk like that.

---

**Next up:** [`06-mock-interview-walkthrough-v2.md`](06-mock-interview-walkthrough-v2.md) — full simulated 75-min session in this format.
