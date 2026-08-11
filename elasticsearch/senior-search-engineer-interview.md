# Senior Search Engineer Interview — Deep Technical Guide

**Context:** Hiring a senior search engineer (Java/Kotlin background) onto a Scala-based search platform team at commercetools. Stack: Elasticsearch 8.7, multi-tenant B2B commerce. The candidate will own index design, query pipelines, relevance, and on-call reliability.

**How to use this guide:** Don't just ask the headline question — use the follow-up probes. A senior candidate should be able to go 3–4 layers deep before hitting "I'd have to look that up." If they blow through a section, skip ahead. If they're struggling with fundamentals, don't waste time on advanced topics.

**Signals to watch for:**
- Do they reason about tradeoffs, or recite "best practices"?
- Do they think in terms of Lucene primitives (segments, doc values, postings) or only the ES API surface?
- Do they know what they don't know? Seniors should say "I haven't hit that, but I'd check X."
- Have they actually operated a cluster in production (paged at 3am, done a rolling restart, recovered from a red cluster)?

---

## 1. Elasticsearch & Lucene Internals

Goal: verify they understand what's happening under the hood, not just the REST API.

1. **Walk me through what happens when a document is indexed — from the HTTP call to when it becomes searchable.**
   - Probe: routing → primary → replica? Where does the translog fit?
   - Probe: what's the difference between `refresh`, `flush`, and `fsync`?
   - Probe: why is there a default 1s refresh delay? What does `refresh=wait_for` do differently from `refresh=true`?
   - Probe: if I set `index.translog.durability=async`, what's the failure mode?

2. **Explain the relationship between Elasticsearch shards, Lucene indexes, and segments.**
   - Probe: why are segments immutable? How do deletes and updates actually work?
   - Probe: walk me through segment merging. When does it hurt you?
   - Probe: what's `_forcemerge` good for, and when is it dangerous? What's the rule of thumb with read-only indexes?

3. **How does an inverted index work? What's stored for a `text` field vs a `keyword` field?**
   - Probe: postings list, term dictionary, FST — do any of these ring a bell?
   - Probe: what are doc values and when are they loaded? How do they differ from fielddata?
   - Probe: why is sorting/aggregating on a `text` field expensive or disallowed by default?

4. **What's the difference between `_source`, stored fields, and doc values? When would you disable `_source`?**
   - Probe: what do you lose if you disable `_source`? (reindex, update-by-query, highlight without `store=true`)
   - Probe: for a write-heavy index where you only ever read aggregates, what would you turn off?

5. **Explain query-then-fetch. Why two phases?**
   - Probe: what's a coordinator node's job during a search? What memory pressure does it create?
   - Probe: what's the impact of `size: 10000` on a 50-shard index? Walk me through the memory math.
   - Probe: difference between `from/size`, `search_after`, `scroll`, and PIT (point-in-time)? When is each appropriate?

6. **What's BM25 and what are `k1` and `b`? When would you tune them?**
   - Probe: what changed between TF-IDF (pre-5.x) and BM25? Why does it matter for short fields like product titles?
   - Probe: how does `norms` affect scoring? When do you disable them?

7. **How does the cluster elect a master? What happens in a network partition?**
   - Probe: they should mention the coordination layer rewrite in 7.x. If they say "split brain with `minimum_master_nodes`" — that's 6.x knowledge; follow up on whether they've run anything ≥7.
   - Probe: what's the role of voting-only master-eligible nodes?

---

## 2. Mapping & Index Design

8. **Walk me through how you'd design the mapping for a product catalog document.**
   - Probe: `text` vs `keyword` — when do you use both (multi-field)?
   - Probe: how would you model variants (size, color, SKU) — nested, object, or separate index? What are the tradeoffs?
   - Probe: what's the cost of `nested` at query time? What's the `inner_hits` penalty?
   - Probe: if a customer adds a new attribute daily, how do you prevent mapping explosion?

9. **Dynamic mapping vs strict mapping — what's your default in production and why?**
   - Probe: what breaks when dynamic mapping guesses wrong (e.g., a date string becoming `text`)?
   - Probe: index templates and component templates — how do you manage schema evolution across tenants?

10. **How do you handle a field that needs to be searched three different ways (exact, prefix, full-text with stemming)?**
    - Probe: multi-fields, different analyzers per subfield.
    - Probe: tradeoff — index size, memory, query complexity.

11. **What's a runtime field? When would you use it over a regular indexed field?**
    - Probe: schema-on-read cost vs flexibility. Good for debugging, bad for hot query paths.

12. **Say a tenant has 100k products, another has 100M. Same index, index-per-tenant, or shared index with routing? Walk me through the decision.**
    - Probe: shard sizing rule of thumb (20–50GB per shard), shard count per node, cluster state size.
    - Probe: "too many shards" problem — what fails first?
    - Probe: custom routing — pros (co-located tenant data, fewer shards hit) and cons (hot shards, routing key exposure).

---

## 3. Indexing Performance & Throughput

13. **You need to reindex 500M products in under 6 hours. Walk me through your approach.**
    - Probe: bulk size, parallel workers, refresh interval tuning (`-1` during bulk, then reset).
    - Probe: replica count during bulk (set to 0, then restore).
    - Probe: `number_of_shards` — can't change; what's the workaround? (reindex to new index, alias swap).
    - Probe: do they know about `_reindex` API limits and when to use an external pipeline (Spark, Flink, Kafka Connect)?

14. **How do you choose bulk request size?**
    - Probe: 5–15MB payloads as a starting point, but it depends on doc size and node heap.
    - Probe: what do you watch — rejection rate on the write thread pool, CPU, IO wait?

15. **A tenant's indexing latency spikes to 30s during peak traffic. What do you check first?**
    - Probe: thread pool queues (`write`, `bulk`), merge throttling, translog size, disk IO, GC.
    - Probe: `_cat/thread_pool`, `_nodes/hot_threads`, `_nodes/stats`.
    - Probe: back-pressure — how do they decide between scaling up vs shedding load?

---

## 4. Search Performance & Latency

16. **Search p99 jumps from 80ms to 800ms during peak. Walk me through your debugging.**
    - Probe: profiling (`"profile": true`), slowlog (`index.search.slowlog.threshold.query.warn`).
    - Probe: query cache, request cache, OS page cache — who's cold?
    - Probe: GC pauses, old generation pressure, allocation churn.
    - Probe: a single slow shard — adaptive replica selection, hot node.
    - Probe: noisy-neighbor — another tenant's heavy aggregation.

17. **What's the query cache vs request cache vs fielddata cache? When does each help and when does it hurt?**
    - Probe: request cache only serves `size=0` (aggregation) requests by default.
    - Probe: query cache caches segment-level filter results — only on segments ≥10k docs.
    - Probe: fielddata cache is the old on-heap sorted fielddata; largely replaced by doc values — when is it still used? (global ordinals, text field aggregations).

18. **What do `filter` vs `must` do differently? Why does putting something in a `filter` make queries faster?**
    - Probe: no scoring, cacheable, skips relevance math.
    - Probe: `constant_score` wrapping, `bool` composition.

19. **How does pagination break at depth? A customer asks for page 5000 of results — what do you do?**
    - Probe: `from+size` re-scores all of it per shard; memory explodes.
    - Probe: `search_after` with a sort key + PIT.
    - Probe: product answer — just cap pagination; nobody shops past page 10.

20. **How would you implement "did you mean" / spell correction in ES?**
    - Probe: `phrase suggester`, `term suggester`, or external (SymSpell, edit distance service).
    - Probe: when is the built-in suggester not enough? (multi-word, context-aware, tenant-specific vocab).

21. **How would you implement autocomplete for 10M product titles with <50ms latency?**
    - Probe: `completion` suggester (FST-based, in-memory) vs `search_as_you_type` vs edge n-grams.
    - Probe: completion suggester limits — no filtering by availability/price without context fields; no fuzzy beyond 2.
    - Probe: memory footprint, refresh cost.

22. **Aggregations on high-cardinality fields (e.g., brand, category) — what goes wrong?**
    - Probe: global ordinals rebuild on refresh — expensive.
    - Probe: `eager_global_ordinals: true` at mapping time.
    - Probe: `execution_hint: map` vs `global_ordinals` — when each wins.
    - Probe: `composite` aggregation for pagination of buckets.

---

## 5. Ecommerce-Specific Challenges

### Price and inventory updates

23. **Prices update every 5 minutes for millions of SKUs across 50 pricing tiers (customer group × currency × country). How do you handle this without tanking your cluster?**
    - Probe: partial updates (`_update`) rewrite the whole doc anyway — it's not really partial at Lucene level.
    - Probe: options: (a) separate price index joined at query time, (b) update-by-query with painless, (c) denormalized price fields per tier, (d) external price service called at rerank time.
    - Probe: what's the tradeoff between write amplification and query-time joins?
    - Probe: do they know about `rank_feature` / `rank_features` fields for numeric signals?

24. **Inventory: a product goes out of stock in warehouse A but not B. A shopper in region B still needs to see it. How do you model this?**
    - Probe: per-warehouse availability arrays, filters at query time.
    - Probe: sync latency between OMS and ES — what's acceptable?
    - Probe: do you push to ES or does ES pull? (usually push via CDC/Kafka).

### Synonyms

25. **How do you handle synonyms in ES 8.7? Index-time vs search-time — tradeoffs?**
    - Probe: index-time: fast queries, but adding a synonym means reindexing.
    - Probe: search-time: flexible, but slower queries and can mess up phrase matching.
    - Probe: 8.x `synonyms API` / synonyms set — do they know about it? It's a major 8.x improvement over file-based reloads.
    - Probe: synonym graph vs synonym filter — why graph is required for multi-word ("ny" → "new york").
    - Probe: how do you test a synonym change without breaking existing queries? (shadow index, diff queries).

26. **A merchandiser adds "couch → sofa" as a synonym. Now "leather couch" returns different results than "leather sofa." Why?**
    - Probe: synonym expansion interacting with `match_phrase`, position increments, `minimum_should_match`.
    - Probe: explain output — `_explain` API.

### Multi-language

27. **We serve 15 languages. How do you structure analyzers, mappings, and queries?**
    - Probe: one field per language vs one field with language-specific sub-analyzers vs one index per language.
    - Probe: ICU analyzer, language-specific stemmers (French → light_french, German → decompounding).
    - Probe: how do you detect language at index time? At query time?
    - Probe: CJK tokenization — whitespace doesn't work; kuromoji (Japanese), smartcn (Chinese), nori (Korean).
    - Probe: fallback when a product has English title but user queries in German.

28. **German compound words — "Waschmaschine" should match "Wasch" or "Maschine." How?**
    - Probe: decompounder_token_filter, dictionary_decompounder, hyphenation patterns.
    - Probe: where to source dictionaries? (OpenThesaurus, etc.)

### Relevance & ranking

29. **A product manager says "boost new arrivals and in-stock items, and sort by relevance." How do you structure the query?**
    - Probe: `function_score` vs `script_score` vs `rank_feature` query.
    - Probe: why `rank_feature` is preferred in 7.x+ (index-time optimization, top-k short-circuit).
    - Probe: how do you avoid tuning-by-vibes? (offline eval, NDCG, held-out queries).

30. **Have you done Learning to Rank? How would you integrate it with ES 8.7?**
    - Probe: LTR plugin (Elastic shipped built-in LTR in 8.12+, so 8.7 means plugin or rerank externally).
    - Probe: feature logging, training pipeline, model deployment.
    - Probe: reranking N top hits at query time vs indexing model scores.

31. **How would you add semantic / vector search to an existing BM25 product search?**
    - Probe: `dense_vector` field, `knn` query (8.0+ GA), HNSW parameters (`m`, `ef_construction`).
    - Probe: hybrid search — RRF (Reciprocal Rank Fusion, GA in 8.8 — in 8.7 it's technical preview; worth checking their awareness).
    - Probe: embedding service — where does it live? Latency budget for embedding at query time?
    - Probe: dimension tradeoffs, memory cost (vectors are huge — ~dim * 4 bytes per doc in heap, more with quantization).

---

## 6. Shards, Replicas & Cluster Topology

32. **How do you pick `number_of_shards` for a new index?**
    - Probe: target shard size 20–50GB for search, smaller for high-update; total shards per node <600 rough cap (JVM heap).
    - Probe: projected growth over the index lifetime (you can't change it without reindex).
    - Probe: shard count vs node count — parallelism and overhead tradeoff.

33. **How do replicas help? What do they cost?**
    - Probe: read throughput, HA. Cost: 2x storage, 2x indexing work.
    - Probe: search preference, adaptive replica selection.
    - Probe: `wait_for_active_shards` — when does it matter?

34. **Hot-warm-cold architecture — when is it worth it?**
    - Probe: time-series data (logs, events) — yes. Product catalog — usually no, it's all hot.
    - Probe: ILM policies, `index.routing.allocation.include._tier_preference`.
    - Probe: searchable snapshots, frozen tier.

35. **You need multi-region for disaster recovery. CCR or active-active?**
    - Probe: CCR (Cross-Cluster Replication) is async, leader-follower — RPO, not RTO.
    - Probe: active-active with dual indexing pipelines vs CCR — tradeoffs on consistency and failover time.
    - Probe: CCS (Cross-Cluster Search) vs CCR — they solve different problems.

---

## 7. Elasticsearch 8.x Specifics

36. **What changed meaningfully between 7.x and 8.x that affects how you build on the platform?**
    - Probe: security on by default (TLS, auth required), removal of types, `knn` GA, new cluster coordination was already 7.x.
    - Probe: transport protocol changes, breaking changes in REST API.

37. **Why 8.7 specifically? What would push you to upgrade, and what's the upgrade story?**
    - Probe: do they know the upgrade path rules (major-to-major requires going through last minor)?
    - Probe: rolling upgrade vs full-cluster restart — when is each required?
    - Probe: 8.8+ brought ELSER GA, RRF GA, better vector quantization — do they track release notes?

38. **How does the 8.x synonyms API differ from file-based synonym lists?**
    - Probe: managed via API, hot-reload, per-cluster state; no more file distribution to every node.

---

## 8. Monitoring & Observability

39. **What are the top 10 metrics you watch on an ES cluster?**
    - Expected: cluster status, JVM heap (used + old gen after GC), GC time, CPU, disk usage & IO, search latency (p50/p95/p99), search rate, indexing rate & latency, rejection count on thread pools, refresh/flush/merge times, pending tasks, circuit breaker trips.
    - Probe: what's a healthy old-gen-after-GC level? (<75%; sustained >85% = memory pressure).

40. **Slow log — how do you use it without drowning?**
    - Probe: per-index threshold, warn/info/debug levels; ship to a separate index or external log store.
    - Probe: correlate slow log with request IDs from the application tier.

41. **Circuit breakers — what are they and when do they fire?**
    - Probe: parent, fielddata, request, in-flight requests, accounting.
    - Probe: what do you do when they trip? (query rejection is correct behavior — find the caller, don't just raise the limit).

42. **How do you monitor search quality in production (not just latency)?**
    - Probe: zero-results-rate, click-through-rate by position, add-to-cart rate, session-level metrics.
    - Probe: sampling queries + response for offline analysis (PII concerns).

43. **You get a page: cluster is yellow. Walk me through what you check and in what order.**
    - Probe: `_cluster/health`, `_cat/shards?h=index,shard,state,unassigned.reason`.
    - Probe: common unassigned reasons — `NODE_LEFT`, `ALLOCATION_FAILED`, disk watermark, mapping conflict.
    - Probe: when do you use `_cluster/allocation/explain`?

---

## 9. Failure Modes & Incident Stories

44. **Tell me about the worst ES production incident you've debugged.**
    - Signal: specifics (query, metric, symptom, root cause, fix, preventive change).
    - Red flag: "we restarted the cluster and it went away."

45. **A tenant sends a query that ORs 10,000 terms in a `terms` query. Cluster CPU spikes. What do you do short-term and long-term?**
    - Short: kill the task (`_tasks` API), rate-limit the tenant.
    - Long: `indices.query.bool.max_clause_count`, `terms` lookup from another index, query validation at the API gateway.

46. **Heap fills up and nodes GC-thrash. What are the usual suspects in an ecommerce workload?**
    - Probe: unbounded aggregations (cardinality agg precision, terms with giant `size`), deep pagination, heavy scripts, fielddata on text fields, too many shards inflating cluster state.

47. **How do you handle a mapping conflict when rolling out a schema change?**
    - Probe: can't change a field's type once set.
    - Probe: reindex to new index + alias swap; dual-write period; component templates.

---

## 10. Search Experimentation & A/B Testing

48. **A PM wants to test a new relevance algorithm. How do you structure the experiment?**
    - Probe: traffic split at what layer? (user-level, session-level, query-level — tradeoffs).
    - Probe: why query-level is usually wrong (violates independence assumption for session metrics).
    - Probe: dual-index vs same-index-different-query approach.

49. **What metrics do you use to judge a ranking change?**
    - Online: CTR@K (watch for position bias), add-to-cart rate, revenue per session, zero-result rate, search abandonment.
    - Offline: NDCG, MRR, MAP against a judgment set. Pros/cons vs online.
    - Guardrails: p99 latency, error rate, cost per query.

50. **How long do you run a test? How do you decide it's shipped vs killed?**
    - Probe: power analysis, minimum detectable effect, sequential testing pitfalls (peeking inflates false positives).
    - Probe: weekly seasonality — always run ≥1 full week, typically 2.
    - Probe: guardrails stop: if p99 latency regresses >X%, halt regardless of CTR.

51. **Interleaving vs classic A/B — when would you use team-draft or balanced interleaving?**
    - Probe: interleaving is 10–100x more sample-efficient but measures preference, not absolute business impact.
    - Probe: good for ranking iteration; then confirm winner with a full A/B on revenue metrics.

52. **Position bias — what is it and how do you correct for it when learning from clicks?**
    - Probe: users click top results because they're top, not because they're best.
    - Probe: counterfactual evaluation, inverse propensity scoring, RandPair / eye-tracking studies for propensities.

53. **How do you maintain a relevance judgment set for offline evaluation?**
    - Probe: sources — editorial, crowd (MTurk-style), click models (pseudo-judgments).
    - Probe: judgments rot as catalog changes — refresh cadence.
    - Probe: query sampling strategy (head vs torso vs tail; head alone gives you tunnel vision).

54. **A change ships, CTR goes up 2%, revenue is flat. Ship or roll back?**
    - No right answer — watching how they reason about it.
    - Probe: was CTR increase at the top or deep? Are clicks to lower-margin products? Is there a latency tradeoff?

---

## 11. System Design Scenarios

55. **Design product search for a B2B commerce platform: 10k tenants, 10M avg catalog size, 500 QPS peak per tenant, <150ms p99, multi-language, per-tenant relevance tuning.**
    - Let them drive; probe on index topology, update pipeline, query API, tenant isolation, rollout of relevance changes, cost model.

56. **Design the indexing pipeline: the catalog system emits product-updated events. Walk me from event to searchable doc.**
    - Probe: Kafka/SQS, dedup, ordering guarantees, idempotency, partial failure, backfill, schema evolution.
    - Probe: what's your RPO/RTO? How do you bootstrap a new ES cluster from scratch?

57. **Marketing wants a "trending now" section, based on last-hour clicks. Where does this live — ES, Redis, something else?**
    - Probe: ES aggregations over a click index — feasible but you're building an analytics store.
    - Probe: separate realtime pipeline, write back into ES as a `rank_feature` or filter.

58. **Walk me through how you'd add personalized ranking without blowing the latency budget.**
    - Probe: user embedding precomputed offline + vector query at serve time.
    - Probe: rerank top-K only (K=50 or 100), not full ranking.
    - Probe: cold-start, fallback path.

---

## 12. Engineering Practice & Stack Fit

59. **You have Java/Kotlin background; we're a Scala shop. What's your take on picking up Scala, and what are you wary of?**
    - Signal: honest about learning curve, willingness; ideally some exposure (Akka, Spark, SBT).

60. **How do you keep ES query logic testable? What's your testing strategy for search relevance?**
    - Probe: testcontainers-elasticsearch, snapshot tests of query DSL, golden-set relevance tests in CI.
    - Probe: do they know the difference between a unit test for query construction and an integration test for relevance?

61. **How do you review a teammate's query change?**
    - Probe: do they run `_explain`, `_profile`, check shard-level behavior, think about tenants at the tails?

62. **Tell me about a time you pushed back on a product ask because it wasn't technically sound.**
    - Signal: judgment, collaboration, not "I refused."

63. **On-call: describe your runbook for "search is slow." What's step 1?**
    - Probe: dashboards they'd open, the first query they'd run, the first hypothesis they'd rule out.

---

## 13. Quick-fire Screening (use to warm up or filter)

- What's the default refresh interval? *(1s)*
- What's the default shard count in 8.x? *(1 primary, 1 replica)*
- Can you change `number_of_shards` on a live index? *(no — reindex)*
- What replaces `_all` in 8.x? *(`copy_to`, or `query_string` default fields)*
- What's `_cat/pending_tasks` for? *(master-queue backlog)*
- When would you pick `keyword` over `text`? *(exact match, sort, aggregate, no tokenization)*
- What does `index.codec: best_compression` do? *(LZ4 → DEFLATE, smaller on disk, slower retrieval)*
- What's a `dangling index`? *(orphan data folder not in cluster state)*
- What happens if you run out of disk space? *(cluster goes read-only per flood-stage watermark, default 95%)*

---

## 14. Query Understanding & Intent

Goal: probe how they model what the user actually *means*, not just match tokens.

64. **How do you decide whether a query is broad ("shoes") or specific ("nike air max 90 size 10 red mens")? What signals would you use in a production classifier?**
    - Probe: query length, entity density, historical click entropy, category diversity in top-K, match count in the index.
    - Probe: precompute for head queries, online classifier for tail — where's the cutoff?
    - Probe: what happens when a tail query goes viral (TV ad) and flips to head overnight?

65. **A user searches "shoes" and the top BM25 hit is a pair of laces. Why, and how do you fix it?**
    - Probe: short-query + high-IDF + short-doc length bias; BM25 math breaks down at 1-token queries.
    - Probe: structural fix — category-aware scoring, type/entity boosts, category-required match on head queries.
    - Probe: display fix — shelves/carousels instead of a flat list.

66. **For a broad query like "gifts", what does a good results page look like? What's wrong with top-20 ranked by BM25?**
    - Probe: diversity (MMR or slate optimization), category splits, editorial shelves, redirect to a landing page.
    - Probe: personalization blend — how much weight, and for whom (cold-start user vs returning)?
    - Probe: how do you measure success differently from a specific-query results page?

67. **A query returns zero results. Walk me through your escalation ladder.**
    - Probe: relax filters first, then spell correction, then synonym expansion, then lower `minimum_should_match`, then vector fallback, then show related categories.
    - Probe: when do you *stop* relaxing? (don't substitute irrelevant results to hit "non-zero").
    - Probe: observability — which relaxation fired? Tracked per query?

68. **How do you detect a navigational query ("Nike") and what do you do with it?**
    - Probe: brand gazetteer, historical CTR concentration on a single destination, query-embedding similarity to brand doc.
    - Probe: redirect to brand page vs blended shelf vs normal results — when each?
    - Probe: B2B twist — a procurement user searching a supplier name has different intent than a consumer searching a brand.

69. **User session: "shoes" → "running shoes" → "nike running shoes". What do you learn and how do you use it?**
    - Probe: reformulation is a dissatisfaction signal with the previous ranking.
    - Probe: session-level personalization; dedupe across consecutive pages; surface refinement chips that would have prevented the reformulation.
    - Probe: training signal — the later query is a cleaner label source than the earlier one.

70. **Known-item search ("iPhone 15 Pro 256GB space black") vs exploratory ("gift ideas for my dad") — same ranking stack?**
    - Probe: known-item rewards exact/near-exact match; diversification hurts.
    - Probe: exploratory rewards diversity, personalization, discovery surfaces.
    - Probe: how do you detect intent class, and how do you hand off to different rankers?

71. **User types "cheap running shoes under 50". How do you extract structured intent from a free-text query?**
    - Probe: regex for price patterns, gazetteer for brands/colors/sizes, ML sequence labeling (BERT-NER) for harder cases.
    - Probe: query rewrite → `{text: "running shoes", filters: [price ≤ 50], soft_boost: "low_price"}`.
    - Probe: failure modes — "$50 gift card" shouldn't trigger a price filter.

72. **User applies 5 facet filters and sees 3 results. What do you do?**
    - Probe: "broaden your search" CTA, suggest which filter is most restrictive, show near-matches outside the narrowest filter.
    - Probe: how do you detect "over-filtered" vs "genuinely few products"?

---

## 15. Merchandising & Business Rules

Goal: probe how they balance editorial control with algorithmic ranking, and how they keep rules from eating relevance.

73. **A merchandiser says: "For the query 'winter sale', product X must be result #1, Y must be #2, and brand Z must not appear." How do you implement this in ES 8.7?**
    - Probe: `pinned` query for must-be-top, `bool must_not` for brand exclusion, combined with organic scoring.
    - Probe: do they know Query Rules API landed in 8.10 (not 8.7)? How would they bridge the gap?
    - Probe: how do they match "winter sale" as a trigger — exact, fuzzy, substring, semantic?

74. **Five merchandisers each want their own boost. How do you prevent stacked rules from destroying relevance?**
    - Probe: cap total boost magnitude per doc; weighted sum with normalization; `rank_feature` with sigmoid to bound unbounded signals.
    - Probe: guardrail — NDCG on held-out set must not regress >X%; auto-disable rule if it does.
    - Probe: execution order policy (filter → pin → bury → boost → organic) and why order matters.

75. **Time-bounded rule: Black Friday boost starting Friday 00:00 ET. What do you need to get right?**
    - Probe: rule metadata with start/end, query-time exclusion of expired/future rules.
    - Probe: timezone handling, clock skew between app and ES, pre-warming rules a few minutes early.
    - Probe: kill switch — how do you disable all rules at 3am without a deploy?

76. **PM wants to boost high-margin products by 30%. Risks and how would you do it safely?**
    - Probe: user trust erosion; regulatory transparency obligations (EU P2B regulation, DSA ranking-transparency rules).
    - Probe: boost only within a relevance tier, never let margin override obvious intent.
    - Probe: A/B against revenue *and* trust metrics (return rate, complaint rate, repeat-visit rate), not just CTR.

77. **Out-of-stock: filter, demote, or show?**
    - Probe: category dependency — fashion (demote), replenishables (show with "restock soon"), custom/configurable (show always).
    - Probe: back-in-stock notifications, pre-order / backorder UX implications.
    - Probe: faceted nav default — how do you signal "we're hiding X items" without surprising the user?

78. **How do you let merchandisers author rules self-serve without letting them break search?**
    - Probe: UI with live preview / diff, zero-result guard, required expiry date, approval workflow, full audit log.
    - Probe: shadow mode / 5% canary before full enable.
    - Probe: regression test — replay golden queries against the proposed rule set before publish.

79. **A/B testing a single merchandising rule — why is this harder than testing a ranking algorithm?**
    - Probe: rule applies to a narrow query slice; global metrics dilute the signal. Measure on the affected slice.
    - Probe: holdout cohort (never-rules) for long-term attribution — are rules net-positive over months?
    - Probe: duration tradeoff — rule slices are small, so you need longer runs for significance.

80. **B2B: customer A sees 40% of the catalog, customer B sees 80%, with overlap. How do you scope the catalog at search time?**
    - Probe: per-product `visibility_group` + per-user `allowed_groups` filter — compact, limited expressiveness.
    - Probe: `terms` lookup filter against a customer doc holding explicit allowlist — flexible, expensive at very large customer counts.
    - Probe: external ACL service returning a bitmap / cached filter — tradeoffs in latency, cache hit rate, consistency.
    - Probe: what happens when entitlements change mid-session?

81. **Merchandiser pins product X at #1 for query Q. Personalization strongly prefers product Y. Who wins?**
    - Probe: explicit rule priority (merchandiser > personalization > organic) — why this default?
    - Probe: edge case — pinned product is out-of-stock; fallback policy.
    - Probe: observability — per query, log every rule/signal that fired so you can debug weird rankings in prod.

82. **A merchandiser writes a rule that reduces zero-result rate but also tanks conversion on that slice. How should the system catch this?**
    - Probe: automated post-deploy metric watch per rule; alert on conversion delta on the affected slice.
    - Probe: "rule health" dashboard — each active rule has per-metric sparklines.
    - Probe: automatic demotion or disable on sustained regression.

---

## 16. Image Vector Search at 60M Scale

Context: catalog of ~60M products, each with one or more images. Image vector search is in production on ES 8.7. Questions target someone who has actually operated this, not someone who read a blog post.

83. **How did you pick the embedding model for 60M products? What tradeoffs drove the decision?**
    - Probe: general (CLIP, OpenCLIP, SigLIP) vs domain-specific (FashionCLIP, Marqo-FashionCLIP) vs self-supervised (DINOv2).
    - Probe: dimensions (512 vs 768 vs 1024) — how did you budget memory vs quality?
    - Probe: cross-modal (text→image) or pure visual? Single model or separate?

84. **Walk me through the memory math for 60M vectors in ES 8.7. What's the hardware footprint?**
    - Probe: raw vectors, HNSW graph overhead, page cache, replica multiplier.
    - Probe: on-heap vs off-heap storage in 8.4+.
    - Probe: impact of quantization on memory budget.

85. **How do you shard a 60M vector index? What's your per-shard and per-node budget?**
    - Probe: shard size targets for vector indices vs text indices.
    - Probe: too few shards = slow query; too many = overhead. Where's the sweet spot?
    - Probe: instance type — do you run vectors on the same nodes as text search, or separate?

86. **What HNSW parameters did you pick and why? How did you tune them?**
    - Probe: `m`, `ef_construction`, `num_candidates` — ranges and tradeoffs.
    - Probe: how did you measure recall to validate tuning?
    - Probe: what's your fallback when HNSW misses? (brute force, higher num_candidates).

87. **Walk me through the initial embedding and indexing of 60M products. What was the timeline and bottleneck?**
    - Probe: GPU infra sizing (A100 vs T4 vs cloud GPU services).
    - Probe: batch size for inference, mixed precision, pipeline parallelism.
    - Probe: checkpointing, resumability — what happens if you crash at 40M?

88. **Quantization options in ES 8.7 — what's available and what would you use?**
    - Probe: `element_type: byte` (manual int8) is available in 8.7. `int8_hnsw` is 8.12. `int4_hnsw` is 8.14. BBQ is 8.16.
    - Probe: how would you pre-quantize vectors before indexing?
    - Probe: recall impact vs 4x memory savings — is it worth it at 60M?

89. **A user uploads an image. Walk me from the upload to results on screen.**
    - Probe: full pipeline — upload, moderation, preprocess, embed, query ES, rerank, render.
    - Probe: latency budget at each step.
    - Probe: what fails most often in production?

90. **Hybrid search in 8.7: BM25 + image vector. RRF is only technical preview in 8.7. How do you combine scores?**
    - Probe: linear fusion with normalization, two-stage retrieval-then-rerank, score calibration.
    - Probe: why combining ES-side via `knn` + `query` in one request usually gives bad results.
    - Probe: how do you pick fusion weights? (offline NDCG on hybrid golden set).

91. **HNSW + restrictive filter problem. What goes wrong and how do you mitigate?**
    - Probe: `in_stock=true` filters out 80% → HNSW walks into dead ends, recall collapses.
    - Probe: filtered kNN in 8.2+ — what it does and doesn't solve.
    - Probe: when to fall back to brute force (`script_score`).

92. **You swap the embedding model for a better one. How do you re-embed 60M products without downtime?**
    - Probe: blue-green index with dual-write, or alias swap after backfill.
    - Probe: timeline, infra cost, calibration (old model's cosine ≠ new model's cosine).
    - Probe: what about products whose images changed during the re-embed?

93. **How do you monitor vector search quality in production? Recall is measurable offline — what about online?**
    - Probe: held-out query set with brute-force ground truth, periodic recall benchmark.
    - Probe: online proxies — CTR on vector slice, reformulation rate, conversion on visual search.
    - Probe: drift detection — new image styles / categories skew the distribution.

94. **A product has 5 images (hero, model shot, flat lay, detail, lifestyle). What do you index?**
    - Probe: one embedding per product (hero? averaged? max-pool?) vs multiple.
    - Probe: 8.7 doesn't natively support multi-vector per doc (nested dense vectors came later). Workaround?
    - Probe: query-time dedup by `product_id`.

95. **Cold start: new product added 10 minutes ago. What's your end-to-end latency from creation to searchable by image?**
    - Probe: event bus → embedding service → ES indexing.
    - Probe: GPU queue batching vs real-time inference.
    - Probe: refresh interval tradeoff — can't run 1s refresh on 60M vectors.

96. **"More like this" product page widget — design the full pipeline at 60M scale.**
    - Probe: precomputed similar-item table vs live kNN.
    - Probe: filter by in-stock, category, price range; blend with popularity.
    - Probe: cache strategy; cache hit rate target.

97. **Near-duplicates: same product appears as multiple SKUs (marketplace sellers). How do you detect and handle?**
    - Probe: cosine similarity threshold, offline clustering, `group_id` per cluster.
    - Probe: collapse at index time or at query time? Tradeoffs.
    - Probe: threshold tuning; false-positive risk on visually similar but distinct products.

98. **Latency budget for image search: p95 under 500ms. Break down the budget and the levers.**
    - Probe: upload, embedding (GPU inference), kNN query, fetch, render.
    - Probe: tail latency at p99 — where does it spike and why?
    - Probe: caching for query-side embeddings (repeat user-uploaded images).

---

## Red Flags

- Talks only about the REST API, never about Lucene primitives.
- "We just add more nodes when it's slow."
- Doesn't know which ES version features they've used.
- Can't name a single metric they alert on.
- Recommends `from+size` deep pagination.
- Pushes back on aggregation limits by raising them, not by fixing the query.
- Treats A/B testing as "ship to 50% and eyeball the dashboard."
- Says "we don't need a judgment set, we trust the merchandisers."

## Green Flags

- References specific tickets/incidents with root cause and fix.
- Asks clarifying questions before answering design problems ("is this multi-tenant? what's the write pattern?").
- Distinguishes what they've shipped from what they've read about.
- Talks about latency budgets, error budgets, cost per query.
- Has opinions on relevance evaluation and owns the tension between PM asks and metric discipline.
- Curious about Scala, asks what the team's migration story is.
