# 05 — LambdaMART

**The 60-second mental picture:** LambdaMART is the gradient-boosted-tree ranker that owns production search ranking. The genius: NDCG isn't differentiable, so you can't optimize it with gradient descent. LambdaRank approximates the gradient by computing a "lambda" for each pair of items in a query — scaled by *how much NDCG would change if those items swapped positions*. Plug those lambdas into a gradient-boosting machine (MART) and you get a ranker that directly optimizes NDCG@K.

XGBoost's `rank:ndcg` and LightGBM's `lambdarank` are LambdaMART implementations. **This is the most important model to understand for the MegaMart interview.**

---

## Why LambdaMART matters so much

Most production ranking models are LambdaMART variants. The reason: it's the right balance of:

- **Listwise objective**: directly approximates NDCG, the metric the business cares about.
- **Tree-based**: handles the messy tabular features that ranking has (CTR, recency, price, position, etc.).
- **Production-mature**: 15+ years deployed at scale (Microsoft Bing, Yahoo, LinkedIn, MegaMart, Amazon).
- **Fast inference**: trees are cheap to evaluate.
- **Interpretable**: feature importance, SHAP, etc.

If a search team tells you "we use a GBM ranker," they almost certainly mean LambdaMART.

---

## The conceptual problem

You want to train a ranker. The metric you care about is NDCG@10:

```
NDCG@10(query) = DCG@10 / Ideal_DCG@10
DCG@10 = Σ (gain(rank_i)) / log2(rank_i + 1)
```

NDCG depends on the *ranking* — the sorted order of items. Sorting is non-differentiable. So you can't directly compute `∂NDCG / ∂score_i` and use gradient descent.

How do you train a model to optimize NDCG when NDCG isn't differentiable?

---

## The pairwise idea (RankNet)

Before LambdaMART, **RankNet** introduced a pairwise loss:

For each pair of items (i, j) in the same query where item i should rank higher than j:
```
loss(i, j) = log(1 + exp(-σ × (s_i - s_j)))
```

Where `s_i` is the model's score for item i, and σ is a scaling factor.

This says: penalize the model when it gives item j a higher score than item i (the wrongly-ranked pair). The loss is differentiable (logistic), so gradient descent works.

**Limitation**: RankNet treats all pairs equally. Swapping items at positions 1 and 2 is treated the same as swapping items at positions 99 and 100. But NDCG cares much more about the top.

---

## The Lambda trick (LambdaRank)

LambdaRank's insight: don't actually compute the gradient of NDCG. Compute a *fake* gradient that captures NDCG's behavior.

For each pair (i, j) where i should rank above j:

```
λ_ij = -σ × |ΔNDCG_{ij}| × (1 / (1 + exp(σ × (s_i - s_j))))
```

Two parts:
1. The logistic part `(1 / (1 + exp(σ × (s_i - s_j))))` — same as RankNet.
2. The `|ΔNDCG_{ij}|` part — *how much would NDCG change if items i and j swapped positions?*

The second part is the magic. Pairs whose swap would affect NDCG a lot get a big lambda; pairs where the swap doesn't matter get a small lambda.

The model is trained to minimize... well, nothing in particular. It's trained on these "fake" gradients. But empirically, it produces rankings with great NDCG.

**Per-item lambda** = sum of pair contributions:
```
λ_i = Σ_j (λ_ij) - Σ_k (λ_ki)
```

That's the gradient signal each item gets.

---

## Why it works

Three observations:

1. **Top-rank pairs get amplified**: a swap between positions 1 and 2 changes NDCG a lot. A swap between positions 99 and 100 changes it little. The lambda magnitude reflects this.

2. **The model focuses on the right errors**: items that should be at the top get strong gradient signals when they're not. Items in the middle/bottom get smaller signals.

3. **It's plug-and-play**: any gradient-boosting framework can use these lambdas. Just compute them per pair, sum into per-item gradients, and train as if regression.

---

## The MART part

LambdaMART = Lambda gradients + MART (Multiple Additive Regression Trees, i.e., GBM).

Algorithm:

```
F_0(x) = 0    # initial prediction
For m = 1 to M:    # iterations
    For each query q:
        compute s_i = F_{m-1}(x_i) for each item i in q
        For each pair (i, j) in q where label_i > label_j:
            compute λ_ij based on s_i, s_j, ΔNDCG_{ij}
        per-item lambda: λ_i = Σ contributions from pairs containing i
    
    fit_tree(X, λ)    # tree predicts the lambdas
    F_m(x) = F_{m-1}(x) + ν × tree_m(x)
```

Same shape as standard gradient boosting (file 02), with lambdas as the "negative gradient."

---

## From-scratch sketch

Implementing LambdaMART end-to-end is non-trivial. Here's the core lambda computation in numpy:

```python
import numpy as np

def compute_dcg(relevances: np.ndarray) -> float:
    """DCG of relevances in given order."""
    if len(relevances) == 0:
        return 0
    discounts = np.log2(np.arange(2, len(relevances) + 2))
    return np.sum(relevances / discounts)


def compute_lambdas_for_query(scores: np.ndarray, labels: np.ndarray, sigma: float = 1.0) -> np.ndarray:
    """Compute LambdaRank lambdas for one query.
    
    scores: shape (N,) — model's predicted scores for N items
    labels: shape (N,) — true relevance labels (graded)
    Returns: lambdas, shape (N,) — per-item gradient signal
    """
    n = len(scores)
    if n <= 1:
        return np.zeros(n)
    
    # Sort by score descending — this is the model's current ranking
    sort_idx = np.argsort(-scores)
    sorted_labels = labels[sort_idx]
    sorted_scores = scores[sort_idx]
    
    # Ideal DCG (sort labels descending)
    ideal_labels = np.sort(labels)[::-1]
    ideal_dcg = compute_dcg(ideal_labels)
    if ideal_dcg == 0:
        return np.zeros(n)
    
    # Lambdas in the sorted-by-score frame
    lambdas_sorted = np.zeros(n)
    
    discounts = 1.0 / np.log2(np.arange(2, n + 2))
    
    # For each pair (i, j) where i is at higher position (better) but should not be
    for i in range(n):
        for j in range(n):
            if sorted_labels[i] <= sorted_labels[j]:
                continue
            # i should be ranked above j (true label says so)
            # Compute |ΔNDCG| if we swap them
            gain_i = sorted_labels[i]
            gain_j = sorted_labels[j]
            disc_i = discounts[i]
            disc_j = discounts[j]
            delta_dcg = abs((gain_i - gain_j) * (disc_i - disc_j))
            delta_ndcg = delta_dcg / ideal_dcg
            
            # Logistic part
            score_diff = sorted_scores[i] - sorted_scores[j]
            rho = 1.0 / (1 + np.exp(sigma * score_diff))    # P(j > i wrong)
            
            lam = sigma * rho * delta_ndcg
            
            lambdas_sorted[i] += lam
            lambdas_sorted[j] -= lam
    
    # Map back to original order
    lambdas = np.zeros(n)
    lambdas[sort_idx] = lambdas_sorted
    return lambdas
```

For a full LambdaMART, you'd:
1. Iterate over queries.
2. Compute lambdas per query.
3. Concatenate all lambdas across queries.
4. Train a single tree on `(X, lambdas)`.
5. Update predictions: `F = F + lr * tree.predict(X)`.
6. Repeat.

In practice, libraries do this in C++ for speed.

---

## Production usage

You almost never implement LambdaMART. You use:

### XGBoost

```python
import xgboost as xgb

dtrain = xgb.DMatrix(X_train, label=y_train)
dtrain.set_group(train_groups)

params = {
    "objective": "rank:ndcg",       # ← this is LambdaMART
    "eval_metric": "ndcg@10",
    "learning_rate": 0.05,
    "max_depth": 6,
    "min_child_weight": 1,
    "tree_method": "hist",
}

model = xgb.train(params, dtrain, num_boost_round=2000,
                  evals=[(dval, "val")], early_stopping_rounds=100)
```

### LightGBM

```python
import lightgbm as lgb

train_data = lgb.Dataset(X_train, label=y_train, group=train_groups)

params = {
    "objective": "lambdarank",       # ← LambdaMART
    "metric": "ndcg",
    "ndcg_eval_at": [10],
    "label_gain": [0, 1, 3, 7, 15],   # graded relevance
    "learning_rate": 0.05,
    "num_leaves": 63,
}

model = lgb.train(params, train_data, num_boost_round=2000,
                  valid_sets=[val_data], callbacks=[lgb.early_stopping(100)])
```

### CatBoost

```python
from catboost import CatBoostRanker, Pool

train_pool = Pool(X_train, y_train, group_id=train_groups_repeated)

model = CatBoostRanker(
    loss_function="YetiRank",   # variant of LambdaRank
    iterations=2000,
    learning_rate=0.05,
)
model.fit(train_pool, eval_set=val_pool, early_stopping_rounds=100)
```

All three implement LambdaMART (or close variants). Pick based on language/data preferences.

---

## Hyperparameters specific to LambdaMART

Most are inherited from the underlying GBM. LambdaMART-specific:

### `label_gain` (LightGBM) / implicit (XGBoost)

For graded relevance, define the *gain* per relevance level:
```python
"label_gain": [0, 1, 3, 7, 15]
```

This says: relevance 0 = gain 0; relevance 1 = gain 1; relevance 2 = gain 3; etc.

The gain function is `2^rel - 1` traditionally — exponential weighting of higher relevance. For binary relevance (click/no-click), `[0, 1]` is fine.

### `lambdarank_truncation_level` (LightGBM)

Only consider top-K positions for NDCG calculation:
```python
"lambdarank_truncation_level": 30
```

Default is the full list. Truncating to the top 30 (where most clicks happen) can speed up training without hurting top-K NDCG.

### `lambdarank_norm` (LightGBM)

Normalize gradients within each query. Default `True`. Keeps queries with many items from dominating training.

### `sigma` (parameter in LambdaRank math)

Default σ=1 in the logistic formula. Some implementations expose this; usually you don't tune it.

---

## Feature engineering for LambdaMART

Same as for XGBoost / LightGBM. The ranking-specific features that work well:

### Click-through rate features

```python
df["item_ctr"] = df.groupby("item_id")["clicked"].transform("mean")
df["query_item_ctr"] = df.groupby(["query", "item_id"])["clicked"].transform("mean")

# Bayesian smoothing to handle low-impression items
def smooth_ctr(clicks, impressions, alpha=2, beta=20):
    return (clicks + alpha) / (impressions + alpha + beta)
```

### Position bias features

```python
position_avg_ctr = df.groupby("position")["clicked"].mean()
df["expected_ctr_at_position"] = df["position"].map(position_avg_ctr)
df["ctr_position_corrected"] = df["item_ctr"] / df["expected_ctr_at_position"]
```

### Query-item match features

```python
df["query_in_title"] = df.apply(
    lambda r: r["query"].lower() in r["item_title"].lower(), axis=1
).astype(int)

# BM25 score
df["bm25"] = compute_bm25(df["query"], df["item_title"])

# Embedding similarity (with pre-computed embeddings)
df["query_item_cosine"] = (
    np.einsum("ij,ij->i", df["query_emb"].values, df["item_emb"].values)
    / (np.linalg.norm(df["query_emb"].values, axis=1) * np.linalg.norm(df["item_emb"].values, axis=1))
)
```

### Recency / freshness

```python
df["item_age_days"] = (df["query_time"] - df["item_listed_time"]).dt.days
df["log_age"] = np.log1p(df["item_age_days"])    # often better than raw days
```

### User affinity (personalization)

```python
df["user_category_clicks"] = df.groupby(["user_id", "category"])["clicked"].transform("sum")
```

### What NOT to engineer

Don't manually create cross-features (e.g., `item_ctr * position`). LambdaMART discovers these automatically.

---

## Position bias and LambdaMART

A subtlety. LambdaMART trained naively on click data learns:

> Items shown at top positions get clicked more, regardless of relevance. Therefore: predict that items get clicked when they're at top positions.

This is *position bias* — the model mimics the existing display order rather than learning relevance.

Solutions:

### Approach 1: position as a feature, score at position 1

```python
features = ["position", "ctr", "price", ...]
# Train with position as feature
# At inference, set position = 1 for all items
```

This says: "predict P(click | I show this item at position 1)." Cheap, partially effective.

### Approach 2: position-corrected features

Pre-compute features that abstract over position (e.g., position-corrected CTR). Use those instead of raw position.

### Approach 3: Inverse Propensity Weighting (IPW)

Weight each training example by 1/P(click | position):

```python
position_propensity = 1 / df["expected_ctr_at_position"]
sample_weights = position_propensity * df["was_clicked"]
```

Pass to LightGBM via `weight=sample_weights`. The math says this corrects for position bias under a propensity model.

Most production rankers use approach 1 or 2. Approach 3 is more principled but requires a calibrated propensity model.

---

## Strengths and weaknesses

**Strengths**:
- Directly optimizes NDCG (the right metric for most search ranking).
- Inherits all of GBM's strengths (tabular performance, feature handling).
- Mature: 15+ years in production.
- Fast inference.
- Interpretable.

**Weaknesses**:
- Position bias (mitigated by feature engineering or IPW).
- Doesn't handle very long item lists efficiently (consider truncation).
- Hard to extend to streaming / online learning.
- Doesn't capture sequential or contextual ranking (you'd reach for transformers).

---

## Where it fits in search ranking

LambdaMART is the **dominant first-stage ranker** in production:

```
Retrieval (two-tower / lexical) → 1000 candidates
        ↓
LambdaMART scores each candidate    ← here
        ↓
Top 100 to re-ranker (or directly)
```

For the MegaMart interview:
- Almost certainly LambdaMART or close variant in their production stack.
- Likely XGBoost (or in-house implementation) given their tech base.

---

## Interview probes

### Q1: "Walk me through how LambdaMART works."

**Answer**: "LambdaMART is gradient-boosted trees with a clever twist for ranking. The challenge: NDCG isn't differentiable — sorting can't be differentiated. So we can't compute true gradients of NDCG.

LambdaRank's insight: compute *fake* gradients that approximate NDCG behavior. For each pair of items (i, j) in the same query where i should outrank j, compute a 'lambda':

```
λ_ij ∝ |ΔNDCG_{ij}| × σ(score_j - score_i)
```

Two parts:
- The logistic σ measures how 'wrong' the current order is.
- |ΔNDCG_{ij}| measures how much NDCG would change if i and j swapped positions.

Pairs whose swap matters (high-position swaps) get big lambdas. Pairs whose swap doesn't matter get small ones.

Per-item lambda is the sum of pair contributions. Treat lambdas as gradients; train a gradient-boosted tree on them. Repeat 1000+ iterations.

The result: trees focus on fixing high-NDCG-impact errors. Production search rankers have used this approach for 15+ years; it's still state-of-the-art for tabular ranking features."

### Q2: "Why does LambdaMART work even though we never compute the actual NDCG gradient?"

**Answer**: "Two reasons.

First, the lambdas approximate the NDCG gradient *at the right magnitude*. For pairs whose swap affects NDCG a lot, the gradient signal is large. For pairs where it doesn't matter, the signal is small. So the optimizer focuses on the right errors.

Second, gradient boosting doesn't actually need a true gradient — it needs a 'plausible' direction to step. Each iteration's tree predicts a residual; we add it to the current predictions. As long as the lambdas point roughly toward better NDCG, iteratively applying them improves NDCG.

Empirically, this works extraordinarily well — LambdaMART has been the dominant ranking model for over a decade. There's no theoretical guarantee that it minimizes NDCG, but in practice it does."

### Q3: "What's `label_gain` and why does it matter?"

**Answer**: "`label_gain` defines the gain function for graded relevance. For relevance levels 0, 1, 2, 3, 4 (e.g., not relevant, slightly, moderate, very, perfect), you specify the gain per level — e.g., `[0, 1, 3, 7, 15]`.

This affects two things:
1. The DCG computation: `DCG = Σ gain(rank_i) / log2(rank_i + 1)`.
2. The lambda computation: |ΔNDCG| includes gain values.

The traditional choice is `2^rel - 1` (so `[0, 1, 3, 7, 15]`). This gives exponential weight to higher relevance — a 'perfect' result is much more valuable than a 'good' one.

For binary relevance (click/no-click): `[0, 1]` is fine.

For multi-class relevance (clicks vs purchases): you might use `[0, 1, 5]` to weight purchases 5× more than clicks. The choice depends on the business goal."

### Q4: "How do you handle position bias in LambdaMART?"

**Answer**: "Three approaches:

1. **Position as feature, score at position 1**: include position in training features. At inference, set position=1 for all items. The model learns 'how attractive is this item at the top.' Cheap, partially effective.

2. **Position-corrected features**: compute features like `position_corrected_ctr = item_ctr / expected_ctr_at_position`. Use those instead of raw CTR. Removes position dependence.

3. **Inverse Propensity Weighting (IPW)**: weight each training example by 1/P(examined | position). The math says this corrects for position bias under a click model. Train with `sample_weights = 1 / position_propensity * was_clicked`.

Most teams use approach 1 or 2. IPW is more principled but requires a calibrated propensity model.

For a search ranking interview, mentioning that position bias matters and that you'd correct for it is the key signal. The exact correction approach depends on production constraints."

### Q5: "Why use LambdaMART instead of just training XGBoost on click labels?"

**Answer**: "Pointwise (predict P(click) independently per item, then sort) treats each item in isolation. It doesn't model the *order* — the metric we care about.

Two specific failures:

1. **Imbalanced learning**: 99% of (query, item) pairs are non-clicks. Pointwise classifiers focus on getting the right probability for non-clicks, not on ordering items within a query.

2. **Wrong loss function**: minimizing log-loss isn't the same as maximizing NDCG. A model that's 60% confident on the right item and 50% on the second is great for NDCG; a model that's 90% confident on the second and 10% on the first scores worse on log-loss but better on NDCG.

LambdaMART's listwise / pairwise approach directly optimizes the ranking metric. In practice, it gives 1-3% NDCG improvement over pointwise on the same features. The gap is meaningful but not huge — both work; LambdaMART is just better."

### Q6: "How would you debug a LambdaMART ranker that's underperforming?"

**Answer**: "Systematic checks:

1. **Train/test split**: did you use group-aware splitting? If queries leak between train and test, offline NDCG inflates and the real-world model underperforms.

2. **Position bias**: is position being learned as a strong feature? Check feature importance. If position dominates, you have leakage. Either remove or correct.

3. **Label quality**: are clicks really capturing relevance? In some queries, users browse all results before clicking; relevance ≠ click. Consider weighting purchases or dwell time more.

4. **Feature parity**: offline features might differ from serving features. Sample 100 (query, item) pairs; recompute features online; verify they match.

5. **Model overfitting**: train NDCG vs val NDCG. If diverging, reduce `max_depth`, lower `learning_rate`, increase `min_child_samples`/`min_child_weight`.

6. **Calibration**: are the relevance gains in `label_gain` calibrated? Wildly off gains can produce strange rankings.

7. **Coverage**: are there sub-populations the model serves poorly? Tail queries, new users, specific categories. Per-segment NDCG often reveals this.

8. **Online vs offline gap**: offline NDCG +5%, online CTR +0%. Could be feature drift, click bias, or model serving differences. Need careful online monitoring."

### Q7: "What's the alternative to LambdaMART?"

**Answer**: "Three alternatives:

1. **Pointwise**: classification-based (XGBoost on `binary:logistic`). Simpler but worse — doesn't optimize ranking directly.

2. **Pairwise (RankNet)**: similar to LambdaMART but without NDCG-aware lambdas. Older approach; mostly subsumed by LambdaMART.

3. **Listwise neural networks**: ListNet, ApproxNDCG, or transformer-based rerankers. Can model query-item interactions more deeply. Used in production (Google, Bing) but more expensive.

For tabular ranking with engineered features, LambdaMART is still state-of-the-art. For text-heavy or query-context-heavy ranking, transformers can beat it — but at much higher cost.

A common production pattern: LambdaMART for the first-stage ranker (cheap, fast, NDCG-optimal); transformer cross-encoder for re-ranking the top-K (precision-focused, more expensive)."

---

## Common pitfalls

### Forgetting to set `group`

```python
model.fit(X, y)    # treats as classification, not ranking!
```

Must pass `group=group_sizes` or call `set_group()` on the DMatrix.

### Group-naive train/test split

```python
train_test_split(df, test_size=0.2)    # leaks queries
```

Always `GroupShuffleSplit` on `query`.

### Wrong relevance scale

```python
labels = [1 if clicked else 0]    # binary; OK
labels = [4, 2, 1, 0, 1, 2, 0, ...]  # graded; need matching label_gain
```

Match `label_gain` to your relevance scale.

### Ignoring position bias

If position is your strongest feature, you have leakage. Real ranking models should rely on relevance signals, not display order.

### Optimizing offline NDCG only

Offline NDCG → A/B test is the path. A model that wins offline doesn't always win online (position bias, distribution shift, etc.).

### Treating LambdaMART as a black box

It's a GBM. All the GBM tuning, debugging, and feature engineering principles apply. The only difference is the loss function.

---

## Interview-ready checklist

- [ ] You can explain LambdaMART = LambdaRank gradients + GBM.
- [ ] You can describe why NDCG isn't directly differentiable.
- [ ] You can describe the lambda formula (logistic × |ΔNDCG|).
- [ ] You know `rank:ndcg` (XGBoost), `lambdarank` (LightGBM), `YetiRank` (CatBoost).
- [ ] You handle `label_gain` for graded relevance.
- [ ] You know three approaches to position bias correction.
- [ ] You always do group-aware train/test split.
- [ ] You can articulate LambdaMART's strengths over pointwise and pairwise.

---

**Next up:** [`06-logistic-regression.md`](06-logistic-regression.md) — the baseline that always shows up.
