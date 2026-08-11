# 07 — Experimentation Deltas

Read `../ecommerce-search-ranking/07-experimentation.md`. This file covers what's different for feed.

---

## 7.1 What stays the same

- Hash-based assignment, layered experiments, A/A continuous tests.
- CUPED, stratification, triggers.
- Sequential testing with always-valid p-values.
- Decision review, registry of ship/kill outcomes.

---

## 7.2 Network effects are the dominant interference

Far stronger than in MegaMart or recs. A feed is built from your network's posts; experimenting on your ranker affects what your friends see (because your reshares, comments propagate).

- Treatment user reshares more → control friends see those reshares → control engagement is contaminated.
- Treatment author gets more impressions → engagement signal grows → out-of-graph recs surface them more in control.
- Network propagation crosses arms.

**Mitigations:**

1. **Cluster-based assignment** — assign whole communities (graph-clusters) to one arm. Communities defined by graph partitioning (Louvain or similar). Inter-cluster edges are cut; within-cluster effects are correctly attributed.
2. **Ego-network experiments** — assign by user, but only attribute outcomes from non-network actions (engagement on their own feed, not the feed of friends).
3. **Bayesian network meta-analysis** — model the propagation explicitly; harder, more rigorous.
4. **Long ramp + holdout** — maintain a never-treated holdout long enough that propagation settles.

**Cluster-based assignment** is the workhorse. Cost: smaller effective sample, slower experiments. Necessary for any ranker change with reshare/comment-amp risk.

---

## 7.3 Virality-driven interference

A feed-ranker change can trigger a viral post in treatment that wouldn't have existed in control. That post's reach amplifies treatment metrics in ways unrelated to the ranker's general quality.

- One viral post can move a daily metric by 0.1% all by itself.
- These outliers should be detected (sharp metric jumps localized to small post sets) and re-evaluated.

Mitigation: examine top-N contributing posts to each metric movement; if one viral post explains > 30% of the lift, flag the experiment as suspect and rerun with the post excluded.

---

## 7.4 Integrity A/Bs are different

Experimenting on integrity changes (new spam classifier, new policy threshold) has unique constraints:
- **Floor metrics — never let an arm get worse on integrity.** A treatment arm with looser thresholds is shipping policy violations to users; not acceptable even briefly.
- **Solve via shadow first.** Run new classifier scoring shadow; compare to current; investigate disagreement before any live arm.
- **Live experiments use stricter-than-current as the test arm.** "Are we under-removing? Try stricter and measure user-experience impact." Looser-than-current goes through extensive shadow + manual review before any live exposure.
- **Per-policy-category guardrails.** Even if overall violation rate is flat, categories shifted (more spam allowed, less misinfo) is a problem.

---

## 7.5 Long-horizon metrics — even longer than recs

Feed is more habit-forming and habit-breaking than recs. Effects compound:
- 90-day retention reads are common.
- Deactivation is the ultimate signal — measured at 180 days for major changes.
- Survey-based well-being calibration runs continuously, but a single A/B's survey delta is small; trend over weeks is the read.

Long-horizon holdouts are mandatory for any major ranker or composer change. Cost: single-digit % of revenue / engagement. Negotiated with finance as a permanent line item.

---

## 7.6 Trigger gating

Same idea as MegaMart/recs but tighter:
- A change to "how trending posts are surfaced" only affects sessions that include trending posts. Trigger on session-includes-trending.
- A change to comment-thread ranking only triggers on comment-thread interactions.
- Without trigger gating, dilution is severe and experiments take 10× longer.

---

## 7.7 Well-being as a metric

How do you A/B against a fuzzy concept?
- **Survey-based metric**: 1–5 rating on "was your time on the app meaningful?" Sampled on 0.5% of sessions via in-app prompt.
- **Behavior proxy**: ratio of meaningful interactions to passive scrolls.
- **Stated preference**: "would you rather have seen X or Y" sampled survey.

These metrics are noisy. Need large sample sizes to detect movement; stratify by user segment. Industry standard at FB/LinkedIn.

---

## 7.8 Holdouts you maintain permanently

- **Chronological holdout** (~1% of users): no algorithmic ranking, ever. Compare retention, satisfaction, engagement quality. Validates that algorithmic ranking is genuinely better than chronological. Without this, you can't make the public claim and you've lost product accountability.
- **No-ads holdout** (small): for ad-load tuning.
- **Baseline ranker holdout**: the never-treated control for measuring cumulative drift.

Each costs revenue/engagement; treat as load-bearing infrastructure.

---

## 7.9 Common pitfalls

- **Shipping on 7-day engagement.** Same as recs: surface lift hides 30-day decay.
- **Ignoring non-interaction metrics.** Hide rate, unfollow rate, report rate must be in primary panel; not buried in deep dashboards.
- **Composer changes A/B'd as ranker changes.** Composer affects browsing habit; needs longer horizon than ranker.
- **Network-confounded reads.** No cluster-based assignment → contaminated reads → false ship.
- **Variant-confounded models.** Daily training on production data biased by other concurrent experiments. Either freeze training during experiments (slow) or down-weight experiment-arm data in training (complex).

---

## 7.10 What to say to demonstrate Staff-level on experimentation deltas

- "Network interference is the default, not an edge case. Cluster-based assignment is the workhorse for ranker A/Bs."
- "Viral-post outliers detection — one post can explain a metric move; flag and re-run if so."
- "Integrity arms only loosen via shadow. Live experiments default-stricter; loosening is operationally riskier than any engagement win."
- "Long-horizon: 90-day for major changes. Chronological and baseline holdouts maintained permanently."
- "Trigger gates everything. A 'trending shelf change' experiment only counts sessions with trending."
