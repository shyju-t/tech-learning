# 06 — ML Platform Deltas

Read `../ecommerce-search-ranking/06-ml-platform-versioning.md` and `../recommendation-system/06-ml-platform-deltas.md` first. This file covers the deltas specific to feed.

---

## 6.1 What stays the same

- Model registry, manifest with all artifacts and lineage.
- Feature store with one definition language, batch + streaming paths, point-in-time training joins.
- Schema evolution with `@v2` for breaking changes.
- Shadow → canary → ramp; ~2-min rollback.
- 1% feature-vector logging for reproducibility.
- Multi-region active-active with regional model replication.

---

## 6.2 Real-time features at scale — the headline difference

Feed depends on engagement velocity features that update in seconds. This pushes the feature store harder than any other domain.

- **Streaming pipeline (Flink) computes**: per-post likes-per-min, comments-per-min, reshare velocity, dwell distribution.
- **Storage**: keyed-state in Flink + persisted to a low-latency KV (Redis-cluster-class), TTL = 7 days. Hot posts also cached in serving-side memory.
- **Read latency**: < 5 ms per post-feature batch.
- **Update cadence**: continuous; feature store reflects events with < 30 s P95 lag.
- **Failure mode**: stream lag → ranker reads stale velocity → fresh viral post under-served. Monitor stream lag P99; alert at > 60 s.

This is a real engineering investment. Plan it as a major workstream, not a feature-store config.

---

## 6.3 Feature definition: 3 freshness tiers

Same definition language; three serving paths:

| Tier | Freshness | Storage | Use case |
|------|-----------|---------|----------|
| Real-time | < 30 s | Flink + Redis | Engagement velocity, session-context |
| Near-real-time | < 5 min | Redis from incremental Spark | Trending topics, author short-window engagement |
| Batch | < 24 h | KV from daily Spark | User long-term features, post historical engagement |

Critical: training-time hydration must respect the freshness tier of each feature *as it would have been at the impression time*. A feature that is real-time at serving but lagging-batch at training causes train-serve skew.

---

## 6.4 Model freshness — daily, not weekly

In search and recs, weekly L3 retrains are normal. In feed:
- Daily retrain or warm-start fine-tune on last 24 h.
- Trends, topics, content patterns shift faster than search.
- Adversarial pressure from creators rewards fast model adaptation.

Some platforms run continuous online learning — small parameter updates from streaming events. Trade-off: harder to A/B (model is moving target), harder to rollback. Most production systems do daily warm-start instead.

---

## 6.5 Policy artifacts as separate version stream

Policy rules and integrity classifier thresholds are *not* part of the L3 ranker version. They have their own:
- Registry entries.
- Versioning.
- Release pipeline.
- Rollback.

A policy change should not require an L3 retrain. An L3 change should not require a policy version bump.

This separation is what lets the integrity team ship hourly without coordinating with ranking, and vice versa.

---

## 6.6 Multi-model coordination

Feed has more models than search:
- L2/L3 rankers
- Two-tower for outside-graph recommendations (often a separate component)
- Content-quality classifier
- Engagement-bait classifier
- Multiple integrity classifiers (one per category)
- Content embedding (text, image, video)
- Coordination-detection model

Dependency graph in registry: rankers consume integrity scores; integrity classifiers consume content embeddings; rankers also consume embeddings directly. A change in content embedding affects everyone downstream.

Resolution: same as recs — dependency graph in registry, compatibility checks gate cross-component changes.

---

## 6.7 Online learning vs. nightly batch

Feed is the strongest case for online learning:
- Distribution shifts daily (news cycle, trends).
- Adversaries adapt within hours.
- Cold posts benefit from rapid signal incorporation.

But online learning is operationally hard:
- A/B testing — model is changing under both arms.
- Reproducibility — past predictions can't be rerun without checkpoint.
- Feedback loops — model amplifies its own decisions faster.

Production compromise: **nightly batch retrain for the main model + daily warm-start fine-tune.** True online learning is reserved for small auxiliary models (engagement-bait, content-quality) where feedback risk is bounded.

---

## 6.8 Counterfactual offline eval — harder still

Feed has:
- Slate-level decisions (whole feed, not single item).
- Sequential structure (next-page conditional on what was shown above).
- Deeply non-stationary distribution.

Standard IPS replay is high-variance. Practical eval:
- **Re-ranking same candidate pool**: high-confidence (similar to recs).
- **Different candidate pool from new fanout policy**: low-confidence, requires extensive shadow.
- **Whole-page composer change**: very low confidence, full A/B with long horizon.

Investment: a slate-level off-policy estimator team is genuinely useful here, but requires research-engineering investment most teams can't justify until later in maturity.

---

## 6.9 Storage / compute tiering

Hot hot hot: serving infrastructure for feed is the largest cost line at most social platforms.
- L3 GPU pool: thousands of GPUs.
- Real-time feature store: terabytes of in-memory state.
- Timeline cache: tens of TBs.

Cost optimization is a Staff concern. Examples:
- Quantize L3 to INT8, save GPU count by 3×.
- Tier post-engagement features: hot posts in memory, long-tail to disk.
- Cache top-N candidate pool per user for 1-min TTL — repeat refreshes within 60 s reuse.

---

## 6.10 What to say to demonstrate Staff-level on platform deltas

- "Real-time features are the architectural difference. Flink + low-latency KV with < 30 s update SLO."
- "Three feature freshness tiers; training-time hydration respects each. Train-serve skew is the killer otherwise."
- "Daily retrain with warm-start; full from-scratch nightly. Online learning only for small auxiliary models."
- "Policy artifacts are separate version stream from rankers. Integrity team ships hourly without coordinating model retrain."
- "Slate-level off-policy eval is hard; we trust shadow + canary + long-horizon A/B more than offline numbers for composer changes."
