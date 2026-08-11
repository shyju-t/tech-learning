# 10 — Tradeoffs & Deep Dives

Curveball questions and their deep answers. In an interview, these are the last 15 minutes. For learning, these are the case studies where the earlier abstractions become concrete.

Each section: the question, a mediocre answer, and the answer that lands. If you're reading this as a reference, each deep-dive section is self-contained — you can drop into any subsection.

---

## 10.1 "How would you handle exploration?"

**Mediocre:** "We'd use epsilon-greedy, randomly show some listings."

**Staff:** Exploration is a cost, not a free lunch. Specific design:

- **Cold-listing slot.** Reserve 1 slot in top-10 for listings with < 50 lifetime impressions in this query-category. Those listings' CTR/conversion feed the next training cycle. Budget: ~1% of top-10 real estate.
- **Thompson sampling for tail listings.** Each tail listing has a beta(α, β) posterior over its CTR; sample a draw; rank by the draw rather than the MLE point estimate. Exploration concentrates where we're uncertain, not where we're confident.
- **Seller-fairness exploration.** Distinct from uncertainty-driven exploration: periodically inject listings from under-represented sellers. This serves marketplace health; it's a policy lever, not a learning lever.

**Cost accounting:** exploration is a few tenths of a percent of GMB continuously given back. That's real money — but without it the ranker ossifies on listings it already knows. I'd measure GMB recovery from the new-listing retrieval set monthly; if new listings aren't generating GMB after 30 days, the exploration budget is wasted and I'd raise it.

The key Staff move: **explicitly budget exploration and measure its return.** Exploration without accounting is a permanent tax.

---

## 10.2 "Seller fairness — how do you prevent rich-get-richer?"

**Mediocre:** "Add a diversity constraint."

**Staff:** Three distinct tools, each solving a different problem:

1. **Exposure floor in re-rank.** Guarantee N% of top-20 impressions go to sellers with < K lifetime impressions on this query. Policy knob, tunable per category (collectibles need more; electronics need less). Implemented in the blender — cheap to A/B.
2. **Fairness-aware loss at training.** Regularize the model so seller-id features don't dominate the utility contribution. Or train with re-weighted positive labels for underrepresented sellers. Harder to A/B cleanly, but eliminates the bias rather than compensating.
3. **Supply-health monitoring as guardrail.** New-listing impression share and seller-exposure Gini in the dashboard. Any experiment that regresses these beyond a threshold is auto-killed regardless of GMB win.

The test of a marketplace ranker is whether the *marketplace* is healthy, not whether one SERP is optimal. I'd choose #1 + #3 first (cheaper, experimentable); fall back to #2 only if Pareto-frontier analysis says re-rank alone can't get the job done.

Related: **shortlisted seller bias**. After a seller becomes top-rated, their conversion rate is inflated by the badge itself. Features should decouple "listing-level quality" from "seller-reputation halo" — otherwise the ranker learns that top-rated sellers' listings are always better, which compounds the rich-get-richer effect.

---

## 10.3 "How do you handle a model that's better offline but worse online?"

**Mediocre:** "We'd debug."

**Staff:** This is a diagnosis tree, in order:

1. **Train-serve skew.** Compare a sample of online feature vectors to their batch-computed counterparts. Diff > ε on any feature means the serving feature was computed differently. Most common root cause.
2. **Position bias miscalibration.** Offline eval uses logged labels with imperfect position-bias correction. Online ranking is different because position bias propagates recursively. Recompute offline with a stricter IPS cap; see if the "win" shrinks.
3. **Distribution shift between training window and online now.** Offline eval window is 28 days old; real-world trends moved. Compute PSI between the online feature distribution today vs. training; if > 0.2 on any key feature, training window is stale.
4. **Calibration broken.** Offline NDCG ignores calibration. Online uses scores × bids (for ads) × weights (for utility). If scores changed scale, downstream is broken even though rankings are fine. Run isotonic recalibration, retest.
5. **Selection bias in offline data.** Offline eval uses logs from the old model's SERP — the new model's ranking is evaluated only on the candidates the old model surfaced. If the new model wants to rank listings the old model never showed, we have zero signal on them. Mitigate with counterfactual-aware evaluation or exploration in the old model.
6. **A positive metric that nobody watches.** Seller-exposure Gini regressed. Promoted revenue dropped. Return rate up. These often aren't in the top-line A/B dashboard but are real negatives.

The Staff signal here is **enumerating the tree**, not just debugging the first hit.

---

## 10.4 "How would you rank auctions vs. Buy-It-Now?"

**Mediocre:** "Treat them the same, or add a feature."

**Staff:** They're different products; treating them the same misses. Two approaches:

- **One model with time-to-end as a feature.** The model learns that a ending-in-2-hours auction has higher click utility than a BIN listing of the same item. Works if you have dense data across the time-remaining distribution. Simple, cheap, has worked at scale.
- **Two models, blended.** Separate heads (or separate models) for auction and BIN, each trained on its own population. At serving, score both, blend via a learned weight or a rule (e.g., auctions get a boost proportional to 1 / hours_remaining).

Risks:
- **Auction sniping incentive.** If the ranker shows auctions ending soon very high, snipers camp them; casual buyers get frustrated. Rank for **browse utility**, not bid-winnability.
- **Auction cold-start.** New auctions have no bids; no historical engagement. Rely on content features + seller features + a "new auction" exploration slot.

I'd start with #1 (one model with time-to-end) + a small re-rank boost for auctions ending within 1 hour. A/B the boost coefficient. Upgrade to #2 only if offline analysis shows the single model has systematic bias against one format.

---

## 10.5 "How would you add image understanding?"

**Mediocre:** "Pass images through a CNN and use the embedding."

**Staff:** Image embeddings are already computed upstream — integration, not training. Decisions:

- **At retrieval (ANN arm).** Query → text → vision-aligned query embedding (CLIP-family model) → ANN over image embeddings. Catches queries like "yellow sweater" where text metadata is poor.
- **At ranking (L3 feature).** Cosine similarity between query embedding and listing's image embedding. Dense feature in the DNN.
- **Listing-level quality.** Image-resolution, presence of watermark, number of images, background-clutter score → features that the ranker learns to value.
- **Visual duplicates.** Image hash (perceptual) used for dedup — same listing photographed by multiple sellers (identical image) is suspicious; flag for fraud.

Separation of concerns: vision team owns the models, we own the integration. Their embedding version gets a version string in our feature schema; their model changes flow through our feature versioning.

Risk: a vision model change will shift all image-similarity features globally. Require the vision team to A/B their changes using *our* experimentation platform when their embeddings affect our ranking — otherwise we get a blind swap.

---

## 10.6 "Query understanding goes wrong — category predictor returns the wrong category. What happens?"

**Staff:** Every downstream decision conditioned on category is now biased:
- Retrieval boost applies to the wrong category → recall drops.
- L2/L3 features conditioned on category (e.g., "price-vs-category-median") are noisy.
- SERP facets shown to the buyer are for the wrong category.

Mitigations, multiple layers deep:
- **Pass distribution, not argmax.** Top 3 categories with probabilities; downstream consumes the distribution. Single wrong prediction doesn't cascade to a wrong boost — it's a softer pull.
- **Confidence-gated behavior.** If category predictor confidence < threshold, don't apply category-boost; fall back to raw BM25/ANN.
- **Self-correction from clicks.** If buyers reformulate or their clicks land heavily outside the predicted category, adjust on subsequent queries in the same session.

The test of a robust system isn't "does it work when everything is right." It's "what do I ship when one component is wrong?" Staff candidates answer that unprompted.

---

## 10.7 "Your top feature is leaking — describe the fix."

Scenario: `listing_7d_cvr` (last 7 days conversion rate for this listing) is computed at training time over a window that overlaps with labels. Model score ≈ actual label. Offline NDCG 0.9+; online is garbage.

**Staff answer:**

1. **Immediate:** roll back the model via registry.
2. **Detection:** retrain without the suspect feature; compare offline NDCG. Huge drop means the feature was carrying the model, confirms suspicion.
3. **Root cause:** point-in-time correctness violated. The 7-day window for training row at time `t` must cover `[t-7, t)`, not `[t, t+7)`. Check the feature definition; check the batch SQL.
4. **Process fix:** add a point-in-time correctness validator to CI for new features. For each new feature, automated test runs it against historical logs with two different evaluation dates; values must be consistent with time-ordering.
5. **Test in shadow first.** No feature ships to training without shadow-running in the feature store for ≥ 7 days, with a diff check against the batch-computed value. Train-serve skew caught upstream.

This kind of bug has been shipped to production at every major commerce company at least once. The Staff move is that you know this failure mode by name and have a process fix, not just a debugging story.

---

## 10.8 "Pipeline is producing training data that's systematically biased. Walk me through the audit."

**Staff:**

- **Session completeness check.** Take 1000 sampled `serp_id`s; verify for each: impression count matches expected, clicks exist if logged, feature-logged rows are readable.
- **Distribution comparison.** Compare feature distributions in training data vs. a fresh random sample from serving logs. Large divergence = sampling bias.
- **Label balance.** Positive/negative ratio per segment; if one category has 100:1 negatives-to-positives, the model will under-learn that category.
- **Position distribution.** Of clicks in training, histogram by position. If P(position=1) seems too high, position bias isn't being corrected well.
- **Time coverage.** Per day in the training window, row count. Missing days = log outage that wasn't backfilled.
- **Variant mix.** If 40% of training data comes from a single experiment's treatment arm, the model learns that treatment's behavior as the default.

Each check is mechanical and automated. Running them by hand during an incident is fine once; after that, they're jobs that run on every training dataset release.

---

## 10.9 "Design for a 10× growth in catalog size."

**Current:** 500M listings, 1.5 TB vectors, 25 shards.

**10×:** 5B listings, 15 TB vectors, need 250 shards.

Issues at 10×:
- **Fan-out scaling.** 250-shard fan-out is untenable; coordinator aggregation alone is expensive and tail latency collapses.
- **Index size per shard.** Keep each shard at ~20M listings; 250 shards with current shape.
- **Query routing.** Broadcast to 250 shards wastes CPU. Introduce **category-based routing** — first-stage routing to a subset of shards based on predicted category. Trades recall risk (mis-predicted category) for massive cost savings. Mitigate with broadcasting a small fraction of traffic for recall audits.
- **ANN index.** HNSW at 5B vectors doesn't fit a single shard; use a **hybrid** — IVF (inverted file, coarse quantization) + PQ (product quantization) for memory savings — at cost of recall. Or keep HNSW per shard, route by category.
- **Tail listings.** Most of the 10× growth is tail. Put tail into a separate cheaper tier (colder storage, larger shards, lower SLA) and only broadcast to it when the main-tier recall is insufficient.

The trap is thinking 10× is "just more shards." It's a re-architecture: tiering, routing, ANN algorithm changes. Call that out.

---

## 10.10 "How do you prevent the feedback loop where the ranker trains on its own decisions?"

**Staff:**

- **Exploration** (§9.1) generates data off-policy, which the ranker then trains on.
- **IPS weighting** (§7.5) in training down-weights over-sampled items and up-weights under-sampled ones.
- **Counterfactual evaluation** uses logged propensities to estimate rewards for actions that weren't taken.
- **Periodic retraining from scratch**, not indefinite warm-starts, prevents path dependence from compounding.
- **Holdout group** (§6.8) continuously receives the old model; comparing training-window distributions against the holdout detects drift.

Even with all of this, feedback loops cannot be eliminated, only bounded. The infra contribution is **measuring** the drift and budgeting exploration to counter it. Pretending there's no feedback loop because you have IPS is the wrong answer.

---

## 10.11 "Latency budget blown — you have 50 ms overnight. What do you cut?"

Prioritized cuts:

1. **Skip L3 for tail queries** (use L2 scores). ~80 ms saved, ~5% NDCG hit on tail where we can afford it; head unaffected.
2. **Reduce L3 candidate count from 500 to 300.** ~35 ms saved. Some NDCG hit, marginal.
3. **Reduce ANN `efSearch`** from 100 to 60. ~8 ms saved. Recall drop probably tolerable for 50 ms temporary SLO pressure.
4. **Drop full-feature logging sampling from 1% to 0.2%** during incident. Log volume drops; serving latency drops.
5. **Skip re-rank diversity pass.** ~10 ms saved. SERP may have duplicates but usable.

Ship these as **incident playbook knobs** — single-flag toggles, not code changes. When SRE is paged and latency is spiking, they flip flags, not ship commits.

---

## 10.12 "Tell me about a time the offline metric and online metric disagreed" (behavioral within tech)

Have a real story or construct a realistic one:

"We launched an L3 update where offline NDCG@10 was up 2.1% on a held-out 14-day slice. In the 2-week A/B, CTR was up 0.4% but GMB was *down* 0.8%. Investigation: the model had learned to boost listings with high P(click) that correlated with low-price outliers. Many of those outliers were counterfeit electronics — users clicked ('great price!') but didn't buy ('too good to be true'). We added a 'price outlier' feature as a negative signal and a 'listing-risk-score' downstream penalty. Offline NDCG dropped slightly (our labels didn't know about counterfeits), but GMB recovered and return rate dropped 6% in follow-up. Learning: offline metrics are proxies; counterfactual replay with downstream outcomes would have caught this. We added return-rate to the offline eval afterwards."

The interviewer is looking for: (1) specifics, (2) diagnosis, (3) fix, (4) generalized learning that changed process.
