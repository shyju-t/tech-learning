# 02 — Gradient Boosted Trees (GBT)

**The 60-second mental picture:** GBTs train trees *sequentially*, where each new tree fixes the mistakes of the previous ones. Start with a constant prediction. Compute residuals (errors). Train a tree to predict the residuals. Add the tree's predictions to your running prediction (scaled by learning rate). Repeat. After N trees, your prediction is the sum of all tree outputs. This iterative correction is what makes GBTs the dominant tabular ML model.

---

## The mental picture, stretched

Imagine you're predicting click probability. Start with a guess: 0.05 (the average click rate).

For each training example, your error is `actual - 0.05`. Some are 0.95 (clicked, you said 0.05); most are -0.05 (didn't click).

**Train a small tree to predict these errors.** This tree learns: "examples at high positions with high CTR features have positive residuals; examples at low positions with low CTR features have negative residuals." It might output ±0.1 corrections.

**Update your running prediction**: `prediction = 0.05 + 0.1 × tree_1(x)`. The 0.1 is the learning rate — we don't trust any single tree fully.

Now compute residuals *against this new prediction*. Train tree 2 on those residuals. Add it: `prediction = 0.05 + 0.1 × tree_1(x) + 0.1 × tree_2(x)`.

Repeat 100-1000 times. Each tree corrects what the previous ones missed. Final prediction is the cumulative sum.

This is gradient boosting in 3 lines:

```python
prediction = constant
for iteration in range(N):
    residuals = compute_gradient(loss, y, prediction)
    tree = fit_tree(X, residuals)
    prediction += learning_rate * tree.predict(X)
```

The "gradient" part: residuals are actually the *negative gradient* of the loss with respect to the predictions. Different losses give different residuals. For squared error: residuals are `y - prediction`. For log-loss: residuals are `y - sigmoid(prediction)`. For ranking: residuals are LambdaRank's "lambdas."

---

## Why this works

Three observations make GBTs powerful:

### 1. Bias-variance trade-off

Single deep trees have low bias (capture complex patterns) but high variance (unstable).

Single shallow trees have low variance but high bias (miss patterns).

Boosting **shallow trees sequentially** keeps variance low (each tree is small) while reducing bias (each tree picks up new patterns).

### 2. Sequential correction is principled

Each tree minimizes the residual error. In gradient descent terms: each tree takes a step toward minimizing the loss, with the step direction determined by the gradient.

### 3. Ensembles average out errors

Even if individual trees are imperfect, summing many of them produces a stable estimate. The weighted sum smooths out individual tree noise.

---

## The math (intuition)

For a loss function `L(y, F(x))` where `F` is our prediction:

**Gradient boosting fits each tree to the negative gradient of the loss.**

```
F_0(x) = arg min_c Σ L(y_i, c)        # initial constant prediction
For m = 1 to M:
    r_im = -∂L / ∂F(x_i)               # negative gradient (residual)
    h_m = fit_tree(X, r_im)             # tree predicts gradient
    γ_m = arg min_γ Σ L(y_i, F_{m-1}(x_i) + γ × h_m(x_i))   # line search
    F_m(x) = F_{m-1}(x) + ν × γ_m × h_m(x)    # ν = learning rate
```

For specific losses, this collapses nicely:

### Squared error (regression)

`L(y, F) = (y - F)²/2`
Gradient: `-(y - F) = F - y`
Negative gradient: `y - F`

So the residuals literally ARE the prediction errors. Each tree fits the errors.

### Log-loss (binary classification)

`L(y, F) = log(1 + exp(-(2y-1)F))` for `y ∈ {0, 1}`

Gradient (with `p = sigmoid(F)`): `-(y - p)`
Negative gradient: `y - p`

The "pseudo-residuals" are `(y - p)` — the difference between the true label and the predicted probability. Same intuitive shape as squared error.

### Ranking (LambdaMART)

For pairs (i, j) where `y_i > y_j`, the gradient is approximated by:
```
λ_i - λ_j = -|ΔNDCG_{ij}| × σ(F_j - F_i)
```

Where ΔNDCG is the change in NDCG if items i and j swap positions. Items swapped to fix high-NDCG-impact errors get bigger gradient signals.

This is the genius of LambdaMART. (Covered fully in [`05-lambdamart.md`](05-lambdamart.md).)

---

## From-scratch implementation

A minimal gradient boosted regressor:

```python
import numpy as np
from sklearn.tree import DecisionTreeRegressor


class SimpleGBM:
    def __init__(self, n_estimators=100, learning_rate=0.1, max_depth=3):
        self.n_estimators = n_estimators
        self.learning_rate = learning_rate
        self.max_depth = max_depth
        self.trees = []
        self.initial_prediction = None
    
    def fit(self, X, y):
        # Initial prediction: mean of y (minimizes squared error)
        self.initial_prediction = np.mean(y)
        prediction = np.full(len(y), self.initial_prediction)
        
        for i in range(self.n_estimators):
            residuals = y - prediction         # negative gradient of squared loss
            
            tree = DecisionTreeRegressor(max_depth=self.max_depth)
            tree.fit(X, residuals)
            
            tree_preds = tree.predict(X)
            prediction += self.learning_rate * tree_preds
            
            self.trees.append(tree)
            
            if (i+1) % 10 == 0:
                mse = np.mean((y - prediction)**2)
                print(f"Iteration {i+1}: MSE = {mse:.4f}")
    
    def predict(self, X):
        prediction = np.full(len(X), self.initial_prediction)
        for tree in self.trees:
            prediction += self.learning_rate * tree.predict(X)
        return prediction


# Use:
np.random.seed(42)
X = np.random.randn(1000, 5)
y = X[:, 0] + 2*X[:, 1]**2 - 0.5*X[:, 2] + np.random.randn(1000)*0.1

model = SimpleGBM(n_estimators=100, learning_rate=0.1, max_depth=3)
model.fit(X, y)
preds = model.predict(X)
print(f"Final R²: {1 - np.var(y - preds)/np.var(y):.4f}")
```

For binary classification, swap residuals to `y - sigmoid(F)`:

```python
def fit_binary(self, X, y):
    # Initial: log-odds of mean
    p = np.mean(y)
    self.initial_prediction = np.log(p / (1 - p))    # log-odds
    
    F = np.full(len(y), self.initial_prediction)
    
    for i in range(self.n_estimators):
        p_pred = 1 / (1 + np.exp(-F))           # sigmoid
        residuals = y - p_pred                   # neg gradient of log-loss
        
        tree = DecisionTreeRegressor(max_depth=self.max_depth)
        tree.fit(X, residuals)
        
        F += self.learning_rate * tree.predict(X)
        self.trees.append(tree)
    
    self.is_classifier = True

def predict_proba(self, X):
    F = np.full(len(X), self.initial_prediction)
    for tree in self.trees:
        F += self.learning_rate * tree.predict(X)
    return 1 / (1 + np.exp(-F))
```

This is conceptually how XGBoost and LightGBM work, with significant optimizations on top: histogram-based splits, second-order gradients, regularization terms, etc.

---

## Production usage (sklearn baseline)

```python
from sklearn.ensemble import GradientBoostingRegressor, GradientBoostingClassifier

# Regression
model = GradientBoostingRegressor(
    n_estimators=300,
    learning_rate=0.1,
    max_depth=5,
    min_samples_leaf=20,
    subsample=0.8,        # row sampling — adds randomness
    random_state=42,
)
model.fit(X_train, y_train)
preds = model.predict(X_test)

# Classification
clf = GradientBoostingClassifier(
    n_estimators=300, learning_rate=0.1, max_depth=5,
    subsample=0.8, random_state=42,
)
clf.fit(X_train, y_train)
probas = clf.predict_proba(X_test)[:, 1]
```

For production: **don't use sklearn's `GradientBoostingX`.** It's a reference implementation, slow and lacking modern features. Use XGBoost or LightGBM (covered in next files).

---

## The XGBoost twist: second-order gradients

Standard GBT uses first-order gradients. XGBoost uses both gradient AND Hessian (second derivative).

### Why it matters

For squared loss, second-order is constant — same as first-order method.

For log-loss and other losses, second-order gives:
- Better split selection (uses curvature).
- More principled regularization.
- Newton's method-like updates.

The split criterion in XGBoost is not just gain — it's:
```
gain = (1/2) × [(Σ_left g_i)² / (Σ_left h_i + λ) + (Σ_right g_i)² / (Σ_right h_i + λ) − (Σ g_i)² / (Σ h_i + λ)] − γ
```

Where `g_i` is the gradient, `h_i` is the Hessian, `λ` and `γ` are regularization parameters. The intuition: don't just use sum-of-residuals; weight by how confident we are (Hessian).

This is XGBoost's core innovation. Detailed in [`03-xgboost.md`](03-xgboost.md).

---

## Hyperparameters that matter

The tradeoffs are different from a single tree:

| Parameter | Role | Tuning |
|-----------|------|--------|
| `n_estimators` (num_boost_round) | How many trees | 100-10000; **use early stopping** |
| `learning_rate` (eta) | How much to weight each tree | 0.01-0.3; smaller needs more trees |
| `max_depth` | Per-tree complexity | 3-8 typically (not deep!) |
| `min_child_weight` | Min "weight" per leaf | 1-10 |
| `subsample` | Row sampling per tree | 0.5-1.0 |
| `colsample_bytree` | Column sampling per tree | 0.5-1.0 |
| `reg_lambda`, `reg_alpha` | L2/L1 regularization | 0-10 |

### The bias-variance tradeoff

GBTs overfit when:
- Trees too deep.
- Too many trees.
- Learning rate too high.

GBTs underfit when:
- Trees too shallow.
- Too few trees.
- Learning rate too low.

**The standard recipe**: small `learning_rate` (0.05-0.1), modest `max_depth` (4-6), many `n_estimators` (500-3000) with **early stopping** on validation set.

```python
model.fit(
    X_train, y_train,
    eval_set=[(X_val, y_val)],
    early_stopping_rounds=50,    # stop if val doesn't improve in 50 rounds
)
```

Early stopping is the key to robust training.

---

## Feature engineering for GBTs

Mostly the same as decision trees — GBTs inherit their behavior:

- **No feature scaling needed.**
- **Mixed numeric and categorical OK** (with proper encoding).
- **Missing values handled natively** (in XGBoost/LightGBM).
- **Robust to outliers**: a few extreme values won't dominate; tree splits handle them.

Specific considerations for ranking:

### Aggregate features

```python
# Item-level CTR
df["item_ctr"] = df.groupby("item_id")["clicked"].transform("mean")

# Query-item CTR
df["qi_ctr"] = df.groupby(["query", "item_id"])["clicked"].transform("mean")

# Position-corrected CTR
position_avg = df.groupby("position")["clicked"].mean()
df["expected_ctr"] = df["position"].map(position_avg)
df["ctr_corrected"] = df["item_ctr"] / df["expected_ctr"]
```

These are *exactly* the kind of features GBTs eat up. The tree can learn rules like "if item_ctr > 0.05 AND position > 5, predict high relevance."

### Target encoding for categoricals

```python
# For high-cardinality categoricals — encode by mean target
def target_encode(df_train, df_val, col, target):
    means = df_train.groupby(col)[target].mean()
    global_mean = df_train[target].mean()
    df_val[f"{col}_target_enc"] = df_val[col].map(means).fillna(global_mean)
    return df_val
```

Beware leakage: compute on training data only; apply to val/test. Or use cross-fold target encoding.

### Time-decay features

```python
# Recent CTR (weights recent events more)
def decay_ctr(df, decay=0.1):
    df = df.sort_values("timestamp")
    weights = np.exp(-decay * (df["timestamp"].max() - df["timestamp"]).dt.days)
    return (df["clicked"] * weights).sum() / weights.sum()
```

Common in ranking: items popular *recently* get higher signal than items popular long ago.

### What NOT to do

- **Don't normalize**: trees don't care about scale.
- **Don't take logs** automatically: trees handle non-linearity. Only log-transform if a feature spans many orders of magnitude (e.g., price for cars vs cheap items).
- **Don't overdo polynomial features**: trees discover interactions.

---

## Strengths and weaknesses

**Strengths**:
- Best-in-class for tabular data.
- Handles mixed feature types.
- Robust to feature scales, outliers, missing values.
- Strong out-of-the-box; modest tuning needed.
- Interpretable via feature importance, SHAP.
- Mature: well-supported libraries.

**Weaknesses**:
- Sequential training (can't parallelize across trees).
- Can overfit with bad hyperparameters.
- Doesn't handle very high-cardinality categoricals as well as native methods (mitigated by LightGBM/CatBoost).
- Weaker than neural nets for unstructured data (text, images).
- Hard to update incrementally (online learning is awkward).

---

## Where it fits in search ranking

GBTs are **the default first-stage ranker** in most production search systems:

- After two-tower retrieval narrows to ~1000 candidates.
- A GBT scores each (query, item) pair.
- Top 100 sent to a re-ranker (or directly to the user).

Why GBTs dominate this stage:
- 1000 candidates × inference cost — needs to be fast (GBTs are sub-millisecond per item).
- Features are tabular: CTR, price, recency, position, query-item match. GBTs eat this up.
- Iterative model improvement is easy: add features, retrain, A/B test.

---

## Interview probes

### Q1: "Walk me through how gradient boosting works."

**Answer**: "Three steps that repeat:

1. Make an initial prediction (typically the mean for regression, log-odds for classification).
2. Compute residuals — for squared loss, that's `y - prediction`. More generally, the negative gradient of the loss w.r.t. the prediction.
3. Train a small tree to predict those residuals.
4. Update the running prediction by adding `learning_rate × tree.predict(x)`.

Repeat 100-1000 times. Final prediction is the sum of the initial prediction plus all tree outputs.

The 'gradient' name comes from step 2 — we're descending the loss landscape one tree at a time, with each tree taking a Newton-like step (XGBoost extends this with Hessians for better steps)."

### Q2: "Why is the learning rate important?"

**Answer**: "The learning rate (also called shrinkage) controls how much each tree contributes to the final prediction. It's the key to bias-variance trade-off.

- **High learning rate** (0.5+): each tree updates aggressively. Fast training, but risk of overshooting and overfitting.
- **Low learning rate** (0.01): each tree contributes little. Need many more trees, slower training, but more stable and often better generalization.

The trade-off: smaller learning rate × more trees usually generalizes better than larger learning rate × fewer trees. Standard recipe: `eta = 0.05-0.1`, `n_estimators = 1000-5000` with early stopping on a validation set.

In gradient descent terms, learning rate scales the step size. Small steps + early stopping is the safe convergence path."

### Q3: "What's overfitting in GBTs and how do you prevent it?"

**Answer**: "GBTs overfit when they keep learning trees that memorize specific training examples instead of general patterns. Symptoms: train metric keeps improving, validation metric plateaus then degrades.

Defenses, in order of importance:

1. **Early stopping**: monitor validation metric; stop when it stops improving.
2. **Limit `max_depth`**: 3-8 is standard. Each tree should be a *weak learner*.
3. **Smaller `learning_rate`**: less aggressive updates per tree.
4. **Subsample rows** (`subsample=0.8`): each tree sees 80% of data. Adds randomness like Random Forest.
5. **Subsample columns** (`colsample_bytree=0.8`): each tree sees subset of features.
6. **Regularization**: `lambda` (L2 on leaf weights), `alpha` (L1 on leaf weights), `min_child_weight` (min Hessian per leaf).

For ranking specifically: also do *group-aware* train/test splits. Without it, items from the same query end up in both — inflated metrics, real-world overfitting."

### Q4: "How does GBT differ from Random Forest?"

**Answer**: "Both are tree ensembles, but the algorithm is fundamentally different:

- **Random Forest**: trains many independent trees in parallel, each on a bootstrap sample. Predictions are *averaged* (regression) or *voted* (classification). Each tree is deep and high-variance; averaging gives the bias-variance trade-off.

- **GBT**: trains trees *sequentially*; each new tree fits the residuals (errors) of the previous ensemble. Predictions are *summed* (with learning rate). Each tree is shallow and weak; the ensemble is strong because trees compound.

In practice:
- GBT typically outperforms RF on most problems by 1-3% — it's iteratively reducing bias.
- GBT requires more careful tuning (learning rate, n_estimators).
- RF parallelizes trivially; GBT is sequential.
- RF is more robust out-of-the-box.

For ranking: GBT (specifically LambdaMART). RF doesn't have a natural ranking objective."

### Q5: "What's the role of the Hessian in XGBoost?"

**Answer**: "Standard gradient boosting only uses first-order gradients. XGBoost uses second-order — both gradient and Hessian.

The benefit: better split selection. The split criterion becomes:
```
gain ∝ (Σ g)² / (Σ h + λ)
```

Where `g` is the gradient and `h` is the Hessian. The Hessian acts as a 'confidence' measure — examples where the loss is locally curved (close to convergence) contribute differently than examples far from convergence.

For squared loss, Hessian is constant — first and second order are equivalent. For log-loss and ranking losses, Hessian carries real information and improves splits.

Other benefits: principled L2 regularization on leaf weights, better convergence, more accurate per-step optimization. This is XGBoost's distinguishing innovation over earlier GBT implementations."

### Q6: "Why does GBT work well for tabular data but worse for images/text?"

**Answer**: "Trees split on individual features, looking for patterns like 'feature_X > threshold.' This works beautifully for tabular features that are individually meaningful — `price`, `CTR`, `recency`.

For images, individual pixels carry almost no information. Useful patterns are *local spatial combinations* of pixels. Trees can't easily learn '50 nearby pixels are bright.' Convolutions excel at this.

For text, individual word presence carries some signal (and tree-based methods like XGBoost on bag-of-words work OK), but order and context matter a lot — and trees don't model sequences. Recurrent or transformer architectures handle this naturally.

For ranking: the features are tabular (CTR, price, recency, etc.) or pre-extracted (query-item embedding similarity, BM25 score). Trees on pre-computed features dominate. If you wanted to model raw query text → relevance, you'd reach for transformers."

### Q7: "Could you have GBT with no learning rate (just sum trees)?"

**Answer**: "You could, but it'd be a worse model. The learning rate is *shrinkage* — it prevents any single tree from over-correcting.

Without learning rate (lr=1.0), the first tree might fully fit the residuals. Variance would be high; the algorithm would converge to a small number of overfit trees.

With small learning rate (lr=0.05) and many trees (n=2000), each tree contributes a tiny correction, the path to the minimum is smooth, and the ensemble averages out individual tree noise.

Empirically, small-lr × many-trees beats large-lr × few-trees. Friedman's original gradient boosting paper showed this; it's been confirmed in every practical study since."

---

## Common pitfalls

### Forgetting early stopping

```python
xgb.train(params, dtrain, num_boost_round=10000)    # fits 10k trees, surely overfits
```

Use:
```python
xgb.train(params, dtrain, num_boost_round=10000,
          evals=[(dval, "val")], early_stopping_rounds=50)
```

Stops when validation stops improving. Saves time AND prevents overfitting.

### Setting learning rate too high

`learning_rate=0.3` "trains in 100 trees!" — but the trees are too aggressive, fitting noise. Use `learning_rate=0.05-0.1` even if it needs more trees.

### Treating GBT like a linear model

```python
# Don't:
df["log_price"] = np.log(df["price"])    # tree handles non-linearity
df["price_squared"] = df["price"]**2     # also unnecessary
```

GBTs handle non-linearity through splits. You usually don't need to engineer transformed features.

### Group-naive train/test split for ranking

```python
# WRONG for ranking
train_test_split(df, test_size=0.2)
```

Items from same query in both train and test. Use `GroupShuffleSplit` on `query`.

### Using `accuracy` for imbalanced ranking data

If 99% of (query, item) pairs are non-clicks, predicting "always non-click" achieves 99% accuracy. Use NDCG, MRR, or AUC for ranking.

### Tuning `n_estimators` separately from `learning_rate`

These two interact. Tune them together: `n_estimators = best_iter` from early stopping at a fixed `learning_rate`. Then maybe try lower learning rate with more iterations.

---

## Interview-ready checklist

- [ ] You can describe gradient boosting in 60 seconds (residuals, sequential, learning rate).
- [ ] You can write the algorithm in pseudocode.
- [ ] You know the bias-variance trade-off (shallow trees, low learning rate, many iterations).
- [ ] You can articulate XGBoost's second-order improvement.
- [ ] You always use early stopping.
- [ ] You set `max_depth` to 3-8 (not deep trees).
- [ ] You compare GBT vs Random Forest correctly.
- [ ] You handle group-aware splits for ranking data.

---

**Next up:** [`03-xgboost.md`](03-xgboost.md) — XGBoost specifics: API, optimization tricks, when to use over alternatives.
