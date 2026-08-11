# 00 — Foundations & Glossary

Read this file first if you're learning search and ranking from scratch. It establishes the mental model, explains every acronym that appears in later files, and shows how to derive the numbers used throughout — storage, latency, memory, throughput. This is the "working math" layer that makes the rest of the corpus interpretable rather than aspirational.

---

## 0.1 How to read this corpus

There are two lenses. Pick your intent.

**Learning lens.** You want to understand how a product like MegaMart, Amazon, Google Shopping, or Airbnb actually ranks results at scale. Read files in order: 00 → 01 → 02 → 03 → 04 → 05 → 06 → 07 → 08 → 09 → 10 → 11. File 12 (mock interview flow) is optional. Focus on *why* each component exists, not just *what* it does.

**Interview lens.** You're preparing for a Staff Engineer interview on search ranking. Read 01, 02, 04, 05, 06, 07, 12 in that order; skim the rest. File 10 is the curveball preparation; file 12 is the minute-by-minute script.

In both lenses, the numbers in each file are derived, not invented. Every "500 M listings", "3 KB per document", "50 µs per ranker call" comes from a back-of-envelope calculation you can reproduce. Section 0.4 below shows the derivation patterns.

---

## 0.2 The mental model — search in one paragraph

A search system takes a user's raw query and a catalog of documents (here: MegaMart listings), and returns a ranked page of results in under half a second. It does so in three conceptual stages:

1. **Query understanding.** Transform the raw string "iphone 15 pro 256gb" into a structured query object: corrected spelling, predicted category, extracted attributes (brand=Apple, model=iPhone 15 Pro, storage=256 GB), query embedding vector, intent flags (specific product, not browsing). This is one of the highest-leverage and most-underappreciated components of search.

2. **Retrieval (also called candidate generation).** From the 500 million active listings, identify the thousand or so that are plausibly relevant. This uses an inverted index (a map from words to documents containing them) combined with a dense vector search (a map from meanings to documents with similar meanings). Retrieval is recall-oriented: it's acceptable to return some irrelevant candidates as long as the relevant ones are in the set.

3. **Ranking.** Order the thousand candidates so the best go to position 1, 2, 3… This is a learned model that takes features about the query, user, listing, and seller, and outputs a calibrated utility score. Modern systems cascade lightweight and heavy rankers (L2 and L3) to spend compute where it matters. After ranking, a **re-rank pass** applies diversity, seller-fairness caps, and session stickiness to the 500 L3-scored items, and a **page composer** slices out each requested page and injects promoted-ad slots. Hard filters (legal, inventory, ships-to, banned items) are *not* applied at re-rank — they're applied at retrieval as bitsets, so every candidate reaching the ranker has already passed them. See `02-high-level-architecture.md` §2.2 for the authoritative per-layer breakdown.

Everything else in the corpus — the machine-learning platform, experimentation framework, data-logging pipeline, reliability engineering — exists to make those three stages ship and evolve safely in production.

Two crucial ideas to hold onto:

- **Recall is the ceiling of precision.** If retrieval doesn't surface the best listing in the top 1000, no ranker can rescue it. Measure recall before tuning ranking.
- **Calibration is a first-class concern.** Ranker scores are often used downstream (blended with ad bids, combined into utilities, fed into business rules). If the scores drift or aren't well-calibrated probabilities, the downstream breaks silently.

---

## 0.3 Glossary — acronyms and terms used across files

Organized by topic, not alphabetically, so related concepts cluster.

### Inverted-index retrieval

- **Inverted index.** A data structure that maps each term (word) to the list of documents containing it. The core of lexical search. Example: the term `iphone` maps to postings list `[doc42, doc119, doc203, …]`. Given a query "iphone case", look up both postings lists and intersect.
- **Postings list.** The per-term list of document IDs, frequencies, positions, and sometimes payload. Compressed on disk.
- **Term dictionary / FST (finite-state transducer).** Maps terms to offsets into postings lists. FSTs compress the term dictionary by sharing prefixes/suffixes — Lucene uses them.
- **Term frequency (TF).** How often a term appears in a document. More occurrences = more relevant, up to a point.
- **Inverse document frequency (IDF).** log(N / df) where N is total documents and df is the number containing the term. Downweights common words. A rare term ("MK7281A") is more diagnostic than a common one ("phone").
- **TF-IDF.** Product of TF and IDF. Pre-BM25 scoring; still a useful baseline.
- **BM25 (Best Match 25).** Okapi BM25, from the 1994 Okapi retrieval system by Robertson and Walker. A probabilistic scoring function that extends TF-IDF with saturation (more TF eventually stops helping) and length normalization (long documents are penalized). Still the default in Lucene / Elasticsearch / OpenSearch. Parameters `k1` (TF saturation, default 1.2) and `b` (length normalization, default 0.75).
- **BM25F.** Fielded BM25 — treats title, description, attributes as separate fields with separate weights. What production systems actually use.
- **Lucene.** The open-source information-retrieval library (Doug Cutting, 1999) that underlies Elasticsearch, OpenSearch, and Solr. Writes segment files on disk; segments are immutable; updates happen via new segments + tombstones.
- **Segment.** An immutable, self-contained Lucene index on disk. A Lucene index is a set of segments. Periodic merging compacts small segments into bigger ones.
- **Refresh / flush / fsync.** In Elasticsearch: `refresh` makes newly-indexed docs searchable (creates an in-memory segment); `flush` writes buffered operations to disk; `fsync` ensures the disk write reached the physical disk. Default refresh interval is 1 second.
- **Near-real-time (NRT) indexing.** The property that newly-indexed documents become searchable within ~1 second, not after a daily rebuild.
- **Change data capture (CDC).** A stream of change events from a source database (listing updates, in our case), typically delivered via Kafka or a similar log. The indexer consumes CDC to stay fresh.
- **Elasticsearch / OpenSearch / Solr / Vespa.** Production inverted-index systems. Elasticsearch and OpenSearch are near-identical forks; Solr is older and still used; Vespa is Yahoo's offering with native support for vector search, more customizable rankers. MegaMart, Airbnb, and Klarna have historically used Vespa-class systems; LinkedIn uses Galene (internal).

### Dense / vector retrieval

- **Embedding.** A dense vector representation of a document, query, or user. Typical dimensions: 128, 256, 384, 768, 1024. Trained so that similar items have nearby vectors.
- **Two-tower model (a.k.a. bi-encoder).** Two neural networks — a query tower and a document tower — that independently encode queries and documents into the same embedding space. Produces `query_vector` and `doc_vector`; similarity is cosine or dot product. Retrieval-friendly because documents can be encoded offline.
- **Cross-encoder.** A single neural network that takes `(query, document)` together and outputs a relevance score. More accurate than two-tower but cannot be pre-indexed — must run at query time on every candidate. Used for re-ranking, not retrieval.
- **ColBERT (Contextualized Late Interaction over BERT).** A middle-ground architecture: encodes query and document separately (like a bi-encoder) but uses token-level embeddings and a late-interaction matching function. More accurate than bi-encoder, more scalable than cross-encoder.
- **Approximate nearest neighbors (ANN).** Finding the K most similar vectors to a query vector without computing distances to all N vectors. Sub-linear in N. Essential for retrieval at scale.
- **HNSW (Hierarchical Navigable Small World).** A graph-based ANN algorithm by Malkov and Yashunin (2016). Builds a hierarchy of proximity graphs; search navigates from coarse to fine. Parameters: `M` (graph degree, ~16–64), `efConstruction` (build-time effort, 200–500), `efSearch` (query-time effort, 50–200). Good recall/latency tradeoff; widely deployed.
- **IVF (Inverted File Index).** Clusters vectors (typically K-means) and stores them by cluster. Searches the top-N nearest clusters. Trades recall for memory.
- **PQ (Product Quantization).** Compresses vectors by splitting into subvectors, each quantized separately to a codebook. Reduces memory by ~32× with small recall loss.
- **IVF-PQ.** IVF + PQ combined. What FAISS typically uses for billion-scale deployments.
- **FAISS.** Meta's open-source vector-search library. Reference implementation.
- **Recall@K.** Fraction of the true top-K that your retrieval returned. If the ground-truth top-10 is `{a, b, c, d, e, f, g, h, i, j}` and you returned `{a, b, c, e, f, x, y, z, w, v}`, recall@10 is 5/10 = 0.5.

### Sparse / learned retrieval (between lexical and dense)

- **Learned sparse retrieval.** Models that produce sparse term weights but learned instead of computed from TF-IDF/BM25. Examples: SPLADE, uniCOIL, DeepImpact. Combines inverted-index efficiency with learned semantics. Active research area, 2020–present.
- **Hybrid retrieval.** Combining lexical (BM25) and dense (ANN) scores. Almost always beats either alone.
- **Reciprocal Rank Fusion (RRF).** A simple, parameter-free fusion of multiple ranked lists: `score(d) = Σ 1 / (k + rank_i(d))` summed across sources. Default k=60. The baseline to beat. See file 04.

### Ranking — models and metrics

- **Pointwise / pairwise / listwise ranking.** Three flavors of learning-to-rank.
  - Pointwise: predict a score per document (like regression).
  - Pairwise: for each pair (doc_i, doc_j), predict which should rank higher.
  - Listwise: optimize a ranking metric over a whole list directly.
- **Learning-to-rank (LTR).** The family of supervised-learning methods for ranking. RankNet → LambdaRank → LambdaMART is the classical lineage.
- **LambdaRank.** A pairwise ranking algorithm by Chris Burges et al (Microsoft, 2007) that weights pair losses by how much the ranking metric (like NDCG) would change if they were swapped. Smart — directly targets the metric you care about without needing it to be differentiable.
- **LambdaMART.** LambdaRank loss + MART (Multiple Additive Regression Trees, i.e., gradient-boosted trees). The production workhorse for tabular ranking problems for 15+ years.
- **Gradient-boosted decision trees (GBDT).** A sequence of shallow decision trees where each corrects residuals of the previous. Handles mixed-type features natively, no scaling needed, interpretable. Implementations: LightGBM (Microsoft 2017), XGBoost (DMLC 2014), CatBoost (Yandex 2017).
- **Deep neural network (DNN).** Here, any multi-layer neural model used for ranking. Has subfamilies (listed in file 11): Wide & Deep, DCN, DLRM, DIN, DIEN, etc.
- **MLP (multi-layer perceptron).** A stack of fully-connected layers with non-linearities. The vanilla feed-forward neural network.
- **Transformer.** The architecture from Vaswani et al. (2017) — attention-based, parallel, the basis of BERT/GPT/T5 and virtually all modern language models. Used in ranking as session-history encoders and cross-encoders.
- **NDCG (Normalized Discounted Cumulative Gain).** The standard ranking metric. Measures relevance weighted by position (higher positions weighted more), normalized against the ideal ranking. NDCG@10 = quality of your top-10 vs. the best possible top-10. Between 0 and 1.
- **MAP (Mean Average Precision).** The mean of average precisions across queries. Older metric.
- **MRR (Mean Reciprocal Rank).** Mean of `1 / rank_of_first_relevant` across queries. Used when there's a single correct answer.
- **CTR (Click-Through Rate).** Fraction of impressions that got clicked. CTR@K = top-K CTR.
- **CVR (Conversion Rate).** Fraction of clicks that became a purchase/conversion.
- **AUC (Area Under the ROC Curve).** A pointwise classification metric: probability that a random positive is scored higher than a random negative. Useful for click-prediction models.
- **ECE (Expected Calibration Error).** A measure of how well predicted probabilities match observed frequencies. 0 is perfect; typical production target is < 2%.
- **Isotonic regression.** A non-parametric monotone regression fit. Used to calibrate model outputs to probabilities post-hoc.
- **Platt scaling.** Logistic regression fit on top of model outputs. A parametric calibration alternative to isotonic; less data-hungry.

### Diversity and re-ranking

- **MMR (Maximal Marginal Relevance).** Greedy algorithm: pick the highest-relevance item, then pick the next-highest item that also differs most from already-picked. Parameter `λ` trades relevance for diversity.
- **DPP (Determinantal Point Process).** A probabilistic model that assigns higher probability to diverse subsets. More principled than MMR, more expensive to compute. Used at YouTube.

### Experimentation and statistics

- **A/B test.** Randomly split users into two arms; compare metrics. Standard since 2000s.
- **A/A test.** Both arms receive the same treatment. Used to validate the experimentation platform's false-positive rate matches the declared α.
- **Interleaving / Team Draft Interleaving (TDI).** Merge two rankings into one by alternating picks; attribute clicks to the source ranking. Much more sample-efficient than A/B for pure ranking comparisons.
- **CUPED (Controlled-experiment Using Pre-Experiment Data).** A variance-reduction technique by Deng, Xu, Kohavi, Walker (Microsoft, 2013). Uses each user's pre-experiment metric value as a covariate; reduces post-metric variance by `(1 − ρ²)` where `ρ` is the pre-post correlation. Often cuts experiment time by 2–3×.
- **IPS (Inverse Propensity Scoring).** Correcting biased observational data by weighting each observation by `1 / P(observed)`. Used to correct position bias in click data. See file 08.
- **Doubly robust estimator.** Combines IPS with a learned reward model; robust if either is correct.
- **PSI (Population Stability Index).** A metric for distribution drift between two samples. PSI > 0.2 usually indicates meaningful drift. Used to monitor feature drift over time.
- **KL divergence.** Information-theoretic distance between two probability distributions. Used similarly to PSI.
- **mSPRT (mixture Sequential Probability Ratio Test).** An always-valid sequential test; p-values remain valid when peeked at repeatedly. Enables early stopping without false-positive inflation.
- **FDR (False Discovery Rate).** The expected fraction of rejected null hypotheses that are false positives. Benjamini-Hochberg procedure controls FDR; Bonferroni controls family-wise error rate (stricter).

### Platform and ML engineering

- **Feature store.** A system that stores computed features for use in both training (batch, point-in-time correct) and serving (online, low-latency). Enforces train-serve parity. Examples: Feast, Tecton, internal at Uber/Twitter/Airbnb.
- **Point-in-time correctness.** A property of feature retrieval: when computing features for a training row at time `t`, features must be as they would have been at time `t`, not today. Critical; violation causes target leakage.
- **Train-serve skew.** A bug where features are computed differently at training vs. serving. Model looks great offline, flops in production. Feature store is the canonical mitigation.
- **Model registry.** Versioned storage of trained models and their metadata (lineage, metrics, feature schema, framework versions). Models are identified by manifest, not file.
- **DAG (Directed Acyclic Graph).** Used here for dependency graphs among models — e.g., the ranker depends on embedding version X.
- **Shadow deployment.** New model runs in production on real traffic but its output is discarded; used to catch regressions that offline eval misses.
- **Canary.** A small slice of traffic (0.5–5%) served the new model, monitored for regressions.
- **Blue/green deployment.** Maintain two parallel production environments; switch traffic atomically.
- **Ramp.** Gradual rollout: 1% → 5% → 25% → 50% → 100% with hold time at each step.
- **Hedged request.** Sending a duplicate request to another replica if the first one exceeds the median latency, then returning whichever response arrives first. Reduces tail latency at the cost of ~5–10% extra load.

### Data pipeline

- **Impression / click / conversion event.** The three basic log entries. Impression = a listing shown; click = user clicked; conversion = purchased or completed.
- **Pogo-sticking.** User clicks a result, returns quickly, clicks another. Strong negative signal — first click was unsatisfying.
- **Dwell time.** How long a user stays on a destination page after clicking. Correlated with satisfaction.
- **Position bias.** The effect that higher-positioned results get more clicks regardless of relevance. A top-1 result can get 5–10× the CTR of a top-10 result on the same query even if the top-10 is actually more relevant.
- **Propensity.** P(observed | shown at this position). Used to correct position bias.
- **Counterfactual evaluation.** Estimating what would have happened if a different model had been deployed, using only logged data.

### Marketplace-specific

- **GMB (Gross Merchandise Bought).** Total value of items purchased. MegaMart's revenue-adjacent north-star metric.
- **Gini coefficient.** A measure of inequality in a distribution. Used here for seller-exposure concentration: Gini=0 is perfectly equal exposure, Gini=1 is one seller gets everything.
- **Two-sided marketplace.** A platform with distinct buyer and seller populations; optimizing for one can starve the other.
- **DSR (Detailed Seller Rating).** MegaMart's per-seller ratings across dimensions (shipping, item-as-described, communication).

---

## 0.4 How to derive numbers — the working math

Every number in the corpus comes from a derivation like these. Internalize the patterns; you should be able to reproduce the arithmetic.

### Derivation 1: Per-document storage in the index

Claim: "Each indexed listing takes about 3 KB pre-compression, ~1.5–2 KB on disk."

Derivation:
- **Title.** ~10 words × ~6 bytes/word (UTF-8 average) = 60 bytes. Plus per-token postings-list overhead (~8 bytes per unique term) and positions (~4 bytes per occurrence). Total ~200 bytes.
- **Description.** ~100 words truncated from longer source. Similar math: ~600 bytes of raw tokens + ~300 bytes of postings/positions overhead = ~900 bytes.
- **Structured attributes** (brand, model, color, size, condition, GTIN, category path, shipping-origin, handling-time, etc.). ~40 fields averaging ~30 bytes each = 1.2 KB. Stored as keyword fields + docvalues.
- **Precomputed numeric features** (seller scores, historical CTR, price-to-market ratio, etc.). ~20 float32 values = 80 bytes. Stored as docvalues for fast access during scoring.
- **Embedding reference** (pointer; the vector itself lives in the HNSW index, not the inverted index). 8 bytes.
- **Lucene overhead** (norms, doc values header, freq compression). ~10% = ~300 bytes.
- **Total raw:** ~2.7 KB. Round to 3 KB.
- **On disk after LZ4 / ZSTD compression:** text compresses to ~50–60%, structured attributes less. Effective ~1.5–2 KB on disk.

### Derivation 2: Embedding storage

Claim: "500 M listings × 768-d fp16 ≈ 750 GB of vectors."

Derivation:
- Vector size: 768 dimensions × 2 bytes (fp16, a.k.a. half-precision float) = 1,536 bytes per vector ≈ 1.5 KB.
- Total: 500 M × 1.5 KB = 750 × 10⁹ bytes = 750 GB.
- Plus HNSW graph overhead: each vector has M neighbors (M=32) × 4 bytes per link × 2 (bi-directional) = 256 bytes. Plus layer-assignment metadata. ~300 bytes/vector, so ~150 GB additional.
- **Total index footprint:** ~900 GB, rounded to ~1 TB.
- **Per shard (25 shards):** ~40 GB each. Must fit in memory for HNSW to be fast → each retrieval node needs ≥ 48 GB RAM dedicated to vectors.

### Derivation 3: Ranker latency per candidate

Claim: "L2 ranker (GBDT) takes ~10 µs per candidate."

Derivation:
- Typical L2 model: LightGBM, 200 trees, depth 6 → up to 64 leaves per tree, ~200 × 6 = 1,200 decision nodes to traverse.
- Per-node work: one memory load (feature value), one compare, one branch. Modern CPUs process ~5 × 10⁸ simple operations per second per core with cache-hot data.
- 1,200 operations / 5 × 10⁸ ops/sec = 2.4 µs.
- Add feature fetch from memory (~30 features × ~10 ns cache-hot each = 300 ns).
- Add scoring + aggregation overhead (~1 µs).
- **Total ~5–10 µs per candidate on a single core**, round to 10 µs for safety.

Claim: "L3 ranker (DNN) takes ~500 µs per candidate, batched on GPU."

Derivation:
- Typical L3: ~50 M parameters.
- Per-forward-pass, a modern accelerator (A10 / L4 / T4) achieves ~50 TFLOPS at fp16.
- Dense FLOPs per forward pass ≈ 2 × parameters = 100 M FLOPs per candidate (rule of thumb for feed-forward nets).
- At 50 TFLOPS: 100 M / 50 × 10¹² = 2 µs theoretical.
- But at batch size 1, achieved throughput is tiny (memory-bound). At batch 500 candidates, GPU utilization rises substantially.
- Achieved on real INT8-quantized DLRM-class models: ~200–500 µs per candidate amortized. Use 500 µs as a safe budget.

Claim: "CPU handles ~5 × 10⁸ simple operations/sec per core."

Source: modern x86 CPU at ~3 GHz × ~1.5 instructions/cycle (realistic, after branch misses and cache stalls) × 1 thread = 4.5 × 10⁹ raw ops, but effective work for our loops is ~10% of that = 5 × 10⁸ ops. Use this as a rule of thumb for back-of-envelope.

### Derivation 4: Shard count from throughput

Claim: "25 retrieval shards."

Derivation:
- Peak QPS: 100,000.
- Each query fans out to all shards. Each shard receives 100K query-fan-outs/sec.
- Target per-shard P95 response: 30 ms on a cold query including disk reads, postings intersection, scoring.
- A shard replica on a beefy machine (16 cores, 128 GB RAM, NVMe disk) can handle ~1,000 queries per second sustainably when warm.
- To serve 100K fan-outs/sec: 100 replica-seconds of work per second. At ~1,000 QPS/replica → ~100 replica instances.
- Replicate ×3 for high availability: ~300 replica instances. Distribute across 25 shards × 12 replicas per shard. Round to 25–30 shards × 10–12 replicas each.
- 25 shards is a clean number; with headroom it covers peak and deploy churn.

### Derivation 5: Training-data volume per day

Claim: "120 B impression rows/day."

Derivation:
- Searches/day: 100K QPS peak, ~50K QPS average × 86,400 seconds/day = 4.3 × 10⁹ searches/day.
- Impressions per search: the user sees the first page (48 items) + scrolls ~2 pages (ideally ~2.5 pages observed on average) → ~60 impressions per search if we count all shown items.
- In practice, ~30 impressions are logged per search (median) because many are below-fold and never viewed. 60 shown, 30 observed.
- 4.3 × 10⁹ searches × 30 observed impressions = 1.3 × 10¹¹ ≈ **120 B impressions/day**.
- At ~400 bytes per row (see file 08 for log schema) → 48 TB/day raw; ~12 TB/day after compression.

### Derivation 6: Per-query memory footprint in serving

Claim: "~500 MB of working set per query across the pipeline."

Derivation:
- 1,000 candidates × ~500 bytes of materialized features per candidate = 500 KB per-query for L2 input.
- 500 candidates × ~5 KB of richer features + embeddings for L3 = 2.5 MB for L3 input.
- Session state, query structures, intermediate scores: ~2 MB.
- **Per-query working memory ~5 MB.** At 100K concurrent requests: ~500 GB aggregate across the serving fleet. Distributed across ~200 serving nodes: 2.5 GB/node, easy.

### The meta-principle

When you see a number you don't understand, ask:
1. What are the units? (bytes, ops/sec, queries/sec, MB, ms)
2. What's the first-principles upper bound? (hardware limit: ~5 × 10⁸ ops/sec/core; ~10 GB/s memory bandwidth; ~100K IOPS on NVMe)
3. What's the ratio to known reference numbers? (storage = items × size-per-item; throughput = parallelism × per-unit rate)
4. Is it consistent with the rest of the system? (if ranker says 500 µs/candidate × 500 candidates = 250 ms, is that inside the latency budget?)

Numbers that don't derive are numbers that don't belong in a design document.

---

## 0.5 Reference numbers to memorize

Carry these in your head. They calibrate everything else.

### Hardware
- CPU core: ~5 × 10⁸ simple ops/sec (effective for tight loops with cache hits).
- L1 cache latency: 1 ns. L3: 10 ns. RAM: 100 ns. NVMe: 100 µs. Network RTT same DC: 500 µs. Cross-continent: 100 ms.
- Modern server: 16–128 cores, 128 GB–1 TB RAM, 2–20 TB NVMe.
- Modern GPU (A10 / L4 / T4 tier): 50–200 TFLOPS fp16, 24–80 GB HBM.
- Network: 25–100 Gbps per NIC inside a data center.

### Storage
- Inverted index: ~1–3 KB per document on disk.
- Embedding (768-d fp16): ~1.5 KB per vector.
- Compressed log row: ~100–500 bytes.
- Parquet + Snappy: ~4× compression for structured data.

### Latency SLOs (typical targets)
- Search SERP P95: 200–400 ms.
- Ranker P95: 30–100 ms depending on surface.
- Feature store read: 1–10 ms.
- Model inference (CPU small model): 10–100 µs/candidate.
- Model inference (GPU large model batched): 100–1000 µs/candidate.

### Traffic shapes
- e-commerce search peak: 10K–200K QPS per platform.
- Recommendations home load: similar.
- Feed view: often higher (lots of scrolls per user).
- Queries per user per day: ~5–20 for e-commerce search, ~50–500 for feed.

### Experiment sample sizes
- Detecting a 1% lift in CTR at α=0.05, power=0.8, baseline CTR=5%: roughly 10⁷ sessions per arm. With CUPED at ρ=0.4: ~6 × 10⁶.
- Detecting a 0.5% lift in GMB (high variance): 10⁸ sessions per arm. With CUPED: ~3 × 10⁷.
- Real experiments run 1–4 weeks depending on triggering rate.

---

## 0.6 Further reading and canonical references

Chronological, focused on the ideas behind the numbers and architectures:

- **"Introduction to Information Retrieval"** — Manning, Raghavan, Schütze (2008). Still the foundational textbook. Free online. Chapters 1–6 are the entire retrieval foundation.
- **"Okapi at TREC-3"** — Robertson et al. (1994). The original BM25 paper.
- **"Efficient Estimation of Word Representations in Vector Space"** — Mikolov et al. (2013). Word2Vec; the pivot to dense representations.
- **"Deep Neural Networks for YouTube Recommendations"** — Covington, Adams, Sargin (2016). The canonical two-tower + ranking-DNN architecture paper for recommendation at scale.
- **"Wide & Deep Learning for Recommender Systems"** — Cheng et al. (Google, 2016). The hybrid linear+deep approach.
- **"Efficient and Robust Approximate Nearest Neighbor Search using Hierarchical Navigable Small World Graphs"** — Malkov, Yashunin (2016). The HNSW paper.
- **"From RankNet to LambdaRank to LambdaMART: An Overview"** — Burges (Microsoft, 2010). The learning-to-rank lineage in one document.
- **"Overlapping Experiment Infrastructure: More, Better, Faster Experimentation"** — Tang et al. (Google, 2010). The canonical industrial A/B platform paper.
- **"Improving the Sensitivity of Online Controlled Experiments by Utilizing Pre-Experiment Data"** — Deng, Xu, Kohavi, Walker (Microsoft, 2013). The CUPED paper.
- **"Counterfactual Reasoning and Learning Systems"** — Bottou et al. (Microsoft/Facebook, 2013). The foundational paper on causal inference in production ML.
- **"Ad Click Prediction: a View from the Trenches"** — McMahan et al. (Google, 2013). The paper every practical ranking engineer should read. Feature engineering, calibration, distribution shift, all of it.
- **"DCN V2: Improved Deep & Cross Network for Web-scale Ranking"** — Wang et al. (Google, 2020). Current production-class ranking architecture.
- **BEIR benchmark** — Thakur et al. (2021). Standard benchmark for comparing dense retrieval models.
- **MTEB leaderboard** — Hugging Face, ongoing. Current SOTA embeddings for retrieval.

These ground the rest of the corpus. If a claim in files 01–12 feels hand-wavy, check one of these; most claims here are downstream of one of them.
