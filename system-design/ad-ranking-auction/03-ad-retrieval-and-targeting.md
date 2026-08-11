# 03 — Ad Retrieval & Targeting

Ads retrieval is constrained by **two** things at once: the query (or context, for non-search surfaces) AND the advertiser's targeting rules (keywords, audiences, geo, device, schedule). Filtering is multi-dimensional, and most of the design effort is making the join cheap.

---

## 3.1 What ad retrieval has to do

Given (query | context, user, time), produce ~1000 candidate ads from a population of billions of (advertiser × ad-group × keyword × creative) combinations, in 15 ms P95.

"Candidates" means ads whose targeting rules match this request *and* whose advertisers are budget-eligible *and* are policy-eligible.

---

## 3.2 The targeting axes

Each ad campaign has a set of constraints. Retrieval must intersect:

- **Keyword targeting**: ads bid on specific keywords. Match types:
  - Exact: query must equal keyword.
  - Phrase: query contains keyword as substring with optional words around.
  - Broad: semantic match (now extended via embeddings).
  - Negative: query contains negative keyword → ad excluded.
- **Audience targeting**: user belongs to advertiser-defined audience (custom audience, similar audience, retargeting list).
- **Geo targeting**: country, region, city, radius.
- **Device targeting**: desktop, mobile, tablet, OS.
- **Schedule**: time-of-day, day-of-week.
- **Language**.
- **Demographics**: age, gender (where allowed; restricted in some categories like housing/credit).

Intersection of all of these reduces billions to thousands.

---

## 3.3 Inverted-index style retrieval

Primary structure: an inverted index from (keyword, audience-id, geo, etc.) → list of eligible ad-ids.

For search ads:
- Query → tokenize, normalize, expand.
- For each query term, look up postings list of ads bidding on that term.
- Intersect with broad-match expansion lists.
- Filter by geo, device, etc. via bitsets.
- Output: candidate ad-ids.

For feed ads:
- Context (page topic, user audience) → look up audience-targeted ads.
- Filter by user's audience memberships, geo, etc.

This is Elasticsearch-class retrieval but with **multi-axis filtering** as a hot path. Custom-engineered systems (Google, Meta) optimize this end-to-end.

Sharding: by ad-id hash typically (avoids hotspot on popular keywords). Per-shard retrieval ~5 ms; coordinator merges.

---

## 3.4 Broad-match / semantic retrieval

Beyond exact keyword:
- Advertiser bids on "running shoes."
- Query: "best sneakers for jogging."
- Lexical match misses; semantic match catches.

Approach:
- **Query embedding** (768-d, from a query encoder model).
- **Keyword embedding** (similarly).
- **ANN (HNSW)** on advertiser keyword embeddings.
- Threshold-controlled: only return matches above similarity threshold; otherwise broad match returns junk.

For audience-based (feed/display ads):
- **User embedding** (from a user encoder).
- **Audience embedding** (advertiser audience represented in same space).
- ANN match.

Embedding-based retrieval is what enables modern smart bidding to work on long-tail queries advertisers haven't explicitly bid on.

---

## 3.5 Eligibility filters

Before passing to ranker, drop ineligible candidates:

- **Budget exhausted**: advertiser has no remaining daily budget.
- **Pacing throttled**: pacing service indicates this advertiser shouldn't compete in this minute.
- **Policy disabled**: ad has policy violation, suspended.
- **Schedule mismatch**: time-of-day off-schedule.
- **Negative keyword hit**: query contains advertiser's negative keyword → drop.
- **Frequency cap**: user has seen this ad N times today; advertiser has cap; drop.
- **Brand safety mismatch**: ad's brand-safety category incompatible with SERP content.

These are bitset filters or KV lookups; cheap.

---

## 3.6 Negative keywords

Subtle. Each advertiser has a list of negative keywords (sometimes thousands). Retrieval must check that query doesn't contain any of these for each candidate ad.

Naive: O(candidates × negatives_per_advertiser) = expensive.

Optimization: invert. Precompute "for query Q, which advertisers' negatives match." Use as a filter set during retrieval intersection.

---

## 3.7 Frequency capping

Prevent ad fatigue:
- Advertiser sets cap (e.g., max 3 impressions per user per day).
- Platform tracks impressions per (user, ad-group).
- Filter at retrieval.

Storage: per-user impression counts. At billions of users × thousands of cap-tracked ads = trillions of cells, mostly empty. Sparse storage; per-user TTL'd hot keys in cache.

---

## 3.8 Scale considerations

- **5B keyword-targets** total. Each ad-id appears under multiple targets.
- Index size: ~2 TB for postings + audience indexes.
- Sharded across ~50 shards.
- Per-shard memory: ~40 GB; mostly in RAM for latency.
- Replicated 3× for HA.

For audience indexes (display/feed):
- ~1B audience definitions across all advertisers.
- User × audience membership matrix: very sparse, billions of users × millions of audiences.
- Materialized as per-user audience lists (small lists, fast lookup).

---

## 3.9 Recall vs efficiency

Retrieval recall@1000: % of "wins" (ads that would have won the auction if surfaced) that are present in the top 1000.

Hard to measure ideal; proxy via:
- Random sampling of queries with deeper retrieval (top 5000) and comparing.
- Periodic exhaustive search on small samples to estimate ceiling.

Target recall@1000 ≥ 99%. Below this, you're leaving revenue on the floor.

---

## 3.10 Smart-bidding interactions

Smart bidding (tCPA, tROAS) shifts work from advertiser to platform — advertiser specifies a target, platform computes an effective bid per query. Implications for retrieval:
- Advertiser's effective bid varies per query (high-conversion-prob query → high effective bid).
- Retrieval can't filter by "static bid threshold" — need to consider potential effective bid.
- Often: retrieve broad, let pCVR-aware bid resolution sort it out at scoring stage.

This is why pCVR prediction needs to happen *before* the auction step; you can't have the auction filter by static bid only.

---

## 3.11 Failure modes

- **Postings list explosion** for popular keywords. "Insurance" might have 100K eligible advertisers. Cap retrieval per-keyword to top-N by static quality.
- **Audience overlap.** A user belongs to thousands of advertiser-defined audiences. Limit per-user audience-list size.
- **Cold ads.** New campaign, no historical CTR. Use content-based pCTR (creative embedding × query embedding) for cold start.
- **Stale eligibility.** Advertiser pauses campaign at 12:01; retrieval index hasn't refreshed. Include eligibility check at scoring time as a safety net.

---

## 3.12 What to say to demonstrate Staff-level on retrieval

- "Multi-axis intersection: keyword, audience, geo, device, schedule, negatives, frequency cap. Inverted index per axis with cheap bitset intersection."
- "Broad-match via embeddings. Without it, advertisers can't reach long-tail relevant queries; with it, retrieval recall jumps significantly."
- "Smart bidding means we can't filter by static bid at retrieval. Effective bid is computed per-query at scoring. Retrieval is recall-oriented."
- "Negative keywords inverted — for query Q, look up which advertisers' negatives match. Otherwise it's quadratic."
- "Recall@1000 ≥ 99%. Leaving recall on the table is leaving revenue on the table."
