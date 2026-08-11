# 10 — ML Models for Search Ranking

A focused tour of the models you should know when discussing ranking. Anchored to what's actually used in production at scale (MegaMart, Amazon, Google, etc.) — not an academic survey. For each model: what it is, when to use, strengths, weaknesses, and the interview-ready signal you should be able to deliver.

For the broader ranking *system* context (retrieval, candidate generation, multi-stage architecture), see [`../system-design/ecommerce-search-ranking/05-ranking-ml-model.md`](../system-design/ecommerce-search-ranking/05-ranking-ml-model.md) and [`../system-design/ecommerce-search-ranking/11-models-landscape.md`](../system-design/ecommerce-search-ranking/11-models-landscape.md). This file zooms in on the model choices.

---

## Mental model — five families

Ranking models cluster into five families. For each family, a one-line "when to use":

| Family | When to use |
|--------|-------------|
| **Tree-based GBMs** (XGBoost, LightGBM, CatBoost) | The default for tabular ranking features. >80% of production rankers. |
| **Linear models** (LogReg, FM) | Baselines; very large sparse features; explainability requirements. |
| **Neural ranking** (DNN, Wide&Deep, DCN, DeepFM) | High-cardinality features benefit from embeddings; tabular + text. |
| **Two-tower / bi-encoders** | Retrieval (candidate generation) — pre-compute item embeddings. |
| **Cross-encoders / transformers** | Final-stage re-ranking when relevance precision matters. |

Most production ranking stacks use multiple families together: a two-tower for retrieval, a tree-based GBM for first-stage ranking, an optional cross-encoder for re-ranking the top-K.

---

## Family 1: Gradient-Boosted Decision Trees (the workhorses)

**The most important family to understand for search ranking.** Every major ranking team uses these.

### How GBMs work (the 30-second mental model)

A GBM trains many decision trees in sequence. Each new tree is fit to predict the residual error of all previous trees combined. Final prediction is the sum of all tree outputs:

```
prediction = tree_1(x) + tree_2(x) + ... + tree_N(x)
```

Each tree is small (typically 4-8 deep). Trees split on feature values (`if price > 100 and category == "electronics"`). The ensemble captures complex non-linear interactions while being interpretable per-tree.

For ranking specifically, the loss function is what changes — instead of squared error, you minimize NDCG-aware objectives like LambdaRank.

### XGBoost

**What it is**: The gradient boosting framework that became dominant ~2015. Optimized C++ implementation; supports many objectives including `rank:ndcg` (LambdaMART).

```python
import xgboost as xgb

dtrain = xgb.DMatrix(X_train, label=y_train)
dtrain.set_group(group_sizes)    # group sizes per query

params = {
    "objective": "rank:ndcg",     # or rank:pairwise, rank:map
    "eval_metric": "ndcg@10",
    "max_depth": 6,
    "eta": 0.1,
    "tree_method": "hist",        # 5x faster than exact
}

model = xgb.train(params, dtrain, num_boost_round=300)
```

**Strengths:**
- Handles missing values natively (no imputation needed).
- Robust to feature scales (no normalization needed).
- Strong tabular performance.
- Mature, widely deployed.
- GPU support.
- Built-in feature importance.

**Weaknesses:**
- Hyperparameter tuning matters (`max_depth`, `eta`, `min_child_weight`).
- Can overfit if `n_estimators` too high without early stopping.
- Slower training than LightGBM.
- Categorical features need encoding.

**Interview signal**: "XGBoost with `rank:ndcg` is my default for ranking with engineered features. It's LambdaMART under the hood — listwise loss approximating NDCG."

### LightGBM

**What it is**: Microsoft's GBM implementation. Same fundamental algorithm as XGBoost; different splitting strategy (leaf-wise instead of level-wise) and histogram-based feature handling.

```python
import lightgbm as lgb

train_data = lgb.Dataset(X_train, label=y_train, group=group_sizes)

params = {
    "objective": "lambdarank",
    "metric": "ndcg",
    "ndcg_eval_at": [10],
    "num_leaves": 63,
    "learning_rate": 0.1,
    "label_gain": [0, 1, 3, 7, 15],   # gain per relevance level
}

model = lgb.train(params, train_data, num_boost_round=300)
```

**Strengths over XGBoost:**
- 2-10× faster training on big data.
- Lower memory usage.
- Native categorical feature support (no one-hot needed).
- Often slightly better metrics on text-heavy ranking.

**Weaknesses:**
- Leaf-wise splitting can overfit on small data — use depth limits.
- Slightly less mature ecosystem than XGBoost.

**Interview signal**: "LightGBM is my default for very large training sets — multi-million queries. The native categorical handling is a real win for ranking with high-cardinality features like seller_id."

### CatBoost

**What it is**: Yandex's GBM, designed around handling categorical features without manual encoding.

```python
from catboost import CatBoostRanker, Pool

train_pool = Pool(
    X_train, y_train,
    group_id=df_train["query_id"].values,
    cat_features=["category", "seller_id", "country"],
)

model = CatBoostRanker(
    loss_function="YetiRank",   # listwise; or PairLogit, QueryRMSE
    iterations=300,
    depth=6,
    learning_rate=0.1,
)
model.fit(train_pool)
```

**Strengths:**
- Best-in-class native categorical handling (target encoding done internally with leak prevention).
- Often the best out-of-the-box performance with minimal tuning.
- Handles missing values gracefully.

**Weaknesses:**
- Slower training than LightGBM (though closing the gap).
- Smaller community than XGBoost.

**Interview signal**: "CatBoost is the option I'd consider for ranking when high-cardinality categoricals dominate — query strings, item IDs, seller IDs. Its target encoding handles them without leakage."

### Quick comparison

| | XGBoost | LightGBM | CatBoost |
|--|---------|----------|----------|
| Training speed | Medium | **Fast** | Medium |
| Memory | Medium | **Low** | Medium |
| Categorical features | Manual encode | Native | **Native (best)** |
| Default tuning | Some needed | Some needed | **Often works OOTB** |
| Ecosystem maturity | **Best** | Good | Decent |
| Production usage | Most common | Common at scale | Specific shops (Yandex, some) |
| Ranking objective | `rank:ndcg` | `lambdarank` | `YetiRank` / `PairLogit` |

For most teams: **XGBoost is the safe default**; **LightGBM** for speed at scale; **CatBoost** when cat features dominate.

### Random Forest (for context)

**What it is**: Bagging-based tree ensemble. Trains many trees in parallel on bootstrap samples; averages predictions.

**Why it's not competitive for ranking**: Random forests don't have a natural ranking objective. They're for classification/regression; ranking via "predict P(click)" works but is weaker than LambdaMART.

**When you'd see it**: Baselines, exploratory analysis, occasionally as a candidate-generation feature scorer. **Never as a primary ranking model in production search teams in 2026.**

---

## Family 2: LambdaMART — the GBM that owns search ranking

This deserves its own section because it's *the* dominant ranking model in production.

### What it is

LambdaMART = LambdaRank gradients + MART (Multiple Additive Regression Trees, i.e., GBM).

The genius: NDCG isn't differentiable. LambdaRank approximates the gradient of NDCG by computing "lambda" gradients — for each pair of items in a query, the gradient is scaled by *how much NDCG would change if we swapped them*.

Then you plug that gradient into a standard GBM (the "MART" part). XGBoost's `rank:ndcg`, LightGBM's `lambdarank`, and CatBoost's `YetiRank` are all variants.

### Why it dominates

- **Listwise**: directly optimizes NDCG-shaped objective.
- **Gradient-boosted trees**: handles all the practical concerns (missing values, mixed feature types, robustness).
- **Mature**: 15+ years of production tuning across Microsoft (Bing), LinkedIn, Yahoo, MegaMart, Amazon, etc.
- **Fast inference**: tree models are cheap to evaluate.
- **Interpretable**: feature importance, SHAP values work.

### When *not* to use LambdaMART

- Pure embeddings-based ranking (e.g., final cross-encoder over BERT) — different paradigm.
- When training data is too small (<10k labeled queries) — high variance.
- When you need online learning — GBMs don't update incrementally well.

### Interview signal

> *"For most ranking work, LambdaMART via XGBoost or LightGBM is the right baseline. It directly optimizes a smoothed NDCG, handles tabular features natively, and has a 15-year track record at scale. I'd reach for neural models when the feature space is dominated by high-cardinality items or text — that's where embeddings add value over engineered features."*

---

## Family 3: Linear models (still useful)

### Logistic Regression

**What it is**: `P(click) = sigmoid(w · features + b)`. Linear in features.

```python
from sklearn.linear_model import LogisticRegression

model = LogisticRegression(max_iter=1000, C=1.0)
model.fit(X_train, y_train)
```

**When to use**:
- **Baselines** — always.
- Very large feature spaces (millions of sparse features) where GBMs would be expensive.
- High-volume scoring where inference cost matters.
- When interpretability is critical (regulated industries; debugging).

**Strengths:**
- Trains fast.
- Inference is a dot product — extremely fast.
- Stable; doesn't overfit easily with regularization.
- Coefficients are interpretable.

**Weaknesses:**
- Linear: can't capture interactions without explicit feature engineering.
- Sensitive to feature scales — needs normalization.

**Interview signal**: "I'd use logistic regression as a baseline against any new ranker. If the new model can't beat it by a meaningful margin, the new model isn't worth the complexity."

### Factorization Machines (FM)

**What it is**: Logistic regression with automatic pairwise feature interactions, learned via low-rank factorization.

```
score(x) = w₀ + Σ wᵢxᵢ + Σ Σ ⟨vᵢ, vⱼ⟩ xᵢxⱼ
```

Each feature gets a learned latent vector `vᵢ`. The interaction `xᵢxⱼ` is captured by the dot product of latent vectors instead of an explicit `wᵢⱼ` parameter.

**Why it matters historically**: Used heavily in CTR prediction at scale (Facebook, Microsoft) ~2010-2018. Captures interactions efficiently when the feature space is sparse.

**Modern usage**: Largely replaced by neural networks (DeepFM, DCN). Still occasionally used as a strong baseline.

**Variants**:
- **FFM (Field-aware FM)**: separate latent vectors per "field" of feature.
- **DeepFM**: combines FM with a deep neural network.

**Interview signal**: "FMs were a key model in CTR prediction before neural networks took over. They efficiently capture pairwise interactions in sparse feature spaces. DeepFM is the modern descendant — combines FM's interaction modeling with a deep network for higher-order patterns."

---

## Family 4: Neural network models for ranking

### DNN / MLP for ranking

**What it is**: A multi-layer perceptron on engineered features. Predicts P(click) or a relevance score.

```python
import torch.nn as nn

class RankingMLP(nn.Module):
    def __init__(self, n_features, hidden=[256, 128, 64]):
        super().__init__()
        layers = []
        prev = n_features
        for h in hidden:
            layers += [nn.Linear(prev, h), nn.ReLU(), nn.Dropout(0.2)]
            prev = h
        layers.append(nn.Linear(prev, 1))
        self.net = nn.Sequential(*layers)
    
    def forward(self, x):
        return self.net(x).squeeze(-1)
```

**When to use**:
- When features include high-cardinality categoricals (item ID, query) that benefit from embeddings.
- When you have enough labeled data (millions of queries).
- When other neural variants (Wide&Deep, DCN) would over-engineer for your need.

**Versus tree-based**: in practice, plain MLP on tabular features rarely beats LightGBM. The win comes from embedding high-cardinality features.

### Wide & Deep (Google, 2016)

**The architecture**:
- **Wide part**: linear model with cross-product features (memorization of specific feature combinations).
- **Deep part**: DNN with embedded features (generalization to new combinations).
- Final prediction: weighted sum of both.

**Why it works**: explicit cross features (e.g., `query="iphone" AND brand="apple"`) memorize known-good patterns; DNN generalizes to combinations not seen in training.

**Where used**: Google Play store, YouTube. Influential paper.

**Modern usage**: Largely subsumed by DCN and similar architectures, but still a reference point.

### DCN (Deep & Cross Network, 2017)

**What it is**: Replaces Wide&Deep's manual cross features with a "cross network" that learns explicit feature interactions of arbitrary degree.

```
cross_layer_0 = x
cross_layer_l+1 = x · cross_layer_l^T · w + b + cross_layer_l
```

Each cross layer adds one degree of interaction.

**Why it matters**: more efficient than Wide&Deep at learning high-order interactions; less manual engineering.

**Modern: DCN-V2** (2020) is the production-grade version, used at Google for ads ranking.

### DeepFM (2017)

**What it is**: FM (factorization machines) for low-order interactions + DNN for high-order. Shares feature embeddings across both parts.

**Why it works**: combines FM's principled pairwise modeling with DNN's flexibility.

**Production**: used at Huawei, ByteDance, others. Widely deployed in Chinese tech ecosystem.

### Comparing neural ranking architectures

| Model | Specialty | When to use |
|-------|-----------|-------------|
| Plain MLP | Generic feedforward | Fallback; simple structure |
| Wide&Deep | Manual + learned cross | Older; mostly replaced |
| DCN-V2 | Auto cross features | Modern default for tabular+embedding |
| DeepFM | FM + DNN sharing embeddings | High-cardinality sparse features |
| **Two-tower** | Retrieval (separable) | Pre-compute item embeddings |
| **Cross-encoder** | Re-ranking (joint) | High-precision final stage |

For typical tabular-feature ranking: **DCN-V2 or DeepFM** if you go neural. Otherwise GBM.

**Interview signal**: "For neural ranking on tabular features, DCN-V2 or DeepFM are the production-grade options. They learn feature interactions without manual cross-features. But they only beat XGBoost when the feature space includes high-cardinality categoricals worth embedding — e.g., item IDs over a million unique items."

---

## Family 5: Two-tower (bi-encoder) models — for retrieval

This is *not* a ranking model in the strict sense — it's the **retrieval / candidate generation** model. But it's so important to understand the search stack that it goes here.

### The architecture

Two separate encoders:
- **User/query tower**: encodes (query, user_features) → vector.
- **Item tower**: encodes (item_features) → vector.
- **Score**: dot product of the two vectors.

```python
import torch
import torch.nn as nn

class TwoTowerModel(nn.Module):
    def __init__(self, query_vocab, item_vocab, dim=128):
        super().__init__()
        # User tower
        self.q_emb = nn.Embedding(query_vocab, dim)
        self.user_mlp = nn.Sequential(nn.Linear(USER_FEAT, dim), nn.ReLU())
        # Item tower
        self.i_emb = nn.Embedding(item_vocab, dim)
        self.item_mlp = nn.Sequential(nn.Linear(ITEM_FEAT, dim), nn.ReLU())
    
    def encode_user(self, query_id, user_feat):
        return self.q_emb(query_id) + self.user_mlp(user_feat)
    
    def encode_item(self, item_id, item_feat):
        return self.i_emb(item_id) + self.item_mlp(item_feat)
    
    def forward(self, query_id, user_feat, item_id, item_feat):
        u = self.encode_user(query_id, user_feat)
        i = self.encode_item(item_id, item_feat)
        return (u * i).sum(dim=-1)
```

### Why two-tower works for retrieval

The defining property: **item embeddings can be pre-computed offline**. At serving time, you only encode the query, then do an Approximate Nearest Neighbor (ANN) search over pre-computed item vectors.

This is what makes retrieval over billions of items feasible at sub-100ms latency.

### Training: in-batch softmax

```python
# Within a batch of B (user, item) positive pairs:
user_embs = encoder.encode_users(...)    # (B, D)
item_embs = encoder.encode_items(...)    # (B, D)

scores = user_embs @ item_embs.t()         # (B, B)
labels = torch.arange(B)                   # diagonal = positives
loss = F.cross_entropy(scores, labels)
```

Each user's positive item is in position `i`; the other items in the batch act as "free" negatives.

### Strengths

- **Pre-computable**: item embeddings stored once; query encoded per-request.
- **Scalable**: ANN over millions/billions of items in milliseconds.
- **Composable**: same item embedding usable for related/similar items.

### Weaknesses

- **Lossy**: dot product can't capture some query-item interactions (e.g., "show items where query word appears in title").
- **Not for final ranking**: the bottleneck is precision; usually used to retrieve top-1000 candidates that a ranker then refines.

### Where used

- Google's YouTube recommendations (the famous 2016 paper).
- Facebook's news feed.
- Pinterest, Instagram, TikTok.
- Most search retrieval systems with embedding-based candidates.

### Interview signal

> *"Two-tower is the standard for retrieval — pre-compute item embeddings, ANN at serving time. The trade-off is bi-encoders can't model fine-grained query-item interactions; that's what the ranker on top is for. MegaMart almost certainly uses a two-tower style retrieval feeding into a tree-based ranker."*

---

## Family 6: Cross-encoders and transformer-based ranking

### Cross-encoders (BERT-style ranking)

**What it is**: Concatenate (query, item_text) and feed into a transformer. Output a single relevance score.

```
[CLS] query tokens [SEP] item tokens [SEP] → BERT → score
```

**Why it works**: the transformer's attention lets every query token interact with every item token. Captures fine-grained matches that bi-encoders can't.

### Strengths

- **Best-in-class precision**: state-of-the-art on most benchmarks (MS MARCO, BEIR).
- **Captures language understanding**: handles synonyms, paraphrase, intent.

### Weaknesses

- **Expensive at inference**: must run BERT for *each* (query, candidate) pair. Can't pre-compute.
- **Slow**: typically 10-100ms per pair on GPU. For 1000 candidates: 10-100s. Unusable as primary ranker.

### Production usage

- **Final-stage re-ranker** over top-K (typically K=20-100).
- Bi-encoder retrieves 1000 candidates → cross-encoder re-ranks top 100 → cheap features rank top 10.

### ColBERT — the middle ground

**What it is**: Late-interaction model. Compute token-level embeddings for query and item separately (bi-encoder-like), then compute MaxSim over token pairs.

```
score = Σ_query_tokens max_item_tokens (query_token · item_token)
```

**Why it matters**: captures token-level interactions like cross-encoders, but with pre-computable item embeddings like bi-encoders. Best-of-both-worlds for retrieval-first scenarios.

**Modern variant**: ColBERTv2 (2022) is the production-quality version.

### LLM-based rerankers

**What it is**: Use a large LLM (GPT-4, Claude, Llama) as a relevance judge.

```python
prompt = f"""
Given the query "{query}", rank the following items by relevance.
Items:
1. {item_1.title}
2. {item_2.title}
...
Output: ranked list of item indices.
"""
response = llm.complete(prompt)
```

**Strengths**:
- Zero-shot — no training needed.
- Excellent at understanding intent.
- Good for cold-start and tail queries.

**Weaknesses**:
- Very expensive ($0.001-0.01 per call).
- Slow (100ms-1s).
- Output quality varies; needs prompt engineering.
- Calibration is poor.

**Production usage**: experimental in 2026. Some teams use as a re-ranker for the very top results, or for offline labeling/distillation.

**Interview signal**: "LLM rerankers are emerging — useful for cold-start queries and as relevance graders for offline evaluation. For now, the cost makes them impractical as a per-request ranker at scale. The likely path is distillation: use the LLM to label data, train a smaller ranker on those labels."

---

## Family 7: Retrieval and embedding models (for context)

These aren't ranking models per se, but they feed into ranking systems.

### Word2Vec / Item2vec

Item embeddings learned from co-occurrence — items frequently clicked in the same session are nearby in embedding space.

**Used for**: nearest-neighbor item retrieval, "similar items" recommendations, embedding init for downstream models.

### Matrix Factorization

Classic recommender systems approach. User-item interaction matrix factored into user vectors and item vectors. Dot product = predicted preference.

**Used for**: collaborative filtering. Less common in modern search ranking but still relevant for personalization signals.

### ANN libraries (Faiss, ScaNN, HNSW)

Not models — *algorithms* for fast approximate nearest neighbor search over embedding spaces. Used after embedding models to retrieve candidates at scale.

```python
import faiss
import numpy as np

# Build index over item embeddings
index = faiss.IndexHNSWFlat(128, 32)
index.add(item_embeddings)

# Query
query_embedding = encoder.encode_query("running shoes")
distances, item_ids = index.search(query_embedding, k=1000)
```

**Variants**:
- **HNSW** (graph-based): fast, accurate; good default.
- **IVF + PQ** (clustering + quantization): smaller memory; for billion+ items.
- **ScaNN** (Google): state-of-the-art recall/speed trade-off.

**Interview signal**: "ANN over a two-tower's item embeddings is the standard retrieval pattern. Faiss-HNSW for millions of items; for billion-scale we'd quantize. 95% recall at top-1000 with sub-millisecond query is achievable."

---

## The full search ranking stack (MegaMart-likely)

Putting it all together, a typical production search ranking stack:

```
                User query
                    │
                    ▼
            Query understanding
              (entity extraction,
               intent classification,
               query expansion)
                    │
                    ▼
            ┌─────────────────────┐
            │  Stage 1: Retrieval │       ← Two-tower model + ANN
            │  → top 1000 items   │       ← Recall metric: ~95% R@1000
            └─────────────────────┘
                    │
                    ▼
            ┌─────────────────────┐
            │  Stage 2: Ranking   │       ← LambdaMART / XGBoost
            │  → top 100 items    │       ← NDCG@100
            └─────────────────────┘       ← Most "ranking" work happens here
                    │
                    ▼
            ┌─────────────────────┐
            │ Stage 3: Re-ranking │       ← Optional; transformer / LLM
            │  → top 10 items     │       ← For tail queries; high-stakes
            └─────────────────────┘
                    │
                    ▼
            ┌─────────────────────┐
            │  Business rules     │       ← Promote sponsored;
            │  & calibration      │         fairness; diversity;
            └─────────────────────┘         freshness boost
                    │
                    ▼
                Final results
```

**What MegaMart likely uses (reasonable inference):**

- **Retrieval**: two-tower model with ANN; possibly hybrid (lexical + semantic).
- **First-stage ranker**: GBM (LambdaMART, likely XGBoost or in-house variant).
- **Re-ranker**: maybe a DCN-style neural model for top-100; possibly transformer for tail queries.
- **Business layer**: sponsored insertion, fairness, freshness.

The point: **multiple models, different families, each suited to its stage's constraints.**

---

## Decision matrix — when to use what

For a ranking project, picking the model:

```
Q1: How much labeled data do we have?
   < 10k labeled queries:    → Logistic regression baseline
   10k–1M:                   → XGBoost / LightGBM
   > 1M:                     → LightGBM or neural

Q2: What's the feature space?
   Mostly tabular numerics:  → GBM
   Some high-cardinality cat: → CatBoost or LightGBM
   Heavy on text/embeddings: → Neural (DCN-V2 or transformer)

Q3: What's the latency budget?
   < 10ms (per-item):         → GBM
   10-50ms:                   → Light neural
   > 50ms (re-rank):          → Heavy neural / cross-encoder

Q4: Will we re-train often?
   Daily or more:             → Tree-based (fast retraining)
   Weekly or less:            → Anything
```

**Default for typical MegaMart-scale search ranking: LambdaMART via XGBoost or LightGBM.** Until you can show another model meaningfully beats it, you don't add complexity.

---

## Key concepts that show up in ranking model discussions

### Embeddings

A learned vector representation of a categorical feature. Item ID 12345 → 128-dim vector. Trained jointly with the model to maximize ranking objective.

**Why it matters**: lets neural models handle features that GBMs need encoded.

**Common choices**: 32-256 dims for items; 64-128 for queries; lower for less-cardinality fields.

### Calibration

A model's *raw scores* aren't necessarily probabilities. A score of 2.5 doesn't mean P(click) = 2.5.

**Calibration** maps raw scores to calibrated probabilities. Methods:
- **Platt scaling**: fit a logistic function on a held-out calibration set.
- **Isotonic regression**: non-parametric, more flexible.

**Why it matters for ranking**: business logic often combines model scores with revenue, fees, etc. — needs probabilities for the math to work.

### Multi-task learning

Train one model with multiple objectives simultaneously: predict click + dwell time + conversion. Share early layers; have task-specific heads.

**Why it matters**: more efficient training, better representations, handles data scarcity in some tasks.

**Variants**:
- **Hard parameter sharing**: same backbone, different heads.
- **Soft sharing (cross-stitch)**: tasks have separate networks but share information at every layer.
- **Mixture of Experts (MoE)**: tasks route to different sub-networks dynamically.

### Distillation

Train a small "student" model to mimic a large "teacher" model's outputs.

**Why it matters in ranking**:
- Train a slow, accurate cross-encoder.
- Distill into a fast bi-encoder or GBM.
- Get most of the precision at much lower inference cost.

### Position-bias correction

Click-through rate is biased by position. Models trained naively learn "predict click rate based on position" instead of relevance.

**Solutions**:
- Position as a feature, score at "position 1" at inference.
- Position-corrected CTR features.
- Inverse propensity weighting (IPW).

### Click models

Models of *user behavior*, not relevance:
- **PBM (Position-Based Model)**: P(click | rank) = P(examine | rank) × P(click | examine, relevance).
- **Cascade model**: user examines top-down, stops at first satisfactory.
- **DBN (Dynamic Bayesian Network)**: more sophisticated examine-and-act.

Used to derive position-bias propensities for unbiased learning.

---

## Models you might be asked about specifically

### "What's LambdaMART?"

> *"LambdaMART is the workhorse of search ranking. The 'Lambda' part refers to a clever trick — NDCG isn't differentiable, so you can't directly optimize it via gradient descent. LambdaRank approximates the gradient by computing a 'lambda' for each pair of items, scaled by how much NDCG would change if those items swapped positions. The 'MART' part is just gradient-boosted trees. Together: gradient-boosted trees that optimize a smoothed NDCG objective. XGBoost's `rank:ndcg` and LightGBM's `lambdarank` are LambdaMART implementations. It's been the dominant ranking model since ~2010 because it works extremely well on tabular features and trains in hours, not days."*

### "Why XGBoost over a neural network?"

> *"For tabular ranking features, XGBoost is usually competitive or better than a neural model, with several practical advantages: trains in hours not days, no GPU required, handles missing values natively, no feature normalization, interpretable via SHAP. I'd reach for neural when I have high-cardinality features that benefit from embeddings — long-tail item IDs, query text — or when I want to share representations across multiple ranking tasks. The decision is data-driven: if a DCN-V2 doesn't beat LightGBM by 1%+ in offline NDCG, the operational complexity isn't worth it."*

### "When would you use a transformer?"

> *"Transformers shine when query-item *language* matters — synonyms, paraphrase, intent understanding. The constraint is inference cost. A cross-encoder over BERT can take 50-100ms per (query, item) pair; can't run that on 1000 candidates per query. So transformers go in two places: (1) as a final re-ranker over the top 20-100, where the cost is acceptable, or (2) as a teacher for distillation — train a cheap student model to mimic the transformer's relevance judgments. Pure two-tower BERT for retrieval is also common — BERT-encoded query, BERT-encoded item, dot product."*

### "What's the typical evaluation metric?"

> *"For ranking, NDCG@K is the standard — it rewards relevant items in top positions, with a logarithmic discount that matches user attention. K depends on the surface: K=10 for first-page, K=100 for the full result list. Variants: MRR is when you have one canonical correct answer; MAP is for binary relevance. Beyond offline metrics, the gold standard is online A/B with click-through and conversion as primary; latency, error rate as guardrails. Long-tail effects show up in 30-day cohorts — a model can win on click and lose on retention."*

### "How do you handle cold-start items?"

> *"New items have no historical click data, so CTR-based features are uninformed. Three approaches:*
> *1. **Content-based features**: title, description, category, price, image embeddings. These work even with no clicks.*
> *2. **Bayesian smoothing**: blend the item's observed CTR with the category-average CTR, weighted by the item's impression count. With 0 impressions, it's all category-average; with 10k, mostly observed.*
> *3. **Multi-armed bandit-style exploration**: explicitly sample new items at higher rates to gather data faster. Thompson sampling with Beta-Binomial priors is standard.*
>
> *Most production systems combine all three."*

### "What's a feature you'd add to a ranking model?"

This is open-ended. Pick something you can defend with a hypothesis. Strong examples:

- **Personalization features**: (user × category) affinity. Hypothesis: users have category preferences that improve relevance for ambiguous queries.
- **Recency**: time since item listed. Hypothesis: fresh items are more attractive on a marketplace.
- **Price competitiveness**: item price relative to category median. Hypothesis: under-priced items win clicks.
- **Seller reputation**: seller's recent rating average. Hypothesis: trustworthy sellers convert better, even with similar items.
- **Query-item BM25**: lexical relevance score. Hypothesis: even with semantic models, lexical match captures intent precisely.

The pattern: **state hypothesis → describe computation → mention coverage / distribution checks → propose A/B test**.

---

## Common interview probes on models

**Probe**: "Why not just use a deep learning model for everything?"

**Answer**: "Deep models have higher complexity cost — training time, inference cost, infrastructure, debugging difficulty. They beat trees only in specific conditions (large data, high-cardinality features, language). For most tabular ranking, the 1-2% NDCG improvement from a DNN doesn't justify the operational cost. The principle: use the simplest model that achieves the bar. Adding complexity has to be earned."

**Probe**: "What's the difference between pointwise, pairwise, and listwise ranking?"

**Answer**:
- **Pointwise**: Score each (query, item) independently. Train as classification (click/no-click) or regression (relevance score). Doesn't model the *order* directly.
- **Pairwise**: For each query, take pairs (item_a, item_b) where one is more relevant. Loss penalizes wrong order. RankNet, RankSVM are pairwise.
- **Listwise**: Treat the whole ranked list as the unit of training. Optimize a list-level metric like NDCG. LambdaMART, ListNet, Approx-NDCG.

The hierarchy in expected effectiveness: listwise ≥ pairwise > pointwise, in exchange for compute cost. Most production: listwise (LambdaMART).

**Probe**: "How does LightGBM differ from XGBoost?"

**Answer**: "Two main differences. (1) Tree growth: XGBoost grows trees level-wise (all nodes at depth N expand together); LightGBM grows leaf-wise (the leaf with highest gain expands next). Leaf-wise can find better splits faster but overfits more on small data. (2) Histogram-based splitting: LightGBM bins continuous features upfront, then finds splits over bins. Much faster on big data. End result: LightGBM trains 2-10× faster on large datasets, often with comparable or slightly better metrics. XGBoost is more mature; LightGBM is the speed pick."

**Probe**: "What's overfitting in ranking, and how do you prevent it?"

**Answer**: "Same as classification, but the symptoms can be subtle in ranking. Common forms: model memorizes specific (query, item) pairs from training; model exploits historical click bias rather than learning relevance. Defenses: (1) Group-aware train/test split — no query in both. (2) Time-based split — train on past, test on future. (3) Regularization — `min_child_weight` for trees, dropout for neural. (4) Feature pruning — remove features with low signal-to-noise. (5) Early stopping — measure NDCG on validation, stop when it plateaus. (6) Cross-validation — GroupKFold for robust estimates."

---

## A model-selection cheat sheet for the interview

If you only remember a few things, remember this:

```
DEFAULT PLAYBOOK (in order)

1. Start with logistic regression (baseline).
2. Add XGBoost or LightGBM with rank:ndcg / lambdarank objective.
   → This is your production model for >80% of cases.
3. If high-cardinality features (item ID, query): try LightGBM with
   native categorical handling, or CatBoost.
4. If lots of data (>10M training rows) AND high-cardinality:
   try DCN-V2 or DeepFM.
5. If precision on top-K matters more than throughput:
   add a transformer cross-encoder as final-stage re-ranker.
6. For retrieval (not ranking): two-tower model + ANN.

VOICE THE TRADE-OFFS:
- "Tree models for tabular; neural for embeddings."
- "Listwise loss > pairwise > pointwise."
- "Offline NDCG is necessary but not sufficient — A/B is the truth."
- "LambdaMART is the safe default."

COMMON RED FLAGS in candidate answers:
- "I'd use a transformer" without justification.
- "Random forest for ranking" (it doesn't have a ranking objective).
- "Train end-to-end on raw clicks" (ignores position bias).
- "100% offline NDCG" (overfitting; ignore reality).
```

---

## Models worth NAMING but not deeply learning

Some models come up in conversation but aren't worth deep study for this interview:

- **AdaBoost**: precursor to gradient boosting. Replaced by XGBoost.
- **Naive Bayes**: text classification baseline. Rare in ranking.
- **K-Nearest Neighbors**: unscalable as a ranker.
- **Decision Tree** (single): unstable. Always use ensembles.
- **Linear SVM**: closest cousin to logistic regression; not commonly used for ranking.
- **MART** (without lambda): gradient-boosted regression. Subsumed by LambdaMART.
- **AlphaGo-style RL ranking**: niche, usually not for general search.

If they come up, you can name them and move on without deep technical engagement.

---

## A revised set of practice scenarios

For your prep, drill discussion of these specific model-related scenarios. Each: 60-90 second outline, aloud.

1. "We have 10M training queries and 50 features. Which model would you start with and why?"
2. "Our ranker is too slow at inference. Walk me through optimization options."
3. "We want to add personalization. How would you change the model architecture?"
4. "When would you reach for a transformer over LightGBM?"
5. "How does LambdaMART optimize NDCG when NDCG isn't differentiable?"
6. "We have a long tail of rare queries. How would you handle them?"
7. "Two models — A scores higher on offline NDCG, B is 10× faster. Which do you ship?"
8. "How would you build a feature that captures query-item semantic similarity?"

For each, build a 60-90s answer outline. Speak it aloud. Refine.

---

## Interview-ready checklist for models

- [ ] You can explain LambdaMART in 60 seconds.
- [ ] You can compare XGBoost, LightGBM, CatBoost.
- [ ] You can articulate when to use trees vs neural.
- [ ] You know two-tower for retrieval; cross-encoder for re-ranking.
- [ ] You can describe pointwise / pairwise / listwise.
- [ ] You can name 5+ neural ranking architectures (Wide&Deep, DCN, DeepFM, Two-tower, BERT cross-encoder).
- [ ] You know calibration, distillation, multi-task as concepts.
- [ ] You understand the production stack — retrieval → ranking → re-ranking → business rules.
- [ ] You voice trade-offs at every model decision.
- [ ] You default to "LambdaMART unless I have a specific reason to deviate."

---

**Reference back:**
- [`09-ml-implementation-format-update.md`](09-ml-implementation-format-update.md) — how to *discuss* models in the round (which is the actual format)
- [`03-ml-implementation-prep.md`](03-ml-implementation-prep.md) — the implementation patterns (NDCG, etc.)
- [`../system-design/ecommerce-search-ranking/05-ranking-ml-model.md`](../system-design/ecommerce-search-ranking/05-ranking-ml-model.md) — model architecture in the broader system
- [`../system-design/ecommerce-search-ranking/11-models-landscape.md`](../system-design/ecommerce-search-ranking/11-models-landscape.md) — landscape view
