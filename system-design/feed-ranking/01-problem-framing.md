# 01 — Problem Framing

The first 10 minutes. For feed, the biggest tell of a Staff candidate is quantifying **write-side load** alongside read QPS in minute 3. Most candidates design as if reads are the only concern.

---

## 1.1 Clarify the problem

- **Platform:** LinkedIn, Twitter/X, Instagram Home, TikTok FYP? *Anchor: LinkedIn feed (professional network, moderate velocity, text+link heavy, strong B2B/recruiting signal, paid subscribers).* Ask which they want — answers differ materially.
- **Feed type:** Algorithmic "For You," chronological, or both? *Both, with algorithmic default. Chronological is available as a toggle; required for trust.*
- **Content types:** Text posts, reshares, articles, images, videos, live events, polls, ads, suggestions. All of them. Each has its own ranking niche.
- **Latency SLO:** First-screen P95? *400 ms. Feed is the front door; users bail at 600 ms.*
- **Scale:** *Assume ~1B MAU, ~200M DAU, peak 20M concurrent. Posts/sec published at peak: ~10K (LinkedIn; Twitter/X is ~50K, Instagram ~20K).*
- **Feed history:** Do we keep past positions? Mark-read state? *Yes — user returning mid-scroll resumes at their prior position with newer content surfaced above.*
- **Personalization depth:** Logged-in only? *Yes. Logged-out users get a different surface (editorial landing).*
- **Objective:** Engagement (likes, comments, reshares)? Dwell? Meaningful interactions? Retention? *Primary: 28-day retention. Session: meaningful-interaction rate. Guardrails: integrity (policy violations served), well-being (self-reported survey), creator-exposure Gini, latency.*

**Restatement:** "Design the algorithmic home feed for a 1B-user network with 10K posts/sec inflow, producing a ranked stream in < 400 ms P95, optimizing 28-day retention subject to integrity, well-being, and creator-exposure guardrails, and supporting chronological as a mandatory fallback."

---

## 1.2 Scale math — both directions

### Read path
- 200M DAU × ~20 sessions/day × ~20 feed loads/session = **80B feed loads/day**.
- Peak QPS: 80B / (50K seconds of peak) ≈ 1.6M. Distributed globally, so per-region ~300K.
- Per feed load, rank ~500 candidates → 100 returned to client for infinite-scroll batches.
- **Per-user candidate pool:** ~5000 candidate posts (see fan-out below).

### Write path (the one people forget)
- 200M DAU × ~0.05 posts/user/day = **10M posts/day** average. Peak: ~10K posts/second.
- Each post must be **retrievable by followers within seconds**.
- Fan-out amplification: avg followers/user = ~500 (LinkedIn); median ~150; top-1% have > 100K.
- A post by a 100K-follower account, if we push-fanout, writes to **100K timelines**. At 10K such posts/day → 1B timeline writes. At the 95th percentile of publishers (10M-follower accounts) the write amp is catastrophic. Hence hybrid fan-out (file 3).

### Candidate pool size
- User follows 500 people on average. Each posts ~0.5/day → 250 new posts/day from followees.
- Plus: recommended-from-outside-graph (another 1000 candidates), trending, ads → total candidate pool per feed load ~5000.
- Pool composition is not "last N posts by followees" — it's ranked retrieval across multiple sources (see file 3).

### Storage
- 10M posts/day × 2 KB content + 10 KB metadata = ~120 GB/day new content.
- 3-year retention online: ~130 TB for post content + 10× for engagement metadata.
- Per-user timeline (push-fanout portion): 500 followees × 100 recent posts × 200 bytes per entry = 10 MB/user × 200M DAU = **2 PB** of timeline indexes. Not outrageous, but not free.

Staff move: **write these numbers on the board**. They force the fan-out design question.

---

## 1.3 Success metrics

**North star:**
- **28-day retention.**

**Primary (online):**
- **Meaningful interactions / session** — likes, comments, reshares, long dwell, follows, saves. Weighted.
- **Session length.**
- **Return rate** (sessions per week).

**Secondary:**
- Click-through on feed items.
- Explicit feedback (thumbs up/down equivalents).
- Follow / connection events from feed.

**Guardrails (must not regress):**
- **Latency** P50/P95/P99.
- **Integrity violations served per 10K impressions** — spam, policy-violating, misinfo. Strict.
- **Well-being score** — survey-based, 1–5 scale on "was time spent valuable?" Measured on 0.5% sampled users.
- **Creator exposure Gini** — how concentrated attention is across creators.
- **New-creator impression share** — creators joined in last 90 days.
- **Hide / unfollow rate** — hard negative signals.

**Counter-metrics:**
- **Engagement-bait detection rate.** Listicles, "agree?" posts, farm content.
- **Reported content rate.**
- **Off-platform sharing** — signal that content is discussed externally; good if culture-building, bad if ragebait.

**Long-horizon:**
- **Deactivation rate** at 30 / 90 / 180 days.
- **Churn correlated with integrity events** — users who saw ≥ 3 integrity-flagged posts in 7 days; their churn rate.

**Single-sentence framing:** north star retention, optimize on meaningful interactions, brake with integrity and well-being, don't ship anything that tanks Gini or hide rate.

---

## 1.4 Non-goals

- **User messaging / DMs.** Separate surface, separate SLO.
- **Notifications.** Separate surface.
- **Authoring / post composition.** Upstream.
- **Ad auction mechanics.** Consume pCTR × bid from ads system; not our problem.
- **Content storage / CDN.** Downstream.
- **Profile pages.** Different surface.
- **Search.** Different surface.
- **Integrity adjudication (policy decisions).** We consume signals; T&S team owns policy.

---

## 1.5 Hard constraints

- **Real-time freshness.** A post published 30 seconds ago must be rankable for every follower.
- **Chronological option.** Mandatory product feature.
- **Right-to-erasure.** A user deleting an account must cascade to timelines within hours.
- **Takedowns.** Legal takedown of a post (DMCA, court order) must propagate to all timelines within seconds.
- **Per-country legal filters.** DMCA US, Article 17 EU, regional regulations. Filtered at retrieval or re-rank.
- **Ad density ceiling.** Platform commits to buyers/regulators that ads will not exceed X% of impressions.
- **Blocked-user filtering.** Hard filter; never show content from blocked users or to blocked users.

---

## 1.6 Feed composition (know this cold)

A typical feed load returns ~20 items for first screen, then paginates:
```
 1. Promoted post (ad)
 2. High-affinity friend post
 3. Comment notification on your post
 4. High-affinity friend post
 5. Recommended from outside graph (suggested creator)
 6. Promoted post (ad)
 7. News article
 8. Colleague's reshare
 ...
```

Categories with independent pipelines feeding into blender:
- **In-graph posts** (followees' posts) — primary.
- **Recommended posts** (from outside-graph) — secondary, growing.
- **Ads** — auction-ranked; see `../ad-ranking-auction/`.
- **Notifications inline** — "X reacted to your post."
- **Event cards** (live videos, promotions).

Each has its own candidate generator, ranker, and **budget** for feed real estate. The blender composes a ranked stream subject to budgets.

---

## 1.7 What to say in the first 60 seconds

```
"One-sentence: design the algorithmic home feed for LinkedIn — 1B MAU, 200M DAU,
 10K posts/sec inflow — producing < 400 ms P95 ranked feed, optimizing 28-day
 retention with integrity and well-being guardrails, supporting chronological toggle.

 Scale: two directions that matter — read 1.6M QPS global peak, write 10K posts/sec
 with fan-out amplification up to 100K× for creator-side.

 North star retention. Session: meaningful interactions. Guardrails: integrity violations
 per 10K impressions, well-being survey, creator Gini, latency, hide/unfollow rate.

 Non-goals: DMs, notifications, ad auction internals, content CDN, policy adjudication.

 Key structural insight: feed has write-side and read-side complexity. Fan-out
 architecture drives the whole design. I'll start with that, then ranking, then policy."
```

75 seconds. You've signaled write-side awareness, well-being metrics, and policy separation — three Staff markers.
