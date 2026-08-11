# 04 — ML Implementation Question Bank

10 worked ML problems for the Implementation round, in increasing complexity. For each: the problem, clarifying questions, the solution code, and extensions.

**Drill format:** 30 min per problem, cold. Then read solution. Re-do from memory the next day.

---

## Problem 1: Implement NDCG@k

**Problem:**
> *Given a list of items in the order predicted by a ranker, and the true relevance score for each item, compute NDCG@k.*

**Clarifying questions:**
- Are relevance scores in {0, 1} (binary) or graded (e.g., 0–4)?
- What's the gain function — `rel_i` or `2^rel_i - 1`?
- How to handle ties in scores?

**Solution:**

```python
import numpy as np

def dcg(relevances: np.ndarray, k: int) -> float:
    """DCG@k = sum_{i=0}^{k-1} (rel_i) / log2(i + 2)
    
    Some variants use (2^rel - 1) / log2(i + 2). We use the simpler form.
    """
    relevances = np.asarray(relevances, dtype=float)[:k]
    if len(relevances) == 0:
        return 0.0
    discounts = np.log2(np.arange(2, len(relevances) + 2))
    return float(np.sum(relevances / discounts))


def ndcg_at_k(predicted_ranking: np.ndarray, k: int = 10) -> float:
    """
    predicted_ranking: array of true relevances IN THE ORDER the model ranked them.
    """
    actual_dcg = dcg(predicted_ranking, k)
    ideal_dcg = dcg(np.sort(predicted_ranking)[::-1], k)
    if ideal_dcg == 0:
        return 0.0
    return actual_dcg / ideal_dcg


# Test
true_in_predicted_order = np.array([3, 0, 2, 0, 1])
print(ndcg_at_k(true_in_predicted_order, k=5))    # ~0.95
```

**What to verbalize:**
- "DCG accumulates relevance weighted by position discount. Log discount falls off quickly — ranking position 1 above position 2 matters more than 9 above 10."
- "NDCG normalizes by the ideal DCG so values are comparable across queries."
- "I'm using the linear gain form. The exponential form `2^rel - 1` over-weights high-relevance items — useful when there's a big gap between relevance levels."

**Extensions:**
- **Per-query MEAN NDCG**: average across queries.
- **Discount variations**: sometimes `1 / (rank + 1)` instead of `1 / log2(rank + 1)`.
- **Handling ties**: in production, tied scores are common — break ties randomly or by stable secondary sort.

---

## Problem 2: Compute click-through rate features with smoothing

**Problem:**
> *Given a clicks DataFrame with columns `(query, item_id, clicked)`, compute the CTR for each (query, item_id), with Bayesian smoothing to handle low-impression items.*

**Clarifying questions:**
- What's "Bayesian smoothing"? (Beta prior: `(clicks + α) / (impressions + α + β)` with α/β as priors.)
- What should α and β be? (Typically derived from the global CTR.)
- Min impressions threshold for inclusion?

**Solution:**

```python
import pandas as pd
import numpy as np

def compute_ctr_with_smoothing(
    df: pd.DataFrame,
    alpha: float | None = None,
    beta: float | None = None,
    smooth_strength: float = 100,
) -> pd.DataFrame:
    """
    Compute (query, item_id) → CTR with Bayesian smoothing.
    
    Default priors: derived from global CTR.
    Smooth strength: virtual prior count (effectively `alpha + beta`).
    """
    # Aggregate
    agg = df.groupby(["query", "item_id"]).agg(
        clicks=("clicked", "sum"),
        impressions=("clicked", "count")
    ).reset_index()
    
    # Default priors from global CTR
    global_ctr = df["clicked"].mean()
    if alpha is None:
        alpha = global_ctr * smooth_strength
    if beta is None:
        beta = (1 - global_ctr) * smooth_strength
    
    agg["ctr_smoothed"] = (agg["clicks"] + alpha) / (agg["impressions"] + alpha + beta)
    agg["ctr_raw"] = agg["clicks"] / agg["impressions"].clip(lower=1)
    
    return agg


# Test
data = pd.DataFrame({
    "query": ["a", "a", "a", "b", "b"],
    "item_id": [1, 2, 1, 3, 4],
    "clicked": [1, 0, 1, 0, 1],
})
result = compute_ctr_with_smoothing(data)
print(result)
```

**What to verbalize:**
- "Without smoothing, an item with 1 click and 1 impression has CTR=1.0 — wildly overconfident."
- "Bayesian smoothing pulls these toward the global mean. The strength of pull is controlled by `smooth_strength` — equivalent to saying 'pretend we already have N priors observations'."
- "Smooth strength matters. Too high and good items look mediocre; too low and we overfit. Tune via held-out NDCG."

**Extensions:**
- **Hierarchical smoothing**: smooth toward category mean → query mean → global mean.
- **Position-corrected CTR**: combine with position bias correction.
- **Time-decayed**: weight recent events more.

---

## Problem 3: Negative sampling for ranking training

**Problem:**
> *Given a clicks DataFrame and an impressions DataFrame, prepare training data for a ranker. For each click (positive), sample N non-clicked impressions from the same query as negatives.*

**Clarifying questions:**
- Sample with or without replacement?
- Same session or any non-clicked impression for the query?
- N as a fixed number or a ratio?

**Solution:**

```python
import numpy as np
import pandas as pd

def prepare_training_data(
    impressions: pd.DataFrame,
    clicks: pd.DataFrame,
    neg_per_pos: int = 4,
    random_seed: int = 42,
) -> pd.DataFrame:
    """
    Returns DataFrame with columns (query, session_id, item_id, label).
    label=1 for positives (clicks), label=0 for negatives (sampled non-clicks).
    """
    rng = np.random.default_rng(random_seed)
    
    # Positives
    positives = clicks.copy()
    positives["label"] = 1
    
    # Mark which impressions are clicks (within session)
    click_keys = set(zip(clicks["session_id"], clicks["item_id"]))
    impressions_with_click = impressions.assign(
        is_click=impressions.apply(
            lambda r: (r["session_id"], r["item_id"]) in click_keys, axis=1
        )
    )
    non_clicks = impressions_with_click.query("not is_click").drop(columns="is_click")
    
    # For each (query, session) with a click, sample neg_per_pos non-clicks
    pos_keys = positives[["query", "session_id"]].drop_duplicates()
    eligible_negs = non_clicks.merge(pos_keys, on=["query", "session_id"])
    
    # Sample
    def sample_group(group):
        n = min(neg_per_pos * (group["session_id"].nunique()), len(group))
        return group.sample(n=n, random_state=random_seed)
    
    negatives = (
        eligible_negs
        .groupby(["query", "session_id"], group_keys=False)
        .apply(sample_group)
    )
    negatives["label"] = 0
    
    return pd.concat([
        positives[["query", "session_id", "item_id", "label"]],
        negatives[["query", "session_id", "item_id", "label"]],
    ], ignore_index=True)
```

A more vectorized version (avoids `apply`):

```python
def prepare_training_data_vectorized(
    impressions: pd.DataFrame,
    clicks: pd.DataFrame,
    neg_per_pos: int = 4,
    random_seed: int = 42,
) -> pd.DataFrame:
    rng = np.random.default_rng(random_seed)
    
    # Mark clicks
    click_pairs = clicks.assign(is_click=1)[["session_id", "item_id", "is_click"]]
    imp_with_click = impressions.merge(click_pairs, on=["session_id", "item_id"], how="left")
    imp_with_click["is_click"] = imp_with_click["is_click"].fillna(0).astype(int)
    
    # Positives
    positives = imp_with_click.query("is_click == 1").assign(label=1)
    
    # Negatives — sample within (query, session_id)
    non_clicks = imp_with_click.query("is_click == 0").assign(rand=rng.random(size=lambda: ...))
    # ... (continued vectorization with rank-based sampling)
    
    return ...
```

**What to verbalize:**
- "Within-session negatives are 'stronger' than random — they're items the ranker actually showed alongside the click."
- "Hard negative mining: sample similar items, not random — usually improves training. Common technique: nearest-neighbor in feature space."
- "Class imbalance: with neg_per_pos=4, label distribution is 20% positive. Tune based on model behavior."

**Extensions:**
- **Hard negatives**: sample from items the model currently scores highly but weren't clicked.
- **In-batch negatives**: in mini-batch training, use other batch examples as negatives — cheap.
- **Stratified sampling**: ensure negatives come from same category, position range, etc.

---

## Problem 4: Score and rank candidates per query

**Problem:**
> *Given a trained model (a callable `model.predict(features) -> scores`) and a DataFrame of `(query, item_id, ...features...)`, return the top-K items per query in score-descending order.*

**Clarifying questions:**
- K fixed or per-query?
- Output: ranked DataFrame, or list of (query, ranked_item_ids)?
- Ties handled how?

**Solution (vectorized):**

```python
import pandas as pd
import numpy as np

def top_k_per_query(
    df: pd.DataFrame,
    model,
    feature_cols: list[str],
    k: int = 10,
) -> pd.DataFrame:
    # 1. Score everything in one batch
    df = df.copy()
    df["score"] = model.predict(df[feature_cols])
    
    # 2. Rank within each query
    df["rank"] = (
        df
        .groupby("query")["score"]
        .rank(method="first", ascending=False)
        .astype(int)
    )
    
    # 3. Filter to top-K and sort
    top = df[df["rank"] <= k].sort_values(["query", "rank"]).reset_index(drop=True)
    return top


# Test
import xgboost as xgb
# Assume trained `model` with `predict()`
# df = pd.DataFrame({...})
# result = top_k_per_query(df, model, ["feat1", "feat2"], k=5)
```

**What to verbalize:**
- "Single batch predict — way faster than per-query. Vectorization wins."
- "`rank(method='first')` breaks ties by row order — deterministic. `method='dense'` would assign tied items the same rank."
- "For very large datasets, this fits in memory. At billions of rows, partition by query."

**Extensions:**
- **Diversification**: penalize multiple items from the same category in the top-K.
- **Business rules**: lift sponsored items; demote low-stock items.
- **Two-stage ranking**: cheap candidate model → expensive re-ranker on top-100.

---

## Problem 5: Position bias correction

**Problem:**
> *Click-through rate is biased by position — items at position 1 get clicked 5x more than position 10, regardless of relevance. Implement a correction.*

**Clarifying questions:**
- Do we have impressions broken out by position?
- Are we computing per (query, item) or globally per item?
- Use a propensity model or a simple lookup?

**Solution (propensity-corrected CTR):**

```python
import pandas as pd
import numpy as np

def position_corrected_ctr(events: pd.DataFrame) -> pd.DataFrame:
    """
    events: DataFrame with (query, item_id, position, clicked)
    
    Returns: per (query, item_id), the position-corrected CTR.
    """
    # 1. Global propensity model: average CTR per position
    propensity = events.groupby("position")["clicked"].mean()
    propensity_dict = propensity.to_dict()
    
    # 2. Add propensity as a column
    events = events.copy()
    events["propensity"] = events["position"].map(propensity_dict)
    
    # 3. Per (query, item_id):
    #    raw CTR = clicks / impressions
    #    corrected = clicks / sum(propensity)
    #    The "expected" clicks if this item had average behavior at its positions
    grouped = events.groupby(["query", "item_id"]).agg(
        clicks=("clicked", "sum"),
        impressions=("clicked", "count"),
        expected_clicks=("propensity", "sum"),
    ).reset_index()
    
    grouped["raw_ctr"] = grouped["clicks"] / grouped["impressions"]
    grouped["corrected_ctr"] = grouped["clicks"] / grouped["expected_clicks"].clip(lower=1e-6)
    # corrected_ctr > 1 means "this item clicks more than average for its positions"
    
    return grouped


# Test
events = pd.DataFrame({
    "query": ["a"] * 6,
    "item_id": [1, 1, 2, 2, 3, 3],
    "position": [1, 2, 1, 5, 5, 10],
    "clicked": [1, 0, 1, 1, 0, 1],
})
print(position_corrected_ctr(events))
```

**What to verbalize:**
- "The propensity is the probability of click given just the position — a lookup table over positions."
- "Corrected CTR = (actual clicks) / (expected clicks based on position alone). Above 1.0 means the item over-performs."
- "This is a simplified IPW (inverse propensity weighting). Real systems use propensity models conditioned on more variables."

**Extensions:**
- **Per-query propensity**: positions matter differently for navigational vs broad queries.
- **Train-time correction**: weight training examples by 1/propensity.
- **Counterfactual evaluation**: estimate what would have happened with a different ranker (off-policy evaluation).

---

## Problem 6: Implement pairwise hinge loss

**Problem:**
> *Implement pairwise hinge loss for learning to rank in PyTorch. For each query, for every pair of items where item A has higher relevance than item B, the loss is `max(0, margin - (score_A - score_B))`.*

**Clarifying questions:**
- Per-query or batched across queries?
- Margin value (typically 1.0)?
- Reduction (mean, sum, none)?

**Solution:**

```python
import torch
import torch.nn as nn

def pairwise_hinge_loss(
    scores: torch.Tensor,         # (B, N) — B queries, N candidates each
    relevances: torch.Tensor,     # (B, N)
    margin: float = 1.0,
) -> torch.Tensor:
    """
    For each query, sum over all pairs (i, j) where rel[i] > rel[j]:
        max(0, margin - (score[i] - score[j]))
    Average over queries.
    """
    B, N = scores.shape
    
    # Pairwise differences within each query
    score_diff = scores.unsqueeze(2) - scores.unsqueeze(1)        # (B, N, N): score[i] - score[j]
    rel_diff = relevances.unsqueeze(2) - relevances.unsqueeze(1)  # (B, N, N): rel[i] - rel[j]
    
    # Mask: pairs where rel[i] > rel[j]
    pos_mask = (rel_diff > 0).float()
    
    # Hinge loss per pair
    loss_per_pair = torch.clamp(margin - score_diff, min=0.0)
    
    # Aggregate: sum positive pairs per query, divide by count
    masked_loss = loss_per_pair * pos_mask
    pairs_per_query = pos_mask.sum(dim=(1, 2)).clamp(min=1)
    loss_per_query = masked_loss.sum(dim=(1, 2)) / pairs_per_query
    
    return loss_per_query.mean()


# Test
scores = torch.tensor([
    [3.0, 1.0, 2.0],   # query 1
    [0.5, 2.0, 1.5],   # query 2
])
relevances = torch.tensor([
    [2.0, 0.0, 1.0],
    [0.0, 1.0, 0.0],
])
print(pairwise_hinge_loss(scores, relevances))
```

**What to verbalize:**
- "Pairwise hinge: for any pair where the more-relevant should win, push the score gap above the margin."
- "O(N²) pairs per query — for large N, slow. Could subsample pairs."
- "Differentiable; works with backprop."

**Extensions:**
- **Cross-entropy form (RankNet)**: `-log sigmoid(score_i - score_j)` instead of hinge.
- **LambdaRank**: scale gradients by NDCG difference if the pair were swapped.
- **Listwise alternatives**: ListNet, ListMLE — directly model ranking distributions.

---

## Problem 7: Online/offline parity check

**Problem:**
> *Features computed at training time (offline, in batch) should match features computed at serving time (online, real-time). Write a parity-check function.*

**Clarifying questions:**
- What features? Fixed schema?
- What's the tolerance — exact match or float tolerance?
- Sample size?

**Solution:**

```python
import pandas as pd
import numpy as np

def check_parity(
    offline_features: pd.DataFrame,    # (request_id, feature_1, feature_2, ...)
    online_compute_fn,                  # callable: dict (request) → dict (features)
    feature_cols: list[str],
    tolerance: float = 1e-5,
    sample_size: int = 1000,
) -> pd.DataFrame:
    """
    Sample sample_size rows; for each, recompute features online and compare.
    Returns a DataFrame of mismatches.
    """
    sample = offline_features.sample(n=min(sample_size, len(offline_features)))
    
    # Compute online features in batch
    online_results = []
    for _, row in sample.iterrows():
        request = row.drop(feature_cols).to_dict()
        result = online_compute_fn(request)
        online_results.append(result)
    online_df = pd.DataFrame(online_results)
    
    # Compare
    diffs = pd.DataFrame()
    diffs["request_id"] = sample["request_id"].values
    for col in feature_cols:
        offline_vals = sample[col].values
        online_vals = online_df[col].values
        diffs[f"{col}_offline"] = offline_vals
        diffs[f"{col}_online"] = online_vals
        diffs[f"{col}_diff"] = np.abs(offline_vals - online_vals)
    
    # Filter to mismatches
    mismatch_mask = diffs[[f"{col}_diff" for col in feature_cols]].gt(tolerance).any(axis=1)
    return diffs[mismatch_mask].reset_index(drop=True)


# Usage
# parity_results = check_parity(offline_df, online_fn, ["ctr", "price"])
# if not parity_results.empty:
#     print(f"Found {len(parity_results)} mismatches!")
```

**What to verbalize:**
- "Online/offline parity is a top source of bugs in ML systems. Features that work in training but not in serving."
- "Test with sampling — full parity at every request would be expensive."
- "Common bugs: timezone handling differs; null handling differs; aggregation window differs (90 vs 30 days)."
- "Best practice: shared feature library between training and serving (same code, different runtime)."

**Extensions:**
- **Continuous monitoring**: instrument production with sampled parity checks.
- **Statistical**: for stochastic features, check distributions match, not exact values.
- **Feature attribution drift**: shift in feature distributions over time.

---

## Problem 8: Two-tower model for retrieval

**Problem:**
> *Implement a two-tower (dual encoder) model for query → item retrieval. User tower encodes (query, user_features); item tower encodes (item_features). Score is dot product of embeddings.*

**Clarifying questions:**
- Embedding dim?
- Categorical or numerical features?
- Loss: in-batch softmax or pairwise?

**Solution:**

```python
import torch
import torch.nn as nn

class TwoTowerModel(nn.Module):
    def __init__(
        self,
        query_vocab_size: int,
        item_vocab_size: int,
        user_feat_dim: int,
        item_feat_dim: int,
        embedding_dim: int = 128,
    ):
        super().__init__()
        # Query tower
        self.query_emb = nn.Embedding(query_vocab_size, embedding_dim)
        self.user_proj = nn.Sequential(
            nn.Linear(user_feat_dim, embedding_dim),
            nn.ReLU(),
            nn.Linear(embedding_dim, embedding_dim),
        )
        self.user_combiner = nn.Linear(embedding_dim * 2, embedding_dim)
        
        # Item tower
        self.item_emb = nn.Embedding(item_vocab_size, embedding_dim)
        self.item_proj = nn.Sequential(
            nn.Linear(item_feat_dim, embedding_dim),
            nn.ReLU(),
            nn.Linear(embedding_dim, embedding_dim),
        )
        self.item_combiner = nn.Linear(embedding_dim * 2, embedding_dim)
    
    def encode_user(self, query_id: torch.Tensor, user_feat: torch.Tensor) -> torch.Tensor:
        q = self.query_emb(query_id)                  # (B, D)
        u = self.user_proj(user_feat)                  # (B, D)
        combined = self.user_combiner(torch.cat([q, u], dim=-1))
        return torch.nn.functional.normalize(combined, dim=-1)
    
    def encode_item(self, item_id: torch.Tensor, item_feat: torch.Tensor) -> torch.Tensor:
        i = self.item_emb(item_id)
        f = self.item_proj(item_feat)
        combined = self.item_combiner(torch.cat([i, f], dim=-1))
        return torch.nn.functional.normalize(combined, dim=-1)
    
    def forward(
        self,
        query_id: torch.Tensor, user_feat: torch.Tensor,
        item_id: torch.Tensor, item_feat: torch.Tensor,
    ) -> torch.Tensor:
        u = self.encode_user(query_id, user_feat)
        i = self.encode_item(item_id, item_feat)
        return (u * i).sum(dim=-1)    # (B,) — dot product (cosine since normalized)


def in_batch_loss(
    user_emb: torch.Tensor,    # (B, D)
    item_emb: torch.Tensor,    # (B, D)
    temperature: float = 0.1,
) -> torch.Tensor:
    """In-batch softmax: positives are diagonal of the score matrix."""
    scores = user_emb @ item_emb.t() / temperature    # (B, B)
    labels = torch.arange(scores.size(0), device=scores.device)
    return nn.functional.cross_entropy(scores, labels)
```

**What to verbalize:**
- "Two-tower lets us pre-compute item embeddings offline. At serving time, only encode the query → user_emb, then ANN over pre-computed item embeddings."
- "L2 normalization → dot product is cosine similarity."
- "In-batch negatives: every other item in the batch is a 'free' negative. Cheap and effective. Larger batch = harder negatives."
- "Temperature controls how sharp the softmax is. Tune; typical values 0.05–0.3."

**Extensions:**
- **Hard negative mining**: when in-batch negatives are too easy, mine harder ones.
- **Distillation**: distill from a cross-encoder (expensive, accurate) to a bi-encoder (cheap, slightly less accurate).
- **Multi-task**: jointly predict click + purchase + dwell time.

---

## Problem 9: Implement A/B test analysis

**Problem:**
> *Given two ranker variants (control and treatment) and observed conversions, determine if treatment is significantly better. Compute confidence interval on the lift.*

**Clarifying questions:**
- Metric? (Conversion rate — Bernoulli — easy.)
- Significance level? (α=0.05 → 95% CI.)
- Bootstrap or analytical formula?

**Solution (analytical for proportions):**

```python
import numpy as np
from scipy import stats

def ab_test_analysis(
    control_conversions: int,
    control_total: int,
    treatment_conversions: int,
    treatment_total: int,
    alpha: float = 0.05,
) -> dict:
    """Test if treatment conversion rate differs from control."""
    p_c = control_conversions / control_total
    p_t = treatment_conversions / treatment_total
    
    # Z-test for difference in proportions
    pooled_p = (control_conversions + treatment_conversions) / (control_total + treatment_total)
    se = np.sqrt(pooled_p * (1 - pooled_p) * (1/control_total + 1/treatment_total))
    z = (p_t - p_c) / se if se > 0 else 0
    p_value = 2 * (1 - stats.norm.cdf(abs(z)))
    
    # Confidence interval on lift
    se_diff = np.sqrt(p_c * (1 - p_c) / control_total + p_t * (1 - p_t) / treatment_total)
    z_critical = stats.norm.ppf(1 - alpha / 2)
    
    diff = p_t - p_c
    ci_lower = diff - z_critical * se_diff
    ci_upper = diff + z_critical * se_diff
    
    relative_lift = (p_t - p_c) / p_c if p_c > 0 else float('inf')
    
    return {
        "control_rate": p_c,
        "treatment_rate": p_t,
        "absolute_diff": diff,
        "relative_lift": relative_lift,
        "ci_lower": ci_lower,
        "ci_upper": ci_upper,
        "p_value": p_value,
        "is_significant": p_value < alpha,
    }


# Test
result = ab_test_analysis(
    control_conversions=4500,
    control_total=100000,
    treatment_conversions=4700,
    treatment_total=100000,
)
print(result)
# rate diff = 0.2%, relative lift = 4.4%, p ≈ 0.03 → significant at α=0.05
```

**What to verbalize:**
- "Z-test for proportions. Assumes large enough samples — usually fine for >100 conversions per arm."
- "P-value tells us probability of observing this or larger difference under null hypothesis."
- "CI on the difference is more useful than just p-value — tells us magnitude."
- "Need to correct for multiple comparisons if testing many metrics."

**Extensions:**
- **Bootstrapping**: for non-Bernoulli metrics (revenue, CTR with variance per user) — resample, compute many bootstrapped diffs, take percentiles.
- **CUPED**: variance reduction by adjusting for pre-experiment metrics.
- **Sequential analysis**: design tests that allow early stopping with valid statistics.

---

## Problem 10: Build a simple ranking pipeline end-to-end

**Problem:**
> *Build a complete ranking pipeline: load training data, engineer features, train an XGBoost ranker, evaluate with NDCG@10 on a held-out set.*

**Clarifying questions:**
- Dataset format and size?
- Available features?
- Time budget?

**Solution:**

```python
import pandas as pd
import numpy as np
import xgboost as xgb
from sklearn.model_selection import GroupShuffleSplit


def end_to_end_ranking(
    df: pd.DataFrame,
    feature_cols: list[str],
    label_col: str = "relevance",
    query_col: str = "query",
    test_size: float = 0.2,
    n_estimators: int = 100,
    random_seed: int = 42,
) -> dict:
    """
    df has columns (query, item_id, ...features..., relevance).
    Returns trained model + eval metrics.
    """
    # 1. Group-aware train/test split
    splitter = GroupShuffleSplit(n_splits=1, test_size=test_size, random_state=random_seed)
    train_idx, test_idx = next(splitter.split(df, groups=df[query_col]))
    train_df = df.iloc[train_idx].sort_values(query_col)
    test_df = df.iloc[test_idx].sort_values(query_col)
    
    # 2. Group sizes (required for ranking objective)
    train_groups = train_df.groupby(query_col).size().values
    test_groups = test_df.groupby(query_col).size().values
    
    # 3. DMatrix
    dtrain = xgb.DMatrix(train_df[feature_cols], label=train_df[label_col])
    dtrain.set_group(train_groups)
    dtest = xgb.DMatrix(test_df[feature_cols], label=test_df[label_col])
    dtest.set_group(test_groups)
    
    # 4. Train
    params = {
        "objective": "rank:ndcg",
        "eval_metric": "ndcg@10",
        "max_depth": 6,
        "eta": 0.1,
        "tree_method": "hist",
        "verbosity": 1,
    }
    model = xgb.train(
        params, dtrain,
        num_boost_round=n_estimators,
        evals=[(dtrain, "train"), (dtest, "test")],
        verbose_eval=10,
    )
    
    # 5. Evaluate manually (so we know the math)
    test_preds = model.predict(dtest)
    test_df = test_df.copy()
    test_df["pred_score"] = test_preds
    
    # Compute NDCG@10 per query
    def ndcg_per_query(group, k=10):
        # Sort by predicted score descending
        sorted_by_pred = group.sort_values("pred_score", ascending=False)
        relevances = sorted_by_pred[label_col].values[:k]
        ideal = np.sort(group[label_col].values)[::-1][:k]
        if ideal.sum() == 0 or len(relevances) == 0:
            return 0.0
        dcg = np.sum(relevances / np.log2(np.arange(2, len(relevances) + 2)))
        idcg = np.sum(ideal / np.log2(np.arange(2, len(ideal) + 2)))
        return dcg / idcg if idcg > 0 else 0
    
    test_ndcgs = test_df.groupby(query_col).apply(ndcg_per_query)
    mean_ndcg = test_ndcgs.mean()
    
    return {
        "model": model,
        "test_mean_ndcg_at_10": mean_ndcg,
        "test_ndcg_per_query": test_ndcgs,
        "feature_importance": dict(zip(feature_cols, model.get_score(importance_type="gain"))),
    }


# Test
# df = pd.read_parquet("ranking_data.parquet")
# result = end_to_end_ranking(df, feature_cols=["ctr", "price", "recency"])
# print(f"Mean NDCG@10: {result['test_mean_ndcg_at_10']:.4f}")
```

**What to verbalize:**
- "GroupShuffleSplit prevents query leakage between train and test."
- "XGBoost's `rank:ndcg` is LambdaMART — listwise approach optimizing NDCG directly."
- "Computing NDCG manually after training serves as a sanity check on XGBoost's metric."
- "Feature importance from gain — gives a starting point for feature pruning."

**Extensions:**
- **Cross-validation**: GroupKFold for more robust estimates.
- **Hyperparameter tuning**: grid or random search over `max_depth`, `eta`, `n_estimators`.
- **Online evaluation**: post-deployment, compare ranker variants in A/B test.
- **Production**: serialize the model, build a serving function, add input validation, monitoring.

---

## How to drill these problems

1. **Set 30-min timer per problem.**
2. **Solve cold, talking aloud.**
3. **Read the worked solution.**
4. **Note the gap** — what you missed, where you got stuck.
5. **Re-implement the next day** from memory.

Aim to do 5–7 in depth before the interview. The remaining 3–5 are stretch.

The 4 you should *definitely* be able to write from memory:
- NDCG@k (Problem 1)
- Pairwise hinge loss (Problem 6)
- Vectorized score-and-rank-per-query (Problem 4)
- End-to-end ranking with XGBoost (Problem 10)

These are the building blocks; everything else is variation.

---

## Interview-ready checklist

- [ ] You can implement NDCG@k, MRR, and pairwise hinge loss in 5 min each.
- [ ] You can write group-aware train/test split.
- [ ] You can train an XGBoost ranker and evaluate NDCG@10.
- [ ] You can describe two-tower retrieval and in-batch negatives.
- [ ] You vectorize pandas operations by reflex.
- [ ] You voice trade-offs (pointwise/pairwise/listwise; tree/DL; offline/online).
- [ ] You connect each problem to the broader ranking system context.

---

**Next up:** [`05-resume-and-culture-prep.md`](05-resume-and-culture-prep.md) — story-telling and culture fit.
