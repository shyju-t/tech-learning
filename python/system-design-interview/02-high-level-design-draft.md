# 02 — High-level Design Draft

**This is the draft to walk in with.** HR specifically said *"Please prepare a draft high level design for the solution, while keeping in mind proper fit for MediBook's scale."*

You'll recreate or adapt this on Excalidraw during the 25-min high-level design block. Knowing it cold means you spend the 25 min *explaining and adapting*, not *inventing from scratch*.

The diagram below is **ASCII for documentation**. For Excalidraw, you'd use boxes and arrows; the structure is the same.

---

## The high-level architecture (one-page mental picture)

```
                        ┌─────────────────────────────────┐
                        │      Patient (web / mobile)     │
                        └──────────────┬──────────────────┘
                                       │ HTTPS / SSE
                                       ▼
                        ┌─────────────────────────────────┐
                        │  API Gateway / WAF / Rate Limit │
                        │      (CloudFront / Cloudflare)  │
                        └──────────────┬──────────────────┘
                                       │
                                       ▼
                        ┌─────────────────────────────────┐
                        │   Chat API Service (FastAPI)    │
                        │  - Auth (MediBook SSO)          │
                        │  - Session establishment        │
                        │  - SSE streaming to client      │
                        └──────────────┬──────────────────┘
                                       │
                                       ▼
            ┌──────────────────────────────────────────────────────┐
            │              Agent Orchestrator (the core)            │
            │                                                       │
            │   ┌──────────────────────────────────────────┐       │
            │   │ 1. Safety Pre-Filter                     │       │
            │   │    - urgent-symptom detection (rules)    │       │
            │   │    - prompt-injection detection          │       │
            │   │    - PII redaction layer                 │       │
            │   └──────────────────────────────────────────┘       │
            │                       │                               │
            │                       ▼                               │
            │   ┌──────────────────────────────────────────┐       │
            │   │ 2. Intent Router (small classifier LLM)  │       │
            │   │    → symptom / appt-prep / general /     │       │
            │   │       urgent / out-of-scope               │       │
            │   └──────────────────────────────────────────┘       │
            │                       │                               │
            │                       ▼                               │
            │   ┌──────────────────────────────────────────┐       │
            │   │ 3. Flow Handler (per-intent agent)       │       │
            │   │    - manages multi-turn state            │       │
            │   │    - decides tool calls                  │       │
            │   │    - assembles prompt                    │       │
            │   └──────────────────────────────────────────┘       │
            │                       │                               │
            │                       ▼                               │
            │   ┌──────────────────────────────────────────┐       │
            │   │ 4. Tool Registry & Execution             │       │
            │   │    (validates, dispatches, returns)      │       │
            │   └──────────────────────────────────────────┘       │
            │                       │                               │
            │                       ▼                               │
            │   ┌──────────────────────────────────────────┐       │
            │   │ 5. Response Post-Filter                  │       │
            │   │    - hallucination / refusal checks      │       │
            │   │    - disclaimer injection                │       │
            │   │    - safety guardrails                   │       │
            │   └──────────────────────────────────────────┘       │
            └──────────────────────────────────────────────────────┘
                                       │
              ┌────────────────────────┼─────────────────────────┐
              ▼                        ▼                         ▼
   ┌──────────────────┐  ┌───────────────────────┐  ┌──────────────────┐
   │  LLM Gateway     │  │  Tool Backends         │  │  RAG / KB Search │
   │  - retries       │  │  - User Profile        │  │  - Vector DB     │
   │  - circuit break │  │  - Appointment Service │  │  - Reranker      │
   │  - fallback chain│  │  - EHR Connector       │  │  - Medical KB    │
   │  - cost tracking │  │  - Doctor Escalation   │  │    (vetted)      │
   └────────┬─────────┘  └───────────────────────┘  └──────────────────┘
            │
   ┌────────┴────────────────────┐
   │  LLM Providers (managed)    │
   │  - Anthropic (primary)      │
   │  - OpenAI (secondary)       │
   │  - Self-hosted (fallback)   │
   └─────────────────────────────┘


   ┌────────────────────────────────────────────────────────────────────┐
   │                        Data & State Layer                          │
   │                                                                    │
   │  Session Store (Redis)     │ Conversation Log (Postgres/S3) │     │
   │  - short-term memory       │ - audit / compliance           │      │
   │  - active flow state       │ - encrypted at rest            │      │
   │                            │ - retention-bound (30d)        │      │
   │                                                                    │
   │  User Profile (Postgres)   │ Medical KB (Vector + relational)│    │
   │  - already exists at       │ - curated medical content       │    │
   │    MediBook                │ - vetted, versioned              │    │
   │                                                                    │
   │  Eval Store (Postgres)     │ Long-term Memory (optional)     │    │
   │  - prompt versions         │ - per-user summaries             │    │
   │  - eval results            │ - explicitly consented           │    │
   └────────────────────────────────────────────────────────────────────┘


   ┌────────────────────────────────────────────────────────────────────┐
   │                       Observability & Ops                          │
   │                                                                    │
   │  Tracing (OpenTelemetry)  │ Metrics (Prometheus/Grafana)        │ │
   │  Logging (structured JSON) │ Eval pipeline (offline + online)    │ │
   │  Feature flags (LaunchDarkly or equiv.) │ Incident response   │   │
   └────────────────────────────────────────────────────────────────────┘
```

---

## What's drawn (decoded by zone)

### Zone 1: Edge (Gateway + WAF + Rate Limit)

- **Why this exists**: terminate TLS, run WAF rules, rate-limit, route by geography.
- **Reliability**: edge layer is stateless; auto-scales.
- **MediBook fit**: already exists; the chat system slots in as a new origin.

### Zone 2: Chat API Service

- **Why**: stateless API layer that handles HTTP/SSE, authentication, session establishment, talks to the orchestrator.
- **Stack**: FastAPI (Python, async, fits the LLM ecosystem). For the existing MediBook tech, possibly Rails — *I'd lean toward Python here because the LLM SDKs and tooling are Python-native, but acknowledge MediBook has Rails monolith — could be a separate Python service that the monolith talks to*.
- **Streaming**: SSE for response streaming. Alternative WebSockets but SSE is simpler and HTTP/2-friendly. The interaction is mostly server-to-client.

### Zone 3: Agent Orchestrator (the core)

This is the "agentic" part. **Pre-filter → Router → Flow Handler → Tools → Post-filter** is the standard agentic loop.

Each sub-component:

#### 3.1 Safety Pre-Filter
- Cheap, fast checks before any expensive LLM call.
- **Urgent-symptom detection**: keyword matching + small classifier (chest pain, suicidal ideation, severe bleeding, etc.). Bias toward false-positives — better to over-escalate.
- **Prompt-injection detection**: heuristics + a small classifier to spot "ignore previous instructions" patterns.
- **PII redaction**: scrub direct identifiers from anything that will be sent to a third-party LLM (names, addresses, phone numbers).

#### 3.2 Intent Router
- Classifies the user message into one of: symptom / appointment-prep / general / urgent / out-of-scope.
- **Implementation**: a small fine-tuned classifier or a cheap LLM (e.g., a Haiku-class model with structured output).
- **Why a classifier vs always passing to the big LLM**: cheaper, faster, more predictable; each downstream flow can have its own optimized prompt.
- **Confidence threshold**: if classifier is unsure, escalate to "general" (the most flexible flow). For very low confidence, ask the user to clarify.

#### 3.3 Flow Handler (per intent)
Three handlers, one per primary flow. Each is a state-machine + LLM orchestrator.

**Symptom Understanding Handler**:
- Multi-turn: may ask follow-up questions (duration, severity, location, what makes it better/worse).
- Output: structured response with (a) likely seriousness scale, (b) plausible causes, (c) home care suggestions, (d) when to see a doctor — with disclaimer.

**Appointment Prep Handler**:
- Tool call: fetch user's upcoming appointment(s) + doctor specialty + recent visit notes (if consented).
- Output: list of suggested questions to ask the doctor, prioritized by relevance.

**General Health Question Handler**:
- RAG over the medical knowledge base.
- Personalization: tool-call to user profile (conditions, medications) and incorporate into the prompt.
- Output: educational answer with references to KB sources.

#### 3.4 Tool Registry & Execution
- Catalog of available tools with their schemas.
- The flow handler decides which tools to call; tool registry validates and dispatches.
- Critical: **authorization-checked** — each tool checks the calling user has permission.

Tools include:
- `lookup_user_profile(user_id)` — returns demographics, conditions, medications.
- `get_upcoming_appointments(user_id)` — appointment + doctor info.
- `get_ehr_summary(user_id)` — if explicit consent given.
- `search_medical_kb(query, language)` — RAG retrieval.
- `escalate_to_doctor(user_id, urgency, summary)` — human handoff.
- `flag_for_review(session_id, reason)` — internal review queue.

#### 3.5 Response Post-Filter
- Final check before sending to user.
- **Output classifier**: does the response include diagnosis? Specific drug dosing? Other restricted content?
- **Hallucination checks**: for RAG, verify that cited sources exist; flag responses with no grounding.
- **Disclaimer injection**: "This is not medical advice..." appended.

### Zone 4: LLM Gateway

- **Why a gateway**: centralized retries, circuit breaking, fallback between providers, cost tracking.
- **Providers**: primary Anthropic Claude (best safety + reasoning), secondary OpenAI (different failure modes), tertiary self-hosted model (e.g., Llama or Mistral on EU-hosted GPUs) for compliance fallback.
- **Why multiple**: provider failures, regional data residency requirements, cost optimization.

### Zone 5: Tool Backends

- **User Profile Service**: probably already exists in MediBook; we call existing APIs.
- **Appointment Service**: same.
- **EHR Connector**: separate service that talks to EHR systems with strict consent gating.
- **Doctor Escalation Service**: writes to a queue read by the existing doctor-comms system.

### Zone 6: Medical KB / RAG

- **Vector DB**: probably Pinecone, Vespa, or self-hosted Weaviate. Could use pgvector if we want to minimize stack growth.
- **Reranker**: a small cross-encoder (e.g., a BGE reranker) to re-rank top-100 from vector search to top-10.
- **Content**: vetted, versioned medical content. Sourced via partnerships (medical content providers) or curated internally by clinical team. **Crucial**: not arbitrary web content — clinical-quality only.

### Zone 7: Data & State

- **Session Store (Redis)**: short-term memory, active flow state. TTL 1 hour after last activity.
- **Conversation Log (Postgres + S3)**: full conversations, encrypted at rest, retention-bound (default 30 days; right to deletion).
- **User Profile**: existing MediBook DB; we read.
- **Medical KB**: vector + relational (chunk metadata, version).
- **Eval Store**: prompt versions, eval results, A/B configs.
- **Long-term Memory**: optional, user-consented summaries.

### Zone 8: Observability

- **Tracing**: OpenTelemetry across all services. Every LLM call is a span with prompt hash, latency, tokens.
- **Metrics**: latency p50/p95/p99, error rate, token cost, escalation rate, refusal rate, hallucination rate.
- **Eval**: offline (regression tests on a curated set), online (sampled grading, red-team feedback).
- **Feature flags**: prompt versions behind flags; canary new flows.

---

## What I'd say while drawing

Here's roughly what comes out of your mouth as you draw — minute by minute.

### Min 0:00-2:00 — Layer 1 + Layer 2

> *"Starting with the user-facing path. Patient web or mobile client. HTTPS through our edge — this is API gateway with WAF and rate limit. MediBook already has this; we slot the chat API in as a new origin."*

> *"Behind that, a Chat API Service — stateless, FastAPI. Two jobs: auth (MediBook SSO; users must be logged in), and streaming responses back. I'd use SSE — server-sent events — over WebSockets, because the conversation is mostly server-to-client, and SSE is simpler and HTTP/2-friendly. Could revisit if we need bidirectional, like voice."*

### Min 2:00-8:00 — Layer 3 (the orchestrator)

> *"The agentic core. I'm decomposing into five stages. Pre-filter, intent router, flow handler, tool execution, post-filter."*

> *"Pre-filter first — cheap stuff before any LLM. Urgent symptom detection — keyword rules plus a small classifier. Bias toward false positive. Better to escalate someone with a headache than miss someone with a stroke."*

> *"Prompt injection detection — quick check for 'ignore previous instructions' patterns. PII redaction — names, phone numbers, before anything goes to a third-party LLM."*

> *"Intent router — classifies into our three flows plus urgent and out-of-scope. Small cheap classifier; could be a fine-tuned Haiku or a sklearn baseline. Confidence-aware — low confidence routes to the most flexible flow."*

> *"Then a per-intent flow handler. Three handlers:"* — draws three branches —
> *"Symptom handler is multi-turn — needs to ask follow-up questions. Appointment-prep handler tool-calls to fetch the upcoming appointment. General handler is RAG-heavy over the medical KB, with user profile personalization."*

> *"Tools dispatched through a registry. Each tool is authorization-checked — the user must own the data being accessed. Post-filter checks output before returning — hallucination, restricted content, disclaimer injection."*

### Min 8:00-14:00 — Layer 4 + 5 + 6 (LLMs, tools, RAG)

> *"LLM Gateway — abstracts providers. Primary Anthropic Claude — best safety + reasoning for healthcare. Secondary OpenAI for fallback. Tertiary a self-hosted model for fallback if both providers are down OR for sensitive content where we can't risk third-party processing."*

> *"Tool backends are mostly existing MediBook services — user profile, appointment service. We add an EHR connector specifically for consent-gated medical record access. And a doctor escalation tool that pushes to an existing internal queue."*

> *"For the medical KB — vector database (Pinecone or Vespa, or pgvector if we want to minimize stack growth), plus a reranker model to re-rank top-100 to top-10. Content is curated medical content — not the open web. Clinical team vets and versions it."*

### Min 14:00-19:00 — Layer 7 (Data)

> *"State and storage. Redis for session — short-term memory during an active conversation, TTL one hour after last activity. Encrypted at rest."*

> *"Conversation log to Postgres + S3 for blobs. Encrypted, retention 30 days by default. We need this for compliance review and for offline evaluation. Right-to-deletion flow goes through here."*

> *"User profile is existing MediBook. Medical KB stores vectors + chunk metadata. Eval store keeps prompt versions and eval results."*

> *"Optional long-term memory — user-summarized facts that persist across sessions. Off by default; on with explicit consent. This is what gives the system 'remembering you have high blood pressure' across sessions."*

### Min 19:00-23:00 — Layer 8 (Ops + cross-cutting)

> *"Cross-cutting concerns. OpenTelemetry traces — every LLM call is a span with prompt hash, latency, tokens. Metrics: latency, error rate, cost, escalation rate, refusal rate."*

> *"Eval pipeline — offline regression tests on a curated set (run on every prompt change), and online sampled human review."*

> *"Feature flags for prompt versions so we can A/B safely. Kill-switch for shutting down a flow if metrics regress."*

### Min 23:00-25:00 — Wrap

> *"That's the high level. To recap: edge → API → orchestrator with five stages → tools, LLMs, RAG → data layer → observability throughout. The agentic part is the orchestrator's five-stage flow with tool calling and safety in/out."*

> *"Want me to go deeper anywhere?"*

That last sentence is the handoff to the deep-dive block.

---

## Excalidraw layout tips

For the actual board:

- **Top-down**: user at top, data at bottom. Flow reads top-to-bottom.
- **Color code**:
  - Green: existing MediBook services we're reusing.
  - Blue: new services we're building.
  - Yellow: third-party (LLM providers).
  - Red: privacy-sensitive (PII pathways).
- **Group with rectangles**: enclose each "zone" (orchestrator, data, etc.) in a translucent rectangle with a label.
- **Arrows have semantics**: solid for synchronous, dashed for async/queue, double-line for high-volume.
- **Don't try to be pretty**: clear > pretty. They're grading thinking, not Excalidraw skills.

Spend 5 minutes the day before practicing drawing this from memory in Excalidraw. Knowing where each box goes makes you much faster on the day.

---

## Trade-offs I'm explicitly making

The interviewer will ask about these — better to volunteer.

### TO-1: Stateless API + Redis session vs sticky sessions
- **Chosen**: stateless API + Redis. Any pod can handle any request; horizontal scale is trivial.
- **Trade-off**: extra Redis hop on every request. Tens of ms latency.
- **Alternative**: sticky sessions. Cheaper per-request but harder to scale, awful during deploys.

### TO-2: Multiple LLM providers vs single
- **Chosen**: multi-provider via gateway.
- **Trade-off**: more complex; testing and prompt drift across providers.
- **Alternative**: single provider — simpler but no fallback for outages or compliance.

### TO-3: Vector DB choice
- **Chosen**: managed vector DB (Pinecone, Vespa) for low ops.
- **Trade-off**: cost, third-party dependency. EU-hosted is non-trivial.
- **Alternative**: pgvector — keeps stack count low; ops on existing Postgres. Trade-off is performance ceiling.

### TO-4: Auto-classified vs explicit-bucket UX
- **Chosen**: auto-classification — better UX, no menu hunting.
- **Trade-off**: classifier errors hurt. Need a "Did I get your intent right?" recovery path.
- **Alternative**: explicit menu — bulletproof but reduces engagement.

### TO-5: Synchronous tool calls vs async
- **Chosen**: synchronous (await each tool inline) for the typical flow.
- **Trade-off**: tail latency = sum of tool latencies; bad if multiple slow tools.
- **Alternative**: parallel where possible (fetch profile + appointment + KB in one `gather()`). I'd do this in the orchestrator.

### TO-6: Streaming vs full response
- **Chosen**: streaming via SSE.
- **Trade-off**: post-filter must work on partial output or apply at the end.
- **Alternative**: full response. Easier post-filter but 5-second wait feels broken.
- **Mitigation**: stream within "safe" tokens; pause for post-filter on completion if needed.

### TO-7: Conversation memory persistence
- **Chosen**: session-scoped (1h TTL) for short-term; opt-in long-term summaries.
- **Trade-off**: lose context when users come back later; impersonal feel.
- **Alternative**: full persistent memory. Privacy and GDPR cost.

### TO-8: Healthcare KB sourcing
- **Chosen**: partnership with vetted content provider + internal clinical review.
- **Trade-off**: cost; content gaps.
- **Alternative**: scrape and clean from authoritative sources (NHS, Mayo Clinic, etc.). Legal risk and quality control hard.

---

## Common probes — be ready

The interviewer will probably ask one of these in the deep-dive block. Have answers ready.

- **"Walk me through what happens when a user types 'I have chest pain'."** → urgent flow; pre-filter detects; bypass normal LLM; immediate escalation message + flag.
- **"How do you stop the model from prescribing medication?"** → post-filter classifier + system-prompt guardrails + output rejection list.
- **"What if the LLM provider is down?"** → fallback chain; degraded mode (escalate all to doctor-on-call or scheduled callback).
- **"How do you A/B test a prompt change?"** → feature-flag prompt versions; sample N% of traffic; track NDCG-style relevance ratings + safety metrics.
- **"How does cost scale?"** → estimate tokens per request × QPS × provider rate. Numbers in file 04.
- **"What about hallucinations?"** → RAG with citation tracking; post-filter checks; eval pipeline; user feedback loop.
- **"How do you handle a multilingual query?"** → language detection in router; route to language-appropriate prompt and KB segment; consider provider's multilingual quality.

Each of these has deeper treatment in [`03-component-deep-dives.md`](03-component-deep-dives.md).

---

## What to bring to the call

- This file open (or a printed summary).
- The ASCII diagram above as a mental anchor.
- Excalidraw ready and tested.
- Watch / clock so you can see minute counts during the design.

---

## Interview-ready checklist

- [ ] You can recreate the architecture from memory in <10 min on Excalidraw.
- [ ] You can name every component and its purpose.
- [ ] You have a one-line justification for every major choice.
- [ ] You can verbalize each of the 8 trade-offs.
- [ ] You can answer the 7 common probes from memory.
- [ ] You time-target: requirements 15, high-level 25, deep dive 20, scale/sec 10, Q&A ≥10.

---

**Next up:** [`03-component-deep-dives.md`](03-component-deep-dives.md) — per-component depth.
