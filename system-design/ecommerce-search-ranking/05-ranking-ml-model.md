# 05 — Ranking ML Model (L2 + L3)

The ranker is the visible part of the system, but "what's the model?" is only the surface answer. This file covers objective, feature taxonomy, model topology, calibration, multi-objective tradeoffs, and how the model interacts with the rest of the stack (retrieval bias, exploration, safety).

**Prerequisites:** `04-retrieval-candidate-generation.md` (produces the 1000 candidates we rank); `00-foundations-and-glossary.md` for acronyms (GBDT = gradient-boosted decision trees; LambdaMART = LambdaRank loss + boosted trees; DNN = deep neural network; etc.); `11-models-landscape.md` §11.2 for the full ranking-model family and alternatives.

---

## 5.1 What are we predicting?

Tempting answer: "P(click)." Wrong. CTR-only rankers lead to clickbait: cheap-looking titles, misleading thumbnails, huge CTR, poor conversion, refunds, bad seller outcomes.

Correct framing — predict a **composite utility**:

```
utility(listing | query, user, context)
  = w_click  · P(click)
  + w_buy    · P(click) · P(purchase | click)
  + w_gmb    · E[price | purchase]
  − w_return · P(click) · P(return | purchase)
  − w_risk   · P(complaint | purchase)
  + w_supply · supply_health_bonus(seller)
```

The weights are **learned over time** from the north-star objective (long-term GMB) via counterfactual offline eval plus A/B-tested tuning. They are *not* magic numbers — they get their own release cadence.

Staff move: say "I'd train separate heads for each sub-probability in a multi-task DNN, not a single scalar output. It makes calibration debuggable and gives the experimentation team a lever they understand."

---

## 5.2 Feature taxonomy

Ground the interviewer in a concrete list. Don't say "all the features." Name ~8 categories:

| Category | Examples | Dimensionality | Source |
|----------|----------|----------------|--------|
| Query-document text match | BM25(title), BM25(desc), exact-brand flag, phrase match | ~15 | Retrieval engine |
| Dense semantic match | query-listing embedding cosine, title embedding cosine, image embedding cosine | ~5 | Embedding service |
| Listing intrinsic | price, price-vs-median-for-query, quantity, condition, handling-time, photos-count, title-length | ~20 | Listing feature store |
| Historical listing behavior | 7/30-day CTR, CVR, impression count, watch count, views-per-impression | ~15 | Analytics feature store |
| Seller quality | DSR, defect rate, top-rated-seller flag, tenure, return rate, feedback score | ~12 | Seller service |
| User personalization | user embedding, last-N-viewed embeddings, category affinity vector, price-band preference, purchase recency by category | ~50 | Personalization service |
| Query intent | predicted category distribution, query embedding, query popularity bucket, specificity score | ~10 | Query Service |
| Context | device type, geo, time-of-day, is-weekend, site (MegaMart.com vs .de), session-length-so-far, is-cold-start | ~8 | Request context |

Order of magnitude: **150–250 dense features**, plus large embedding inputs. That's the right size. 1000+ features is a smell — means you have duplicates and unclear ownership.

---

## 5.3 Two-stage model topology

### What the cascade actually produces — precise version

The shorthand "L2: 1000 → 500; L3: 500 → 100" is widely used but misleading when you reason about pagination, re-rank, or the session cache. The precise picture:

- **L1 retrieval** returns 1000 candidates (all pass hard filters).
- **L2 scores all 1000.** Each gets an L2 score. The top 500 by L2 score are *flagged* as L3 candidates. The bottom 500 retain their L2 score and are kept in the session cache.
- **L3 scores all 500 flagged candidates.** Each gets multi-head probabilities (click, purchase, return, complaint) combined into a utility score. All 500 are scored — not just the top 100.
- **Re-rank** operates on all 500 L3-scored items, producing a reordered 500.
- **Page composer** selects positions `(N-1)*48 + 1` through `N*48` of the re-ranked 500 for page N, injecting promoted ads.

Pagination naturally flows from this:
- Pages 1–10 (positions 1–480) served from the 500 re-ranked L3-scored items. Full quality.
- Pages 11–20 (positions 481–960) served from the 500 L2-only-scored items. Degraded quality, no re-rank.
- Beyond page 20: re-retrieval required (covered in `04-retrieval-candidate-generation.md` §4.8).

Nothing is discarded at each stage; what changes is which listings the next stage invests scoring effort on.

### L2 — lightweight ranker (CPU, ~10 µs/listing)

**Model:** Gradient-boosted decision trees (LightGBM or XGBoost), 200–300 trees, depth 6–8, LambdaRank objective.

**Why GBDT here:**
- Sub-10 µs latency per listing; scoring 1000 candidates in ~10 ms fits the budget.
- Handles mixed-type tabular features natively, no embedding lookup, no GPU.
- Interpretable (feature importance, SHAP values) — the relevance team can debug it.
- Cheap to retrain (minutes on 100M samples).

**Inputs:** ~80 hand-crafted tabular features (BM25 score from L1, embedding cosine similarity, price vs. category median, seller DSR, seller defect rate, historical CTR at 7/30 days, condition, shipping-time, listing-age).

**Output:** one calibrated score per candidate. The top 500 by L2 score are flagged for L3 scoring; all 1000 retain their L2 score for the session cache.

**Objective:** pairwise **LambdaRank**, labels derived from click/purchase (see `08-data-logging-pipeline.md` for label generation). Optimize NDCG@10.

**Why not a DNN at L2:** a DNN at L2 would cost 50–100 µs/candidate × 1000 candidates = 50–100 ms, blowing the L2 budget. The point of L2 is cheap triage before the expensive L3 pass. Invest DNN compute only where it matters — after triage.

### L3 — heavy ranker (GPU, ~500 µs/listing batched)

**Model:** a multi-task DNN, structure roughly:

```
  ┌────────────────────────────────────────┐
  │ dense features (150)  ──▶ MLP block    │
  │ query embedding       ──▶ MLP block    │
  │ listing embedding     ──▶ MLP block    │
  │ image embedding       ──▶ MLP block    │
  │ user-history seq (N=50)                │
  │   ──▶ transformer encoder (2 layers)   │
  │   ──▶ pooled user vector               │
  └─────────────────┬──────────────────────┘
                    │
                concat + cross-features
                    │
          ┌─────────┼─────────┬──────────┐
          ▼         ▼         ▼          ▼
       P(click)  P(buy|ck) P(return)  P(complaint)
         head     head       head        head
                    │
                    ▼
            utility = w_click × P(click)
                    + w_buy   × P(click) × P(buy|ck) × price
                    − w_ret   × P(click) × P(buy|ck) × P(return) × price
                    − w_cmp   × P(click) × P(buy|ck) × P(complaint) × cost
```

- ~50–100M parameters. INT8 quantized for serving.
- User-history as a sequence encoder gives you sequential personalization without an explicit "did they view X" feature for every X.
- Multi-task: trained jointly on all four heads with weighted losses. Regularizes the shared trunk, saves serving cost (one forward pass produces all heads).

**Inputs:** the 500 L2-flagged candidates, each with full feature vector (~200 features), query embedding, listing embedding, image embedding, user-history sequence.

**Outputs:** for each of the 500 candidates, calibrated probabilities per head + the combined utility score. **All 500 get scored, not just the top 100.**

**Serving:** TensorRT or ONNX Runtime on GPU. Batch 500 candidates per query. At ~500 µs/listing amortized across the batch, ~50 ms per query on one GPU. Capacity planning in `09-scalability-reliability.md` §9.4.

**What L3 does NOT do:**
- Filter out any listings (even very low scores stay — re-rank sees them all, session cache holds them).
- Re-score the 500 candidates L2 ranked below its top 500 (those kept L2 scores only).
- Apply business rules or diversity (re-rank's job).
- Inject promoted ads (page composer's job).

**Alternatives to have named, and why you rejected them:**
- **Cross-encoder transformer over (query, title).** BERT-style — high quality, but 5+ ms/listing. Blows the budget on 500 candidates. Viable only as a re-rank re-scorer over top ~20 items; see §5.12 below.
- **LLM-based reranker.** Latency and cost prohibitive at SERP scale. Useful for offline label generation and evaluation, not online serving.
- **Pure two-tower at L3.** Skip — you already used it at retrieval. L3's value is cross-features between query and listing, which two-towers structurally cannot express (each tower only sees one side of the pair).

---

## 5.4 Listing-vs-product duality (MegaMart-specific)

Cross-listing aggregation matters. Two sellers listing the same ePID — same GTIN, same product — should be compared on seller/price/shipping, not title re-ranked like they're different items.

Approach:
1. **Cluster at retrieval.** Collapse listings sharing an ePID into a product group; pick one "representative" via a lightweight seller-score × price-competitiveness function to send forward.
2. **Rank the representative + keep alternatives for the detail page.** The SERP shows one listing per product in tight-catalog categories (electronics, media), with a "from X sellers" affordance.
3. **In long-tail categories (collectibles, motors) don't cluster.** Each listing is its own universe.

Category-conditional behavior needs to be explicit — store a per-category "catalog-tightness" signal, drive clustering from it. This is a robustness knob, not a hardcode.

---

## 5.5 Calibration

CTR model outputs must be **calibrated probabilities** if you're going to combine them with conversion probabilities and revenue in a utility function. If the click head outputs 0.8 but real CTR at that bucket is 0.4, your utility math is garbage.

Standard approach:
- Train with logistic loss / cross-entropy; the output is already probability-shaped.
- Apply **isotonic regression** or **Platt scaling** as a post-hoc calibration layer, refit daily on recent held-out data.
- Monitor **ECE (Expected Calibration Error)** and **reliability diagrams** per model version. If ECE > 2% in production, refit calibrator before shipping.

Common trap: after a big model change, raw scores are in a different scale. Rankers are order-invariant, so offline NDCG doesn't catch it, but downstream blending (promoted ads injection uses probability × bid) silently breaks. Calibration is a *platform* concern, not a model concern.

---

## 5.6 Multi-objective and the Pareto frontier

You cannot maximize CTR, conversion, return-rate-reduction, and seller fairness simultaneously. Tradeoffs:

- **CTR vs long-term GMB.** CTR maximizer picks shiny-cheap listings. Long-term GMB penalizes listings with high return rate. Bias the model toward conversion × price with return-rate regularizer.
- **Personalization vs discovery.** Heavy personalization can trap users in their own history; add an exploration bonus for unseen categories (see `10-tradeoffs-and-deep-dives.md`).
- **Buyer utility vs seller fairness.** See fairness section below.

Ship the utility function as a *config*, not baked into the model. The model produces calibrated sub-probabilities; the blender computes utility. That lets experimentation iterate on weights without retraining the model.

---

## 5.7 Seller fairness / exposure

MegaMart is a two-sided marketplace. A ranker that only maximizes buyer utility starves new sellers and small sellers → supply drops → buyers churn. This is not speculation; it's been published on by ops research at several marketplaces.

Two levers:
1. **Exposure floor.** In each SERP, guarantee some fraction (say 10–15%) of top-20 impressions to listings that have never been shown for this query before, or to sellers with < 30 lifetime impressions on this query. Implemented at re-rank, not in the ranker.
2. **Fairness-aware training.** Add a regularization term that penalizes concentration — e.g., penalize if seller-id features dominate the utility contribution. Or train with a **re-weighted** loss where underrepresented sellers' positive labels count more.

Either approach is fine; the Staff signal is that **you named it unprompted** and treated it as a constraint, not an afterthought.

---

## 5.8 Cold start

**Cold listing** (new, no historical engagement features):
- Default historical features to the category-level average.
- Give a short exploration boost (~2 weeks) so the ranker can accumulate signal.
- Rely more heavily on content features (text + image embedding).

**Cold user** (logged-out or no history):
- Zero the user-sequence encoder; provide a "cold" flag so the model learns to route to context (query + geo) only.
- Use device-level aggregate features (e.g., anonymous browsing cluster) as a weak personalization signal — respecting privacy policies.

**Cold query** (unseen in training):
- Query embedding + category-level behavior features carry the load.
- At fusion time, boost ANN contribution for tail queries (see `04-retrieval-candidate-generation.md`).

Cold-start is ~40% of sessions on MegaMart. It is the rule, not an edge case. Design accordingly.

---

## 5.9 Training data & labels

Teased here, detailed in `08-data-logging-pipeline.md`. The short version:

- Positives: purchases (strong), add-to-cart/watch (medium), clicks (weak).
- Negatives: impressions above the click position that were not clicked (skip signal).
- Position bias: severe — listing at position 1 gets 5–10× the CTR of position 10 regardless of relevance. Use **inverse propensity scoring** or a **position feature** at training that is set to a constant (e.g., 0) at inference.

Training cadence:
- **L2 GBDT:** daily retraining on rolling 28-day window. Deploy 2× per week.
- **L3 DNN:** weekly full retrain, daily warm-start fine-tune on the last 7 days. Deploy weekly (behind shadow → canary).

Data volume for weekly DNN retrain: ~60 TB of raw events, ~5 TB after feature hydration and sampling, ~2B training rows. Trains on a multi-GPU cluster in ~8–12 hours.

---

## 5.10 Robustness concerns (call these out)

- **Distribution shift.** Holiday season changes intent distribution overnight. Monitor feature distributions (PSI / KL divergence) per day; alert on > 0.2 shift.
- **Adversarial listings.** Sellers reverse-engineer the model. Title stuffing, category hopping, fake sold counts (via cycle buying). Make features that are hard to spoof — cross-features, velocity features, graph features (seller-to-buyer network patterns).
- **Feature outages.** The personalization feature store goes down. Don't fail — serve a fallback "no personalization" score. Model must be trained to tolerate missing features (random masking during training).
- **Silent label corruption.** If the click logger drops 5% of events, the model learns a biased view. Continuous label-integrity checks — sanity-check daily counts, session coherence.

---

## 5.11 What to say to show Staff-level on ranking

- "Single-scalar utility, with weights configured by experiments, multi-task model underneath. Keeps the experimentation surface clean."
- "I want the model trained to handle missing features. Feature store outages happen; a brittle ranker will take ranking down during a feature-store incident."
- "Fairness goes in the blender, not the loss, unless I see evidence the Pareto ceiling is limiting — loss-level fairness is harder to A/B."
- "The L2 → L3 handoff is a recall check too. If L2 is dropping relevant listings from the top-500, L3 can't recover; I'd alarm on L2-recall@500 against purchases."
- "L3 scores all 500 candidates, not just the top 100. The 'top 100' is a rendering decision; the full 500 L3-scored set feeds re-rank and populates pagination cache."

---

## 5.12 The ranking-to-re-rank boundary

A clean mental model for where L3 stops and re-rank begins.

### What L3 outputs (and what it does not)

L3 outputs **calibrated per-head probabilities and a utility score for every one of its 500 input candidates**. Specifically, for each candidate it produces:

- P(click) — calibrated click probability for this user, query, context.
- P(purchase | click) — conditional conversion probability.
- P(return | purchase) — probability of post-purchase return.
- P(complaint | purchase) — probability of a dissatisfaction event.
- The combined utility score, computed from the heads via the configured weight vector.

Explicitly **not** outputs of L3:
- A "top 100" shortlist.
- A filtered set.
- A reordered set accounting for diversity, seller caps, or session stickiness.
- Ad slots or promoted-listing injection.

### What re-rank receives and does

Re-rank receives all 500 L3-scored candidates along with the full feature context. It performs:

1. **Diversity perturbation** — MMR (λ ≈ 0.8) reorders based on L3 relevance × dissimilarity to already-picked items.
2. **Seller-diversity caps** — "no more than N per seller in top K" constraints.
3. **Session stickiness** — tiebreaker to prior session's order when L3 scores are close.
4. **Soft-policy down-weights** — T&S risk score, low-trust seller demotion. Distinct from hard filters, which already ran at retrieval.
5. **Session-seen / 24-hour dedup** — removes listings already shown to this user recently.

Output: the same 500 (minus any session-seen dedup removals, typically ≤ 5 items), re-ordered.

### Why L3 relevance survives re-rank

Re-rank is a **perturbation** of L3 order, not a replacement. With λ=0.8 MMR and bounded seller caps, final order retains ~85% Kendall-tau agreement with pure L3 order. L3's relevance is the skeleton; re-rank adds constraints and session-level objectives that L3 can't see per-item.

The measurement discipline: compute NDCG on the final re-ranked order, not L3 order. If the drop from pure-L3 NDCG exceeds a few percent, re-rank is over-correcting. Typical production drop: 2–5% NDCG, bought back (and more) in session-level engagement and marketplace-health metrics.

### Optional: a heavy re-rank re-scorer (cross-encoder or LLM)

Some production systems add an optional final ML pass on the **top 20 only** — a distilled BERT cross-encoder (~5 ms per pair × 20 = 100 ms budget, page-1 only), or an LLM-based re-scorer. Placement: between re-rank's business-rule output and the page composer.

```
L3 scores all 500
    ↓
Business-rule re-rank on all 500 (MMR, seller caps, stickiness)
    ↓
Optional heavy re-scorer on top 20 only (cross-encoder or LLM) — page 1 only
    ↓
Page composer (promoted-ad injection, pagination slice)
```

This is the exception where "top N" genuinely enters the pipeline. It's a separate layer from the business-rule re-rank; two distinct components often conflated under the word "re-rank."

Cost-benefit is borderline for most commerce search systems today. Cross-encoders buy 1–3% NDCG@10 on page 1; an LLM buys maybe another 1–2% at ~10× the cost. Most production stacks don't ship a heavy re-scorer until their L3 + business re-rank has saturated.

### Alarms at this boundary

What to monitor so you catch bugs at the L3/re-rank seam:

- **Kendall-tau(L3 order, final order)** per segment. Drop below 0.7 means re-rank is too aggressive.
- **NDCG on re-ranked order vs NDCG on pure-L3 order.** Expected drop 2–5%; larger is a red flag.
- **Per-feature score contribution**, segment-sliced. A sudden drop in L3 P(purchase|click) contribution to the final score often means re-rank config is over-weighting diversity.
- **MMR trigger rate** — what fraction of positions change due to MMR. Typical 10–20%; spikes indicate diversity parameter drift.
- **Session-seen dedup hit rate** — should be near-zero on fresh sessions, rising with session depth.
