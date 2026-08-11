# 08 — Data & Labels

Label generation is the single hardest engineering problem in a recs system. Click-based labels give you search-quality signals; recs has no click-equivalent — engagement is graded, delayed, sometimes ambiguous. Get this wrong and your ranker is clickbait-optimized regardless of how sophisticated the model is.

Read `../ecommerce-search-ranking/08-data-logging-pipeline.md` for the infrastructure shape (Kafka → Flink → lake → training); this file focuses on **what you log and how you turn it into labels for recs**.

---

## 8.1 Event taxonomy

Per profile × per item, events you capture:

| Event | What it means | Strength |
|-------|---------------|----------|
| Impression | Item card rendered in viewport | Position denominator |
| Card hover (web/TV) | User paused on tile | Weak positive |
| Card expand | User opened detail view | Medium positive |
| Play start | User pressed play | Strong positive-ish |
| Play ≥ 30 s | User actually engaged | Strong positive |
| Play < 30 s then back | Bail — sampled then rejected | Strong negative |
| Play complete (≥ 90% runtime) | Full engagement | Strongest positive |
| Thumbs up / down | Explicit signal | Gold |
| Add to "My List" | Saved for later | Medium positive, delayed |
| Shared socially (if supported) | Explicit endorsement | Strong positive |
| Session end | Boundary marker | Context |

Note the strength column — labels are graded, not boolean.

Impressions come with:
- position_on_page, shelf_id, shelf_source, shelf_position
- visible_ms (viewport dwell)
- variant_id, model_versions, catalog_snapshot_id

---

## 8.2 Session boundaries

Crucial definition decision: when does one session end and another begin?

Common definitions:
1. **Time gap.** 30 min inactivity ends session.
2. **Device switch.** Switching from TV to mobile within 10 min = new session.
3. **App close.** Explicit close event.

Why this matters:
- Sequence models use session as a unit of attention.
- Trigger analysis in experiments gates on session.
- Long-horizon metrics aggregate per session.

Choose one per the product (Netflix uses 30-min gap; Spotify may use longer), document it, and **don't change it mid-experiment** — metric interpretation flips.

---

## 8.3 Label generation — graded positives

For the ranker, derive a **scalar reward** per impression:

```
reward(impression, downstream_events) =
    0                                           if no click
    0.1                                         if card-expand only
    0.5                                         if play < 30 s then bail  (weak or negative)
    1.0                                         if play 30 s..50% runtime
    2.0                                         if play 50..90% runtime
    3.0                                         if play ≥ 90% runtime (complete)
  − 5.0                                         if thumbs-down
  + 2.0                                         if thumbs-up (additive)
  + 1.0                                         if added to list
```

Numbers are illustrative; the exact weights come from correlation to retention (calibrated, not assumed). Measure reward-to-retention correlation on historical data; update quarterly.

**For multi-task DNNs** (P(click), P(play), P(complete), etc.), separate boolean labels per head:
- click_label = 1 if clicked
- play_label = 1 if play ≥ 30 s
- complete_label = 1 if play ≥ 90% runtime
- thumbsdown_label = 1 if explicit thumbs-down

Train heads independently with their own masking (if the user didn't click, play_label is masked, not zero — because "no play" given "no click" carries no information about play propensity).

---

## 8.4 Skip / negative labels

More subtle than search.

**True negatives:**
- Impressions **above** a clicked position that were not clicked. User saw them, scrolled past.
- Impressions with ≥ 5 seconds visible dwell, no click. Considered and rejected.
- Thumbs-down. Hard negative.
- Play < 30 s and back. Rejected after sample.

**Not negatives:**
- Impressions below the last clicked position — user never saw them.
- Items in candidate pool that weren't shown — unknown response.

**Random negatives** from catalog sampling — useful for contrastive training of two-tower. Mix with true skip negatives to avoid distribution-bias toward shown items.

---

## 8.5 Position bias — different shape

In search, position bias is a single-axis (rank 1..20) effect. In recs:
- **Vertical position** (which shelf) — shelf 1 gets more attention than shelf 10.
- **Horizontal position** (within-shelf) — item 1 in shelf gets more attention than item 20.
- **Page position** (above vs. below fold) — biggest effect. Below-fold items have near-zero exposure unless user scrolls.

Propensity model must include all three. Measured via **randomization experiments** — periodically randomize shelf order and within-shelf item order for 0.1% of traffic; measure engagement by position.

Shelf-level propensity decays steeply: shelf 1 >> shelf 2 > shelf 5 >> shelf 20. Within-shelf propensity also decays but flatter.

---

## 8.6 Delayed labels

- Impression fires immediately.
- Click fires within seconds.
- Play-start fires within seconds.
- Play-complete fires at play-end, which is **hours** (movies), **tens of hours** (series binge) later.
- Thumbs-down is often days later.
- Retention label is **30 days** later.

Implications:
- Training data for a "complete" label has a minimum 3h wait; for thumbs and comments, 48h wait.
- Incremental training can use "click" and "play-30s" labels with < 1h lag, but "complete" and "thumbs" only with longer lag.
- A daily training pipeline uses a 48h label-cutoff to ensure label completeness.

Practical: train per-head models with per-head label availability windows. Don't wait for the slowest label across all heads.

---

## 8.7 Feedback loop hygiene

The ranker's recommendations shape the data that trains its successor. Major recs failure mode:

- Ranker favors genre X today.
- User interacts more with genre X (because they're shown it).
- Tomorrow's training sees genre X as even more engaging.
- Ranker amplifies genre X.
- Eventually, ranker produces homepage of genre X only.

Mitigations:
- **IPS-weighted training** using propensity from randomization experiments.
- **Exploration** (5–10% of slots, see file 9 for budget).
- **Train on union of variant data** — include data from A/B variants, not just production, so training sees decisions outside the current policy.
- **Monitor effective catalog size** — if it shrinks, the loop is closing.

---

## 8.8 Sampling at the training pipeline

1.8 trillion impression-days/year is too much to train on directly. Sampling strategies:

- **Positive-biased sampling:** oversample sessions with plays, thumbs, completes. Re-weight during loss.
- **Per-user cap:** max N impressions/profile/day to prevent super-users (1% of profiles generate 30% of impressions) from dominating.
- **Strata-balanced:** equal representation per country, profile age bucket, device.

Typical sampled training dataset for weekly refresh: 2–5B rows.

---

## 8.9 Quality monitoring

- **Event integrity.** Per SERP, do impressions sum to expected? Are click events keyed to visible impressions?
- **Label coverage per head.** Per day, fraction of impressions with complete label determination (past the label window).
- **Reward distribution.** Histogram daily; alert on step changes.
- **Propensity curve stability.** Weekly; alerts on shape change.

---

## 8.10 Privacy & retention

- Retention: hot training 12 months; cold 7 years for audit; PII pseudonymized.
- GDPR right-to-erasure: propagate through training datasets, feature store partitions, user embedding store. 30-day SLA.
- **Sensitive content categories.** Health, politics, sexuality — separate retention and access policies for engagement data on these categories. Legal may require you *not* to personalize on these signals in certain regions.

---

## 8.11 What to say to demonstrate Staff-level on data & labels

- "Labels are graded, not boolean. Reward function is measured-correlated to retention, not assumed."
- "Skip negatives are derived from visible-above-clicked, not just 'shown.' Without viewport telemetry, position-bias correction is guesswork."
- "Delayed labels means per-head label windows. Train on clicks daily, on completes with 48h lag, on thumbs with 72h."
- "Feedback loops close quickly. Exploration + IPS training + effective-catalog-size monitoring are the countermeasures."
- "Randomization experiments on 0.1% of traffic quarterly — shelf order and within-shelf order — for propensity estimation. Without this, all our offline evals are lying."
