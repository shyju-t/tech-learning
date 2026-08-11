# 09 — DCN and DeepFM

**The 60-second mental picture:** DCN (Deep & Cross Network) and DeepFM are neural rankers designed to combine **explicit feature interactions** with the **non-linear power of DNNs**. DCN learns auto-cross features via a "cross network." DeepFM combines factorization machines (pairwise interactions) with a DNN, sharing embeddings. Both are production-grade for CTR prediction; both build on the MLP foundation (file 08).

---

## Why these models exist

Pure MLPs on categorical embeddings can in principle learn any interaction — but in practice they don't, especially low-order interactions that are simple but important.

Example: "iPhone × Apple" is a useful pairwise interaction. An MLP *could* learn it through layers, but:
- Needs lots of training data.
- Optimization gets stuck on the right combinations.
- Pure MLP buries this signal in noise.

The fix: explicitly model low-order interactions, then add DNN on top for higher-order.

This is the key idea behind both DCN and DeepFM (and many similar architectures: NFM, xDeepFM, AutoInt).

---

## DeepFM — the FM + DNN hybrid

Architecture:

```
                    Input features (sparse + dense)
                              ↓
                    [Embedding layer per feature]
                              ↓
                ┌─────────────────────────────────┐
                ↓                                  ↓
        [FM component]                      [DNN component]
        (linear + pairwise)                 (multi-layer MLP)
                ↓                                  ↓
                └────────────── + ────────────────┘
                              ↓
                       [Sigmoid output]
```

**FM component**: linear weights + pairwise interactions via factorized vectors (file 07).

**DNN component**: same embeddings flattened, fed through 2-4 dense layers, output a single value.

**Combined output**: sum of FM and DNN, passed through sigmoid.

The key trick: **shared embeddings**. The FM uses each feature's vector for pairwise interactions; the DNN uses the same vector for higher-order learning. End-to-end training updates both consistently.

---

## DeepFM math

For features `x = (x_1, ..., x_n)` with embeddings `V = (v_1, ..., v_n)`:

**FM part**:
```
y_FM = w_0 + Σ wᵢxᵢ + Σᵢ Σⱼ>ᵢ ⟨vᵢ, vⱼ⟩ xᵢxⱼ
```

**DNN part**:
```
a_0 = concat(v_1 x_1, v_2 x_2, ..., v_n x_n)    # flatten embeddings
a_l = ReLU(W_l a_{l-1} + b_l)                    # standard MLP
y_DNN = w_out · a_L + b_out
```

**Output**:
```
p = sigmoid(y_FM + y_DNN)
```

Training: standard backprop with cross-entropy loss.

---

## DeepFM in PyTorch

```python
import torch
import torch.nn as nn

class DeepFM(nn.Module):
    def __init__(
        self,
        feature_dims: list[int],    # cardinality of each feature
        embedding_dim: int = 8,
        mlp_hidden: list[int] = [256, 128, 64],
        dropout: float = 0.2,
    ):
        super().__init__()
        n_features = len(feature_dims)
        
        # Linear part (one weight per feature)
        self.linear = nn.ModuleList([
            nn.Embedding(card, 1) for card in feature_dims
        ])
        self.bias = nn.Parameter(torch.zeros(1))
        
        # Embeddings (one vector per feature)
        self.embeddings = nn.ModuleList([
            nn.Embedding(card, embedding_dim) for card in feature_dims
        ])
        
        # DNN
        dnn_input_size = n_features * embedding_dim
        layers = []
        prev = dnn_input_size
        for h in mlp_hidden:
            layers += [nn.Linear(prev, h), nn.ReLU(), nn.Dropout(dropout)]
            prev = h
        layers.append(nn.Linear(prev, 1))
        self.dnn = nn.Sequential(*layers)
    
    def forward(self, x):
        """x: (batch_size, n_features) — integer feature indices."""
        batch_size = x.size(0)
        
        # Linear part: sum of per-feature linear weights
        linear_terms = sum(emb(x[:, i]).squeeze(-1) for i, emb in enumerate(self.linear))
        
        # Embeddings: stack per-feature embeddings
        emb_list = [emb(x[:, i]) for i, emb in enumerate(self.embeddings)]
        emb_stack = torch.stack(emb_list, dim=1)  # (batch, n_features, emb_dim)
        
        # FM pairwise: (1/2) [(Σ v_i)² - Σ v_i²]
        sum_emb = emb_stack.sum(dim=1)              # (batch, emb_dim)
        sq_sum_emb = (emb_stack ** 2).sum(dim=1)    # (batch, emb_dim)
        fm_pairwise = 0.5 * (sum_emb ** 2 - sq_sum_emb).sum(dim=-1)
        
        fm_output = self.bias + linear_terms + fm_pairwise
        
        # DNN
        emb_flat = emb_stack.view(batch_size, -1)   # (batch, n_features * emb_dim)
        dnn_output = self.dnn(emb_flat).squeeze(-1)
        
        return fm_output + dnn_output    # raw logits


# Usage:
model = DeepFM(
    feature_dims=[1000, 500, 100, 50],   # 4 categorical features with these cardinalities
    embedding_dim=8,
    mlp_hidden=[256, 128, 64],
)

# Forward
x = torch.randint(0, 50, (32, 4))    # batch of 32, 4 features each
logits = model(x)
probas = torch.sigmoid(logits)
```

For continuous features, mix in alongside the categoricals (one approach: bin them first).

---

## DCN — Deep & Cross Network

**The idea**: replace DeepFM's FM part with a more general "cross network" that learns explicit feature crosses of *arbitrary degree*, not just pairwise.

### The cross layer

```
x_0 = input (combined embeddings + dense features)
x_{l+1} = x_0 · x_l^T · w_l + b_l + x_l
```

Read carefully: `x_0 · x_l^T` is an outer product; `w_l` projects it back to vector. The result is added to `x_l` (residual connection).

After L cross layers, `x_L` has explicit feature interactions of degree `(L+1)`.

Combined architecture:
```
              Input: embeddings + dense features
                       ↓
            ┌───────────────────────┐
            ↓                        ↓
      [Cross network]         [Deep network (MLP)]
            ↓                        ↓
            └────────── concat ──────┘
                       ↓
                  [Output layer]
```

### DCN-V2 (the production-grade version)

The original DCN had a limitation: the cross layer is rank-1. DCN-V2 (2020) uses:
```
x_{l+1} = x_0 ⊙ (W_l x_l + b_l) + x_l
```

Where `W_l` is a full matrix (not a projection). Higher capacity, better expressiveness.

In practice, DCN-V2 is what's deployed at Google for ads ranking.

---

## DCN-V2 in PyTorch

```python
class CrossLayer(nn.Module):
    def __init__(self, input_dim: int):
        super().__init__()
        self.linear = nn.Linear(input_dim, input_dim)
    
    def forward(self, x_0, x_l):
        # x_0 ⊙ (W x_l + b) + x_l
        return x_0 * self.linear(x_l) + x_l


class CrossNetwork(nn.Module):
    def __init__(self, input_dim: int, n_layers: int = 3):
        super().__init__()
        self.layers = nn.ModuleList([CrossLayer(input_dim) for _ in range(n_layers)])
    
    def forward(self, x):
        x_0 = x
        for layer in self.layers:
            x = layer(x_0, x)
        return x


class DCN(nn.Module):
    def __init__(
        self,
        feature_dims: list[int],
        n_dense: int,
        embedding_dim: int = 8,
        mlp_hidden: list[int] = [256, 128, 64],
        n_cross_layers: int = 3,
    ):
        super().__init__()
        self.embeddings = nn.ModuleList([
            nn.Embedding(card, embedding_dim) for card in feature_dims
        ])
        
        input_dim = len(feature_dims) * embedding_dim + n_dense
        
        self.cross = CrossNetwork(input_dim, n_layers=n_cross_layers)
        
        layers = []
        prev = input_dim
        for h in mlp_hidden:
            layers += [nn.Linear(prev, h), nn.ReLU()]
            prev = h
        self.deep = nn.Sequential(*layers)
        
        self.output = nn.Linear(input_dim + mlp_hidden[-1], 1)
    
    def forward(self, x_cat, x_dense):
        # x_cat: (batch, n_cat_features) integer indices
        # x_dense: (batch, n_dense_features) continuous values
        emb = torch.cat([emb(x_cat[:, i]) for i, emb in enumerate(self.embeddings)], dim=-1)
        x = torch.cat([emb, x_dense], dim=-1)    # (batch, input_dim)
        
        cross_out = self.cross(x)
        deep_out = self.deep(x)
        
        combined = torch.cat([cross_out, deep_out], dim=-1)
        return self.output(combined).squeeze(-1)
```

---

## How they differ — DCN vs DeepFM vs alternatives

| Architecture | Low-order interactions | High-order interactions | Memory | Production usage |
|--------------|------------------------|--------------------------|---------|------------------|
| **MLP only** | Implicit (hard) | Implicit | Low | Sometimes baseline |
| **DeepFM** | FM (explicit pairwise) | DNN | Medium | Common, esp. China |
| **DCN-V2** | Cross network (auto) | DNN | Medium | Google ads, big tech |
| **xDeepFM** | CIN (compressed) | DNN | High | Less common |
| **AutoInt** | Self-attention | Self-attention | High | Research-grade |

DeepFM is **simpler**; DCN-V2 is **more flexible**; both work well in production.

For ranking work today: either is a strong choice. DCN-V2 is somewhat more popular at top tech companies; DeepFM is widespread in CTR-heavy industries.

---

## Hyperparameters that matter

For both DCN and DeepFM:

### Architecture
- **Embedding dim**: 8-32 typical. Higher for very large vocabularies.
- **MLP hidden sizes**: [256, 128, 64] is standard.
- **Cross layers** (DCN): 2-4. More than 4 rarely helps.
- **Dropout**: 0.1-0.3.

### Training
- **Optimizer**: AdamW with `lr=1e-3, weight_decay=1e-4`.
- **Batch size**: 1024-8192 (CTR data is fast).
- **Epochs**: 5-20 with early stopping.

### Regularization on embeddings
- **L2 on embedding tables**: small (1e-5).
- **Embedding dropout**: occasionally helpful for very large vocabularies.

---

## Feature engineering

These models thrive on:

### Sparse categorical features
The whole point of these architectures. One-hot encode or directly use IDs:

```python
# Hash high-cardinality features
feature_indices = hash_feature(values, n_buckets=100000)
```

### Combined sparse + dense
```python
# Concatenate after embedding
all_features = torch.cat([item_emb, user_emb, dense_features], dim=-1)
```

### Field structure
DeepFM uses field information implicitly via separate embedding tables. DCN-V2 doesn't distinguish fields by default; can be extended.

---

## Strengths and weaknesses

### DeepFM
**Strengths**:
- Combines explicit pairwise + non-linear DNN.
- Simpler than DCN.
- Strong empirical results on CTR data.
- Shared embeddings reduce parameters.

**Weaknesses**:
- Pairwise only (FM part).
- DNN part is generic — doesn't encode structure.

### DCN-V2
**Strengths**:
- Auto-discovers feature crosses of any degree.
- More flexible than DeepFM.
- Production-deployed at scale (Google).

**Weaknesses**:
- More parameters.
- Less interpretable.
- Slightly more complex to implement.

---

## Where they fit in search ranking

For search ranking specifically:

- **DeepFM / DCN are common in CTR-heavy ranking** (ads, recommendations, feeds).
- **For pure search ranking**, GBT (LambdaMART) often still wins on engineered features.
- **The crossover**: ranking with rich query embeddings, item embeddings, user history — neural becomes competitive.

For MegaMart search ranking specifically: GBT remains the dominant first-stage ranker. DeepFM-style models *might* be used in re-ranking or ads ranking. The interview won't expect deep DCN/DeepFM expertise; basic familiarity suffices.

---

## Interview probes

### Q1: "Why combine FM with a DNN in DeepFM?"

**Answer**: "Each captures different patterns:

- **FM** efficiently models pairwise feature interactions via factorized vectors. Good for low-order patterns like 'iPhone query × phone category.'
- **DNN** captures high-order non-linear interactions. Good for complex patterns like 'iPhone query × phone category × evening hour × user has history of high-end purchases.'

Pure DNN can in principle learn pairwise too, but in practice it doesn't easily — the model has to discover them through layers, which requires lots of data and good optimization. By providing FM as an explicit pathway for pairwise, the model gets those for free.

Sharing embeddings between FM and DNN is the key. End-to-end training keeps them consistent. The combined output captures both kinds of signal, plus the residual."

### Q2: "How does DCN's cross network work?"

**Answer**: "Each cross layer applies the formula:
```
x_{l+1} = x_0 · x_l^T · w_l + b_l + x_l
```

(Or in DCN-V2: `x_0 ⊙ (W x_l) + x_l`.)

The key term: `x_0 · x_l^T`. This is an outer product of the input with the current layer's representation. It captures interactions between the original features and whatever the cross network has computed so far.

After L cross layers, the network represents interactions of degree (L+1). One layer = pairwise. Two layers = triple. Three layers = quadruple. Etc.

The residual `+ x_l` means each layer adds new interactions on top of the previous. So output is sum of interactions of all degrees from 1 to L+1.

This is the explicit-interaction analogue of FM's pairwise term, generalized to arbitrary degree. The cost: O(L × input_dim²) parameters in DCN-V2."

### Q3: "DeepFM vs DCN-V2 — which would you pick?"

**Answer**: "Depends on the use case:

**Pick DeepFM** when:
- Features are mostly categorical (one-hot encoded ad/CTR features).
- You need pairwise interactions explicitly.
- You want simpler architecture, fewer hyperparameters.
- Production team has FM history.

**Pick DCN-V2** when:
- You want high-order interactions discovered automatically.
- You have a mix of dense and sparse features.
- You're following Google's tech stack pattern.
- You want more flexibility.

In practice: both work well. The 0.5-1% AUC difference depends on the specific dataset.

For first deployment: DeepFM is simpler and faster to train. For maximum quality: DCN-V2.

Modern variants like xDeepFM, AutoInt, MaskNet can outperform both, but at higher complexity."

### Q4: "How do these compare to a plain MLP on the same features?"

**Answer**: "For most CTR-style datasets, DeepFM and DCN-V2 outperform plain MLPs by 1-3% AUC. The gap exists because:

1. **Explicit interaction modeling**: MLPs *could* learn pairwise interactions through layers, but in practice don't reliably. FM and cross network give them an explicit pathway.

2. **Better optimization**: with explicit interaction structure, gradients flow more directly. The model converges faster and to better solutions.

3. **Sample efficiency**: MLPs need more data to discover the same patterns.

For tabular ranking with engineered features (CTR, recency, etc.), the gap shrinks — those features already encode most of the useful interactions. Where DeepFM/DCN shine: large vocabularies of categorical features (item IDs, query strings) where embeddings + interactions matter."

### Q5: "How do these models handle dense (continuous) features?"

**Answer**: "Several options:

1. **Concatenate raw**: pass continuous features alongside embedded categoricals into the DNN. Simple; works.

2. **Bucketize then embed**: discretize continuous features into bins, treat each bin as a categorical. Lets FM/cross treat them like categoricals.

3. **Embed continuous features with a small NN**: project each continuous feature through a small MLP to create an embedding. More learnable than raw concat.

4. **Pre-normalize**: standardize continuous features before any processing.

For DeepFM with strong sparse features: option 1 is fine — DNN handles continuous via its MLP.

For DCN-V2: option 1 too — the cross network treats them as part of the unified vector.

For very imbalanced features (some sparse, some dense): option 2 or 3 helps put them on equal footing."

---

## Common pitfalls

### Tuning embedding dim too aggressively

Going from `embedding_dim=8` to `embedding_dim=64` rarely helps after a point but always slows training. Start with 8-16, only increase if validation improves.

### Forgetting that FM/DCN parts share embeddings

```python
# WRONG
fm_emb = nn.Embedding(N, dim)
dnn_emb = nn.Embedding(N, dim)    # separate embeddings!
```

Should share. End-to-end training is what makes the combination work.

### Skipping early stopping

Neural ranking models overfit fast. Always early stop on validation NDCG/AUC.

### Bad initialization for cross layers

Cross network parameters can explode if initialized poorly. Use small Gaussian init or follow the original paper.

### Comparing on tiny data

With <100k training examples, plain MLP or even XGBoost beats DeepFM/DCN. These models pay off at million+ scale.

---

## Interview-ready checklist

- [ ] You can describe DeepFM = FM + DNN with shared embeddings.
- [ ] You can describe DCN-V2's cross network formula.
- [ ] You know they were designed for CTR prediction with high-cardinality features.
- [ ] You can articulate why explicit interactions help over plain MLP.
- [ ] You know they're mostly used at scale (1M+ rows).
- [ ] You can compare them to GBT (when each wins).

---

**Next up:** [`10-two-tower.md`](10-two-tower.md) — bi-encoders for retrieval at scale.
