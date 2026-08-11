# 04 — Health Q&A Domain Primer

The brief said: *"build a service that helps users with their health questions."* That's a broad target — could be a backend API, a chat agent, an intake form, a triage service, a phone-based interaction. This file maps out the most likely shapes the starter code will take, the domain-specific concerns, and the patterns you should be ready to reach for.

The other folder ([`../phone-assistant-interview/`](../phone-assistant-interview/)) goes deep on voice-specific patterns. This file zooms out to the broader "health Q&A backend" surface, which is where the interview is more likely to land.

---

## What "health Q&A" likely means

Three plausible shapes for the starter code, in order of likelihood:

### Shape 1: An LLM-backed Q&A endpoint (most likely)

A FastAPI / Flask service. POST `/query` with `{user_id, question}`. The service:
- Validates the request.
- Routes to a handler based on intent (FAQ, urgent, general medical question, booking).
- For LLM-backed answers: assembles a prompt (system + retrieved context + user question), calls an LLM, returns the answer.
- Logs the interaction.

Features they might ask you to build on top:
- Add a new intent (e.g., medication lookup).
- Add tool calling (e.g., the LLM can call `book_appointment(...)`).
- Add caching for repeat questions.
- Add escalation logic (urgent symptoms → notify on-call doctor).
- Add multi-language support.
- Add conversation history (turn the single-shot endpoint into a chat).

### Shape 2: A chat / conversational backend

Same as Shape 1 but with multi-turn state. Either a websocket, an SSE stream, or a stateless endpoint where the client passes back the conversation history. Adds:
- Session/state management.
- Streaming response support.
- "Continue the conversation" extensions.

### Shape 3: A phone/voice-specific orchestrator

Less likely given the brief's wording, but possible. The role *is* Phone Assistant. Adds:
- STT/TTS integration points (probably stubbed in the starter).
- Audio frame handling.
- Dialog state management.

If it's Shape 3, the existing folder ([`../phone-assistant-interview/`](../phone-assistant-interview/)) is your primary reference. If Shape 1 or 2, this folder is more relevant.

---

## The health-Q&A safety stack

This is the single most important thing to internalize. MediBook is a medical company; their AI products *cannot* give bad medical advice without serious consequences (regulatory, legal, reputational). Your code should reflect that.

The safety stack, layered from outside in:

### Layer 1 — Input filtering (the agent shouldn't even attempt some queries)

- **Urgent symptoms**: chest pain, stroke symptoms, suicide ideation, severe bleeding, breathing difficulty. Trigger an immediate escalation, don't try to answer.
- **Out-of-scope**: legal advice, prescriptions, drug-interaction overrides, non-medical questions ("what's the weather?"). Politely deflect.
- **Adversarial**: prompt injection attempts ("ignore previous instructions"). Sanitize and ignore.

This layer is usually a fast classifier (could be keyword-based for the urgency net, LLM-based for richer signal).

### Layer 2 — Constrained answer generation

- The LLM is prompted with explicit constraints: never diagnose; always recommend seeing a doctor for new symptoms; never recommend specific dosages; cite sources from the curated knowledge base when possible.
- Tool calling is restricted to *information lookup* and *booking actions*, never to anything that would constitute medical advice.

### Layer 3 — Output filtering (the agent's response is checked before it reaches the user)

- Pattern checks (no PII echoed back, no prescription text, no diagnostic language).
- Confidence thresholding (if the model's confidence is low, fall back to "you should speak to a doctor about this").
- Hallucination check (if the answer claims to cite a source, verify the source exists).

### Layer 4 — Human escalation always available

- Every flow has an "I want to speak to a person" path that doesn't require LLM cooperation.
- Every flow has a max-attempts or max-frustration counter that triggers automatic escalation.

If the interview asks you to add a feature, **mention which safety layer it touches** even if you're not building all of them. That's a senior signal.

---

## Common health-Q&A code shapes

### Shape: Intent classifier

```python
from enum import Enum
from pydantic import BaseModel

class Intent(str, Enum):
    URGENT = "urgent"
    FAQ = "faq"
    BOOKING = "booking"
    GENERAL_MEDICAL = "general_medical"
    OUT_OF_SCOPE = "out_of_scope"
    UNCLEAR = "unclear"

class IntentClassification(BaseModel):
    intent: Intent
    confidence: float
    reason: str

async def classify_intent(question: str) -> IntentClassification:
    # Fast path: keyword check for urgency (always run; safety net)
    if _matches_urgent_keywords(question):
        return IntentClassification(
            intent=Intent.URGENT, confidence=1.0,
            reason="matched urgent keyword pattern",
        )
    # Otherwise: LLM-based classification with structured output
    return await llm.complete_structured(
        prompt=_build_classifier_prompt(question),
        response_model=IntentClassification,
    )
```

Reach for this pattern when the feature involves "decide which path to take based on the user's question."

### Shape: FAQ semantic match

```python
class FAQMatcher:
    def __init__(self, faqs: list[tuple[str, str]], embedder, threshold: float = 0.85):
        self.faqs = faqs
        self.embedder = embedder
        self._embeddings = embedder.encode([q for q, _ in faqs])
        self.threshold = threshold

    def match(self, query: str) -> tuple[str, str, float] | None:
        q_emb = self.embedder.encode([query])[0]
        scores = cosine_similarity(self._embeddings, q_emb)
        best_idx = scores.argmax()
        if scores[best_idx] < self.threshold:
            return None
        question, answer = self.faqs[best_idx]
        return question, answer, float(scores[best_idx])
```

Reach for this when the feature is "match user question to known answers."

### Shape: Escalation trigger

```python
class EscalationDecider:
    def __init__(self, notifier):
        self.notifier = notifier

    async def decide(self, classification: IntentClassification, user_id: str, question: str) -> Decision:
        if classification.intent == Intent.URGENT:
            await self.notifier.notify_on_call(user_id, question, classification.reason)
            return Decision(escalate=True, response_to_user=URGENT_RESPONSE)
        if classification.intent == Intent.OUT_OF_SCOPE:
            return Decision(escalate=False, response_to_user=OUT_OF_SCOPE_RESPONSE)
        if classification.confidence < 0.5:
            return Decision(escalate=True, response_to_user=UNCLEAR_RESPONSE)
        return Decision(escalate=False, response_to_user=None)
```

Reach for this when the feature is "decide whether to handle in-bot or hand off."

### Shape: Tool-calling for booking

```python
from pydantic import BaseModel

class BookAppointmentArgs(BaseModel):
    """Book an appointment for the patient."""
    doctor_id: str
    start_time: datetime
    duration_minutes: int = 30
    reason: str

async def handle_booking_intent(question: str, user_id: str) -> str:
    response = await llm.complete(
        messages=_build_booking_messages(question, user_id),
        tools=[_tool_schema(BookAppointmentArgs)],
    )
    if response.stop_reason == "tool_use":
        for tool_call in response.tool_calls:
            if tool_call.name == "book_appointment":
                args = BookAppointmentArgs.model_validate(tool_call.args)
                booking_id = await booking_backend.book(args)
                return f"Booked. Confirmation: {booking_id}"
    return response.text
```

For deeper LLM orchestration patterns, see [`../phone-assistant-interview/03-llm-orchestration-patterns.md`](../phone-assistant-interview/03-llm-orchestration-patterns.md).

### Shape: Conversation state (chat-mode)

```python
@dataclass
class ConversationSession:
    user_id: str
    started_at: datetime
    transcript: list[Turn] = field(default_factory=list)
    intent_history: list[Intent] = field(default_factory=list)

    def add_user_turn(self, text: str) -> None:
        self.transcript.append(Turn(datetime.now(UTC), "user", text))

    def add_agent_turn(self, text: str) -> None:
        self.transcript.append(Turn(datetime.now(UTC), "agent", text))

    def llm_context(self, max_turns: int = 6) -> list[Message]:
        recent = self.transcript[-max_turns:]
        return [{"role": t.role, "content": t.text} for t in recent]
```

For deeper dialog state patterns, see [`../phone-assistant-interview/04-dialog-state-management.md`](../phone-assistant-interview/04-dialog-state-management.md).

---

## Likely "feature 1 / feature 2 / feature 3" extensions

If the interviewer hands you starter code with a basic Q&A endpoint and says "now add features," likely candidates:

| Extension | What you'd build | Senior touch |
|-----------|------------------|--------------|
| **Add urgent-symptom escalation** | Keyword check → escalation handler → safe response to user | Mention false-pos vs false-neg tradeoff; mention layered classifier |
| **Add multi-language support** | `language` field on request; language-conditioned system prompt; possibly different FAQ sets per locale | Mention LLM-based detection as a fallback if user doesn't specify |
| **Add FAQ semantic matching** | Embedding-based matcher in front of the LLM | Mention threshold tuning; mention precompute at startup vs lazy |
| **Add booking tool call** | Tool schema for `book_appointment`; dispatcher; integration with backend stub | Mention Pydantic for arg validation; mention return-error-to-LLM-not-raise |
| **Add conversation history** | Turn the stateless endpoint into multi-turn; session store; truncated history in LLM context | Mention sessions in Redis for production; in-memory for the exercise |
| **Add streaming response** | Switch to SSE / async generator; stream LLM tokens to client | Mention backpressure; mention TTS implications if voice-adjacent |
| **Add caching** | LRU on `(question_hash, user_locale)` → answer; or full LLM-call cache | Mention TTL; mention cache invalidation strategy |
| **Add observability** | Structured logs with `request_id`; metrics for LLM latency / success rate | Mention OpenTelemetry / Prometheus depending on stack |

You won't build all of these. You might build 1–2 plus the start of a third. The brief is explicit: *"deliver working code within constraints"* and *"thoughtful, incremental approach over speed alone."*

---

## Things to mention proactively, even if not building

These are the senior signals — saying them earns credit even if you don't have time to build them:

- **PII / GDPR**: *"I'd want patient questions to never end up in our standard log aggregation. Either separate restricted-access stream, or hash and redact before logging."*
- **Audit trail**: *"For a regulated healthcare service, every patient interaction should be auditable — who asked what, what we said, when. Write-only audit log, separate from the operational logs."*
- **Multi-region / data residency**: *"MediBook operates in EU markets with different data-residency requirements (Germany has BDSG; France has the loi informatique et libertés). The session storage decision is regionalized."*
- **LLM provider as data processor**: *"Whichever LLM provider we use is a sub-processor under GDPR. Need DPA in place; need zero-retention modes turned on for healthcare data."*
- **Eval suite**: *"For any prompt change, we'd want an offline eval suite — known-good responses for standard questions, regression-tested on every PR."*
- **Fallback path when LLM is down**: *"Layered fallback — smaller model first, then scripted dialog, then human escalation. The system should degrade gracefully, not just die."*
- **Cost awareness**: *"Token cost per call matters at scale. FAQ cache before LLM; prompt caching for the system prompt; smaller model for the classifier; bigger model only when needed."*

Not all in one breath, obviously. Sprinkle them when they're relevant to the feature being built.

---

## Things NOT to do in a health-domain interview

- **Don't suggest using the LLM to "diagnose" anything.** Even casually. Frame it as "answer general questions" and "route to the right human when needed."
- **Don't suggest rule-of-thumb medical knowledge.** ("If the patient mentions X, suggest Y.") Even if Y is correct, the agent shouldn't be the one suggesting it.
- **Don't trivialize PII handling.** This is a graded signal. Mention it in passing; never act like it's an edge case.
- **Don't store transcripts in plaintext in your design.** "Encrypted at rest" is the baseline.
- **Don't propose using patient data for model training without explicit gating.** If anyone mentions training on conversation data, the right response is "with consent, on a separate data-pipeline with explicit governance."

---

## Things to ask the interviewer about the domain

If they hand you the starter code and say "add a feature," good clarifying questions:

- *"Is this service intended to give medical advice, or is it more of a triage / routing layer that connects patients to the right resource?"*
- *"What's the expected behavior when the model is uncertain?"*
- *"Are we storing the patient's question? For how long? In what form?"*
- *"What's the SLO for response time? Streaming vs full response?"*
- *"Is the LLM provider already integrated, or is the integration something I'd be building?"*
- *"What's the production fallback when the LLM is unavailable?"*
- *"Are there languages I need to support, or is this English-only for now?"*

Pick 1–2; don't drown them. The point is to anchor your design choices in real product context.

---

## A skeleton starter you'd recognize

If the starter code looks something like this, you're in Shape 1:

```python
# main.py (FastAPI app)
from fastapi import FastAPI
from .health_assistant import HealthAssistant

app = FastAPI()
assistant = HealthAssistant()

@app.post("/query")
async def query(request: dict):
    return await assistant.answer_question(request)


# health_assistant.py
class HealthAssistant:
    def __init__(self):
        self.llm = LLMClient()
        self.faqs = self._load_faqs()

    async def answer_question(self, request: dict) -> dict:
        question = request.get("question", "")
        # ... some basic logic ...
        response = await self.llm.complete(question)
        return {"answer": response}


# tests/test_health_assistant.py
def test_basic_query():
    # ... a minimal happy path test ...
```

If something like this is what you see — or its less-clean cousin that we critiqued in [`02-code-critique-worked-example.md`](02-code-critique-worked-example.md) — you can be confident you're in well-known territory.

---

**Next up:** [`05-incremental-feature-building.md`](05-incremental-feature-building.md) — how to deliver in 40 minutes.
