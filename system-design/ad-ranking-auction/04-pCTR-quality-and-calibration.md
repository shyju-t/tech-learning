# 04 — pCTR, Quality, and Calibration

The model layer in ads has the same multi-stage shape as organic ranking, but **calibration is the central safety property** — the entire auction depends on probabilities being accurate, not just well-ordered. This file is dominated by calibration concerns.

---

## 4.1 What we predict

Per (query, ad) candidate, in the L3 model:
- **pCTR**: P(click | ad shown to user with this query/context).
- **pCVR**: P(conversion | click). Critical for tCPA bidding.
- **pConv**: P(conversion | impression) = pCTR × pCVR. Used for tROAS.
- **value**: E[conversion value | conversion]. Used for tROAS / value-based bidding.
- **quality_score components**: ad relevance, landing page experience, expected user satisfaction.

These feed:
- Auction scoring (`bid × pCTR × quality_score`).
- Bid resolution (`tCPA × pCVR`).
- Calibration eval.
- Advertiser-facing forecasting tools.

---

## 4.2 Why calibration matters here

In organic ranking, model output rank order matters; absolute probabilities are mostly used internally. In ads:

- A 2× over-prediction of pCTR on advertiser X means X's ad is over-ranked. X wins more auctions and pays more — for clicks they wouldn't actually receive. Their CPA blows up. They reduce budget. Platform loses long-term revenue.
- A 2× under-prediction → X loses auctions, doesn't pay. Platform under-monetizes.
- Per-segment calibration matters: well-calibrated overall but mis-calibrated for "video ads on mobile" → systematic distortion in that segment.

**Calibration is the property that makes the auction function.** Treat it as a constraint on every model release.

---

## 4.3 Multi-stage architecture

L1 (retrieval): see file 3.

**L2 (lightweight ranker):**
- GBDT (LightGBM), ~200 trees.
- ~80 features.
- Cuts 1000 → 200 candidates.
- Predicts pCTR (and rough pCVR if needed).
- Per-candidate ~10 µs.

**L3 (heavy ranker):**
- Multi-task DNN — predicts pCTR, pCVR, expected conversion value simultaneously.
- ~30M params, INT8 quantized.
- ~200 candidates batched, ~400 µs per candidate.
- Includes user history sequence, query embedding, ad creative embedding.

The auction wants only ~5 winners; why predict on 200? Because the auction's pricing depends on the runner-up scores — even ads that don't win shape the prices. Need accurate scores for top ~20 minimum.

---

## 4.4 Feature taxonomy

| Category | Examples | Source |
|----------|----------|--------|
| Query × ad text | query-keyword match score, query-creative similarity | Real-time |
| Embeddings | query embedding, creative embedding, user embedding | Embeddings service |
| Ad intrinsic | creative type (text/image/video), creative age, ad-group quality | Catalog |
| Advertiser features | advertiser tenure, historical CTR, vertical (e-commerce, finance, etc.) | Batch |
| Historical performance | this ad's 7-day CTR, this ad's 30-day CVR | Batch + streaming |
| Ad×Context | this ad's CTR for this query category, ad's CTR for this device | Batch |
| User features | user 30-day click history, user purchase history, demographic where allowed | Personalization |
| Context | device, hour, location specificity | Request |
| Quality | landing page load speed, mobile-friendliness, ad-text spam-y-ness | Quality service |
| Segmentation flags | smart-bid type (manual / tCPA / tROAS), match type | Targeting |

~150–200 features for L3.

---

## 4.5 The quality_score component

Quality_score is a separate sub-model (sometimes a separate model entirely) producing a quality multiplier. Components:
- **Ad relevance**: query-ad text similarity, embedding sim.
- **Landing page experience**: page-load speed, mobile-friendliness, page content relevance.
- **Expected user satisfaction**: post-click bounce rate, time-on-site, return-to-search rate.
- **Creative quality**: image quality, text quality, spam-iness.

Often presented to advertisers as a 1–10 score per keyword. Drives the auction:
- High quality = lower CPC for the same position (rewards good advertisers).
- Low quality = blocked from top positions even with high bids.

This is the user-protection mechanism inside the auction. Without it, monopolizers with deep pockets dominate.

---

## 4.6 Calibration techniques

### Post-hoc calibration

- **Isotonic regression**: fit a monotone mapping from raw scores to calibrated probabilities, on held-out recent data.
- **Platt scaling**: sigmoid fit; lower-capacity, more stable on small data.
- Refit **daily** on rolling 24-hour data; refresh on serving via versioned calibrator artifacts.

### Per-segment calibration

Aggregate ECE hides per-segment failures:
- By advertiser size (large vs. SMB).
- By ad format (text vs. image vs. video).
- By query category.
- By geo.
- By device.
- By smart-bid type.

Calibrate **separately per segment** when divergences are detected. Stack calibrators (global + per-segment correction).

### Recalibration alerts

Continuous monitoring:
- Daily ECE per segment.
- Realized vs. predicted CTR/CVR per segment.
- Alert if any segment > 2% ECE for 24 h.
- Auto-trigger re-fit; if re-fit doesn't recover, escalate to model retrain.

---

## 4.7 Model retraining cadence

- L2 GBDT: daily retrain on rolling 28-day data.
- L3 DNN: weekly full retrain + daily warm-start fine-tune.
- Quality_score sub-models: weekly to monthly.
- Calibrator: daily.

Why so frequent: ad market shifts daily — new advertisers, new campaigns, query distribution shifts. Stale ranker = miscalibrated ranker = auction distortion.

---

## 4.8 Cold ads and cold queries

**Cold ad** (new campaign, no historical CTR):
- Use content-based features only (creative embedding, advertiser-vertical, ad-text quality).
- Apply a "cold ad" prior: assume CTR ≈ category mean. Discount confidence.
- **Exploration boost**: small participation rate boost for first ~1000 impressions to gather signal. Necessary because without exposure, no signal accumulates.

**Cold query** (rare query, never seen):
- Pure content-features dominate.
- Embedding-based broad match becomes critical (file 3).
- Predicted CTR has wider confidence interval; auction is conservative.

---

## 4.9 Calibration drift after model retrain

Common failure mode:
- Retrain produces fundamentally re-shaped score distribution.
- Calibrator from yesterday no longer applies.
- Auction prices spike or collapse for hours until calibrator catches up.

Mitigations:
- Refit calibrator immediately after retrain, in the model release pipeline.
- Calibrator versioned alongside model in registry — always shipped together.
- Shadow-eval calibration before promoting model.

This ties model versioning + calibration into a tight coupled artifact (see file `../ecommerce-search-ranking/06-ml-platform-versioning.md` for the registry mechanics; here, calibrator is a first-class artifact, not metadata).

---

## 4.10 Multi-task DNN structure

```
 ┌─────────────────────────────────────┐
 │ dense (query-ad, history, context)  │
 │ query embedding                     │
 │ creative embedding                  │
 │ user history sequence (transformer) │
 └────────────────┬────────────────────┘
                  │
            shared trunk
                  │
   ┌──────────┬───┴────────┬──────────────┐
   ▼          ▼            ▼              ▼
 pCTR       pCVR    E[conv_value]   ad_quality_subscore
 head       head        head            head
```

- INT8 quantized.
- Calibration head per output, applied post-network (not part of trained graph).
- Per-head loss: cross-entropy for pCTR/pCVR, regression for value.
- Weighted multi-task loss; pCTR head gets heaviest weight (most critical for auction).

---

## 4.11 Adversarial considerations

Advertisers reverse-engineer scoring:
- Try to inflate quality_score (better landing pages, copy with platform-friendly keywords).
- Test ad creative to discover what the model rewards.
- Manipulate post-click metrics (bots producing long dwell to inflate quality).

Defenses:
- Quality model uses cross-features that are hard to game (combinations of signals).
- Bot detection on post-click metrics.
- Periodic feature audits; if a feature becomes gamable, deprecate or transform.

---

## 4.12 What to say to demonstrate Staff-level on pCTR / calibration

- "Calibration is the constraint, not a metric. Per-segment ECE under 2%; per-segment alerts; calibrator versioned with model."
- "Multi-task DNN with separate heads for pCTR, pCVR, value, quality. Calibration applied post-network per head."
- "Daily L2 retrain, weekly L3 full + daily warm-start. Faster cadence than organic — ad market shifts faster."
- "Cold ads have a budgeted exploration boost so we can learn — without it, no signal accumulates and the model is permanently uncertain."
- "Calibrator refit on every model release, in the pipeline. Drift is the silent killer otherwise."
