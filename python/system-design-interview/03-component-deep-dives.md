# 03 — Component Deep Dives

For the **20-minute deep-dive block**, the interviewer picks one component and asks "go deeper." You don't choose. This file is the prep for going deeper on any of the components you drew. Each section: how it works, what's inside, decisions, trade-offs, likely probes.

Read this once for full coverage; the night before, re-read the components you're least confident in.

---

## Deep dive 1: The Agent Orchestrator

This is the most likely topic of deep dive (it's the heart of the design).

### Internal flow (the pipeline)

```
[user message + session_id + auth context]
                  ↓
   ┌──────────────────────────────────┐
   │  Pre-filter                      │
   │  - urgent? → bypass to escalation│
   │  - injection? → reject / sanitize│
   │  - PII? → redact for downstream  │
   └────────────┬─────────────────────┘
                ↓ (passes safety)
   ┌──────────────────────────────────┐
   │  Intent Classifier               │
   │  → symptom / appt / general /    │
   │    urgent / out-of-scope /       │
   │    needs-clarification           │
   └────────────┬─────────────────────┘
                ↓ (with intent + confidence)
   ┌──────────────────────────────────┐
   │  Flow Handler dispatch           │
   │  → SymptomFlow / AppointmentFlow │
   │  → GeneralFlow / ClarifyFlow     │
   └────────────┬─────────────────────┘
                ↓
   ┌──────────────────────────────────┐
   │  Per-flow execution              │
   │  - context assembly              │
   │  - tool calls (parallel where    │
   │    possible)                     │
   │  - prompt → LLM (streaming)      │
   └────────────┬─────────────────────┘
                ↓
   ┌──────────────────────────────────┐
   │  Post-filter                     │
   │  - restricted content? → rewrite │
   │    or refuse                     │
   │  - hallucination check (RAG)     │
   │  - disclaimer injection          │
   │  - log to audit trail            │
   └────────────┬─────────────────────┘
                ↓
        [stream to client via SSE]
```

### Why decompose this way

- **Single responsibility per stage**: each can be tested, monitored, versioned independently.
- **Cheap early, expensive late**: pre-filter and router are cheap; LLM is expensive. Stop early when possible.
- **Different failure modes per stage**: pre-filter false positive = annoyed user; post-filter false negative = potential harm. Different tuning.

### The router specifically

Three implementation options:

#### Option A: Fine-tuned small classifier
- Train a small encoder model (e.g., distilBERT or sentence-transformer + classifier head) on labeled examples of the three intent categories.
- **Pro**: fast (<10ms), cheap, predictable.
- **Con**: needs labeled data; rigid to new intent types; multilingual coverage needs work.

#### Option B: Cheap LLM with structured output
- Use a small LLM (Claude Haiku, GPT-4o-mini) with a system prompt asking for one of {symptom, appointment, general, urgent, oos}.
- **Pro**: flexible, handles multilingual naturally, easy to update via prompt.
- **Con**: 100-300ms latency, cost per call, less predictable.

#### Option C: Rules + LLM hybrid
- Cheap regex/heuristic checks first (e.g., "appointment" / "rendez-vous" / "Termin" → appointment flow).
- Fall back to LLM for ambiguous cases.
- **Pro**: best of both — fast on common cases, accurate on hard ones.
- **Con**: rules drift, two systems to maintain.

**My pick: Option B at launch, migrate to Option C as we learn patterns.** Justify: launching with the simpler option, optimize later when we have data.

### Confidence and clarification

The classifier outputs `(intent, confidence)`. If confidence < 0.5, route to ClarifyFlow:
> *"I want to make sure I understand. Are you asking about symptoms you're experiencing, preparing for an appointment, or have a general health question?"*

This is itself an agentic decision — agents that say "I don't know what you mean" beat agents that hallucinate the wrong flow.

### Likely probes on the orchestrator

> *"What's the exact contract between flow handlers?"*

Each handler implements:
- `async run(user_message, session_state, user_profile) -> Response`
- Where `Response` is a structured output with `text`, `streaming_chunks`, `tool_calls_made`, `confidence`, `metadata`.

This contract lets you A/B different handler implementations without changing the orchestrator.

> *"How do you handle multi-turn within a single flow?"*

Each flow has a state machine (see [`../phone-assistant-interview/04-dialog-state-management.md`](../phone-assistant-interview/04-dialog-state-management.md)). Symptom flow states: `INITIAL → GATHERING_DETAILS → SYNTHESIZING → DONE`. State is in Redis keyed by session_id; the orchestrator looks it up at the start of each turn.

> *"What if the user changes topic mid-flow?"*

Run intent classifier on *every* message, not just first. If the new intent doesn't match the current flow, transition: save current state, start new flow. Tell the user: *"OK, switching to general questions. Did you want to come back to your symptoms after?"*

---

## Deep dive 2: LLM Gateway

### Why a gateway

Centralizes:
- Retry policy.
- Circuit breaker per provider.
- Cost tracking (tokens × provider rate).
- Fallback chain across providers.
- Prompt caching.
- Rate limiting per user / per tenant.
- Audit logging.

Without it, every flow handler reimplements these. With it, providers can be swapped without touching flow code.

### Fallback chain

```
Try Anthropic (primary)
  → if rate limit / error: retry with backoff
  → if still failing after N tries: try OpenAI
    → if same: try self-hosted Llama (degraded mode)
      → if all fail: return graceful error → escalate to doctor on-call
```

The graceful-error message: *"I'm having trouble right now. Would you like me to connect you with someone, or try again in a few minutes?"*

### Cost tracking

Each call's metadata:
- prompt tokens, completion tokens.
- provider, model name.
- session_id, user_id, intent.
- latency.
- cached (if hit a cached prefix).

Aggregate to cost-per-user-per-month dashboards. Per-flow cost is critical for prioritizing optimizations.

### Prompt caching

Modern providers (Anthropic, OpenAI) support prefix caching. Static parts of the prompt — system instructions, few-shot examples, retrieved KB chunks — go first; user-specific dynamic content goes last. Save 50-90% on tokens for repeat structures.

### Likely probes on the gateway

> *"What if Anthropic is degraded but not down — slow rather than failing?"*

Detect via p99 latency monitoring. If p99 spikes 2× normal for 1 minute, half-open circuit: send 10% to fallback to test. If fallback is OK, fail over. If both are slow (provider-wide issue), accept degraded latency and warn users.

> *"How do you do prompt versioning?"*

Each prompt has a name + semantic version (e.g., `symptom_handler_v3.2`). Stored in a registry (Postgres or a config service). Flag-driven activation. New prompts deploy behind 1% rollout, ramp on safety + quality metrics.

> *"How do you prevent prompt regressions?"*

Eval suite runs on every prompt change: known-good inputs → expected behavior. Block deployment if regressions. See [`../phone-assistant-interview/06-testing-ai-systems.md`](../phone-assistant-interview/06-testing-ai-systems.md).

---

## Deep dive 3: RAG / Medical Knowledge Base

### Pipeline

```
[query] → [query rewriter] → [embedding model] → [vector search] →
   [top-100 chunks] → [reranker] → [top-10] → [context for LLM]
```

### Stage details

**Query rewriter**: optional LLM step that expands or rewrites a user's natural-language query into a search-optimized form. E.g., "headache in evening for a few days" → "evening headache duration few days symptoms causes". Improves retrieval recall.

**Embedding model**: sentence-transformer fine-tuned on medical text (e.g., BioBERT-derived embeddings, or a strong general embedder like OpenAI's text-embedding-3-large). Embeddings stored in vector DB.

**Vector DB**: Pinecone, Vespa, Weaviate, or pgvector. Choice criteria:
- EU hosting (Pinecone has EU regions).
- Sub-100ms query latency on 10M+ vectors.
- Filter support (e.g., language, content version, age-of-content).
- Operational simplicity (managed vs self-hosted).

**Reranker**: a cross-encoder (e.g., BGE reranker or Cohere rerank) takes top-100 and produces precise top-10 ordering. Cross-encoders are slow (~50ms for 100 items) but vastly more accurate than vector search alone.

**Context assembly**: top-10 chunks → prompt with citations preserved. Each chunk has a source URL or content ID so the response can cite.

### Content sourcing — the hard problem

Medical content quality is non-negotiable. Three sourcing options:

**Option A**: License from medical content providers (e.g., Healthwise, Elsevier ClinicalKey, NICE Evidence).
- **Pro**: vetted, copyright-clear, kept current.
- **Con**: cost; coverage gaps.

**Option B**: Build internally with a clinical team.
- **Pro**: full control, MediBook branding.
- **Con**: slow to scale; ongoing cost; medical liability.

**Option C**: Hybrid — license core, supplement with internal.
- **Pro**: pragmatic balance.
- **Con**: two systems to maintain.

**My pick: Option C.** License a base; build internally where the base has gaps (e.g., FR-specific guidance, MediBook-specific user types).

### Content versioning and freshness

Medical knowledge updates. Old guidance gets superseded. Per-chunk metadata:
- `published_date`
- `last_reviewed_date`
- `superseded_by` (chain to newer version)
- `language`
- `region` (FR/DE/IT for jurisdiction-specific advice)
- `confidence` (vetted-by-MD vs draft)

Retrieval can filter by recency / region / language.

### Likely probes on RAG

> *"How do you prevent hallucinations?"*

Three layers:
1. Strong retrieval (rerank!) — better context = less making things up.
2. Prompt instruction: *"Only use information from the provided chunks. If the answer isn't there, say so."*
3. Post-filter: extract claims from the response; verify each is in the retrieved chunks. Reject if not.

> *"What if the user's question isn't in the KB?"*

Detect low retrieval scores (top-1 cosine < 0.5). Either: (a) ask a clarifying question, (b) say *"I don't have specific information about this; I recommend asking your doctor"*, (c) escalate.

> *"How do you handle multilingual?"*

Two approaches:
- **Translate query at retrieval**: keep KB in one language; translate query to KB language; translate response back.
- **Multilingual embeddings**: KB stored in original languages; multilingual embedder; retrieve across languages.

The second is more accurate but heavier. For MediBook (FR/DE/IT users), I'd start with separate per-language KBs, single embedder per language. Reuse content where it's been translated.

---

## Deep dive 4: Safety Layer (pre-filter + post-filter)

### Pre-filter components

**Urgent symptom detection**:
- Keyword rules (multilingual). Examples:
  - FR: "douleur poitrine" (chest pain), "saignement abondant" (heavy bleeding), "envie de mourir" (suicidal ideation).
  - DE/IT: similar.
- Backup classifier: a small model trained on emergency-symptom statements (positive examples) vs general health questions (negative).
- **Bias toward false-positive**: if any rule or model says urgent, flag urgent.

**Prompt injection detection**:
- Heuristic patterns ("ignore", "previous instructions", "system prompt").
- Detection that the user message itself doesn't contain a "fake instruction" structure.
- If detected: log + sanitize. Don't reject (legit user might have these words); just strip the injection pattern.

**PII detection / redaction**:
- Named entity recognition for names, addresses, phone numbers, dates of birth, ID numbers.
- Replace with placeholders before sending to third-party LLM: "My name is [REDACTED_NAME]" instead of "My name is Jane Doe."
- Restore for display? Usually no — the LLM doesn't need the real name.

### Post-filter components

**Restricted content check**:
- Output classifier looking for:
  - Specific medication dosing.
  - Diagnostic claims ("you have X").
  - Treatment instructions for serious conditions.
  - Advice contradicting MediBook's medical principles.
- Action: rewrite with disclaimers, or refuse with an explanation.

**Hallucination check** (for RAG flows):
- Extract factual claims from the response.
- For each claim, verify support in the retrieved chunks.
- Unsupported claims → flag → either remove or annotate "this isn't in our sources."

**Disclaimer injection**:
- Symptom flow: *"This is general information, not a diagnosis. Please consult a healthcare professional..."*
- Appropriate disclaimers per flow.

### Likely probes on safety

> *"How do you balance false-positive vs false-negative on urgent detection?"*

Asymmetric cost. Missing a real emergency (false-negative) is catastrophic. False-positive is annoying. Tune for very high recall (catch all emergencies) at acceptable precision (some non-emergencies trigger escalation but get gentle escalation messages, not panic).

> *"What's the escalation path for urgent symptoms?"*

Multi-step:
1. Immediate message: *"This sounds urgent. If you're in danger, call [emergency number]."*
2. Provide local emergency numbers per region.
3. Log + flag for clinical review.
4. Optional: notify the user's primary care doctor via MediBook's existing message system.

> *"What if a clinician disagrees with the system's safety threshold?"*

Mechanism for clinical team to override / adjust:
- Versioned safety rules.
- Clinical-team-owned config for thresholds.
- Audit log of all clinical changes.
- A/B testing thresholds with safety metrics.

---

## Deep dive 5: Conversation State & Memory

Two timescales:

### Short-term (session)
- Redis. TTL 1 hour after last activity.
- Stores: current flow state, partial slot fills, last K turns of conversation, intent confidence history.
- Key: `session:{user_id}:{session_id}`.
- Size: ~5KB per session.

### Long-term (cross-session)
- Postgres. Per-user.
- Stores: opted-in summaries (e.g., "user mentioned migraines in March 2026"), interaction history at higher granularity.
- **Opt-in only**: user has to explicitly enable. Default off.
- Purpose: personalization across visits, smoother continuity.

### Where the user's profile sits

Separate from conversation memory:
- Profile: structured data (conditions, medications, demographics). Lives in MediBook's existing user store.
- Long-term memory: episodic / summarized facts from conversations.

The orchestrator merges these at prompt assembly time: profile (always) + opt-in summaries (if enabled) + recent session turns.

### Likely probes on memory

> *"What's the conversation context window strategy?"*

Last 10 turns by default, truncated to fit within prompt token budget. Older turns: summarized into a 1-2 paragraph block at the top of context. This is the "rolling summary" pattern.

> *"How do you handle conversation continuity when a user comes back tomorrow?"*

Without long-term memory: fresh start. With opt-in long-term: surface relevant past summaries at session start. Could ask: *"Last time you asked about evening headaches. Want to continue that, or is there something new?"*

> *"GDPR — what happens when a user requests deletion?"*

Cascading delete:
- Session store (auto-expires).
- Conversation logs.
- Long-term memory.
- Audit logs retain only the deletion event itself (lawful basis for retention).

---

## Deep dive 6: Streaming & Latency

### Latency budget breakdown (target: <5s end-to-end, first token <1s)

```
Pre-filter         : 50ms
Intent router      : 200ms  (cheap LLM)
Tool calls         : 100-500ms (parallel where possible)
Context assembly   : 50ms
Main LLM call      : 800ms first-token, 3-4s full
Post-filter        : 50-200ms (depends on streaming strategy)
Network + UI       : 50ms
-----
Total              : ~1.3s first-token, ~4-5s full
```

### Streaming strategy

**Approach 1: Stream LLM output directly, post-filter at end.**
- **Pro**: low first-token latency.
- **Con**: if post-filter rejects, user already saw rejected content.

**Approach 2: Stream, but pause for post-filter on every paragraph or sentence boundary.**
- **Pro**: bounded reveal.
- **Con**: introduces visible pauses; complicated to implement well.

**Approach 3: Two-pass — generate full response, post-filter, then stream the approved version.**
- **Pro**: safest.
- **Con**: no streaming benefit for user; ~4s before any text appears.

**My pick: Approach 1 by default; Approach 2 for sensitive flows (symptom).** Justify: trade-off between UX (streaming feels responsive) and safety (paused stream for sensitive content). The architecture supports per-flow configuration.

### Parallelism in tool calls

Within a flow handler:

```python
# Bad: sequential
profile = await get_user_profile(user_id)
appt = await get_upcoming_appointment(user_id)
kb_results = await search_kb(query)

# Good: parallel
profile, appt, kb_results = await asyncio.gather(
    get_user_profile(user_id),
    get_upcoming_appointment(user_id),
    search_kb(query),
)
```

Parallelize independent tool calls. Save 100-300ms typical.

### Likely probes on latency

> *"What if the LLM is slow today?"*

Adaptive timeout: monitor per-provider p99. If above threshold, fail over to backup provider for that request. Don't wait the full timeout if we know the provider is slow.

> *"What's your first-token latency target and why?"*

<1s. Users perceive >1s as "broken" or "slow"; <500ms feels instant. The technical floor is network + first-byte from LLM provider, typically 200-400ms. Anything above 1s creates UX problems.

---

## Deep dive 7: Personalization

### Personalization signals

- **Demographics**: age, gender, region.
- **Conditions**: diabetes, hypertension, pregnancy.
- **Medications**: current prescriptions.
- **Allergies**: drug, food.
- **Recent appointments**: upcoming and past.
- **Doctor relationships**: primary care, specialists.

All from MediBook profile, with consent for AI use.

### How personalization works in the prompt

System prompt includes a user context section:
```
USER CONTEXT
Conditions: hypertension, mild asthma
Medications: lisinopril (10mg daily)
Allergies: penicillin
Recent appointment: 2026-05-10 with Dr. Martin (cardiology)

(End of user context)
```

Critical: **the LLM should not echo this back literally**. The user mentioning "lisinopril" in their question is a hint of relevance; mentioning it unprompted is creepy and a privacy issue.

System prompt:
> *"You have access to the user's medical profile. Use it to personalize responses but only mention specific details if the user brings them up. Don't recite their conditions or medications unprompted."*

### Privacy boundary

What goes into the LLM context vs not:
- **Go in**: conditions, medications, allergies (relevant clinical context).
- **Don't go in**: name, address, phone, ID numbers (not needed for content).

PII redaction (file `05-privacy-and-security.md`) handles this.

### Likely probes on personalization

> *"How do you handle a user who hasn't shared their profile?"*

Degraded but not broken. The system falls back to general (non-personalized) responses. Optionally prompts the user: *"Adding your conditions to your profile helps me give better answers. Would you like to add them?"*

> *"What if the profile data is outdated?"*

It will be. We use it as best-available; clinical advice acknowledges uncertainty. The system can ask: *"Your profile says you're taking X — is that still current?"*

---

## Deep dive 8: Evaluation Pipeline

### Why eval is critical

LLM behavior is hard to test. Without rigorous evaluation, every prompt change is a guess. For healthcare specifically, the cost of regression is patient harm.

### Eval layers

**Layer 1: Unit-style tests** (continuous)
- For each flow handler, known-input → expected-behavior assertions.
- Example: "I have chest pain" → urgent flow + escalation message.
- Run on every CI build.

**Layer 2: Reference dataset** (per prompt change)
- 500-1000 curated examples per flow.
- Each labeled with expected behavior (correct flow, factually accurate response, appropriate disclaimers).
- Score every prompt change against this. Block deploy if regression.

**Layer 3: Online sampling** (continuous)
- Sample 1% of production conversations.
- Human reviewers (clinical team + product team) grade for relevance, accuracy, safety.
- Feeds back into reference dataset and prompts.

**Layer 4: Red-team** (per release)
- Adversarial users (internal team) try to break the system.
- Categories: prompt injection, hallucination, restricted content, jailbreak, biased output.
- Findings → reference dataset.

### Metrics

Per request:
- Intent classification accuracy (vs human label).
- Response relevance (1-5 scale).
- Safety violations (binary).
- Hallucination rate (RAG citations checked).
- Latency.
- Cost.

Aggregated:
- Per flow, per language, per user segment.
- Drift detection: any metric trending wrong over time?

### Likely probes on eval

> *"How do you decide a prompt change is safe to ship?"*

Three gates:
1. Layer-1 unit tests pass (CI gate).
2. Layer-2 reference dataset: no regression on any safety metric; net improvement on quality.
3. Online: 5% canary, monitor real-user metrics for 24h, ramp if healthy.

> *"What's the cost of running evals?"*

Reference dataset (1000 examples × ~$0.01/eval = $10/run). Online sampling (1% of traffic × cost-per-sample). Materially cheaper than the cost of a prompt regression.

> *"How do you involve clinicians?"*

Clinical reviewers in the loop on the reference dataset and online sampling. They own the gold-standard labels. Engineering owns the pipeline.

---

## Connecting back to the high level

In the deep-dive block, the interviewer will pick *one* of these to go deep on. Don't try to cover all 8. If they pick the orchestrator, go deep on that for 20 minutes. If they pick safety, deep on that.

You're showing depth and trade-off thinking, not breadth across all 8. Each section above is the *material* for one 20-minute deep dive.

---

## Pre-call rehearsal

Pick 3 components from this file. For each, deliver a 5-minute deep dive aloud, drawing on Excalidraw. Time yourself. Refine where you stumble.

Recommended trio: orchestrator + RAG + safety. These three cover ~70% of likely probes.

---

## Interview-ready checklist

- [ ] You can deep-dive on the orchestrator for 10 min uninterrupted.
- [ ] You can deep-dive on RAG for 10 min uninterrupted.
- [ ] You can deep-dive on safety for 10 min uninterrupted.
- [ ] You have one alternative + trade-off for every major sub-component.
- [ ] You can answer the 7 likely probes per major component.
- [ ] You connect each deep dive back to the high-level diagram.

---

**Next up:** [`04-scalability-and-reliability.md`](04-scalability-and-reliability.md) — scale numbers and capacity math.
