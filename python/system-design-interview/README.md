# MediBook AI System Design Interview — Prep

Prep for **MediBook's AI System Design Interview** (Senior AI Engineer, Phone Assistant team — though the prompt is chat-shaped). **1h30m**. The prompt is concrete: **design an AI-powered chat system that helps patients with health questions** at MediBook scale (tens of millions of users).

The interview's three signals: **agentic system thinking**, **time management against a structured flow**, **trade-off articulation**. HR explicitly noted: *"There are no wrong answers, only unjustified ones."*

---

## What this folder contains

This is the **System Design** round prep. Earlier rounds at MediBook (coding interview, code critique + feature building) have their own folders:
- [`../phone-assistant-interview/`](../phone-assistant-interview/) — Python coding for the role; LLM orchestration depth.
- [`../feature-building-interview/`](../feature-building-interview/) — CoderPad-flavored coding interview.
- **`./` (this folder)** — System Design.

Cross-references inside this folder lean heavily on dialog state management, LLM orchestration, async/streaming, and scheduling primitives from the phone-assistant prep — bring those mental models into this room.

---

## The interview structure (from the brief, decoded)

| Block | Time | What happens | Prep deliverable |
|------|------|--------------|------------------|
| Intro | 5 min | Brief intros, format confirmation | (none) |
| **Requirement Gathering** | 15 min | You drive — ask clarifying questions | **A prepared list** ← file 01 |
| **High-level Design** | 25 min | Draft the system in Excalidraw | **A prepared draft** ← file 02 |
| Deep Dive & Trade-offs | 20 min | Pick one or two components and go deeper | Files 03, 06 |
| Scalability & Security | 10 min | Scale story, privacy, reliability | Files 04, 05 |
| Q&A about MediBook | ≥ 10 min | Your turn to ask | File 09 |

Total: 90 min. Hard structure with explicit time targets.

The brief uses the phrase *"time management and being result-oriented are traits we value."* Translation: **don't blow the high-level design talking about edge cases**. Hit each block in roughly its allotted time.

---

## The prompt (verbatim)

> *Build an AI-powered chat system that helps patients with their health questions. Three request types:*
>
> - **Symptom understanding** — how serious, possible causes, what to do at home.
>   - "I have been having a bad headache in the evening for a few days."
>   - "Yesterday morning I noticed this rash on my left leg while showering."
> - **Prepare for a doctor appointment** — what to discuss with the doctor.
>   - "I have a medical appointment coming soon and I need to know what to discuss with my doctor."
> - **General health question** — personalized to user context.
>   - "I am pregnant and want to know the difference between diabetes type 1 and 2."
>   - "Give me ideas of recipes to stay healthy" — user has high blood pressure in their MediBook profile.
>
> *Tens of millions of users. Consider reliability, scalability, data privacy. System design only — not strategy/marketing.*

---

## Contents

| # | File | What it covers |
|---|------|----------------|
| — | [`README.md`](README.md) | This file |
| 00 | [`00-format-and-mindset.md`](00-format-and-mindset.md) | Format decoded, what's evaluated, how to behave, opening rhythms |
| 01 | [`01-requirement-gathering-questions.md`](01-requirement-gathering-questions.md) | **The list of questions to bring**, organized by category |
| 02 | [`02-high-level-design-draft.md`](02-high-level-design-draft.md) | **The draft design to walk in with** — ASCII + Excalidraw-ready |
| 03 | [`03-component-deep-dives.md`](03-component-deep-dives.md) | Per-component depth (router, orchestrator, RAG, safety, etc.) |
| 04 | [`04-scalability-and-reliability.md`](04-scalability-and-reliability.md) | Scale numbers, capacity math, failure modes, rollout strategy |
| 05 | [`05-privacy-and-security.md`](05-privacy-and-security.md) | GDPR, healthcare PII, defense in depth, prompt injection, audit |
| 06 | [`06-agentic-patterns.md`](06-agentic-patterns.md) | Agentic system patterns specific to this prompt (tool calling, routing, eval) |
| 07 | [`07-mock-walkthrough.md`](07-mock-walkthrough.md) | Full 90-min simulated session — transcript-style, timestamped |
| 08 | [`08-medibook-tech-product-principles.md`](08-medibook-tech-product-principles.md) | MediBook's stated principles + how to reference them |
| 09 | [`09-q-and-a-about-medibook.md`](09-q-and-a-about-medibook.md) | Questions to ask in the closing 10+ minutes |
| 10 | [`10-pre-interview-checklist.md`](10-pre-interview-checklist.md) | Day-of: Excalidraw warmup, mental model, opening lines |
| 11 | [`11-metrics-and-feedback-loop.md`](11-metrics-and-feedback-loop.md) | 5 metric axes (health/quality/safety/satisfaction/business), jailbreak + PII detection, the closed-loop improvement pipeline |

---

## Suggested prep schedule

**One week before** (full coverage):
| Day | Focus |
|-----|-------|
| Day 1 | `00`, `01` — internalize format; refine the question list |
| Day 2 | `02` — draft the high-level design; sketch in Excalidraw |
| Day 3 | `03`, `06` — component depth; agentic patterns |
| Day 4 | `04`, `05`, `11` — scale, privacy, metrics + feedback loop |
| Day 5 | `07` — run the mock; record yourself; identify weakest moments |
| Day 6 | Re-run mock; refine the draft based on what felt awkward |
| Day 7 | `08`, `09`, `10` — MediBook-specific principles, your questions, day-of |

**Less than a week**: prioritize `00` → `01` → `02` → `11` → `07` → `10`. The question list, draft design, and metrics/feedback story are the things you walk in with — those have to be ready.

---

## What this folder rewards

- **Walking in with material**: the question list and draft design exist on paper before the call.
- **Time management**: you keep each block within its target.
- **Trade-off articulation**: every choice gets a why.
- **MediBook-specific framing**: GDPR, healthcare, EU/DE/FR markets, the patient/doctor user split.
- **Agentic patterns**: this is positioned as agentic, not "chatbot over LLM."

What it does *not* reward:
- Going deep on ML model architecture (it's *not* an ML interview).
- Ignoring privacy (this is healthcare; PII matters).
- Reciting LLM jargon without applying it.
- Designing a generic chatbot that ignores the three specific request types.

---

## Cross-references already in the repo

This prep heavily references existing material — both to save you reading and to point to deeper treatment:

- [`../phone-assistant-interview/03-llm-orchestration-patterns.md`](../phone-assistant-interview/03-llm-orchestration-patterns.md) — tool calling, retries, structured outputs.
- [`../phone-assistant-interview/04-dialog-state-management.md`](../phone-assistant-interview/04-dialog-state-management.md) — FSMs, slot filling.
- [`../phone-assistant-interview/02-async-and-streaming-patterns.md`](../phone-assistant-interview/02-async-and-streaming-patterns.md) — streaming, backpressure.
- [`../phone-assistant-interview/06-testing-ai-systems.md`](../phone-assistant-interview/06-testing-ai-systems.md) — eval-based testing.
- [`../phone-assistant-interview/09-system-design-followups.md`](../phone-assistant-interview/09-system-design-followups.md) — scaling/privacy patterns.
- [`../fastapi-deep-dive/`](../fastapi-deep-dive/) — service layer choices.
- [`../sqlalchemy-deep-dive/`](../sqlalchemy-deep-dive/) — DB choices.

When a topic has deep treatment elsewhere, this folder will *reference* rather than duplicate.

---

**Start here:** [`00-format-and-mindset.md`](00-format-and-mindset.md).
