# 02 — High-Level Architecture

Feed has two equally complex sides. Draw both.

---

## 2.1 The diagram — read path AND write path

### Write path
```
 user publishes post
        │
        ▼
 Post Service (source of truth, ID issued)
        │
        ├─▶ content store (durable)
        │
        ├─▶ integrity pipeline (sync check: block? allow? delay-verify?)
        │      │
        │      ▼  decision in <200 ms or publish proceeds with flag
        │
        ├─▶ fanout dispatcher
        │      │
        │      ▼
        │  ┌─────────────────────────────────┐
        │  │ Hybrid fan-out                  │
        │  │  • push to low-follower authors │  → timeline cache writes
        │  │  • pull for celebrities         │  → timeline cache marks interest
        │  │  • hybrid for high-engagement   │
        │  └─────────────────────────────────┘
        │
        ├─▶ content features pipeline
        │      ▼ embed post text, image, video → feature store (low-latency writes)
        │
        └─▶ Kafka stream → analytics + training
```

### Read path
```
 user opens feed
        │
        ▼
 ┌──────────────────────────┐
 │  Session / Auth          │
 │  - last-scrolled pos     │
 │  - user profile load     │
 └──────┬───────────────────┘
        │
        ▼
 ┌──────────────────────────┐
 │  Candidate Assembly      │  parallel sources
 │  ┌─ timeline cache (push from followees)          │  ~2000
 │  │─ celebrity pull for followees we pull-fan-out  │  ~500
 │  │─ outside-graph recommendations (rec system)    │  ~1500
 │  │─ trending topics / news                        │  ~500
 │  │─ notifications-as-feed-items                   │  ~50
 │  │─ ads (see ad-ranking-auction)                  │  ~200
 │  └─ dedup, filter blocked/muted, legal, integrity │
 └──────┬───────────────────┘
        │ ~5000 candidates, tagged by source
        ▼
 ┌──────────────────────────┐
 │  Integrity down-rank layer│  re-score with policy model
 │  - spam probability       │
 │  - misinfo prob           │
 │  - borderline content     │
 └──────┬───────────────────┘
        │
        ▼
 ┌──────────────────────────┐
 │  Ranker L2 (GBDT, ~5000→1500)     │
 │  Ranker L3 (multi-task DNN, 1500→200) │
 │  session + user + post features   │
 └──────┬───────────────────┘
        │
        ▼
 ┌──────────────────────────┐
 │  Blender / Composer      │
 │  - ad slots              │
 │  - notif slots           │
 │  - diversity rules       │
 │  - anti-repeat vs session│
 │  - creator diversity     │
 │  - chronological option  │
 └──────┬───────────────────┘
        │
        ▼
   paginated stream → client
        │
        ▼ impressions/dwell/engage/hide/report
 ┌──────────────────────────┐
 │  Event logging           │──▶ Kafka ──▶ training + integrity + A/B
 └──────────────────────────┘
```

Planes throughout: feature store (online + offline), model registry, experimentation, policy-rules service, observability.

---

## 2.2 Why this is different from search / recs

- **Two heavy paths.** Write-side fan-out is not free or trivial.
- **Integrity is a pipeline, not a filter.** Blocking is a subset; most integrity work is *down-ranking* borderline content, which requires model scoring.
- **Multiple content categories** (in-graph, out-of-graph, ads, notifications) each with their own budget and SLO.
- **Real-time constraint pervasive.** A post is ~3 seconds old when it needs to be rankable; features must be available that fast.
- **Session state matters.** The user's last position in the feed, what they've seen in the last 24 h, and what they've hidden are first-class inputs.

---

## 2.3 Per-component SLO & ownership

| Component | Latency P95 | Owner | Release | Failure mode |
|-----------|-------------|-------|---------|--------------|
| Post Service (write) | 100 ms | Feed platform | weekly | Queue for async; flag "publish pending" to author |
| Integrity sync check | 80 ms | T&S | daily policies, weekly models | Allow + re-check async; flag on read |
| Fan-out dispatcher | async | Feed platform | weekly | Bounded queue; backpressure to publish |
| Timeline cache | 20 ms read | Platform | — | Pull-only fallback from posts DB |
| Candidate assembly | 70 ms | Feed platform | weekly | Per-source timeouts; degrade to chronological |
| Integrity down-rank | 40 ms | T&S | weekly | Conservative default: high down-rank for unflagged |
| Ranker L2 | 30 ms | Ranking ML | 2×/week | Skip; use heuristic scoring |
| Ranker L3 | 80 ms | Ranking ML | weekly | Skip; use L2 only |
| Blender | 30 ms | Platform | daily config | Rules engine default order |
| **Total read** | **~350 ms** within 400 ms budget | — | — | Per-layer graceful degradation |

Write path does not block on fan-out. Post appears live to author within 500 ms; appears in followers' feeds within seconds (push) or on next refresh (pull).

---

## 2.4 The integrity pipeline — unique to feed

Two modes:

**Sync (block):**
- Runs at publish time.
- Catches obvious policy violations: explicit blocklists, illegal content, known-bad URLs, coordinated inauthentic signatures.
- Must return in ~80 ms or less. Budget-bounded.
- Blocks publish if violation confirmed; flags for manual review if borderline.

**Async (classify + down-rank):**
- Runs continuously on post + its early engagement.
- Integrates feedback: hides, reports, replies with "this is misinfo" markers.
- Produces integrity scores consumed by ranker as features.
- Posts can be **retrospectively removed** (within hours) if evidence accumulates.

This is the pipeline that separates "feed design" from "recs design" structurally.

---

## 2.5 Fanout models overview (detailed in file 3)

- **Push:** on publish, write to each follower's timeline cache. Fast reads; write-amp explosive for big accounts.
- **Pull:** don't pre-compute; at read time, query "new posts from my followees since T." Low write cost; read-amp heavy.
- **Hybrid:** push for most users, pull for celebrities. Most real systems use this.

Covered in depth in file 3; flag it here so the interviewer knows you know.

---

## 2.6 Candidate categories and budgets

Each feed has a budget per category — think of the feed as a shared resource allocated:

| Source | Share of impressions (typical) | Notes |
|--------|-------------------------------|-------|
| In-graph (followees) | 40–60% | Core; users expect their network's posts |
| Out-of-graph recommended | 20–30% | Growing across platforms |
| Ads | 15–20% | Platform revenue; monetization ceiling |
| Notifications as inline | 5–10% | Reactions, mentions, event invites |
| Trending / editorial | 1–5% | Dependent on platform |

Budgets are **config, not baked in**. Changing the mix is a product lever that goes through experimentation. Staff move: treat the mix as a first-class policy knob.

---

## 2.7 Real-time vs near-real-time features

Features split by freshness:
- **Real-time (< 30 s):** engagement velocity on this post (early likes, comments, reshares), session-in-progress actions.
- **Near-real-time (minutes):** poster's 1h-ago engagement rate, trending topics.
- **Batch (hourly/daily):** 7-day poster history, user long-term features, embedding vectors.

Feature store must serve all three. Streaming features from Flink; batch from Spark. Same definition language, different storage and freshness SLAs.

---

## 2.8 Session and scroll state

Unique complexity: feed is infinite scroll with pagination.
- **Session cursor:** where is the user in the timeline?
- **Session-seen set:** which posts have been shown this session (dedup).
- **Day-seen set:** which posts shown in 24h (anti-repeat).
- **Returning user resume:** did they scroll to position 50 yesterday? Re-enter there or reset?

Stored in a session service with ~10 ms read latency. Fallback on cache miss: reset session.

---

## 2.9 What to say when asked "walk me through"

Two narratives. Practice both.

**Write-path narrative (~90 s):**
```
"Alice publishes a post.

 1. Post Service assigns ID, writes to durable store. 
 2. Sync integrity check: 80 ms budget. Known bad URL? Coordinated-inauthentic signature?
    If clear, proceed. If borderline, publish with 'under review' flag.
 3. Fanout dispatcher reads Alice's follower count. Alice has 2K followers →
    push. For each follower, append post-ID to their timeline cache with timestamp.
    If Alice had 10M followers, fanout would skip the write — followers would
    pull her posts at read time.
 4. Content features pipeline computes post embedding (text + image) and writes
    to feature store with TTL = 7 days.
 5. Kafka emits publish event for analytics, training pipeline, downstream consumers."
```

**Read-path narrative (~2 min):**
```
"Bob opens LinkedIn. We resolve his profile, session cursor, last seen posts.

 1. Candidate assembly fires parallel:
    - Read timeline cache (2K posts from push-fanout followees).
    - Pull celebrity posts for followees on pull list (~500 posts).
    - Outside-graph recs from the rec system (~1500 posts).
    - Trending and event cards (~500).
    - Ads candidate set (~200).
    - Notification candidates (~50).
    After dedup, filter blocked/muted, legal filter, session-dedup → ~5000 candidates.

 2. Integrity pipeline: score each candidate for spam/misinfo/borderline policies.
    Posts scoring above threshold are down-ranked (not removed unless hard violation).

 3. Ranker L2 scores on ~60 features; cut to 1500. L3 multi-task DNN on 1500 → 
    predict P(click), P(comment), P(reshare), P(hide), dwell_time, 'meaningful
    interaction' score. Calibrated; composite utility.

 4. Blender composes stream: ~60% in-graph, ~20% out-of-graph, ~15% ads, ~5% notifs
    (per config). Creator-diversity enforcement; anti-repeat against session-seen;
    ad density ceiling; chronological fallback toggle check.

 5. Returns first 20 items. Client starts rendering; scroll triggers pagination for next 20.

 6. Impressions log on viewport-enter with dwell timer. Engagements log on interaction.
    All tagged with variant_id, model_versions, post_id, position, source."
```
