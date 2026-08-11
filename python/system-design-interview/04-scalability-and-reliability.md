# 04 — Scalability and Reliability

For the **10-minute scalability/security block** (and any deep-dive on scale). Numbers first; architecture second. The brief specifies *"tens of millions of users"* — translate that into concrete capacity.

---

## Capacity math (back-of-envelope)

Start with assumptions you can defend. Stating them out loud is the senior move.

### Top-level numbers

- **Registered users**: 50M (tens of millions, the brief).
- **DAU**: ~5% → 2.5M.
- **Sessions per DAU**: average 1.5 (most have 1, some come back).
- **Daily sessions**: 3.75M.
- **Messages per session**: average 5 (with multi-turn).
- **Daily messages**: ~19M.

### Per-second math

- **Average QPS**: 19M / 86400s = ~220 RPS sustained.
- **Peak QPS**: 5× average for tens-of-millions consumer traffic = ~1100 RPS peak.
- **Long-tail peak**: launch / news event / flu season → 2x peak = ~2200 RPS for short spikes.

**Design target: handle 2500 RPS comfortably; degrade gracefully above.**

### Token math (LLM cost driver)

Per message:
- Prompt tokens: ~2000 (system prompt + user profile + RAG context + history + user message).
- Completion tokens: ~400 (response length).

Daily:
- Prompt: 19M × 2000 = 38B prompt tokens.
- Completion: 19M × 400 = 7.6B completion tokens.

At Anthropic Claude Sonnet rates ($3/M prompt, $15/M completion):
- Daily LLM cost: 38B × $3/M + 7.6B × $15/M = $114K + $114K = **~$228K/day** = **~$83M/year**.

That's high. Optimizations to mention:
- **Prompt caching** (cuts repeated prefix tokens 90%): ~$50M/year savings.
- **Cheaper model for simple intents** (Haiku for router + general FAQ): another ~$15M/year.
- **Aggressive caching for common queries**: ~$10M/year.

Realistic target: **~$10-30M/year LLM cost** with optimizations. Reasonable for a feature with tens of millions of users.

This is the kind of number the interviewer wants. Imprecise is fine; *they want to see you doing the math*.

### Storage math

- **Session store (Redis)**: 2.5M DAU × ~10KB/session × 1h retention = ~25GB hot. Tiny.
- **Conversation logs**: 19M messages × ~5KB compressed × 30-day retention = ~3TB. Manageable.
- **Audit logs**: similar scale + cold storage. ~3TB / month → ~36TB/year. S3 Glacier appropriate.
- **Vector DB (Medical KB)**: ~100K chunks × 1024 dim × 4 bytes = ~400MB. Trivial.
- **User profile**: existing, not new growth.

Total new storage: ~50-100TB across hot + cold. Standard enterprise scale.

---

## Sizing the services

### Chat API tier

- Each pod handles ~50 concurrent SSE connections (limited by tail latency, not throughput).
- At 2500 RPS peak with average session of 30s: ~75K concurrent connections.
- Pods: 75K / 50 = ~1500 pods. Probably 2000 for headroom + multi-region.

That's a lot. Real numbers vary; tune by load testing.

### Orchestrator tier

- CPU-light, mostly I/O wait on LLM/tool calls.
- ~200 concurrent in-flight requests per pod.
- 2500 RPS × avg 4s wall-clock = 10K concurrent → ~50 pods.

### LLM Gateway

- Network-bound; tiny CPU.
- ~500 in-flight per pod.
- 2500 RPS × 3s LLM time = 7500 concurrent → ~15 pods + redundancy.

### Vector DB

- For 100K chunks: any managed offering handles 1000+ QPS easily.
- For 10M chunks (richer KB): more careful sizing needed; consider sharded Vespa or Pinecone enterprise.

### Redis (session store)

- 25GB working set fits in one node, but for HA: cluster mode with 6 nodes (3 primary + 3 replica). Standard.

### Postgres (conversation logs)

- ~3TB rolling, partitioned by date.
- Read pattern: rare (compliance lookups). Write pattern: high (every message).
- Sized: 1-2 large primary + replicas, partitioned weekly.

---

## Multi-region

### Why

- **Latency**: French users on US-east infrastructure = 100+ ms RTT. Bad.
- **Regulatory**: French health data should stay in EU; German data in EU (often DE specifically).
- **Reliability**: blast radius — one region down ≠ whole service down.

### Topology

```
        EU-West-3 (Paris)        EU-Central-1 (Frankfurt)
        ┌──────────────────┐    ┌──────────────────┐
        │ Chat API (active)│    │ Chat API (active)│
        │ Orchestrator     │    │ Orchestrator     │
        │ Redis (regional) │    │ Redis (regional) │
        │ Local cache (KB) │    │ Local cache (KB) │
        └────────┬─────────┘    └────────┬─────────┘
                 │                        │
                 └──────── async ─────────┘
                 │                        │
                 ▼                        ▼
        ┌──────────────────┐    ┌──────────────────┐
        │ Postgres replica │ ←→ │ Postgres primary │
        │ (Paris readonly) │    │ (Frankfurt)      │
        │ (consider Aurora │    │                  │
        │  multi-region)   │    │                  │
        └──────────────────┘    └──────────────────┘
```

**Active-active for chat traffic; primary-replica for the canonical log store.**

Critical decision: where the LLM provider call goes. Anthropic has EU presence; OpenAI's EU offering matters too. Route LLM calls to EU endpoints to avoid trans-Atlantic hops.

### Data residency

- French user → Paris region → French data stays in Paris.
- German user → Frankfurt region.
- Italian user → typically Frankfurt or Milan.

Implementation: user's `home_region` field; routing layer pins them to that region. Cross-region failover is degraded mode only (e.g., during regional outage).

---

## Reliability patterns

### Pattern 1: Circuit breakers

For every external dependency (LLM providers, tool services, vector DB):

```python
# Conceptual
if recent_failures > threshold:
    open_circuit()
    return fallback_response()
else:
    try:
        result = await dependency_call()
        record_success()
        return result
    except Exception:
        record_failure()
        return fallback_response()
```

Trip open after N consecutive failures (e.g., 5). Half-open after a cooldown (30s). Each call in half-open tests if the service recovered.

### Pattern 2: Bulkheads

Different flow types get separate compute pools. Symptom flow's LLM calls don't share a connection pool with general-flow's calls. A spike in one doesn't drown out the other.

### Pattern 3: Graceful degradation

Tiered fallbacks. From best to worst:
1. Primary LLM, full RAG, full personalization.
2. Backup LLM, full RAG.
3. Cached response if available for common query.
4. Static response: "I can't help right now — let me connect you with someone."
5. Hard error.

Most outages should be invisible to users. They should land at level 2 or 3 — slower or less personalized but still useful.

### Pattern 4: Idempotency

User retries are common. Each message should be idempotent:
- Client sends with a unique `request_id`.
- Server checks: have I processed this `request_id`? If yes, return cached response. If no, process.
- TTL on the cache: 5 minutes.

Without this, network blips cause double-charges (LLM cost, doctor escalation, etc.).

### Pattern 5: Backpressure

If we're overloaded:
- Reject new sessions at the gateway (429).
- Drain existing.
- Once load drops, resume.
- Better to refuse than to provide a poor experience to all.

Surface to users: *"We're experiencing high demand right now. Try again in a few minutes, or message your doctor directly."*

### Pattern 6: Async escalation

Escalation to doctor isn't synchronous. Write to a queue (e.g., RabbitMQ, Kafka); doctor-comms system reads. If the queue is unavailable, fall back to writing to S3 (durable); a reconciliation job replays.

This decouples the chat system's availability from the doctor escalation system's.

---

## SLO targets

What's reasonable to target:

| Metric | Target | Notes |
|--------|--------|-------|
| Availability | 99.9% (8.7h/yr downtime budget) | Higher for safety-critical paths (urgent escalation) |
| First-token latency p50 | <1s | UX-critical |
| First-token latency p99 | <3s | Tail experience |
| Full response p50 | <5s | |
| Full response p99 | <15s | Acceptable cliff |
| Escalation latency | <2s for urgent-flag → human queue | Safety |
| Hallucination rate | <2% (per eval pipeline) | Quality |
| Refusal rate | <5% | Quality |
| Cost per interaction | <$0.05 | Business |

These are starting points; tune to actual product expectations.

---

## Rollout strategy

### Phase 1: Internal alpha
- 100 MediBook employees (volunteer).
- All three flows enabled, low traffic.
- Daily review of conversations by clinical team.
- 1-2 weeks.

### Phase 2: External beta
- 1% of users in one country (France first — primary market).
- Feature flag gated.
- Monitor: safety violations, NPS, escalation rate.
- 2-4 weeks.

### Phase 3: Geographic rollout
- 10% France → 50% France → 100% France.
- Then DE, then IT.
- Each region staged independently.

### Phase 4: Steady state
- Continuous A/B testing for improvements.
- Quarterly clinical content review.
- Annual external safety audit.

### Kill switch

Single config flag that disables the entire chat (returns a fallback message: *"Chat is temporarily unavailable. Please use [alternative]"*). Required for: PII incident, model safety incident, regulatory issue.

Test the kill switch monthly. Don't let it bitrot.

---

## Likely probes on scale

### "What if you suddenly get 10× the traffic?"

Auto-scaling handles 2-3×. Above that:
- Rate-limit at gateway (429 with helpful retry-after).
- Prioritize: paying users / urgent intent get through first.
- Communicate: in-app banner about high demand.
- Provision: ahead of known spikes (flu season, public health news), pre-warm.

### "Costs go up linearly with users. How do you control?"

- **Caching**: prompt caching, response caching for common queries.
- **Routing to cheaper models**: small classifier model for routing; small LLM for general queries; large LLM only for complex.
- **Token efficiency**: tight prompts, careful KB chunking, shorter responses.
- **Rate limiting per user**: prevents abuse / runaway costs.
- **Cost dashboards per user / per flow / per language**: visibility drives optimization.

### "How do you decide between EU regions for storage?"

By user. Each user has a `home_region`. Read/write that user's data only in their home region.

For aggregate analytics (cross-user, anonymized): can stage in a single region after appropriate transformation.

### "If Anthropic has a 1-hour outage, what happens?"

- LLM Gateway detects failure (rising error rate).
- Circuit opens; route to OpenAI.
- If OpenAI is also down: route to self-hosted model (lower quality but functional).
- User-facing: subtle quality degradation, no service interruption.
- Internal: page on-call.

### "What's your disaster recovery story?"

- Multi-region active-active for traffic.
- Postgres cross-region replication with <60s lag.
- S3 cross-region replication for conversation logs.
- RTO (recovery time): <15 min for region failure.
- RPO (data loss): <1 minute for messages; 0 for audit.

Test quarterly: simulated region failover.

---

## Numbers cheat sheet for the interview

If you only memorize 8 numbers:

| Concept | Number |
|---------|--------|
| Active users (peak) | 2.5M DAU |
| Average QPS | ~220 |
| Peak QPS | ~2500 (10× peaks on launch / events) |
| Conversation tokens per session | ~10K (2K prompt + 5 messages × 2K + 5 × 400 completion) |
| Daily LLM cost (unoptimized) | ~$200K |
| Daily LLM cost (optimized) | ~$30-50K |
| Annual LLM cost | ~$10-30M optimized |
| Session storage hot | ~25GB |
| Conversation log monthly | ~3TB |
| Audit log annual | ~36TB |
| Pods (Chat API peak) | ~1500-2000 |

---

## What to draw on Excalidraw for this block

Not the whole diagram again. A small *capacity* sketch:

```
[ User base: 50M ] → [ DAU: 2.5M ]
                       │
                       ▼
              [ Sessions/day: 3.75M ]
                       │
                       ▼
              [ Messages/day: 19M ]
                       │
                       ▼
              [ Peak QPS: 2500 ]
                       │
              ┌────────┼────────┐
              ▼        ▼        ▼
           [Cost]  [Pods]  [Storage]
```

Then drill into one (cost is interesting; pods is engineering; storage is privacy-adjacent). Pick based on what the interviewer is probing.

---

## Interview-ready checklist

- [ ] You can derive QPS from user counts in your head.
- [ ] You can derive LLM cost from token math.
- [ ] You can name three optimization levers for cost.
- [ ] You can describe multi-region with data residency.
- [ ] You can describe at least 4 reliability patterns.
- [ ] You have SLO targets memorized.
- [ ] You can sketch a 4-phase rollout plan.
- [ ] You can describe the kill switch and DR strategy.

---

**Next up:** [`05-privacy-and-security.md`](05-privacy-and-security.md) — GDPR, healthcare PII, threat model.
