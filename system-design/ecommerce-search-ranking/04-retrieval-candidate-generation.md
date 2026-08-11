# 04 — Retrieval / Candidate Generation (L1)

Retrieval is where most readers (and interview candidates) under-invest attention. The ranker gets the glory, but if retrieval doesn't surface the right listing in the top-1000, no ranker will rescue it. This file treats retrieval as the first-class machine-learning problem it actually is.

Prerequisites: read `03-query-understanding.md` first — retrieval takes its enriched-query object as input. For model-family background, see `11-models-landscape.md` §11.1.

---

## 4.1 What retrieval has to do

Given an enriched query (see `03-query-understanding.md`), return ~1000 listings that maximize **recall of purchaseable intent** within a ~40 ms P95 budget.

**Why 1000?** The L3 ranker consumes 500 candidates; pages render 48 × 5 ≈ 240 listings visible. 1000 is the empirical sweet spot where recall@1000 against purchase-completing listings saturates (~98%) — going higher gives diminishing recall returns at near-linear latency cost.

**Why 40 ms?** From `02-high-level-architecture.md` §2.3 — retrieval must finish in 40 ms P95 to leave ~110 ms for ranking + re-rank + serialization inside the 300 ms SLO with headroom.

"Purchaseable intent" — not just text match. For `iphone 15 pro 256gb`, the right 1000 includes:

- Exact-model listings (head of relevance distribution).
- Accessories and bundles that buyers sometimes convert on (torso).
- Refurbished / unlocked variants (legitimate expansions).
- Cross-category "iPhone 15 pro case" — **exclude** unless the buyer's intent includes browsing.

Recall is retrieval's north star; precision is the L2/L3 ranker's job downstream.

---

## 4.2 Three retrieval arms, fused

Three complementary sources of candidates; each captures what the others miss.

### Arm A — Inverted index (BM25F — fielded lexical scoring)

Lucene-backed. The heavy-duty arm. ("Lucene" is the open-source library underlying Elasticsearch / OpenSearch / Solr — see glossary in `00-foundations-and-glossary.md` §0.3.)

**BM25F** (Best Match 25, Fielded) is the scoring function. Definition: `00` §0.3. Model family: `11` §11.1.1. Each field gets its own weight; each field's term-frequency is normalized by that field's own average length.

**Fields indexed** (with typical weights):

| Field | Weight | Why |
|-------|--------|-----|
| Title | 3.0 | Most signal per token — sellers pack title with important terms |
| Subtitle | 1.5 | Secondary — used when title overflows |
| Description | 0.5, truncated to first 2,000 chars | Noisy, so downweighted |
| Structured attributes (brand, MPN, UPC, condition, color, size) | varies | Typed lookup; exact-match with minor boost |
| Seller ID | exact | For `seller:coolrecords` scoped queries |
| Category path | soft | Category-matched docs boosted by ~2× if category prediction confident |

(MPN = Manufacturer Part Number; UPC = Universal Product Code.)

**Query processing before the index:**
- Tokenize per locale (e.g., English lowercase + light stem — Krovetz stemmer, *not* Porter which over-stems brand names; see `03-query-understanding.md` §3.3).
- Synonym map applied to query terms (`tv ↔ television`, `ps5 ↔ playstation 5`). Synonyms come from curated lists + mining co-click data (see `03-query-understanding.md` §3.9).
- Phrase-match boost on multi-word brand/model tokens (`"iphone 15"` phrase-boost — if the exact phrase appears, extra signal).
- Category-guided boost: if category predictor says 95% Cell Phones, boost docs in that category ×2.

**Sharding:** hash-by-listing-id for load balancing. **Do not shard by category** — Fashion would dominate query volume and hotspot its shard. Category-based routing also causes per-query broadcasts anyway, so no latency gain.

### Arm B — Dense vector retrieval (Approximate Nearest Neighbors)

A 768-dimensional embedding per listing, produced by a **two-tower** (also called **bi-encoder**) model — see `11-models-landscape.md` §11.1.3. A query-side tower and a listing-side tower each independently encode their input into the same vector space; similarity is cosine or dot product. Training uses `(query, clicked-listing)` pairs as positives, with **in-batch negatives** and **hard-mined negatives** (listings shown-and-skipped for this query; see `08-data-logging-pipeline.md` §8.4).

**Why 768 dimensions?** Default output size of BERT-base (12-layer transformer). Smaller (256-d) saves memory at some recall cost; larger (1024+) has diminishing returns and linear storage cost. 768 is the community standard for production dense retrieval.

Stored in HNSW (Hierarchical Navigable Small World — see `00` §0.3 glossary; algorithm: `11` §11.1.7). Typical parameters:
- `M=32` — graph connections per node.
- `efConstruction=400` — build-time search breadth (higher = better graph, slower to build).
- `efSearch=100` — query-time search breadth (higher = better recall, slower queries).

These defaults typically yield ~95% recall at 100-d neighbors for 100M-scale vectors.

**Storage derivation** (from `00` §0.4 Derivation 2):
- Per-vector: 768 × 2 bytes (fp16 half-precision) = 1,536 bytes ≈ 1.5 KB.
- 500M listings × 1.5 KB = **750 GB** of raw vectors.
- HNSW graph overhead: ~300 bytes/vector (M neighbors × 4 bytes × 2 directions + metadata) → 150 GB additional.
- **Total: ~900 GB**, rounded to 1 TB.
- Shard into 25–50 shards of 10–20M vectors each so each shard fits in ~40–60 GB of RAM (HNSW must be memory-resident for fast lookups).

**What vector retrieval catches that BM25F misses:**
- **Semantic matches.** `wireless earbuds` → finds `AirPods`, `Galaxy Buds` with no lexical overlap.
- **Misspellings & translations.** Query Understanding also handles spell correction (see `03` §3.4), but dense is a safety net.
- **Attribute implication.** `gaming laptop` → finds listings with RTX 4080 GPU + 32 GB RAM even if the title doesn't say "gaming."

**What it misses:**
- **Exact-model queries.** `MK7281A` (an MPN) — dense models routinely drop exact identifiers below position 500 because embeddings abstract away exact tokens. This is why we **must** fuse with lexical.

### Arm C — Structured / behavioral retrieval (supplementary)

For head queries and repeat buyers. Not a full arm, but a supplementary source:

- **Query → top-K precomputed listings.** From offline analysis of historical co-clicks, for each head query, a table of listings buyers converted on. Look up at query time.
- **User → last-N-viewed-in-7-days.** If the listing is still active, include.
- **Category → trending N.** The top-200 trending listings for the predicted category.

Cheap to look up (KV-store, such as RocksDB, ~2 ms). Adds 5–10% to recall@100 in offline evaluation. These are pre-joined and precomputed offline.

### Fusion — combining the arms

After candidate generation, we have three lists (lexical, dense, behavioral) that need to merge into one. Covered in model form in `11-models-landscape.md` §11.1.6.

**Reciprocal Rank Fusion (RRF).** The standard starting point:
```
score(d) = Σ_i  1 / (k + rank_i(d))
```
where `i` ranges over retrieval arms, `rank_i(d)` is the rank of document `d` in arm `i` (or infinity if absent), and `k=60` (classical default).

Why RRF: no training, no parameter tuning, no score-normalization needed (different arms have different score scales). Proven robust across domains.

**Learned fusion.** A small model taking per-arm ranks/scores as features and outputting a fused score. 1–3% recall gain over RRF. Worth it when you have operational maturity; start with RRF.

**After fusion:**
- **Dedup** near-identical listings (same GTIN, same seller, same image hash) down to one per cluster. Prevents L2/L3 from wasting budget scoring duplicates.
- **Output top 1000** to pass to L2.

---

## 4.3 Hard filters (non-negotiable) — and why they live here

Hard filters are applied **inside retrieval**, before ranking, as bitset operations on the candidate pool. Every filter that must guarantee a listing is never shown belongs here. The full list:

| Filter | What it removes | Source |
|--------|-----------------|--------|
| Inventory | `quantity_available = 0` | Listing service |
| Ships-to | Listings that don't ship to buyer's country | Listing metadata |
| Active listing | Ended / suspended / under T&S review | Listing service + T&S service |
| Buyer-applied facets | Price range, condition, free-shipping, item location | Buyer request |
| Legal / per-site policy | German weapons, Japan restricted categories, DMCA takedowns, regional bans | Policy service per site |
| Adult-content | Excluded unless per-account setting permits | User preferences |
| Blocked-seller | Sellers the buyer has blocked | User block list |
| Account-level suspensions | Listings from accounts on hold | T&S service |

### How they're implemented

Each filter is a **bitset** on the shard — one bit per document indicating whether each filter applies. Bitset AND-intersection across all filters runs in nanoseconds per document. For a 20M-listing shard, the full filter stack evaluates in microseconds.

The filter state is maintained by the indexer (file 02 §2.9). When a listing's inventory drops to zero, the CDC stream propagates an update; the indexer flips the bit in the `in_stock` bitset. Within ~5 seconds (Lucene refresh interval) the new state is visible to retrieval.

### Why these filters live at retrieval and not at re-rank

Three reasons, each sufficient on its own:

1. **Coverage of the full paginable set.** Retrieval's bitset applies to every candidate in the 500M-listing pool. Re-rank sees only 500. If legal filtering happened at re-rank, a banned listing at position 700 would serve on page 15 undetected. The filter has to touch everything that could ever be paginated to.

2. **Downstream compute waste.** If hard filters ran at re-rank, L2 would score 1000 candidates (some banned), L3 would score 500 (some banned), then re-rank would drop them. That's ~50 ms of wasted GPU/CPU time on items that will never be shown. At retrieval, banned items never enter the pipeline.

3. **Speed.** Bitset AND over 500M entries finishes faster than any filtering pass over a ranked 500-item list. Because bitsets are packed into aligned memory, modern CPUs process billions of bits per second.

### Policy is a filter, not a gradient

A common anti-pattern: "demote banned listings via a negative ranker score." Don't do this. A ranker score is probabilistic and can be overridden by other strong signals; a bitset filter is absolute. Legal compliance, inventory correctness, and shipping eligibility are binary — you serve the listing or you don't. Encoding them as ranker features opens the door to "a high enough bid pushed this item onto page 1 anyway." Bitsets prevent that.

### Soft-policy signals live elsewhere

Distinct from hard filters: soft-policy signals (suspected counterfeit, low seller trust, borderline content) are **ranker features** or **re-rank down-weights**, not retrieval filters. They reduce the probability of showing an item but don't guarantee removal. Covered in `05-ranking-ml-model.md` §5.5 and `10-tradeoffs-and-deep-dives.md`.

---

## 4.4 Freshness — the near-real-time (NRT) indexing path

Listings change constantly: price, quantity, end-of-listing, title edit. Ranking is wrong if the index lags.

**SLO:** new listing visible in search within 60 s P95, 5 min P99. Ended listings removed within 30 s.

**Pipeline:**
```
 listing change-data-capture (CDC) stream (Kafka)
        │
        ▼
 indexer workers (stateless, partitioned by listing_id)
        │
        ├─▶ write document to shard's in-memory segment
        │   (Lucene segment; refresh interval default 5 s)
        │
        └─▶ emit to embedding service
             ├─▶ compute embedding (batched, ~5 ms/listing on GPU)
             └─▶ upsert into HNSW shard
                   - HNSW updates are O(log N) but writes hold a per-shard lock
                   - Batch every 1–2 s to amortize
```

**Gotchas an interviewer or reviewer will poke at:**
- **Embedding latency on updates.** A retitled listing needs re-embedding. At 5 ms/listing × millions of edits/day, you need a GPU pool dedicated to this.
- **HNSW deletes.** HNSW graphs don't support efficient delete — instead, mark deleted (tombstone) and filter at query time. After a threshold (~5% tombstones), rebuild the shard offline and hot-swap. Pipeline owns the cadence.
- **Index version skew.** During a rebuild, new shard v2 is catching up from CDC while v1 serves. Route reads to v1 until v2 has low replication lag, then flip.

---

## 4.5 Handling head / torso / tail queries

Same retrieval infrastructure; different tuning per query segment.

| Segment | % of query volume | Strategy |
|---------|-------------------|----------|
| Head (top 10K queries) | ~30% of volume | Precomputed result sets refreshed hourly; dense arm a small lift here |
| Torso (next ~1M queries) | ~50% | Standard BM25F + dense + RRF fusion |
| Tail (single-occurrence queries) | ~20% | Higher dense-arm weight in fusion (BM25 is brittle on rare vocabulary); aggressive synonym expansion |

**Zero-result handling.** Call out as a distinct failure mode. Target < 0.5% zero-result rate on tail. Remedies (see `03` §3.12 for the cascade):
- Spell-correction escalation.
- Category backoff (broaden predicted category when strict match returns nothing).
- Related-query expansion from co-click data.

---

## 4.6 Sharding and fan-out

From `01-problem-framing.md` §1.2.4:
- 25 primary shards × 3 replicas = 75 replicas.
- Each query fans out to one replica per shard (25 parallel RPCs — remote procedure calls).
- Coordinator (the search aggregator) merges: top-k from each shard, partial-merge to global top 1000.
- P95 is bounded by the slowest shard. **Straggler mitigation:** hedged requests at P50 + 5 ms (fire a duplicate to another replica; take whichever arrives first). Costs ~6% extra load; reduces P99 latency significantly.

**Capacity planning:** a shard replica handles ~800 QPS sustainably. 100K peak QPS / 800 / 25 shards ≈ **5 replicas per shard minimum**; add headroom to 6–7 for deploys and replica failures.

---

## 4.7 Recall measurement

The single most important offline metric for retrieval. Ignored by most candidates.

**Recall@1000 against purchase-completing listings:**
- Take 30 days of search sessions that ended in a purchase.
- For each session, check if the purchased listing appears in the top-1000 returned by retrieval today (with today's models).
- Ratio of "was in top 1000" / "total purchase sessions" is recall@1000. Target ≥ 98%.

**Recall@100 against all-click listings:**
- Any click is a weaker positive but broader signal. You want the ranker to have the right 100 candidates to rank.
- Target ≥ 92%.

Break down recall by segment (head/torso/tail, category, logged-in/out, site). Tail + Collectibles is usually the worst bucket — and the place where vector retrieval earns its keep.

---

## 4.8 Deep pagination — past the first 10 pages

The "top 1000" that retrieval returns feeds the first ranking pass. But a real SERP can show pagination controls up to page 50 or more. How does the system handle `?page=20`?

### What the session cache holds

After one full pipeline run, the session cache (keyed by `SERP_id = hash(query, filters, user, timestamp)`) holds:

- **1000 candidates from retrieval**, each still passing all hard filters.
- **L2 scores** on all 1000 — computed by the L2 ranker (see `05-ranking-ml-model.md`).
- **L3 scores** on the top 500 — L3 processes only what L2 promoted.
- **Re-ranked order** (MMR, seller caps, stickiness) applied to the 500 L3-scored.

This gives two quality tiers:

| Tier | Listings | Quality | Pages served |
|------|----------|---------|--------------|
| Tier 1 | 500 re-ranked with L3 utility | Full pipeline | Pages 1–10 (positions 1–480) |
| Tier 2 | 500 with L2 scores only | Degraded (no L3, no re-rank MMR) | Pages 11–20 (positions 481–960) |

TTL: 5–15 minutes. Evicted on query/filter change or session expiry.

### Pagination cost per tier

| Page range | Strategy | Latency per page |
|------------|----------|------------------|
| 1–10 | Slice from tier-1 cache | ~10 ms (cache hit + ad injection) |
| 11–20 | Slice from tier-2 cache | ~10 ms (cache hit + ad injection) |
| 21–50 | Re-retrieve with K=5000; L2-only; no L3 | ~80 ms (cache miss, partial pipeline) |
| 51+ | **Hard cap** — pagination stops | N/A |

### The quality cliff at page 10 → page 11

Tier-1 items are sorted by L3 utility × re-rank perturbation. Tier-2 items are sorted by raw L2 score. These scores are in **different spaces** — they come from different models trained on different objectives — so they cannot be merge-sorted without a calibration layer.

Most production systems accept this cliff because:
- < 1% of users reach page 11.
- Users who paginate that deep are usually exploring, not making decisions.
- The L3 top-500 almost always contains all the purchase-worthy candidates (recall@500 from L2's ranking is very high).

Some systems address it by **calibrating L2 scores into L3's space** (isotonic regression fit on items that have both scores) so tier-1 and tier-2 can be merge-sorted. More engineering, better UX at the cliff. Not universally deployed.

### Why deep pagination degrades ranking but not filters

Hard filters (legal, inventory, ships-to) applied at retrieval touch **all 1000** in the cache. A banned listing never enters the cache in the first place, so it can't appear at page 15. Deep pagination degrades the **ranking** signal, not the **policy** guarantee.

Soft-policy signals (seller-fairness, T&S risk) are applied during re-rank on tier 1 only. Tier 2 has **no re-rank pass** — so seller caps and MMR diversity don't apply there. This is a quality tradeoff, not a safety issue.

### Hard cap — why pagination closes

Compute per incremental page past 20 rises steeply: re-retrieval with K=5000 is ~80 ms of retrieval alone, then L2 on 5000 is another 50 ms. And user-value per page plummets — conversion rate at page 30 is 100× lower than page 1. Most platforms (Google, Amazon, MegaMart) hard-cap around page 50. The UI shows "Next" as grayed out or redirects to a browse page.

### The power law of pagination

Typical user distribution across pages (e-commerce):

- ~85% of sessions: never leave page 1.
- ~8%: go to page 2.
- ~4%: pages 3–5.
- ~2%: pages 6–20.
- ~0.5%: pages 21–50.
- ~0.05%: deeper than 50.

Cache-serving 20 pages from the first pipeline run, with a hard cap thereafter, matches 99.5% of user behavior and saves enormous compute.

---

## 4.9 Common failure modes (mention unprompted)

- **Category mis-prediction cascade.** Query Understanding predicts wrong category → retrieval boosts wrong category → ranker never sees the right listings. Mitigation: pass top-3 categories with probabilities, not just argmax (`03-query-understanding.md` §3.7).
- **Embedding drift.** Query-tower trained on 6-month-old data; new trending slang misses. Listings with new brand names hash nowhere near queries. Mitigation: retrain two-tower weekly; monitor query-embedding → listing-embedding cosine distribution.
- **HNSW recall collapse.** After many inserts/deletes without rebuild, HNSW recall can drop from 0.95 to 0.80 silently. Mitigation: weekly offline recall audit against brute-force ground truth on a 100K sample.
- **Hot shard.** One shard happens to hold all the trending listings. Mitigation: hash routing (don't route by popularity); replicate hot shard +1 if telemetry shows it.
- **Synonym poisoning.** Adversarial sellers inject synonym terms into titles (`"iphone samsung galaxy pro max"`). Mitigation: synonym expansion applied to *query*, not documents; title token-count penalty in L2; separate title-quality signal.
- **Session cache staleness during flash sales.** A price drop during a 15-minute cache TTL means pages 2–20 still show the old price. Mitigation: on price-change event, invalidate affected SERP caches; accept occasional stale-price impressions for pagination depth > 5.

---

## 4.10 Key takeaways

- Retrieval ceiling bounds ranking quality; measure recall@1000 before tuning ranking.
- Three complementary arms (lexical, dense, behavioral); fuse with RRF as a strong baseline.
- **Hard filters live here** (retrieval), as bitsets — not at re-rank. Policy is not a gradient.
- Hard filters touch the full 500M-listing pool cheaply via bitset AND; applying them downstream would waste ranker compute and miss deep-paginated listings.
- **Retrieval returns 1000 candidates for the core pipeline**; 500 get L3 scoring, 500 serve tier-2 pagination. Session cache holds both tiers.
- Pagination is cache-served for pages 1–20; re-retrieval kicks in at page 21; hard cap ~page 50.
- NRT pipeline keeps freshness under 60 s; HNSW tombstone/rebuild cadence is an operational lever.
- Shard layout is hash-by-ID; category-sharding creates hotspots.
- Hedged requests reduce tail latency at a small cost.

---

## 4.11 Further reading

- `02-high-level-architecture.md` §2.2 — authoritative per-layer responsibilities; §2.10 for pagination cache.
- `11-models-landscape.md` §11.1 — full retrieval model family: lexical, learned sparse, dense bi-encoder, cross-encoder, ColBERT, fusion.
- `03-query-understanding.md` — how the enriched query that retrieval consumes is produced.
- `05-ranking-ml-model.md` — what the downstream ranker does with the 1000 candidates.
- `09-scalability-reliability.md` — per-shard capacity and failure modes in depth.
