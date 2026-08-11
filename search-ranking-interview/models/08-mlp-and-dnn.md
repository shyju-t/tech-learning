# 08 — MLP and Deep Neural Networks

**The 60-second mental picture:** A multi-layer perceptron (MLP) is a stack of dense layers — each layer is `output = activation(W·input + b)`. Trained by backpropagation. For ranking, MLPs go beyond linear models by learning non-linear feature combinations automatically. They shine when you have high-cardinality features that benefit from embeddings (item IDs, query strings) — exactly where tree-based methods struggle.

---

## Why this matters

Most modern neural ranking architectures (DCN, DeepFM, two-tower, transformers) are **MLPs with extra structure**. Understanding the basic MLP is the foundation for all of them.

For interview discussion: you'll be asked about choices like "DNN vs XGBoost." You need to articulate when each wins.

---

## The mental picture

```
Input features: x ∈ ℝᵈ
        ↓
[Dense layer 1] = ReLU(W₁ x + b₁)  ← shape: (d → h₁)
        ↓
[Dense layer 2] = ReLU(W₂ h₁ + b₂)  ← (h₁ → h₂)
        ↓
   ...
        ↓
[Output layer] = sigmoid(W_out h_n + b_out)  ← (h_n → 1)
        ↓
       p ∈ [0, 1]
```

Each layer transforms the data into a new representation; the final layer produces the prediction. The "depth" comes from stacking many layers.

For a binary ranker (predict P(click)):
- Input: (query, item) features.
- Hidden layers: 64-512 units typically.
- Output: 1 unit with sigmoid → probability.

---

## The math

**Forward pass** for layer l:
```
z_l = W_l · h_{l-1} + b_l    # linear combination
h_l = activation(z_l)         # non-linearity (ReLU, GELU, etc.)
```

`h_0 = x` (input). After L layers, `h_L` is the prediction.

**Loss** (binary cross-entropy):
```
L = -y log(p) - (1-y) log(1-p)
```

**Backpropagation**: compute gradients via chain rule, layer by layer, from output to input. Update weights with SGD or Adam.

**Activations**:
- **ReLU**: `max(0, z)`. Default. Cheap, well-behaved.
- **GELU**: smooth ReLU variant. Used in transformers.
- **Sigmoid**: `1/(1+e^-z)`. Output layer for binary classification.
- **Softmax**: for multi-class output.

**Why non-linear activation matters**: without it, stacking N linear layers is equivalent to one linear layer (`W₂(W₁x) = (W₂W₁)x`). Non-linearity is what gives depth its expressive power.

---

## From-scratch (numpy)

A minimal MLP for binary classification:

```python
import numpy as np

class MLP:
    def __init__(self, layer_sizes: list[int], lr: float = 0.01):
        """
        layer_sizes: e.g. [10, 64, 32, 1] for input=10, two hidden, output=1
        """
        self.layers = []
        for in_size, out_size in zip(layer_sizes[:-1], layer_sizes[1:]):
            # He init for ReLU
            W = np.random.randn(in_size, out_size) * np.sqrt(2 / in_size)
            b = np.zeros(out_size)
            self.layers.append((W, b))
        self.lr = lr
    
    def forward(self, X):
        """Forward pass; returns activations and pre-activations for backprop."""
        activations = [X]
        pre_activations = []
        h = X
        for i, (W, b) in enumerate(self.layers):
            z = h @ W + b
            pre_activations.append(z)
            
            if i < len(self.layers) - 1:
                h = np.maximum(0, z)    # ReLU
            else:
                h = 1 / (1 + np.exp(-np.clip(z, -50, 50)))    # sigmoid (clipped)
            activations.append(h)
        return activations, pre_activations
    
    def backward(self, X, y, activations, pre_activations):
        """Backprop. Returns gradients for each layer."""
        n = X.shape[0]
        grads = []
        
        # Output layer: derivative of cross-entropy w.r.t. sigmoid input
        # Magic: ∂L/∂z_last = (p - y)
        p = activations[-1]
        delta = (p - y.reshape(-1, 1)) / n    # (n, 1)
        
        # Backward through each layer
        for i in reversed(range(len(self.layers))):
            W, b = self.layers[i]
            h_prev = activations[i]
            
            # Gradients
            grad_W = h_prev.T @ delta              # (in_size, out_size)
            grad_b = delta.sum(axis=0)              # (out_size,)
            grads.insert(0, (grad_W, grad_b))
            
            # Propagate delta back
            if i > 0:
                z_prev = pre_activations[i-1]
                # delta_prev = (delta @ W.T) * relu_grad(z_prev)
                relu_grad = (z_prev > 0).astype(float)
                delta = (delta @ W.T) * relu_grad
        
        return grads
    
    def update(self, grads):
        for i, (grad_W, grad_b) in enumerate(grads):
            W, b = self.layers[i]
            W -= self.lr * grad_W
            b -= self.lr * grad_b
            self.layers[i] = (W, b)
    
    def fit(self, X, y, epochs=100, batch_size=32):
        for epoch in range(epochs):
            # Shuffle
            indices = np.random.permutation(len(X))
            for start in range(0, len(X), batch_size):
                batch_idx = indices[start:start+batch_size]
                X_batch, y_batch = X[batch_idx], y[batch_idx]
                
                activations, pre_activations = self.forward(X_batch)
                grads = self.backward(X_batch, y_batch, activations, pre_activations)
                self.update(grads)
            
            # Loss check
            if epoch % 10 == 0:
                p, _ = self.forward(X)
                p = p[-1]
                loss = -np.mean(y * np.log(p + 1e-15) + (1-y) * np.log(1-p + 1e-15))
                print(f"Epoch {epoch}: loss = {loss:.4f}")
    
    def predict(self, X):
        activations, _ = self.forward(X)
        return activations[-1].flatten()
```

This is a teaching MLP. Production uses PyTorch / TensorFlow with auto-differentiation, GPU acceleration, advanced optimizers (Adam, AdamW), regularization (dropout, weight decay), batch norm, etc.

---

## Production usage (PyTorch)

```python
import torch
import torch.nn as nn

class RankingMLP(nn.Module):
    def __init__(self, n_features: int, hidden_sizes: list[int] = [256, 128, 64], dropout: float = 0.2):
        super().__init__()
        layers = []
        prev = n_features
        for h in hidden_sizes:
            layers += [
                nn.Linear(prev, h),
                nn.ReLU(),
                nn.BatchNorm1d(h),
                nn.Dropout(dropout),
            ]
            prev = h
        layers.append(nn.Linear(prev, 1))
        self.net = nn.Sequential(*layers)
    
    def forward(self, x):
        return self.net(x).squeeze(-1)


# Training loop
model = RankingMLP(n_features=64)
optimizer = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-4)
criterion = nn.BCEWithLogitsLoss()

for epoch in range(50):
    for X_batch, y_batch in train_loader:
        optimizer.zero_grad()
        logits = model(X_batch)
        loss = criterion(logits, y_batch)
        loss.backward()
        optimizer.step()
```

`BCEWithLogitsLoss` combines sigmoid + cross-entropy more numerically stably than separate operations.

---

## Embedding layers — the big neural advantage

For high-cardinality categorical features, neural nets shine:

```python
class RankingMLPWithEmbeddings(nn.Module):
    def __init__(self, n_items: int, n_users: int, n_dense_features: int):
        super().__init__()
        self.item_emb = nn.Embedding(n_items, 64)
        self.user_emb = nn.Embedding(n_users, 32)
        
        input_size = 64 + 32 + n_dense_features
        self.net = nn.Sequential(
            nn.Linear(input_size, 256),
            nn.ReLU(),
            nn.Linear(256, 128),
            nn.ReLU(),
            nn.Linear(128, 1),
        )
    
    def forward(self, item_id, user_id, dense_features):
        item_vec = self.item_emb(item_id)
        user_vec = self.user_emb(user_id)
        x = torch.cat([item_vec, user_vec, dense_features], dim=-1)
        return self.net(x).squeeze(-1)
```

Each item gets a learned 64-dim vector. Each user gets 32-dim. The model learns these embeddings end-to-end alongside the prediction.

This is where neural ranking beats GBT: GBT needs you to engineer features for high-cardinality categoricals (target encoding, hashing). Neural nets learn embeddings automatically.

---

## Hyperparameters that matter

For ranking MLPs:

### Architecture
- **Hidden layer sizes**: 64-512 per layer; 2-4 layers typical.
- **Activation**: ReLU is fine; GELU slightly better in some cases.
- **Output**: sigmoid for binary; 1 unit linear for ranking score.

### Training
- **Optimizer**: AdamW with `lr=1e-3, weight_decay=1e-4`. Adam-with-decoupled-weight-decay is the modern default.
- **Batch size**: 256-1024.
- **Epochs**: 10-50 with early stopping.
- **Learning rate schedule**: warmup + cosine decay is robust.

### Regularization
- **Dropout**: 0.1-0.3.
- **Weight decay**: 1e-5 to 1e-3.
- **Batch normalization**: usually helps; layer normalization in newer architectures.

### Embeddings
- **Embedding dim**: 16-128 per categorical feature, depending on cardinality.
- **Embedding initialization**: Xavier/Glorot or small Gaussian.

---

## Feature engineering for neural ranking

### High-cardinality categoricals — the win zone

```python
# GBT: needs target encoding or one-hot
df["item_target_enc"] = target_encode(df["item_id"], df["clicked"])

# Neural: just IDs
item_ids = df["item_id"].values  # → nn.Embedding handles
```

### Continuous features — careful normalization

```python
# Standardize numerics
from sklearn.preprocessing import StandardScaler
scaler = StandardScaler()
X_dense = scaler.fit_transform(df[continuous_cols])
```

Or for skewed features (price, age):
```python
df["log_price"] = np.log1p(df["price"])
```

Without normalization, gradients explode/vanish in early training.

### Engineered features still help

Don't skip CTR-style aggregates just because you have neural nets. They're cheap to compute and provide direct signal:

```python
df["item_ctr"] = df.groupby("item_id")["clicked"].transform("mean")
df["query_item_ctr"] = df.groupby(["query", "item_id"])["clicked"].transform("mean")
```

These remain useful inputs to the MLP alongside embeddings.

### Embedding pre-training

Sometimes you can pre-train item embeddings on a related task (e.g., word2vec-style co-occurrence) and use them as initialization. Speeds up training; helps cold-start.

---

## Strengths and weaknesses

**Strengths**:
- **Embeddings for high-cardinality**: where GBT struggles.
- **Non-linear**: learns complex patterns.
- **Shared representations**: same embeddings can be used for multiple tasks.
- **End-to-end**: features and prediction co-trained.
- **Online learning friendly**: incremental SGD works.
- **Composable**: easy to add new components (attention, sequences, multi-tower).

**Weaknesses**:
- **Needs more data**: shines with millions of training examples.
- **More tuning**: architecture, optimizer, lr schedule, dropout, etc.
- **Slower inference**: matrix multiplications, even small.
- **Less interpretable**: SHAP is harder for deep nets.
- **Operational complexity**: GPU, distributed training, model serving.

---

## When DNN beats GBT (and when it doesn't)

**DNN typically wins when**:
- High-cardinality categoricals (millions of items).
- Lots of training data (10M+ rows).
- Continuous learning/online updates needed.
- Multi-task learning (predict click + dwell + conversion jointly).
- Embedding-based retrieval is required.

**GBT typically wins when**:
- Mostly tabular numeric features.
- Smaller dataset (< 1M rows).
- Interpretability is critical.
- Hard latency constraints (microseconds matter).
- Operational simplicity matters.

For typical ranking with engineered features: GBT wins by default. Neural becomes attractive when you have *embedding-worthy* features.

---

## Where it fits in search ranking

MLPs (and neural extensions) are used in:

- **First-stage ranker (modern)**: production pipelines at major tech companies have moved to neural ranking, especially when item IDs or query embeddings carry signal.
- **Re-rankers**: small MLPs on top of retrieved candidates for fine-grained scoring.
- **Multi-task heads**: shared trunk → task-specific heads for click/conversion/dwell.
- **Two-tower components**: each tower is an MLP (file 10).

Most production ranking systems in 2026 use both: GBT for some objectives, neural for others. The choice is per-team, per-problem.

---

## Interview probes

### Q1: "How does an MLP differ from logistic regression?"

**Answer**: "Logistic regression is `sigmoid(w·x + b)` — one linear combination. An MLP stacks multiple linear-then-nonlinear transforms: `sigmoid(W_n · ReLU(W_{n-1} · ... · ReLU(W_1·x + b_1) ... + b_{n-1}) + b_n)`.

The non-linearity (ReLU, etc.) is critical. Without it, stacking N linear layers collapses to one linear layer — equivalent to LR. With non-linearity, each layer learns a non-linear feature combination of the previous layer's output.

This means an MLP can capture interactions and non-linear patterns that LR can't represent. Trade-off: more parameters, longer training, more tuning, less interpretability.

For ranking with engineered tabular features, MLPs only marginally beat LR. They become compelling when you add embeddings for high-cardinality features."

### Q2: "Why use embeddings instead of one-hot encoding?"

**Answer**: "Three reasons:

1. **Parameter efficiency**: one-hot for N=1M items needs N learned weights per downstream layer connection. Embedding gives each item a k=64 learned vector — total parameters drop from N×downstream_size to N×k.

2. **Generalization**: similar items end up with similar embeddings (if trained well). The model can transfer learned patterns. One-hot has no such structure — every item is independent.

3. **Continuous representation**: embeddings let downstream layers treat 'similarity' continuously. With one-hot, two items have either zero or full overlap; with embeddings, the dot product is graded.

For ranking with millions of unique items and queries, embeddings are essential. Without them, neural ranking would have billions of parameters in just the input layer."

### Q3: "How do you choose the embedding dimension?"

**Answer**: "Rule of thumb: `dim = min(50, ceil(N^0.25))` per Geoff Hinton (and corroborated by FAIR's experiments). For 1M items: ~30 dims. For 1B items: ~180 dims.

In practice:
- **Small categoricals (<1k unique)**: dim 8-16.
- **Medium (1k-1M)**: 16-64.
- **Large (1M-100M)**: 64-256.

Tune via validation. Bigger embeddings help but plateau; cost grows linearly.

For multi-task: shared embeddings across tasks. Larger dim helps because more downstream tasks need to extract signal from the same vector."

### Q4: "What's batch normalization and why does it help?"

**Answer**: "BatchNorm normalizes the inputs to each layer to have zero mean and unit variance, then scales/shifts via learned parameters γ and β.

Why it helps:
1. **Reduces internal covariate shift**: the distribution of inputs to each layer stays stable as upstream weights change. Training is more predictable.
2. **Allows higher learning rates**: with normalized inputs, gradients are well-scaled.
3. **Acts as regularization**: per-batch noise from mean/var estimates prevents overfitting.
4. **Faster convergence**: empirically, networks with BN train faster.

Trade-off: at inference, you need to use running mean/variance (computed during training). Slightly more complex deployment.

For ranking models, BN typically gives 1-2% AUC improvement. LayerNorm (used in transformers) is the alternative that doesn't depend on batch — useful for online inference."

### Q5: "Why use AdamW instead of plain SGD?"

**Answer**: "AdamW = Adam with decoupled weight decay.

Adam adapts learning rates per parameter using first and second moment estimates:
```
m_t = β₁ m_{t-1} + (1-β₁) g_t        # gradient running mean
v_t = β₂ v_{t-1} + (1-β₂) g_t²        # squared gradient running mean
update: w_t = w_{t-1} - lr × m_t / sqrt(v_t)
```

Per-parameter learning rates mean rare features get small effective updates; common features get larger ones. This is what makes Adam work well on sparse data.

Original Adam couples L2 regularization into the gradient — with `lr × m_t / sqrt(v_t)` updates, this scaling is wrong for the regularizer. AdamW separates them: `w_t = w_{t-1} - lr × (m_t / sqrt(v_t) + λ × w_{t-1})`. Decoupled.

For ranking, AdamW with `lr=1e-3, weight_decay=1e-4` is a robust default. Pure SGD requires careful learning rate scheduling and momentum tuning."

### Q6: "How do you prevent overfitting in neural ranking?"

**Answer**: "Several layers of defense:

1. **Dropout**: randomly zero a fraction of neurons during training. Forces the network to use redundant representations. 0.1-0.3 typical.

2. **Weight decay** (L2 regularization): penalize large weights via the optimizer.

3. **Early stopping**: monitor validation NDCG; stop when it plateaus.

4. **Batch normalization**: per-batch noise as implicit regularization.

5. **Data augmentation**: harder for ranking, but you can do things like negative sampling variations.

6. **Smaller model**: reduce hidden layer sizes if you keep overfitting.

7. **Group-aware splits**: ensure no query leakage between train and val.

The sequence: design simple model → train → check overfitting → add dropout if needed → reduce model size if still overfitting. Don't over-regularize a model that doesn't need it."

---

## Common pitfalls

### Forgetting to normalize features

```python
model = MLP(n_features=10)
model.fit(X_unscaled, y)    # gradients explode for large-scale features
```

Always StandardScaler or similar.

### No regularization on a small dataset

Small data + neural net = overfitting. Reach for tree models or add heavy regularization.

### Wrong initialization for ReLU

Default `nn.Linear` uses Kaiming init for ReLU networks — usually fine. Don't init with zeros (gradients are zero too).

### Using accuracy as the metric for ranking

Accuracy ignores ranking. Use NDCG, MRR, AUC.

### Treating MLP as black box

Look at gradients (`.backward()` graph), look at training curves (train vs val), look at first-layer weights. Neural debugging requires inspection.

### Skipping hyperparameter search

For trees you can mostly use defaults. For neural nets, learning rate, weight decay, dropout, architecture all matter. Optuna or similar is your friend.

---

## Interview-ready checklist

- [ ] You can write the MLP forward pass in numpy.
- [ ] You can describe the role of non-linear activation.
- [ ] You can explain embeddings vs one-hot encoding.
- [ ] You know AdamW with weight decay = sensible default.
- [ ] You use BatchNorm or LayerNorm for stability.
- [ ] You apply dropout for regularization.
- [ ] You can articulate when DNN beats GBT (high-cardinality, lots of data, embeddings).
- [ ] You know group-aware splits matter the same way.

---

**Next up:** [`09-dcn-and-deepfm.md`](09-dcn-and-deepfm.md) — modern neural rankers that combine the FM idea with DNNs.
