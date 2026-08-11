# 01 — Requirement Gathering Questions

**This is the list to bring.** HR explicitly said: *"please prepare the list of questions for requirement gathering prior to the System Design and share with the interviewers."*

15 minutes for this block. **15-25 questions is the right scope** — enough to show thoroughness, not so many you run out of time. Triage which to ask based on their answers.

The questions are grouped into 6 categories. Read top-to-bottom in order. Most candidates skip half of these in real interviews; that's fine — the *prepared list* is the signal.

---

## Category A: User and product scope (highest priority)

These shape the whole design. Ask these first.

### A1. User base and authentication
> "Are users authenticated MediBook users only, or can anyone use this — including guests with no profile?"

Drives: personalization, EHR access, data scoping, retention rules.

### A2. Profile data we can use
> "What data from the user's MediBook profile is accessible to the system? Demographics, existing conditions, medications, past appointments, doctor relationships?"

Drives: personalization, tool calling, what to retrieve from internal systems.

### A3. The three request types — are they explicit or auto-classified?
> "Do users explicitly choose one of the three flows (symptom / appointment prep / general question), or does the system classify their intent automatically from free-text input?"

Drives: whether we need an intent classifier; UX entry points.

### A4. Out-of-scope handling
> "What does the system do when a user asks something outside the three buckets — e.g., booking an appointment, asking about insurance, or asking about MediBook the product?"

Drives: fallback paths, escalation, NLU coverage.

### A5. Conversation history scope
> "Do conversations persist across sessions, or is each session independent? If they persist, how far back?"

Drives: memory architecture, long-term storage, retention rules.

### A6. Languages
> "Which languages do we support at launch? MediBook operates in France, Germany, Italy. Day-1 or staged rollout?"

Drives: model choice, RAG content sourcing, evaluation strategy.

---

## Category B: Safety, escalation, and clinical responsibility

Healthcare-critical. Ask these next.

### B1. Diagnosis vs information
> "What's the line between 'providing information' and 'diagnosis'? Should the system explicitly say 'this is not medical advice' on every response, or only on symptoms?"

Drives: disclaimers, prompt guardrails, regulatory positioning.

### B2. Urgent symptom escalation
> "When a user describes potentially urgent symptoms — chest pain, suicidal ideation, severe allergic reaction — what's the expected behavior? Hard handoff to emergency services? Doctor on-call? In-app pathway?"

Drives: safety layer, escalation tooling, false-positive vs false-negative trade-off.

### B3. Clinical content review
> "Who validates the AI's responses for clinical accuracy? A medical content team? An on-call medical reviewer? Automated checks only?"

Drives: red-team / eval pipeline, content sourcing, governance.

### B4. Liability and disclosure
> "Are responses logged for compliance review? Do users explicitly consent to AI-assisted health information at session start?"

Drives: consent capture, audit logging, terms of service integration.

### B5. Restricted topics
> "Are there topics the system explicitly refuses? Medication prescription details, specific drug dosing, mental health crises, abortion, end-of-life — anything we should hard-decline?"

Drives: content moderation policy, refusal templates, jurisdictional differences.

---

## Category C: Functional scope and integrations

What the system can *do* beyond chat.

### C1. Tool access
> "Beyond a knowledge base lookup, can the system perform actions? Book a follow-up, send a message to the user's doctor, request a prescription refill, schedule a callback?"

Drives: tool registry, authorization model, side-effect handling.

### C2. EHR data access
> "Can the system access electronic health records — lab results, past diagnoses, current medications? If yes, under what consent model?"

Drives: data source integration, consent flow, EHR connector security.

### C3. Doctor handoff
> "When a question can't be answered safely, how does handoff to a real doctor work? Real-time live chat? Scheduled callback? Async messaging?"

Drives: human-in-the-loop architecture.

### C4. Appointment context
> "For the 'prepare for appointment' flow, can the system see which doctor and when? Specialty, history, prior visit notes?"

Drives: appointment integration, contextual retrieval.

### C5. Multi-modal input
> "Is input text-only at launch? Voice? Image (e.g., a photo of a rash)? We have 'I noticed this rash on my left leg' — does the system handle images of rashes?"

Drives: input pipeline, OCR/vision model needs.

### C6. Outputs
> "What's the response format? Plain text? Structured (e.g., severity scale, recommended action, links to articles)? Markdown? Embedded UI elements?"

Drives: response schema, UI integration.

---

## Category D: Scale, latency, and reliability

### D1. Concurrency
> "Tens of millions of users — how many are typically active concurrently? What's our peak QPS estimate?"

Drives: capacity math.

### D2. Latency budget
> "What's the latency expectation? First token < 1s, full response < 5s, or different?"

Drives: streaming, model choice, caching strategy.

### D3. Geographic distribution
> "Where are users primarily? Single region (FR), multi-region (FR/DE/IT), or global?"

Drives: multi-region architecture, data residency.

### D4. Availability target
> "What's the availability target — 99.9%, 99.95%? Are there acceptable degraded modes (e.g., escalate everyone to doctor) if the LLM provider is down?"

Drives: SLO, fallback chain.

### D5. Cost ceilings
> "Is there a per-query cost ceiling? Tens of millions of users × an LLM call per question can be expensive — are we targeting a specific cost-per-user-per-month?"

Drives: model selection, caching aggressiveness, when to use cheaper paths.

---

## Category E: Data privacy and regulatory

### E1. Data residency
> "Must patient data stay in the EU? Specific country (FR)? Are LLM providers subject to data residency or can we use a US-hosted model with appropriate contracts?"

Drives: LLM provider choice, infrastructure provider, data storage locations.

### E2. HDS / health-data certification
> "Are we operating under HDS (Hébergeur de Données de Santé) in France? Similar regs for DE/IT?"

Drives: cloud provider certification requirements.

### E3. Data retention
> "How long can we keep conversation logs? Months, years, indefinitely? Is there a right-to-deletion flow?"

Drives: retention pipeline, deletion process.

### E4. Logging granularity
> "Can we log full conversations for evaluation/debugging? Anonymized only? Or do we need user opt-in?"

Drives: training pipeline, eval pipeline, debugging affordances.

### E5. Third-party LLM usage
> "What's our legal position on sending patient text to a third-party LLM provider (OpenAI, Anthropic)? Have we signed BAAs / DPAs? Is data subject to processor-only restrictions?"

Drives: provider choice, on-premise vs API, redaction layer.

### E6. Sensitive categories
> "Some symptoms / questions are inherently sensitive (mental health, sexual health, addiction). Special handling beyond standard PII?"

Drives: tiered privacy model.

---

## Category F: Operational and product readiness

### F1. Existing infrastructure
> "Does MediBook already have an LLM infrastructure or model gateway? Are we building from scratch or extending?"

Drives: build vs reuse decisions.

### F2. Evaluation and monitoring
> "Is there an existing eval/red-team team for AI content? What metrics matter at launch — relevance, safety, hallucination rate?"

Drives: eval pipeline scope.

### F3. Rollout plan
> "Day-1 launch, or staged with cohorts? Beta testing? Internal first? Geo-limited?"

Drives: feature flags, canary deployment, monitoring intensity.

### F4. Doctor visibility
> "Do doctors see what their patients are asking the AI? Aggregate summary, full transcript, opt-in only?"

Drives: doctor-side UI/integration, consent.

### F5. Support flow
> "If a user reports a wrong / harmful response, what's the support path? In-app feedback? Customer support ticket? Direct route to AI team?"

Drives: feedback collection, incident response.

---

## The "short list" — if you only have 5 minutes

If the interviewer signals time pressure, hit these 6:

1. **A1** — Authentication / guest users? (scoping)
2. **A2** — Profile data access? (personalization)
3. **B2** — Urgent symptom handoff? (safety)
4. **D1, D2** — Scale and latency? (architecture sizing)
5. **E5** — Third-party LLM allowed? (provider choice)
6. **C2** — EHR access? (integration scope)

Everything else is a follow-up if time allows.

---

## How to share this with the interviewer

The brief says you can share the list with interviewers. Options:

### Option 1: Read aloud, take their answers verbally

Most natural. Have the doc visible. Read each, listen, take notes.

### Option 2: Share the doc in chat

Paste a short version (3 categories × 3 questions) into the call's chat. They can read along.

### Option 3: Share via Excalidraw

Add the list as a text block on the left margin of the Excalidraw board. Refer to it as you go.

**Option 1 is the most common and lowest-friction.** Option 3 is nice because it stays visible during the design phase.

---

## Phrasing tips when asking

### Open-ended where it matters
> *"What's the line between providing information and diagnosis?"*

(Not: *"We say 'this is not medical advice', right?"* — that's leading.)

### Anchored to the prompt
> *"For 'prepare for appointment', can the system see which doctor and when?"*

Reference back to the prompt's specific examples. Shows you read it.

### Acknowledge defaults
> *"I'd assume conversations don't persist across sessions by default, but that affects the memory model — is that the right read?"*

This invites correction without forcing a long answer.

### Time-box yourself
> *"Last few — and then I'll start sketching."*

At minute 12, signal you're wrapping up. Don't overrun.

---

## What to do with the answers

As they answer, write key constraints visibly. By minute 15, you should have:

```
Constraints (from requirements):
- Auth: logged-in users only (or guest mode TBD)
- Profile: name, conditions, medications, upcoming appointments
- Intent: auto-classified from free text
- Languages: FR, DE, IT day-1
- Diagnosis: NO. Disclaimer required.
- Urgent: hard handoff to emergency / doctor on-call
- Latency: first-token < 1s; full < 5s
- Region: EU (FR primary)
- Retention: 30 days, with right-to-deletion
- LLM: third-party allowed with DPA + redaction
- EHR: read-only access with explicit consent
```

These constraints anchor the design — refer back to them throughout the high-level design block.

---

## Common interviewer responses

### "Make any assumption that's reasonable"

They're letting you drive. Don't take this as "no questions needed" — still pick your top 5–6 and articulate the answers as assumptions: *"OK, I'll assume X then; we can revisit if that's not right."*

### "We haven't decided yet"

For unresolved-product questions, name the trade-off and pick one with caveat: *"I'll design assuming auto-classified intent — easier UX; we can revisit if explicit flows are preferred."*

### "Tell me what *you* think"

They're inverting the question. Engage: *"I'd lean toward auto-classification with a fallback explicit menu — patients won't always know which bucket their question falls into. The cost is needing a reliable intent classifier."*

### "Good question — let me get back to that"

They're parking it. Note the question; move on. Don't push.

---

## Interview-ready checklist

- [ ] You have this list printed or in a doc visible during the call.
- [ ] You've read each question aloud once — they flow naturally.
- [ ] You know which 6 are the "short list."
- [ ] You can answer your *own* questions with reasonable defaults if they punt.
- [ ] You'll wrap by minute 15, not overrun.

---

**Next up:** [`02-high-level-design-draft.md`](02-high-level-design-draft.md) — the draft to walk in with.
