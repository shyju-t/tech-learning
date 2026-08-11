# 03 — XGBoost

**The 60-second mental picture:** XGBoost is the production-grade gradient boosting framework that became the dominant tabular ML model around 2015. Same fundamental algorithm as standard GBT (file 02), with three key innovations: second-order gradients in split selection, principled L2 regularization on leaf weights, and a highly-optimized C++ implementation. For tabular ranking with engineered features, it's still the safe default in 2026.

---

## Why XGBoost matters

In 2025-2026, XGBoost is:
- The most-cited ML framework in Kaggle competitions.
- The first model most production teams reach for on tabular data.
- The default first-stage ranker at most search/recsys companies.
- Battle-tested at scale (MegaMart, Amazon, Microsoft Bing, LinkedIn, Uber, Airbnb).

If you don't know XGBoost in detail, you're missing the most-used production ML model.

---

## What's different from "vanilla" GBT

XGBoost extends standard gradient boosting in three meaningful ways:

### 1. Second-order Taylor expansion of the loss

Standard GBT uses only first-order gradient (slope). XGBoost uses both first AND second order (slope and curvature).

For loss `L(y, F)` and prediction `F`, expand around the current prediction:
```
L(y, F + Δ) ≈ L(y, F) + g·Δ + (1/2)·h·Δ²
```

Where `g = ∂L/∂F` (gradient) and `h = ∂²L/∂F²` (Hessian).

The optimal leaf weight then becomes:
```
w* = -Σ g / (Σ h + λ)
```

For squared loss: `h = 1` constant, so this collapses to standard GBT.
For log-loss: `h = p(1-p)` — tells us how confident we are; well-classified examples have small h.

This second-order info **gives more accurate splits** — the algorithm picks splits that benefit confident predictions.

### 2. L2 regularization on leaf weights

XGBoost objective:
```
Obj = Σ L(y_i, F(x_i)) + Σ Ω(tree_t)

Ω(tree) = γ × T + (1/2) × λ × Σ w²
```

Where:
- `γ` (`gamma`): cost per leaf (encourages fewer leaves).
- `λ` (`lambda`): L2 penalty on leaf weights (shrinks them).
- `T`: number of leaves.

This regularizes the tree itself, in addition to learning rate's implicit regularization. **Each tree is now solving a regularized optimization problem.**

### 3. Optimized implementation

- **Histogram-based splits** (`tree_method=hist`): bins continuous features upfront; finds splits in O(N) instead of O(N log N). Often 5-10× speedup.
- **Sparsity-aware split finding**: sparse matrices (one-hot encoded categoricals) handled efficiently.
- **Built-in handling of missing values**: each tree can split missing values to either branch based on which improves loss more.
- **Parallel tree building**: features split in parallel within a tree.
- **Out-of-core training**: very large datasets streamed from disk.
- **GPU support**: training and inference can run on GPUs.

---

## API basics

### DMatrix — the optimized data format

```python
import xgboost as xgb

dtrain = xgb.DMatrix(X_train, label=y_train)
dtest = xgb.DMatrix(X_test, label=y_test)
```

`DMatrix` is XGBoost's internal data structure. It pre-processes the data (sorts features, builds histograms) for fast training. You can pass numpy arrays, pandas DataFrames, scipy sparse matrices, even files on disk.

For ranking:
```python
dtrain = xgb.DMatrix(X_train, label=y_train)
dtrain.set_group(group_sizes_train)    # number of candidates per query
```

### Two interfaces

XGBoost has two APIs:

**Native interface**:
```python
params = {"objective": "rank:ndcg", "max_depth": 6, "eta": 0.1}
model = xgb.train(params, dtrain, num_boost_round=300,
                  evals=[(dtrain, "train"), (dval, "val")],
                  early_stopping_rounds=50)
preds = model.predict(dtest)
```

**Scikit-learn interface**:
```python
from xgboost import XGBClassifier, XGBRegressor, XGBRanker

model = XGBClassifier(n_estimators=300, learning_rate=0.1, max_depth=6)
model.fit(X_train, y_train, eval_set=[(X_val, y_val)], early_stopping_rounds=50)
preds = model.predict_proba(X_test)[:, 1]
```

For ranking, use `XGBRanker`:
```python
from xgboost import XGBRanker

model = XGBRanker(
    objective="rank:ndcg",
    n_estimators=500,
    learning_rate=0.1,
    max_depth=6,
)
model.fit(X_train, y_train, group=train_groups,
          eval_set=[(X_val, y_val)], eval_group=[val_groups])
```

The native interface gives finer control; the sklearn interface is easier for quick experimentation.

---

## Hyperparameters in detail

The big ones (in priority order):

### Tree complexity

| Parameter | Effect | Typical |
|-----------|--------|---------|
| `max_depth` | Max tree depth | 4-8 (not 10+!) |
| `min_child_weight` | Min Hessian sum per leaf (regularization) | 1-10 |
| `gamma` (`min_split_loss`) | Min loss reduction to split | 0-1 |

Deeper trees = more capacity = more overfitting risk. For ranking, 5-7 is standard.

### Boosting

| Parameter | Effect | Typical |
|-----------|--------|---------|
| `n_estimators` (or `num_boost_round`) | Max trees | 1000-10000 + early stopping |
| `learning_rate` (`eta`) | Step size | 0.01-0.1 |
| `early_stopping_rounds` | Stop if no val improvement | 50-200 |

The big lesson: never set `n_estimators` directly. Set it large; use early stopping.

### Regularization

| Parameter | Effect |
|-----------|--------|
| `reg_lambda` (`lambda`) | L2 penalty on leaf weights | 0-10 |
| `reg_alpha` (`alpha`) | L1 penalty on leaf weights (sparsity) | 0-1 |

L2 is the more useful regularizer for trees. L1 makes leaves sparse, less common.

### Sampling

| Parameter | Effect | Typical |
|-----------|--------|---------|
| `subsample` | Row sampling per tree | 0.5-1.0 |
| `colsample_bytree` | Column sampling per tree | 0.5-1.0 |
| `colsample_bylevel` | Column sampling per level | 0.5-1.0 |
| `colsample_bynode` | Column sampling per split | 0.5-1.0 |

Sampling adds randomness, like Random Forest. `subsample=0.8, colsample_bytree=0.8` is common.

### Tree building

| Parameter | Effect |
|-----------|--------|
| `tree_method` | `"hist"` (default), `"exact"`, `"gpu_hist"` |
| `grow_policy` | `"depthwise"` (default) or `"lossguide"` |
| `max_leaves` | Max leaves per tree (with `lossguide`) |

`tree_method="hist"` is the modern default — fast, accurate. `gpu_hist` for GPU.

### Objectives for ranking

| Objective | Approach |
|-----------|----------|
| `rank:ndcg` | LambdaMART optimizing NDCG |
| `rank:pairwise` | Pairwise loss (RankNet-style) |
| `rank:map` | Optimize MAP |

Use `rank:ndcg` for general ranking. (Covered fully in [`05-lambdamart.md`](05-lambdamart.md).)

---

## A complete ranking example

```python
import pandas as pd
import numpy as np
import xgboost as xgb
from sklearn.model_selection import GroupShuffleSplit

# Load data
df = pd.read_parquet("ranking_data.parquet")  # cols: query, item_id, label, features...

# Group-aware split
splitter = GroupShuffleSplit(test_size=0.2, random_state=42)
train_idx, val_idx = next(splitter.split(df, groups=df["query"]))
train_df = df.iloc[train_idx].sort_values("query")
val_df = df.iloc[val_idx].sort_values("query")

feature_cols = [c for c in df.columns if c not in ("query", "item_id", "label")]
X_train = train_df[feature_cols]
y_train = train_df["label"]
X_val = val_df[feature_cols]
y_val = val_df["label"]

# Group sizes (required for ranking)
train_groups = train_df.groupby("query").size().values
val_groups = val_df.groupby("query").size().values

# Train
model = xgb.XGBRanker(
    objective="rank:ndcg",
    n_estimators=2000,
    learning_rate=0.05,
    max_depth=6,
    min_child_weight=10,
    subsample=0.8,
    colsample_bytree=0.8,
    reg_lambda=1.0,
    tree_method="hist",
    eval_metric="ndcg@10",
    early_stopping_rounds=100,
    random_state=42,
)
model.fit(
    X_train, y_train,
    group=train_groups,
    eval_set=[(X_val, y_val)],
    eval_group=[val_groups],
    verbose=50,
)

# Predict
val_scores = model.predict(X_val)

# Compute NDCG@10 manually for verification
def ndcg_at_k(y_true, y_score, k=10):
    sorted_idx = np.argsort(-y_score)[:k]
    gains = y_true[sorted_idx]
    discounts = np.log2(np.arange(2, len(gains) + 2))
    dcg = np.sum(gains / discounts)
    
    sorted_true = np.sort(y_true)[::-1][:k]
    idcg_gains = sorted_true
    idcg = np.sum(idcg_gains / discounts[:len(idcg_gains)])
    return dcg / idcg if idcg > 0 else 0

# Per-query NDCG, mean across queries
val_df_with_score = val_df.assign(score=val_scores)
ndcgs = val_df_with_score.groupby("query").apply(
    lambda g: ndcg_at_k(g["label"].values, g["score"].values, k=10)
)
print(f"Mean NDCG@10: {ndcgs.mean():.4f}")
```

This is a production-shape ranker. Group-aware split, early stopping, modest hyperparameters, manual NDCG verification.

---

## Feature engineering for XGBoost

In addition to the GBT-general advice (file 02), XGBoost specifics:

### Use sparse matrices for one-hot

```python
from scipy.sparse import csr_matrix

X_sparse = csr_matrix(X_dense)
dtrain = xgb.DMatrix(X_sparse, label=y_train)
```

XGBoost has sparsity-aware split finding — sparse matrices train faster and use less memory.

### Native missing-value handling

```python
# Don't impute! XGBoost handles missing natively
X_with_nans = X.copy()
X_with_nans[X_with_nans < 0] = np.nan    # mark missing
dtrain = xgb.DMatrix(X_with_nans, label=y, missing=np.nan)
```

XGBoost learns at each split whether to send missing values left or right based on what minimizes loss.

### Categorical features

XGBoost (since 1.5) has native categorical support but it's *less mature* than LightGBM/CatBoost.

```python
df["category"] = df["category"].astype("category")
model = xgb.XGBRanker(enable_categorical=True, tree_method="hist", ...)
```

For high-cardinality categoricals, prefer LightGBM. For typical use, target encoding still works.

### Feature importance

```python
# Three importance types
import_gain = model.get_booster().get_score(importance_type="gain")
import_weight = model.get_booster().get_score(importance_type="weight")
import_cover = model.get_booster().get_score(importance_type="cover")
```

- **gain**: avg loss reduction when this feature is used (most informative).
- **weight**: number of splits using this feature (overweights high-cardinality).
- **cover**: average coverage when used (related to Hessian).

Use `gain`. Plot top features for interpretability.

### SHAP values for instance-level interpretation

```python
import shap

explainer = shap.TreeExplainer(model)
shap_values = explainer.shap_values(X_test)

# Per-prediction breakdown
shap.force_plot(explainer.expected_value, shap_values[0], X_test.iloc[0])
```

SHAP values: contribution of each feature to a specific prediction. Critical for debugging, A/B explainers, regulatory compliance.

---

## Hyperparameter tuning strategy

A practical approach (use Optuna or similar):

### Step 1: fix `learning_rate`, find optimal trees

```python
# Train with low learning_rate, large num_boost_round, early stopping
model.fit(..., learning_rate=0.05, n_estimators=5000, early_stopping_rounds=100)
best_iter = model.best_iteration
```

### Step 2: tune tree complexity

```python
# Grid or Bayesian search over:
# max_depth ∈ [4, 5, 6, 7, 8]
# min_child_weight ∈ [1, 5, 10, 20]
```

### Step 3: tune sampling

```python
# subsample ∈ [0.5, 0.7, 0.8, 1.0]
# colsample_bytree ∈ [0.5, 0.7, 0.8, 1.0]
```

### Step 4: tune regularization

```python
# reg_lambda ∈ [0, 1, 5, 10]
# reg_alpha ∈ [0, 0.1, 1]
```

### Step 5: lower learning_rate for final

```python
# Cut learning_rate by 2-5×, increase n_estimators correspondingly
final_model.fit(..., learning_rate=0.01, n_estimators=20000, early_stopping_rounds=200)
```

This produces 1-2% NDCG over rough hyperparameters. Don't over-tune — early stopping does most of the work.

---

## Strengths and weaknesses

**Strengths over plain GBT**:
- 5-50× faster training (histogram method, parallelism).
- Better regularization (L2 on leaf weights).
- Built-in sparsity, missing-value handling.
- Many objective functions out-of-the-box.
- GPU support.
- Excellent ecosystem (Python, R, Java, Spark, Dask).

**Weaknesses**:
- Categorical features less mature than LightGBM/CatBoost.
- Memory usage: stores DMatrix in addition to data.
- Hyperparameter sensitivity (less than older GBTs, but still meaningful).

**Strengths over LightGBM**:
- More mature; longer track record.
- Better documentation and ecosystem.
- More flexible objective functions.

**Weaknesses vs LightGBM**:
- Slower on very large datasets (100M+ rows).
- Worse for high-cardinality categoricals.

For most ranking problems: **XGBoost is the safe default**. Only switch to LightGBM if you have very large data or need native categorical handling, or to CatBoost if you have many high-cardinality categoricals.

---

## Where it fits in search ranking

XGBoost is typically:
- The **first-stage ranker** after retrieval.
- Optimizing `rank:ndcg` (LambdaMART).
- Trained nightly or weekly on click logs.
- Shipping after offline NDCG win + A/B test win.

Production examples (public knowledge):
- LinkedIn job search uses GBM-based ranking.
- Yelp uses XGBoost in their search.
- Many e-commerce search teams use XGBoost (Etsy, MegaMart, Amazon are public about this in talks).

For MegaMart specifically: highly likely XGBoost or an in-house GBT variant is in the stack.

---

## Interview probes

### Q1: "Walk me through how XGBoost differs from standard GBT."

**Answer**: "Three main differences:

1. **Second-order optimization**: standard GBT uses only the gradient. XGBoost uses gradient AND Hessian (second derivative). This gives better split selection — the optimal leaf weight becomes `-Σg / (Σh + λ)` instead of just sum of residuals. For squared loss, Hessian is constant so no benefit; for log-loss and ranking losses, it adds real signal about prediction confidence.

2. **L2 regularization on leaf weights**: XGBoost adds `(λ/2)·Σw²` to the objective. This shrinks leaf outputs and improves generalization. Combined with the per-leaf cost `γ`, you get explicit regularization that standard GBT lacks.

3. **Engineering**: histogram-based splitting (5-10× faster), sparsity-aware splits (sparse matrices), native missing-value handling, GPU support, distributed training. These are implementation wins; the algorithm benefits from them at scale.

The combination made XGBoost the dominant tabular ML model from ~2015 onward."

### Q2: "How would you tune XGBoost?"

**Answer**: "Phased tuning:

1. **First, find optimal n_estimators**: fix `learning_rate=0.1`, train with `n_estimators=5000` and `early_stopping_rounds=100`. The best iteration is your starting point.

2. **Tune tree complexity**: `max_depth` in [4-8], `min_child_weight` in [1-20]. These control individual tree capacity.

3. **Tune sampling**: `subsample` in [0.5-1.0], `colsample_bytree` in [0.5-1.0]. These add randomness, like Random Forest.

4. **Tune regularization**: `reg_lambda` in [0-10]. L2 on leaf weights.

5. **Final**: lower `learning_rate` to 0.01-0.05, increase `n_estimators` proportionally, retrain with longer early stopping. This gives the last 1-2%.

Tools: Optuna or Hyperopt for Bayesian search. Don't overdo it — early stopping does most of the work, and 1% improvement from tuning rarely matters in production where feature quality dominates."

### Q3: "What's the best tree_method to use?"

**Answer**: "The default in modern XGBoost is `tree_method='hist'` — histogram-based. It bins features upfront and only considers bin boundaries as split candidates. 5-10× faster than the legacy `'exact'` method, with negligible accuracy loss.

`'gpu_hist'` runs the histogram method on GPU. For very large datasets, this is dramatically faster — often 10× over CPU `hist`. Worth using when you have GPUs available.

`'exact'` evaluates every potential split. Slower but slightly more accurate on small datasets. Rarely used now.

For production: always `hist` (or `gpu_hist`). The accuracy cost is essentially zero."

### Q4: "How does XGBoost handle missing values?"

**Answer**: "Natively, by 'sparsity-aware split finding.' At each split, the algorithm tries sending all missing-value rows to the left child, computes the loss, then tries sending them to the right, computes the loss. Whichever direction reduces loss more becomes the 'default direction' for missing values at that split.

This is learned per-split — the same feature can have missing values go left at one split and right at another, depending on what helps.

In practice: don't impute missing values for XGBoost. Pass them as `np.nan` (with `missing=np.nan` in the DMatrix). The algorithm will learn the right behavior. Imputation can hurt performance because it removes the 'missing' information, which itself is often informative."

### Q5: "What objective would you use for ranking?"

**Answer**: "For most ranking problems: `objective='rank:ndcg'`. This is XGBoost's implementation of LambdaMART. The model trains gradient-boosted trees with NDCG-shaped gradient signals (lambdas), directly optimizing for NDCG@K.

Alternatives:
- `rank:pairwise`: simpler pairwise loss, ranks pairs correctly. Used to be popular; usually worse than `rank:ndcg`.
- `rank:map`: optimizes MAP. For binary relevance with multiple correct items.
- `binary:logistic`: standard binary classification. You'd use this for *pointwise* ranking (predict P(click), sort) — less effective than listwise.

For MegaMart-style ranking: `rank:ndcg` is the right starting point. Use graded relevance (multiple levels) to get the most out of NDCG."

### Q6: "Why should I use XGBoost over LightGBM (or vice versa)?"

**Answer**: "They're 95% the same algorithmically. Real differences:

**XGBoost wins on**:
- Maturity, ecosystem, tooling.
- Wider language support (R, Java, Spark, Dask).
- Slightly better default hyperparameters.
- More mature SHAP integration.

**LightGBM wins on**:
- Speed: 2-10× faster training on large data.
- Memory: lower footprint.
- Native categorical features (CatBoost is even better).
- Slightly better metrics on text-heavy ranking (anecdotally).

For a typical project starting fresh: I'd default to XGBoost because of ecosystem maturity. If I have very large data (>50M rows) or many high-cardinality categoricals, I'd switch to LightGBM. For small to medium data, the choice barely matters — pick whichever the team knows.

For ranking specifically, both have `rank:ndcg` / `lambdarank` objectives that work essentially identically."

### Q7: "How do you debug a poorly-performing XGBoost ranker?"

**Answer**: "Systematic checks:

1. **Train metric improving but val metric not**: classic overfitting. Reduce `max_depth`, increase `min_child_weight`, lower `learning_rate`, add `reg_lambda`.

2. **Both train and val plateau early**: underfitting. Increase `max_depth`, decrease `learning_rate` and increase `n_estimators`.

3. **Val metric oscillates**: too high `learning_rate` or noisy validation set. Lower learning rate; check if val set is large enough.

4. **Train fast, then val degrades**: classic overfitting. Use early stopping.

5. **Feature importance unbalanced**: one feature dominates. Could be leakage (especially target leakage). Investigate.

6. **NDCG@10 vs NDCG@100 differ wildly**: model good at first results but bad after. Could indicate calibration or top-K bias.

7. **Group-aware split missed**: if you accidentally used standard `train_test_split`, items from same query in both. Inflated metrics. Check splits.

8. **Position bias not handled**: model learns 'predict CTR by position.' Add position-corrected features or train at position 1.

The number-one cause in practice: bad train/test split (queries leaking) or feature leakage."

---

## Common pitfalls

### Setting `n_estimators` without early stopping

```python
model = xgb.XGBRanker(n_estimators=5000)
model.fit(...)    # trains all 5000 — guaranteed overfit
```

Always with early stopping.

### Using `binary:logistic` for ranking

It works, but ignores ranking structure. Use `rank:ndcg`.

### Forgetting to set group sizes

```python
model.fit(X_train, y_train)    # treats as classification, not ranking
```

For ranking, must call `set_group(...)` on DMatrix or pass `group=...` to fit.

### Treating the model as a black box

Look at feature importance, look at SHAP, look at top errors. Don't just trust the metric.

### Tuning hyperparameters without group-aware CV

Standard cross-validation leaks queries. Use `GroupKFold` for ranking CV.

### Old XGBoost installations

XGBoost 1.5+ has many improvements (categorical handling, faster hist, GPU). Stick to recent versions (2.x+ in 2026).

---

## XGBoost-specific tips for production

### Model serialization

```python
# JSON format (preferred — portable, human-readable)
model.save_model("model.json")
loaded = xgb.XGBRanker()
loaded.load_model("model.json")

# Binary (more compact)
model.save_model("model.bin")
```

JSON is preferred — readable, version-stable.

### Model size

A typical ranking model: ~1000 trees × 64 leaves × 100 features ≈ a few MB. Small enough for any serving setup.

For very compact models: increase `learning_rate`, decrease `n_estimators`, accept slight quality loss.

### Inference latency

XGBoost inference is fast: ~1-10 microseconds per item per tree, summed over trees. For 1000 items × 1000 trees, ~10ms. Bounded but not free.

For production: pre-compute predictions where possible (e.g., for items unlikely to change).

### Distributed training

For very large data:
```python
import xgboost.dask as dxgb

# Train on Dask cluster
result = dxgb.train(client, params, dtrain, num_boost_round=300, ...)
```

Or use Spark integration via `xgboost4j-spark`.

For most teams: single-machine training (with GPU) handles up to ~100M rows comfortably.

---

## Interview-ready checklist

- [ ] You can articulate XGBoost's three innovations over standard GBT.
- [ ] You know `tree_method="hist"` is the modern default.
- [ ] You always use early stopping.
- [ ] You set `objective="rank:ndcg"` for ranking.
- [ ] You handle missing values natively (don't impute).
- [ ] You tune in phases (n_estimators → tree complexity → sampling → regularization).
- [ ] You compare XGBoost to LightGBM on speed/categorical/maturity axes.
- [ ] You know feature importance types (gain, weight, cover).
- [ ] You can write a complete ranking training pipeline with group-aware split.

---

**Next up:** [`04-lightgbm.md`](04-lightgbm.md) — LightGBM specifics: leaf-wise splitting, native categoricals, when to switch.
