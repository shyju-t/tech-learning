# 01 — Problem Framing

Whether reading for learning or preparing for interview, the first 10 minutes of thinking about a system are the most leverage-per-minute. In this file, we clarify what's being built, derive every quantitative number from first principles, and set the objectives that guide every subsequent decision.

If you haven't read `00-foundations-and-glossary.md`, read it now for the terminology glossary and the derivation patterns. This file depends on it.

---

## 1.1 Clarify the problem

Before drawing any architecture, pin down what we're building. In an interview, ask these questions; in real life, stakeholders answer them implicitly through the tickets they file. State assumptions explicitly so the reader can disagree with them.

- **Scope:** The default-sort ranking of MegaMart search results (called "Best Match" in product). Other sorts — Price+Shipping, Newly Listed, Ending Soonest — share retrieval but not ranking. *Assumption: Best Match only.*
- **Surface:** Web SERP (search engine results page) and mobile app SERP. Typeahead / suggest-as-you-type is a different system with a stricter latency budget (30 ms P99) and different UI; out of scope. *Assumption: web + app SERP.*
- **Site (locale):** MegaMart operates on ~20 domain variants (MegaMart.com US, MegaMart.de Germany, MegaMart.co.uk UK, MegaMart.com.au Australia, MegaMart Motors, etc.). Each has different catalogs, different legal filters, and often different per-site models. *Assumption: MegaMart.com (US), architecture generalizable per-site.*
- **Personalization:** Logged-in users vs logged-out. Cold-start (new or anonymous buyers) is ~40% of sessions on MegaMart — this is not an edge case. *Assumption: support both; treat cold-start as a first-class concern.*
- **Latency service-level objective (SLO):** What does "page loads fast enough" mean numerically? End-to-end P95 is the conventional target (95th percentile latency). *Assumption: 300 ms P95 server-side, which leaves ~300 ms headroom for client networking inside a typical 600 ms total user-perceived page-load target. Ranking alone: 150 ms P95.*
- **Catalog size:** How many active listings are we indexing? *Assumption: ~500M on MegaMart.com (publicly-reported ballpark as of mid-2020s), ~1.5B globally.*
- **Traffic:** Peak queries per second (QPS). *Assumption: ~50–100K QPS peak on the core search path, growing 10–15% year-over-year.*
- **Primary objective:** What metric is this system optimizing? CTR, conversion rate, gross merchandise bought (GMB), buyer lifetime value (LTV)? Different choices cascade into different rankers, different labels, different guardrails. *Assumption: GMB per search session, long-horizon. Short-term proxy: conversion rate per session. Guardrails: CTR, seller-exposure Gini coefficient, latency, revenue from promoted listings.*

Good Staff candidates *drive* this phase — ask, then state assumptions. Don't wait for the interviewer to spoon-feed requirements.

The canonical one-sentence restatement:

> "Design the system that, given a buyer query on MegaMart.com, returns a ranked page of up to 240 listings optimizing long-term Gross Merchandise Bought subject to a 300 ms P95 latency constraint and seller-exposure fairness."

Why 240? A typical SERP renders 48 listings per page (web) or 50 (mobile) and paginates 5 pages deep before users abandon. 48 × 5 ≈ 240. Number derived, not invented.

---

## 1.2 Scale math — every number derived

These numbers drive every subsequent sizing decision. Memorize the logic, not the values; you should be able to re-derive any of them from scratch.

### 1.2.1 Query volume

**Claim:** ~50K average QPS, ~100K peak QPS.

Derivation:
- MegaMart has ~130M active buyers (publicly reported).
- Active buyers' search cadence: ~4 searches/buyer/week on average (rough — light users once a month, heavy users multiple times per day). ~4 × 130M / 7 = 74M searches/day, ~860 searches/sec average, call it a few thousand QPS baseline.
- Wait, that's for buyers. MegaMart sees a lot of unsigned / logged-out traffic too (browse, price-check). Total search traffic is 5–10× buyer-only: ~25–50K QPS average.
- Peak is usually 2× average (weekday evenings, weekends). So ~100K QPS at peak.

(These are back-of-envelope from public info. Actual MegaMart numbers may differ by a factor of 2; the architecture conclusions are robust to that.)

### 1.2.2 Catalog size and index storage

**Claim:** ~500M active listings on MegaMart.com; ~1.5 TB on disk.

Derivation:
- 500M listings is a reasonable public number.
- Per-listing indexed document size: see derivation in §0.4 of `00-foundations-and-glossary.md`. ~3 KB raw, ~1.5 KB on disk after LZ4/ZSTD compression.
- 500M × 1.5 KB = 750 GB on disk for the primary text index.
- Add: structured docvalues (numeric features), postings lists, term dictionary, norms: ~2× overhead → ~1.5 TB on disk total for a primary-only index.
- Replicated 3× for high availability → **~4.5 TB** of index storage across replicas.

### 1.2.3 Embedding storage

**Claim:** ~750 GB of dense vectors for 500M listings.

Derivation:
- Embedding dimension: 768. Typical for a fine-tuned BERT-family bi-encoder (see `11-models-landscape.md` §11.1.3).
- Storage per vector: 768 × 2 bytes (fp16, half precision) = 1,536 bytes ≈ 1.5 KB.
- 500M × 1.5 KB = **750 GB** raw vectors.
- HNSW graph overhead: each vector stores ~32 neighbor indices × 4 bytes = 128 bytes, plus level metadata ~170 bytes, plus forward/back links overhead → ~300 bytes/vector. 500M × 300 B = **150 GB** of HNSW graph.
- Total embedding + graph: **~900 GB**; round to 1 TB with operational headroom.

### 1.2.4 Shard count and retrieval latency

**Claim:** 25 retrieval shards, each ~20M listings.

Derivation:
- Per-shard target: ~20M listings. Why?
  - A BM25 traversal over ~100–200 posting lists (tokens per query after expansion) on 20M documents fits comfortably in memory and delivers P95 ~30 ms per shard on cache-hot data.
  - Below 20M, you have too many shards → fan-out overhead dominates.
  - Above ~50M, single-shard latency gets uncomfortable on tail queries.
  - 20M is the empirical sweet spot.
- 500M / 20M = 25 shards.
- Replicate 3× for HA: 75 shard replicas total.
- Round up for deploy/failure headroom: ~100 shard replicas deployed.

### 1.2.5 Candidate counts — 1000 retrieved; 500 L3-scored; 48 visible per page

**Claim:** Retrieval produces 1,000 candidates. L2 scores all 1,000. L3 scores the top 500 flagged by L2. Page 1 renders 48 listings.

A careful framing of the cascade — the common "1000 → 500 → 100" shorthand is misleading because nothing is *filtered out* at each stage; what changes is *which candidates the next stage invests scoring effort on*.

Derivation of each number:

- **1,000 at retrieval** chosen to achieve recall@1000 ≥ 98% against purchase-completing listings (measured offline — see `04-retrieval-candidate-generation.md` §4.7). Going higher (2,000, 5,000) gives diminishing recall returns at ~linear latency cost.
- **L2 scores all 1,000** because the marginal cost of scoring 1000 vs. 500 is ~5 ms (LightGBM at ~10 µs/candidate), and having L2 scores on all 1000 enables the session cache to serve tier-2 pagination past position 500 without re-retrieval.
- **500 flagged for L3** so the heavy DNN spends its ~50 ms GPU budget where it matters — the positions users actually compare. L3 at 500 × 500 µs = 250 ms sequential, ~50 ms batched on one GPU.
- **L3 scores all 500**, not "keeps top 100." The "top 100" you see quoted elsewhere is a *rendering* number (page 1 + scroll ≈ 100 positions users look at). L3 outputs scores for all 500 it receives; those 400 that aren't on page 1 fill pages 2–10 without any re-scoring.
- **48 per page** because that's the standard commerce SERP density (varies by surface: mobile 50, desktop 48, TV 30).

The full pipeline output in cache: 1000 candidates, with 500 carrying L3 utility scores and the other 500 carrying only L2 scores. Pagination within this cache spans ~20 pages before needing re-retrieval (see `02-high-level-architecture.md` §2.10).

### 1.2.6 Ranker throughput

**Claim:** L2 at ~10 µs/candidate; L3 at ~500 µs/candidate (GPU batched).

Derivation: see `00-foundations-and-glossary.md` §0.4 (Derivation 3).

- L2: 1,000 candidates × 10 µs = 10 ms per query, fits in the 30 ms L2 budget.
- L3: 500 candidates × 500 µs = 250 ms sequential — impossible. Batched on GPU, effective rate ~500 µs/candidate amortized → with 500 candidates on one forward pass, ~50 ms GPU time per query plus transfer. Fits in the 80 ms L3 budget.

### 1.2.7 Training data volume

**Claim:** 120B impression rows/day logged.

Derivation: see `00-foundations-and-glossary.md` §0.4 (Derivation 5).

- 4.3B searches/day × ~30 logged impressions/search = ~130B impressions/day, rounded to 120B.
- Raw log size at ~400 B/row: ~48 TB/day raw; ~12 TB/day compressed.

### 1.2.8 Training sample for weekly retrain

**Claim:** ~30–60 TB hydrated feature vectors per weekly training cycle.

Derivation:
- From 120B impressions/day × 7 days = 840B impressions in a training window.
- Sample to ~5% to keep the training set manageable: ~42B rows.
- Hydrate with ~200 features × ~4 bytes/feature = ~800 bytes per row → 34 TB.
- Add embedding and sequence features (larger) → total ~30–60 TB.

These are the numbers to hold in your head. The logic behind them matters more than the exact values.

---

## 1.3 Success metrics

Don't say "CTR." Layer them.

### Primary (business-aligned)

- **Gross Merchandise Bought (GMB) attributed to search.** Dollar value of purchases where the last clicked surface before purchase was a search SERP. Attribution window: 14 days. This is the north-star metric.
- **Conversion rate per search session.** Fraction of search sessions ending in a purchase.

### Secondary (user-experience)

- **Normalized Discounted Cumulative Gain at 10 (NDCG@10).** Standard IR metric for ranking quality on an offline judgment set. Ranges 0–1; typical production values in 0.4–0.6 range for e-commerce. See `00-foundations-and-glossary.md` for formal definition.
- **Search abandonment rate.** Fraction of sessions where the user issued a query and left without clicking anything.
- **Query reformulation rate.** Fraction of users who issue a second query within 30 seconds of the first — a proxy for dissatisfaction.

### Guardrails (must not regress)

- **P95 latency** across the full pipeline.
- **Shard error / timeout rate.**
- **Seller-exposure Gini coefficient.** A Gini of 0 means perfectly equal seller exposure; 1 means one seller takes everything. Most e-commerce platforms run around 0.4–0.6. Movement > ±0.03 week-over-week is meaningful.
- **New-listing impression share.** Percentage of impressions going to listings < 7 days old. Supply-health metric — falls below threshold and content acquisition teams / sellers revolt.
- **Buyer complaint / counterfeit report rate** in top 10 results.

### Counter-metrics (catch gaming)

- **Promoted listings revenue.** If this spikes unexpectedly, ranking might be over-rewarding sponsored placement.
- **Too-cheap outlier rate.** Counterfeits are often 30%+ below market; guard top-N.

### How the metrics interact

- GMB is the north star.
- NDCG is a fast proxy for training and offline evaluation.
- Guardrails are hard constraints — any A/B that regresses them loses, even if GMB is up.
- The discipline: **"we will not ship a win on GMB that regresses seller-exposure Gini by more than 2%."** State brakes explicitly, in numbers.

---

## 1.4 Non-goals (call these out)

Saying what's *out* of scope prevents the interviewer (or engineering peers, in real life) from dragging you into rabbit holes.

- **Inventory management / listings database.** We consume from the listing service, we don't own item CRUD.
- **Query autocomplete / typeahead.** Different team, different index, different SLO (30 ms P99).
- **Trust & Safety / fraud detection pipeline.** We consume a per-listing risk score, we don't compute it.
- **Payments / checkout.** Downstream, opaque to us.
- **Image understanding.** We consume pre-computed image embeddings from the vision team.
- **Personalization feature store.** We consume user embeddings and features; a sibling team operates them.

---

## 1.5 Hard constraints the interviewer may not volunteer

Flagging these unprompted is a Staff-level signal.

- **Write-read asymmetry.** A listing can be created, updated, or ended at any moment. Price/quantity/title edits are frequent. Indexing must be near-real-time (< 60 seconds) or ranking ships sold-out items.
- **Privacy regulations (GDPR, CCPA).** User-level personalization features (browse history, purchase history) must be deletable within 30 days of a user's request. Affects feature store design and retention.
- **Multi-region active-active.** US, EU, APAC data centers; search must serve from nearest region with < 50 ms cross-region replication for listing updates.
- **Per-site legal filtering.** Germany (MegaMart.de) hides certain weapons categories; Australia handles GST (Goods & Services Tax) differently; Japan filters yakuza-adjacent listings. Implemented as **bitset hard filters at retrieval**, not at re-rank. See `04-retrieval-candidate-generation.md` §4.3 for why this placement is correct.
- **Accessibility / determinism.** Screen-reader users refresh SERPs; we cannot reorder drastically on the same query within a session without hurting usability. Solution: session-sticky ranking seed.

---

## 1.6 What to say before drawing a box

Out loud, in this order, in roughly 60–75 seconds:

1. "One-sentence objective: [restate with numbers]."
2. "Scale: 100K peak queries per second, 500M listings, 300 ms P95 end-to-end."
3. "Primary metric GMB per session; guardrails latency + seller-exposure Gini + new-listing share; counter-metrics promoted revenue + too-cheap outliers."
4. "Out of scope: typeahead, fraud scoring, payments, inventory management."
5. "Hard constraints to flag: near-real-time indexing, GDPR cascades, multi-region, per-site legal filtering."
6. "Now — architecture."

Everything beyond this point in the corpus flows from these commitments.

---

## 1.7 Where to go next

- **For the system's shape:** `02-high-level-architecture.md`.
- **For how queries become structured inputs:** `03-query-understanding.md`.
- **For how retrieval finds candidates:** `04-retrieval-candidate-generation.md`.
- **For how ranking scores them:** `05-ranking-ml-model.md`.
- **For the bigger model / algorithm map:** `11-models-landscape.md`.
