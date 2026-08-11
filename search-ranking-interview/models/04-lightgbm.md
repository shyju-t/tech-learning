# 04 — LightGBM

**The 60-second mental picture:** LightGBM is Microsoft's gradient boosting framework — same fundamental algorithm as XGBoost, with two distinguishing differences: leaf-wise tree growth (instead of level-wise) and native categorical feature handling. The result: 2-10× faster training on large data, better metrics on high-cardinality categoricals, slightly more sensitive to overfitting on small data. For ranking at scale, it's often the production choice.

---

## What's different from XGBoost

The two big differences:

### 1. Leaf-wise tree growth

**XGBoost (level-wise)**: at each level, expand all nodes simultaneously. The tree grows like a balanced binary tree.

```
Level 0:        [root]
Level 1:    [A]      [B]
Level 2:  [C][D]   [E][F]    ← all four nodes expand together
```

**LightGBM (leaf-wise / best-first)**: pick the leaf with the highest gain and expand it next. The tree can be very unbalanced.

```
Step 1:        [root]
Step 2:    [A]      [B]
Step 3:    [A]      [B]
                   /  \
                  [E]  [F]   ← only the high-gain leaf expanded
```

**Why leaf-wise wins**: it focuses computational effort on the most-informative splits. Same `max_leaves` budget produces lower training loss.

**Why leaf-wise can lose**: it can find rules that overfit on small data. With unbalanced trees, the model can carve out tiny regions for specific training examples.

The fix: control via `num_leaves` (instead of `max_depth`) and add depth limits.

### 2. Histogram-based with native categoricals

LightGBM bins continuous features into histograms (XGBoost does too with `tree_method='hist'`). LightGBM's histogram implementation is highly optimized and was the first to make this scalable.

For categoricals: LightGBM can split on a *subset* of categories without one-hot encoding. The algorithm:

1. Sort categories by their target mean.
2. Find the optimal split as a partition of the sorted category list.

This is theoretically optimal under sum-objective (per Fisher 1958). For high-cardinality categoricals like `seller_id` or `query_id`, this is a real win — no feature explosion from one-hot, no leakage from manual target encoding.

---

## API basics

### Native interface

```python
import lightgbm as lgb

train_data = lgb.Dataset(X_train, label=y_train)
val_data = lgb.Dataset(X_val, label=y_val, reference=train_data)

params = {
    "objective": "lambdarank",
    "metric": "ndcg",
    "ndcg_eval_at": [10],
    "num_leaves": 63,
    "learning_rate": 0.05,
    "feature_fraction": 0.8,
    "bagging_fraction": 0.8,
    "bagging_freq": 5,
    "verbose": -1,
}

model = lgb.train(
    params,
    train_data,
    num_boost_round=2000,
    valid_sets=[val_data],
    callbacks=[lgb.early_stopping(100), lgb.log_evaluation(50)],
)
```

For ranking, you must set `group`:

```python
train_data = lgb.Dataset(X_train, label=y_train, group=train_groups)
val_data = lgb.Dataset(X_val, label=y_val, group=val_groups, reference=train_data)

params = {
    "objective": "lambdarank",
    "metric": "ndcg",
    "ndcg_eval_at": [10, 20],
    "label_gain": [0, 1, 3, 7, 15],    # gain per relevance level
    ...
}
```

### Scikit-learn interface

```python
from lightgbm import LGBMClassifier, LGBMRegressor, LGBMRanker

model = LGBMRanker(
    objective="lambdarank",
    n_estimators=2000,
    learning_rate=0.05,
    num_leaves=63,
    max_depth=-1,
    min_child_samples=20,
    reg_lambda=1.0,
    feature_fraction=0.8,
    bagging_fraction=0.8,
    metric="ndcg",
    eval_at=[10, 20],
)

model.fit(
    X_train, y_train,
    group=train_groups,
    eval_set=[(X_val, y_val)],
    eval_group=[val_groups],
    callbacks=[lgb.early_stopping(100)],
)
```

Functionally identical to native; pick based on which API you prefer.

---

## Hyperparameters specific to LightGBM

Most overlap with XGBoost. Critical differences:

### `num_leaves` instead of `max_depth`

LightGBM uses leaf-wise growth, so `max_depth` is less meaningful. The complexity knob is `num_leaves`:

- `num_leaves=31` (default): fairly conservative.
- `num_leaves=63`: moderate complexity. Good for medium datasets.
- `num_leaves=127, 255`: high complexity. Use with regularization.

You can also set `max_depth` as a safety bound, but `num_leaves` is the primary control.

**Rule of thumb**: `num_leaves ≤ 2^max_depth`. For depth 6, leaves up to 64.

### `min_data_in_leaf` (`min_child_samples`)

Critical for preventing overfitting in leaf-wise growth. With small leaves, LightGBM creates tiny rules.

- Small data (10k rows): `min_data_in_leaf=20-50`.
- Medium (100k-1M): `min_data_in_leaf=50-200`.
- Large (10M+): `min_data_in_leaf=200+`.

Higher values = less overfitting but more bias.

### `bagging_fraction` and `bagging_freq`

Subsample rows per iteration:

```python
"bagging_fraction": 0.8,    # use 80% of rows
"bagging_freq": 5,           # resample every 5 iterations
```

Set both — `bagging_fraction` alone does nothing (you need `bagging_freq > 0`).

### `feature_fraction`

Like `colsample_bytree` in XGBoost — subset of features per tree:

```python
"feature_fraction": 0.8,    # 80% of features per tree
```

### Categorical handling

```python
# Pass categorical columns by index or name
train_data = lgb.Dataset(
    X_train, label=y_train, group=train_groups,
    categorical_feature=["category", "seller_id", "country"],
)
```

LightGBM handles them natively — no encoding needed. For very high-cardinality (>10k unique values), set `min_data_per_group` to prevent overfitting.

```python
"min_data_per_group": 100,     # min samples per category branch
"max_cat_to_onehot": 4,         # one-hot for tiny categoricals (<=4 levels)
```

---

## Strengths and weaknesses

**Strengths over XGBoost**:
- 2-10× faster on large datasets (>10M rows).
- Lower memory usage.
- Native categorical handling (much better for high-cardinality).
- Built-in support for streaming / partial fit (some).

**Weaknesses vs XGBoost**:
- Leaf-wise can overfit on small data — needs more careful tuning.
- Less mature ecosystem (still very mature; just less so).
- Slightly less polished GPU support.

**LightGBM vs CatBoost**:
- LightGBM is faster on most data.
- CatBoost handles categoricals slightly better (no leakage in target encoding).
- CatBoost often works better out-of-the-box; LightGBM benefits from tuning.

For a typical MegaMart-scale ranking project:
- **LightGBM** if data is large and has many categoricals.
- **XGBoost** if data is medium and ecosystem maturity matters.
- **CatBoost** if categoricals dominate and you want minimal tuning.

---

## A complete ranking example

```python
import pandas as pd
import numpy as np
import lightgbm as lgb
from sklearn.model_selection import GroupShuffleSplit

# Load
df = pd.read_parquet("ranking_data.parquet")

# Group-aware split
splitter = GroupShuffleSplit(test_size=0.2, random_state=42)
train_idx, val_idx = next(splitter.split(df, groups=df["query"]))
train_df = df.iloc[train_idx].sort_values("query")
val_df = df.iloc[val_idx].sort_values("query")

feature_cols = [c for c in df.columns if c not in ("query", "item_id", "label")]
categorical_cols = ["category", "seller_id", "country"]    # high-cardinality

X_train = train_df[feature_cols]
y_train = train_df["label"]
X_val = val_df[feature_cols]
y_val = val_df["label"]

train_groups = train_df.groupby("query").size().values
val_groups = val_df.groupby("query").size().values

# Convert categoricals to category dtype
for col in categorical_cols:
    X_train[col] = X_train[col].astype("category")
    X_val[col] = X_val[col].astype("category")

# Train
model = lgb.LGBMRanker(
    objective="lambdarank",
    metric="ndcg",
    eval_at=[10, 20],
    label_gain=[0, 1, 3, 7, 15],   # for relevance levels 0,1,2,3,4
    
    n_estimators=3000,
    learning_rate=0.05,
    num_leaves=63,
    max_depth=-1,
    min_child_samples=50,
    
    feature_fraction=0.8,
    bagging_fraction=0.8,
    bagging_freq=5,
    reg_lambda=1.0,
    
    random_state=42,
    verbose=-1,
)

model.fit(
    X_train, y_train,
    group=train_groups,
    eval_set=[(X_val, y_val)],
    eval_group=[val_groups],
    categorical_feature=categorical_cols,
    callbacks=[lgb.early_stopping(100), lgb.log_evaluation(50)],
)

print(f"Best iteration: {model.best_iteration_}")

# Predict
val_scores = model.predict(X_val)

# Manual NDCG verification
def ndcg_at_k(y_true, y_score, k=10):
    sorted_idx = np.argsort(-y_score)[:k]
    gains = y_true[sorted_idx]
    discounts = np.log2(np.arange(2, len(gains) + 2))
    dcg = np.sum(gains / discounts)
    
    ideal = np.sort(y_true)[::-1][:k]
    idcg = np.sum(ideal / discounts[:len(ideal)])
    return dcg / idcg if idcg > 0 else 0

val_df_with_score = val_df.assign(score=val_scores)
ndcgs = val_df_with_score.groupby("query").apply(
    lambda g: ndcg_at_k(g["label"].values, g["score"].values, k=10)
)
print(f"Mean NDCG@10: {ndcgs.mean():.4f}")
```

This is production-shape. Note `categorical_feature` parameter — LightGBM treats those columns specially.

---

## Feature engineering for LightGBM

Mostly same as XGBoost. Specific:

### Categorical features done right

```python
# DON'T one-hot encode high-cardinality features for LightGBM
# DON'T target-encode either (LightGBM does it better natively)

# DO mark them as category
df["seller_id"] = df["seller_id"].astype("category")

# Pass to LightGBM
model.fit(X, y, categorical_feature=["seller_id"])
```

Or globally via Dataset:
```python
data = lgb.Dataset(X, label=y, categorical_feature=["seller_id"])
```

### Missing values

Native handling, like XGBoost. Pass `np.nan` directly.

### Feature interactions

LightGBM doesn't need explicit interactions. The leaf-wise growth naturally finds them.

### Feature importance

```python
# Three types
import_gain = model.feature_importances_   # gain
import_split = model.booster_.feature_importance(importance_type="split")
```

`gain` is the more interpretable choice (loss reduction); `split` counts splits per feature.

---

## Hyperparameter tuning for LightGBM

A practical sequence:

### 1. Set baselines

```python
# Conservative defaults
{
    "num_leaves": 31,
    "learning_rate": 0.05,
    "min_child_samples": 50,
    "feature_fraction": 0.9,
    "bagging_fraction": 0.9,
    "bagging_freq": 5,
}
```

Train with `num_boost_round=5000` and early stopping; record best iteration.

### 2. Tune `num_leaves` × `min_child_samples`

These interact. Try a small grid:
- `num_leaves`: 15, 31, 63, 127
- `min_child_samples`: 20, 50, 100, 200

Pick the combo with best val NDCG.

### 3. Tune sampling

- `feature_fraction`: 0.7, 0.8, 0.9, 1.0
- `bagging_fraction`: 0.7, 0.8, 0.9, 1.0

### 4. Tune regularization

- `reg_lambda`: 0, 0.1, 1, 10
- `min_split_gain`: 0, 0.01, 0.1

### 5. Final pass with lower learning rate

```python
"learning_rate": 0.01,
"n_estimators": 20000,    # with early stopping
```

For Optuna users:

```python
import optuna

def objective(trial):
    params = {
        "objective": "lambdarank",
        "metric": "ndcg",
        "num_leaves": trial.suggest_int("num_leaves", 15, 255),
        "learning_rate": trial.suggest_float("learning_rate", 0.01, 0.3, log=True),
        "min_child_samples": trial.suggest_int("min_child_samples", 10, 300),
        "feature_fraction": trial.suggest_float("feature_fraction", 0.5, 1.0),
        "bagging_fraction": trial.suggest_float("bagging_fraction", 0.5, 1.0),
        "reg_lambda": trial.suggest_float("reg_lambda", 1e-3, 10.0, log=True),
    }
    model = lgb.train(...)
    return val_ndcg

study = optuna.create_study(direction="maximize")
study.optimize(objective, n_trials=100)
```

50-100 trials usually enough for good hyperparameters.

---

## Where it fits in search ranking

LightGBM is increasingly the production default for large-scale ranking:

- **MegaMart, Alibaba, Yandex, Microsoft Bing**: well-known LightGBM users for ranking.
- **Kaggle**: dominant in tabular ranking competitions.
- **Booking.com**: GBM-based ranking for hotel search.

The pattern: large-scale (millions of queries, billions of rows of training data), heavy categorical features (seller, category, region), tight latency budget. LightGBM hits all three sweet spots.

---

## Interview probes

### Q1: "When would you use LightGBM over XGBoost?"

**Answer**: "Three situations push me to LightGBM:

1. **Large data**: anything over ~50M training rows. LightGBM's histogram method and leaf-wise growth are 2-10× faster. At MegaMart-scale, this matters — overnight training instead of week-long training.

2. **High-cardinality categoricals**: features like `seller_id`, `category_id` with millions of unique values. LightGBM's native categorical handling beats one-hot or manual target encoding by avoiding feature explosion and leakage.

3. **Memory constraints**: LightGBM uses 30-50% less memory. For training on a single machine with limited RAM, this opens the door to larger datasets.

Otherwise, I default to XGBoost — more mature ecosystem, slightly more stable defaults. The choice rarely matters by more than 0.5% NDCG."

### Q2: "What's leaf-wise tree growth and what's the trade-off?"

**Answer**: "Standard GBM grows trees level-by-level — every node at depth N is expanded before any at depth N+1. LightGBM grows leaf-by-leaf — at each step, expand the leaf with the highest gain.

Trade-off:
- **Win**: leaf-wise produces lower training loss for the same number of leaves. The algorithm spends compute on the most-informative splits.
- **Loss**: leaf-wise can produce very unbalanced trees that overfit on small data. The model can carve out tiny regions for specific training examples.

The fix is using `num_leaves` (the actual capacity knob) instead of `max_depth`, and `min_child_samples` to prevent tiny leaves.

For >100k training rows, leaf-wise is generally better. For <10k rows, the overfitting risk dominates and you're often better off with XGBoost's level-wise."

### Q3: "How does LightGBM handle categorical features?"

**Answer**: "Two ways:

1. **For low cardinality (<= max_cat_to_onehot, default 4)**: it does one-hot encoding internally. Same as the manual approach, just transparent.

2. **For high cardinality**: it sorts the unique categories by their target mean (or for ranking, by some accumulated gradient signal), then finds the optimal split as a binary partition of the sorted list.

This is theoretically the optimal split criterion under a sum objective (Fisher 1958). The algorithm doesn't need to try every possible subset of categories — it just needs to find the optimal cut in the sorted list, which is O(N).

Compared to manual target encoding: no leakage (the gradient-based sorting is integrated into training), no need for cross-fold encoding tricks, no feature explosion.

Compared to one-hot: doesn't bloat the feature space, doesn't lose 'category interaction' information.

This is why LightGBM is preferred for ranking with high-cardinality categoricals like `seller_id`, `query_normalized`, etc."

### Q4: "What's `min_child_samples` and why does it matter?"

**Answer**: "`min_child_samples` (or `min_data_in_leaf`) sets the minimum number of training rows per leaf. It's a regularizer that prevents the algorithm from creating tiny leaves that overfit.

For LightGBM specifically, with leaf-wise growth, this is *critical*. Without it, the algorithm will keep splitting until leaves contain only 1-2 examples — pure overfitting.

Rule of thumb:
- 10k rows: min_child_samples = 20-50
- 100k rows: 50-100
- 1M rows: 100-300
- 100M rows: 1000+

A larger value = stronger regularization = simpler trees. If your model overfits, this is the first knob to turn up. If it underfits, turn it down.

In XGBoost the equivalent is `min_child_weight`, which is min sum-of-Hessian instead of min count. Same idea, different units."

### Q5: "Walk me through how LightGBM achieves its speed."

**Answer**: "Three main techniques:

1. **Histogram-based splits**: instead of evaluating every possible split point, bin features into ~256 buckets upfront. Find splits by examining bucket boundaries. This reduces the per-split cost from O(N) to O(256). XGBoost does this too with `tree_method='hist'`.

2. **Gradient-based One-Side Sampling (GOSS)**: when computing gradients, downsample examples with small gradients (already-confident predictions). The intuition: examples the model is sure about don't add much information. This reduces training data effectively without much accuracy loss.

3. **Exclusive Feature Bundling (EFB)**: many sparse features (like one-hot encoded categoricals) are mutually exclusive — at most one is non-zero per row. Bundle them into a single feature, reducing feature count without loss of information.

Combined with leaf-wise growth (which finds the most informative splits first), LightGBM trains 2-10× faster than XGBoost on large datasets, with comparable or slightly better accuracy."

### Q6: "How does LightGBM's `lambdarank` differ from XGBoost's `rank:ndcg`?"

**Answer**: "Functionally identical — both implement LambdaMART with NDCG-shaped gradients. Both fit the same family of models with very similar APIs.

Minor implementation details:
- LightGBM lets you specify `label_gain` per relevance level (e.g., `[0, 1, 3, 7, 15]` for graded relevance).
- LightGBM's default `lambdarank` parameters are slightly different from XGBoost's defaults.
- `eval_at` lists the K values for NDCG@K evaluation; XGBoost uses different syntax.

In practice, an XGBoost ranker and a LightGBM ranker trained on the same data with comparable hyperparameters will produce nearly identical NDCG (within 0.5%). The choice is operational, not algorithmic."

### Q7: "What's GOSS and why is it useful?"

**Answer**: "GOSS = Gradient-based One-Side Sampling. It's LightGBM's data sampling technique.

Standard sampling (`bagging`): randomly subsample rows. Each iteration sees a random 80% of data.

GOSS: keep ALL rows with high gradients (model is uncertain about them); randomly sample a fraction of rows with low gradients (model is confident). Combine.

The intuition: high-gradient examples are where the model is making mistakes; they carry more information per sample. Low-gradient examples are already well-fit; their gradient signal is small.

By keeping all high-gradient and downsampling low-gradient, you preserve the informative signal while reducing total computation.

GOSS is on by default in LightGBM (`boosting='goss'` was the default; in newer versions, `gbdt` with bagging is more common). For most uses, you don't tune it directly — it's a behind-the-scenes optimization."

---

## Common pitfalls

### Setting `max_depth` instead of `num_leaves`

LightGBM uses leaf-wise growth. `max_depth` only acts as a safety bound. The capacity knob is `num_leaves`.

```python
# Less effective
"max_depth": 6     # might not even kick in
# Better
"num_leaves": 63    # primary control
```

Optionally combine: `num_leaves=63, max_depth=8`.

### Forgetting `bagging_freq`

```python
"bagging_fraction": 0.8     # alone, this does nothing!
"bagging_freq": 5           # need this too
```

You need both for row sampling to actually work.

### Not setting `min_child_samples`

For small data, leaf-wise overfits aggressively. Set `min_child_samples` to a reasonable value (50+) to prevent tiny leaves.

### Forgetting `categorical_feature`

```python
# Pandas with category dtype
X["seller_id"] = X["seller_id"].astype("category")
model.fit(X, y)    # may or may not detect — be explicit
```

Better: pass `categorical_feature=["seller_id"]` to fit/Dataset.

### Comparing LightGBM and XGBoost with default parameters

Their defaults differ. To compare fairly, match key parameters:
- Match `num_leaves` (LGB) and `2^max_depth` (XGB).
- Match `learning_rate`.
- Match early stopping.

Otherwise, the comparison reflects defaults, not algorithm differences.

### Ignoring early stopping

Same as XGBoost. Always.

```python
model.fit(..., callbacks=[lgb.early_stopping(stopping_rounds=100)])
```

### Using too small `num_leaves` after tuning

It's tempting to tune to "the smallest model that's competitive." But for most production cases, going from `num_leaves=31` to `num_leaves=63` gives 0.5-1% NDCG at minimal extra cost. Only optimize down for genuine size constraints.

---

## Production tips

### Model serialization

```python
# Native format
model.booster_.save_model("model.txt")
loaded = lgb.Booster(model_file="model.txt")

# Or pickle (less portable but easier for sklearn API)
import joblib
joblib.dump(model, "model.pkl")
loaded = joblib.load("model.pkl")
```

### Inference latency

LightGBM inference is fast — comparable to XGBoost. ~1-10 microseconds per item per tree.

For production: pre-compute predictions or batch where possible.

### Distributed training

LightGBM has built-in distributed training:
```bash
lightgbm config=train.conf machines=10.0.0.1:12400,10.0.0.2:12400
```

Or via dask:
```python
from lightgbm.dask import DaskLGBMRanker
model = DaskLGBMRanker(...)
```

For very large datasets (>1B rows), this is the way.

### GPU training

```python
"device": "gpu",
"gpu_platform_id": 0,
"gpu_device_id": 0,
```

LightGBM GPU support is decent but less polished than XGBoost's. For production GPU training, evaluate both.

---

## Interview-ready checklist

- [ ] You can articulate leaf-wise vs level-wise growth.
- [ ] You can explain LightGBM's native categorical handling.
- [ ] You set `num_leaves` (not `max_depth`) as primary control.
- [ ] You set `min_child_samples` to prevent overfitting in leaf-wise.
- [ ] You use `bagging_fraction` + `bagging_freq` together.
- [ ] You can compare LightGBM to XGBoost on speed/categorical/maturity.
- [ ] You know GOSS for data sampling efficiency.
- [ ] You know `lambdarank` is the ranking objective.

---

**Next up:** [`05-lambdamart.md`](05-lambdamart.md) — the ranking-specific GBM that powers most production search rankers.
