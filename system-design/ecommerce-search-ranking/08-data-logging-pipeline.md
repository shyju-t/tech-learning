# 08 — Data Logging & Label Pipeline

The ranker is only as good as the labels it trains on. Most failures attributed to "the model" are upstream — bad labels, biased sampling, or a clickstream that silently drops 5% of events on Tuesdays. This file covers the data pipeline as core infrastructure: what you log, how you turn raw events into labels, and how to correct for the systematic biases that would otherwise poison training.

**Prerequisites:** `00-foundations-and-glossary.md` for acronyms (CDC = change data capture; IPS = inverse propensity scoring; ECE = expected calibration error). Derivations for data-volume numbers are in `00` §0.4 Derivation 5.

---

## 8.1 What we log

Per search session:

```
search_event {
  request_id: uuid
  user_id: anon-id | logged-in-id
  session_id: uuid
  device, geo, site, locale
  query_raw, query_corrected, query_embedding_id
  query_understanding {
    spell_corrected: bool
    category_distribution: [(cat_id, prob)...]
    intent_flags: [...]
  }
  variant_assignments: [(experiment_id, variant_id)...]
  model_versions_used: { l2, l3, calibrator, query_embedder, listing_embedder }
  feature_schema_versions: { l2, l3 }
  timestamp_ms
  serp_id: uuid                    # ties impressions and clicks to one SERP
}
```

Per impression (one per listing shown — typically 30–60 per SERP because of pagination/scroll):

```
impression_event {
  request_id, serp_id
  listing_id, seller_id, ePID
  position: int                    # 1-based, top-to-bottom
  page: int                        # 1, 2, 3...
  visible: bool                    # rendered above fold? observed via viewport telemetry
  visible_dwell_ms: int
  l2_score, l3_score, utility_score
  features_logged: bool            # 1% sampling for full feature vector
  features: optional[map]          # if sampled
  timestamp_ms
}
```

Per interaction:

```
interaction_event {
  request_id, serp_id, listing_id, position
  type: click | watch | add_to_cart | bid | best_offer | buy_it_now | view_seller
  dwell_after_ms: int              # time on PDP before back-to-SERP
  result: purchase | abandon | timeout
  timestamp_ms
}
```

Per outcome (delayed):

```
purchase_event {
  request_id?      # back-attributed to last SERP click within 14 days
  listing_id, buyer_id
  gmb, fees
  timestamp_ms
}

return_event { ... }
complaint_event { ... }
```

The non-obvious bits the interviewer will probe:
- **`serp_id`** lets you reconstruct the entire shown page from impression rows. Critical for label generation (see §7.4).
- **`visible` and `visible_dwell_ms`** come from in-page viewport telemetry. Without these, position-bias correction is fantasy — a listing at position 30 wasn't "skipped," it wasn't seen.
- **`features_logged: bool`** plus optional features. 100% feature logging is too expensive (multi-petabyte/day). Sample 1% but log every feature — used for debugging, calibration evaluation, and fairness audits.
- **Model versions on every impression.** Without these, you can't retroactively segment metrics by model.

---

## 8.2 The pipeline

```
client / serving fleet
        │
        ▼ (fire-and-forget UDP-style or async HTTP)
   logging agent (sidecar)
        │
        ▼
   Kafka (multi-region, replicated)
        │
        ├─▶ realtime stream (Flink)
        │     └─▶ online aggregates (last-hour CTR, sliding window)
        │     └─▶ guardrail alerts (latency, error rate per variant)
        │
        ├─▶ batch (Spark, hourly)
        │     └─▶ data lake (Iceberg / Delta on S3)
        │     └─▶ deduplication, schema validation
        │     └─▶ partition by (date, country, surface)
        │
        └─▶ experimentation pipeline (daily)
              └─▶ per-variant rollups → stats engine
```

### Why this shape

- **Asynchronous logging from serving.** Do not block the SERP response on log writes. Drop on the floor before you add latency to the user.
- **Kafka as the bus.** Decouples producers (serving) from many independent consumers. Standard.
- **Iceberg/Delta on S3.** Schema-on-write, time-travel, idempotent partition rewrites. Critical when you find a logging bug and need to backfill.
- **Hourly Spark for batch is the sweet spot.** Sub-hourly is real-time territory and 5× more expensive; daily is too slow for experimentation iteration.

### Cost back-of-envelope

- 4B searches/day × 30 impressions = 120B impression rows/day.
- ~400 bytes raw → 48 TB/day raw → ~12 TB/day after compression (Parquet + Snappy).
- 1-year retention hot, 7-year cold (legal/audit) → ~4.5 PB hot + ~30 PB cold.
- Kafka: 48 TB/day raw events → ~2 GB/sec sustained throughput. Multi-cluster.

These numbers sound big until you note this is 10s of millions of dollars/year of infrastructure — entirely justified by a ranker change worth single-digit % of GMB.

---

## 8.3 Logging integrity — where it usually breaks

This is where Senior candidates wave hands and Staff candidates have war stories.

**Drop rate.** Async logging means some events go missing. SLO: ≤ 0.1% drop end-to-end. Measure via per-SERP completeness audits — every `request_id` should produce N impressions and ≤ N interactions. Daily integrity job that flags `request_id`s with no impressions logged.

**Time skew.** Mobile clients send events with their local clock. Some are 2 hours off. Use server-receive timestamp as ground truth, log client timestamp separately for diagnostics.

**Bot traffic.** 5–20% of search QPS is scrapers, price aggregators, and adversarial sellers. Tag with `is_bot` flag from upstream classifier. Filter from training, keep in serving telemetry.

**Re-impression on scroll.** Listing at position 8 scrolls into view, scrolls out, scrolls back in — log once per SERP, not three times. Dedupe on `(serp_id, listing_id)`.

**Page-vs-impression confusion.** Page 2 of pagination is a *new request_id* (because the user fetched it explicitly), but in infinite scroll it's not. Define this in the spec or downstream metrics will be inconsistent across surfaces.

**Schema drift in feature logs.** Sampled feature logs include feature names + values; if a feature is renamed mid-week, half your samples are missing it. Tie feature logs to `feature_schema_version`; don't allow arbitrary keys.

---

## 8.4 Label generation

This is the most important section in this file. Read it twice.

### Implicit positives

| Signal | Strength | Notes |
|--------|----------|-------|
| Purchase (BIN, won auction, accepted Best Offer) | Strongest | Use as primary positive |
| Bid placed | Strong (auction context) | Counts as engagement; not full purchase |
| Add-to-cart, watch | Medium | Intent without commitment |
| Click + dwell ≥ 30 s | Weak-medium | Good cheap signal; threshold tuned per category |
| Click + dwell < 5 s | **Negative** (pogo-stick) | Clicked, hated it, came back |
| Click + dwell 5–30 s | Weak positive | Engagement without conviction |

A listing labeled positive on click but the user pogos back in 2 seconds is not a positive — it's a *bait*. Labeling pipelines that ignore dwell ship ranker that learns clickbait. This is the most common subtle bug in ranker training.

### Implicit negatives

Three sources, in order of usefulness:

1. **Skip negatives.** Listings shown above the highest clicked position that were *visible* and not clicked. The "visible" qualifier is what makes this trustworthy.
2. **Random unobserved negatives.** Listings sampled randomly from inventory not shown. Cheap, plentiful, but distribution-biased (heavily tail).
3. **In-batch negatives.** Other listings purchased in the same training batch, used as negatives for this query. Standard for contrastive embedding training.

For pointwise/pairwise rankers, mix #1 (true skip negatives) with #2 (random negatives) — the random negatives prevent overfitting to the deployed-ranker's distribution.

---

## 8.5 Position bias correction

The single biggest source of bias in click data. A click at position 1 is mostly "I was at position 1." A click at position 20 is mostly "I really wanted that."

Two correction strategies, both useful:

### Inverse Propensity Scoring (IPS) at training

For each impression, divide its weight by the **propensity** that it was observed (P(examined | position)). Propensity comes from a separate examination model — typically a function of position, page, device.

```
weight_pointwise(impression) = label / propensity(position, device, page)
```

Variance gets nasty if propensities are very small. Apply self-normalized IPS or clip propensities at e.g. 0.05.

### Position as a feature at training, constant at serving

Train the ranker with `position` as a feature; at inference set `position = 0` (or some constant). The model learns "if position were 1, what would CTR be?" Cheap, surprisingly effective. Combine with IPS for the strongest results.

### Estimating propensity

Run a periodic randomization experiment — for 0.1% of traffic, **randomize the top 10 positions** of the SERP. Measure CTR by position on this random slice. That's your propensity curve, no model required. Refresh quarterly (changes with UI updates).

This is the test for whether you've actually run a ranking system in prod: if you talk about position bias *and* explain how you measure propensity, you're at Staff.

---

## 8.6 Counterfactual evaluation

Before A/B-testing a new model, evaluate offline with logged data — but you can't naively replay because the new model would have shown a different SERP, generating different clicks.

**IPS replay:**
- Take a sample of historical search sessions.
- Score the candidates with the new model; produce the new top-10.
- For each new top-10 listing that *was actually shown* in the original SERP, weight its observed click/purchase by `1 / P(shown_under_old_model)`.
- Aggregate weighted purchase rate as a counterfactual estimate of the new model's GMB.

Limitations: high variance, depends on overlap between old and new ranking. Useless when models disagree heavily. Useful as a sanity-check gate ("if the counterfactual estimate is *worse* than baseline, do not even canary").

**Doubly Robust estimators** are the next rung up — combine IPS with a learned reward model, robust to misspecification of either. Worth knowing the term; rarely the bottleneck in practice.

---

## 8.7 Privacy & retention

- **Right to erasure (GDPR Art. 17).** Buyer requests deletion → user-id pseudonymization in 30 days, full removal from training datasets within 30 days. Implementation: training datasets are partitioned by `user_id_hash`; a deletion job rewrites affected partitions.
- **PII minimization.** Don't log raw IPs, raw addresses. Truncate IPs to /24 for analytics. Store user-ids as salted hashes per partition.
- **Retention.** Hot training data 12 months; cold/audit 7 years; PII-bearing fields 25 months max. Configure per-column retention in the data lake.

A throwaway Staff line: *"the deletion pipeline runs against training, evaluation, and feature store partitions; if any one is missed we still have legal exposure."*

---

## 8.8 Quality monitoring

Daily alerts:
- **Volume:** impressions/day, clicks/day, purchases/day. Flag deviations > 3σ from rolling 28-day mean per surface.
- **Position bias drift:** propensity curve recomputed weekly; alert on slope change.
- **Schema integrity:** % of impressions missing required fields.
- **Label sparsity per category:** ranker quality in collectibles depends on having enough purchase events; alert when a category drops below sample threshold.
- **Train/serve feature distribution skew:** PSI between online feature distributions and the latest training set. >0.2 PSI on any feature = investigate before next training cycle.

---

## 8.9 What to say to demonstrate Staff-level on data/labels

- "Click-only labels train clickbait rankers. I weight by dwell and treat pogo-sticks as negatives."
- "Position bias correction needs a measured propensity curve, not a guessed one — I'd run a quarterly position randomization on 0.1% of traffic."
- "Feature logging at 1% sampling is the cost of being able to debug a bad SERP a week later. It is not optional."
- "Counterfactual replay gates promotion — a new model that loses on IPS replay does not get to canary."
- "Right-to-erasure flows through training data, eval data, and feature store partitions on a 30-day SLA. The deletion job is on the on-call runbook."
