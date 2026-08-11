# 02 — High-Level Architecture

The structure of a search-ranking system, from raw buyer query to rendered page, covered in enough depth to understand *what each layer does, what it does not do, and why*. Per-layer latency budgets are derived, not assumed. Key terms are defined inline on first use; the full glossary is in `00-foundations-and-glossary.md`.

This file is the authoritative reference for layer responsibilities. If any other file in this corpus describes a feature as living at a different layer, this file is the source of truth.

---

## 2.1 The system at a glance

```
                     ┌──────────────────────┐
 buyer query ───────▶│   Query Service      │
                     │  (stateless edge)    │
                     │  - auth, session     │
                     │  - site routing      │
                     └──────┬───────────────┘
                            │ raw query + context
                            ▼
                     ┌──────────────────────┐
                     │  Query Understanding │  ← file 03
                     │  - tokenize/normalize│
                     │  - spell correct     │
                     │  - entity recognition│
                     │  - intent classify   │
                     │  - category predict  │
                     │  - attribute extract │
                     │  - query expand      │
                     │  - query embed       │
                     └──────┬───────────────┘
                            │ enriched query object
                            ▼
                     ┌──────────────────────┐
                     │   Retrieval (L1)     │  ← file 04
                     │  ┌────────┐ ┌──────┐ │
                     │  │Lucene  │ │HNSW  │ │
                     │  │BM25F   │ │ANN   │ │
                     │  └────────┘ └──────┘ │
                     │   + behavioral       │
                     │   RRF fusion + dedup │
                     │   HARD FILTERS       │
                     │   (legal, inventory, │
                     │    ships-to, buyer   │
                     │    facets, adult)    │
                     └──────┬───────────────┘
                            │ 1000 candidates (bitset-filtered)
                            ▼
                     ┌──────────────────────┐
                     │   Ranker L2          │  ← file 05
                     │   LightGBM LambdaMART│
                     │   scores all 1000    │
                     │   ~10 µs / candidate │
                     └──────┬───────────────┘
                            │ 1000 candidates, each with L2 score
                            │ (top 500 flagged for L3)
                            ▼
                     ┌──────────────────────┐
                     │   Ranker L3          │  ← file 05
                     │   Multi-task DNN     │
                     │   scores all 500     │
                     │   GPU, ~500 µs each  │
                     └──────┬───────────────┘
                            │ 1000 candidates cached:
                            │   • top 500 with L3 utility scores
                            │   • next 500 with L2 scores only
                            ▼
                     ┌──────────────────────┐
                     │  Re-rank             │
                     │  (operates on 500    │
                     │   L3-scored items)   │
                     │  - MMR diversity     │
                     │  - seller-cap        │
                     │  - session stickness │
                     │  - soft policy signals│
                     │  (NO legal/inventory;│
                     │   those are upstream)│
                     └──────┬───────────────┘
                            │ 500 re-ranked L3 items
                            ▼
                     ┌──────────────────────┐
                     │  Page Composer       │
                     │  (per-page at render)│
                     │  - promoted-ad slots │
                     │  - pagination slice  │
                     │  - response format   │
                     └──────┬───────────────┘
                            │
                            ▼
                      page N listings → client
                            │
                            ▼ impressions, clicks, purchases
                     ┌──────────────────────┐
                     │  Event Logging       │──▶ Kafka ──▶ training / experimentation / analytics
                     └──────────────────────┘
```

**Parallel planes** that touch every component:
- **Feature store** — see `06-ml-platform-versioning.md`. Serves both online (low-latency for serving) and offline (batch, for training), with shared feature definitions.
- **Model registry** — versioned storage for all models with lineage (training data window, feature schema, metrics).
- **Experimentation platform** — see `07-experimentation.md`. Assigns sessions to variants; variants map to model and config combinations.
- **Observability** — per-layer latency metrics, per-feature distribution monitoring, per-model calibration dashboards.
- **Session cache** — holds the ranked 1000 per active SERP for pagination. See §2.10.

---

## 2.2 What each layer does — authoritative breakdown

This is the section to refer back to. For each layer: what it takes in, what it produces, what features it owns, what features explicitly do **not** belong here and why.

### 2.2.1 Query Service (edge)

**Takes in:** raw HTTP request with query string + cookies / headers.
**Produces:** authenticated request context (user ID, session ID, country/site, device, locale).

**Owns:**
- TLS termination.
- Authentication / session lookup.
- Site/locale routing (routes `megamart.de` traffic to EU retrieval fleet).
- Request rate limiting and abuse throttling.
- Propagating a trace ID through the pipeline.

**Does not do:**
- Query interpretation (that's Query Understanding).
- Any ML.
- Any business logic about what results to show.

**Why:** the edge layer is about transport and identity. Keeping it free of domain logic lets it scale independently and be replaced by different edge providers (CDN vendors, regional PoPs) without rewriting the search stack.

### 2.2.2 Query Understanding

**Takes in:** raw query string + request context.
**Produces:** enriched query object — a structured record with corrected text, tokens, detected entities, intent class, category distribution, extracted attributes, expansion terms, 768-d query embedding. See `03-query-understanding.md` for the full structure.

**Owns:**
- Language detection.
- Tokenization, normalization (case, Unicode, diacritics), conservative stemming.
- Spell correction (SymSpell candidate generation → learned reranker → optional neural fallback).
- Named-entity recognition (brand, model, attribute values).
- Intent classification (specific-product / browse / accessory-for / gift / etc.).
- Category distribution prediction (top-K with probabilities, not argmax).
- Attribute extraction (size, color, condition, storage, etc.).
- Synonym / translation expansion.
- Query embedding generation (two-tower query-side).
- Query performance prediction (optional).

**Does not do:**
- Retrieval or filtering of listings (it never touches the catalog).
- Scoring of listings.
- Ad auction.
- Personalization feature joins (those happen at the ranker layer, using the session-context fields the Query Service already loaded).

**Why:** Query Understanding is a pure transformation from string to enriched object. Its outputs are consumed by downstream layers that each need one or more pieces. Keeping it pure makes it cacheable — identical queries in a short window can reuse the enriched object (hit rate 60–90% on head queries).

### 2.2.3 Retrieval (L1)

**Takes in:** enriched query object.
**Produces:** 1000 candidate listings, each with an L1 fusion score. All 1000 are guaranteed to pass every hard filter.

**Owns:**
- **Lexical retrieval** — BM25F scoring across title, description, attributes, seller ID, category path. Per-field weights and length normalization.
- **Dense retrieval** — HNSW approximate nearest neighbor search over 768-d listing embeddings.
- **Behavioral retrieval** — precomputed top-K listings per head query, per category, per user recent-view.
- **Fusion** — Reciprocal Rank Fusion (RRF, k=60) or learned fusion across the three arms.
- **Hard filters (bitset AND against the candidate pool):**
  - Legal / per-site policy (German weapons, Japan regulated categories, etc.).
  - Regional takedowns and DMCA.
  - Inventory (quantity > 0).
  - Ships-to (ships to buyer's country).
  - Active listing (not ended, not suspended, not under T&S review).
  - Buyer-applied facet filters (price range, condition, free-shipping, item location, etc.).
  - Adult-content filter per account setting.
  - Blocked-seller filter per buyer.
- **Near-duplicate dedup** (same GTIN, same seller-image-hash) — collapse to one representative.
- **Sharding** — hash-by-listing-ID fan-out across 25 shards.
- **Fan-out tail mitigation** — hedged requests at P50 + 5 ms to a second replica per shard.

**Does not do:**
- Ranking-ML scoring (L2/L3's job).
- Promoted-ad retrieval (separate auction system; see ad-ranking folder).
- Session-aware reordering (that's re-rank's job).
- User personalization scoring (ranker's job).

**Why hard filters live here and not at re-rank:** retrieval bitsets are the cheapest way to guarantee a filter touches every candidate. Legal filtering at re-rank would mean (a) L2 and L3 waste compute on items that will be removed, (b) deep-pagination positions could still surface banned items if re-rank only looks at the top 500. Pushing hard filters to retrieval is the *correct architectural choice*, not an optimization.

### 2.2.4 Ranker L2 — Lightweight ranker

**Takes in:** 1000 L1-filtered candidates + enriched query + user context + listing features.
**Produces:** 1000 candidates, each with a calibrated L2 score. The top 500 are flagged for L3; all 1000 are retained in the session cache with L2 scores.

**Owns:**
- Scoring with LightGBM LambdaMART — 200–300 gradient-boosted trees trained on click/purchase data with pairwise LambdaRank loss targeting NDCG@10.
- Input features: ~80 hand-crafted tabular features (BM25 score from L1, embedding cosine, price vs. category median, seller DSR, seller defect rate, historical CTR at 7/30 days, condition, shipping-time, listing-age).
- Cheap, interpretable (SHAP values), trainable daily.

**Does not do:**
- Filtering (retrieval's job).
- Deep-feature scoring (L3's job).
- User-history sequence modeling (L3's job).
- Calibrator layer (separate artifact, applied as part of scoring).

**Critical clarification:** L2 does **not** "cut 1000 to 500." L2 *scores* all 1000. The top 500 by L2 score are forwarded to L3; the bottom 500 retain their L2 score and sit in the session cache for deep-pagination tier-2 service. See §2.10.

**Why L2 exists:** scoring all 1000 with a heavyweight DNN would cost ~500 ms (500 µs × 1000) — blows the budget. L2 is cheap enough (~10 µs × 1000 = 10 ms) to score everything, and strong enough to confidently identify which 500 deserve L3's expensive attention.

### 2.2.5 Ranker L3 — Heavy ranker

**Takes in:** top 500 L2-scored candidates + enriched query + user context + listing features + user-history sequence + image embeddings.
**Produces:** 500 candidates, each with calibrated probabilities from multiple heads: P(click), P(purchase | click), P(return | purchase), P(complaint | purchase). Combined via a learned utility function into a single score.

**Owns:**
- Multi-task deep neural network (roughly 50 M parameters, INT8 quantized).
- Session-transformer encoder over user's last 50 interactions.
- Cross-features between query and listing (dense features interacting with embeddings).
- Multi-task heads with per-head calibration (isotonic regression, daily refit).
- Utility computation (weighted combination of head outputs; weights are config, A/B-tested).

**Does not do:**
- Filter out listings (even very low scores stay; re-rank may still surface them).
- Re-score the 500 that L2 ranked below its top 500 (those carry L2 scores only).
- Apply business rules (re-rank's job).
- Handle diversity constraints (re-rank's job).

**Critical clarification:** L3 does **not** "return the top 100." L3 produces a utility score for every one of the 500 candidates it receives. The "top 100" is what page 1 + 1 page of scroll will visually render; the other 400 L3-scored items go into the session cache and serve pages 2–10 without needing any re-scoring.

**Why L3 exists:** the heaviest compute investment is justified only where ranking order matters most — the top ~100 positions the user will actually see. By only admitting 500 candidates to L3 (from L2's triage of 1000), we bound the GPU cost at ~50 ms/query while extracting full value from the deep model where it matters.

### 2.2.6 Re-rank

**Takes in:** 500 L3-scored candidates.
**Produces:** 500 re-ordered candidates. Same 500, different order (possibly with ≤ a few dropped for soft-policy reasons).

**Owns:**
- **Diversity — MMR (Maximal Marginal Relevance).** Greedy reordering weighting L3 relevance against similarity to already-selected items. Parameter λ ≈ 0.8 (strong relevance, modest diversity).
- **Seller-diversity caps.** E.g., "no more than 3 listings per seller in top 20." Enforces marketplace-fairness goals the ranker doesn't see per-item.
- **Session stickiness.** Tiebreaker that prefers the order shown in the prior session of this user's search, for close L3 scores. Prevents reshuffling on refresh.
- **Soft-policy signals.** Down-weights from T&S risk score, counterfeit suspicion, low seller-trust — not removal (that's a retrieval filter), but demotion.
- **Session-seen / 24-hour dedup.** Removes listings this user already saw this session or yesterday.

**Does not do:**
- Legal filtering / inventory / ships-to (retrieval already did those; every item reaching re-rank is already servable).
- Ranking-ML scoring (that was L3).
- Promoted-ad injection (that's the page composer's job at render time).
- Deep-pagination tier-2 service (re-rank touches only the 500 L3-scored set; tier-2 uses raw L2 order on the next 500).

**Critical clarification:** re-rank is a **perturbation of L3 order**, not a replacement. With λ=0.8 MMR and bounded seller caps, the final order retains ~85% Kendall-tau agreement with pure L3 order. L3's relevance is the skeleton; re-rank adds the muscle.

**Why re-rank exists:** L3 optimizes per-item utility. It doesn't see session-level concerns (diversity, stickiness), marketplace-level concerns (seller fairness), or cross-listing concerns (10 near-duplicates from one seller). Re-rank injects these objectives without retraining the model.

### 2.2.7 Page Composer

**Takes in:** re-ranked 500 + requested page number N + promoted-ad candidates from the ad system.
**Produces:** the N-th page's payload for the client (typically 48 listings with rendered metadata).

**Owns:**
- Slicing the re-ranked 500 at positions `(N-1)*48 + 1` through `N*48`.
- Injecting promoted-ad slots at designated positions (e.g., positions 2, 5, 8 on page 1; different schedule on later pages). Organic items shift down by one per ad inserted above.
- Assembling the response payload — listing metadata, image URLs, price, seller info, shipping estimate.
- Pagination metadata (total count, current page, next-page URL).

**Does not do:**
- Organic ranking (all done before this point).
- Ad auction / bidding (separate system; see ad-ranking folder).
- Re-sorting based on page number.

**Why separate from re-rank:** promoted-ad injection is a **per-page** concern; re-rank is a **full-ranked-set** concern. Re-rank decides the organic order once; the composer applies the organic order to each page and weaves ads in where they belong for that specific page. This cleanly separates "what is the ordered list?" from "what is served for page N?"

### 2.2.8 Event Logging

**Takes in:** impression events (viewport entry), click events, dwell-time events, conversion events (delayed, from checkout).
**Produces:** Kafka records with full context — request_id, SERP_id, listing_id, position, L3/L2 scores, model versions, feature schema version, variant_id.

**Owns:**
- Asynchronous firing (non-blocking for SERP response).
- Schema validation.
- 1% sampled full-feature-vector logging for reproducibility.
- Dedup within session on re-impression events.

**Does not do:**
- Label generation (that's the offline pipeline; see `08-data-logging-pipeline.md`).
- Transformation of events (raw events to the lake; downstream does the rest).
- Enforcement of retention policies (those happen at the lake layer).

---

## 2.3 Why multi-stage ranking (L1 → L2 → L3)

The interviewer will ask "why not one model?" The answer is **economic**, not algorithmic.

A single heavyweight DNN scoring all 1000 candidates at 500 µs/candidate would take 500 ms — already over the total SLO. Splitting into cascaded stages lets us spend the expensive compute only where it matters most.

Cost math:
- **L1** at ~100 µs per considered candidate × parallel shards = 30–40 ms total.
- **L2** at 10 µs × 1000 candidates = 10 ms (CPU).
- **L3** at 500 µs × 500 candidates batched on GPU = 50 ms.
- **Sum: ~100 ms** of ranking compute, within the 300 ms SLO even after query understanding (~20 ms), re-rank (~10 ms), serialization (~10 ms), and network overhead.

**Recall bound (repeating because it matters):** L3's quality is bounded above by L2's top-500 quality, which is bounded above by L1's top-1000 recall. If L1 doesn't surface a purchase-worthy listing into the top 1000, no downstream stage recovers it. Target recall@1000 ≥ 98% against held-out purchases. See `04-retrieval-candidate-generation.md` §4.7.

---

## 2.4 Per-component latency budget

Every number derived from the component's work.

| Component | Latency budget (P95) | Derivation |
|-----------|----------------------|------------|
| Query Service (edge) | 5 ms | TLS termination + auth lookup (~2 ms) + session fetch (~3 ms) from Redis-class store |
| Query Understanding | 20 ms | Sum of stages: tokenize 0.5 ms + spell 4 ms + NER 3 ms + intent/category 4 ms + attributes 1 ms + expansion 1 ms + embedding 5 ms. See `03` §3.2 |
| L1 Retrieval | 40 ms | Fan-out to 25 shards; P95 ≈ P99 of one shard; per-shard ~30 ms on BM25F + HNSW; hedged requests at P50+5 ms reduce tail |
| L2 Ranker | 30 ms | 1000 candidates × ~10 µs GBDT scoring = 10 ms raw; +20 ms feature-store fetch (parallelized across candidates) |
| L3 Ranker | 80 ms | 500 candidates batched on GPU: ~50 ms forward pass at INT8; +20 ms feature fetch (partially overlapped); +10 ms network RTT to GPU pool |
| Re-rank | 10 ms | Over 500 items: legal/dedup pre-checks 1 ms + MMR greedy (48 × 500 × 128-d similarity) ~1 ms + seller-cap check 0.5 ms + stickiness 0.3 ms + bookkeeping 2 ms. Under 5 ms real; 10 ms budget leaves slack |
| Page Composer | 10 ms | Slice re-ranked 500 for requested page + promoted-ad injection + payload assembly |
| Serialization + response | 10 ms | JSON encode ~48 listing payloads + headers |
| Network + edge return | ~15 ms | In-DC return, load balancer, edge proxy |
| **Total P95** | **~220 ms** | Inside 300 ms SLO with ~80 ms headroom |

The ~80 ms headroom is the incident-day friend. Designing to ~75% of SLO under normal conditions is standard reliability discipline.

**Hedged requests** (see `00` §0.3): after P50 + 5 ms from a shard, fire a duplicate to another replica. Costs ~5–10% extra load, reduces P99 latency substantially.

---

## 2.5 Per-component ownership and release cadence

| Component | Owner | Release cadence | Failure-mode fallback |
|-----------|-------|-----------------|----------------------|
| Query Service | Edge/platform team | Weekly | Fall back to minimal session; degraded personalization |
| Query Understanding | Query team | Weekly (configs more often) | Skip stages that failed; retrieval takes raw tokens |
| L1 Retrieval | Search infra | Index rebuild weekly, delta near-real-time | Shard timeout → partial results (95% of expected candidates) |
| L2 Ranker | Ranking ML | Twice per week (shadow → canary → ramp) | Skip L2; pass L1 top 500 by fusion score directly to L3 |
| L3 Ranker | Ranking ML | Weekly (shadow → canary → ramp) | Skip L3; re-rank operates on top 500 by L2 score instead |
| Re-rank | Ranking platform | Daily (config-driven) | Config rollback; rules engine default deny |
| Page Composer | Platform | Daily | Fall back to static template, no ads if auction down |
| Feature store read | ML platform | Continuous | Per-feature defaults; ranker trained with masking |

**Hard rule:** no layer ever returns an HTTP 500 to the SERP. A degraded SERP with 48 L1-ordered listings beats a blank error page. Every layer has a defined fallback, tested in pre-prod shadow traffic.

---

## 2.6 Stateless vs stateful

- **Stateless** (horizontal scaling by replica count; blue/green deploys): Query Service, Query Understanding, L2 ranker, L3 ranker, Re-rank, Page Composer.
- **Stateful** (capacity planning is careful; mass replacement is risky): Retrieval shards (hold the index), feature store, model registry, session cache.

Deploy velocity asymmetry matters: ranking models change weekly, indexes change daily (delta updates by the minute), feature-schemas change quarterly. Design accordingly — versioning is tightest at the fastest-moving boundary (the model layer).

---

## 2.7 Data flow — two loops with different time horizons

**Request path (milliseconds):** buyer → CDN → Query Service → Query Understanding → L1 → L2 → L3 → Re-rank → Page Composer → buyer. Synchronous, bounded by SLO.

**Learning path (hours to days):** impressions / clicks / purchases → Kafka → stream enrichment → feature lake → label generation → offline training → model registry → shadow eval → canary → ramp → serving.

Crucially, the two loops are **coupled**: the training data for the next ranker is collected by the current ranker. Changing the ranker changes the training distribution — feedback loops are real. Counterfactual correction (inverse propensity scoring, see `08-data-logging-pipeline.md`) or exploration (see `10-tradeoffs-and-deep-dives.md`) mitigates.

---

## 2.8 Boundaries with adjacent teams

| Team | You consume | You emit |
|------|------------|----------|
| Listing service | Listing change-data-capture stream (Kafka) | Nothing — read-only for us |
| Catalog / ePID (MegaMart Product ID) | Query → candidate product IDs | Nothing — catalog team owns canonical IDs |
| Trust & Safety | Per-listing risk score, per-seller defect rate | Impression logs for retroactive detection |
| Personalization | User embedding, browse history features | Search-interaction events (for their training) |
| Ads / Promoted Listings | Promoted-ad candidates with bid × quality score | Organic scores (context for ad blending) |
| Vision | Image embeddings per listing | Query → category distribution (weak signal for vision labels) |

Naming boundaries prevents the conversation from drifting into "now design the fraud system."

---

## 2.9 Write path — the indexing pipeline

```
 seller creates/updates listing
        │
        ▼
 Listing service (source of truth)
        │
        ├─▶ change-data-capture (CDC) stream → Kafka
        │      │
        │      ├─▶ indexer (batch, full reprocess — owns correctness, schema migrations)
        │      └─▶ indexer (delta stream, near-real-time, < 60 s P95)
        │             │
        │             ├─▶ Lucene inverted index (text fields)
        │             └─▶ embedding pipeline
        │                    │
        │                    ├─▶ content embedder (text + image)
        │                    └─▶ HNSW vector index insert/update
        │
        └─▶ image pipeline → image embedding → feature store
```

**Two indexers.** Batch rebuild owns correctness and schema migrations (weekly cycle). Near-real-time (NRT) delta stream owns freshness (< 60 s). They write to the same index version; delta is the authority between rebuilds. Standard Lucene / Elasticsearch / Vespa pattern.

**Delete semantics.** End-of-listing (sold, seller ends, T&S pull) must remove from index within ~30 s or we ship sold-out listings. Tombstone events propagate through the CDC stream with high priority.

**HNSW deletes are tombstones.** HNSW graphs don't support efficient delete — mark deleted, filter at query time. Periodic rebuild (e.g., weekly) compacts tombstones. Owned by the indexing pipeline; see `04-retrieval-candidate-generation.md` §4.4.

---

## 2.10 Pagination and session cache

After the cascade runs once, the session holds a ranked set that serves many pages.

### What's cached

For each active SERP (keyed by `SERP_id = hash(query, filters, user, timestamp)`), the session cache holds:

- **Tier-1 set: 500 L3-scored listings.** Re-ranked (MMR / stickiness / seller caps applied). This is the high-quality set.
- **Tier-2 set: 500 more listings** with L2 scores only — the ones L2 didn't promote to L3.
- **Hard-filter state** — which listings passed or failed each filter (already pre-applied at retrieval; mostly for debugging).
- **Model versions used** for reproducibility.

TTL: 5–15 minutes. Evicted on query/filter change.

### How pagination works

| Page | Source | Quality tier | Latency |
|------|--------|--------------|---------|
| 1 (positions 1–48) | Tier-1 L3-scored, re-ranked | Full | ~50 ms (cache hit) |
| 2–10 (positions 49–480) | Tier-1 L3-scored, re-ranked | Full | ~10 ms (cache hit, no re-rank re-run) |
| 11–20 (positions 481–960) | Tier-2 L2-only scored | Degraded | ~10 ms (cache hit) |
| 21+ | Re-retrieval with K=5000; L2-only scoring; no L3 | Heavily degraded | ~80 ms (re-run) |
| Beyond ~50 | **Hard cap** — pagination closes | N/A | N/A |

**Tier-1 to tier-2 transition** (page 10 → page 11): there's a quality cliff because L3 and L2 scores are in different spaces. Most production systems accept this because < 1% of users paginate past page 10.

**Hard cap** at page ~50: most platforms (Google, Amazon, MegaMart) cap deep pagination. Compute per incremental page rises steeply while conversion drops to near-zero. Hard cap returns empty page or "Next" button grayed out.

### Promoted-ad injection with pagination

Ad slots differ per page (typically more ads on page 1, fewer on deep pages). The page composer runs independently for each page requested, consuming the session cache's organic order and the fresh ad auction for that specific page.

---

## 2.11 Request walkthrough — "what happens when a buyer types a query"

Practice this narrative until automatic. Delivers in ~90 seconds.

> Buyer types `iphne 15 pro 256gb` and hits search.
>
> **Edge.** Request hits the edge (TLS termination, geo-routing). Identity resolved (logged-in? device ID? country?). Session context loaded (last-scrolled position, recent activity). ~5 ms.
>
> **Query Understanding.** Tokenize and normalize (`iphne 15 pro 256gb` → 4 tokens). Spell-correct (`iphne` → `iphone` via SymSpell candidate gen + reranker). Named-entity recognition flags `iphone 15 pro` as product entity, `256gb` as storage attribute. Intent classifier: specific-product, high confidence. Category predictor: Cell Phones > iPhone at 95%. Attribute extraction: brand=Apple, model=iPhone 15 Pro, storage=256 GB. Synonym expansion applies learned equivalents. Query embedding (768-d vector) computed by the query-tower encoder. ~20 ms.
>
> **Retrieval (L1).** Fan-out to all 25 shards. Each shard runs in parallel: BM25F over title/description/attributes with per-field weights; HNSW nearest neighbors on the 768-d query embedding; hard-filter bitset AND for ships-to-US × in-stock × not-banned × buyer-facets × adult-off. Returns top ~80 per shard. Coordinator merges via Reciprocal Rank Fusion (k=60), dedupes near-duplicates (same GTIN, same image hash), returns top 1000. Every returned listing is already legally-servable and in-stock. ~40 ms.
>
> **L2 ranker.** LightGBM LambdaMART scores **all 1000** on ~80 features (BM25 score from L1, embedding similarity, seller trust, price vs. category median, historical CTR at 7/30 days, condition, shipping-time, listing-age). Top 500 by L2 score are flagged for L3; the other 500 retain their L2 scores for potential tier-2 pagination. ~30 ms.
>
> **L3 ranker.** Multi-task DNN on GPU takes the 500 flagged, joins user-history sequence (transformer over last 50 interactions from session service), image embeddings, and full feature vector. Produces calibrated P(click), P(purchase | click), P(return | purchase), P(complaint) per listing. Combined via a learned utility function into a per-listing utility score. **All 500 are scored** — not just the top 100. ~80 ms.
>
> **Re-rank.** Over the 500 L3-scored items: MMR diversity pass (λ≈0.8 — strong relevance, modest diversity); seller-cap enforcement (max N per seller in top 20); session stickiness tiebreaker; soft policy down-weights (T&S risk, low trust). Output: 500 re-ordered items. **Legal filters, inventory, ships-to already happened at retrieval; re-rank doesn't touch them.** ~10 ms.
>
> **Page composer.** Take positions 1–48 from the re-ranked 500 for page 1. Inject promoted-ad slots at positions 2, 5, 8 (organic items shift down by 3). Assemble payload with listing metadata, images, prices. ~10 ms.
>
> **Response.** Serialize 48 listings + pagination metadata. ~10 ms. Total server P95: ~205 ms; with network, ~220 ms.
>
> **Cache state after response.** Session cache holds the full 500 re-ranked L3-scored list plus the other 500 L2-only-scored. Pages 2–10 served from this cache without re-running the pipeline.
>
> **Logging.** Impression event per listing fires into Kafka the moment the page is rendered. Click/purchase events fire on user interaction. All tagged with `SERP_id`, model versions, feature schema version, variant ID, position.

---

## 2.12 What to take away

- **Eight request-path stages** (not six): edge → query understanding → L1 retrieval → L2 → L3 → re-rank → page composer → logging.
- **Multi-stage ranking** is economic: one heavyweight model can't fit the latency budget.
- **Retrieval recall** is the ceiling of final page quality — measure recall@1000 against purchases.
- **L2 scores all 1000**, not just the top 500. Top 500 go to L3; bottom 500 sit in cache for tier-2 pagination.
- **L3 scores all 500**, not just the top 100. Top 100 is what page 1 renders; the rest fill pages 2–10.
- **Re-rank operates on 500**, applying diversity and stickiness. It does **not** do legal/inventory/ships-to filtering — those are retrieval's job via bitsets.
- **Page composer** applies promoted-ad injection per page, and is distinct from re-rank.
- **Hard filters live at retrieval** for three reasons: they touch every candidate cheaply, they don't waste downstream compute, and they protect deep pagination.
- **Session cache** holds ranked 1000 with two quality tiers; pagination within ~20 pages is a cheap lookup.
- **Every layer has a defined fallback**; search never returns 500.
- **The write path is first-class** (NRT indexing, dual batch+delta indexers, HNSW tombstoning).
- **Learning and serving loops are coupled**; feedback loops need attention.
