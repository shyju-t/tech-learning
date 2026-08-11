# 09 — Tradeoffs & Deep Dives

The last 15 minutes. Each section: question, mediocre answer, Staff answer.

---

## 9.1 "Chronological vs. algorithmic — should we just go chronological?"

**Mediocre:** "Algorithmic is better."

**Staff:** Both. Specific design:

- **Default algorithmic.** Drives retention, engagement, ad load, recommended creators. Justified by long-running A/B vs. chronological holdout.
- **Chronological as a toggle, not a hidden setting.** Visible in feed UI; one-click switch. Persisted per user.
- **Chronological holdout (~1% of users) permanently.** Validates ongoing claim that algorithmic out-performs. If it stops being true on retention or satisfaction, the public narrative collapses.

The two debates conflated:
- **Engagement debate** (algorithmic wins, mostly).
- **Trust debate** (users feel manipulated by algorithmic; chronological feels honest).

The Staff signal: name both. The trust dimension is real and measurable (Net Promoter, survey, off-platform discourse). Algorithmic is shipped responsibly only if you maintain the chronological option *and* the holdout to verify.

---

## 9.2 "Celebrity write amplification — your fanout queue is backed up. Mitigate."

**Staff:**

- **Identify**: queue-lag P99, per-author write volume.
- **Immediate**: rate-limit per-author writes; spillover to pull-only for affected posts (push-fanout aborts mid-flight; readers pull from celebrity cache).
- **Cache update**: celebrity cache must absorb the post immediately so pull-side reads work.
- **Communicate**: post visible to author + a fraction of followers within seconds; rest within 5 min as fanout drains. Acceptable degradation.
- **Long-term**: lower the push/pull threshold; move more big accounts permanently to pull side.

**Don't**: drop posts on the floor; don't block publish on fanout completion.

---

## 9.3 "A new type of engagement-bait emerges — videos with cliffhanger first 10 seconds. Detection?"

**Staff:**

- **Detect the *response pattern*.** Bait videos have unusual completion-rate distribution: high view-start, low full-watch, high comment-volume from intent-mismatched comments ("?", "wait what"). Look for the *signature*, not the surface form.
- **Active labeling**: surface flagged candidates to reviewers; build training set quickly.
- **Train video classifier** on the signature once labeled.
- **Deploy as ranker feature first**, integrity action second. Down-rank in ranker buys time while integrity policy team designs the action ladder for this class.
- **Red team**: in-house team probes for the next iteration of bait.

Pattern of response: detect via behavior, label aggressively, classifier as feature first, policy follow-up. 7-day cycle from awareness to live mitigation.

---

## 9.4 "Reshare loops are inflating viral counts. Find and mitigate."

**Staff:**

Detection:
- **Graph features**: clusters of accounts that consistently engage with each other in lockstep.
- **Velocity profile**: organic virality has skewed-power distribution; coordinated has spikier and more uniform inter-account timing.
- **Account similarity**: created same week, similar profile patterns, shared IPs.

Mitigation:
- **Down-weight engagement from same-cluster accounts** in feature aggregation. A reshare from a clustered account counts as 0.1 of an organic reshare.
- **Per-cluster reach cap**: total impressions reachable through one cluster capped.
- **Account-level penalty**: confirmed coordination accounts get account-trust hit, can be suspended.

This is the kind of feature that takes months to build right. Staff signal is acknowledging the depth and not pretending it's a one-classifier problem.

---

## 9.5 "Ad density is hurting engagement. CFO wants more revenue. What do you do?"

**Staff:**

A real tension. Address structurally, not by gut.

- **Show the curve.** A/B or natural experiment: engagement and 30-day retention vs. ad load. Identify the inflection point where retention starts to drop.
- **Calculate revenue tradeoff.** More ads short-term revenue rises; lower retention long-term revenue falls. Quantify both into NPV.
- **Optimize per-segment.** Heavy users tolerate more ads (possibly); cold users tolerate fewer. Segment ad load by user-trust / cohort.
- **Improve ad relevance** before density. Better-targeted ads are less aversive at the same density.
- **Negotiate**: ad density is a product/business decision; ranking team brings the data and the curve. Don't capitulate, don't refuse.

This is a Staff-level conversation because it involves cross-functional negotiation backed by a defensible model. Don't dodge it.

---

## 9.6 "An algorithm change improved engagement but increased report rate. Ship?"

**Staff:**

No. Investigate:
- **Per-segment report rate**: did one cohort's report rate spike while others were flat? Localized issue.
- **Per-content-type**: maybe video reports up, text flat. Specific failure mode.
- **Per-policy-category**: spam reports up vs. harassment reports up — different problems.
- **Author distribution**: which authors are now over-represented and getting reported?

If localized: fix. If broad: do not ship — even at engagement gain. Integrity guardrails are absolute, not negotiable.

If you ship anyway, the user trust hit compounds; reports → moderator queue overload → undermined integrity → further engagement loss. The short-term win is a long-term loss.

---

## 9.7 "Cold user onboarding — design 5 sessions."

**Staff:**

Session 1:
- 5–10 onboarding interest-picks → seed user embedding.
- Out-of-graph posts dominate (no follows).
- Show "suggested follows" prominently.
- Light ad load.

Sessions 2–3:
- User has made some follows; in-graph share grows.
- Heavy out-of-graph still (no engagement history yet).
- Continue suggesting follows.

Sessions 4–5:
- Engagement signal accumulates.
- Out-of-graph shifts toward personalized recs.
- First "meaningful interaction" possibility.

Throughout:
- **First-meaningful-interaction within session 3** is the cold-start success metric.
- Survey at end of session 5: "did you find your community?"
- Heavy diversity: cold users need to discover what they like; over-narrow personalization too early forecloses possibilities.

---

## 9.8 "Whoops — your real-time feature pipeline is down. Feed serving impact?"

**Staff:**

Engagement-velocity features go stale. Ranker uses last-known values (cached) with a freshness flag. Effects:
- New posts get fewer fresh signals → conservative ranking.
- Hot posts that already had velocity captured continue ranking high.
- Cold posts are at content-only signal → harder to surface fast.

Mitigations:
- Ranker is trained with random feature-masking — handles missing real-time features without falling apart.
- Fall back to near-real-time features (5-min freshness) which use a different pipeline.
- Alert: this is a P1 incident, paged. Restore within 30 min; more than 1 h of stale features causes meaningful ranking quality drift.

Don't:
- Take feed offline (not necessary; degradation is graceful).
- Default real-time features to zero (skews ranker arbitrarily).

---

## 9.9 "Latency P95 is 600 ms instead of 400. Cut something."

**Staff:**

Order of cuts:
1. **Skip outside-graph rec source** if it's the slowest. Feed degrades but in-graph still works.
2. **Reduce L3 candidate pool** from 1500 to 1000.
3. **Drop velocity-feature batch** for tail candidates; use last-known.
4. **Skip integrity down-rank model** — use only hard filters; this is risky and time-bounded.
5. **Pagination first-page only** smaller (15 items instead of 20).
6. **Cache reuse** at session-cursor — if user just refreshed 5s ago, reuse the candidate pool.

Each is a flag. Incident playbook. SRE pulls the levers; ranker engineers don't ship code under fire.

---

## 9.10 "How do you handle a deepfake / synthetic media attack on the platform?"

**Staff:**

- **Detection**: image / video forensics models, watermark detection, source-account analysis.
- **Action ladder**: label first ("AI-generated content"), down-rank, friction on share, removal in confirmed harm cases.
- **Provenance**: surface chain-of-source — original poster, reshares, media history.
- **Coordination with comms / legal / external researchers** — this is not a ranking problem alone.
- **Public-figure detection** is critical; deepfake of a politician during election cycle is a different category.

Acknowledge the limit: detection accuracy lags generation capability. Staff signal: name the gap.

---

## 9.11 "A feature you trusted is silently corrupted — wrong feature value flowing in for 3 weeks. Diagnose impact."

**Staff:**

Steps:
1. **Identify when it broke** — trace through commit log, deployment history, schema changes.
2. **Compare model performance during the window** — likely degraded, possibly subtly.
3. **Compute training-data-affected fraction** — did the bad data leak into models trained during the window?
4. **Retrain affected models** with the data window cleansed.
5. **Online**: roll back to a model trained before the corruption window if available.
6. **Communicate**: stakeholders, post-mortem, identify why monitoring didn't catch it.

Why monitoring missed: maybe PSI on this feature wasn't tracked, or its distribution was within range but values were per-row wrong. Add per-feature daily integrity checks: row-by-row sample reconciliation against a fresh batch computation.

---

## 9.12 "Pitch one experiment you'd run next quarter."

**Staff:**

Sample answer: "I'd run a creator-fairness experiment introducing a per-author reach floor for accounts with > 3 months tenure but < 1K followers. Hypothesis: today's ranker concentrates exposure in the top 1% of accounts, driving creator churn at the long-tail. We'd allocate 5% of in-graph impressions to a reach-floor pool. Primary metric: 90-day retention of small creators (return-to-post rate). Guardrail: viewer engagement, hide rate, satisfaction survey. Expected effect: small viewer engagement loss (maybe 0.5%), meaningful creator retention gain (5–15%). 8-week experiment, 2-week ramp, 6-week measurement."

Notes a problem (creator concentration), proposes a measurable intervention, predicts the tradeoff, sizes the experiment. That's a Staff pitch.
