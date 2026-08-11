# 02 — High-Level Architecture

Home-page recs have a unique shape: parallel candidate sources, shelf builders that each consume a subset, and a page composer that globally optimizes across them. Get the structure right and the rest of the interview falls into place.

---

## 2.1 The one diagram

```
 profile lands on Home
      │
      ▼
 ┌──────────────────────┐
 │  Session Service     │
 │  - fetch session ctx │
 │  - recent activity   │
 │  - time/device/geo   │
 └──────┬───────────────┘
        │
        ▼
 ┌───────────────────────────────────────────────────────────┐
 │                Candidate Generation (parallel, ~10 sources)│
 │                                                           │
 │   CG1: two-tower ANN ────────────────┐                    │
 │   CG2: collaborative filter (ALS)────┤                    │
 │   CG3: session-seq model (SASRec)────┤                    │
 │   CG4: "because you watched"  ───────┤ ~5000 candidates   │
 │   CG5: trending editorial  ──────────┤ (tagged by source) │
 │   CG6: new arrivals feed ────────────┤                    │
 │   CG7: continue-watching  ───────────┤                    │
 │   CG8: genre-affinity shelf  ────────┤                    │
 │   CG9: cross-profile popularity  ────┤                    │
 │   CG10: cold-start defaults  ────────┘                    │
 └──────┬────────────────────────────────────────────────────┘
        │
        ▼
 ┌──────────────────────┐
 │  Ranker              │  score each candidate for *this profile*
 │  L2: light GBDT      │  ~5000 → top 1500
 │  L3: multi-task DNN  │  1500 → top 800 with calibrated utilities
 │  with session trans  │
 └──────┬───────────────┘
        │
        ▼
 ┌──────────────────────┐
 │  Shelf Builders      │  group candidates into shelves by (source, genre, reason)
 │  - intra-shelf rank  │  apply intra-shelf diversity (MMR)
 │  - dedup per shelf   │
 └──────┬───────────────┘
        │
        ▼
 ┌──────────────────────┐
 │  Page Composer       │
 │  - inter-shelf dedup │  a title appears in at most K shelves
 │  - shelf ordering    │  expected-value × novelty × coverage
 │  - hero selection    │
 │  - page-level DPP    │
 │  - licensing filter  │
 │  - maturity filter   │
 └──────┬───────────────┘
        │
        ▼
 rendered page → client
        │
        ▼ impressions/clicks/plays/watch-time
 ┌──────────────────────┐
 │  Event logging       │──▶ Kafka ──▶ training, features, A/B analytics
 └──────────────────────┘
```

Parallel planes: feature store (user + item), model registry, experimentation, observability. Same structural role as in the MegaMart design (see `../ecommerce-search-ranking/06-ml-platform-versioning.md`); the content of what's stored differs, which I'll cover in file 6.

---

## 2.2 Why multiple candidate sources

In search, one retrieval arm (BM25) plus a vector arm is enough — the query gives direction. Without a query, no single source covers the space:

- **Two-tower** captures user-item semantic similarity but collapses to "what you've liked before."
- **Collaborative filtering** captures co-watch patterns but has no content awareness for new items.
- **Session-seq** models short-term intent but ignores long-term preferences.
- **Editorial / trending** injects what's happening right now across the population.
- **Continue Watching** is a hard rule — must surface user's in-progress content.

Different sources have different biases; the ensemble de-biases. Plus, different shelves need different sources — "Continue Watching" never uses a two-tower; "New Arrivals" never uses CF.

---

## 2.3 L2 vs L3 here

Same economic argument as MegaMart, tuned:
- **L2:** 5000 → 1500 candidates. GBDT over ~80 features. Per-candidate ~10 µs. Goal: cut the obvious-no's cheaply.
- **L3:** 1500 → 800 with calibrated utilities. Multi-task DNN with session-transformer encoder. Per-candidate ~300 µs batched on GPU. Produces P(click), P(play), E[watch-time | play], P(thumbs-down | play).
- **Why not score all 5000 with L3?** 5000 × 300 µs = 1.5 s — blows latency. Two stages recovers it.

Crucial difference from search: the ranker output is *not* the final order. It feeds shelf builders and the page composer, which do their own optimization. The ranker produces calibrated utilities; downstream machinery uses those utilities as inputs to constrained optimization (see file 5).

---

## 2.4 The page composer — unique to this domain

Zoom in. The composer gets ~800 candidates already scored with per-title utility. Its job:

1. **Build candidate shelves** from candidate-source tags + genre metadata + reason codes.
2. **Compute per-shelf expected value** — sum or top-k of intra-shelf utilities, discounted by position.
3. **Rank shelves** for the page by expected-value × novelty (have they seen this shelf recently?) × coverage (does this shelf surface content that no other shelf covers?).
4. **Enforce inter-shelf diversity** — a title that appears in 5 shelves is wasted real estate. Cap it to ~2.
5. **Pick a hero banner** — a single-title slot at the top. Usually the highest-utility item with a subset of licensing/freshness constraints.
6. **Apply hard filters** — licensing, maturity, device capability.
7. **Output** — ordered list of shelves, each with ordered titles, for the client to lazy-render.

This is a **constrained combinatorial optimization**, not a ranked list. The staff signal is framing it this way explicitly.

---

## 2.5 Per-component SLO & ownership

| Component | Latency budget (P95) | Owner | Release cadence | Failure mode |
|-----------|----------------------|-------|-----------------|--------------|
| Session Service | 20 ms | Platform | weekly | Fall back to long-term prefs only |
| Candidate Generation (worst of 10 parallel) | 80 ms | Retrieval team | daily config, weekly model | Drop slow sources; warn if < 2000 candidates |
| L2 ranker | 30 ms | Ranking ML | 2× per week | Skip L2, use popularity + CG source priority |
| L3 ranker | 90 ms | Ranking ML | weekly (shadow → canary) | Skip L3, use L2 + shelf-default order |
| Shelf Builders | 40 ms | Ranking platform | weekly | Degrade to "top 10 items by source, no MMR" |
| Page Composer | 60 ms | Page platform | daily config | Fall back to static shelf template, flagged |
| Feature store read | overlapped (10 ms) | ML platform | continuous | Per-feature default values |
| **Total** | **~330 ms** inside the 400 ms first-paint budget | — | — | Graceful degradation |

Page-total latency is higher than SERP: 1 s budget allows lazy-loading shelves below the fold. First-paint (above the fold) is the tight number.

---

## 2.6 Write paths (more than one)

Three write paths meet this system:

1. **Catalog updates.** New title added, metadata changes, licensing windows update. Daily + event-driven. Feeds item-tower embeddings, content-based CG, editorial.
2. **User events.** Every play, pause, skip, complete, thumbs. Streaming to Kafka; feeds session service (fast cache), feature store (slow lake), training pipeline.
3. **Model refreshes.** Nightly batch training for two-tower, CF, session-seq; weekly for L2/L3 rankers. Pushed to model registry, promoted via shadow → canary → ramp.

The coupling between #2 and the serving path is where feedback loops live. A recommended title drives watch-time, which trains the next model to recommend it more. Addressed in file 9.

---

## 2.7 What to narrate when asked "walk me through a home load"

```
"Alice opens Netflix on her TV. Her profile is resolved.

 1. Session Service pulls her last-30-days activity, current-session events (opened app
    5 min ago, watched 2 min of a comedy trailer), device = TV 4K, time = Friday 9pm, geo = US.

 2. Candidate Generation fires 10 parallel sources:
    - Two-tower ANN: her user embedding vs. item embeddings → top 1000
    - CF: matrix-factorization user-row × item-columns → top 800
    - Session-seq: SASRec on last 20 plays → top 500
    - Because-you-watched generator on her last 5 completions → top 500
    - Trending globally today → top 300
    - New arrivals this week → top 200
    - Continue-watching (her 4 in-progress titles) → top 4 (hard rule)
    - Genre-affinity (her top 3 genres) → top 600
    - Cross-profile popularity within her household → top 300
    - Cold-start defaults (curated editorial) → top 200
    All tagged by source; dedup by title. Combined pool ~5000.

 3. L2 ranker scores all 5000 on 80 features (predicted taste match, recency, novelty,
    completion probability, historical play rate per genre). Cut to 1500.

 4. L3 ranker: 1500 through multi-task DNN with session-transformer. Outputs calibrated
    P(click), P(play|click), E[watch-time|play], P(thumbs-down|play). Composite utility.

 5. Shelf Builders create candidate shelves:
    - 'Continue Watching' (4 items, hard)
    - 'Top 10 in US Today' (trending source, top 10)
    - 'Because You Watched Ted Lasso' (BYW source on Ted Lasso anchor)
    - 'Because You Watched The Bear' (BYW on The Bear)
    - 'Comedies' (genre-affinity, MMR within shelf)
    - 'New Releases' (new-arrivals source)
    - ... ~30 candidate shelves.

 6. Page Composer:
    - computes shelf-level expected value per shelf
    - applies novelty decay (Alice has seen 'Top 10' many times)
    - enforces inter-shelf dedup (Ted Lasso appears in BYW and Comedies — keep in BYW only)
    - selects hero: highest-utility new release with valid 4K asset
    - orders shelves: Continue Watching first, then highest-EV personalized shelf, then editorial
    - applies licensing filter (US-only titles removed), maturity filter (she's an adult profile
      — no filter), 4K filter (all items valid on 4K TV)

 7. Returns page spec: hero + 20 shelves × 40 titles.

 8. Client renders first 3 shelves (above fold) from payload; lazy-loads rest on scroll.

 9. Impression logged for every card that enters viewport; click/play/watch-time events
    fire through the session. All tagged with variant_id, model_versions, shelf_source."
```

~2 minutes. Practice this until it's automatic — it's the single most-asked question.
