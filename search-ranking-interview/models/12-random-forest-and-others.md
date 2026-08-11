# 12 — Random Forest and Other Models in Context

**The 60-second mental picture:** Random Forest is a tree ensemble like GBT, but trained via *bagging* (parallel, independent trees) instead of *boosting* (sequential, residual fitting). Each tree sees a bootstrap sample and a random subset of features. Predictions are averaged. RF is robust, easy to use, and parallelizable — but for ranking, it's almost never the right choice (no native ranking objective). This file also covers SVMs, naive Bayes, K-NN, and clustering — all "models you should know exist" but rarely deploy for ranking.

---

## Random Forest

### How it differs from GBT

| | Random Forest | Gradient Boosted Trees |
|--|---------------|------------------------|
| Training | Parallel, independent trees | Sequential, each tree fits residuals |
| Tree depth | Deep (full depth often) | Shallow (3-8 typical) |
| Sampling | Bootstrap (rows) + random features | Optional row sampling |
| Prediction | Average of trees | Sum of trees (weighted by lr) |
| Overfitting risk | Low (bagging stabilizes) | Higher (boosting can amplify) |
| Tuning | Simple | More complex |
| Speed | Parallelizable | Sequential |

Both are tree ensembles, but the algorithm is fundamentally different.

### The math

```
Train M trees independently:
For m = 1 to M:
    Bootstrap sample S_m from training data (sample with replacement, ~63% unique rows)
    At each split, randomly select sqrt(n_features) features
    Build deep decision tree on S_m

Predict:
    classification: vote among trees
    regression: average tree predictions
```

The randomness comes from two sources:
1. **Bootstrap**: each tree sees ~63% of training rows.
2. **Feature subsampling**: each split considers only a random subset of features.

These force trees to be diverse. Averaging diverse high-variance estimators yields a low-variance ensemble.

### Implementation (numpy sketch)

```python
import numpy as np
from sklearn.tree import DecisionTreeClassifier

class SimpleRandomForest:
    def __init__(self, n_estimators=100, max_features="sqrt", max_depth=None):
        self.n_estimators = n_estimators
        self.max_features = max_features
        self.max_depth = max_depth
        self.trees = []
    
    def fit(self, X, y):
        n_samples, n_features = X.shape
        
        if self.max_features == "sqrt":
            n_max_features = int(np.sqrt(n_features))
        else:
            n_max_features = n_features
        
        for _ in range(self.n_estimators):
            # Bootstrap sample
            indices = np.random.choice(n_samples, n_samples, replace=True)
            X_boot = X[indices]
            y_boot = y[indices]
            
            # Train tree with feature subsampling
            tree = DecisionTreeClassifier(
                max_depth=self.max_depth,
                max_features=n_max_features,
            )
            tree.fit(X_boot, y_boot)
            self.trees.append(tree)
    
    def predict_proba(self, X):
        # Average probabilities across trees
        all_probas = np.array([tree.predict_proba(X)[:, 1] for tree in self.trees])
        return all_probas.mean(axis=0)
    
    def predict(self, X, threshold=0.5):
        return (self.predict_proba(X) >= threshold).astype(int)
```

### Production usage

```python
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor

model = RandomForestClassifier(
    n_estimators=500,
    max_depth=None,           # let trees grow fully
    max_features="sqrt",      # standard for classification
    min_samples_leaf=5,
    n_jobs=-1,                # parallelize across cores
    random_state=42,
)
model.fit(X_train, y_train)
probas = model.predict_proba(X_test)[:, 1]
```

### Hyperparameters that matter

| Parameter | Effect | Typical |
|-----------|--------|---------|
| `n_estimators` | Number of trees | 100-1000 |
| `max_depth` | Tree depth (None = unlimited) | None or 10-20 |
| `max_features` | Features per split | "sqrt" (class), 1/3 (reg) |
| `min_samples_leaf` | Min samples per leaf | 1-10 |
| `bootstrap` | Use bootstrap samples | True |
| `n_jobs` | Parallelism | -1 (all cores) |

### Strengths and weaknesses

**Strengths**:
- **Robust**: less hyperparameter sensitive than GBT.
- **Parallel**: trees train independently — uses all cores.
- **Resistant to outliers**: bagging averages them out.
- **Feature importance**: built-in.
- **Out-of-bag (OOB) score**: free held-out estimate (rows not in a tree's bootstrap).

**Weaknesses**:
- **Generally worse than GBT** on tabular data (1-3% AUC).
- **Larger memory**: deeper trees, more of them.
- **Slower inference**: many trees to evaluate.
- **No ranking objective**: can't optimize NDCG directly.

### Why RF is rarely used for production search ranking

Three reasons:
1. **No ranking-specific objective**: RF predicts P(click); doesn't optimize NDCG. LambdaMART does.
2. **GBT typically beats RF** by 1-3% NDCG on tabular ranking.
3. **No advantage for the ranking-specific use case**: RF's strengths (parallelism, robustness) don't compensate for the lack of ranking optimization.

When you'd see RF:
- **Baseline**: simple to set up, give a reference NDCG.
- **Feature importance studies**: less biased than single tree.
- **Specific scenarios** where ensemble interpretability matters.

For interview: know RF exists, know it's not the right ranking choice, can articulate why.

---

## Support Vector Machines (SVM)

### How it works

SVM finds the hyperplane that maximally separates positive and negative classes. With the kernel trick, it can do non-linear separation.

```
score = w · x + b        (linear SVM)
score = Σ α_i K(x_i, x) + b    (kernel SVM)
```

For ranking: **RankSVM** uses pairwise loss with SVM machinery.

### When to use

In 2026: **almost never for ranking**. SVMs were popular ~2005-2015; have been superseded by:
- GBTs for tabular.
- Neural networks for unstructured.

You'd see them in:
- **Legacy systems**.
- **Very small datasets** (<10k examples).
- **Specific structured prediction tasks**.

### Why SVM lost the ML race

- Doesn't scale to big data (kernel SVM is O(N²) memory).
- Tuning is hard (kernel choice, regularization).
- Needs feature scaling.
- Not differentiable end-to-end (so can't combine with neural nets).
- Tree-based methods dominated tabular; transformers dominated unstructured.

For interview: name them; know they're not the ranking choice.

---

## Naive Bayes

### How it works

Apply Bayes' rule with a "naive" independence assumption:

```
P(class | features) = P(class) × Π P(feature_i | class)
```

The "naive" part: assumes features are independent given the class. Often wrong; surprisingly works.

### When to use

- **Text classification**: spam detection, sentiment. Bag-of-words features make the independence assumption less terrible.
- **Quick baseline**: sklearn `MultinomialNB`, fast to train.
- **Resource-constrained**: very small footprint.

### When NOT to use

For ranking: the independence assumption is too strong. Features in ranking are heavily correlated (CTR with item popularity, position with CTR, etc.). NB ranks poorly.

For interview: know it exists; never use for ranking.

---

## K-Nearest Neighbors (K-NN)

### How it works

For a query item, find the K most similar training items. Predict the label as the majority (classification) or average (regression).

### When to use for ranking

In production search ranking: **almost never** as a primary model. K-NN has fundamental issues:
- O(N) inference per query (or O(log N) with KD-trees / ball trees on low dim).
- Memory: stores entire training set.
- No learning: doesn't generalize beyond the examples.

But it shows up in retrieval as ANN over learned embeddings (file 10 covered this). That's K-NN over a learned space, not raw features.

### When to use

- **As a baseline**: "what does pure similarity give?"
- **Small datasets** with low-dim features.
- **Anomaly detection**: find points with no nearby neighbors.

For interview: know it exists; useful as foundation for understanding ANN-based retrieval.

---

## Clustering and unsupervised methods

For search ranking, supervised methods dominate. But clustering shows up in:

### Item similarity / category discovery
```python
from sklearn.cluster import KMeans
km = KMeans(n_clusters=100, random_state=42)
km.fit(item_embeddings)
```

Cluster items into categories (post-hoc) for navigation, recommendations.

### User segmentation
```python
km = KMeans(n_clusters=50)
km.fit(user_features)
```

Segment users for personalized models.

### Embedding visualization
t-SNE or UMAP for inspecting learned embeddings:
```python
from sklearn.manifold import TSNE
tsne = TSNE(n_components=2)
embeddings_2d = tsne.fit_transform(item_embeddings[:1000])
plt.scatter(embeddings_2d[:, 0], embeddings_2d[:, 1])
```

### Hierarchical clustering / topic modeling
For text: LDA, BERTopic to group documents.

For ranking: clustering is a tool for exploration and feature engineering, not a ranking model itself.

---

## A model "doesn't fit" decision tree

When picking a model for a ranking project, a quick-and-dirty filter:

```
Is the data tabular?
   ├── Yes
   │   ├── Lots of high-cardinality categoricals?
   │   │   ├── Yes → LightGBM / CatBoost
   │   │   └── No → XGBoost
   │   └── Need to optimize NDCG specifically? → LambdaMART variant
   └── No
       ├── Text-heavy?
       │   ├── Retrieval at scale → Two-tower / ColBERT
       │   └── Re-ranking precision → Cross-encoder (BERT)
       ├── Sequences / multi-modal? → Transformer-based
       └── Image/video? → CNN / ViT-based

Special cases:
   ├── Very high-dim sparse features → Logistic regression
   ├── Need online learning → Logistic regression (SGD)
   ├── Need extreme interpretability → Linear model + SHAP
   └── Need <1ms inference → Linear model or shallow GBT
```

For MegaMart search ranking: the answer is almost certainly some flavor of LambdaMART, possibly augmented with neural retrieval (two-tower) and optional transformer re-ranking.

---

## Interview probes (covering this whole landscape)

### Q1: "Why is Random Forest typically worse than GBT for ranking?"

**Answer**: "Three reasons:

1. **No ranking objective**: RF doesn't optimize NDCG. It predicts P(click) (or relevance score). LambdaMART optimizes NDCG directly via the lambda gradients.

2. **Bagging vs boosting trade-off**: bagging stabilizes high-variance estimators. Boosting iteratively reduces bias. Both are useful, but for tabular ranking with engineered features, GBT's iterative refinement consistently beats RF's averaging. Empirically, 1-3% NDCG difference.

3. **Tuning ceiling**: RF tops out at simple bagging benefits. GBT keeps improving with proper tuning (learning rate, regularization, etc.).

That said, RF's robustness can make it a good baseline. If your fancy LambdaMART can't clearly beat a default RF, something's wrong with your training pipeline."

### Q2: "When would you use SVM in 2026?"

**Answer**: "Honestly, almost never for new projects. SVMs were dominant ~2005-2015 but have been superseded:
- Tree-based methods (XGBoost, LightGBM) dominate tabular.
- Neural networks dominate unstructured (text, images).
- SVMs don't scale to big data (kernel SVMs are O(N²) memory).
- They're hard to combine end-to-end with neural components.

You'd see them in:
- **Legacy systems** that haven't migrated.
- **Very small datasets** (<10k samples) where their margin maximization helps.
- **Specific structured prediction** like sequence labeling with structured SVMs (rare).

For an MegaMart-scale ranking system: not the right choice."

### Q3: "Are there any tasks K-NN is still good for?"

**Answer**: "K-NN as a primary classifier/ranker: rarely. But the *idea* — find nearest neighbors in some learned space — is fundamental to retrieval.

Where K-NN shines:
- **ANN-based retrieval**: not raw K-NN, but K-NN over learned embeddings (two-tower output, BERT embeddings). This is how billion-item retrieval works at scale.
- **Anomaly detection**: items far from any training data are likely anomalies.
- **Quick prototyping**: 'do similar inputs have similar labels?' is a useful first check.
- **Interpretability**: 'this prediction is based on these K most similar training examples' is satisfying.

For ranking: the dominant 'K-NN-like' use is ANN retrieval. The rest is mostly historical."

### Q4: "How would you evaluate whether a different model family is worth trying?"

**Answer**: "I'd be cautious about adding model complexity without clear evidence. The criteria:

1. **Simple baseline first**: get LambdaMART or XGBoost-rank working with engineered features. Establish the baseline NDCG.

2. **Identify specific weaknesses**: where is the baseline failing? Tail queries? High-cardinality features? Specific intent types?

3. **Match model to weakness**:
   - Tail queries with text → transformer.
   - High-cardinality items → DeepFM or two-tower.
   - Sequence understanding → recurrent or transformer.

4. **A/B in offline eval first**: train candidate model; evaluate on the held-out set. If offline NDCG improves >1% on the relevant slice, consider an online test.

5. **Account for cost**: a model with 1% better NDCG but 10× inference cost is rarely worth it. The complexity has to justify itself.

My typical default: start with LambdaMART. Only add neural components when there's a clear motivation (e.g., embeddings unlock a feature class). Don't add complexity for the sake of trendiness."

### Q5: "What's the biggest mistake teams make in choosing models for ranking?"

**Answer**: "Reaching for transformers/DNNs without justification. Three failure modes:

1. **'Bigger model = better'**: a transformer is 10× more expensive but gives 0.5% NDCG over XGBoost. Often not worth it for production.

2. **Ignoring feature engineering**: spending months on architecture while the basic features (CTR, recency, query-item match) aren't well-engineered. Features matter more than model.

3. **Wrong stage choice**: putting a slow model (cross-encoder) at the wrong layer (retrieval). Always match model expense to candidate-set size.

The right framing: pick the *cheapest* model that achieves the bar. Add complexity only when it earns its keep — measured by offline NDCG on a held-out set, then online A/B.

For ranking specifically: the production pattern is GBT first-stage + (optional) neural re-ranker. Inverting that — neural ranker, no GBT — is almost always wrong at scale."

---

## Interview-ready checklist

- [ ] You know Random Forest exists; why it's rarely the ranking choice.
- [ ] You can compare RF vs GBT (bagging vs boosting; parallel vs sequential).
- [ ] You know SVM is largely historical for ranking.
- [ ] You know naive Bayes exists; not for ranking.
- [ ] You know K-NN's role is in ANN-based retrieval, not as primary ranker.
- [ ] You know clustering is for exploration, not ranking.
- [ ] You can articulate when to add complexity (with measurable offline win + cost justification).

---

## Wrap-up

The 12 model files in this folder cover the production landscape for search ranking:

- **Tree-based** (files 01-05): the workhorses — decision trees, GBT, XGBoost, LightGBM, LambdaMART.
- **Linear/structured** (files 06-07): logistic regression, factorization machines.
- **Neural** (files 08-11): MLP, DCN/DeepFM, two-tower, BERT/cross-encoders.
- **Other** (file 12): Random Forest, SVM, K-NN, clustering — for context.

The decision matrix:
- **Tabular ranking, < 10M rows**: XGBoost.
- **Tabular ranking, > 10M rows, high-cardinality**: LightGBM or CatBoost.
- **Retrieval at scale**: two-tower + ANN.
- **Re-ranking precision**: cross-encoder.
- **Sparse high-dim**: logistic regression.
- **Foundation / baseline**: logistic regression.

For the MegaMart interview: the safe answer is almost always **LambdaMART (XGBoost or LightGBM)** as the ranker, **two-tower** for retrieval, with **cross-encoder** as optional re-ranker for top results.

Reference back to [`../09-ml-implementation-format-update.md`](../09-ml-implementation-format-update.md) for how to *discuss* model choices in the interview, and [`../10-ml-models-for-ranking.md`](../10-ml-models-for-ranking.md) for the landscape view.
