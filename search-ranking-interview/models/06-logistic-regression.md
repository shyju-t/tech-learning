# 06 — Logistic Regression

**The 60-second mental picture:** Logistic regression is the simplest meaningful classifier. Compute a linear combination of features `z = w · x + b`, pass through the sigmoid `1/(1 + e^-z)` to get a probability between 0 and 1. Train by maximizing log-likelihood (or equivalently, minimizing cross-entropy / log-loss). For ranking: it's the *baseline* every other model has to beat.

---

## Why this still matters

In 2026, logistic regression is:
- The **first baseline** every team builds before reaching for fancier models.
- The **default** at companies with massive sparse feature spaces (Google ads has used variants for >15 years).
- The **explainability gold standard** — coefficients are directly interpretable.
- The **fast-inference choice** — a dot product is microseconds.

If your fancy model can't beat logistic regression by a meaningful margin, your fancy model isn't worth the complexity.

---

## The math (clean)

**Forward pass**:
```
z = w · x + b           # linear combination
p = sigmoid(z) = 1 / (1 + e^(-z))    # squash to (0, 1)
```

`p` is interpreted as P(class = 1 | features = x).

**Loss (binary cross-entropy / log-loss)**:
```
L(w, b) = -[y · log(p) + (1-y) · log(1-p)]
```

For a batch:
```
L = -(1/N) Σ [y_i · log(p_i) + (1-y_i) · log(1-p_i)]
```

**Gradient w.r.t. weights**:
```
∂L/∂w = (1/N) Σ (p_i - y_i) · x_i
∂L/∂b = (1/N) Σ (p_i - y_i)
```

The gradient has a beautifully simple form: `(prediction - label) × input`.

**Update**:
```
w ← w - η · ∂L/∂w
b ← b - η · ∂L/∂b
```

Where η is the learning rate.

---

## From-scratch implementation (numpy)

```python
import numpy as np

def sigmoid(z):
    """Numerically stable sigmoid."""
    # Avoid overflow: for very negative z, just return 0
    return np.where(z >= 0, 1 / (1 + np.exp(-z)), np.exp(z) / (1 + np.exp(z)))


class LogisticRegression:
    def __init__(self, learning_rate=0.01, n_iters=1000, l2=0.0):
        self.lr = learning_rate
        self.n_iters = n_iters
        self.l2 = l2
        self.w = None
        self.b = None
    
    def fit(self, X, y):
        n_samples, n_features = X.shape
        self.w = np.zeros(n_features)
        self.b = 0.0
        
        for i in range(self.n_iters):
            # Forward
            z = X @ self.w + self.b
            p = sigmoid(z)
            
            # Loss
            eps = 1e-15  # for numerical stability
            loss = -np.mean(y * np.log(p + eps) + (1-y) * np.log(1-p + eps))
            loss += (self.l2 / 2) * np.sum(self.w**2)    # L2 regularization
            
            # Gradients
            dw = X.T @ (p - y) / n_samples + self.l2 * self.w
            db = np.mean(p - y)
            
            # Update
            self.w -= self.lr * dw
            self.b -= self.lr * db
            
            if i % 100 == 0:
                print(f"Iter {i}: loss = {loss:.4f}")
    
    def predict_proba(self, X):
        return sigmoid(X @ self.w + self.b)
    
    def predict(self, X, threshold=0.5):
        return (self.predict_proba(X) >= threshold).astype(int)


# Use:
np.random.seed(42)
n = 1000
X = np.random.randn(n, 5)
true_w = np.array([1.0, -2.0, 0.5, 0.0, 0.3])
y = (sigmoid(X @ true_w + 0.5) > 0.5).astype(int)

model = LogisticRegression(learning_rate=0.1, n_iters=2000, l2=0.01)
model.fit(X, y)

print("Learned weights:", model.w)
print("True weights:   ", true_w)
print("Bias:", model.b)
```

This is simple gradient descent. Real implementations use:
- **Stochastic gradient descent** (SGD): one sample at a time.
- **Mini-batch SGD**: a few hundred samples at a time.
- **L-BFGS** (default in sklearn): quasi-Newton method, faster convergence.
- **Coordinate descent** (used in glmnet): efficient for sparse features.

The principle is the same: minimize cross-entropy via gradient-based optimization.

---

## Production usage (sklearn)

```python
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import Pipeline

# Always scale features for logistic regression
pipeline = Pipeline([
    ("scaler", StandardScaler()),
    ("clf", LogisticRegression(
        C=1.0,                 # inverse of regularization strength
        penalty="l2",           # L2 regularization
        solver="liblinear",     # fast for small data; "saga" for large
        max_iter=1000,
        random_state=42,
    )),
])

pipeline.fit(X_train, y_train)
probas = pipeline.predict_proba(X_test)[:, 1]
```

Key parameters:
- `C`: inverse of regularization strength. `C=1.0` is moderate. Smaller = more regularization.
- `penalty`: `"l2"` (default), `"l1"`, `"elasticnet"`.
- `solver`: `"liblinear"` (small data), `"saga"` (large data, sparse), `"lbfgs"` (default, dense).
- `class_weight`: `"balanced"` for imbalanced classes.

For very large data:

```python
from sklearn.linear_model import SGDClassifier

model = SGDClassifier(
    loss="log_loss",       # makes it logistic regression
    penalty="l2",
    alpha=0.001,
    max_iter=100,
    random_state=42,
)
model.fit(X_train, y_train)
```

`SGDClassifier` is logistic regression with stochastic gradient descent — handles tens of millions of examples comfortably.

---

## Feature engineering for logistic regression

This is where logistic regression differs sharply from trees. **Linear models eat their input** — they can only express linear relationships in the features they're given.

### 1. Always scale features

```python
from sklearn.preprocessing import StandardScaler

scaler = StandardScaler()
X_scaled = scaler.fit_transform(X_train)
```

Without scaling, features with larger magnitudes dominate. Standard practice: zero-mean, unit-variance. Or min-max scaling to [0, 1].

### 2. Encode categorical features

```python
from sklearn.preprocessing import OneHotEncoder

# One-hot for low cardinality
encoder = OneHotEncoder(handle_unknown="ignore", sparse_output=True)
X_cat_encoded = encoder.fit_transform(X[["category", "country"]])

# Combine with numerical features
import scipy.sparse as sp
X_full = sp.hstack([X[["price", "ctr"]].values, X_cat_encoded])
```

For high cardinality:
- **Hashing** (feature hashing): map categories into N hash buckets. `HashingVectorizer`.
- **Target encoding** (with leakage prevention): replace category with mean target.
- **Embeddings** (typically requires neural net).

### 3. Linearize relationships

If a feature is non-linear in the target, transform it:

```python
# Price has diminishing returns — use log
df["log_price"] = np.log1p(df["price"])

# Age in days — try log
df["log_age"] = np.log1p(df["item_age_days"])

# Position is non-linear in CTR — try inverse rank
df["inv_position"] = 1 / df["position"]
```

Test each transformation. If it improves validation AUC, keep it.

### 4. Create interaction features manually

Trees discover interactions. Linear models don't. So:

```python
# Cross feature: query × item category
df["query_x_category"] = df["query"] + "::" + df["category"]
# One-hot encode this combined feature

# Polynomial features
from sklearn.preprocessing import PolynomialFeatures
poly = PolynomialFeatures(degree=2, interaction_only=True)
X_with_interactions = poly.fit_transform(X_numerical)
```

Be careful: 100 features × 100 features = 10,000 interactions, and most are noise. Only add interactions you have a reason to expect.

### 5. Discretize continuous features

For non-linear effects on a continuous feature:

```python
df["price_bucket"] = pd.qcut(df["price"], q=10, labels=False)
# Now one-hot the buckets
```

This lets the linear model express step-function-like patterns. Trades parameters for flexibility.

### 6. Handle missing values

Linear models can't handle NaN. Options:
- Median imputation.
- Mean imputation.
- "Missing indicator": add a binary feature `is_missing`, then impute the original.

---

## Hyperparameters that matter

Few. That's part of the appeal:

| Parameter | Effect | Typical |
|-----------|--------|---------|
| `C` (inverse regularization) | Higher = less regularization | 0.01-100; tune via CV |
| `penalty` | Type of regularization | `"l2"` default; `"l1"` for sparsity |
| `solver` | Optimization algorithm | `"liblinear"` (small), `"saga"` (large/sparse), `"lbfgs"` (default) |
| `class_weight` | Handle imbalance | `"balanced"` if positive rate < 10% |
| `max_iter` | Optimization iterations | 1000+; ensure convergence |

**The big knob is `C`**:
- `C=10`: very weak regularization. Risk of overfitting.
- `C=1`: moderate (default).
- `C=0.1`: strong regularization.
- `C=0.01`: very strong; for high-dim sparse data.

---

## L1 vs L2 regularization

**L2** (ridge): adds `λ/2 · Σw²` to the loss. Shrinks weights toward zero. All features stay non-zero.

**L1** (lasso): adds `λ · Σ|w|` to the loss. Pushes some weights exactly to zero. **Performs feature selection.**

**Elastic net**: combines L1 and L2 (`α·L1 + (1-α)·L2`).

When to use which:
- **L2**: when all features matter (default).
- **L1**: high-dimensional with many irrelevant features; want sparse model.
- **Elastic net**: middle ground; correlated features benefit (L1 alone picks one of correlated features arbitrarily).

For ranking with curated features: L2.
For ad-hoc text features (millions of n-grams): L1.

---

## Strengths and weaknesses

**Strengths**:
- **Fast**: training with L-BFGS converges quickly; inference is a dot product.
- **Interpretable**: coefficients tell you each feature's effect (with proper scaling).
- **Scalable**: handles billions of features via SGD.
- **Calibrated**: predictions are reasonable probability estimates by default.
- **Convex optimization**: globally optimal solution; no local minima.
- **Robust**: doesn't overfit easily with regularization.

**Weaknesses**:
- **Linear**: can't capture non-linear patterns without explicit feature engineering.
- **No automatic interactions**: must engineer cross-features manually.
- **Sensitive to scale**: requires feature normalization.
- **Sensitive to outliers**: a few extreme values can dominate.
- **Doesn't handle missing values**: requires imputation.

---

## Where it fits in search ranking

Logistic regression has two main roles:

### 1. The baseline

Every ranking project starts with: "what's the simplest model that gives reasonable performance?" Logistic regression with engineered features is that model.

If a fancier model can't beat LR by 1-3% AUC / NDCG, the fancier model isn't worth the complexity.

### 2. The high-dimensional sparse-feature ranker

Some scenarios lean toward LR over GBT:
- **Massive sparse features**: millions of dimensions (one-hot encoded text n-grams, query terms × item terms). LR scales here; GBT struggles.
- **Online learning needed**: LR updates incrementally with SGD; GBT doesn't.
- **Hard latency constraints**: LR inference is the simplest possible — just a dot product.
- **Strong interpretability**: regulated industries; debugging.

For first-stage candidate scoring at very high QPS, LR is sometimes the answer.

### 3. As a layer in larger systems

- Calibration: take a tree model's raw scores; fit logistic regression to calibrate to probabilities.
- Stacking: LR as a meta-learner combining predictions from multiple base models.
- Online correction: small LR update applied on top of a frozen tree model.

---

## Interview probes

### Q1: "Why use logistic regression instead of XGBoost?"

**Answer**: "A few situations:

1. **High-dimensional sparse data**: millions of features (e.g., raw text n-grams, query terms). LR scales here; trees struggle with very wide feature spaces.

2. **Online learning**: LR with SGD updates incrementally as new data arrives. Trees don't update naturally — you'd have to retrain.

3. **Latency**: LR inference is a dot product — microseconds. For ultra-high-QPS first-stage ranking, every microsecond matters.

4. **Interpretability**: LR coefficients tell you exactly each feature's contribution. Critical for regulated industries (banking, healthcare).

5. **As a baseline**: every project should have an LR baseline to know what 'simple' achieves before building complex.

6. **Calibration**: even after a complex model, LR can refine probabilities for downstream business logic.

For most search ranking with engineered tabular features at moderate scale, XGBoost beats LR by 1-3% NDCG. But LR remains the default for sparse, high-dim, latency-sensitive, or online scenarios."

### Q2: "How does L1 vs L2 regularization affect the solution?"

**Answer**: "Both penalize large weights to prevent overfitting, but they shape the solution differently.

**L2 (ridge)**: penalty `λ/2·Σw²`. The gradient for each weight is `λ·w` — proportional to the weight. Big weights get pushed back hard; small weights get nudged. **All weights end up small but non-zero.** Solution is dense.

**L1 (lasso)**: penalty `λ·Σ|w|`. The gradient is `λ·sign(w)` — constant magnitude regardless of weight. This is what makes L1 push small weights all the way to zero. **Some weights are exactly zero.** Solution is sparse.

In practice:
- **L2** is the default. It treats all features as somewhat informative; just shrinks them.
- **L1** does feature selection. Useful when you have many irrelevant features and want a small final model.
- **Elastic net** combines both — useful for groups of correlated features.

For ranking with 50 carefully-engineered features: L2.
For text classification with 10K bag-of-words features: L1 (gets you a sparse model with the most informative tokens).

Geometric intuition: the L1 penalty contour is a diamond; intersection with the loss contour tends to occur at corners (where some weights are zero). The L2 penalty is circular; intersection is generic."

### Q3: "Why does the gradient for logistic regression have such a nice form?"

**Answer**: "The cross-entropy loss for logistic regression is:
```
L = -[y·log(p) + (1-y)·log(1-p)]    where p = sigmoid(z), z = w·x + b
```

When you differentiate w.r.t. `z`:
```
∂L/∂z = (∂L/∂p) · (∂p/∂z)
       = [(1-y)/(1-p) - y/p] · p(1-p)
       = (p - y)
```

The `p(1-p)` from the sigmoid derivative cancels with parts of the cross-entropy derivative. Result: `∂L/∂z = (p - y)`.

Then `∂L/∂w = ∂L/∂z · ∂z/∂w = (p - y) · x`.

This 'prediction error times input' form is the cleanest possible. It generalizes: cross-entropy with sigmoid output, or cross-entropy with softmax output, or squared error with linear output — all give `(prediction - target) · input`.

This isn't coincidence — these loss/output pairs are 'dual' to each other in information theory. The chosen pairing makes the gradient simple."

### Q4: "How would you handle a billion-feature logistic regression?"

**Answer**: "Several techniques:

1. **Sparse features**: store as `scipy.sparse.csr_matrix`. Most billion-feature problems are very sparse (each example has thousands of non-zero, not billions).

2. **Feature hashing**: map raw features to N hash buckets (e.g., 10M). Trades a few collisions for fixed dimensionality. `HashingVectorizer` in sklearn.

3. **L1 regularization**: forces feature selection. End up with thousands or millions of useful features instead of billions.

4. **Stochastic gradient descent**: process one sample (or mini-batch) at a time. Memory usage is O(features), not O(samples × features).

5. **Asynchronous parallel SGD**: scale across machines. Distbelief / Hogwild style.

6. **`SGDClassifier` (sklearn)** or **TensorFlow / PyTorch with sparse tensors** for production-scale.

7. **Feature truncation**: only keep features with frequency > threshold. Often, 90% of features show up <10 times and contribute noise.

For Google-scale ad ranking, this is a real engineering problem. Their early systems used L1-regularized LR on billion-feature spaces — exactly because GBM doesn't scale to that feature count efficiently."

### Q5: "What's calibration and why does logistic regression help?"

**Answer**: "Calibration: do the model's predicted probabilities match real frequencies? If a model says 'P(click) = 0.3' for 100 items, do roughly 30 actually get clicked?

Naive logistic regression is naturally well-calibrated (it's optimizing log-loss, which rewards calibration). XGBoost's raw scores are not — they're optimization-friendly but not real probabilities.

For ranking, calibration matters when:
- **Combining with revenue**: `expected_revenue = P(click) × bid`. Bad probabilities → bad ad selection.
- **Threshold-based decisions**: 'show only items with P(click) > 0.05'. Off-calibration shifts your threshold meaning.
- **Multi-objective combination**: weighted sum of click probability + conversion probability. Calibration enables this.

To calibrate:
- **Platt scaling**: fit a logistic regression on the model's raw scores → labels. Smooth, parametric.
- **Isotonic regression**: non-parametric monotonic mapping. More flexible.

In a typical ranking stack:
1. Train XGBoost ranker.
2. Use a held-out calibration set: fit Platt or isotonic to map raw XGBoost scores → calibrated probabilities.
3. Use calibrated scores for downstream business logic; raw scores for ranking."

### Q6: "Logistic regression is convex — what does that mean and why does it matter?"

**Answer**: "Convexity means the loss landscape has a unique global minimum. There are no local minima to get stuck in.

Practical implications:
- **Reproducibility**: any two valid optimization runs converge to (essentially) the same solution. Different random seeds, different initializations, different solvers all agree.
- **Theoretical guarantees**: gradient descent is provably converges to the optimum (with appropriate learning rate).
- **Easy debugging**: if your model 'underperforms,' it's not because optimization got stuck — it's because the model class is too restrictive.
- **No initialization needed**: zero-init works fine.

Compare to neural networks (non-convex):
- Different random seeds give different solutions.
- Initialization matters (Xavier, He, etc.).
- Optimization tricks matter (momentum, learning-rate schedules, dropout).
- Models can underfit due to optimization, not just capacity.

Convexity is one reason logistic regression is the natural baseline — you can be confident the model class itself is the limiter, not the optimization."

---

## Common pitfalls

### Forgetting to scale features

```python
LogisticRegression().fit(X, y)    # X has features at very different scales
```

A feature ranging [0, 1000000] dominates the gradient. Always scale (StandardScaler).

### Wrong solver for the data shape

- `liblinear`: small dense data. Doesn't support multinomial; doesn't parallelize.
- `lbfgs` (default): default for small to medium data.
- `saga`: large sparse data; supports L1/elastic net.
- `newton-cg`: robust convergence.

For a 100M-row sparse problem with `lbfgs`, you'll hit OOM. Use `saga`.

### Ignoring class imbalance

If positive rate is 1%, naive LR predicts always-negative; AUC suffers. Use `class_weight="balanced"` or downsample.

### Adding too many polynomial features

```python
poly = PolynomialFeatures(degree=3)    # 50 features → 22,000 features
```

Cubic interactions blow up. Stick to degree 2; only add cross features that make domain sense.

### Treating log-loss as the only metric

For ranking, log-loss is necessary but not sufficient. Also evaluate AUC, NDCG, calibration plots. A model can have lower log-loss but worse rankings.

### Using LR on tabular data without engineering

```python
LogisticRegression().fit(X_raw, y)    # no normalization, no interactions
```

Will underperform XGBoost by a lot. Linear models *require* engineered features. With them, they can match GBM. Without, they can't.

---

## Interview-ready checklist

- [ ] You can write the LR forward pass and gradient by hand.
- [ ] You always scale features for LR.
- [ ] You use L2 by default; L1 for sparsity.
- [ ] You know `class_weight="balanced"` for imbalanced classes.
- [ ] You can articulate when LR > GBT (sparse, online, latency-critical, interpretable).
- [ ] You know LR is convex and what that means.
- [ ] You know LR is naturally calibrated; XGBoost isn't.
- [ ] You can describe Platt scaling and isotonic regression for calibration.

---

**Next up:** [`07-factorization-machines.md`](07-factorization-machines.md) — capturing pairwise feature interactions efficiently.
