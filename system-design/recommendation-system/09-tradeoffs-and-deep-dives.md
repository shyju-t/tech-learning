# 09 — Tradeoffs & Deep Dives

The last 15 minutes. Curveballs. Each section: the question, a mediocre answer, a Staff answer.

---

## 9.1 "How do you prevent the filter bubble?"

**Mediocre:** "Add diversity to the ranker."

**Staff:** Filter bubble is a *system-level* effect, not a ranker-level one. It emerges from:
1. Personalization that over-indexes on recent behavior.
2. Feedback loops from engagement-on-shown.
3. Composition that reinforces concentrated shelves.

Counter-measures, each at a different layer:
- **Retrieval:** guarantee a cold-start / editorial / trending shelf with diversity sourced from outside user history.
- **Ranking:** novelty bonus in utility function, uncertainty-weighted exploration.
- **Composition:** diversity constraints inter-shelf (see file 5).
- **Measurement:** profile-level diversity score over 7-day window; effective catalog size across all profiles.

**Budget it.** Say "I'd spend 8% of real estate on exploration — 1 slot per shelf × ~20 shelves. Measure recovered engagement from exploration-sourced items at day 7 and day 30. If we're not recovering the cost of exploration in engagement, we cut; if we're clearly recovering more, we expand."

Filter bubble is measurable (diversity metrics), budgetable (exploration real estate), and actionable (multi-layer tuning). Don't hand-wave.

---

## 9.2 "Design for a new user arriving fresh."

**Staff:**

Phase 1: **First 5 minutes.**
- Editorial defaults dominate. Hand-curated for the country + device.
- If onboarding survey available, use selections to seed two-tower with pseudo-interactions.
- No CF yet. Two-tower OK with survey seeds. Session-seq not yet.

Phase 2: **First 5 sessions.**
- Switch into "exploration mode": higher exploration budget (15% vs. 5% steady-state), more genre diversity per shelf.
- User interactions feed session-seq quickly.
- Warm-start user embedding from demographic cohort + first-session interactions.

Phase 3: **By session 10.**
- Full personalization stack engaged. CF becomes useful (profile has factor representation after nightly retrain).

Measurement:
- **Day 7 retention for cold users** as a primary cold-start metric.
- **Thumbs-down rate** in first sessions — cold users who thumb-down at 3× steady-state rate are being shown irrelevant content.
- **Time-to-first-play** should not exceed ~2 min in first session.

Name the risk: cold-start is 15–30% of sessions, but **cold sessions have 3–5× the churn risk.** The ROI on cold-start investment is very high.

---

## 9.3 "Creator fairness — how do you balance small vs. big creators?"

**Staff:**

Different from marketplace seller fairness because creators don't (usually) get paid per-view; they care about audience.

Tools:
1. **Exposure floor per new upload** (YouTube, Spotify). New uploads get guaranteed N impressions within 24 h to accumulate signal.
2. **Creator-diversity constraint** in composition. No more than K items from one creator on the homepage.
3. **Uncertainty exploration** for low-signal creators — expected-value under Thompson sampling rather than point estimate.
4. **Monitor creator-exposure Gini** as a guardrail in every A/B.

Note the limit: you can't force users to engage with content they don't want. Creator fairness is about *fair opportunity for exposure*, not equal engagement. The former is controllable by the platform; the latter is not.

---

## 9.4 "Your 30-day retention A/B is flat but watch-hours is up 4%. Ship or not?"

**Staff:**

Ship decision is not obvious. Investigate:
1. **Is retention flat or insignificant?** Underpowered 30-day retention reads are common; check confidence interval width.
2. **Per-segment retention.** Maybe retention is flat for heavy users (already max out) but up for light users (where it matters for growth). Or vice versa — flat on average, down for light users.
3. **Content-mix drift.** Are the additional watch-hours coming from low-margin licensed content? Gross hours up but weighted economic value down.
4. **Long-tail effect.** Extend the holdout. 30 days is short for retention — 60 or 90 days may be more conclusive.
5. **Creator/supply-health side.** Did new-title exposure drop? Gini move?

If retention is truly flat with tight CI, and per-segment is uniformly neutral or positive, and supply health is OK, then 4% watch-hours is a win — ship. But default to *not* shipping until you've checked the above. Shipping flat-retention wins is how binge-induction happens.

---

## 9.5 "Suggest an experiment that A/B would mislead you on."

**Staff:**

- **Autoplay aggressiveness.** Turning on autoplay after 5 s bumps play-start rates massively. A/B shows huge engagement win. 30-day retention? Users feel manipulated, some churn. Autoplay is a classic A/B trap.
- **"Trending" shelf promotion to position 1.** Short-term engagement up because trending is popular; long-term cost because personalized shelves get less real estate and users feel less understood.
- **Aggressive novelty decay.** Experiment drops stale shelves faster → diversity goes up short-term → eventual regression because familiar scaffolding (Continue Watching, genres user knows) drives trust.
- **Heavy reliance on explicit feedback (thumbs).** Experiment boosts thumbs-up weighting → engagement rate goes up → 30 days later you've trained on users who thumb; non-thumbers (majority) are poorly served.

Common thread: short-term wins that exploit UI/attention changes, not content quality improvements. Long-horizon holdout catches them.

---

## 9.6 "Your two-tower embeddings suddenly look different after a retraining. User-profile cosine similarities to items have all shifted. What's wrong?"

**Staff:**

**Embedding-space rotation.** Embeddings have a rotational-symmetry degree of freedom unless anchored. A fresh training run produces a different orientation, even if the *relative* geometry is identical. Cosine similarity between user and item is preserved; absolute embedding values are not.

Why this matters:
- If you cache user embeddings from yesterday's model and compare to items from today's model, all comparisons break.
- Downstream models that use embeddings as features (instead of as pairwise similarities) see scrambled features.

Fixes:
1. **Warm-start** the new training from previous weights, keeping orientation approximately stable.
2. **Alignment layer.** Train a small projection from new-space to old-space using anchor items; apply to cached embeddings until they refresh.
3. **Simultaneous refresh.** Refresh user embeddings the same day as the tower. Don't mix versions.

Third-order staff move: warn that **cosine similarity alone is orientation-invariant** — the user-item score computed through both new towers is fine. The problem is *only* when you mix vintages or use embeddings as raw features.

---

## 9.7 "How do you handle household profiles — kids profile vs adult profile in the same account?"

**Staff:**

- **Separate user embeddings per profile.** Never collapse across profiles.
- **Cold-start a kids profile** from kids-specific editorial, not from adult data.
- **Cross-profile signal** only carefully, opt-in: "Your household is watching X." Cross-profile features must pass through a privacy filter — an adult's history should never leak into a kids recommendation.
- **Maturity filtering** at hard-filter layer, not ranker. A kids profile gets an attribute that all downstream layers respect.
- **Implicit household composition detection.** Two profiles, similar schedule, different genres — likely adults. Two profiles, similar age-appropriate content — likely kids. Used only for **population analysis**, never for per-profile personalization across profiles.

---

## 9.8 "Latency is too high on TV devices. What do you cut?"

**Staff:**

TV clients are slower to render than mobile — they also can afford to paint fewer items per shelf.

Cuts in order:
1. **Fewer above-fold shelves.** TV shows 2–3 shelves first-paint; mobile 3–4. Shave one off.
2. **Reduce items per shelf** on TV from 40 to 20. Fewer ranker calls needed.
3. **Precompute profiles more aggressively.** TV sessions are longer and more predictable — precompute home-page-specs on last-session-end, invalidate only on fresh activity.
4. **Skip session-seq transformer encoding** for TV — use long-term embedding only. Session-seq helps mobile (short sessions), less so TV (longer, more predictable).
5. **Simpler composer** for TV — fewer diversity passes.

Device-specific latency budgets and device-specific composer configurations.

---

## 9.9 "A series is released. How does the homepage react?"

**Staff:**

Timeline:
- **T-48h:** catalog pipeline receives metadata; item embedding computed (content-only); ingested.
- **T-0 (release):** item flipped to "available" in retrieval indexes; "New Arrivals" CG source picks it up; hero selection may highlight.
- **First 24h:** purely content-based recommendations — no engagement data yet. Two-tower content embedding drives similarity. "Because You Watched" similar titles boost.
- **24–72h:** first engagement signal starts flowing into features. CTR estimated from recent impressions. Completion rate sparse.
- **Week 1:** CF updated with first factor (nightly retrain), two-tower refreshed with new interaction data.
- **Week 2+:** fully integrated; ranker uses all historical features normally.

During first 48h, the homepage needs **exposure** for the new title to prevent cold-content starvation. Implement: new-title exposure boost that decays linearly over 14 days. Monitor as a guardrail; tune if content acquisition team complains.

Marketing-led releases get an editorial push — a shelf forced onto the homepage during launch week. Surface via composition flags, not ranker hacks.

---

## 9.10 "The composer decides to show a specific title 5 times on the homepage. Debug."

**Staff:**

Dedup failure. Diagnose:
1. **Inter-shelf dedup pass skipped.** Check composer logs. If the dedup pass was configured off or erroring, this explains everything.
2. **Title appears in 5 different candidate sources** and their shelf builders all included it. Expected; the composer's dedup should cap to ≤2 appearances. Not happening → dedup bug.
3. **Composer's cap is too high.** Maybe set to K=5 in config. Adjust.
4. **Different item_ids for the "same" title.** Rare but happens — a title has multiple versions (4K, SDR, director's cut) with different IDs. Content-level dedup, not item-ID dedup, is needed.
5. **Hero selected the same title that tops another shelf.** Hero dedup bug.

Fixes:
- Configuration: K ≤ 2 per title per page.
- Content-ID dedup (collapse version variants).
- Observability: shelf-composition logs include dedup stats; alert when average duplication exceeds 1.3.

---

## 9.11 "You want to add a new candidate-generation source. Walk me through the launch."

**Staff:**

1. **Offline eval.** Measure new source's recall@500 against held-out played titles, compared to existing sources. Is it complementary (recovers plays missed by existing sources) or redundant (covers same ground)?
2. **Coverage analysis.** What % of the catalog does it surface? Does it shrink or expand ECS?
3. **Shadow.** Add source to CG fan-out without it contributing to the pool. Log what it would have returned for 1% of traffic. Diff against actual decisions.
4. **Candidate pool integration, off-ranker.** Source contributes to pool, but candidates are tagged. Ranker scores them. Measure if ranker systematically downweights them (bad source) or surfaces them often (good source).
5. **Shelf integration.** If source has a unique reason code, build a dedicated shelf (or piggyback onto existing shelves).
6. **A/B on composer.** A-pool (without source) vs B-pool (with source). Measure engagement, retention, creator exposure.
7. **Ramp.**

Key signal: new source should earn its cost. Check contribution-per-play over 90 days. If < 5% of plays touch the new source, cut it unless it's serving a specific cold-start or fairness mandate.

---

## 9.12 "Tell me about a time offline and online disagreed."

Reuse the structure from MegaMart file 9, adapt: offline NDCG up, online retention down. Cause: new model was a CTR-maximizer with rich thumbnails; users played but churned. Fix: added completion-rate weight to utility, added long-horizon holdout to release gate. Learning: offline evals on watch-time labels don't catch retention effects; long-horizon holdouts are the floor.
