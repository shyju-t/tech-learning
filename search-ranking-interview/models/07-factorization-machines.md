# 07 — Factorization Machines (FM)

**The 60-second mental picture:** Factorization Machines are logistic regression *plus* automatic pairwise feature interactions, learned via low-rank factorization. Each feature gets a learned latent vector; interaction `x_i × x_j` is captured by the dot product `⟨v_i, v_j⟩` instead of an explicit `w_{ij}` parameter. This makes FMs efficient on very sparse, high-dim CTR-style data where most feature pairs never co-occur. Historically dominant in CTR prediction (~2010-2018); today the parent of DeepFM and similar neural ranking models.

---

## Why FMs still matter

FMs are less commonly used in 2026 than they were in 2018 — neural networks have largely replaced them. But:

1. **They're the conceptual parent of DeepFM** — you can't understand DeepFM without FMs.
2. **They're still the right tool for some problems** — extreme sparsity, latency-critical, simple deployment.
3. **They show up in CTR-prediction interview discussions** — knowing them signals you've worked in this space.

Worth understanding even if you'll never deploy one fresh.

---

## The problem FM solves

Logistic regression scores:
```
score = w₀ + Σ wᵢxᵢ
```

This is **linear** — no interactions. To capture pairwise interactions in LR, you'd add explicit cross features:
```
score = w₀ + Σ wᵢxᵢ + Σ Σ wᵢⱼ xᵢxⱼ
```

Problem: with N features, you have O(N²) pairwise weights. For N=100k features (typical CTR setup with one-hot encoded queries × items), that's 10 billion parameters. Most of them never see training examples (most feature pairs never co-occur), so they can't be reliably learned.

FM's solution: instead of learning each `w_{ij}` independently, learn a low-dimensional embedding `v_i` for each feature, and define:
```
w_{ij} = ⟨v_i, v_j⟩ = Σ_k v_{i,k} × v_{j,k}
```

Now interactions are derived from feature embeddings. Two benefits:
1. **Parameter count drops**: from O(N²) to O(N × k) where k is the embedding dim (typically 8-32).
2. **Generalization**: even feature pairs unseen in training have a meaningful interaction, derived from the individual feature embeddings.

---

## The math

The FM scoring function:
```
score(x) = w₀ + Σ wᵢxᵢ + Σᵢ Σⱼ>ᵢ ⟨vᵢ, vⱼ⟩ xᵢxⱼ
```

Where:
- `w₀`: bias (scalar)
- `wᵢ`: linear weight per feature (one per feature)
- `vᵢ`: latent vector per feature (embedding of dim k, typically 8-32)
- `xᵢ`: feature value (often 0 or 1 for one-hot)

The pairwise interaction term `Σᵢ Σⱼ>ᵢ` looks O(N²) — but there's a clever rewriting:

```
Σᵢ Σⱼ>ᵢ ⟨vᵢ, vⱼ⟩ xᵢxⱼ = (1/2) Σ_k [(Σᵢ vᵢ,ₖ xᵢ)² − Σᵢ vᵢ,ₖ² xᵢ²]
```

This reduces interaction computation from **O(N² × k)** to **O(N × k)** — linear in features. Crucial for sparse high-dim problems.

For sparse `x` (most entries 0), only non-zero features matter, so it's O(non_zeros × k).

---

## From-scratch implementation (numpy)

```python
import numpy as np

class FactorizationMachine:
    def __init__(self, n_factors=10, learning_rate=0.01, n_epochs=20, l2=0.01):
        self.k = n_factors
        self.lr = learning_rate
        self.n_epochs = n_epochs
        self.l2 = l2
        self.w0 = 0.0
        self.w = None
        self.v = None
    
    def predict_score(self, X):
        """Compute FM scores. X shape (n, n_features); can be sparse."""
        # Linear part
        linear = self.w0 + X @ self.w
        
        # Pairwise interactions via the rewriting trick
        # Σ x_i v_i — shape (n, k)
        sum_v = X @ self.v
        # Σ x_i² v_i² — shape (n, k)
        sum_v_sq = (X * X) @ (self.v ** 2)
        
        # Pairwise = (1/2) Σ_k [(Σ x v)² - Σ (x v)²]
        pairwise = 0.5 * np.sum(sum_v ** 2 - sum_v_sq, axis=1)
        
        return linear + pairwise
    
    def predict_proba(self, X):
        score = self.predict_score(X)
        return 1 / (1 + np.exp(-score))
    
    def fit(self, X, y):
        n, n_features = X.shape
        self.w = np.zeros(n_features)
        self.v = np.random.normal(0, 0.01, size=(n_features, self.k))
        
        for epoch in range(self.n_epochs):
            # Compute predictions
            scores = self.predict_score(X)
            p = 1 / (1 + np.exp(-scores))
            
            # Gradient of log-loss w.r.t. score
            grad_score = (p - y)    # shape (n,)
            
            # Gradient w.r.t. w0
            grad_w0 = np.mean(grad_score)
            
            # Gradient w.r.t. w_i: Σ grad_score * x_i / n
            grad_w = X.T @ grad_score / n + self.l2 * self.w
            
            # Gradient w.r.t. v_{i,k}: x_i × ((Σ_j v_{j,k} x_j) - x_i v_{i,k}) × grad_score
            sum_v = X @ self.v    # (n, k)
            for k in range(self.k):
                # (n, n_features): for each sample, vector of x_i × (sum_v_k - x_i v_{i,k})
                contribution = X * (sum_v[:, k:k+1] - X * self.v[:, k])
                grad_v_k = (grad_score[:, None] * contribution).mean(axis=0) + self.l2 * self.v[:, k]
                self.v[:, k] -= self.lr * grad_v_k
            
            # Update w0, w
            self.w0 -= self.lr * grad_w0
            self.w -= self.lr * grad_w
            
            loss = -np.mean(y * np.log(p + 1e-15) + (1-y) * np.log(1-p + 1e-15))
            if epoch % 5 == 0:
                print(f"Epoch {epoch}: loss = {loss:.4f}")
```

This is a teaching implementation — full-batch gradient descent. Production FMs use SGD on sparse matrices and run in C++.

---

## Production usage

The most-used FM library is **xLearn** or **libFM** (older). For Python:

```python
# pip install pylibfm (older)
import pylibfm

# Or via xLearn
import xlearn as xl

# xLearn API
fm_model = xl.create_fm()
fm_model.setTrain("train.txt")
fm_model.setValidate("val.txt")

params = {
    "task": "binary",
    "lr": 0.2,
    "lambda": 0.002,
    "metric": "auc",
    "k": 8,    # number of factors
    "epoch": 20,
}

fm_model.fit(params, "fm_model.out")
```

Format expected (libsvm-style):
```
1 0:0.1 5:1 1024:1
0 3:0.2 8:1 999:1
```

In modern PyTorch/TensorFlow, FMs are usually a layer in a larger architecture, not a standalone library. We'll see this in DeepFM (file 09).

---

## Variants

### Field-aware FM (FFM)

Each feature has multiple latent vectors, one per "field" of feature it's interacting with.

```
score = w₀ + Σ wᵢxᵢ + Σᵢ Σⱼ>ᵢ ⟨vᵢ,F(j), vⱼ,F(i)⟩ xᵢxⱼ
```

Where `F(j)` is the field that feature j belongs to.

Example: feature `query="iphone"` interacts differently with feature `category="phone"` than with `country="US"`. FFM gives `query="iphone"` two embeddings: one for interacting with categories, one for interacting with countries.

**Used in production**: Criteo's CTR challenges. Achieves ~1% AUC over plain FM at ~10× the parameter count.

**Decreased usage in 2026**: subsumed by neural attention mechanisms, which learn similar field-specific behavior.

---

## Feature engineering for FMs

FMs eat sparse high-dimensional features. Typical setup:

### One-hot encode everything

```python
# Original:
# query=iphone, category=phone, user_age_bucket=25-34, country=US

# After one-hot:
# query_iphone=1, query_other=0, category_phone=1, category_other=0, ...
```

This produces a sparse matrix with thousands or millions of features.

### Feature hashing for very high cardinality

```python
from sklearn.feature_extraction import FeatureHasher

hasher = FeatureHasher(n_features=1_000_000, input_type="string")
X_hashed = hasher.transform(features)
```

Maps to fixed-dim hash buckets. Some collisions; usually fine.

### Low-cardinality numerics: bin them

```python
df["price_bucket"] = pd.qcut(df["price"], q=10, labels=False)
# One-hot the buckets
```

### Field structure

For FFM, you need to declare field IDs:
```
field_id:feature_id:value
1:42:1    # field 1 (query), feature 42 (iphone), value 1
2:17:1    # field 2 (category), feature 17 (phone)
```

---

## Strengths and weaknesses

**Strengths**:
- **Efficient on sparse data**: parameters scale O(features × k), not O(features²).
- **Generalizes to unseen pairs**: feature embeddings allow inference on never-co-occurred pairs.
- **Calibrated**: with sigmoid output, naturally outputs probabilities.
- **Fast inference**: linear in non-zero features × k.

**Weaknesses**:
- **Pairwise only**: no higher-order (triple, quadruple) interactions natively.
- **Overshadowed by neural nets**: DCN, DeepFM, transformers learn richer interactions.
- **Tooling**: less mature than XGBoost or PyTorch ecosystem.
- **Hyperparameter k**: small k underfits, large k overfits — tuning required.

---

## Where it fits in search ranking

FMs are largely *historical* for production search ranking in 2026:

- **Direct usage rare**: DeepFM has displaced standalone FM in most CTR pipelines.
- **Conceptual foundation**: FMs are the linear-interaction part of DeepFM, NFM, etc.
- **Niche**: ultra-low-latency or extreme-scale scenarios where neural overhead is unaffordable.

You'd probably never deploy a fresh FM today, but recognizing the FM "interaction shape" in DeepFM and DCN matters.

---

## Interview probes

### Q1: "Walk me through how Factorization Machines work."

**Answer**: "FMs extend logistic regression with pairwise feature interactions. The score is:
```
score = w₀ + Σ wᵢxᵢ + Σᵢ Σⱼ>ᵢ ⟨vᵢ, vⱼ⟩ xᵢxⱼ
```

The clever part is the `⟨vᵢ, vⱼ⟩` factor: instead of learning a separate weight for every pair (which would be O(N²) parameters), each feature gets a latent vector vᵢ of dimension k. The pairwise weight is the dot product.

Two benefits:
1. **Parameter efficiency**: O(N×k) vs O(N²). For N=100k and k=8: 800k parameters vs 10 billion.
2. **Generalization**: feature pairs that never co-occurred in training still get meaningful interaction strengths, derived from each feature's embedding.

There's also a clever computational trick — the pairwise sum can be rewritten as `(1/2)·Σₖ[(Σ x v)² − Σ (xv)²]`, reducing inference from O(N²×k) to O(N×k). This is what makes FMs practical at scale."

### Q2: "When would you reach for FM over logistic regression?"

**Answer**: "When pairwise feature interactions matter and the data is high-dimensional sparse.

Classic case: CTR prediction with one-hot encoded features. You have query × user × item × context — millions of features, but most pairs never co-occur. LR captures only individual feature effects. FM captures pairwise interactions efficiently.

Specifically:
- LR learns 'iphone queries get high CTR.'
- FM learns 'iphone queries interact with phone categories' (via the dot product of their embeddings).

Empirically, FM gets 1-3% AUC over LR on these datasets.

In 2026, you'd more likely reach for DeepFM (which is FM + DNN), but the FM intuition is the same."

### Q3: "What's the difference between FM and FFM?"

**Answer**: "Standard FM gives each feature *one* latent vector. FFM (Field-aware FM) gives each feature *one vector per field* it interacts with.

Example: feature `query=iphone` belongs to field 'query.' When it interacts with feature `category=phone` (field 'category'), FFM uses `v_iphone[for_category]`. When it interacts with `country=US` (field 'country'), it uses `v_iphone[for_country]`.

This captures the intuition: 'iphone' might pair with 'phone category' very differently than with 'US country.' Standard FM uses the same `v_iphone` for both interactions; FFM uses different vectors.

Trade-off: FFM has more parameters (N × num_fields × k), better expressive power, but more overfitting risk and slower training. Used to win CTR competitions; less popular in 2026 because attention-based neural models do similar things more flexibly."

### Q4: "How does the O(N²) → O(N) trick work?"

**Answer**: "The pairwise term is:
```
Σᵢ Σⱼ>ᵢ ⟨vᵢ, vⱼ⟩ xᵢxⱼ
```

For each component k of the latent vectors (k=1..K):
```
Σᵢ Σⱼ>ᵢ vᵢ,ₖ vⱼ,ₖ xᵢ xⱼ
```

This is half of `Σᵢ Σⱼ vᵢ,ₖ vⱼ,ₖ xᵢ xⱼ` minus the diagonal. Notice:
```
Σᵢ Σⱼ vᵢ,ₖ vⱼ,ₖ xᵢ xⱼ = (Σᵢ vᵢ,ₖ xᵢ)²
```

Because both sums multiply, and we expand the square. The diagonal subtraction removes self-interaction:
```
Σᵢ vᵢ,ₖ² xᵢ²
```

So:
```
Σᵢ Σⱼ>ᵢ vᵢ,ₖ vⱼ,ₖ xᵢ xⱼ = (1/2) [(Σᵢ vᵢ,ₖ xᵢ)² − Σᵢ vᵢ,ₖ² xᵢ²]
```

The right side is **O(N) per component**, summing to **O(N × k) total**. Compared to O(N² × k) for the naive double sum, this is a huge speedup at scale.

For sparse `x` (most zero), it's O(non_zeros × k) — even faster."

### Q5: "Why has DeepFM replaced FM in most production stacks?"

**Answer**: "DeepFM combines FM (for explicit pairwise interactions) with a DNN (for high-order non-linear interactions), sharing feature embeddings across both parts.

Three reasons it wins:
1. **Higher-order interactions**: FM handles only pairwise. DNN learns triple, quadruple, more complex combinations.
2. **Non-linearity**: FM is linear in interactions. DNN can learn non-linear patterns within and across feature embeddings.
3. **Shared embeddings**: same feature embeddings drive both the FM part and the DNN. End-to-end training.

In Kaggle CTR competitions (Criteo, Avazu) and production CTR systems (Huawei, ByteDance, Baidu), DeepFM consistently outperforms plain FM by 1-2% AUC. With infrastructure already in place for embeddings and DNNs, DeepFM is the natural successor."

---

## Common pitfalls

### Using FM on dense features

FMs were designed for sparse features. On dense numeric features (50 columns of CTR, price, age), they're not particularly compelling — XGBoost dominates.

### Wrong factor dimension k

- Too small (k=2): underfits pairwise interactions.
- Too large (k=64): overfits in sparse data.

Typical: k=8 to k=32. Tune via validation.

### Forgetting feature normalization

For continuous features mixed with one-hot: normalize to comparable scales. Otherwise, large continuous features dominate.

### Using FM when you actually want listwise ranking

FM scores items independently — it's pointwise. For ranking, use FM scores + sort, but you're missing the LambdaRank-style listwise benefit. Consider LambdaMART instead.

---

## Interview-ready checklist

- [ ] You can explain FM's parameter efficiency (O(N²) → O(N×k)).
- [ ] You know the pairwise sum has a clever O(N) computation.
- [ ] You know FFM extends with per-field embeddings.
- [ ] You can articulate why DeepFM has largely replaced FM.
- [ ] You know FMs target sparse high-dim CTR data.

---

**Next up:** [`08-mlp-and-dnn.md`](08-mlp-and-dnn.md) — neural network basics for ranking.
