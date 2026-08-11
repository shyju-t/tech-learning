# 09 — Scalability & Reliability

If retrieval and ranking are *what* the system does, scalability and reliability are *whether it stays up*. Search is the second-most-watched system at most commerce companies after checkout. A 30-second search outage at peak is the kind of thing the CEO knows about the next morning.

**Prerequisites:** acronyms in `00-foundations-and-glossary.md` (SLO, P95/P99, hedged request, blue/green, canary). Capacity math derivations in `00` §0.4 Derivations 3–6. Reference hardware numbers (CPU ops/sec, RAM/NVMe latencies) in `00` §0.5.

---

## 9.1 The latency budget — concrete

End-to-end target: **P95 ≤ 300 ms** server-side (from edge ingress to last byte of SERP response). Client total budget including network is ~600 ms; we own half.

```
 client → edge        :   3 ms (TLS, TCP fast-open, geo-routing)
 edge → query svc     :   8 ms (within-DC RPC + auth)
 query understanding  :  15 ms (spell + cat predict + embed)
 retrieval (L1)       :  40 ms (25-shard fan-out, hedged)
 L2 ranker            :  30 ms (1000 candidates × 10 µs + IO)
 L3 ranker            :  80 ms (500 candidates batched on GPU)
 feature store reads  :  10 ms (overlapped with ranker setup)
 re-rank / blender    :  20 ms (ad injection, MMR, filters)
 serialization + edge :   8 ms
 ──────────────────────────
                       214 ms P95 within-DC, ~80 ms headroom
```

The ~80 ms headroom is your friend on incident days when one layer is suffering. Without headroom, *any* slowdown spills into latency violations.

---

## 9.2 Fan-out and the tail-latency problem

Retrieval fans out to 25 shards. P95 of the slowest shard dominates because the coordinator must wait for all responses. Math:
- If each shard is P95 = 30 ms independently and P99 = 60 ms,
- P95 of "max of 25 shards" ≈ P99.something of one shard. Order of 60–80 ms.

That's why the ranker budget at the *coordinator* needs to plan for ~50 ms retrieval P95, not 30 ms.

**Mitigations:**

- **Hedged requests.** After 5 ms past the median, fire a duplicate to a second replica of the same shard; return the first response. Costs ~6% more load, cuts P99 dramatically. Standard at scale.
- **Backup replica preference.** Track per-replica latency exponential moving average; route to faster replicas. Slow replicas get less traffic, recover faster.
- **Tail tolerance.** If after T ms the slowest 1–2 shards haven't responded, return partial results. SERP shows 95% of expected listings instead of 100%; usually invisible to the user, beats a timeout.
- **Reduce fan-out.** Fewer, bigger shards → fewer chances for stragglers, but each shard is slower. The sweet spot is empirical; for 500M docs and BM25-class queries, 20–40 shards is typical.

---

## 9.3 Caching — what actually pays off

Caches in this system, ordered by ROI:

| Cache | Hit rate | TTL | Why |
|-------|----------|-----|-----|
| Query embedding | 90%+ on head queries | hours | Cheap to compute but adds 5 ms; cache is a clear win |
| Spell correction & query understanding | 70% on head | hours | Same |
| Retrieval result set per `(query, country, top-filters)` | 30–40% on head | seconds-to-minutes | Big latency win on head; **invalidates aggressively on listing updates** |
| Listing features (online feature store) | 99% within 1 minute | seconds | Read-through cache fronting the KV store |
| **Full SERP response** | Don't | — | Personalization + freshness kills any meaningful hit rate |

**Don't cache the SERP** for logged-in personalized traffic. It's the easy mistake to suggest. Even for logged-out, freshness on price/quantity makes hit-quality suspect — you ship sold-out listings.

**Cache invalidation gotcha:** retrieval result cache must subscribe to the listing-update CDC stream. When a listing in a cached result set changes price beyond a threshold or goes out of stock, evict the cache key. Cheaper to evict overaggressively than to ship stale.

---

## 9.4 Capacity planning

Concrete worked example for L3 GPU pool:

- Peak QPS: 100K.
- Each query → 500 listings to L3.
- Per-listing inference: 500 µs amortized with batching.
- One GPU at 20 ms batch window, batch size ~256 listings → ~12.8K listing-scorings/sec/GPU.
- Total demand: 100K × 500 = 50M listing-scorings/sec.
- GPUs needed: 50M / 12.8K = ~3,900. That's wrong — it's a demand-vs-supply check assuming 100% utilization.
- Plan for 60% steady-state utilization (headroom for canary, deploys, regional failover, traffic spikes) → 3,900 / 0.6 ≈ **6,500 GPUs**.

Wait, that number is implausible. Re-examine:
- A T4 or A10 with INT8 + batched DNN of ~50M params → much higher than 12.8K listings/sec. Realistic 50–100K listings/sec/GPU.
- Recompute: 50M / 75K = 667 GPUs. With 60% utilization headroom: ~1,100. **That's the right ballpark.**

The point of doing this in interview is not the exact number — it's showing you know to (a) convert QPS × candidates → ops/sec, (b) convert ops/sec → device units via measured throughput, (c) add headroom, and (d) sanity-check the result.

---

## 9.5 Graceful degradation

Each layer has a fallback. Define them.

| Failure | Fallback | User impact |
|---------|----------|-------------|
| Query Service down | Pass raw query to retrieval | Spell errors, no category boost, ~5% relevance hit |
| Spell-corrector slow | Skip with timeout | Same |
| Retrieval shard timeout | Return partial results | 1–2 listings missing per page; usually invisible |
| L2 ranker down | Pass top 500 from L1 by BM25 | Significant relevance regression but usable |
| L3 ranker down | Use L2 scores as final | ~5–10% GMB drop; acceptable for short outage |
| Feature store down | Use defaults / last-known per feature | Per-feature regression; trained model handles missing |
| Personalization service down | Drop user-history features only | Cold-start-equivalent SERP for logged-in users |
| Re-rank / blender down | Pass through L3 order; no ads, no diversity | Some duplicates shown, no promoted revenue |

**Hard rule:** never serve an error 500 from the search SERP. A degraded SERP is always better than a blank page. Most search teams formalize this as a "search must always return *something* relevant" SLO.

**Circuit breakers** at every cross-service boundary, opening at e.g. 50% error rate over 10 s, half-open after 30 s. Standard.

---

## 9.6 Multi-region active-active

```
 US-East ────┐         ┌──── US-West
             │         │
             ▼         ▼
            global registry
                │
         experimentation
                │
                ▼
            data lake
            (region-replicated)
            
 EU-West ─── (mirror of US-East topology)
 APAC    ─── (mirror)
```

Per region:
- Independent index, listing CDC consumed locally.
- Independent ranker fleet — same model versions, locally deployed.
- Independent feature store — same definitions, regionally hot data.
- Cross-region replication for: model registry (global), experiment configs (global), training data (centralized to a primary region for training, redistributed).

**Routing.** Edge (CDN / Anycast) routes buyer to nearest healthy region. Failover: if region X reports unhealthy, traffic shifts to nearest healthy region within 30 s. Capacity headroom in each region must accommodate +50% from a peer region failover.

**Stickiness.** Within a session, prefer region-stickiness so experiment assignments and personalization features don't bounce. Soft, not hard — if a region truly dies the user drains.

---

## 9.7 Deploy safety

Deploys are the leading cause of incidents. Make them boring:

- **Blue/green for stateless services** (query svc, rankers, blender). Start green at 1%, ramp 5/25/50/100 over hours. Auto-rollback on SLO breach.
- **Rolling deploys for stateful retrieval shards.** Drain → upgrade → re-warm → re-route. One shard at a time per replica set; never two simultaneously in the same shard.
- **Index version flips** are atomic at the coordinator level — both index v1 and v2 exist; coordinator routes reads based on a config flag, flipped via gradual ramp.
- **Model promotions** ride the registry pipeline (see `06-ml-platform-versioning.md`). Never deploy a model via "kubectl apply"; always through the registry.
- **Feature flags** for business-rule changes (diversity floor, ad slot count) — instant toggle without code deploy.

Pre-prod environment that mirrors prod traffic via shadow at 5%; bugs found here don't reach customers.

---

## 9.8 Failure modes (incident catalog you should be able to recite)

Talking through 3–4 of these unprompted is a Staff signal.

**1. Index lag during high write rate.**
- Symptom: SERP shows out-of-stock listings; complaint rate spikes.
- Cause: indexer lagging behind CDC by minutes, not seconds.
- Mitigation: indexer auto-scaling; backpressure detection; reduce refresh interval temporarily; alert on `index_lag_p99 > 30s`.

**2. HNSW recall collapse after weeks of inserts.**
- Symptom: vector recall drops silently; specific query patterns regress in offline NDCG.
- Cause: HNSW degrades with many inserts/deletes between rebuilds.
- Mitigation: scheduled rebuild; weekly recall audit job against brute force on sample.

**3. Calibration drift after seasonal shift.**
- Symptom: utility score scale changes; ad-blender starts showing too many or too few promoted listings.
- Cause: P(click) head outputs no longer well-calibrated; downstream `score × bid` unbalanced.
- Mitigation: daily isotonic refit; alert on ECE > 0.02; revert calibrator independently of model.

**4. Feature store partial outage.**
- Symptom: a slice of listings has missing personalization features → ranker scores them lower → seller complaints from one cohort.
- Cause: KV store hot partition, replica failure.
- Mitigation: trained-with-masking model; serve fallbacks; per-feature SLA monitoring.

**5. Adversarial seller surge.**
- Symptom: a wave of new listings with title-stuffing; ranker boosts them; quality drops.
- Cause: synonym expansion gets exploited; new listing exploration boost stacked.
- Mitigation: title-quality model; capped exploration boost; manual review of breakout sellers.

**6. Experiment interference with another team.**
- Symptom: ads team launches new bidder same week as ranking experiment; both metrics confounded.
- Cause: no coordination on launch calendar.
- Mitigation: launch calendar review; layer-orthogonal experiments.

**7. Downstream attribution corruption.**
- Symptom: GMB-attributed-to-search drops 30% overnight, but actual GMB is fine.
- Cause: attribution pipeline dropped a join key after a schema change.
- Mitigation: attribution sanity checks; revenue reconciliation against finance daily.

**8. Personalization data deletion (GDPR) too aggressive.**
- Symptom: many users' history vanished simultaneously after a deletion job ran.
- Cause: deletion job had a bug filtering wider than intended.
- Mitigation: deletion runs in dry-run mode for 24 h with diff report before live; canary on small partition first.

---

## 9.9 Observability — what you measure

Layered:

- **RED metrics** per service (Rate, Errors, Duration). P50/P95/P99.
- **Business metrics** per minute (search QPS, click rate, conversion rate, GMB rate).
- **Per-variant metrics** to catch experiment-specific issues.
- **Per-segment metrics** (head/torso/tail, category, country) — one-segment regressions hide in aggregates.
- **Feature health** — coverage, drift, latency of feature store reads.
- **Model health** — score distribution, calibration, prediction outliers.

Alarming hierarchy:
- **Page** (wakes someone at 3am): SLO breach (latency, error rate, search availability), revenue drop, P0 calibration drift.
- **Ticket** (next-day): segment regressions, drift warnings, feature coverage drops, gradual recall slip.
- **Dashboard-only**: long-term metrics, cohort analyses, weekly retros.

If you're paging on more than ~3 things per week, your alert thresholds are wrong; recalibrate.

---

## 9.10 Disaster recovery

- **Backups:** the index can be rebuilt from listing-service state (it's not the source of truth). Rebuild time is the recovery objective — target full index rebuild in < 6 hours from cold.
- **Model artifacts** in S3 with cross-region replication and versioned object storage; immutable.
- **Training data** in the lake is replicated; monthly cold backups to a separate cloud account (defense against ransomware / config delete accidents).
- **Runbook drills** quarterly: simulated region outage, simulated index corruption, simulated model registry outage. If you don't drill, you don't recover.

---

## 9.11 What to say to demonstrate Staff-level on scale & reliability

- "300 ms P95 budget breaks down per layer; the headroom is the asset I protect during incidents."
- "Retrieval fan-out P95 is dominated by tail; hedged requests at p50+5 ms are non-negotiable."
- "Search must always return *something*; every layer has a defined fallback that's also tested."
- "Capacity planning starts with QPS × candidates → ops/sec, then hardware unit → device count, then 40% headroom for failover and deploys."
- "Index can be rebuilt from listing-service truth in 6 hours; that's my hard RPO/RTO. The model registry is replicated cross-region with immutable versioning."
