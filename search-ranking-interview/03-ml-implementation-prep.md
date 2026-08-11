# 03 — ML Implementation Round: Prep Guide

**The 60-second version:** This round is applied ML coding, ranking-flavored. The brief says: practical implementation, efficiency, adapting techniques. They're not testing research depth — they're testing whether you can ship. Show up with a framework: clarify, sketch, code v1, vectorize, validate, extend. Voice trade-offs throughout.

For deeper search-ranking-system context (architecture, candidate generation, model choices), see [`../system-design/ecommerce-search-ranking/`](../system-design/ecommerce-search-ranking/) — especially:
- [`05-ranking-ml-model.md`](../system-design/ecommerce-search-ranking/05-ranking-ml-model.md) — model choices for ranking
- [`08-data-logging-pipeline.md`](../system-design/ecommerce-search-ranking/08-data-logging-pipeline.md) — data side
- [`11-models-landscape.md`](../system-design/ecommerce-search-ranking/11-models-landscape.md) — landscape of models

This file is the *interview behavior* for that domain.

---

## What this round is and isn't

### Is

- Implementing a piece of an ML solution (1 main problem, possibly 1–2 extensions).
- Python code (typically pandas, numpy, sklearn, possibly torch).
- Reasoning about efficiency: vectorization, batch sizes, complexity.
- Adapting techniques: "if X doesn't work, what would you try?"

### Isn't

- Deriving math (gradients, loss decompositions).
- Implementing transformers from scratch.
- Reciting research papers.
- Pure leetcode (though some algorithmic flavor is expected).

The brief says explicitly: *"We're not expecting deep research knowledge."* Take it at face value. Ship.

---

## The framework

For any ML implementation problem:

### 1. Clarify the problem (2 min)

Ranking is full of ambiguity. Pick the highest-leverage clarifications:
- **What's the input?** Features per query-item pair? Embeddings? Raw text?
- **What's the output?** A score? A sorted list? A binary classification?
- **What's "relevance"?** Click? Purchase? Human-rated? Stay duration?
- **What's the scale?** 100 candidates per query, or 100k? Affects algorithm choice.
- **Online or offline?** If serving, what's the latency budget?

Out loud:
> *"Just to confirm — we have features for each (query, item) pair, and we want to score them so we can rank the items per query. The 'label' is whether the user clicked. Is that right?"*

### 2. Sketch the approach (3 min)

Don't dive into code. Describe in plain English:

> *"My plan: I'll start with a pointwise approach — treat it as a binary classification problem (clicked / didn't click), score each (query, item) independently with a logistic regression or XGBoost, then sort by score per query. That's a baseline. If we have time, I'd extend to pairwise (LambdaMART-style) which directly optimizes for ranking."*

This 3 minutes anchors the conversation. The interviewer can redirect if your direction is off.

### 3. Implement v1 (15–20 min)

Smallest version that works end-to-end:
- Load / accept the input.
- Apply a simple model.
- Produce the output.
- Test on a small example.

Resist optimization. Get something running, then improve.

### 4. Vectorize / optimize (10 min)

If your v1 used a Python loop, replace with numpy / pandas. If it's already vectorized but slow, talk through the bottleneck.

### 5. Validate with a known answer (5 min)

Hand-craft a tiny dataset where you know the answer; verify your code matches.

### 6. Discuss extensions (10 min)

The interviewer will often ask: "Now make it handle X." Common extensions:
- Online serving (low-latency scoring).
- Position bias correction.
- Multi-objective (CTR + revenue).
- Cold-start (new items).
- Calibration.

---

## Ranking metrics — implement them from memory

These come up constantly. Know them cold.

### NDCG@k (Normalized Discounted Cumulative Gain)

```python
import numpy as np

def dcg(relevances: np.ndarray, k: int) -> float:
    """DCG = sum(rel_i / log2(i + 2)) for i = 0..k-1."""
    relevances = np.asarray(relevances)[:k]
    if len(relevances) == 0:
        return 0.0
    discounts = np.log2(np.arange(2, len(relevances) + 2))
    return np.sum(relevances / discounts)

def ndcg(predicted_ranking: np.ndarray, true_relevances: np.ndarray, k: int = 10) -> float:
    """
    predicted_ranking: array of relevance scores in the order predicted
    true_relevances: same array but sorted descending (the ideal ranking)
    """
    actual = dcg(predicted_ranking, k)
    ideal = dcg(np.sort(true_relevances)[::-1], k)
    if ideal == 0:
        return 0.0
    return actual / ideal

# Example:
true = np.array([3, 2, 0, 0, 1])     # 5 items with relevance scores
pred_order = np.array([3, 0, 2, 0, 1])  # what our model predicted (in score order)
print(ndcg(pred_order, true, k=5))   # 0.95
```

Things to articulate:
- "DCG rewards relevant items in top positions; the log discount diminishes rewards for lower positions."
- "Normalized by ideal DCG — what you'd get if you ranked perfectly. NDCG ∈ [0, 1]."
- "k is the cutoff — for search, often k=10 (first page)."

### MRR (Mean Reciprocal Rank)

```python
def reciprocal_rank(predicted_relevant_mask: np.ndarray) -> float:
    """1 / position of first relevant item, or 0 if no relevant."""
    relevant_positions = np.where(predicted_relevant_mask)[0]
    if len(relevant_positions) == 0:
        return 0.0
    return 1.0 / (relevant_positions[0] + 1)

def mrr(rankings_per_query: list[np.ndarray]) -> float:
    """Average reciprocal rank across queries."""
    return np.mean([reciprocal_rank(r) for r in rankings_per_query])
```

Articulate:
- "MRR cares only about the rank of the *first* relevant result. Right for queries where you have one correct answer (FAQ search, navigational queries)."
- "Less appropriate when there are many relevant items per query — that's where NDCG wins."

### Precision@k, Recall@k

```python
def precision_at_k(predicted_relevant: np.ndarray, k: int) -> float:
    """Fraction of top-k that are relevant."""
    top_k = predicted_relevant[:k]
    return np.mean(top_k) if len(top_k) > 0 else 0.0

def recall_at_k(predicted_relevant: np.ndarray, total_relevant: int, k: int) -> float:
    """Fraction of all relevant items captured in top-k."""
    return np.sum(predicted_relevant[:k]) / total_relevant if total_relevant > 0 else 0.0
```

Simpler, but less informative than NDCG. Useful as sanity checks.

### MAP (Mean Average Precision)

```python
def average_precision(predicted_relevant: np.ndarray) -> float:
    """AP = mean of precision@k for each k where item is relevant."""
    relevant_positions = np.where(predicted_relevant)[0]
    if len(relevant_positions) == 0:
        return 0.0
    precisions = [
        np.sum(predicted_relevant[:p+1]) / (p + 1)
        for p in relevant_positions
    ]
    return np.mean(precisions)
```

MAP is per-query average precision, then mean across queries. Good for binary relevance.

---

## Loss functions for learning to rank

Three families — know what each does:

### Pointwise — treat each (query, item) as independent

```python
# Binary cross-entropy on click/no-click
import torch.nn.functional as F

def pointwise_loss(scores: torch.Tensor, labels: torch.Tensor) -> torch.Tensor:
    """scores: (N,) raw logits; labels: (N,) 0/1."""
    return F.binary_cross_entropy_with_logits(scores, labels)
```

Trade-offs:
- **Pros**: simple, mature tooling, fast training.
- **Cons**: doesn't directly optimize ranking; treats each item independently.

### Pairwise — minimize misordered pairs

```python
def pairwise_hinge_loss(scores: torch.Tensor, labels: torch.Tensor, margin: float = 1.0) -> torch.Tensor:
    """
    For all pairs (i, j) where label[i] > label[j]:
    loss = max(0, margin - (score[i] - score[j]))
    """
    # Pairwise differences
    score_diff = scores.unsqueeze(0) - scores.unsqueeze(1)    # (N, N)
    label_diff = labels.unsqueeze(0) - labels.unsqueeze(1)    # (N, N)
    
    # Mask: only pairs where label[i] > label[j]
    mask = label_diff > 0    # (N, N)
    
    # Hinge loss for those pairs
    losses = torch.clamp(margin - score_diff, min=0.0)
    
    return (losses * mask).sum() / mask.sum().clamp(min=1)
```

Trade-offs:
- **Pros**: directly optimizes pair ordering; better ranking metrics than pointwise.
- **Cons**: O(N²) pairs per query — expensive for large candidate sets.

### Listwise — directly optimize a ranking metric

LambdaRank / LambdaMART approximates NDCG gradients. Implementation is more involved; usually use a library:

```python
# Sketch — actual LambdaMART is in XGBoost/LightGBM as `rank:ndcg` objective
import lightgbm as lgb

train_data = lgb.Dataset(
    X_train, label=y_train,
    group=group_sizes_train    # number of candidates per query
)

params = {
    "objective": "lambdarank",
    "metric": "ndcg",
    "ndcg_eval_at": [10, 20],
    "label_gain": [0, 1, 3, 7, 15],
}

model = lgb.train(params, train_data, num_boost_round=100)
```

Trade-offs:
- **Pros**: directly optimizes NDCG, often best ranking quality.
- **Cons**: more complex; gradient is approximate; libraries handle the hard parts.

---

## Common ML implementation patterns

### Feature engineering (vectorized)

```python
import pandas as pd
import numpy as np

def add_features(events: pd.DataFrame) -> pd.DataFrame:
    """Add ranking features to a (query, item) events DataFrame."""
    
    # CTR per (query, item) over the whole dataset
    ctr = events.groupby(["query", "item_id"]).agg(
        clicks=("clicked", "sum"),
        impressions=("clicked", "count")
    )
    ctr["ctr"] = ctr["clicks"] / ctr["impressions"]
    
    # Item popularity (overall)
    item_pop = events.groupby("item_id")["clicked"].agg(
        item_clicks="sum",
        item_impressions="count"
    )
    item_pop["item_ctr"] = item_pop["item_clicks"] / item_pop["item_impressions"]
    
    # Position-corrected CTR (item CTR / expected CTR at position)
    pos_ctr = events.groupby("position")["clicked"].mean().to_dict()
    events["expected_ctr"] = events["position"].map(pos_ctr)
    
    # Merge
    events = events.merge(ctr[["ctr"]], on=["query", "item_id"], how="left")
    events = events.merge(item_pop[["item_ctr"]], on="item_id", how="left")
    events["pos_corrected_ctr"] = events["ctr"] / events["expected_ctr"]
    
    return events
```

Things to mention:
- "All operations are vectorized — no `apply` over rows."
- "Group operations are O(N) on the count, plus the cost of the aggregation."
- "For billion-row data, this would be Spark — same logic, distributed."

### Negative sampling for ranking training

```python
import numpy as np
import pandas as pd

def sample_negatives(
    clicks: pd.DataFrame,
    impressions: pd.DataFrame,
    neg_ratio: int = 3,
    random_seed: int = 42,
) -> pd.DataFrame:
    """For each click, sample neg_ratio non-clicked impressions from the same query as negatives."""
    rng = np.random.default_rng(random_seed)
    
    # Mark clicks (positives)
    clicks["label"] = 1
    
    # For each (query, session), find non-clicked items
    impressions["label"] = 0
    non_clicked = impressions.merge(
        clicks[["query", "session_id", "item_id"]],
        on=["query", "session_id", "item_id"],
        how="left",
        indicator=True,
    ).query("_merge == 'left_only'").drop(columns="_merge")
    
    # Sample neg_ratio negatives per positive query-session
    negatives = (
        non_clicked
        .groupby(["query", "session_id"])
        .apply(lambda g: g.sample(min(neg_ratio, len(g)), random_state=random_seed))
        .reset_index(drop=True)
    )
    
    return pd.concat([clicks, negatives], ignore_index=True)
```

Trade-offs:
- "Random sampling is simple but ignores hard negatives."
- "Hard negative mining: sample negatives that look similar to positives — often improves training."
- "Ratio matters — too many negatives makes positives rare; too few wastes signal."

### Online/offline parity check

```python
def check_parity(
    offline_features: pd.DataFrame,
    online_serving_fn: callable,
    tolerance: float = 1e-5,
) -> pd.DataFrame:
    """For each row in offline_features, run online_serving_fn and compare scores."""
    discrepancies = []
    
    for _, row in offline_features.iterrows():
        offline_score = row["score"]
        online_score = online_serving_fn(row.drop("score").to_dict())
        if abs(offline_score - online_score) > tolerance:
            discrepancies.append({
                "id": row["id"],
                "offline": offline_score,
                "online": online_score,
                "diff": online_score - offline_score,
            })
    
    return pd.DataFrame(discrepancies)
```

Or vectorized:

```python
def check_parity_vectorized(
    offline_features: pd.DataFrame,
    online_scores: np.ndarray,
    tolerance: float = 1e-5,
) -> pd.DataFrame:
    diffs = np.abs(offline_features["score"].values - online_scores)
    mask = diffs > tolerance
    return offline_features[mask].assign(
        online_score=online_scores[mask],
        diff=online_scores[mask] - offline_features["score"][mask].values,
    )
```

The vectorized version is dramatically faster for big datasets. Use it.

### Calibration

```python
from sklearn.isotonic import IsotonicRegression

def calibrate(model_scores: np.ndarray, labels: np.ndarray) -> IsotonicRegression:
    """Fit isotonic regression to map raw scores to calibrated probabilities."""
    iso = IsotonicRegression(out_of_bounds="clip")
    iso.fit(model_scores, labels)
    return iso

# Usage:
calibrator = calibrate(train_scores, train_labels)
calibrated_scores = calibrator.transform(test_scores)
```

Trade-offs:
- "Isotonic is non-parametric and handles arbitrary monotonic mappings. Good for tree-based models."
- "Platt scaling (logistic) is parametric, smoother, fewer parameters. Better for small data."
- "Calibration helps when downstream uses scores as probabilities (e.g., for revenue calculation)."

---

## Efficient retrieval: ANN

For "given a query embedding, find top-K similar items" at scale:

```python
import faiss
import numpy as np

# Build index
dim = 128
index = faiss.IndexFlatL2(dim)    # exact, slow at scale; for ANN use IVF or HNSW
# index = faiss.IndexHNSWFlat(dim, 32)   # ANN, much faster

item_embeddings = np.random.rand(1_000_000, dim).astype("float32")
index.add(item_embeddings)

# Query
query_embedding = np.random.rand(1, dim).astype("float32")
k = 10
distances, indices = index.search(query_embedding, k)
print(indices)    # top-10 item indices
```

Trade-offs:
- **Flat (exact)**: O(N) per query. Fine for < 100k items.
- **IVF**: cluster-based; O(N/sqrt(N)) typical; small recall loss.
- **HNSW**: graph-based; very fast; tunable recall/speed.
- **Product Quantization**: smaller memory; useful for billion+ scale.

For an interview: "I'd use Faiss with HNSW for sub-millisecond retrieval. Trade-off is ~95% recall at the top — usually fine for retrieval (then re-rank)."

---

## Embedding-based candidate generation

```python
import torch
import torch.nn as nn

class TwoTowerModel(nn.Module):
    """User-Item two-tower model for retrieval."""
    def __init__(self, num_users: int, num_items: int, dim: int = 128):
        super().__init__()
        self.user_emb = nn.Embedding(num_users, dim)
        self.item_emb = nn.Embedding(num_items, dim)
    
    def encode_user(self, user_ids: torch.Tensor) -> torch.Tensor:
        return self.user_emb(user_ids)
    
    def encode_item(self, item_ids: torch.Tensor) -> torch.Tensor:
        return self.item_emb(item_ids)
    
    def forward(self, user_ids: torch.Tensor, item_ids: torch.Tensor) -> torch.Tensor:
        u = self.encode_user(user_ids)
        i = self.encode_item(item_ids)
        return (u * i).sum(dim=1)    # dot product

# Train with in-batch negatives
def in_batch_loss(scores: torch.Tensor) -> torch.Tensor:
    """scores: (B, B) where scores[i,j] is user_i · item_j. Positives are diagonal."""
    labels = torch.arange(scores.size(0))
    return nn.functional.cross_entropy(scores, labels)
```

Trade-offs:
- "Two-tower lets us pre-compute item embeddings; user embedding at request time."
- "In-batch negatives make training cheap — every other item in the batch is a 'free' negative."
- "Bi-encoder for retrieval; cross-encoder (more expensive) for re-ranking."

---

## Common interview-ready patterns

### Loading data

```python
df = pd.read_parquet("training.parquet")
# or
df = pd.read_csv("training.csv")
```

For huge data: use Dask or Spark.

### Train/test split with grouping (so queries don't leak)

```python
from sklearn.model_selection import GroupShuffleSplit

splitter = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=42)
train_idx, test_idx = next(splitter.split(df, groups=df["query"]))
train_df = df.iloc[train_idx]
test_df = df.iloc[test_idx]
```

Critical: in ranking, all rows for a given query must be in the same split. `GroupShuffleSplit` enforces this.

### Quick model with XGBoost ranking

```python
import xgboost as xgb

# Group sizes per query (sorted by query)
df_sorted = df.sort_values("query")
group_sizes = df_sorted.groupby("query").size().values

dtrain = xgb.DMatrix(df_sorted[feature_cols], label=df_sorted["relevance"])
dtrain.set_group(group_sizes)

params = {
    "objective": "rank:ndcg",
    "eval_metric": "ndcg@10",
    "max_depth": 6,
    "eta": 0.1,
    "tree_method": "hist",
}

model = xgb.train(params, dtrain, num_boost_round=100)
```

Trade-offs to mention:
- "rank:ndcg is LambdaMART under the hood — listwise."
- "Tree models are usually the right baseline for tabular ranking. Deep models add value for high-cardinality features (query embeddings)."
- "XGBoost vs LightGBM: similar performance; LightGBM faster on big data."

---

## Common questions to expect

### Type 1: Implement a metric or loss

"Implement NDCG@k" or "Implement pairwise hinge loss" or "Implement reciprocal rank."

→ Solution: see code blocks above. Drill until you can write them in 5 minutes.

### Type 2: Feature engineering

"Compute historical CTR features for each (query, item) pair."

→ Solution: groupby + agg + merge. Vectorized. Mention time-decay weighting and minimum-volume thresholds.

### Type 3: Sampling / preparing training data

"Given clicks and impressions, prepare ranking training data with negative sampling."

→ Solution: groupby query/session, sample non-clicks. Mention hard-negative mining.

### Type 4: Score and rank candidates

"Given a model and a candidate set, score and return top-K per query."

→ Solution: predict, partition by query, sort, take top-K. Vectorize the sort.

### Type 5: Online/offline parity

"How do we ensure features computed online match features computed offline?"

→ Solution: shared feature library, parity checks, A/B canary. Implement a parity-check function.

### Type 6: Evaluation design

"Design and code an offline evaluation comparing two rankers."

→ Solution: compute NDCG, MRR, click-through proxy on a held-out set; bootstrap CI; report deltas.

For each, see [`04-ml-question-bank.md`](04-ml-question-bank.md) for worked examples.

---

## What "good" looks like in this round

By minute 50:
- ✓ Working code that solves the main problem (perhaps imperfectly).
- ✓ At least one test case validated.
- ✓ Two trade-offs voiced (algorithm choice; efficiency consideration).
- ✓ A discussion of how this would scale.
- ✓ Acknowledgment of what would change in production.

What "great" looks like:
- ✓ All the above.
- ✓ Vectorized code throughout.
- ✓ Mention of monitoring / A/B testing implications.
- ✓ Awareness of position bias, calibration, online/offline parity.
- ✓ A connection to the broader ranking system.

---

## What to never do

- **Don't write nested for-loops over a DataFrame.** Pandas / numpy vectorization is the default.
- **Don't reach for deep learning by default.** Tree models are the right baseline. Defend why DL adds value if you go there.
- **Don't ignore the data side.** "How do you label?" "How do you split?" come up constantly.
- **Don't skip metrics.** They want to see you can evaluate, not just train.
- **Don't be silent.** Same as Big Data round — narrate constantly.

---

## Interview-ready checklist

- [ ] You can implement NDCG@k from memory.
- [ ] You can implement reciprocal rank from memory.
- [ ] You can implement pairwise hinge loss.
- [ ] You can describe pointwise vs pairwise vs listwise trade-offs.
- [ ] You write vectorized pandas code without thinking.
- [ ] You know `GroupShuffleSplit` for ranking train/test.
- [ ] You can sketch a two-tower retrieval model.
- [ ] You can use XGBoost / LightGBM `rank:ndcg`.
- [ ] You know the existence of position bias and at least one correction approach.
- [ ] You voice trade-offs for every choice.

---

**Next up:** [`04-ml-question-bank.md`](04-ml-question-bank.md) — 10 worked ML problems.
