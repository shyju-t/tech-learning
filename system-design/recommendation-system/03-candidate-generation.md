# 03 — Candidate Generation

In search, retrieval is constrained by the query. In recs, retrieval *is* the hard problem — the query-less setting means candidate generation determines the ceiling of every downstream model. Spend proportional interview time here.

---

## 3.1 What candidate generation has to do

Given (profile, session context), produce **~5000 candidates** from a 50K-item catalog, diverse enough that the ranker has material to work with, under a **~80 ms** budget across all sources in parallel.

"Diverse enough" is the non-obvious requirement. A single source that returns the top-5000 "similar to what you've watched" will saturate the ranker with near-duplicates and starve the page composer. You want **complementary** sources — sources that return items the others miss.

---

## 3.2 The ten sources (in practice)

### 1. Two-tower ANN

The workhorse. User tower embeds (profile_id, recent history, long-term preferences). Item tower embeds (item_id, metadata, content features). Train with clicked/watched pairs + in-batch negatives + hard negatives (skipped items shown to the same profile).

- 256-d embeddings, fp16.
- Inference: compute user embedding server-side per request (5–10 ms), HNSW lookup against all items.
- Catalog is small (50K) → HNSW is trivial. Even brute-force cosine against 50K × 256 is ~12 ms on CPU. Don't over-engineer.
- **Critical move: "staleness-aware" caching.** User embedding recomputed only on session-context change; item embeddings refreshed on catalog update or nightly.

**Strength:** content-aware, scales, handles cold items if content features are rich.
**Weakness:** collapses to user's past — doesn't discover content dissimilar to history.

### 2. Collaborative Filtering (matrix factorization, ALS)

Classic user × item matrix, factorized to low rank (e.g., 128). Trained nightly. Users and items end up in a shared space.

- Despite being "the 2010 algorithm," ALS remains competitive as a CG source because it captures co-watch patterns the two-tower misses.
- Cold items have no factor until engagement accrues → use content-based fallback for the first 14 days.

**Strength:** captures population-level co-watch behavior two-tower misses (two users with similar taste who haven't seen each other's exact catalog intersections).
**Weakness:** cold-item problem; no content awareness.

### 3. Session-sequence models (SASRec, BERT4Rec, or Transformer-for-seq)

Takes the profile's last N interactions (say N=50) as a sequence; predicts next-item distribution. Self-attention across the sequence; next-item prediction head.

- Fast inference: one forward pass per request, softmax over item vocab (50K). ~5 ms.
- Captures **short-term intent shift** — you just watched horror, sequence model knows the next should be adjacent to horror's nearest neighbors.

**Strength:** session-aware; handles intent changes the two-tower (which uses a longer user embedding) doesn't.
**Weakness:** recency-biased; needs a history; cold-user problem.

### 4. "Because You Watched" generator

Given a specific anchor title the user completed recently, return 50 items most-similar to that title. Multiple anchors → multiple shelves.

- Item-item similarity matrix precomputed (cosine over item embeddings), or computed online via ANN from the anchor's embedding.
- The **reason code** is the anchor title — critical for shelf explainability.
- Each completed title triggers a potential BYW shelf; composer picks which to show.

**Strength:** explainable; tight conditional similarity; users understand why they see it.
**Weakness:** noisy when user has multiple tastes — BYW on Ted Lasso shouldn't dominate if user also watches horror.

### 5. Trending / editorial

Top-N by play count / completion rate globally or per country over the last 24 h or 7 d. Curated overrides for marketing pushes.

- Cheap: precomputed aggregates.
- Important as a **discovery** source and a baseline for cold users.
- Time-decayed: a title that trended 14 days ago is no longer trending.

**Strength:** population signal; catches cultural moments.
**Weakness:** not personalized.

### 6. New arrivals

Items released in the last N days (N = 14 for big titles, 30 for long tail). Filtered by licensing + maturity.

- Critical for **supply health** (see file 9 on creator/content fairness). Without this source, new titles get no exposure and content acquisition team complains to the CEO.
- Can be personalized by filtering to genres the profile engages with.

### 7. Continue Watching

Hard rule, not a model. Surfaces titles the profile is in-progress on.

- Special handling: same title, next episode (series) or resume point (movie).
- Highest precedence — Continue Watching shelf is always top or second.

### 8. Genre-affinity shelves

For each of the user's top 3 genres, top-50 titles in that genre by personalized relevance.

- Hybrid: filter by genre, then rank by two-tower similarity or by L2 ranker.
- Gives the composer material for "Thrillers for you" / "Comedies for you" shelves.

### 9. Cross-profile household signal

Titles other profiles in the household are watching but this profile hasn't. Detects shared-household tastes (kids watching adult shows, partner sharing).

- Scale-contained: household is small.
- Ethical guardrail: anonymized within household; don't leak "your spouse watched X" to another profile.

### 10. Cold-start / editorial defaults

For profiles with < 10 interactions, a curated pool of accessible, broadly-appealing titles. Human-curated per country.

- Without this, cold profiles see randomness from the two-tower and churn.
- Decays as the user accrues signal (weighted in, then out, over first 2 weeks).

---

## 3.3 How sources fuse

Unlike search (RRF of two arms), here we do **not** fuse into a single ranked list. We keep each candidate tagged by source, because:
- Different sources feed different shelves.
- Reason codes (BYW anchor, "trending," "new release") are carried to the UI for explainability.
- The ranker uses "source" as a feature — CF candidates behave differently from BYW candidates.

The union is the candidate pool (5000 unique titles after dedup). The ranker scores them all, and the shelf builder maps candidates → shelves using the source tag.

---

## 3.4 Freshness / catalog changes

Faster catalog churn than search.

- **New title drops:** metadata + assets land. Pipeline triggers: content embedding (text + image + audio) → item-tower embedding → insert into ANN indexes → mark as "new arrival."
- **Target:** new title reachable in all CG sources within 60 min.
- **Gotcha:** CF (ALS) needs nightly retrain to place a new item in factor space. Cold items get a content-embedding-based factor interpolation until they've accumulated enough interactions.
- **Removals (licensing expired):** pull from all indexes within 30 s. Serving a title the user can't play is a serious UX failure — they click, get "not available in your region," churn.

---

## 3.5 Cold users

15–30% of sessions. The test of the whole retrieval stack.

Strategies in priority:
1. **Editorial defaults** (source 10) dominate first session.
2. **Onboarding survey signal** if available (Netflix asks new users to pick 3 titles they like) → seed two-tower with those.
3. **Demographic defaults** — country, device, signup source. Weak but non-zero.
4. **Trending** as a safety net — popular titles have high prior of appeal.
5. Exclude CF, two-tower, session-seq from the pool until threshold interactions.

A cold user who sees a randomized-looking homepage on day 1 churns by day 7. This is the supply-side of retention — treat it as a first-class experience, not an afterthought.

---

## 3.6 Evaluation — what's "good retrieval"?

No purchase signal; adjust eval accordingly.

- **Recall@K against next-play-in-session.** For sessions that resulted in a play, does the retrieval set contain the played title in the top K (K=500, 1000)? Target ≥ 95% at K=1000.
- **Coverage.** Fraction of the catalog appearing in any recommendation across a day. Low coverage = algorithm is hoarding.
- **Novelty @ K.** Fraction of candidates the user hasn't seen before.
- **Source contribution.** For played titles, which source(s) contained them. If trending covers 70% of plays, your personalized sources aren't earning their compute.

Offline eval is harder than search because the denominator is what *would have been* played if we'd shown it; you don't know. Mitigate with exploration (source 10 rotates in random candidates at small rate) and counterfactual estimation.

---

## 3.7 Common failure modes (mention unprompted)

- **Two-tower collapse.** Training with too-easy negatives → user embeddings cluster tightly, all users get the same items. Fix: hard negative mining + diversity loss.
- **CF factor drift.** Nightly ALS retrain starts from random init instead of warm-starting from prior factors → user/item embeddings flip 180° → "similar users" mapping broken overnight. Fix: warm-start + factor-rotation alignment with prior day.
- **Session-seq exploding.** User with 2000-interaction history overflows the sequence budget. Fix: truncate to last N + add long-term user vector as a global token.
- **Stale editorial.** Trending top-10 stuck at old titles because daily aggregates are slow to react. Fix: hourly refresh + decay weighting.
- **BYW anchor concentration.** User completed 2 Ted Lasso episodes last night → BYW sources produce 6 shelves anchored on it → homepage is a Ted Lasso shrine. Fix: anchor de-duplication at page composer.

---

## 3.8 What to say to demonstrate Staff-level on candidate generation

- "Retrieval is the ceiling. I'd measure recall@1000 per source weekly before touching the ranker."
- "Complementary sources, not redundant ones. If trending and two-tower both return the same top-100, one is wasted compute."
- "Cold-user is 20–30% of sessions — editorial defaults are a load-bearing source, not a stopgap."
- "Catalog freshness under 60 min — and CF has to handle it gracefully, which means content-embedding warm-start for new items."
- "Source contribution analysis weekly. If a source doesn't earn its compute budget in played-title contribution, we kill it."
