# 01 — Decision Trees

**The 60-second mental picture:** A decision tree is a flowchart of yes/no questions. At each internal node, ask a question about a feature (`age > 30?`); follow the branch; repeat until a leaf node, which holds the prediction. Training is finding the *best* questions — splits that separate the data into purer groups. Single trees are unstable; they're useful as the *building block* for ensembles (Random Forest, XGBoost).

---

## Why this is foundational

You can't understand XGBoost, LightGBM, LambdaMART, or Random Forest without understanding decision trees. Every tree-based model is "decision tree, plus this clever idea." This file is the bedrock.

---

## The mental picture

Imagine you're trying to predict whether someone will click a search result. You have features: `position`, `query_item_ctr`, `price`, `category`. A decision tree might look like:

```
                 [position <= 3?]
                  /            \
                yes              no
              /                    \
    [query_item_ctr > 0.05?]      [predict: 0.1]
       /          \
     yes            no
    /                \
[predict: 0.7]    [predict: 0.25]
```

To predict on a new (query, item):
1. Start at root.
2. Check position. If <=3, go left.
3. Check query_item_ctr. If >0.05, predict 0.7.
4. Done.

Each path from root to leaf is a *rule*: "if position is 1-3 AND query_item_ctr > 0.05, predict 0.7."

**Trees partition the feature space into rectangles.** Inside each rectangle, the prediction is constant.

---

## How splitting works (the math)

The training algorithm: at each node, find the *best* split.

### What's "best"?

A split is good if the resulting child nodes are *purer* than the parent — more uniform in their target values.

For **classification**: minimize impurity. Common measures:

**Gini impurity** (favorite of CART, sklearn default):
```
Gini = 1 - Σ pᵢ²
```
where `pᵢ` is the fraction of class `i` in the node. Pure node (all one class) → Gini = 0. Perfectly mixed (50/50) → Gini = 0.5 (binary).

**Entropy** (used by ID3/C4.5):
```
H = -Σ pᵢ log(pᵢ)
```
Same idea: lower = purer.

For **regression**: minimize variance (or MSE):
```
MSE = (1/n) Σ (yᵢ - ȳ)²
```

### The split criterion

For a candidate split (`feature j`, `threshold t`):
- Compute impurity of left child: `I_left`
- Compute impurity of right child: `I_right`
- Compute weighted average: `(n_left/n) × I_left + (n_right/n) × I_right`
- The **gain** = parent impurity − weighted child impurity

The best split is the one with maximum gain. The algorithm tries every (feature, threshold) combination and picks the best.

### Example: Gini for one split

Suppose at a node you have 100 samples: 50 clicked, 50 didn't.
- Parent Gini: `1 - (0.5² + 0.5²)` = 0.5

Try splitting on `position <= 3`:
- Left (60 samples): 40 clicked, 20 didn't. `1 - (40/60)² - (20/60)² = 0.444`
- Right (40 samples): 10 clicked, 30 didn't. `1 - (10/40)² - (30/40)² = 0.375`
- Weighted: `(60/100)(0.444) + (40/100)(0.375) = 0.4164`
- Gain: `0.5 - 0.4164 = 0.0836`

That's positive — useful split. The algorithm tries every other (feature, threshold) and picks the best.

---

## From-scratch implementation (numpy)

A minimal decision tree for binary classification:

```python
import numpy as np

class TreeNode:
    def __init__(self):
        self.feature_idx = None
        self.threshold = None
        self.left = None
        self.right = None
        self.prediction = None    # leaf value
        self.is_leaf = False


def gini(y: np.ndarray) -> float:
    """Gini impurity of binary labels."""
    if len(y) == 0:
        return 0
    p = np.mean(y)
    return 1 - p**2 - (1-p)**2


def best_split(X: np.ndarray, y: np.ndarray):
    """Find the split (feature, threshold) with maximum Gini gain."""
    n_samples, n_features = X.shape
    parent_gini = gini(y)
    
    best_gain = 0
    best_feature, best_threshold = None, None
    
    for feature_idx in range(n_features):
        # Try every unique value as a threshold (could be smarter)
        thresholds = np.unique(X[:, feature_idx])
        for threshold in thresholds:
            left_mask = X[:, feature_idx] <= threshold
            right_mask = ~left_mask
            
            n_left, n_right = left_mask.sum(), right_mask.sum()
            if n_left == 0 or n_right == 0:
                continue
            
            gini_left = gini(y[left_mask])
            gini_right = gini(y[right_mask])
            weighted = (n_left/n_samples)*gini_left + (n_right/n_samples)*gini_right
            gain = parent_gini - weighted
            
            if gain > best_gain:
                best_gain = gain
                best_feature = feature_idx
                best_threshold = threshold
    
    return best_feature, best_threshold, best_gain


def build_tree(X: np.ndarray, y: np.ndarray, depth: int = 0, max_depth: int = 5) -> TreeNode:
    """Recursively build a decision tree."""
    node = TreeNode()
    
    # Stopping conditions: pure node, max depth, too few samples
    if len(y) < 2 or depth >= max_depth or gini(y) == 0:
        node.is_leaf = True
        node.prediction = float(np.mean(y))    # P(positive class)
        return node
    
    feature, threshold, gain = best_split(X, y)
    if feature is None or gain <= 0:
        node.is_leaf = True
        node.prediction = float(np.mean(y))
        return node
    
    node.feature_idx = feature
    node.threshold = threshold
    
    left_mask = X[:, feature] <= threshold
    node.left = build_tree(X[left_mask], y[left_mask], depth+1, max_depth)
    node.right = build_tree(X[~left_mask], y[~left_mask], depth+1, max_depth)
    
    return node


def predict_one(node: TreeNode, x: np.ndarray) -> float:
    if node.is_leaf:
        return node.prediction
    if x[node.feature_idx] <= node.threshold:
        return predict_one(node.left, x)
    return predict_one(node.right, x)


def predict(tree: TreeNode, X: np.ndarray) -> np.ndarray:
    return np.array([predict_one(tree, x) for x in X])
```

Use:

```python
# Toy data: 2 features
X = np.array([[1, 0.1], [2, 0.2], [3, 0.3], [4, 0.5], [5, 0.7], [6, 0.8]])
y = np.array([0, 0, 0, 1, 1, 1])

tree = build_tree(X, y, max_depth=3)
print(predict(tree, X))    # [0.0, 0.0, 0.0, 1.0, 1.0, 1.0] (perfect on training)
```

**This implementation is teaching.** A real decision tree:
- Uses presorted features for O(N log N) per split rather than O(N²).
- Handles missing values.
- Uses better split criteria (Gini for classification, MSE for regression).
- Uses histograms for fast splitting (the LightGBM trick).

But the *core idea* — recursive splitting on best feature — is what you just implemented.

---

## Production usage (sklearn)

```python
from sklearn.tree import DecisionTreeClassifier, DecisionTreeRegressor

# Classification
clf = DecisionTreeClassifier(
    max_depth=5,                  # tree depth — controls complexity
    min_samples_split=20,         # min samples to consider a split
    min_samples_leaf=10,          # min samples per leaf
    criterion="gini",             # or "entropy", "log_loss"
    random_state=42,
)
clf.fit(X_train, y_train)
preds = clf.predict_proba(X_test)[:, 1]    # P(positive)

# Regression
reg = DecisionTreeRegressor(max_depth=5, min_samples_leaf=10)
reg.fit(X_train, y_train)
preds = reg.predict(X_test)
```

You'd rarely use a single tree in production — it's too high-variance. They're used:
- As baselines.
- Inside ensembles (the building block).
- For interpretability when you really want to inspect the rules.

---

## Hyperparameters that matter

For a single tree:

| Parameter | Effect | Typical |
|-----------|--------|---------|
| `max_depth` | How tall the tree can grow; biggest overfit knob | 3-10 |
| `min_samples_split` | Min samples needed to consider splitting a node | 10-100 |
| `min_samples_leaf` | Min samples per leaf (stronger constraint) | 5-50 |
| `max_features` | Random subset of features per split (for ensemble) | "sqrt" |
| `min_impurity_decrease` | Min gain to split | 0 (rarely used) |

**The single most-important: `max_depth`.** Trees with depth >10 typically overfit badly (memorize specific training rows). Depth 3-7 is the sweet spot for ensemble base learners.

---

## Feature engineering for trees

The good news: trees are remarkably robust. They don't need:
- **Feature scaling**: trees split on raw values; scale doesn't matter.
- **Linearization**: non-linear relationships handled automatically (each split is a step function).
- **Interaction terms**: trees discover interactions automatically (downstream splits on different features).
- **Missing-value imputation**: many tree libraries handle missing values natively (XGBoost, LightGBM); sklearn requires imputation.

What still helps:
- **Encoding categoricals**: one-hot for low-cardinality (<10 levels), target encoding for high-cardinality. LightGBM and CatBoost handle natively.
- **Removing redundant features**: trees can pick up correlated features inconsistently; pruning helps interpretation.
- **Discretization**: binning continuous features can make trees train faster (histogram-based methods do this internally).

What hurts trees:
- **Very high-cardinality categoricals** (millions of values): one-hot explodes; target encoding has leakage risk; consider hashing or embedding-based approaches instead.
- **Highly imbalanced classes**: trees can overfit on the minority; use class weights or sampling.
- **Linear relationships**: trees approximate them with staircases. A linear model is more efficient if the relationship is truly linear.

---

## Strengths and weaknesses

**Strengths**:
- Interpretable (the tree IS the model).
- Handles non-linearity automatically.
- No feature scaling needed.
- Mixed feature types work natively.
- Fast inference.

**Weaknesses**:
- High variance (small training-set perturbations → very different trees).
- Greedy: each split is locally optimal, not globally.
- Cannot capture diagonal decision boundaries efficiently (only axis-aligned splits).
- Single trees overfit easily without depth limits.
- Sequential dependence: errors compound down the tree.

The **high-variance** problem is the big one. It's why we use ensembles — averaging many trees stabilizes the predictions.

---

## Where it fits in search ranking

Decision trees almost never appear *alone* in production ranking. They're the *unit* of:
- **Random Forest**: bagged ensembles of decision trees.
- **Gradient Boosted Trees (XGBoost, LightGBM)**: sequential ensembles where each tree corrects the previous ones.
- **LambdaMART**: GBT with a ranking-specific loss.

Every "tree-based ranker" you encounter at MegaMart-scale is a GBT variant. Decision trees underlie all of them.

---

## Interview probes

### Q1: "How does a decision tree decide where to split?"

**Answer**: "At each node, we try every (feature, threshold) combination and pick the one with maximum information gain — the largest reduction in impurity. For classification, common impurity measures are Gini and entropy. For regression, it's variance reduction. The algorithm is greedy — locally optimal at each node, not globally optimal across the whole tree.

In practice, libraries don't try every threshold; they sort the feature values and try splits between adjacent unique values. Histogram-based methods like LightGBM bin features upfront and only consider bin boundaries — same accuracy, much faster."

### Q2: "What's the difference between Gini and entropy?"

**Answer**: "Both measure node impurity; both reach 0 for pure nodes. They differ in shape:
- **Gini = 1 - Σpᵢ²**, peaks at 0.5 for binary (50/50).
- **Entropy = -Σpᵢ log pᵢ**, peaks at log 2 ≈ 0.693 for binary.

In practice, they give very similar splits — most papers find <1% accuracy difference. Gini is computationally slightly cheaper (no log), so it's the sklearn default.

The bigger choice is regression vs classification — that determines whether you're minimizing variance or impurity, not which impurity measure."

### Q3: "Why are decision trees high variance?"

**Answer**: "Each split is greedy and locally optimal. A tiny change in training data — adding/removing a few rows — can change which feature gets selected at the root, which cascades to entirely different trees. The tree's structure is unstable.

This is why ensembles work so well: averaging many high-variance, low-bias trees gives a low-variance, low-bias estimator. Random Forest does this via bagging (different bootstrap samples per tree). GBTs do it sequentially with residual fitting.

For a single tree, you can reduce variance with depth limits, min-samples constraints, or post-pruning. But you'll never match an ensemble."

### Q4: "How would you handle categorical features in a tree?"

**Answer**: "Three main approaches:

1. **One-hot encoding**: each category becomes a binary feature. Trees can split on these, but with N categories you get N features. For low cardinality (<10), this is fine. For high cardinality (>100), it bloats the feature space and trees get inefficient.

2. **Target encoding** (mean encoding): replace category with the mean target value for that category in training. Compact, but has leakage risk — must compute on a held-out portion or with smoothing. Works well for high-cardinality.

3. **Native categorical splits**: LightGBM and CatBoost can split on a *subset* of categories without encoding. They sort categories by their target mean, then find the best split. This is theoretically optimal and doesn't bloat the feature space.

For ranking, where features like `seller_id` or `category_id` can have millions of values, native categorical handling (LightGBM/CatBoost) is the production move."

### Q5: "What's the time complexity of training a decision tree?"

**Answer**: "Naive: O(N² × M × D) for N samples, M features, depth D. At each node, we try every threshold (O(N)) for every feature (O(M)), and we have ~2^D nodes.

With sorted features: O(N log N × M × D). Sort once per feature; sweep linearly to find best split.

Histogram-based (LightGBM, modern XGBoost): O(N × M × D / B) where B is the number of bins. Often 10-100× faster than exact methods.

Inference: O(D) — just walk the tree. That's why tree-based models serve quickly even at scale."

### Q6: "Could you reduce a tree's variance without using an ensemble?"

**Answer**: "A few options:
1. **Pre-pruning**: limit depth, min_samples_leaf, etc. Stops the tree before it overfits.
2. **Post-pruning**: grow a deep tree, then prune nodes whose removal doesn't hurt validation accuracy. CART's cost-complexity pruning is the classic.
3. **Cross-validation**: tune hyperparameters to find the depth that minimizes validation error.
4. **Smoothing leaf predictions**: instead of pure leaf majorities, use Bayesian smoothing (blend with global prior).

These help but never match an ensemble. Even the best-pruned single tree is typically 1-5% worse than a well-tuned Random Forest or GBT. For production, ensembles win."

---

## Common pitfalls

### Letting trees grow without depth limits

```python
DecisionTreeClassifier()    # max_depth=None — grows until pure
```

A tree with no depth limit memorizes every training row. Always set `max_depth`. Typical: 5-10.

### Using a single tree in production

Single decision trees are too unstable. Use Random Forest or GBT. The exception: when interpretability is the *primary* requirement (regulated domains).

### Ignoring class imbalance

For 1% positive rate datasets, naive trees predict 0% positive everywhere — accuracy 99%, recall 0. Use `class_weight="balanced"` or sample/reweight.

### Comparing accuracy on the training set

```python
clf.fit(X, y)
print(clf.score(X, y))    # 99% — overfitting!
```

Always evaluate on held-out data. For trees specifically, the gap between train and test accuracy is huge if you don't constrain depth.

### Trying every threshold for continuous features

Naive implementations try every unique value. With N=1M, that's 1M evaluations per feature per node. Sort once and sweep, or use histograms.

---

## Interview-ready checklist

- [ ] You can describe how a tree splits using Gini or variance reduction.
- [ ] You know the typical hyperparameters: `max_depth`, `min_samples_leaf`.
- [ ] You can articulate why single trees are high-variance.
- [ ] You know trees don't need feature scaling.
- [ ] You can explain three approaches to categorical features.
- [ ] You understand the foundation for GBTs and Random Forests.
- [ ] You can explain time complexity (training and inference).

---

**Next up:** [`02-gradient-boosted-trees.md`](02-gradient-boosted-trees.md) — the algorithm that takes us from one tree to thousands.
