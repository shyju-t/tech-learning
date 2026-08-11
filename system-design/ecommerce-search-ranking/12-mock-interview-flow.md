# 12 — Mock Interview Flow (60 minutes)

A concrete script for the 60-minute MegaMart Staff/Senior system design interview on search ranking. Time-budgeted, with the signals a hiring manager looks for at each checkpoint. Treat this like a score sheet — if you can't cleanly hit the per-minute marks in mock runs, drill the relevant file.

---

## Minute 0–5: Framing

The interviewer says something like *"Design search ranking for MegaMart."*

**You do:**
- Restate the problem in one sentence. Reference `01-problem-framing.md`.
- Ask ~5 clarifying questions (scope, surface, site, personalization, latency SLO). Batch them; don't trickle.
- State assumptions explicitly. "I'll assume Best Match on MegaMart.com web + mobile, logged-in and logged-out, 300 ms P95 server-side."
- Volunteer scale: "~100K peak QPS, ~500M active listings." Watch the interviewer's eyes — if they nod or volunteer different numbers, adjust.
- State success metrics: primary GMB per session, guardrails latency / seller-exposure Gini / new-listing share. Counter-metrics: return rate, promoted revenue balance.
- State non-goals explicitly (typeahead, fraud scoring, payments).

**Signal they're watching for:** do you drive the requirements phase, or wait to be asked?

---

## Minute 5–15: High-level architecture

**You do:**
- Draw the stack: Query Service → L1 Retrieval → L2 Ranker → L3 Ranker → Re-rank/Blender → SERP → Logging.
- Overlay the parallel planes: feature store (online + offline), model registry, experimentation, observability.
- Justify multi-stage ranking with latency math: *one DNN over 1000 candidates = 500 ms, multi-stage makes the budget*.
- Per-layer SLOs on the diagram.
- Mention both read path and write path (listing CDC → indexer → shard, plus embedding pipeline).

**Signal they're watching for:** can you keep the diagram organized at a whiteboard-cognitive-load scale, or does it sprawl? Do you separate planes (request path vs. learning path)?

**Likely interruption:** "Why two rankers? Why not just one?" You answer with the economic argument from `02-high-level-architecture.md §2.2`.

---

## Minute 15–25: Retrieval deep dive

**You do:**
- Three arms — inverted index, ANN (HNSW vector), behavioral. Fuse with RRF.
- Hard filters (inventory, ships-to, legal) are bitsets in the shard, not ranker features.
- Shard by hash, not by category, to avoid hotspots.
- NRT indexing pipeline: CDC → indexer → memtable refresh 5 s; embedding pipeline for vectors.
- HNSW deletes are tombstones — periodic rebuild.
- Recall@1000 against purchase set is the north-star offline metric for retrieval.
- Call out segment-specific tuning: head caches, tail pushes heavier ANN weight.

**Signal they're watching for:** do you say "recall bound" — the ranker can't recover from bad retrieval? Do you mention freshness explicitly? Do you have a number for recall?

**Likely interruption:** "How do you handle MPN / exact-code queries?" (BM25 catches these; vectors miss them — that's why fusion.)

---

## Minute 25–35: Ranking deep dive

**You do:**
- Utility is composite, not single CTR. P(click) × P(buy|click) × price, with return-rate penalty and supply-health bonus.
- L2: GBDT, pointwise/pairwise LambdaRank, ~150 features.
- L3: multi-task DNN, separate heads for click/buy/return/complaint. User-history sequence encoder. INT8 quantized, GPU-served.
- Calibration is its own layer; isotonic refit daily.
- Cold start: ~40% of sessions. Content features + defaults + exploration.
- Seller fairness: exposure floor in blender + monitored Gini.
- Robustness to feature outages via random-masking during training.

**Signal they're watching for:** separation between model, calibration, utility weights, and fairness. Naming multi-task DNN and explaining *why* (calibration + one forward pass). Unprompted mention of adversarial listings and feature-spoofing.

**Likely interruption:** "How do you prevent CTR-only clickbait?" (That's why utility isn't CTR. Also return-rate head.)

---

## Minute 35–45: ML platform & experimentation

This is the make-or-break section. Many Senior candidates stall here. Staff candidates accelerate.

**You do (ML platform):**
- Model registry with full manifest: weights, graph, feature schema version, training data window, code SHA, framework version, calibrator, utility weights.
- Feature store has one definition source, compiles to batch + streaming paths → point-in-time correct joins at training, low-latency lookups at serving.
- Schema evolution: additive safe; breaking changes get a `@v2` suffix and deprecation cycle.
- Rollout: offline eval → shadow → canary at 0.5% → ramp 1/5/25/50/100 → live. Rollback ~2 minutes fleet-wide.
- 1% full-feature impression logging for reproducibility.

**You do (experimentation):**
- Sticky hash-based assignment, layered experiments, mandatory power calculation pre-launch.
- Variance reduction: CUPED, stratification, trigger-based analysis. Say these out loud.
- Interleaving for pure ranking changes, A/B for anything with multi-objective outcomes.
- Marketplace interference: geo-clustering or switchback. **Unprompted.**
- Always-valid sequential testing; long-term holdout for buyer-LTV-affecting changes.
- Ship/kill decisions recorded in registry; loser experiments are the compounding asset.

**Signal they're watching for:** this is where Staff shows. If you can narrate shadow → canary → ramp and know why canary auto-abort criteria matter, you're at level. If you volunteer CUPED and marketplace interference before they ask, you're above level.

**Likely interruption:** "You launched a model, A/B says it won, ramped to 100%, but a month later metrics look bad. What happened?" (Long-term effects; answer with holdout group, then diagnosis tree from `10-tradeoffs-and-deep-dives.md §10.3`.)

---

## Minute 45–55: Reliability, scale, ops

**You do:**
- Latency budget by layer. ~80 ms headroom.
- Hedged requests for fan-out. Tail tolerance (return partial on slow shards).
- Per-layer graceful degradation with specific fallbacks — *never* return 500 from SERP.
- Capacity: QPS × candidates → ops/sec → device count → +40% headroom.
- Multi-region active-active, session-sticky, 30s failover.
- Incident catalog: name 3–4 failure modes with cause + mitigation.
- Observability layered: RED + business + per-variant + per-segment.

**Signal they're watching for:** specificity. Vague "we'd have monitoring" is Senior. Staff names *exactly* what to monitor and alerts at what thresholds.

**Likely interruption:** "Your index is lagging 5 minutes behind live listings. What do you do in the next 10 minutes?" (Backpressure detection, scale indexer, check if CDC broker is backlogged, reduce refresh interval, alert. You're not fixing root cause in 10 minutes — you're stabilizing.)

---

## Minute 55–60: Curveball + wrap

Interviewer lobs one final question — one of:
- "How would you add a new ML feature?"
- "You have 10× catalog growth, what changes?"
- "Seller fairness is regressing, what do you do?"
- "Tell me about a trade-off you'd push back on."

Answers live in `10-tradeoffs-and-deep-dives.md`. Keep answers to ~3 minutes; leave 1 minute for summary.

**Your wrap (30 seconds):**
> "Three things I'd double-click on if I had more time: the user-history sequence encoder for personalization, the policy for combining organic and promoted listings without destroying CTR, and the fairness audit pipeline. I'd also push back on building a brand new retrieval engine — starting with Lucene + HNSW hybrid gets us 90% of the way, and re-architecting the core is a two-year project that almost never pays back."

Ending strong with a **push-back**, specifically, shows judgment. Staff candidates know when not to build.

---

## Grading rubric (how hiring managers score this)

| Dimension | Weak (Senior or below) | Strong (Staff) |
|-----------|------------------------|----------------|
| Requirements | Waits to be asked; assumes without stating | Drives phase, quantifies, states non-goals |
| Architecture | Draws boxes, forgets planes | Draws architecture AND learning loop; per-layer SLOs |
| Retrieval | BM25 or vector only; hand-waves fusion | Hybrid, RRF, recall-bound, freshness pipeline, segment-specific tuning |
| Ranking | Single model, single metric | Multi-stage, multi-task, calibrated, fairness, cold-start |
| ML platform | "Save the model" | Registry, feature store parity, schema versioning, rollback SLA |
| Experimentation | "A/B it" | CUPED, triggers, interference, sequential testing, holdouts |
| Scale/reliability | "Scale horizontally" | Latency budget, fan-out tail, fallback per layer, capacity math |
| Tradeoffs | Agrees with every suggestion | Pushes back with reasoning; names things they won't build |
| Ops | Mentions monitoring | Names specific alerts, thresholds, incident playbooks |
| War stories | Generic | Specific failure modes named with cause-and-fix |

If you score **strong on 7+/10**, you're interviewing at Staff. Score strong on 5–6, you're Senior. Fewer, drill.

---

## Self-practice loop

1. Read file 1, recite out loud for 5 min without looking. Repeat each file.
2. Recite the whole system end-to-end in 15 minutes — no notes.
3. Have someone lob you one curveball from `10-tradeoffs-and-deep-dives.md` at random; answer in 3 min.
4. Record yourself; watch for filler words, skipped tradeoffs, unquantified claims.
5. Final dress rehearsal: 60-min mock with a peer. They pick interruptions at random.

Drill until the diagram and numbers are automatic. The design muscles are secondary — the *judgment* is what they're scoring, and you can't show judgment if you're still figuring out what to put in what box.
