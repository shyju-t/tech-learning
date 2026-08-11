# 01 — Problem Framing

The first 10 minutes separate the candidates who think "this is just MegaMart without a query" from the ones who understand what's actually different. Run the requirements phase.

---

## 1.1 Clarify the problem

- **Surface:** Netflix home (TV + mobile web + mobile apps)? Spotify Home / Discover Weekly / Autoplay? YouTube watch-next? TikTok FYP? *Assume Netflix-style TV home: horizontal shelves, vertical scroll.*
- **Content type:** movies/series (episodic), music tracks (infinite play), short videos? *Assume movies+series. Episodic adds "Continue Watching" complexity.*
- **Personalization depth:** household-level or profile-level? *Profile-level. Netflix has 2–5 profiles per household; profiles matter because kids and adults have different preferences.*
- **Latency SLO:** Page-load P95? *Assume 400 ms P95 for the first painted shelf, 1 s for the whole page (lazy-loaded).*
- **Catalog size:** ~20K titles on Netflix; ~100M tracks on Spotify; ~800M videos on YouTube. *Assume 50K titles (Netflix-scale).*
- **User base:** 260M subscribers × 3 profiles = ~700M active profiles; peak concurrent ~30M. *Assume 500M profiles, peak 30M concurrent sessions.*
- **Freshness requirement:** New title dropped at midnight → visible on homepages by morning? *Yes, within 60 minutes.*
- **Objective:** Watch-time? Retention? Satisfaction? Revenue? *Primary: 30-day retention. Proxy: weekly watch-hours. Guardrails: diversity, new-title exposure, "thumbs-down" rate.*

**Restatement:** "Design the system that composes the Netflix homepage for 30M concurrent profiles, producing 20–30 shelves per page in < 1 s, optimizing 30-day retention subject to diversity and creator-exposure constraints."

---

## 1.2 Scale math

- **Profiles:** 500M total, ~30M concurrent at peak.
- **Requests:** 30M × (refresh rate ~0.2/min) = 100K QPS homepage renders.
  - Plus per-shelf pagination (infinite scroll): another 200K QPS for "more like this" or "next shelf."
- **Catalog:** 50K titles. Small — fits in memory everywhere.
- **Users × items interaction matrix:** 500M × 50K = 25 trillion cells, mostly empty. Sparse matrix, feasible with CF techniques.
- **Candidates per page:** Each shelf shows 30–50 titles; 20 shelves × 40 = 800 title slots. Ranker scores ~5000 candidates to fill 800 slots after diversity.
- **Embeddings:** 256-d fp16 item embedding × 50K = **25 MB**. Tiny. The *user* embedding is the real scale concern: 500M × 256-d × fp16 = **256 GB** in the user-tower cache.
- **Training data:** 500M profiles × 10 impressions/day × 365 days = **1.8 trillion impression-days/year**. After sampling → ~5B training rows/model-refresh.

These are order-of-magnitude. What surprises people: catalog is *small* (50K), user base is huge, so the bottleneck is user-side serving, not item-side.

---

## 1.3 Success metrics

**North star:**
- **30-day retention.** Members who cancel don't come back. Single number that matters.

**Primary (online):**
- **Weekly streaming hours / profile** — leading indicator of retention. 2–4 week lag.
- **"Take rate"** — fraction of impressions that convert to a play.
- **Play-through rate** — fraction of plays completed (> 70% of runtime).
- **Effective Catalog Size (ECS)** — Gini-style metric on how many titles are "active" in recommendations. Low ECS means the ranker is hoarding to a few big titles.

**Secondary (session):**
- **Session length.**
- **Time-to-first-play** — from landing to clicking play. Lower is better.
- **Explicit feedback rate** — thumbs-up / thumbs-down volume as an engagement signal.

**Guardrails:**
- **Latency** (page-paint P95, shelf-fill P99).
- **Thumbs-down rate** on recommendations — explicit hate is a hard signal.
- **New-title exposure share** — % of impressions going to titles < 14 days old. Falls below threshold and content teams mutiny.
- **Profile-diversity score** — inter-genre variance within a profile's top-50 recommendations over 7 days. Anti-filter-bubble.

**Counter-metrics:**
- **Churn indicators:** session-per-week decay, long session-gaps.
- **Support tickets** mentioning "nothing to watch." Real signal at scale.

North star is retention; everything else is a proxy that feeds or protects it. A ranker that wins weekly watch-hours but tanks 30-day retention is shipping clickbait at series scale — binge-then-churn.

---

## 1.4 Non-goals

- **Content catalog / licensing.** Consume metadata, don't build it.
- **Video player / CDN.** Not search ranking's problem; downstream.
- **Billing / subscription management.** Opaque.
- **Kids profile content filtering.** A product decision — applied as a hard filter upstream.
- **Autoplay / trailer playback.** Different system, different SLO (< 150 ms trailer start).
- **Search.** Yes, Netflix has search. It is a different surface with a query. Out of scope.

---

## 1.5 Hard constraints to call out

- **Sequential recommendations.** User watched 3 episodes of a series — "Continue Watching" must surface episode 4, not episode 1 or a different series. Separate logic, very high precedence.
- **Licensing windows.** A title may be available in the US but not EU, or a specific month only. Filter at retrieval, not ranker.
- **Maturity rating.** Kids profiles filter. Household-level rating caps. Non-negotiable.
- **Day-parting.** Kids' shows at 9am, thrillers at 9pm. Time-of-day is a serious feature, not a minor one.
- **Device capabilities.** 4K titles excluded on non-4K devices. Bitrate targets differ per device class.
- **Privacy.** GDPR. Right-to-erasure cascades through profile embeddings, session logs, A/B assignments.

---

## 1.6 The Netflix homepage structure (know this cold)

```
 Top row: hero banner (1 title, full-bleed art)
 Shelf 1: Continue Watching
 Shelf 2: Top 10 in [Country] Today
 Shelf 3: Trending Now
 Shelf 4: Because You Watched [X]
 Shelf 5: New Arrivals
 Shelf 6: [Genre] — Thrillers
 Shelf 7: [Genre] — Comedies
 ...
 Shelf N (~20-30): various personalized and editorial
```

Each shelf has:
- A **title** (explainability — "Because You Watched" is a compact reason).
- A **candidate source** (which algorithm / feed generated it).
- A **ranker** (which model orders this shelf's items).
- A **diversity constraint** (no duplicate titles across shelves; no more than 2 per genre within a shelf).

The **page composer** decides:
- Which shelves to include (not all 200 candidate shelves — budget for 20–30).
- In what order (which is above the fold, which gets scrolled to).
- Which hero banner (one title, maximum real estate).
- How to de-duplicate across shelves.

**This is the big structural insight**: ranking the page is not ranking 800 titles — it's two nested problems, shelf-selection and intra-shelf ranking, with diversity constraints spanning both.

---

## 1.7 What to say in the first 60 seconds

```
"One-sentence objective: compose the Netflix homepage for 30M concurrent profiles,
 producing 20–30 shelves × 40 titles in under 1s, optimizing 30-day retention
 subject to diversity and new-content exposure constraints.

 Scale: 100K QPS home renders, 50K catalog titles, 500M profiles.
 
 North-star metric: 30-day retention. Online proxies: weekly watch hours, take rate,
 play-through. Guardrails: latency, thumbs-down rate, new-content exposure share,
 profile-level diversity.
 
 Non-goals: catalog/licensing, CDN, search, billing.
 
 Key structural insight: this is page composition, not ranked list. Shelf selection
 + intra-shelf ranking + diversity, three problems. I'll sketch the architecture with
 that in mind."
```

~75 seconds. Now you set the terms for the next 50 minutes.
