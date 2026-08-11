# Senior Search Engineer Interview — Answer Key

Companion to `senior-search-engineer-interview.md`. Answers reflect Elasticsearch 8.7 unless noted. Each answer hits the follow-up probes in the question bank.

---

## 1. Elasticsearch & Lucene Internals

### Q1. Document indexing end-to-end

1. **Client → coordinator.** HTTP request lands on any data/coordinating node.
2. **Routing.** Coordinator computes `shard_id = hash(routing) % num_primary_shards`. Default `routing` is `_id`.
3. **Primary write.** Request forwarded to the node holding the primary shard. Primary:
   - Runs the analyzer / parses `_source` / resolves dynamic mapping.
   - Writes to the in-memory Lucene `IndexWriter` buffer.
   - Appends operation to the **translog** (write-ahead log).
4. **Replica write.** Primary forwards the op in parallel to all in-sync replicas; each replica repeats step 3.
5. **Ack.** Primary replies to coordinator after replicas ack (governed by `wait_for_active_shards`). Coordinator replies to client.
6. **Refresh (default every 1s).** In-memory buffer → a new segment file in the filesystem cache. Now searchable. This is "near-real-time." The segment is **not** yet `fsync`'d to disk.
7. **Flush (default every 30 min or 512 MB translog).** A Lucene commit: segments `fsync`'d, translog truncated.

**Probes:**
- `refresh` makes docs visible to search; `flush` persists to disk; `fsync` is the OS-level syscall used inside flush (and during translog fsync).
- The 1s refresh exists because refresh is relatively expensive (opens a new searcher, invalidates caches). Indexing in tight loops without batching would create a tiny segment per doc.
- `refresh=true` on the request forces an immediate refresh — very expensive under load. `refresh=wait_for` parks the request until the *next scheduled* refresh happens, so you get read-your-writes semantics without per-request refresh storms.
- `index.translog.durability=async`: translog is fsync'd every `index.translog.sync_interval` (default 5s) instead of per-request. Failure mode: node crash loses up to `sync_interval` of writes (acked writes can vanish). Fine for logs, not for orders.

### Q2. Shards, Lucene indexes, segments

A **shard** is a full Lucene index. A Lucene index is a set of **immutable segments**. Each segment has its own inverted index, doc values, stored fields, and deletion bitset (`.liv`).

- **Immutability**: Lucene's postings lists, FST term dictionary, and doc values are write-once, optimized for compact reads and memory-mapping. Making them mutable would destroy those properties.
- **Deletes**: mark a bit in the segment's `.liv` bitset. The doc is still on disk until a merge reclaims it.
- **Updates = delete + reindex.** There is no in-place update at Lucene level. A scripted `_update` fetches `_source`, applies the change, and reindexes.
- **Merges**: background Lucene process combines smaller segments into larger ones, dropping deleted docs. Cost: CPU + IO. Throttled via `index.merge.scheduler.max_thread_count`.
- **`_forcemerge`**: merges to a target segment count (usually 1). Safe on **read-only** indices (e.g., yesterday's log index). Dangerous on hot data: you create a huge segment that'll never merge further, so subsequent deletes accumulate forever without reclamation.

### Q3. Inverted index mechanics

An inverted index maps **term → posting list** (doc IDs, optionally term frequencies, positions, offsets, payloads).

- **Term dictionary**: stored as an FST (finite state transducer) — extremely compact, supports prefix/range scans and fuzzy matching efficiently.
- **Postings**: block-compressed (PFOR-delta) ordered doc ID arrays.
- **`text` field**: runs through an analyzer (tokenizer + filters). Stores inverted index; positions if phrase queries matter; offsets if highlighting is on. No doc values by default.
- **`keyword` field**: single-token, normalized (lowercase, ASCII folding if configured). Stores inverted index **and doc values by default** — that's why sort/agg on keyword is cheap.
- Sort/agg on `text` is rejected by default because it would require `fielddata` (on-heap, materialized from the inverted index at first access) — slow and memory-hungry.

### Q4. `_source`, stored fields, doc values

- **`_source`**: the original JSON, stored compressed per doc (LZ4 by default, DEFLATE with `best_compression`). Used for: returning hits, `_update`, `_reindex`, highlighting non-stored fields, debugging.
- **Stored fields (`store: true` on a field)**: individual field values stored separately. Rarely needed since `_source` covers it — useful only if you've disabled `_source` or if a field is huge and you want to skip reading the whole `_source` blob.
- **Doc values**: columnar on-disk structure (Lucene `DocValues`) for sort, agg, script access. Disk-based, OS-page-cache-backed — not on heap.

**Disabling `_source`** saves 20–40% disk and speeds bulk indexing. You lose: `_reindex`, scripted `_update`, any highlighting that needs the raw field, easy mapping evolution. Only do it if you have a reproducible rebuild pipeline and a fixed schema (e.g., metrics stores).

Write-heavy, aggregate-only index: disable `_source`, disable `norms` on text fields, `index: false` on fields you never filter/search, keep `doc_values: true` on agg fields.

### Q5. Query-then-fetch

- **Phase 1 (query)**: coordinator broadcasts query to one copy of each shard. Each shard computes local top-N (N = `from + size`), returns **doc IDs + scores + sort values** only.
- **Phase 2 (fetch)**: coordinator merges across shards, picks global top N, then issues a second call to the owning shards to fetch `_source` for just those docs.
- **Why two phases**: avoids shipping full documents from every shard; only the winners pay the fetch cost.

**Coordinator memory math**: ~`num_shards × (from + size)` entries in a priority queue, each holding score + sort values + shard info. `size: 10000` on 50 shards = 500k entries. Blows up heap if multiple such requests hit at once.

**Pagination options:**
| Approach | Cost | When |
|---|---|---|
| `from/size` | O(from+size) per shard, re-ranks from 0 each page | Shallow user pagination, `from < 1000` |
| `search_after` + PIT | O(size) per page, stateless cursor | Deep pagination, infinite scroll |
| `scroll` | Stateful, holds segments open | Bulk export only; do not use for UX |
| PIT (point-in-time) | Stable view across pages, detached from refresh | Combined with `search_after` is the modern default |

### Q6. BM25

$$\text{score}(q, d) = \sum_{t \in q} \text{IDF}(t) \cdot \frac{tf_{t,d} \cdot (k_1 + 1)}{tf_{t,d} + k_1 \cdot (1 - b + b \cdot \frac{|d|}{\text{avgdl}})}$$

- `k1` (default **1.2**): controls term-frequency saturation. Higher `k1` → repeated occurrences matter more. Lower → tf saturates fast.
- `b` (default **0.75**): length normalization. `b=0` → no length penalty. `b=1` → full length penalty.
- **Short fields (titles, brand)**: lower `b` (0.1–0.3). A short title isn't "thin content" — it's just a title.
- BM25 replaced TF-IDF in 5.x because it handles length normalization more robustly and saturates tf (diminishing returns), avoiding "stuffed keyword wins" behavior.
- **Norms**: a one-byte encoded length norm per doc per field. Disabling (`norms: false`) saves disk but you lose length normalization — fine for keyword-ish fields, not for real text search.

### Q7. Master election and partitions

7.x rewrote coordination. It uses a Raft-inspired protocol with a **voting configuration** (the set of master-eligible nodes whose votes count). Quorum = `floor(N/2) + 1` of the voting config.

- **Partition**: the side with quorum keeps a master and accepts writes. The minority side steps down, rejects writes; search on replicas may still work but will stale.
- The old `minimum_master_nodes` setting is gone — you'd only mention it if you've actually run a 6.x cluster.
- **Voting-only master-eligible** nodes: they vote but never get elected. Used to make quorum math work in 2-datacenter setups (e.g., 2 real masters + 1 voting-only tiebreaker in a third zone) without provisioning a full master node.

---

## 2. Mapping & Index Design

### Q8. Product catalog mapping

```json
{
  "properties": {
    "sku":        { "type": "keyword" },
    "title":      {
      "type": "text",
      "analyzer": "product_text",
      "fields": {
        "raw":    { "type": "keyword", "ignore_above": 512 },
        "search": { "type": "search_as_you_type" }
      }
    },
    "description":{ "type": "text", "norms": false },
    "brand":      { "type": "keyword", "eager_global_ordinals": true },
    "category_path": { "type": "keyword" },
    "price":      { "type": "scaled_float", "scaling_factor": 100 },
    "in_stock":   { "type": "boolean" },
    "variants":   { "type": "nested", "properties": { /* size, color, sku */ } },
    "attributes": { "type": "flattened" },
    "embedding":  { "type": "dense_vector", "dims": 768, "index": true, "similarity": "cosine" }
  }
}
```

- **`nested`** for variants: lets you query "variants where size=L AND color=red" atomically. Without nested, ES flattens arrays — you'd match a product that has *some* size-L variant AND *some* red variant, even if they're different variants.
- **Nested cost**: each nested doc is a hidden sibling Lucene doc; queries do a join. `inner_hits` re-runs the inner query per parent for highlighting — expensive at scale.
- **Object** (default): cheap, no inner matching.
- **Join (parent-child)**: independent updates but query-time join is even more expensive than nested. Useful when child update rate is high and reindexing parent is unacceptable.
- **Mapping explosion**: per-tenant custom attributes → use `flattened` type (whole sub-object is one field — values searchable as keywords but no per-key mapping) or `dynamic_templates` with strict `index.mapping.total_fields.limit`.

### Q9. Dynamic vs strict

Production default: **`dynamic: strict`** at the top level for core fields + **`dynamic_templates`** for tenant-supplied attributes under a contained path. Keeps known fields typed correctly while bounding extensibility.

- Dynamic-gone-wrong: a date string like `"2026-04-17"` gets typed as `date`, but a tenant ships `"2026-Q2"` the next day → mapping conflict, bulk rejections.
- Similar bugs: zero-padded numbers guessed as `long`, booleans as strings because of inconsistent casing.
- **Component templates** (8.x): reusable fragments (analyzers, common fields). **Index templates** compose them. Manage via CI, diff on PR.

### Q10. Three access patterns on one field

Multi-field:
```json
"title": {
  "type": "text",
  "analyzer": "english_with_synonyms",
  "fields": {
    "exact":  { "type": "keyword" },
    "prefix": { "type": "text", "analyzer": "edge_ngram" }
  }
}
```

Query with `multi_match` over `title^2`, `title.prefix^0.5`; use `title.exact` for "find by exact match."

Tradeoff: 3 inverted indices for one field. Index size roughly 2–3x, slower indexing, more merge work. Worth it for core search fields, not for everything.

### Q11. Runtime fields

Defined in mapping or inline per-query, computed on the fly by Painless.

- Good for: schema-on-read flexibility (debug new derivations without reindex), ad-hoc aggregations, rare filters.
- Bad for: hot query paths — Painless runs per doc, no doc values, no cache. A runtime field in a `terms` agg over 10M docs will kill you.

### Q12. 100k vs 100M tenant

**Never "one index per tenant" at 10k tenants.** Each index is at least 1 primary × (1 + replicas). 10k tenants × 2 shards = 20k shards before any scaling — cluster state explodes, master overloaded.

**Strategies:**
- **Shared pool with custom routing** (`routing=tenant_id`): one shard hit per query → fast. Risk: hot shards when one tenant's traffic dominates. Risk: one tenant's heavy doc breaks mapping for everyone.
- **Tier by size**:
  - Tier 1 (large, >10M docs): dedicated index, 10–30 shards.
  - Tier 2 (medium): grouped indices, e.g., 50 tenants per index.
  - Tier 3 (small): shared pool with routing.
- Monitor skew; migrate tenants between tiers as they grow.

**"Too many shards" fails first via:** master CPU saturation during cluster state publishes; slow node-join/leave; long recovery after a node restart; cluster state too big to gossip in one message.

**Custom routing pitfalls**: if traffic is Pareto-distributed, 10% of tenants ≈ 90% of shard load. Mitigate with over-provisioned shards for top tenants + periodic rebalancing.

---

## 3. Indexing Performance & Throughput

### Q13. Reindex 500M docs in 6h

Target throughput: ~23k docs/s sustained.

1. **Prep target index**: `number_of_replicas: 0`, `refresh_interval: -1`, `index.translog.durability: async` (short-term).
2. **Parallelize**: use `_reindex` with `slices: auto` (slices by shard) or, for >>100M docs, an **external pipeline** — Spark with `es-hadoop`, Flink, or parallel bulk workers reading from source.
3. **Batch size**: start at 5–15 MB per bulk, tune by watching write-thread-pool rejection rate.
4. **Post-bulk**: restore `refresh_interval`, bump replicas back (ES will copy from primary — faster than double-indexing), revert translog durability, optionally `_forcemerge` to 1 segment if truly read-only afterward.
5. **Alias swap**: point the read alias at the new index atomically via `_aliases` atomic action.

Pitfall: `_reindex` is a single HTTP call run by the cluster; it's fine up to tens of millions but gets brittle at 500M. Prefer external orchestration with checkpointing and retries.

### Q14. Bulk size

Start **5–15 MB** per request. Real tuning:

- Watch `_cat/thread_pool/write?v` for `rejected` > 0.
- Watch `indices.store.throttle_time` — if rising, merges are back-pressuring.
- CPU ~70–80% is the sweet spot; higher means you're saturating.
- Small docs: 1000–5000 per bulk; large docs (10s of KB): 50–200.

Don't assume "bigger is better" — a 100 MB bulk locks up a worker and increases tail latency.

### Q15. Indexing latency spike playbook

1. `_cat/thread_pool/write?v` — rejections? Queue depth?
2. `_nodes/hot_threads` — what's on CPU? Often analyzers or merges.
3. `_nodes/stats/indexing,merges,refresh,translog` — merge backlog? translog huge?
4. Disk IO wait (`iostat`): merges are IO-bound.
5. GC: old gen filling → allocation rate too high.

**Decisions**:
- Rejections under burst → upstream backoff (retry with jitter, slow bulk producer) **before** scaling.
- Sustained load → scale nodes (more parallelism) only after confirming CPU / IO is actually the bottleneck on existing nodes.

---

## 4. Search Performance & Latency

### Q16. p99 spike debug path

1. **Scope**: is it all queries or a class? Check metric dashboards by query type / tenant.
2. **Profile**: `"profile": true` on a representative slow query — shows per-shard, per-query-component time.
3. **Slow log**: raise `index.search.slowlog.threshold.query.warn` to 100 ms temporarily; sample.
4. **Caches**: did a mass refresh invalidate query cache (heavy write burst)? Is request cache thrashing?
5. **GC**: old gen after concurrent cycle climbing? Classic heap pressure profile.
6. **Hot shard**: look at per-shard latency. Adaptive replica selection mitigates but doesn't fix a truly slow shard.
7. **Noisy neighbor**: a different tenant running a heavy agg. Use `_tasks` API to find long-runners.
8. **Network**: cross-zone latency, packet loss on a specific node.

### Q17. Caches: query, request, fielddata

- **Query cache** (node-level, default 10% heap): caches **per-segment filter results** (bitsets). Only caches:
  - Clauses in filter context.
  - Segments ≥ 10k docs (to avoid churn on small segments).
  - "Cacheable" queries (not `now`, not expensive script).
- **Request cache** (node-level, default enabled for `size: 0`): caches the full shard-level response keyed by request body. Invalidated on refresh. **Most useful for dashboards** (heavy aggregations, rarely-changing data).
- **Fielddata cache**: on-heap materialized-from-inverted-index structure for sorting/aggregating `text` fields. Mostly obsolete — use `keyword` + doc values. Still used for global ordinals in string aggregations (but those are separate accounting now).

**Hurts when**: indices refresh rapidly (every 1s) → request cache invalidates constantly → cache fill cost exceeds hit savings.

### Q18. filter vs must

- `must`: contributes to `_score` (BM25 math runs).
- `filter`: yes/no only, **no scoring**, and wrapped-bool-filter clauses are **cacheable in the query cache**.
- Rule: anything that's a hard predicate (category, in_stock, price range) goes in `filter`. Anything that's about relevance (title match, description match) goes in `must`/`should`.

### Q19. Deep pagination

Page 5000 with size 20 = `from=99980`. Every shard has to collect the top 100,000 docs (its local slice), merge to coordinator → explodes memory and CPU.

- **Real fix**: PIT + `search_after`. Stateless cursor over sort values; O(size) per page regardless of depth.
- **Product fix**: cap pagination at page 100. Nobody shops past page 10; organic traffic past that is usually bots.
- If you truly need full export: `scroll` (deprecated-ish but still works) or PIT with search_after in a batch job.

### Q20. Did-you-mean

- **`term` suggester**: per-token edit distance; fast, dumb, no context.
- **`phrase` suggester**: scores candidate corrections using n-gram language model (needs shingle field). Better for multi-word.
- **Completion/context suggester**: great for autocomplete, not spell correction.
- **External**: SymSpell or a learned model (seq2seq over query logs) — wins when you want tenant-specific vocab, learned corrections from reformulations, or contextual correction ("appl" → "apple" vs "Apple").

ES built-ins break down when the correction requires knowing *what the user meant*, not just edit distance.

### Q21. Autocomplete for 10M titles, <50 ms

- **Completion suggester**: FST-based, memory-resident per shard. Sub-10 ms typical. Limits: no generic filtering (only context fields declared at mapping time), fuzzy distance max 2, can't easily combine with relevance signals.
- **`search_as_you_type`** (my default for ecommerce): three subfields (2-gram, 3-gram, prefix) under the hood; supports normal query DSL so you can filter on availability and combine with BM25. Higher index size (~3x the base field) but flexible.
- **Edge n-grams**: classic, flexible, heavy index. Fine for <1M.

For 10M with filtering by in_stock and region, `search_as_you_type` is the pragmatic choice.

### Q22. Aggregations on high-cardinality fields

- **Global ordinals**: per-shard mapping from term bytes → numeric ordinal, rebuilt after refresh if a new term appears. Cost scales with unique terms.
- **`eager_global_ordinals: true`** at mapping: builds on refresh, not on first query → predictable latency, slightly higher refresh cost.
- **`execution_hint`**: `map` (builds small hashmap per-request, good for few buckets / high-cardinality-but-we-only-want-top-10), `global_ordinals` (default, uses the shared structure).
- **`composite` agg**: paginate through buckets when you truly need all of them (e.g., export all brands).
- **Cardinality**: HyperLogLog; `precision_threshold` controls memory vs accuracy (default 3000 — precise below that, approximate above).

---

## 5. Ecommerce-Specific

### Q23. Price updates every 5 minutes, millions of SKUs

Truth: "partial update" (`_update`) in ES **is not partial at Lucene level** — it fetches `_source`, merges, reindexes the whole doc. A price-only change = full doc rewrite = full invalidation of segment membership for that doc.

**Options:**

| Strategy | Pros | Cons |
|---|---|---|
| (a) Separate price index, client-side join | No product-index writes from price churn; clean separation of concerns | 2 queries per search; join complexity; can't easily sort/filter by price |
| (b) `update_by_query` with painless for tier-wide updates | Batches many docs into one operation | Still rewrites docs; hits the index hard; tricky ordering |
| (c) Denormalized per-tier fields (`price_USD_retail`, `price_EUR_B2B`…) | Query-time simplicity | Combinatorial field explosion; update storms on every tier change |
| (d) External price service, rerank-time lookup on top-K | Product index stays stable; price logic lives where it belongs | Latency budget; cache invalidation; out-of-stock filtering must be elsewhere |

**Practical pattern at scale**: (d) for pricing logic, with an indexed floor price per product (`min_price`, `max_price`) in ES for filter ranges. Top-K candidates come from ES; actual price/availability is fetched live for just those K docs.

**`rank_feature`**: a field type indexed as a short posting list per value, enabling efficient top-K queries on numeric signals. Doesn't avoid doc rewrites on update, but enables faster filtering/boosting than a plain `float` in some queries.

### Q24. Multi-warehouse inventory

Data model:
```json
"availability": [
  { "warehouse": "DE-1", "qty": 5 },
  { "warehouse": "US-E", "qty": 0 }
]
```

If you need "show products available in user's region": denormalize `available_regions: ["EU", "US-E"]` (keyword array). Filter: `terms: { available_regions: [user.region] }`.

Nested type only if you need per-warehouse atomic queries ("warehouse=DE-1 AND qty>0") in the same doc.

Sync: CDC from OMS → Kafka → bulk-index into ES. Latency SLA typically 1–5 minutes for catalog freshness.

Push (OMS emits events) beats pull (ES cron polls). Pull means ES owns scheduling; push keeps OMS as the source of truth.

### Q25. Synonyms: index-time vs search-time

| | Index-time | Search-time |
|---|---|---|
| Query speed | Fast | Slower (query tree expands) |
| Change cost | **Reindex** | Hot-reload |
| Scoring | Skews IDF for expanded terms | Correct IDF |
| Phrase queries | Works naturally | Needs synonym_graph filter + `auto_generate_synonyms_phrase_query` |

**8.x Synonyms API**: manage sets via REST (`PUT _synonyms/{set}`), stored in cluster state, hot-reload via `_reload_search_analyzers`. Before this, `synonyms.txt` had to be copied to every node and reloaded — operational pain.

**Synonym graph vs synonym filter**: the graph filter preserves position information for multi-word synonyms ("ny" → "new york") so phrase queries work; the old filter only worked for single-word equivalences.

**Testing synonym changes safely**:
1. Shadow index with new synonyms.
2. Golden query set: run both indices, diff top-K.
3. Monitor zero-result rate shift on a canary slice.
4. Measure NDCG delta against held-out judgments.

### Q26. "leather couch" vs "leather sofa"

When `couch → sofa` is added:
- Synonym expansion inserts `sofa` at `couch`'s position.
- `match_phrase` depends on exact positions; if positions don't align (common with older filter), phrase match breaks.
- `synonym_graph` + `auto_generate_synonyms_phrase_query: true` handles this.
- `minimum_should_match` math changes once clauses multiply.

Use `_explain` on a doc to see exact scoring breakdown; compare "leather couch" and "leather sofa" against the same doc and you'll see which term contributed what.

### Q27. 15 languages

Approach: **one field per language**, with language-specific analyzers, queried via `multi_match` weighted by user locale.

```json
"title_en":  { "type": "text", "analyzer": "english_custom" },
"title_de":  { "type": "text", "analyzer": "german_decompound" },
"title_ja":  { "type": "text", "analyzer": "kuromoji_custom" },
...
```

- **ICU plugin**: better tokenization for non-Latin scripts; normalization (NFC/NFKC).
- **Stemmers**: `light_english` (less aggressive, preserves singular/plural), `snowball` variants, `hunspell` (dictionary-based, higher quality but requires dictionary files), `kuromoji` (Japanese), `nori` (Korean), `smartcn` (Chinese).
- **Detect language at index time**: cld3 or langdetect in the ingest pipeline, populate `lang` field.
- **At query time**: trust user locale; fall back to multi_match across several language fields with lower boost.
- **Fallback case**: product indexed only in English, user queries in German → include `title_en^0.3` in multi_match to still find it.

Alternative: one index per language. Cleaner analyzer isolation but more indices to operate. Prefer single index unless query routing by language is natural.

### Q28. German compound decomposition

`Waschmaschine` → `Wasch` + `Maschine`.

- **`decompounder_token_filter`** with a dictionary (`dictionary_decompounder`) or hyphenation patterns (`hyphenation_decompounder` + TeX patterns).
- Sources: OpenThesaurus, FreeDict, BNC dictionaries.
- Curation: false splits (e.g., "Donau-dampfschiff" producing noise). Maintain an allowlist/denylist.
- Index-time decompounding → bigger index but query-time simplicity. Decompound once at indexing, don't at query.

### Q29. Boost new + in-stock, sort by relevance

```json
{
  "query": {
    "bool": {
      "must":   [ { "match": { "title": "{query}" } } ],
      "filter": [ { "term": { "in_stock": true } } ],
      "should": [ { "rank_feature": { "field": "freshness_score" } },
                  { "rank_feature": { "field": "popularity_score" } } ]
    }
  }
}
```

- **`rank_feature`** preferred over `function_score` in 7.x+: the `rank_feature` query supports top-K short-circuiting via WAND/block-max, so ES can skip docs that can't possibly make the top N. `function_score` scores every match.
- **`script_score`** is last resort — per-doc Painless.

**Don't tune by vibes**: hold a judgment set (query → graded relevance), run a grid search or Bayesian opt on boost weights, pick the set that maximizes NDCG@10 on held-out queries. Then A/B test the winner online.

### Q30. LTR in 8.7

**8.7 predates built-in LTR** (that shipped in 8.12). Options:

- **Elastic LTR plugin** (community, based on OpenSearch LTR plugin lineage): logs features at query time, trains XGBoost/Ranklib externally, deploys model file, executes in a `sltr` query clause to rerank top-K.
- **External rerank service**: ES returns top 100–500 via BM25/filters, a reranker service fetches features and scores (learned model). Separates concerns; cleaner if you're already running an inference tier.

**Pipeline:**
1. Log features + result list + session outcome (click, ATC, purchase) at query time.
2. Build training set: (query, doc, features, graded label from clicks or editorial).
3. Train pairwise / listwise LTR model (LambdaMART typical).
4. Offline NDCG eval.
5. A/B test against existing ranker.
6. Deploy model; monitor feature drift.

### Q31. Semantic / vector on top of BM25

- **`dense_vector`** field, index: true, similarity: cosine, **HNSW** index.
- **HNSW params**:
  - `m` (default 16): edges per node in graph. Higher → better recall, more memory.
  - `ef_construction` (default 100): candidates considered during build. Higher → better graph, slower indexing.
  - At query: `num_candidates` controls how many candidates HNSW visits. Higher = better recall.
- **`knn` query**: GA in 8.0. Can combine with filter.
- **Hybrid search**:
  - Naive: sum of normalized BM25 + kNN scores.
  - **RRF** (Reciprocal Rank Fusion): robust to score scales; GA in 8.8. **In 8.7 RRF is technical preview** — worth probing whether the candidate knows that.
- **Embedding service**: runs outside ES (OpenAI/Cohere/own model). Latency budget: 20–100 ms for query embedding. Precompute doc embeddings in batch.
- **Memory math**: 1M docs × 768 dims × 4 bytes = ~3 GB per shard (before replica). Scalar quantization (int8) cuts 4x; BBQ (binary quantization, later versions) cuts further with recall cost. In 8.7 you can do `element_type: byte` for int8.

---

## 6. Shards, Replicas & Topology

### Q32. Picking `number_of_shards`

- **Target shard size**: 20–50 GB for search-heavy, <20 GB for update-heavy (merging is cheaper on smaller shards).
- **Per-node cap**: rough rule of 20 shards per GB of heap. 30 GB heap node → ~600 shards max (including replicas).
- **Project growth**: you cannot change shard count on a live index. If you plan 10x growth, either start with more shards or plan a reindex checkpoint.
- **Parallelism**: one shard = one search thread per query on that shard. Small index with 1 shard will use 1 CPU per query. Large index benefits from parallelism up to ~CPU count per node.
- **Shrink/split API**: `_shrink` (fewer shards, must be factor) and `_split` (more shards, must be multiple) exist but require downtime (block writes). Reindex is usually cleaner.

### Q33. Replicas

- **Benefits**: read throughput (queries can hit any copy), HA (primary loss ⇒ replica promotes).
- **Costs**: 2x storage, 2x indexing (every op replicated).
- **Preference**: `_local`, `_primary`, user-id as sticky routing. **Adaptive replica selection** (default on in 7.x+) uses observed per-node latency to pick the fastest copy.
- **`wait_for_active_shards`**: `1` (default) waits only for primary; `all` waits for all in-sync replicas. `all` raises indexing latency but guarantees durability against immediate primary loss.

### Q34. Hot-warm-cold

- **Time-series data** (logs, metrics, audit): perfect fit. Daily rolling indices; ILM demotes older ones to warm (HDD nodes) then cold (slower, cheaper) then frozen (object storage via searchable snapshots).
- **Product catalog**: usually all-hot. All docs are queried. Only makes sense if you have years of archived product history you rarely query.
- **Knobs**: `index.routing.allocation.include._tier_preference: data_hot,data_warm,data_cold`.
- **Frozen tier** (8.x): searchable snapshots on S3. Queryable but 100x slower than hot. Rarely what ecommerce needs.

### Q35. CCR vs active-active

- **CCR (Cross-Cluster Replication)**: async leader-follower at the shard level. RPO > 0 (seconds of lag). RTO: seconds to minutes to manually promote follower. Simpler, fully supported.
- **Active-active**: upstream writes both clusters via the ingest pipeline; each cluster is an independent primary. RPO ≈ 0; failover instant but application-level. Complex — ordering guarantees, conflict resolution (last-write-wins vs CRDT), dual indexing infra.
- **Catalog context**: CCR is usually enough. A few seconds of staleness on a product edit is acceptable during a region failover.
- **CCS (Cross-Cluster Search)**: solves a *different* problem — query fan-out across clusters without replicating data. Use when each region owns regional data and you want a unified query surface.

---

## 7. Elasticsearch 8.x Specifics

### Q36. Meaningful 7 → 8 changes

- **Security on by default**: TLS between nodes, auth required, self-signed certs generated on first start. Major ops change — no more `curl :9200` without credentials.
- **Types removed entirely** (types were soft-deprecated in 7; `_doc` is all that remains in 8).
- **kNN GA** (8.0).
- **Transport protocol**: newer wire formats; mixed-version clusters only during rolling upgrade within minor boundaries.
- **New cluster coordination** was actually 7.0 — don't credit 8 for it.
- **REST API breaking changes**: deprecated query types removed, some request formats changed (check upgrade guide per minor).

### Q37. 8.7 specifics and upgrade story

- **Upgrade path rules**: to go `7.x → 8.y`, you must first be on the latest 7.17.x. Then rolling upgrade to 8.x.
- **Rolling upgrade** supported between minor versions within a major.
- **Full cluster restart** only required when going between incompatible majors (e.g., reindex-from-remote cases).
- **8.8+ adds** (not in 8.7): ELSER GA (sparse vector retrieval), RRF GA, improved vector quantization.
- **8.12+ adds**: built-in LTR.

So on 8.7 you'll often lean on plugins/external services for LTR and RRF.

### Q38. Synonyms API vs file-based

- **Files**: `config/analysis/synonyms.txt` must be distributed to every node. Reloading requires `_reload_search_analyzers`. State lives outside cluster — drift risk.
- **Synonyms API** (8.x): `PUT _synonyms/{set_name}`, stored in cluster state, versioned, hot-reloaded. Works with search analyzers via `synonyms_set` param.

---

## 8. Monitoring & Observability

### Q39. Top 10 metrics

1. **Cluster status** (green/yellow/red) — paging signal for red.
2. **JVM heap used %** and **old gen after concurrent GC** (target <75%; sustained >85% = pre-OOM).
3. **GC time per minute** (young: tens of ms; old: should be rare and <1s).
4. **CPU utilization** per node.
5. **Disk used % + disk IO wait**.
6. **Search latency p50 / p95 / p99**.
7. **Search throughput (QPS)**.
8. **Indexing rate + latency**.
9. **Thread pool rejections** (`write`, `search`, `bulk`).
10. **Refresh / flush / merge rates and times**.

Plus: circuit breaker trips, pending cluster tasks (master backlog), field data memory.

### Q40. Slow log without drowning

Per-index thresholds:
```
index.search.slowlog.threshold.query.warn:  10s
index.search.slowlog.threshold.query.info:   1s
index.search.slowlog.threshold.fetch.warn:   1s
index.indexing.slowlog.threshold.index.warn: 10s
```

- Ship slow log via Filebeat to a dedicated log cluster (never the same cluster — it'll amplify issues).
- Correlate with request tracing: app sends `X-Opaque-Id` header → appears in slow log.
- For sampling, tune `.info` to 1s and `.warn` to 10s so routine cases get visibility, bad cases get alerts.

### Q41. Circuit breakers

- **Parent** (default 70% heap): top-level guard.
- **Fielddata**, **Request**, **In-flight requests**, **Accounting**.

Trip → `CircuitBreakingException` to caller. Correct reaction:
1. Identify the caller (query, tenant, endpoint).
2. Fix the query: limit agg `size`, cardinality `precision_threshold`, pagination depth, filter out doc-heavy fields.
3. Only raise limits after you've proven the workload is legitimate and won't grow.

### Q42. Search quality in prod

- **Zero-result rate** segmented by query length / language / tenant / device. Sudden jump = index or query pipeline regression.
- **CTR by position**: watch distribution, not just total. A shift from "click pos 1" to "click pos 5" suggests ranking regression.
- **Add-to-cart rate, conversion, revenue per search**.
- **Session metrics**: reformulation rate, abandonment, time-to-click.
- **Query sampling**: log a sample of (query, result IDs, clicks) for offline NDCG against a judgment set. Sanitize PII.

### Q43. Yellow cluster triage

1. `_cluster/health` — see unassigned shard count.
2. `_cat/shards?h=index,shard,prirep,state,unassigned.reason | grep UNASSIGNED`.
3. Common `unassigned.reason`:
   - `NODE_LEFT` — node is down, wait for its return or force-reassign.
   - `ALLOCATION_FAILED` — retry with `POST _cluster/reroute?retry_failed=true`.
   - `CLUSTER_RECOVERED` / `INDEX_CREATED` — just waiting.
   - `DISK_THRESHOLD` — flood-stage, free space or bump watermark.
4. `GET _cluster/allocation/explain` — ES tells you exactly why. Start here once you've identified the unassigned shard.
5. Logs on the ex-owning node for hints.

---

## 9. Failure Modes & Incidents

### Q44. Worst incident — behavioral

Look for: specific symptom (metric), user impact, debug path, root cause (not just fix), preventive action (alert added, guardrail added, postmortem).

Bad answer: "The cluster was slow so we restarted it and it worked." No root cause. No learning.

Good answer shape: "p99 spiked to 30s. Root cause was mapping explosion — a tenant was writing dynamic fields per product SKU. We triaged by freezing their index, added `mapping.total_fields.limit` enforcement at the ingest layer, and introduced a per-tenant mapping budget dashboard."

### Q45. 10k-term `terms` query blowing up CPU

**Short term:**
- `_tasks` API → find the task → `POST _tasks/{id}/_cancel`.
- Rate-limit the caller at the API gateway.
- If the query is stored in a client, push a client config update.

**Long term:**
- `indices.query.bool.max_clause_count` (default 4096 in 8.x) — caps the size. Don't raise it.
- **`terms` lookup**: store the ID list in another index, reference by document ID. ES fetches it once.
- Query validation at the API layer: reject requests with > N clauses at ingress.

### Q46. Heap pressure: ecommerce suspects

- Unbounded **aggregations**: `terms` agg with `size: 10000`; cardinality agg with high `precision_threshold`; deeply nested aggs.
- Deep **pagination**.
- **Scripts** (Painless) in sort / agg — per-doc overhead, no caching.
- **Fielddata** accidentally triggered on a text field aggregation.
- **Mapping explosion** → cluster state size grows, every node holds it.
- Large **nested** docs with heavy `inner_hits`.

### Q47. Mapping conflict on rollout

- Field type is immutable once mapped.
- **Options:**
  1. **New field name**: `title_v2`, dual-read, deprecate old.
  2. **Reindex to new index** + atomic alias swap (`POST _aliases` with add/remove in one action).
  3. **Dual-write** during migration window.
- **Prevention**: mapping schema reviewed in CI; component templates; `dynamic: strict` at core level.

---

## 10. Experimentation & A/B

### Q48. Structuring an experiment

- **User-level split** (hash `user_id` → bucket, persisted): best for any metric that accumulates across sessions (conversion, retention). Sticky ⇒ same user always sees the same variant ⇒ independence of observations preserved.
- **Session-level**: acceptable if users are anonymous and metrics are session-scoped.
- **Query-level**: violates independence for session metrics. Only acceptable for narrow per-query measures (e.g., interleaving — which itself is a preference measure, not a business metric).
- **Dual-index vs same-index-different-query**: dual-index lets you test mapping/analyzer changes, not just query-time changes. Costs more (double storage during test).

### Q49. Metrics

**Online:**
- CTR@K (position-adjusted with propensities).
- Add-to-cart rate per search, conversion rate per search, revenue per search.
- Zero-result rate.
- Query abandonment, reformulation rate.

**Offline:**
- NDCG@K: discounts gains by position, uses graded relevance (0–4). Best overall metric if you have graded judgments.
- MRR: first relevant position. Good for known-item search (user has one target).
- MAP: averaged precision across ranks. Good for multi-relevant retrieval.

**Guardrails:**
- p99 latency regression.
- 5xx / error rate.
- Cost per query.

**Tradeoffs:**
- Offline is reproducible, fast, cheap. Biased by judgment quality; correlation with online is imperfect.
- Online is ground truth for business value but slow, noisy, confounded by seasonality, launches, etc.

### Q50. Duration & stopping

- **Power analysis**: pick MDE (minimum detectable effect), baseline variance, α = 0.05, power = 0.8 → required sample → required duration at your traffic rate.
- **Minimum 1 full week** (7d) for weekly seasonality — weekend ≠ weekday shopping patterns. Usually 2 weeks.
- **Peeking** inflates false positive rate: classic fixed-horizon testing assumes you look once. If you peek, use **sequential methods** (SPRT, Bayesian posteriors with decision thresholds) that are peek-safe.
- **Guardrail early stop**: if p99 latency regresses >20% or error rate rises, stop the test regardless of CTR. Do not tolerate latency regressions for relevance wins — users notice slow more than they notice slightly-different results.

### Q51. Interleaving

- **Team-draft interleaving**: two rankings A, B; take turns drafting non-duplicate picks into an interleaved list. User clicks → credit the team that drafted the clicked doc.
- **Balanced interleaving**: alternative credit scheme (less biased in specific cases).
- **Sensitivity**: 10–100x more samples-efficient than A/B for ranking preference.
- **Limit**: measures which ranking the user prefers, **not** business impact. Revenue, conversion not measurable.
- **Pattern**: interleave to iterate rankers rapidly; confirm winner with a full A/B on revenue metrics before shipping.

### Q52. Position bias

Users click top because it's at top (examination bias), not only because it's best.

**Correction methods:**
- **Propensity weighting**: each click weighted by 1/P(examined at rank k). P estimated from user studies or randomization.
- **Estimating propensities**:
  - Position-based model (PBM).
  - Cascade model (user examines sequentially, leaves on click).
  - **RandPair** (Joachims): randomly swap adjacent positions in a small fraction of traffic → directly observe relative examination probability.
- **Intervention-based**: randomize positions on a slice (costs UX) and use observed click rates as unbiased estimates.

### Q53. Judgment set maintenance

- **Sources:**
  - Editorial team: high quality, expensive, slow.
  - Crowd (MTurk-style): cheap, noisy — need redundancy (3 raters per query-doc) and agreement scoring (Krippendorff α or Fleiss κ).
  - Click models (pseudo-judgments): scalable, biased by current ranker. Use as supplement, not ground truth.
- **Query sampling**: head (top 100 popular), torso (1k–10k), tail (long-tail, rare). Evaluating only head gives you tunnel vision — tail is often where relevance is worst.
- **Refresh cadence**: monthly for active catalogs; trigger on catalog changes (new category, rebrand).

### Q54. +2% CTR, flat revenue — ship?

No obvious answer. Probes:

- **Where did clicks go?** If clicks moved to cheaper products, revenue flat makes sense — but it's a bad outcome for the business.
- **Downstream metrics**: add-to-cart rate, conversion, average order value.
- **Latency**: was there a tradeoff? Cost per query changed?
- **Engagement quality**: session length, return rate (longer-term).

Default: **don't ship** if business metric is flat/negative. CTR alone isn't a business metric — it's an engagement proxy that can be gamed.

---

## 11. System Design Scenarios

### Q55. B2B platform search, 10k tenants, 10M avg, 500 QPS/tenant, <150 ms p99

**Tenant topology:**
- Large tenants (>10M docs or >100 QPS): dedicated index, 5–10 shards.
- Medium tenants: grouped indices (~50 tenants each) with custom routing.
- Small tenants: shared pool, routing by tenant_id.
- Boundary recalculated monthly; automated migration job.

**Update pipeline:**
- Kafka topic per region, `product_id` as partition key.
- Idempotent bulk workers (retry on transient failures, DLQ on poison pills).
- Schema registry (Confluent/Apicurio), contract tests in CI.

**Query API:**
- Per-tenant config (analyzers, field weights) loaded from a config store, cached in app tier (short TTL for relevance changes).
- Query builder translates tenant-neutral search DSL → ES query with tenant's analyzers, boosts, filters.

**Relevance rollout:**
- Shadow index for mapping changes.
- A/B framework for query changes (user-level split).
- Canary to 1 tenant → 10% → all.

**Cost model:**
- Nodes sized by hot data + peak query RPS.
- Monitor cost per tenant; alert on outliers.

### Q56. Indexing pipeline design

1. **Source**: catalog service emits `ProductUpdated` events (Protobuf/Avro). Include full state, not just delta — simplifies consumers.
2. **Bus**: Kafka. Partition key = `product_id` to preserve per-product ordering.
3. **Consumer**: idempotent bulk worker.
   - Batch 500–2000 events, flush on size or time.
   - Dedup by `product_id` within batch (last write wins).
   - Error handling: retry transient (503, timeout); DLQ poison pills (mapping conflict, etc.).
4. **Schema evolution**: versioned schema in registry; consumers tolerate unknown fields; producers don't drop known fields without deprecation.
5. **Backfill**: separate bounded-rate backfill topic, or replay from Kafka offset.
6. **Bootstrap from scratch**: snapshot + replay from Kafka retention window. RPO = retention window (say 7 days).

### Q57. Trending now

- **Pure ES**: click events indexed into a `clicks_*` index; agg over `now-1h` grouped by product; write back as `rank_feature` on product index every few minutes. Works at moderate scale, doesn't scale to billions of events.
- **Better**: Flink or Kafka Streams consumes click events, maintains a rolling-window aggregate per product, emits "trending score" to Kafka, an indexer writes it to ES as `rank_feature`.
- Query: `rank_feature` boost on `trending_score` field.

### Q58. Personalized ranking without blowing latency

- **User embedding**: precomputed offline (daily batch from behavior); stored in Redis/user store, keyed by user_id.
- **Retrieval**: BM25 + filters returns top 100–500 candidates.
- **Rerank**: fetch user vector once per request; compute user × product vector dot product for top-K; resort.
- **Budget**: ES retrieval 30 ms, user vector fetch 2 ms, rerank 5–15 ms, fetch `_source` for top 20 → total under 60 ms.
- **Cold start**: no user vector → fall back to global ranking. Blend in as signal accumulates (7 days, N events).

---

## 12. Engineering Practice & Stack Fit

### Q59. Java/Kotlin → Scala

Honest posture: "There's a learning curve. I've shipped Kotlin in production for years, so FP idioms aren't foreign — I've used Arrow and functional Kotlin patterns. Scala's type system and the ecosystem (cats, zio, Akka, implicits / `given`) is deeper and I'd expect 2–3 months to be productive and 6 months to contribute at senior level on library / compiler-plugin territory. I'd want to pair with someone on the team for the first weeks."

Red flags: "Scala and Kotlin are basically the same, I'll pick it up in a week." Nope.

### Q60. Testing ES code

- **`testcontainers-elasticsearch`** for integration tests — real ES per test class.
- **Query DSL snapshot tests** — assert the generated JSON for a given input (regression protection).
- **Relevance golden set**: pinned (query, expected top-K) pairs, assert NDCG ≥ baseline in CI. Runs against a seeded test corpus.
- **Unit**: query builder logic, filter compositions, tenant config resolution.
- **Contract tests**: ingest event schema.

### Q61. Reviewing a query change

- Run `_explain` against a sample doc — does the scoring breakdown match the intent?
- Run `_profile` on representative query — any new expensive clause?
- Consider tail tenants: does this still work at tenant scale 100x / 100k docs vs 100M?
- Ask: what metric does this improve? What was the offline NDCG delta? How will we know online?
- Check: does it depend on a mapping change? If so, how's that rolled out?

### Q62. Pushback — behavioral

Good answer shape: "PM wanted fuzzy match on SKU. I pushed back because SKU is semi-deterministic and fuzzy matches would create false positives (12345 matching 12346). We instead added did-you-mean + a dedicated SKU lookup endpoint with exact-match + edit-distance-1 only."

Signal: opinion + rationale + alternative + collaboration. Not "I said no."

### Q63. On-call runbook: "search is slow"

1. **Dashboard**: open the search latency + cluster health + GC dashboards.
2. **Scope**: is it everywhere, one tenant, one query shape?
3. **Recent changes**: deploy in last 2h? Mapping change? Traffic spike?
4. **Cluster health**: green? Any unassigned?
5. **Hot threads**: `_nodes/hot_threads` — what's on CPU? Merges, GC, query execution?
6. **Tasks**: `_tasks?detailed=true` — any long-runners hogging threadpool?
7. **Shed load**: if cluster can't cope, rate-limit at API gateway. Don't hope for recovery under sustained overload.
8. **Rollback**: if deploy-correlated, revert.
9. **Postmortem**: add a guardrail that would catch this earlier next time.

---

## 14. Query Understanding & Intent

### Q64. Broad vs specific query detection

**Signals**, cheapest first:

| Signal | Source | What it tells you |
|---|---|---|
| Token count | Query string | 1–2 tokens usually broad; 5+ tokens usually specific |
| Character length | Query string | Proxy for specificity; 4 chars vs 40 chars |
| Entity density | NER / gazetteer hits | "nike air max 90" — 1 brand + 1 model = specific |
| Structured intent tokens | Regex / rules | Sizes, colors, price patterns, SKU-like strings |
| Match count | ES `_count` or approximate from `total` with `track_total_hits` | 100k+ matches = broad; 10 = specific |
| Top-K category entropy | Agg on result set | High entropy (clicks spread across 5+ categories) = broad |
| Historical click entropy | Query log (last 30d) | Same as above, from real clicks |
| Query embedding distance to known centroids | Pretrained encoder | "is this closer to a category label or a SKU?" |

**Production pattern**:
- **Head queries** (top 10–50k): precomputed classification table, refreshed daily from click logs. Trust click entropy.
- **Torso / tail**: lightweight online classifier (logistic regression / gradient boost) on cheap features (length, entity count, index match count estimate). Run at query time.
- **Very rare tail**: default to specific, fall back on zero-result handling if it fails.

**Flip handling**: TV ad → a tail query becomes head overnight. Mitigations:
- Recompute classification daily, not weekly.
- Anomaly detector on query volume — alerts product team; enables fast re-tuning.
- Safe defaults: if match count > threshold, treat as broad regardless of history.

### Q65. "Shoes" → laces on top

**Why**: BM25 on a 1-token query against a field like `title` favors docs where `shoes` appears with high tf and short field length. A pair of laces might have `title: "Shoes Laces"` — two short tokens, high relative tf — winning against a doc like `"Nike Air Zoom Pegasus 40 Men's Running Shoes"` where `shoes` is one of many tokens.

**Fixes (structural):**
- **Category-aware scoring**: require a match on `category` field; boost docs where category matches the query intent ("shoes" → category: footwear).
- **Entity-type boost**: if query matches a known category/brand/type entity, boost docs where that entity is the *primary* type.
- **Field weighting**: search `title^3 + category^5 + description^0.5` — boost the structured fields.
- **Minimum doc type**: don't treat accessories (laces, insoles) as the same class as shoes. Use a `product_type` field and weight accordingly.

**Fixes (display)**:
- Category shelves: "Running Shoes (1,240)", "Casual (800)", "Boots (400)".
- Filter pills above the list, not buried in a sidebar.
- Don't present broad queries as a flat ranked list.

### Q66. Broad query page design

"Top 20 by BM25" for "gifts" is wrong because:
- 20 near-duplicates (all bath sets) — zero coverage, zero discovery.
- No guidance on how to refine.
- BM25 doesn't rank for *diversity*.

**Good components:**
1. **Refinement chips**: "For Him / For Her / Under $50 / Experience Gifts" — anticipates the follow-up query.
2. **Diversified top shelf** (MMR, slate optimization, or "one per category"): forces category coverage.
3. **Editorial shelves**: "Trending this week", "Staff picks" — curated rows.
4. **Redirect candidates**: very broad queries can route to a landing page (`/gifts`) with richer merchandising than a search result can show.
5. **Personalization**: blend top personalized picks as a shelf for returning users. Cold-start users get popularity.

**Measuring success differently**: specific queries are judged by NDCG / click on top result. Broad queries should be judged by **depth of engagement** — did the user click into a category, start a sub-search, add to cart? A click on position 1 of a broad page is a weak signal; a category click followed by a narrowed search is a strong one.

### Q67. Zero-result escalation

**Ladder** (stop as soon as you get useful results):

1. **Relax filters**: drop the least confident filter (e.g., exact color) before dropping the most important (category).
2. **Spell correction**: run phrase/term suggester, re-execute if confidence is high. Show "Showing results for X (search instead for Y)".
3. **Synonym expansion retry**: if initial query used a strict analyzer, retry with a more permissive synonym set.
4. **Lower `minimum_should_match`**: from `100%` to `75%` to OR-all. The lower you go, the weaker the match — stop before garbage.
5. **Vector / semantic fallback**: embed the query, kNN against product embeddings. Picks up semantic matches the lexical search missed.
6. **Stem/analyzer relaxation**: if using `light_english`, fall back to more aggressive `snowball`.
7. **Related categories**: if query matches a category name fuzzily, show top products in that category.

**When to stop**: don't substitute irrelevant results just to avoid "no results." A well-messaged empty page ("No exact matches. Did you mean X? Or browse Y") beats a page of unrelated products that erodes trust.

**Observability**: log which relaxation fired per query, and the conversion rate for each step. Persistent reliance on step 5 for a query pattern = fix the index, not the fallback.

### Q68. Navigational query detection

**Signals:**
- Exact or near-exact match against a brand/merchant/collection gazetteer.
- Historical click concentration: 90% of sessions for this query click a single destination (brand page).
- Query-embedding cosine similarity to a brand/collection doc above a threshold.

**Actions:**
- **Confident navigational**: redirect to the destination page. Instant, high conversion.
- **Dual intent** ("nike" = brand page OR shoes list): present a **brand shelf** at top (brand logo, "Shop Nike" CTA) plus a normal result list below. Best of both.
- **Unsure**: don't redirect; let the normal ranker handle it and watch CTR.

**B2B nuance**: "Siemens" from a procurement user likely means "show me Siemens-supplied products in my contract catalog", not "go to Siemens brand page". Detect by user segment; different action per segment.

### Q69. Session reformulation

Sequence "shoes" → "running shoes" → "nike running shoes" carries signal:
- User was dissatisfied with "shoes" results.
- They're narrowing intent, not correcting a typo.
- The final query is the cleanest label for what they wanted.

**Uses:**
- **Deduplication**: don't show the same 10 products the user already scrolled past in query 1 when they refine to query 2.
- **Session personalization**: within the session, boost the category they converged on (running shoes).
- **Refinement suggestion**: if "shoes" → "running shoes" is common, surface "Running" as a refinement chip on the "shoes" results page to save a reformulation step.
- **Label generation for training**: the last query in a reformulation chain is a better positive-label source than the first. Train LTR with `(last_query, clicked_doc)` pairs, not `(first_query, any_click)`.

### Q70. Known-item vs exploratory

Different tasks, different rankers.

| | Known-item | Exploratory |
|---|---|---|
| Example | "iPhone 15 Pro 256GB" | "gifts for hikers" |
| User goal | Find a specific SKU | Browse / discover |
| Best ranker | Lexical exact match dominates | LTR + personalization + diversity |
| Diversification | Hurts — user wants the one thing | Helps — coverage wins |
| Top-1 matters | Massively | Moderately |
| Offline metric | MRR | NDCG@K with diversity discount |

**Serving both**: intent classifier gates which ranker runs. Features: entity density, query specificity score (Q64), user history (logged-in user looking at a SKU pattern = probably known-item), query embedding.

### Q71. Structured intent extraction

Query: "cheap running shoes under 50"

**Extraction pipeline:**
1. **Rule-based extraction** (cheap):
   - Price regex: `(under|below|less than|≤|<)\s*\$?(\d+)` → filter `price ≤ 50`.
   - Gazetteer: brands (`nike`, `adidas`), colors (`red`, `black`), sizes (`M`, `10`, `XL`), categories (`shoes`, `running`).
2. **ML sequence labeling** (harder cases):
   - BERT-based NER fine-tuned on query logs labeled with {BRAND, CATEGORY, COLOR, SIZE, PRICE_RANGE, MATERIAL}.
   - Useful when rules fail ("workout stuff under a fifty" needs the model).
3. **Rewrite** to structured query:
   ```json
   {
     "text": "running shoes",
     "filters": { "price": { "lte": 50 } },
     "soft_signal": "price_sensitive"
   }
   ```
4. **"Cheap" handling**: not just a filter — also a soft-boost on low price within results (user wants affordable, not just under-50).

**Failure modes:**
- "$50 gift card" — don't trigger price filter on the user's own query for a $50 item.
- "size 9 shoes" — don't confuse 9 with price.
- Ambiguous tokens: "black friday shoes" — black is seasonal context, not color.

Mitigation: confidence thresholds per extractor + A/B test on zero-result rate and conversion. If the extractor hurts, turn it off for that pattern.

### Q72. Over-filtered (too narrow)

User applied 5 facets → 3 results. Options:

- **Detect**: result count below threshold (e.g., <10) AND multiple filters active.
- **Suggest broadening**: "Remove 'size 10.5' to see 45 more results."
  - Pick the filter whose removal maximizes new results while preserving the user's apparent core intent (never auto-drop category).
- **Show near-matches**: below the strict 3, show "You might also like" with the narrowest filter relaxed.
- **Inline facet hints**: greyed-out facet values with "(0)" so user sees what they excluded.
- **Genuinely few products**: tiny catalog slice is OK — don't paper over it. Offer waitlist / notify-when-available.

---

## 15. Merchandising & Business Rules

### Q73. Pin X and Y, exclude Z, for "winter sale"

**ES 8.7 implementation** (Query Rules API isn't available — shipped in 8.10):

```json
{
  "query": {
    "pinned": {
      "ids": ["sku-X", "sku-Y"],
      "organic": {
        "bool": {
          "must":      [{ "match": { "title": "winter sale" } }],
          "must_not":  [{ "term": { "brand.keyword": "Z" } }],
          "should":    [ /* additional relevance clauses */ ]
        }
      }
    }
  }
}
```

- **`pinned` query** (7.4+): puts explicit doc IDs at top-N regardless of score. Rest of results come from `organic`.
- **Brand exclusion** via `must_not` in the `bool`.
- **Trigger matching**: don't use `match` on the query text to *detect* "winter sale" — use a **rules index** keyed by canonical query form. At query time:
  1. Normalize incoming query (lowercase, stopword removal, stem).
  2. Look up rule set by key. Options:
     - Exact match on canonical form (simplest).
     - Short-circuit fuzzy / embedding match (handles "winter sales", "the winter sale").
     - Semantic match via embedding if you want "holiday sale" to trigger too (riskier — merchandiser must intend that scope).
  3. Apply rule actions (pin IDs, excluded brands) in the final query construction.

**If they mention Query Rules API** (8.10+): `rule_query` wraps a query and applies a stored ruleset; rules are persisted in cluster state via `PUT _query_rules/{ruleset_id}`. In 8.7 you roll this yourself.

### Q74. Stacking rules without destroying relevance

Risks with 5 unchecked boosts:
- Every boost wins → top-K is all boosted products, organic relevance gone.
- Stacked boosts on the same doc (brand boost + margin boost + freshness boost) → the doc outranks everything.
- Irrecoverable without an "undo" mechanism.

**Guardrails:**
- **Cap total boost per doc**: sum of active boost contributions ≤ Bmax. Anything over is clipped.
- **Weighted linear combination**, normalized: `final = α·bm25 + β·boost_sum` with α >> β so BM25 is still dominant.
- **`rank_feature` with `sigmoid`** or `saturation` (both supported in 8.7): naturally bounded; the function saturates so extreme values don't dominate.
- **NDCG guardrail**: every rule deploy runs offline NDCG on the golden set; auto-revert if regression > X%.

**Execution order** (important):
1. **Filter** (in-stock, visibility) — reject disqualified docs first.
2. **Pin** — explicit top-K placement.
3. **Bury / exclude** — explicit demotion.
4. **Organic scoring** — BM25 + learned model.
5. **Boost modifiers** — small multiplicative nudges (margin, freshness).
6. **Personalization** — top-K re-rank based on user vector.

Violating order (e.g., personalizing before pinning) produces surprising results and broken merchandiser expectations.

### Q75. Time-bounded rules

Essentials:

- **Rule schema** has `starts_at` / `ends_at` (UTC) and `active: bool`.
- **Query time**: filter active rule set by `starts_at ≤ now ≤ ends_at` before application.
- **Timezone**: store rule definitions in the merchandiser's local timezone in the UI, convert to UTC at save. Never store "Friday 00:00" without a TZ.
- **Clock skew**: ES nodes, app servers, and the rules store must share NTP. A 30-second skew across a "sale starts now" boundary = inconsistent UX.
- **Pre-warm**: publish rules a few minutes before activation so caches warm up; activation is just a flag flip.
- **Kill switch**: a global feature flag that bypasses the rule engine entirely. No deploy needed; must be reversible in <1 minute.
- **Staggered rollout**: big rules (Black Friday) should canary to 5% of traffic at start, ramp to 100% over minutes, in case a rule misfires.

### Q76. Margin boost — risks and safe implementation

**Risks:**
- **User trust erosion**: if power users notice the same high-margin brand always wins irrelevant queries, reputation damage.
- **Regulatory** (EU): Platform-to-Business regulation and DSA require ranking transparency. Margin weighting may need disclosure and an explanation mechanism.
- **Metric gaming**: revenue goes up short-term, returns and complaints go up longer-term. Don't judge on revenue alone.

**Safe implementation:**
- **Relevance tier first**: BM25 / LTR produces a relevance score; bucket top-K into tiers (tier 1: score > 8, tier 2: 6–8, …). Re-rank by margin *within* tiers, never across. A lower-relevance item can't jump a more-relevant one via margin.
- **Small multiplier**: `final = bm25 × (1 + 0.1 × normalized_margin)`. Cap the multiplier. Don't allow 30% as a blanket — measure NDCG impact first.
- **A/B test** against:
  - Revenue per search (intended lift).
  - Return rate on the slice.
  - Long-term repeat-purchase rate (trust proxy).
  - Customer complaint / 1-star review rate.
- **Kill conditions**: if trust metrics regress beyond threshold, revert.
- **Transparency**: document the weighting; prepare for a regulatory request.

### Q77. Out-of-stock: filter, demote, or show?

Depends on category and business model.

| Category type | Default | Rationale |
|---|---|---|
| Fashion (seasonal, limited runs) | Demote far, keep visible | Back-in-stock rarely; show builds inspiration, drives to similar items |
| Replenishables (groceries, consumables) | Show with "restock soon" | Loyalty purchases; users will wait |
| Configurable (size/color variants) | Show parent if *any* variant in stock | Avoids hiding the product when only one variant ran out |
| Discontinued | Filter | No recovery path; showing is pure friction |

**Mechanism:**
- `in_stock` as `boolean` or `stock_level` as `integer`.
- Ranking: `function_score` that multiplies by 0.1 for OOS (demote) rather than filter.
- UI: strikethrough + "Currently unavailable" + "Notify me" CTA + "Similar available" shelf.
- Facet default: "in stock" toggle on by default, user can disable.

**Signal to UX**: tell the user you're hiding items ("26 unavailable products hidden"), don't silently erase.

### Q78. Self-serve rule authoring

**Requirements:**
- **Live preview / diff**: author types rule → sees before/after top-10 for sample queries *before* publish.
- **Zero-result guard**: rule that produces zero results on the trigger query gets blocked.
- **Required expiry**: every rule needs an end date (max 6–12 months). Forces revisit, prevents rot.
- **Approval workflow**: author → reviewer (different person) → publish. Audit log with who/what/when.
- **Shadow mode**: rule runs, logs what it *would have done*, doesn't affect serving. Run for a week.
- **Canary**: 5% traffic → 25% → 100% with metric gates between stages.
- **Regression suite**: a set of non-trigger queries runs against the rule set; rule should not affect them. Catches bugs where a trigger condition is too broad.
- **Rollback**: one-click revert; the system should not require a deploy to undo a rule.

**Author UX anti-patterns**:
- Raw Lucene/ES DSL in a text box. Too many footguns. Abstract rules into (trigger, action) forms.
- Allowing arbitrary script boosts. Limit to declarative actions: pin, bury, exclude, boost-by-feature.

### Q79. A/B testing a rule

Harder than ranking-algo A/B because:

- **Rule slice is narrow**: a rule firing on "winter sale" affects maybe 0.5% of traffic. Global conversion metrics dilute to noise.
- **Measure on the affected slice**: identify queries that trigger the rule in treatment (counterfactual: would have triggered in control). Compare metrics on just those queries.
- **Duration**: narrow slice needs longer runs for statistical power. 2–4 weeks is common, not 1.
- **Confounding**: the slice may have its own seasonality. Run across full weekly cycles at minimum.
- **Holdout**: keep a persistent 5% holdout with *no* rules applied. Lets you measure rules' cumulative long-term impact, not just per-rule deltas. A rule that looks net-positive individually may underperform against the holdout because of stacking effects.

### Q80. B2B catalog scoping

**Options:**

1. **`visibility_group` on product + `allowed_groups` on user**
   - Product: `visibility_group: "tier_1"` (or array).
   - User's request carries `allowed_groups: ["tier_1", "tier_2"]`.
   - Filter: `terms: { visibility_group: user.allowed_groups }`.
   - Pros: compact; cache-friendly; fast.
   - Cons: limited expressiveness — works for group-based entitlements, not per-product ACLs.

2. **Terms lookup filter**
   - Each customer has a doc with `allowed_product_ids: [...]`.
   - Query filter: `terms: { _id: { index: "customers", id: customer_id, path: "allowed_product_ids" } }`.
   - Pros: fully flexible per-customer; rule lives with the customer.
   - Cons: allowlist sizes grow; cache invalidation when list changes; list size cap (tens of thousands is fine, millions is not).

3. **External ACL service**
   - Per request, app tier calls ACL service → receives bitmap or compact list → applies as filter.
   - Pros: ACL logic centralized, evolvable; can enforce row-level security across systems.
   - Cons: extra hop (latency); must handle service failures; caching important.

4. **Denormalize at index time** (`visible_to: ["cust_A", "cust_B", ...]` on each product)
   - Works for small customer counts (hundreds).
   - Write amplification on entitlement changes makes this painful at 10k+ customers.

**Mid-session changes**: if entitlements can change mid-session, don't cache too aggressively at the app tier — use short TTLs (60s) or event-driven invalidation.

**Practical choice**: option 1 with group-based entitlements for 80% of customers; option 2 for the few customers with truly custom allowlists. Hybrid is normal.

### Q81. Pin vs personalization conflict

**Default priority**: explicit merchandiser rules > personalization > organic.

**Why**: merchandiser rules encode business intent that the ranker doesn't have visibility into — legal promotions, contractual obligations, inventory push. Personalization is a statistical guess. When they conflict, the human intent wins.

**Edge cases:**
- **Pinned product OOS**: rule must declare fallback behavior. Either:
  - Skip the pin (don't pin OOS); next pinned product shifts up.
  - Keep pinning with "back in stock soon" label (if backorder viable).
  - Treat pin as invalid and alert the merchandiser.
- **Pinned product doesn't match query semantics** (merchandiser error): rule system should validate at publish that pinned IDs actually match the trigger query's intent (heuristic: pinned product has non-trivial BM25 score against the trigger query).

**Observability for debugging**:
- Every response logs the list of rules/signals that fired.
- Per query, log: organic top-5, pins applied, buries applied, personalization vector score, final top-5.
- Searchable log → "why did this product show at #1 for this user" becomes a 1-minute query, not a 1-hour investigation.

### Q82. Catching rules that reduce zero-result but hurt conversion

The rule "optimizes for show-something-at-all-costs" — it fires on queries that would otherwise return zero, but the substituted products don't convert.

**Detection:**
- **Per-rule metrics dashboard**: each active rule tracks
  - Trigger rate (how often it fires).
  - Zero-result rate on affected queries (should be lower than control).
  - Conversion rate on affected queries (should match or beat control).
  - Return rate / complaint rate (lagging indicator).
- **Automated alerting**: conversion on affected slice < control by X% for N days → alert + auto-demote (shadow mode) pending review.
- **"Rule health" dashboard**: sparkline per rule per metric, red/yellow/green status.
- **Automatic disable**: after consistent regression (e.g., 2 weeks), rule auto-disables and notifies author. Prevents rule-rot accumulation.

**Systemic**: the rule engine owns rule quality as a first-class concern — rules are software, not config. Apply the same deploy, monitor, rollback discipline as code.

---

## 16. Image Vector Search at 60M Scale

### Q83. Embedding model choice

Common candidates:

| Model | Type | Dim | Notes |
|---|---|---|---|
| OpenAI CLIP ViT-B/32 | Cross-modal (text↔image) | 512 | Strong baseline, moderate cost |
| OpenAI CLIP ViT-L/14 | Cross-modal | 768 | ~3x cost of B/32, marginal gain for most ecommerce |
| OpenCLIP (LAION) | Cross-modal | 512–1024 | Open weights, many checkpoints; SigLIP and LAION-H are strong |
| FashionCLIP / Marqo-FashionCLIP | Domain-tuned cross-modal | 512 | Dramatic quality win on fashion catalogs |
| DINOv2 | Self-supervised, vision-only | 384–1024 | Best pure visual similarity; no native text querying |
| ResNet-50 features | Legacy CNN | 2048 | Cheap, weaker, rarely worth it now |

**Tradeoffs:**
- **Cross-modal vs pure visual**: CLIP family gives you text-to-image for free (same space). Pure DINOv2 needs a separate text encoder or doesn't support text queries. For ecommerce visual search + "search by text description," CLIP wins.
- **Domain-tuned**: if catalog is mostly one domain (fashion, home), a domain-tuned model often beats a bigger general model. Measure on your catalog, not on ImageNet.
- **Dimension**: 512 is the pragmatic sweet spot at 60M. 768 costs 50% more memory for typically <5% recall gain. 1024 rarely justified.
- **Fine-tuning**: fine-tuning CLIP on catalog-specific (image, text) pairs (product image ↔ title/description) often adds 5–15% NDCG on your queries. Cost: GPU time + labeled pairs.

**Decision at 60M**: start with a domain-tuned CLIP at 512 dims. Benchmark recall and business metrics against alternatives on a fixed evaluation set before committing.

### Q84. Memory math for 60M vectors

**Raw vector storage** (float32):
- 60M × 512 dim × 4 bytes = **~120 GB** primary.
- × 2 (1 replica) = **~240 GB** across cluster.

**HNSW graph overhead**:
- Rule of thumb: 20–30% on top of raw vectors for the navigable graph structure (per-node neighbor lists).
- 60M × 16 neighbors × 8 bytes (approx) ≈ 7–8 GB for graph alone.

**Storage model in 8.4+**: vectors and HNSW graph live off-heap in memory-mapped files. They rely on **OS page cache** for performance — cold page fetches are disk I/O.

**Effective RAM budget** for good query latency:
- Enough page cache to keep the vector + graph data hot.
- At 240 GB across cluster with 1 replica, plan **~300 GB RAM** cluster-wide minimum (leaving headroom for Lucene, heap, OS).

**With `byte` quantization** (int8):
- 60M × 512 × 1 byte = **30 GB** primary, ~60 GB with replica.
- 4x memory reduction, enables fitting the whole index in RAM at ~100 GB cluster total.
- Recall loss typically 1–3% depending on embedding distribution.

**Heap sizing**: don't oversize JVM heap — ES recommends ≤31 GB per node. Vector data doesn't live on heap. You want large off-heap memory (and small heap) on vector nodes.

### Q85. Sharding 60M vectors

**Target shard size for vector indices**: 2–5 GB of vector data per shard. Smaller than text indices because kNN latency grows with shard size (HNSW search per shard, then coordinator merge).

**With float32 (120 GB primary)**:
- 120 / 3 GB shard = ~40 primary shards. Too many for a modest cluster; OK for a large one.

**With byte quantization (30 GB primary)**:
- 30 / 2 GB shard = ~15–20 primary shards. Much more manageable.

**Per-node budget**:
- Limit to 5–10 vector shards per node to keep per-shard page cache hot.
- 15–20 primary shards × 2 (replica) = 30–40 shard copies → 6–8 nodes.

**Node instance type**:
- Memory-optimized (r-family on AWS): high RAM-to-CPU ratio for page cache.
- NVMe local SSD helps for cold page loads; EBS gp3 is OK but slower recovery.
- **Separate tier for vector indices** is a pattern: dedicated nodes with `node.roles: [data_content]` and `_tier_preference` hint, keep text search on general-purpose nodes.

### Q86. HNSW parameters

**Key knobs:**

| Param | Default | Effect |
|---|---|---|
| `m` | 16 | Max neighbors per node; higher = better recall, more memory, slower build |
| `ef_construction` | 100 | Candidates considered during build; higher = better graph, slower index |
| `num_candidates` (query-time) | must specify | Search beam width; higher = higher recall, higher latency |
| `k` (query-time) | must specify | How many to return |

**Starting points for 60M:**
- `m: 16`, `ef_construction: 200`, query-time `num_candidates: 100`, `k: 50–100`.
- Bump `m` to 24 or 32 only if offline recall is below target and memory allows.

**Tuning procedure:**
1. Sample 1k–10k representative queries.
2. Compute **exact kNN** (brute force via `script_score`) top-K as ground truth.
3. For each candidate HNSW config, measure `recall@K` vs brute force + measure p95 query latency.
4. Pareto-optimal config = your operating point. Usually recall@10 ≥ 0.95 is the target.

**Fallback when HNSW misses**:
- Very restrictive filters → escalate `num_candidates` (e.g., 2000) as first try.
- If still bad, fall back to brute-force `script_score` kNN over the filtered set. Slow but correct.
- Signal: observe when `num_candidates` approaches `num_docs_matching_filter` — HNSW is no longer better than brute force.

### Q87. Initial embedding + indexing

**Compute:**
- 60M images × ~30 ms/image on A100 (ViT-B/32, fp16, batch 128) = ~500 GPU-hours.
- 10 GPUs × 50 hours = feasible on a week budget.
- T4 or L4 is cheaper per image but slower; cost-per-image usually comparable.

**Pipeline:**
1. Source images from CDN / S3.
2. **Preprocess service**: resize to model input (224×224 for CLIP ViT-B), normalize, batch.
3. **Embedding service**: GPU workers, batch 64–256, fp16 (2x speedup vs fp32, <0.5% quality loss).
4. Write embeddings to columnar storage (Parquet) keyed by `product_id` — source of truth, enables replay.
5. **Bulk index into ES**: stream from Parquet, bulk API (5–15 MB batches), 5k–10k docs/sec achievable.
6. ES side: `number_of_replicas: 0`, `refresh_interval: -1` during bulk; restore after.

**Checkpointing**: embed-to-Parquet is the expensive step. Parquet files keyed by `product_id` let you resume from last written file after a crash. Don't re-embed — re-index from storage.

**Bottleneck**: almost always GPU inference, not ES indexing. Plan GPU capacity accordingly.

### Q88. Quantization in 8.7

**Available in 8.7:**
- `element_type: float` (default): 4 bytes/dim.
- `element_type: byte`: 1 byte/dim. **Requires pre-quantized int8 values on input** — ES does not auto-quantize in 8.7.

**Not in 8.7 (shipped later):**
- `int8_hnsw` (auto int8, 8.12): ES quantizes for you at index time with a learned scale.
- `int4_hnsw` (8.14): 2-byte-per-dim using half-byte per dim.
- `bbq_hnsw` (Better Binary Quantization, 8.16): 32x compression with reranking.

**Pre-quantizing to int8 manually (for 8.7):**
1. During embedding, compute float32 vectors.
2. Normalize (L2) — critical for cosine similarity.
3. For each dimension, compute min/max across a sample; derive a scale and offset.
4. Quantize: `q = round((v - offset) / scale × 127)` in [-128, 127].
5. Store `scale`/`offset` with the model version (they're needed if you ever dequantize or blend).
6. Index as `element_type: byte`.

**Recall impact**: on well-normalized CLIP vectors, int8 quantization costs 1–3% recall@10. For 4x memory reduction at 60M, this is usually a no-brainer.

**Catch**: if you later upgrade to 8.12+ with native `int8_hnsw`, you'll want to re-index to let ES manage quantization natively — it's better calibrated.

### Q89. User-uploaded image → results

```
[Client] ──upload──▶ [API gateway]
                      │ size check, content moderation (nudity, violence)
                      ▼
                   [Blob store]  (optional, for analytics/debug)
                      │
                      ▼
                   [Preprocess]   resize 224×224, normalize
                      │
                      ▼
                   [Embedding svc, GPU]
                      │ 50–100 ms on A100/L4
                      ▼
                   [ES kNN query]
                      │ 30–80 ms
                      ▼
                   [Rerank + filter + hydrate _source]
                      │ 20–50 ms
                      ▼
                   [Response to client]
```

**ES query** (8.7):
```json
{
  "knn": {
    "field": "image_vector",
    "query_vector": [/* 512 floats or bytes */],
    "k": 50,
    "num_candidates": 200,
    "filter": {
      "bool": { "must": [{ "term": { "in_stock": true } }] }
    }
  },
  "_source": ["product_id", "title", "price", "thumbnail"]
}
```

**What fails most often in prod:**
- GPU queue saturation during spikes — implement backpressure, queue depth metric, auto-scale inference.
- Model version drift between catalog embeddings and query-side embedding service (subtle bug: results look "off"). Enforce model version match via header.
- Malformed uploads (HEIC, CMYK, animated GIF frames) — preprocessing must be defensive.
- Content moderation false negatives — dual pipeline (fast + deep) with deep flagging async.

### Q90. Hybrid BM25 + image vector in 8.7

**Why in-query combining usually fails**:
```json
{
  "query": { "match": { "title": "red dress" } },
  "knn": { "field": "image_vector", "query_vector": [...], "k": 50, "num_candidates": 200 }
}
```
ES sums the scores. BM25 scores range ~0–30, cosine similarity 0–1 — the BM25 completely dominates. Also, `knn` and `query` run independently and union results; you often want intersection semantics.

**Patterns that work in 8.7:**

1. **Linear fusion in application tier**
   - Run text query → get top N with BM25 scores.
   - Run kNN → get top N with vector scores.
   - Normalize each (min-max or z-score per response).
   - `final = α × bm25_norm + β × vec_norm`, tune α/β on offline NDCG.

2. **Two-stage retrieve-then-rerank**
   - Stage 1: BM25 retrieves top 500 candidates.
   - Stage 2: score those 500 by vector similarity (`script_score` with cosine) + rerank.
   - Good for text-heavy queries where BM25 recall is high but ranking needs visual signal.

3. **Vector-then-rerank**
   - Stage 1: kNN retrieves top 500.
   - Stage 2: rerank by BM25 + business features via LTR.
   - Good for visual-query-dominant cases.

4. **Technical-preview RRF in 8.7**: works but not stable / unsupported for GA workloads. Upgrade to 8.8+ if you need production RRF.

**Fusion weights**: don't pick by intuition. Build a hybrid golden set (query, graded docs), sweep α/β, pick the NDCG max. Retune on every model change.

### Q91. HNSW + restrictive filter

**Problem**: HNSW navigates a graph based on *vector distance only*. If a filter removes 80% of candidates, the graph traversal often exits local neighborhoods without finding filter-passing docs. Recall collapses.

**ES 8.2+ filtered kNN**: the filter is applied during traversal — nodes failing the filter are skipped but the walk continues, rather than pre-filtering to a set. Helps, doesn't fully solve.

**Behavior as filter selectivity drops:**
| Filter passes | HNSW performs |
|---|---|
| 100% | Fine |
| 50% | Fine with default `num_candidates` |
| 10% | Bump `num_candidates` to 1000+ |
| 1% | Fall back to brute force |
| 0.1% | Always brute force |

**Mitigations:**
- **Scale `num_candidates` dynamically** based on estimated filter selectivity (use `_count` or cardinality stats).
- **Brute force fallback**: `script_score` with `cosineSimilarity` over a filtered set. O(n) on the filter-passing docs — fine if the set is small.
- **Attribute-aware sharding**: shard by a common filter attribute (e.g., category). Shards where category matches have 100% pass; shards that don't match skip. Makes filter selectivity effectively 100% per queried shard.
- **Avoid** putting always-on filters as `filter` clauses inside kNN — if `in_stock=true` excludes 80%, consider moving to a separate index of in-stock products, or build separate shards.

### Q92. Re-embedding 60M products

**Blue-green index strategy:**

1. **New index** with new mapping (may have different `dims` for new model).
2. **Dual-write new docs**: from the cutover point, every product update writes to both old and new index. Prevents divergence on live traffic.
3. **Backfill**: embed old products with the new model in batches, write to new index. Parallel to dual-writes.
   - Read from Parquet source (images + metadata), not from ES.
   - Rate-limit to avoid starving live indexing.
4. **Validation**: sample queries, compare old vs new — expect *different*, verify *better* on golden set.
5. **Alias swap**: atomic via `POST _aliases` with add/remove. Read traffic instantly on new index.
6. **Decommission** old index after a holdout period (2–4 weeks) for rollback safety.

**Timeline for 60M**: 7–14 days at 10-GPU capacity for embedding; 1–2 days for ES bulk indexing.

**Calibration gotcha**: new model's cosine scores are not comparable to old model's. If you had `α × bm25 + β × vec` tuned for old vectors, retune for new. Same for any hardcoded similarity thresholds (duplicate detection, etc.).

**Products whose images changed mid-migration**: dual-write ensures the product is re-embedded through the live pipeline. The backfill pipeline should skip products with `updated_at > migration_start` to avoid clobbering fresh data with stale embeddings.

### Q93. Monitoring vector search quality

**Offline (scheduled):**
- **Recall@K benchmark**: 1k query sample, brute-force ground truth, compute HNSW recall@10/50/100 weekly or on each mapping change.
- **Golden query set**: curated queries with expected results, assert top-K consistency over time.

**Online (no ground truth):**
- **CTR on vector slice** (image upload searches specifically): drop indicates regression.
- **Conversion rate** on visual search: the business metric.
- **Reformulation rate**: after visual search, user retypes as text — signal of dissatisfaction.
- **Abandonment**: session ends after visual search with no click.
- **Click position distribution**: shift from top positions to deeper = relevance regression.

**Drift detection:**
- **Vector norm distribution**: if new catalog items have systematically different vector norms, model or preprocessing has drifted.
- **Query distribution**: compare user-upload distribution this week vs last. New clusters suggest a category of query you weren't designed for.
- **Recall on query slices**: recall may drop specifically on new categories while aggregate recall looks fine. Segment metrics by category.

### Q94. Multi-image products

Product has hero, model shot, flat lay, detail, lifestyle. Indexing choices:

| Approach | Pros | Cons |
|---|---|---|
| Hero only | Simple, 1 vector per product | Misses detail queries (zipper close-up, pattern) |
| Average embeddings | 1 vector, covers all views | Averaging loses specificity; hero + lifestyle average to something bland |
| Max-pool per dim | 1 vector, sharper than avg | Still lossy; unstable to outlier images |
| Each image as separate doc | Full recall, flexible | 5x doc count; query-time dedup needed |

**8.7 limitation**: native multi-vector per doc (nested `dense_vector`) shipped in later versions. In 8.7, you have one `dense_vector` field per doc.

**Pragmatic 8.7 pattern**: index each image as a separate doc in an `images_*` index with fields `{image_id, product_id, image_type, vector}`. Main `products_*` index is text-only.

Query:
1. kNN against `images_*` with `k: 200` (oversample for dedup).
2. Collapse by `product_id` (use `collapse` API or dedupe in app tier), keep best-scoring image per product.
3. Fetch product `_source` from `products_*` for the top 50 distinct products.

Advantage: image-type-aware retrieval (boost hero images for "which product is this?", boost detail images for "this pattern").

### Q95. Cold start latency

Target: new product creation → searchable in image search within **5 minutes** (not 1 second — too expensive at 60M).

**Pipeline:**
1. Catalog service emits `ProductCreated` event to Kafka.
2. Image preprocessor consumes, fetches images from CDN.
3. Embedding service (GPU queue): batches images (say, 64 per batch, flushed every 10s or on size).
4. Indexer consumes embeddings, writes to ES via bulk API.
5. ES `refresh_interval: 30s` (not 1s) on the vector index.

**Latency breakdown:**
- Event propagation: 1–5s.
- Image fetch: 1–10s (CDN warm).
- GPU batch wait + inference: 5–30s.
- ES indexing + refresh: 30–60s.
- Total: typically 1–2 min, p99 up to 5 min.

**Fast path** for high-priority products (time-sensitive promotions, influencer drops):
- Dedicated low-latency queue that bypasses batching.
- Real-time inference mode (batch size 1), higher per-item cost.
- Dedicated index refresh trigger (`refresh=true` on small bulk).
- Used sparingly; mass use defeats the point.

**Don't** run `refresh_interval: 1s` on a 60M vector index. Each refresh opens a new searcher — with huge HNSW graphs, this is painful.

### Q96. "More like this" widget

**Pattern options:**

1. **Live kNN on every page view**
   - Fetch product's stored embedding from ES (small field extraction).
   - kNN with `exclude: [current_product_id]`, filter `in_stock: true`.
   - Good recall, fresh; high QPS cost.

2. **Precomputed similar-items table**
   - Offline job: for every product, compute top-50 similar; store in `similarities_*` index or Redis.
   - Page view: lookup by `product_id`, hydrate from ES.
   - Fast, cheap at serve time; stale (refresh daily or on catalog change).

3. **Hybrid**
   - Precomputed for popular products (top 10% by traffic).
   - Live kNN for long-tail.

**Filters** at query time: in-stock, category, price range (±30% of current product).

**Blending signals:**
- Vector similarity (base).
- Popularity (light boost).
- Personalization (if user has history).
- Merchandising (boost same brand, boost margin — carefully).

**Cache**: CDN cache for the rendered widget keyed by `product_id + user_segment`. Invalidate on product update. 70–90% hit rate is achievable.

**Target**: <100 ms p95 for widget render, including ES fetch.

### Q97. Near-duplicate detection

Problem: marketplace sellers list the same product with slightly different titles; results page shows 20 versions of the same shirt.

**Offline clustering pipeline:**
1. Compute pairwise cosine similarity within same category (don't compare across; scales badly).
2. Cluster products with similarity > threshold (e.g., 0.95) — single-link or connected components.
3. Assign `duplicate_group_id` to each cluster member.
4. Write back to ES.

**Query-time collapse:**
```json
{
  "knn": { ... },
  "collapse": {
    "field": "duplicate_group_id",
    "inner_hits": { "name": "others", "size": 3 }
  }
}
```
One representative per group in main results; siblings available via `inner_hits` for "see all listings" CTA.

**Threshold tuning:**
- Too low (0.85): merges similar-but-distinct products (white T-shirt A and white T-shirt B). Angry merchants.
- Too high (0.99): misses clear duplicates (different photos of the same item).
- 0.93–0.97 is typical starting range; eval with a labeled duplicate set.

**False positive risk**: visual sim ≠ product identity. A pair of black jeans may hit 0.98 but be different fits. Augment with: title similarity (string), price proximity, size/color overlap. Multi-signal confirmation beats embedding-only clustering.

### Q98. Latency budget for image search

**Target: p95 < 500ms, p99 < 1s.**

**Budget breakdown (happy path):**
| Stage | Budget (p95) | Lever |
|---|---|---|
| Upload + network | 100–150 ms | CDN upload, HTTP/2, progressive send |
| Preprocessing | 20–40 ms | Server-side resize via libvips; CPU-bound |
| GPU embedding | 50–150 ms | Batching (trades latency for throughput), fp16, smaller model |
| ES kNN query | 30–80 ms | `num_candidates` tuning, quantization, page cache warm |
| Rerank + hydrate | 30–80 ms | Reduce top-K fetched, cached `_source` for popular products |
| Render + payload | 30–50 ms | Thumbnail in response, lazy-load details |
| **Total** | **~400 ms p95** | |

**Tail latency (p99):**
- GPU queue spike: implement SLO-aware batching — flush early when latency target in danger.
- ES hot shard: one slow shard dominates — adaptive replica selection mitigates.
- Restrictive filter: `num_candidates` explosion → latency spikes. Segment by query class.
- Cold page cache after refresh: pin vector data in memory (`index.store.preload: ["vec", "vex"]`).

**Query-side embedding cache**:
- Users sometimes upload the same image twice (retry, different search term but same photo).
- Hash uploaded image → cache embedding for 15 minutes.
- Hit rate 5–15%, but each hit saves 100 ms of GPU time.

---

## Quick-fire answers

- **Default refresh interval**: 1s.
- **Default shards in 8.x**: 1 primary, 1 replica.
- **Change `number_of_shards` on live index**: no — reindex to new index (or `_split` / `_shrink` with constraints).
- **Replacement for `_all`**: `copy_to` for explicit aggregation; `query_string`/`multi_match` with default fields list.
- **`_cat/pending_tasks`**: master's cluster-state-publish queue. Non-empty = master struggling.
- **`keyword` over `text`**: exact match, sort, aggregate, or no tokenization needed (IDs, SKUs, brand, category).
- **`index.codec: best_compression`**: LZ4 → DEFLATE. ~15–25% smaller on disk, ~20% slower retrieval.
- **Dangling index**: on-disk shard data a node is holding for an index that's no longer in cluster state. Either import or delete.
- **Disk full**: at `cluster.routing.allocation.disk.watermark.flood_stage` (default 95%), indices on that node go read-only. At `low` watermark (85%), no new shards allocated there. At `high` watermark (90%), ES moves shards off.
