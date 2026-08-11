# 08 — Data & Labels

Read `../ecommerce-search-ranking/08-data-logging-pipeline.md` and `../recommendation-system/08-data-and-labels.md`. This file focuses on what's distinctive in feed: rich negative feedback signals, engagement-bait detection, and survey-based well-being labels.

---

## 8.1 Event taxonomy

Per impression / interaction:

| Event | Meaning | Strength |
|-------|---------|----------|
| Impression | Card entered viewport | Position denominator |
| Visible dwell ms | Time card was visible | Continuous; calibrate by content type |
| Click-through (open detail/article) | Strong interest | Medium positive |
| Like / react | Light positive | Weak-medium positive |
| Comment | High intent | Strong positive |
| Reshare | Endorsement, amplification | Strongest positive |
| Save | Personal value, delayed | Strong positive |
| Profile click | Follow consideration | Weak positive |
| Hide post | Explicit dislike of this post | Hard negative |
| Hide all from author | Hard negative + author signal | Strongest negative |
| Report | Policy concern | Hardest negative |
| Unfollow | Long-term negative on author | Cumulative negative |
| Skip past quickly | Implicit not-interested | Weak negative |
| Survey response | Sampled meta-feedback | Calibration anchor |

Note: feed has **richer negative signals** than search or recs. Hide and report are gold — explicit, actionable, low frequency.

---

## 8.2 Session boundaries

- **Time gap**: 30 min idle → new session.
- **Multi-app switching**: backgrounding for > 60 s ends session.
- **Device switch**: same as recs.

Important here: feed users tend to have many short sessions (5–10/day), unlike movie streaming (1–2/day). Sequence models must handle this. Session is shorter than typical recs sessions.

---

## 8.3 Label generation

For ranker training, derive scalar reward per impression:

```
reward(impression, downstream) =
   0                                 default no engagement
 + 0.5 × visible_dwell_seconds_z     content-type calibrated dwell
 + 1.0 if liked
 + 3.0 if commented
 + 5.0 if reshared
 + 4.0 if saved
 + 2.0 if profile_clicked AND followed
 − 5.0 if hid this post
 − 8.0 if hid all from author
 − 10.0 if reported
 − 6.0 if unfollowed author within 24 h of seeing this post
```

Numbers calibrated against retention correlation, not assumed.

For multi-task heads: separate boolean labels (liked, commented, reshared, hidden, reported, unfollowed) trained with masking when label not yet observed (e.g., "unfollow within 24 h" needs 24 h wait).

**Important nuance**: hide-all-from-author and unfollow signal author quality, not post quality. Use as both per-post and per-author features.

---

## 8.4 The "meaningful interaction" composite

A label distinct from raw engagement. Approach:
1. Define meaningful interaction: comment of length > N, reshare with added text, follow-after-engagement, long thread participation.
2. Label data offline: each engagement event scored as meaningful or not.
3. Train a model to predict P(meaningful interaction). Use as a head in main ranker; weight in utility.
4. Calibrate against survey data: does a session with high meaningful-interaction prediction correlate with positive survey response?

This composite is what distinguishes "feed quality" from "feed engagement." LinkedIn published research on it; FB has a similar internal metric.

---

## 8.5 Engagement-bait detection

A specific labeling problem deserving its own pipeline.

Engagement bait examples:
- "Like if you agree, comment if you don't"
- "Tag a friend who needs to see this"
- "Type a number 1–10 to see your match"
- "100K reactions and I'll donate"
- "Don't scroll past — read the comments"

Labels collected via:
- Reviewer-curated training set.
- Active learning: model uncertainty surfaces candidates for review.
- Crowdsourcing within compliance.

Model: text classifier (transformer encoder), language-aware. Score per post; consumed as feature by ranker (penalty) and by integrity layer (down-rank).

Effectiveness measurement: A/B of ranker with bait penalty vs. without. Engagement metrics shift; survey metrics shift more.

---

## 8.6 Position bias in infinite scroll

Different from search and recs:
- Feed is single-column infinite scroll; only one item position dimension.
- But the **page** dimension matters — page 1 vs. page 5 has dramatically different engagement.
- Position bias compounds: item at page 1 position 3 vs. page 3 position 3 are very different exposure.

Propensity: P(visible | page, position) measured via random-permutation experiments on sampled traffic. Refresh quarterly.

Difference from search: pagination is implicit, not explicit. Track via scroll-depth telemetry, not pagination clicks.

---

## 8.7 Delayed labels

- Likes, reactions: seconds.
- Comments, reshares: seconds to hours.
- Saves: hours to days.
- Hides, reports, unfollows: minutes to days.
- Retention, deactivation: 30–180 days.

Strategy: per-head label window. Per-head models can update at different cadences.

---

## 8.8 Survey-based labels

Sample 0.5% of sessions for in-app survey:
- "Was your time on this app meaningful today?" 1–5.
- "How relevant did you find these posts?" 1–5.
- "How likely are you to recommend this to a friend?" NPS-like.

Survey data is sparse (0.5% × small response rate = ~0.05% of sessions) but high-value. Used to:
- Calibrate "meaningful interaction" composite.
- Validate that engagement metric movements track satisfaction movements.
- Detect engagement-up-but-satisfaction-down regimes (warning sign).

Don't use for direct training (too sparse); use for evaluation and calibration.

---

## 8.9 Adversarial label corruption

Labels can be deliberately gamed by adversaries:
- Coordinated likes / comments to inflate engagement signal.
- Coordinated hides on competitor content.
- Coordinated reports to abuse moderation.

Mitigations:
- Down-weight engagement from low-trust accounts.
- Detect coordination via graph features (file 5).
- Feed cleansed labels through training, not raw event stream.

---

## 8.10 Privacy

Same as prior domains:
- 12-month hot retention; 7-year cold for audit.
- PII pseudonymized.
- Right-to-erasure cascades through training, feature store, embeddings, audit logs.
- Sensitive content categories: stricter retention, classifier opacity.

Feed-specific: integrity classifier outputs themselves can be sensitive (someone's "spam score" leaking). Treat as confidential.

---

## 8.11 Quality monitoring

- Event integrity, position-bias drift, schema integrity, label sparsity per category — same as prior domains.
- **Specific to feed**: hide-rate trend per cohort; unexpected spike usually signals a degradation in ranker or a content-quality issue.
- Survey response rate and distribution — drops in response or skew indicates user fatigue with surveys, requiring sample changes.

---

## 8.12 What to say to demonstrate Staff-level on data & labels

- "Negative signals are gold here — hide, report, unfollow are explicit and rare. Heavier weight than likes."
- "Meaningful-interaction composite is a labeled artifact, calibrated against survey data, used as a head in the ranker."
- "Engagement-bait classifier as its own model with curated + active-learning labels. Penalty in ranker, also feeds policy."
- "Survey labels for evaluation, not training. They keep us honest when engagement metrics diverge from satisfaction."
- "Coordination-detection cleans labels before training — adversarial label corruption is real at scale."
