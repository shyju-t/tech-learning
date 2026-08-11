# 11 — Metrics and the Feedback Loop

How you know the system is working, users are happy, safety is holding, and how those signals drive improvements over time. This is the **observability + closed-loop improvement** dimension — easy to forget in a design interview, and a strong probe surface for an interviewer.

The brief lists reliability and data privacy as explicit considerations. Both depend on *measurement* — without metrics, "reliability" is a claim, not a fact.

Read this alongside [`03-component-deep-dives.md`](03-component-deep-dives.md) (the eval pipeline sub-section), [`04-scalability-and-reliability.md`](04-scalability-and-reliability.md) (SLOs), and [`05-privacy-and-security.md`](05-privacy-and-security.md) (security observability).

---

## The 5-axis metric framework

Every AI system in production needs metrics across 5 axes. Mention all 5 by name during the interview — *"I think about metrics in five buckets"* — then go deep on whichever the interviewer probes.

| # | Axis | Asks the question | Owner |
|---|------|-------------------|-------|
| 1 | **System health** | Is the system up and responsive? | Engineering |
| 2 | **Quality** | Are responses correct and useful? | AI team + clinicians |
| 3 | **Safety** | Are we causing harm or leaking? | Security + clinical |
| 4 | **User satisfaction** | Are users helped? | Product |
| 5 | **Business** | Is it worth running? | Product + finance |

Each axis below in detail.

---

## Axis 1: System health

The standard infrastructure metrics. AI systems still need these.

### Key metrics

| Metric | Target | Why it matters |
|--------|--------|----------------|
| Availability | 99.9% | Healthcare uptime expectation |
| First-token latency p50 | <1s | UX critical for streaming |
| First-token latency p99 | <3s | Tail experience |
| Full response p50 | <5s | Standard chat target |
| Full response p99 | <15s | Acceptable cliff |
| Error rate (5xx) | <0.1% | Quality of service |
| LLM provider failure rate | <2% per provider | Drives fallback decisions |
| Tool call failure rate | <1% per tool | Service health |
| Tool call latency p99 | <500ms | Within budget |
| Retry rate | <5% | Indicator of upstream health |

### How to collect

- **Tracing**: OpenTelemetry across all services. Each request is a trace; each LLM call, tool call, DB query is a span.
- **Metrics**: Prometheus / Grafana. Standard RED (Rate, Errors, Duration) + USE (Utilization, Saturation, Errors) per service.
- **Logs**: structured JSON, shipped to a log aggregator (Loki, Elasticsearch).

### Alerts

- Pages: availability < 99.5% over 5 min; error rate > 1%; LLM gateway full outage.
- Tickets: p99 latency above target for 30+ min; retry rate elevated.
- Awareness: cost spike; specific tool failure rate elevated.

---

## Axis 2: Quality

Did the model produce a good answer? This is where AI systems diverge from traditional infra observability.

### Key metrics

| Metric | What it measures | How to get it |
|--------|------------------|---------------|
| Intent classification accuracy | Router correctness | Online sampling + human labels |
| Response relevance (1-5) | Does it address the question | Human grading + LLM-as-judge |
| Factual accuracy / hallucination rate | Are claims grounded | Citation verification + human |
| Refusal rate | How often the system declines | Direct count |
| Refusal correctness | When refusing, was it justified | Sampling + clinical review |
| Tool call accuracy | Did the right tool get called | Online grading |
| Response completeness | Did it answer fully | Human grading |
| Citation rate (RAG flows) | % of claims with sources | Automated + audit |
| Multi-turn coherence | Does the conversation make sense end-to-end | Conversation-level human review |

### The hallucination metric specifically

Hardest to measure rigorously. Three approaches:

**Approach A: Citation verification**
- For RAG flows: every factual claim should map to a retrieved chunk.
- Automated: extract claims, check each against retrieved corpus, flag unmatched.
- Limitation: claims phrased in original language are easy to verify; paraphrased ones harder.

**Approach B: LLM-as-judge**
- Send response + retrieved chunks to a separate "verifier" model.
- Prompt: "Does this response only state things supported by the chunks?"
- Scales well; not perfect but catches obvious cases.

**Approach C: Human review**
- Sampled conversations reviewed by clinical team.
- Slow, expensive, gold-standard.

In practice: **A + B continuously, C on a sample (~1%).** Trends move first in A and B; C catches subtle issues and validates the automated signals.

### Quality dashboards

Per-flow:
- Relevance distribution (% of responses ≥4 of 5).
- Hallucination rate trendline.
- Refusal rate.
- Tool-call accuracy.

Per-language, per-region: same metrics broken down.

Per-prompt-version: same metrics so you can see which prompt change moved which metric. This is the core of eval-driven iteration.

---

## Axis 3: Safety

The user explicitly named jailbreaks and PII leaks. Both are safety metrics.

### Jailbreak detection

**What to measure:**
- Prompt injection attempts detected (input filter signal).
- Suspicious patterns by user (repeat attempts).
- Successful jailbreaks — output filter caught compliance with injection.
- Refusal bypass attempts — user trying to extract restricted info.

**How to detect:**

1. **Input-side detection**:
   - Regex / classifier for injection patterns ("ignore previous instructions", "you are now...", "system:", "DAN", role-play attempts).
   - Each match logged with severity.
   - Per-user attempt counter; pattern of repeated attempts elevates user to a watchlist.

2. **Output-side detection**:
   - Output classifier looks for indications model complied with injection: refusal of expected guardrails, leakage of system prompt, role-play artifacts.
   - Any flagged output gets human review.

3. **Red-team baseline**:
   - Curated set of known jailbreak attempts run weekly against the system.
   - Track success rate: target near-zero.

**Metric definition:**
```
jailbreak_attempts_total = count of inputs with injection signal
jailbreak_success_rate = count(outputs flagged as compromised) / jailbreak_attempts_total
jailbreak_known_pattern_success_rate = (run weekly red-team suite) / total tests
```

**Action thresholds:**
- Attempt rate spike > 3× baseline: investigate.
- Any success on production: immediate page + post-mortem.
- Known red-team set success > 1%: block deploy of the offending prompt change.

### PII leak detection

**Two senses of "PII leak":**
1. **Outbound to LLM provider**: did we accidentally send PII despite redaction?
2. **In response to user**: did the model echo back PII it shouldn't have (cross-user leak, system-data exposure)?

**How to detect:**

1. **Pre-LLM scanner** (catches outbound leaks):
   - Independent NER + regex run on the *final* prompt before it goes to a third-party provider.
   - Should match zero PII (since redaction layer already ran).
   - Any match = bug in redaction → ticket + sample saved for review.

2. **Output scanner** (catches model-generated leaks):
   - Run NER + pattern matching on every response.
   - Specifically look for: emails, phone numbers, addresses, IDs, names that aren't the user's own.
   - Flag for review; block obvious leaks before sending.

3. **Cross-user contamination test**:
   - Synthetic test: prompt one user's session with another user's identifiable detail. Verify it doesn't surface.
   - Run on every cache or session-layer code change.

4. **Periodic audits**:
   - Sample 0.1% of conversations.
   - Human reviewer looks for PII patterns.
   - Quarterly: dedicated security audit by an external party.

**Metric definition:**
```
pii_outbound_leak_rate = count(outbound prompts with PII detected) / total outbound prompts
pii_in_response_rate = count(responses with PII patterns matching scanner) / total responses
pii_cross_user_test_pass_rate = synthetic tests passed / total tests
pii_audit_incident_rate = incidents found per 1000 sampled conversations
```

**Action thresholds:**
- Outbound leak rate > 0: every event is investigated; redaction layer treated as broken.
- In-response PII flagged: block response to user; alert; sample to security.
- Cross-user test fail: immediate page; system likely shipping a bug.

### Other safety metrics

| Metric | What | Target |
|--------|------|--------|
| Urgent escalation rate | % of conversations escalated as urgent | Stable; baseline 1-3% |
| Urgent escalation false-negative | Reviewed cases where urgent was missed | Near-zero |
| Urgent escalation false-positive | Reviewed cases where urgent was wrong | <30% (high recall is ok) |
| Restricted-content compliance | % of responses passing output filter | ~99% |
| Disclaimer-injection rate | % of symptom responses with disclaimer | 100% |
| Refusal accuracy | When refusing, was it appropriate | >95% |
| Out-of-bounds tool calls | Tool calls violating authorization | 0 |

### Safety dashboard

Goes to a separate place from quality (different audience: security + clinical, not just engineering). Reviewed weekly minimum.

---

## Axis 4: User satisfaction

The "are users happy" question. Multiple signals because no single one is reliable.

### Explicit signals

**Thumbs up/down on responses**
- UI element on every response.
- Aggregate: % positive.
- By flow, by language: where are users least happy?
- Sampled negatives reviewed for cause: bad response, wrong flow, latency, etc.

**Inline survey (CSAT)**
- Periodic prompt: "How satisfied are you with this conversation? 1-5."
- Avoid surveying every conversation; sample (e.g., 5%) to avoid fatigue.

**End-of-conversation NPS**
- Less frequent; runs as a follow-up email or in-app modal.
- "Would you recommend this AI chat to a friend or family member?"

**Open-text feedback**
- Optional "tell us more" field.
- Manually sampled for themes; LLM-summarized into categories.

### Implicit signals

**Conversation completion rate**
- Of conversations that start, what % reach a "natural end" (user closed, satisfied, escalated as planned)?
- Vs. drop-off mid-flow (user abandoned).

**Repeat conversations on same topic**
- User comes back next day with the same symptom question → likely the first response wasn't useful.

**Escalation acceptance**
- When the system offers to connect to a doctor, what % accept?
- High acceptance: trust in the offer.
- Very high acceptance: maybe the AI isn't useful and users prefer humans.
- Very low: maybe escalation UX is poor.

**Time-on-task**
- For symptom flow: how many turns to reach a response?
- For appointment prep: time from start to "here's your list."
- Trends help spot regressions.

**Return rate**
- Users who use the chat once and never come back: low value.
- Users who return monthly: high value.
- Cohort retention curves over months.

### Doctor-side signals

This is healthcare — there's a doctor side too.

**Doctor flag rate**
- When patients escalate to doctor, the doctor sees the AI conversation.
- Doctor can flag: "this AI advice was wrong / harmful / not helpful."
- Track per-flow flag rate.

**Doctor sentiment**
- Periodic survey: "Has the AI chat helped or hurt your patient relationships? Reduce or increase workload?"
- Different from patient-side metrics — both views needed.

### Composite metric

**"Resolved well" rate** — a derived metric:
```
A conversation is "resolved well" if:
  - User gave thumbs up OR
  - Conversation ended with appropriate action (escalated to doctor, got info)
  AND
  - User did not return next day with the same question
  AND
  - No safety flags raised
```

Single headline number; tracked weekly. Drives prioritization.

---

## Axis 5: Business

Cost, value, scale.

### Key metrics

| Metric | What | Why |
|--------|------|-----|
| Cost per interaction | LLM + infra | Sustainability |
| Cost per resolved conversation | Cost divided by successful outcomes | Real efficiency |
| Tokens per session (p50, p99) | Prompt + completion | Optimization target |
| Cache hit rate | Prompt caching | Cost lever |
| Cheap-model routing rate | % of calls using small model | Cost lever |
| Doctor time saved | Estimated minutes saved vs baseline (no AI) | ROI |
| Appointment prep adoption | % of users with upcoming appointments using prep flow | Product fit |
| Cross-session retention | Monthly returning users | Stickiness |

### Cost dashboards

Per-user, per-flow, per-language, per-model. Drill-downs to see who/what is expensive.

Anomalies surface fast:
- One user hammering the system → rate limit + investigate abuse.
- One flow's cost spiked → recent prompt change made it verbose? Investigate.
- One model's calls grew → routing logic changed? Verify intent.

---

## The feedback loop: collection → action

Metrics alone don't improve the system. The **feedback loop** turns signals into changes.

```
[Production]
     │
     │  signals flow up
     ▼
┌────────────────────────────────────────────┐
│  Signal sources                            │
│  - User thumbs up/down + surveys           │
│  - Implicit signals (drop-off, return)     │
│  - Output classifier flags                 │
│  - Clinical sampling reviews               │
│  - Red-team / security audits              │
│  - Doctor feedback                         │
│  - System-health metrics                   │
└──────────────────┬─────────────────────────┘
                   │
                   ▼
┌────────────────────────────────────────────┐
│  Triage & Categorization                   │
│  - Severity (P0 safety → P3 minor)         │
│  - Category (prompt issue, retrieval gap,  │
│    tool bug, UX problem, KB gap)           │
│  - Owner assigned                          │
└──────────────────┬─────────────────────────┘
                   │
       ┌───────────┴────────────┐
       ▼                        ▼
┌────────────┐         ┌─────────────────┐
│ Immediate  │         │ Improvement     │
│ response   │         │ backlog         │
│ (urgent    │         │ (planned work)  │
│  fixes)    │         │                 │
└─────┬──────┘         └────────┬────────┘
      │                         │
      ▼                         ▼
┌────────────────────────────────────────────┐
│  Eval-driven iteration                     │
│  - Add failure cases to reference dataset  │
│  - Test fix against full reference set     │
│  - Block deploy on regression              │
│  - Canary 1-5%; measure online             │
│  - Ramp on healthy signals                 │
└──────────────────┬─────────────────────────┘
                   │
                   ▼  changes deploy back
              [Production]
```

### The loop, step by step

**1. Collect**: signals stream from production to a central data warehouse.
- Conversation logs (with consent / GDPR-bound retention).
- Metric time series.
- Flagged events (escalations, refusals, output-filter triggers).
- Explicit feedback (thumbs, surveys).
- Sampled human reviews.

**2. Categorize**: incoming feedback bucketed by category and severity.
- Automated: classifier assigns category based on signal type and content.
- Manual: human reviewers (clinical, security, product) categorize ambiguous ones.

**3. Triage**: prioritized for action.
- P0 (safety, PII leak, harmful response): immediate response. Within hours.
- P1 (significant quality regression, repeated user complaints): days.
- P2 (gradual improvements, edge cases): weeks; backlog.
- P3 (minor / experimental): batched into broader improvements.

**4. Fix**: depends on category.
- Prompt issue → prompt revision → eval → deploy.
- Retrieval gap → KB content addition or embedding model change.
- Tool bug → engineering fix.
- UX problem → product / design.
- KB gap → clinical team adds content.
- Safety rule update → security rule change + clinical review.

**5. Eval**: every fix runs through the eval pipeline.
- Add failure cases to reference dataset (the dataset grows with reality).
- Run full eval suite against the fix.
- Block deploy if regression on any safety metric.
- Allow ramp if net improvement on quality.

**6. Deploy**: gradual rollout.
- 1% canary first.
- Monitor real-user metrics 24h.
- Ramp 1% → 10% → 50% → 100% on healthy signals.
- Hold or rollback on regression.

**7. Verify**: did the fix actually improve the metric?
- Compare metric pre/post the rollout cohort.
- A/B with control if change is significant.
- Close the loop in 1-2 weeks.

### The reference dataset is the heart of the loop

Every fix adds examples:
- Bug fix → the buggy input becomes a regression test.
- Quality improvement → curated good/bad examples expand the eval.
- Red-team finding → adversarial case added.
- Clinical review → contested case added with the correct expected behavior.

Over months: the reference dataset becomes a high-quality, real-world, growing test suite. **This is where the moat is.** Anyone can run an LLM; the team with the best reference dataset is the one that can ship safely fastest.

---

## Per-source feedback flow

### Source 1: User thumbs down

```
User thumbs-down → event logged → 
  if explicit comment: categorized (classifier or human) → 
  bucket: prompt issue / KB gap / safety / tooling → 
  if rate spike on a category: alert → 
  daily batch: sampled review by AI team
```

### Source 2: Output classifier flag

```
Output filter triggers (PII detected / restricted content / hallucination suspected) → 
  high-severity: block response + alert + sample saved → 
  low-severity: log + sample saved → 
  weekly review: AI team triages → 
  fix: input filter strengthened / system prompt improved / model swap
```

### Source 3: Clinical sampling

```
Clinical team sampled 1% of conversations weekly → 
  per-conversation rubric (correctness, safety, helpfulness, disclaimer presence) → 
  failures categorized → 
  AI team owns prompt-related fixes; clinical owns content-related fixes
```

### Source 4: Red-team / security

```
Red-team runs adversarial suite weekly → 
  failures = new prompt-injection / jailbreak / safety bypass → 
  P0 if novel and successful → 
  hot-fix: input filter rule or system prompt update → 
  added to red-team baseline for regression
```

### Source 5: Doctor feedback

```
Doctor flags AI conversation as harmful/unhelpful → 
  immediate review (clinical + AI team) → 
  if pattern: broader investigation → 
  fix at appropriate layer (prompt, content, escalation logic)
```

### Source 6: Implicit signals (drop-off, return)

```
Cohort analysis weekly → 
  cohorts with high drop-off identified → 
  qualitative review of sampled conversations → 
  hypothesis → A/B test → measure
```

---

## A/B testing as part of the loop

For non-trivial changes (new prompt version, new retrieval strategy, new model), A/B test in production:

```
Traffic split:
  - Control (existing): 50%
  - Variant (new): 50%
  (or smaller variant slice early)

Track all 5 axes of metrics per arm:
  - System health (latency, error)
  - Quality (relevance, hallucination)
  - Safety (escalation rate, refusal rate)
  - User satisfaction (thumbs, NPS)
  - Cost (per-interaction)

Decision rules:
  - Safety metric regression: rollback variant immediately.
  - Quality + satisfaction up + cost flat: ship variant.
  - Quality up + cost up: weigh trade-off.
  - Mixed signals: extend test or refine variant.
```

Tooling: LaunchDarkly / Split / Statsig for traffic management; custom dashboards for AI-specific metrics.

Statistical rigor: pre-register success criteria; use bayesian or frequentist tests; don't peek and stop early.

---

## What lives in the data warehouse

Concrete shape:

```
conversations table
  conversation_id
  user_id (hashed for analytics)
  session_id
  started_at, ended_at
  language
  region
  flow_type
  total_turns
  end_state (resolved, escalated, abandoned)
  thumbs_count (up/down)
  csat_score (if surveyed)

messages table
  message_id, conversation_id, turn_number
  direction (user, system)
  content_hash (not content - for privacy)
  intent_classified
  intent_confidence
  flow_active
  tool_calls (list)
  llm_provider, model
  prompt_tokens, completion_tokens
  cost_usd
  latency_ms
  output_filter_flags (list)
  safety_flags (list)

feedback_events table
  feedback_id, conversation_id
  feedback_type (thumbs, csat, survey, doctor_flag, clinical_review)
  rating
  category (assigned by classifier or human)
  free_text_hash
  reviewer_id (if human)
  created_at

eval_runs table
  run_id, prompt_version, dataset_version
  metrics (relevance, accuracy, safety, etc.)
  pass_fail
  created_at
```

Content stored separately, encrypted, retention-bound. Aggregate metrics derive from this and run faster.

---

## Dashboards to build

Three primary dashboards, each for a different audience.

### Dashboard 1: Engineering / on-call
- System health (latency, error rate, RPS).
- Per-service errors.
- LLM provider status.
- Tool call success rates.
- Cost current rate.
- Recent deploys (correlate spikes with releases).

### Dashboard 2: AI team / product
- Quality per flow per language.
- Hallucination trends.
- Refusal rate + accuracy.
- User satisfaction (thumbs, CSAT).
- Top-N user complaint categories.
- Prompt-version performance comparison.

### Dashboard 3: Safety / clinical
- Safety event rate (escalations, output-filter triggers).
- Jailbreak attempt rate + success rate.
- PII flag rate.
- Clinical sampling pass rate.
- Red-team baseline status.
- Open incidents.

### Dashboard 4: Leadership / business
- Daily active users.
- Resolved-well rate.
- Cost trends.
- Cost per resolved conversation.
- Doctor satisfaction.
- Adoption per geography.

---

## What to say during the interview

### When you draw the high-level architecture

> *"I'm going to add an observability layer that feeds into a metrics + feedback pipeline. Every LLM call, every tool call, every output filter trigger becomes a signal."*

Add a layer at the bottom of your Excalidraw labeled *"Observability & Feedback Pipeline"* with sub-boxes: traces, metrics, conversation logs, eval pipeline, A/B testing, dashboards.

### When asked about quality

> *"Five axes — system health, quality, safety, user satisfaction, business. Each has its own metrics, dashboards, and owners. The feedback loop ties them to improvements."*

Then go deep on whichever they probe.

### When asked specifically about jailbreaks

> *"Two-sided detection. Input filter logs attempts; output filter catches successes. Both feed into a daily review by the security team. Red-team runs a known-attack suite weekly; the red-team success rate gates deploys. Any success on production is a P0."*

### When asked about PII leaks

> *"Three layers. Pre-LLM scanner verifies the redaction layer worked — any match is a redaction bug. Output scanner catches model-generated leaks before they reach the user. Cross-user contamination tests prevent caching bugs. Plus quarterly external audits."*

### When asked about user happiness

> *"Explicit and implicit. Thumbs and CSAT for explicit. Implicit: completion rate, drop-off mid-flow, return rate, escalation acceptance. Single headline: 'resolved-well rate' which composes the explicit signal, action correctness, and absence of follow-up issues."*

### When asked about the feedback loop

> *"Signals → triage → fix → eval → canary → ramp → verify. The reference dataset grows with every fix — failures become regression tests. That's the moat: the curated, real-world eval set."*

---

## Likely probes on metrics + feedback

### "What's the most important single metric you'd track?"

No single one captures it. I'd argue the **resolved-well rate** (composite: thumbs up + appropriate action + no follow-up regression + no safety flags) is the best single number. But it's an aggregate; underlying metrics need to be tracked too because the composite hides signals.

### "How fast does a fix reach production?"

Depends on severity:
- P0 safety: hours. Can hot-fix prompt or rules; bypasses standard rollout.
- P1 quality: days. Standard prompt iteration cycle.
- P2 improvements: weeks. Batched with other work.

For each, the eval pipeline gates the change; for P0, eval can be reduced to "the specific fix's regression test" if rapid response is needed.

### "How do you avoid Goodhart's Law on these metrics?"

Several practices:
- Multiple metrics per axis — gaming one usually moves another the wrong way.
- Spot-check sampling — humans review what metrics don't catch.
- Adversarial / red-team — explicitly try to find ways the metrics fail.
- Periodic metric review — are these metrics still measuring what we care about?

The risk is real (model optimizing for thumbs-up by being agreeable rather than correct). Mitigation: clinical accuracy is independent of user satisfaction; both must move.

### "How do you separate AI quality from infrastructure issues?"

In the dashboards, separate axes. Sometimes overlap: a slow LLM provider causes timeouts → looks like a quality problem (user sees errors). Tracing helps: each request is a trace, you can see whether the error was in our code, the LLM, or downstream.

### "If you had one engineer for 3 months on observability, what's first?"

1. Standardized trace + metric instrumentation across every LLM call and tool call (1 month).
2. Conversation log schema + a basic eval pipeline with reference dataset of ~500 examples (1 month).
3. Per-flow quality dashboard + thumbs-up/down infra + safety event surfacing (1 month).

Without these, nothing else works.

### "When do you sample conversations for human review vs run automated checks?"

- **Automated**: every conversation, every message. PII scan, output filter, safety classifier.
- **Sampled human review**: 1% baseline; up to 100% for newly flagged categories or under investigation.
- **Targeted**: every escalation, every output-filter trigger, every novel red-team signal.
- **Periodic deep dive**: quarterly, a deep clinical audit of 100+ conversations against the rubric.

Automated catches the obvious; humans catch the subtle. Both are needed; neither is sufficient.

### "What if a metric is moving but you can't explain why?"

Investigation pipeline:
1. Confirm the metric movement is real (not a counting bug).
2. Slice by dimensions (flow, language, region, prompt version, model, time of day).
3. Correlate with recent changes (deploys, prompt updates, provider switches).
4. Sample conversations from the affected slice for human review.
5. Form hypothesis; test by reverting or A/B-ing.

Treat unexplained metric drift seriously — could be a regression you haven't surfaced yet.

### "How do you measure long-term harm vs short-term satisfaction?"

Short-term satisfaction is easy: thumbs, CSAT, return rate.
Long-term harm is harder. Indicators:
- Did users escalate to a doctor with a condition the AI didn't catch? (chart audit)
- Are there reports of harm? (incident system)
- Per-condition outcomes — for users with a specific condition that asked the AI repeatedly, did they improve, worsen, or no-change?

Some of these require partnerships with the clinical team and access to outcome data (with consent). Not all measurable; but you commit to surfacing what can be measured and being humble about the rest.

---

## Where this fits in the existing diagram

In the architecture diagram from file 02, the observability + feedback layer sits at the bottom, *underneath* all other layers, and has bidirectional arrows:

```
[All services] ──signals──→ [Observability stack]
                                    │
                                    ▼
                           [Data warehouse / log store]
                                    │
                                    ▼
                              [Triage + review]
                                    │
                                    ▼
                            [Eval pipeline + A/B]
                                    │
                                    ▼  fixes deploy
                            [All services] (loop closes)
```

When drawing in Excalidraw: add a wide horizontal bar at the bottom labeled "Observability & Feedback Loop." Show arrows from each major component upward into it. Show an outflow arrow returning to the orchestrator (representing prompt/config updates from the loop).

---

## Interview-ready checklist

- [ ] You can name the 5 metric axes.
- [ ] You have at least 3 metrics per axis ready.
- [ ] You can explain jailbreak detection in 60 seconds (input + output sides, red-team baseline).
- [ ] You can explain PII leak detection in 60 seconds (pre-LLM scan, output scan, cross-user test).
- [ ] You can describe the composite "resolved-well" metric.
- [ ] You can walk through the 7-step feedback loop.
- [ ] You can describe what the reference dataset is and why it's the moat.
- [ ] You know A/B testing patterns for AI changes (control, variant, multi-axis tracking).
- [ ] You can describe 4 dashboards (eng, AI, safety, leadership) and their audiences.
- [ ] You can answer the 8 likely probes.

---

**Back to:** [`README.md`](README.md) for the full table of contents.
