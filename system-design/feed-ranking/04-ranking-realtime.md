# 04 — Ranking & Real-Time Constraints

Feed ranking is multi-objective with strong well-being and integrity components, on near-cold candidates (a 30-second-old post has no engagement signal yet), with feature-freshness measured in seconds. Build the model around those constraints, not the other way around.

---

## 4.1 Predict what?

Composite "value to user" with downside terms:

```
value(post | user, session) =
   w_dwell    · E[dwell_time]
 + w_react    · P(react)        // like, applaud, etc
 + w_comment  · P(comment)
 + w_reshare  · P(reshare)
 + w_meaning  · P(meaningful_interaction)
 − w_hide     · P(hide)
 − w_report   · P(report)
 − w_unfollow · P(unfollow_author | seen this)
 − w_integrity · integrity_score
 + w_creator  · creator_diversity_bonus
```

Each is a head in a multi-task DNN. Weights are configured and A/B-tuned against retention, with **explicit downside weighting heavier than upside** — a hide is more diagnostic than a like.

**Why this set:**
- Dwell is the cheapest implicit signal but easily gamed (long videos vs. short text). Use as one term, not the term.
- React/comment/reshare are explicit engagements but have different intent (a comment is much higher intent than a like).
- Meaningful interaction (a research term LinkedIn uses) is a survey-calibrated combination — comments-with-substance, long-thread participation, follow-after-engagement.
- Hide/report/unfollow are explicit dislike signals — heavier weight than they "deserve" by frequency, because they're rare and high-information.
- Integrity score from the policy layer is an *input* to ranking, not a downstream filter only.

---

## 4.2 Feature taxonomy

About 200–300 features for L3:

| Category | Examples | Source |
|----------|----------|--------|
| User × post compatibility | author-affinity, topic-match, embedding cosine | Feature store |
| User profile | recent-30d engagement rate, hides per week, reactions per day, follow churn | Batch |
| User session | last 10 actions in this session, session length, dwell-on-prev-post | Real-time |
| Post intrinsic | text length, image count, video duration, has link, has hashtag | Catalog |
| Post engagement velocity | likes in first 5 min, comments per minute, view rate | Real-time stream |
| Post historical | author's typical engagement rate, author 30-day quality | Batch |
| Author features | poster's follower count, profession, geo, follow-back rate | Batch |
| Topic / content | topic embeddings, content-type one-hot, language | Content service |
| Integrity signals | spam_score, misinfo_score, borderline_score, engagement-bait flag | Integrity pipeline |
| Network features | mutual-friend count, edge weight, did-you-engage-with-this-author-before | Graph |
| Context | device, time, geo, session count today | Request |

Note the **engagement velocity** category. This is the file's central feature class. A post 5 minutes old has 50 likes in its first 5 min from a user with 1K followers — that's hot. Ranker should boost.

---

## 4.3 Real-time engagement velocity features

The most distinctive feature class in feed ranking.

- A post's first-hour engagement is wildly informative about its quality.
- Computed in a streaming pipeline (Flink) on engagement events.
- Updated continuously and read by serving with sub-second freshness.

Feature examples:
- `post_likes_per_min_last_5min`
- `post_comments_in_first_30min`
- `post_reshare_count_last_15min`
- `post_engagement_velocity_z_score` (compared to author's typical posts)
- `post_first_hour_engagement_rate`

These features make a 30-minute-old post's quality visible to the ranker much faster than batch features. They are also adversarial vectors — coordinated boost can spike velocity. Mitigation: integrity signals also feed into ranking; sudden velocity from low-trust sources gets penalty, not boost.

**Cold post (< 60 s old).** No velocity yet. Use:
- Author's historical engagement rate (batch feature).
- Content quality (text/image quality model output).
- Topic distribution × user topic affinity.
- Two-tower compatibility score.
- "Followers' followers" propensity (some followers historically engage with this author).

Cold post has worse ranking signal than 30-min-old post. Acceptable; boost slightly to compensate, but don't overcompensate (gives spam new posts a free ride).

---

## 4.4 Multi-stage ranking

L1 retrieval is the candidate-assembly step (file 3); covers fanout + recommended + ads + trending.

**L2 ranker (CPU, GBDT):**
- Lightweight pointwise score per candidate.
- ~80 features, ~200 trees.
- Cuts 5000 → 1500.
- Cheap; runs at the candidate-assembly fan-in stage.

**L3 ranker (GPU, multi-task DNN):**
- Heavy: ~50M params, INT8 quantized.
- Runs on 1500 candidates batched.
- Per-candidate ~400 µs amortized, ~70 ms total per request batched.
- Outputs all per-head probabilities + dwell estimate.

**Re-rank / blender:**
- Takes L3-scored 1500, picks top 200, applies blender rules (creator diversity, ad slot insertion, content-type diversity, anti-repeat, pagination).

---

## 4.5 Sequence and session context

User's last 20 actions in this session (e.g., "scrolled past 3 posts about politics, dwelled on 2 fitness posts, hid 1 ragebait") is a powerful signal. Encode via a small transformer, similar to the recs design.

Difference from recs: in recs, sessions are about content-affinity drift. In feed, sessions also signal *mood and tolerance*. A user who just hid 3 posts is in a "clean my feed" mood — ranker should be more conservative for the next 10 posts. Session signal has direct policy implications.

---

## 4.6 Integrity-aware ranking

Integrity is not a binary filter at the end. It enters ranking at multiple points:

1. **Hard filter** at retrieval: removes unambiguous violations (illegal, banned).
2. **Down-rank score** as a feature for L3: the ranker learns to deprioritize borderline content (controversial-but-legal, low-quality engagement-bait).
3. **Hard cap** at re-rank: integrity-flagged posts limited to N% of feed real estate, regardless of L3 score.
4. **Per-author rate limit**: a creator with rising integrity issues gets feed share capped.

This layered approach means policy changes (which run at a different cadence than model changes) can be hot-deployed without retraining.

---

## 4.7 Multi-objective tradeoffs

Common conflicts:
- **Engagement vs. well-being.** Sensational posts drive comments; users report feeling worse. Add survey-calibrated well-being label as a head; weight in utility.
- **Engagement vs. integrity.** Outrage drives reshare; Q3 OKR rewards reshare. Heavier integrity weights and explicit policy caps.
- **Personalization vs. discovery.** Heavy personalization → echo chambers; light → less stickiness. Out-of-graph recommendations are the discovery dial.
- **Recency vs. quality.** Strict recency → boring posts dominate; strict quality → 1-week-old post dominates. Sliding-window decay (high quality wins for ~6h then half-life).

The interview answer is: **utility weights are config**, A/B tested against the **north star (retention) plus guardrails (integrity, well-being, Gini)**. The model trains to predict heads; policy decides how to combine.

---

## 4.8 Calibration

Same story as MegaMart/recs: calibrated probabilities per head, isotonic refit daily, ECE monitored. Plus:
- **Per-content-type calibration.** Video posts have systematically different engagement curves than text. Calibrate per-type or include type as a calibration feature.
- **Per-author-tier calibration.** New authors have calibration drift compared to established authors. Bin and refit.

---

## 4.9 Reward hacking

Feed is the most-attacked surface for reward hacking by content creators:

- **Engagement bait** ("LIKE if you agree", "comment AGREE", "100K reactions and I'll do X").
- **Outrage farming.** Extreme takes drive reshares.
- **Comment baiting.** Post controversial polls to drive comment volume.
- **Coordinated boosts.** Networks of accounts engaging in lockstep.
- **Hashtag stuffing / topic hijacking.**
- **Reshare loops.** Friends reshare each other's content for mutual amplification.

Defenses:
- **Engagement-bait classifier** as a feature (penalty in ranking).
- **Comment quality model** — a 100-comment thread of "agree" is worth less than a 3-comment substantive discussion.
- **Coordination detection** in graph features.
- **Per-author posting velocity caps** at re-rank.
- **Content quality model** — rewards informative, original content; penalizes low-effort.

A Staff candidate names at least 3 of these unprompted.

---

## 4.10 Cold start

**Cold user:**
- No follows yet → in-graph empty.
- Use suggested follows + trending topics + onboarding survey signals.
- Heavy out-of-graph recommendation share for first 2 weeks.
- Time-to-first-meaningful-engagement is the cold-start success metric.

**Cold post:** see §4.3.

**Cold author:**
- New creator with their first post. Use a content-only quality score; small audience boost for first ~10 posts (creator-fairness exploration); track engagement to estimate quality.

---

## 4.11 Latency under real-time

L3 inference within 80 ms while reading real-time features per candidate:
- Velocity features pre-aggregated in Flink; read as point lookups (Redis-class store).
- Batched: each candidate reads ~10 velocity features; with batching across 1500 candidates the lookup is 10–20 ms total.
- Budget headroom: drop velocity features for tail candidates if lookup is slow.

A common production tradeoff: keep the most-engaged 100K posts in an in-memory layer; the long tail goes to disk-backed store with 5–10 ms reads.

---

## 4.12 What to say to demonstrate Staff-level on ranking

- "Multi-task with downside weighting. Hide and report are heavier than likes are positive — they're rare and high-information."
- "Engagement velocity features in real time, integrated into ranking. Hot posts surface within minutes."
- "Integrity is not just a filter. It's a feature, a hard cap, and a per-author rate limit."
- "Reward hacking is the constant adversary: engagement-bait, outrage farming, coordinated boosts. Each has a feature or detector."
- "Utility weights are config, A/B'd against retention + guardrails. Model trains heads; policy decides combinations."
