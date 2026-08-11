# 10 — Two-Tower (Bi-Encoder) Models

**The 60-second mental picture:** Two-tower models have two separate neural encoders — one for queries (or users), one for items. Each encodes its input into a fixed-dim vector. Score is the dot product of the two vectors. The killer feature: **item embeddings can be pre-computed offline**, so retrieval is fast — just encode the query, then ANN over precomputed item vectors. This is how billion-item retrieval works in sub-100ms.

---

## Why two-tower matters for search ranking

For ranking 1000 candidates, you can afford expensive models — GBT, transformers, anything within latency budget.

For *retrieval* — selecting those 1000 candidates from a billion-item catalog — you can't run any expensive model per item. The math:
- 1B items × 50 ms per scoring → 50M seconds. Untenable.

Two-tower solves this by *separating* the work:
- **Offline**: encode every item once. Store the item embeddings. (Done in batch.)
- **At query time**: encode just the query. Find nearest items in embedding space via ANN.

Latency is dominated by ANN search, which is sub-millisecond for 1B items with HNSW or similar. **This is what makes large-scale search possible.**

Used by:
- Google for YouTube recommendations.
- Meta for news feed retrieval.
- Spotify for music recommendations.
- MegaMart for marketplace retrieval (high probability).

---

## The architecture

```
Query side (online)              Item side (offline batch)
─────────────────                ──────────────────────────
   [query, user features]            [item features]
            ↓                              ↓
   [Query/User Tower (MLP)]      [Item Tower (MLP)]
            ↓                              ↓
       u ∈ ℝᵈ                          i ∈ ℝᵈ
            ↓                              ↓
            └──────── score = u · i ──────┘
                            ↓
              [argmax / top-k via ANN]
```

Two key properties:
1. **Each tower outputs a fixed-dim vector**: typically 64-256 dims.
2. **Score is dot product** (or cosine similarity): no other interaction.

The "no other interaction" constraint is what enables pre-computation and ANN. If scores depended on jointly-processed query and item, every (query, item) would need fresh computation.

---

## The math

For a training pair (user `u_features`, item `i_features`, label `y`):

```
u = encode_user(u_features)        # user tower → vector u ∈ ℝᵈ
i = encode_item(i_features)         # item tower → vector i ∈ ℝᵈ
score = u · i                        # dot product
P(y=1) = sigmoid(score)
```

Loss: cross-entropy, contrastive, or sampled softmax.

**Sampled softmax** (the typical choice for retrieval):

For a batch of B (user, positive_item) pairs:

```
scores = U @ I.T          # (B, B) — each row's user vs every item in batch
labels = arange(B)         # diagonal = positives
loss = cross_entropy(scores, labels)
```

The "in-batch negatives" trick: every other item in the batch is treated as a negative for the current user. Cheap, effective.

---

## Implementation in PyTorch

```python
import torch
import torch.nn as nn
import torch.nn.functional as F

class TwoTowerModel(nn.Module):
    def __init__(
        self,
        n_queries: int,
        n_items: int,
        n_user_features: int,
        n_item_features: int,
        embedding_dim: int = 128,
    ):
        super().__init__()
        # User/query tower
        self.query_emb = nn.Embedding(n_queries, embedding_dim)
        self.user_proj = nn.Sequential(
            nn.Linear(n_user_features, embedding_dim),
            nn.ReLU(),
            nn.Linear(embedding_dim, embedding_dim),
        )
        self.user_combiner = nn.Linear(embedding_dim * 2, embedding_dim)
        
        # Item tower
        self.item_emb = nn.Embedding(n_items, embedding_dim)
        self.item_proj = nn.Sequential(
            nn.Linear(n_item_features, embedding_dim),
            nn.ReLU(),
            nn.Linear(embedding_dim, embedding_dim),
        )
        self.item_combiner = nn.Linear(embedding_dim * 2, embedding_dim)
    
    def encode_user(self, query_id, user_features):
        q = self.query_emb(query_id)
        u = self.user_proj(user_features)
        combined = self.user_combiner(torch.cat([q, u], dim=-1))
        return F.normalize(combined, dim=-1)    # L2 normalize for cosine
    
    def encode_item(self, item_id, item_features):
        i = self.item_emb(item_id)
        f = self.item_proj(item_features)
        combined = self.item_combiner(torch.cat([i, f], dim=-1))
        return F.normalize(combined, dim=-1)
    
    def forward(self, query_id, user_features, item_id, item_features):
        u = self.encode_user(query_id, user_features)
        i = self.encode_item(item_id, item_features)
        return (u * i).sum(dim=-1)    # dot product (cosine since normalized)


def in_batch_softmax_loss(user_emb: torch.Tensor, item_emb: torch.Tensor, temperature: float = 0.1):
    """
    user_emb, item_emb: (B, D) — paired positive items.
    Treats other items in the batch as negatives.
    """
    # Score matrix: (B, B) where scores[i, j] = dot(user_i, item_j)
    scores = user_emb @ item_emb.t() / temperature
    
    # Positives are on the diagonal
    labels = torch.arange(scores.size(0), device=scores.device)
    return F.cross_entropy(scores, labels)


# Training loop
model = TwoTowerModel(...)
optimizer = torch.optim.AdamW(model.parameters(), lr=1e-3)

for epoch in range(20):
    for batch in train_loader:
        user_emb = model.encode_user(batch.query_id, batch.user_features)
        item_emb = model.encode_item(batch.item_id, batch.item_features)
        
        loss = in_batch_softmax_loss(user_emb, item_emb)
        
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()
```

---

## L2 normalization — cosine vs raw dot product

Two scoring options:

**Cosine similarity** (with L2 normalization):
```python
u = F.normalize(u, dim=-1)
i = F.normalize(i, dim=-1)
score = (u * i).sum()    # ∈ [-1, 1]
```

**Raw dot product** (no normalization):
```python
score = (u * i).sum()    # ∈ (-∞, ∞)
```

Cosine is typically preferred:
- Bounded range — easier to interpret.
- Doesn't conflate magnitude with similarity.
- Better calibrated for ANN.

But the trade-off: cosine treats all items as equal magnitude. If you want popularity to bake into the score, raw dot product (with norm correlated to popularity) might help.

For retrieval: cosine is the standard.

---

## In-batch negatives — the magic trick

```python
# For batch of B (user, item) positive pairs
scores = U @ I.T          # (B, B)
```

`scores[i, j]` is `user_i`'s score for `item_j`. Diagonal (`i==j`) is the positive; off-diagonal is "user_i, but with someone else's positive item."

The other items act as **free negatives**. No need to sample explicitly.

Larger batch = more negatives per positive = harder learning task = better embeddings.

Modern deployments use batch sizes of 4096-65536 to get many in-batch negatives.

### LogQ correction

In-batch negatives are not uniform — popular items show up more. This biases training toward popular items.

**LogQ correction**: subtract `log(P(item_j))` from `scores[i, j]` to debias:
```python
log_q = torch.log(item_freqs[item_ids])    # estimate from training data
scores = scores - log_q.unsqueeze(0)       # broadcast
```

Standard at scale (Google, Meta).

---

## Hard negative mining

In-batch negatives are usually "easy" — random items that don't look like positives.

For better training, mix in **hard negatives**: items that *look* similar to the positive but aren't relevant.

```python
# After some training, compute embeddings for all items
all_item_embs = encode_all_items()

# For each user with a positive, find items with high score that aren't positives
def hard_negatives(user_emb, positive_id, k=10):
    scores = user_emb @ all_item_embs.T
    scores[positive_id] = -float("inf")    # exclude positive
    top_k = scores.topk(k).indices
    return top_k

# Mix hard negatives with in-batch
```

Hard negatives improve recall significantly. Common technique: pre-train with in-batch negatives; fine-tune with hard negatives.

---

## ANN — Approximate Nearest Neighbors

After training, you have item embeddings (vectors in ℝᵈ). For retrieval, you need: given a query vector, find the K nearest items.

**Exact search** is O(N) per query — too slow for billions of items.

**Approximate search** is O(log N) or better. Standard libraries:

### Faiss (Facebook)

```python
import faiss
import numpy as np

# Build HNSW index
dim = 128
index = faiss.IndexHNSWFlat(dim, 32)    # M=32 connections per node
index.add(item_embeddings.astype("float32"))

# Search
query_vec = query_embedding.astype("float32").reshape(1, -1)
distances, item_ids = index.search(query_vec, k=1000)
```

**Faiss index types**:
- `IndexFlatIP`: exact (slow).
- `IndexHNSWFlat`: graph-based, fast, accurate.
- `IndexIVFFlat`: cluster-based (inverted file).
- `IndexIVFPQ`: clusters + product quantization (compact memory).

For 100M items: HNSW. For 10B items: IVFPQ for memory, HNSW for speed.

### ScaNN (Google)

```python
import scann

searcher = scann.scann_ops_pybind.builder(item_embeddings, num_neighbors=1000, distance_measure="dot_product")
searcher = searcher.tree(num_leaves=2000, num_leaves_to_search=100, training_sample_size=250000)
searcher = searcher.score_ah(2, anisotropic_quantization_threshold=0.2)
searcher = searcher.reorder(100)
searcher = searcher.build()

distances, neighbors = searcher.search(query_vec, final_num_neighbors=1000)
```

ScaNN is Google's; very competitive with Faiss-HNSW.

### HNSW intuition

Hierarchical Navigable Small World graphs. Build a multi-layer graph where:
- High layers: few nodes, long-range edges (coarse navigation).
- Low layers: all nodes, short-range edges (fine-grained).

Search:
- Start at top layer; greedy walk to nearest node.
- Move to next layer; refine.
- At bottom, full graph navigation.

Recall: 95%+ at top-1000 with sub-millisecond latency. Standard for production retrieval.

---

## Training data construction

For two-tower:

```python
# Positives: (user_id, item_id) where user_id clicked/purchased item_id
# Negatives: random (user_id, item_id) where there was an impression but no click

# Or more nuanced:
# Positives: clicks
# Hard negatives: impressions without click on same query
# Easy negatives: random items not shown
```

For in-batch softmax: just need positive pairs. The loss takes care of negatives.

For pairwise / hinge: need explicit negatives.

---

## Hyperparameters that matter

### Architecture
- **Embedding dim**: 64-256. Higher = better recall at higher cost.
- **Hidden layer sizes** in towers: same as MLP (file 08).
- **Tower depth**: 2-4 layers each.

### Training
- **Batch size**: 1024-65536 (huge for in-batch negatives).
- **Temperature**: 0.05-0.3 in softmax.
- **LogQ correction**: usually on.

### ANN
- **HNSW M**: 16-32. Higher = better recall, more memory.
- **HNSW efConstruction**: 100-500. Higher = slower build, better quality.
- **HNSW efSearch**: 50-200. Higher = better recall at search time.

---

## Strengths and weaknesses

**Strengths**:
- **Scalable**: pre-computed item embeddings + ANN handles billions of items.
- **Fast inference**: dot product + ANN.
- **Composable**: same item embedding usable for similar-items, related-items, etc.
- **Online updates**: re-encode users on the fly.
- **Multi-task**: shared item tower, multiple task heads.

**Weaknesses**:
- **Lossy**: dot product can't model fine-grained query-item interactions (e.g., "exact word match in title").
- **Not for ranking**: too coarse; need to re-rank top candidates with richer model.
- **Cold start**: new items have no learned embeddings (fall back to content-based).
- **Training requires lots of data**: million+ pairs needed for good embeddings.

---

## Where it fits in search ranking

Almost always **the retrieval stage**. The full stack:

```
Query → Two-tower retrieval (top 1000) → Ranker (top 100) → Re-ranker (top 10)
```

The two-tower's job: high recall (don't miss good items). The ranker's job: high precision (best order on the top).

For MegaMart: nearly certain that two-tower or similar bi-encoder powers retrieval. Possibly hybrid with lexical (BM25) for guaranteed exact matches.

---

## Interview probes

### Q1: "Why do search systems use two-tower models for retrieval?"

**Answer**: "Scale. For retrieval, you need to score billions of items per query in <100ms. No model can run 1B inferences per query at any reasonable cost.

Two-tower solves this by separating the work:
- **Offline**: encode every item once into a vector. Store them.
- **Online**: encode just the query. Find K nearest items in embedding space via ANN (HNSW, ScaNN).

Latency is dominated by ANN search, which is sub-millisecond at 1B-item scale. No per-item inference at query time.

The trade-off: two-tower can't model fine-grained query-item interactions — the only computation between them is a dot product. So you use it for retrieval (broad, recall-oriented), then re-rank the top 1000 with a richer model that can do joint computation."

### Q2: "How do you train a two-tower model?"

**Answer**: "Two main approaches:

**In-batch softmax** (most common):
- Batch of B (user, positive_item) pairs.
- Compute user and item embeddings.
- Score matrix: (B, B) — each row's user vs every item.
- Cross-entropy loss: positives are on the diagonal; off-diagonal items are 'in-batch negatives.'
- Larger batch = more negatives per positive = stronger learning signal.

**Pairwise / hinge**:
- Explicit (user, positive, negative) triples.
- Hinge loss: `max(0, margin - score(user, positive) + score(user, negative))`.
- Need explicit negative sampling.

In-batch is more efficient and is the default at Google, Meta, Pinterest. Plus optional **hard negative mining** — fine-tune by including negatives that look similar to positives but aren't relevant.

Plus optional **logQ correction** — debias for popular items showing up more often as negatives."

### Q3: "What's the role of L2 normalization?"

**Answer**: "L2-normalize both user and item vectors before the dot product. This converts dot product to cosine similarity:
```
cos(u, i) = (u · i) / (|u| |i|)
```

If u and i are L2-normalized, |u| = |i| = 1, so cos(u, i) = u · i.

Why it matters:
1. **Bounded range** [-1, 1] is easier to interpret than unbounded dot product.
2. **Magnitude doesn't conflate with similarity**: without normalization, an item's embedding norm becomes its 'global popularity.' Sometimes you want this; usually you don't.
3. **Better ANN behavior**: many ANN algorithms work better on unit-norm vectors.

For retrieval at scale, cosine is the standard. Some teams use raw dot product when they want popularity baked in — but typically as a separate signal, not via embedding magnitude."

### Q4: "Why use in-batch negatives instead of explicit negatives?"

**Answer**: "Three reasons:

1. **Efficiency**: explicit negatives need separate forward passes. In-batch reuses computations from the batch's positives.

2. **Implicit hardness**: with large batches, in-batch negatives include items the user might plausibly have interacted with but didn't. Often harder than random negatives.

3. **Better gradient signal**: with B in-batch negatives per positive, each user gets B negative examples 'for free.' Compared to 1-5 explicit negatives, that's much richer training signal.

The trade-off: bias toward popular items (they show up as negatives more often). LogQ correction fixes this.

For very large item catalogs (>1B), some teams supplement with **hard negative mining** — explicitly sample items that look similar to the positive but weren't clicked. This combines in-batch's efficiency with explicit hard negatives."

### Q5: "How does ANN work, and what's the trade-off?"

**Answer**: "ANN = Approximate Nearest Neighbors. It trades exact recall for speed.

**Exact** k-NN: compute distance to every item; sort; return top-k. O(N) per query. For N=1B, untenable.

**Approximate** approaches:
- **HNSW** (Hierarchical Navigable Small World): builds a multi-layer graph. Searches navigate from coarse to fine.
- **IVF** (Inverted File): cluster items into N partitions; search only the K nearest partitions.
- **Product Quantization**: compress vectors via codebook quantization, enabling fast distance computation in compressed space.

Standard recall vs speed trade-off:
- HNSW: 95-99% recall, sub-millisecond latency on 100M items.
- IVF + PQ: 90-95% recall, smaller memory.

In production: HNSW for speed; IVF+PQ for very large catalogs where memory matters.

The 95% recall means: 5% of the time, you miss a true top-K item. For retrieval, this is fine — the ranker downstream can recover from imperfect candidates."

### Q6: "Two-tower vs cross-encoder — when use which?"

**Answer**: "Different roles:

**Two-tower (bi-encoder)**:
- Separate encoders for user and item.
- Score = dot product.
- **Pre-computable item embeddings** → fast retrieval.
- Lossy (no joint computation).
- For: retrieval / candidate generation at scale.

**Cross-encoder**:
- Concatenate user + item; one transformer encodes both.
- Score = output of the joint encoding.
- **Cannot pre-compute** → expensive at inference.
- High precision (joint attention).
- For: re-ranking top-K candidates.

The standard pipeline:
1. Two-tower retrieves top 1000 (cheap, broad).
2. Cross-encoder re-ranks top 100 (expensive, precise).
3. Maybe LLM re-ranks top 10 (very expensive, very precise).

For an interview discussing 'how do you handle billions of items at sub-100ms?', two-tower + ANN is the right answer."

---

## Common pitfalls

### Forgetting to L2 normalize

Cosine vs dot product gives very different behavior. Pick one and be consistent throughout training and serving.

### Small batch sizes

In-batch softmax with batch=32 gives only 31 negatives per positive — not great. Use batch=1024+ for retrieval training.

### No hard negatives

Models trained only on in-batch negatives often miss subtle cases. Mix in hard negatives after pre-training.

### Skipping LogQ correction

Popular items show up disproportionately as negatives, biasing training. LogQ correction is small to implement and important.

### Mismatched encoding at training and serving

If you normalize during training but skip at serving (or vice versa), retrieval fails. Audit the pipeline end-to-end.

### Using ANN with poor index parameters

```python
# Default Faiss
index = faiss.IndexHNSWFlat(dim, 16)    # M=16
```

Default HNSW M=16 gives mediocre recall. For production, M=32 or 48 is better.

### Treating two-tower scores as the final ranker

Dot product score isn't a relevance score in any deep sense. Re-rank with a proper model.

---

## Interview-ready checklist

- [ ] You can describe two-tower's separation (offline item encoding, online query encoding).
- [ ] You can write the in-batch softmax loss.
- [ ] You know L2 normalization → cosine similarity.
- [ ] You know LogQ correction debiases popular items.
- [ ] You know HNSW for sub-millisecond retrieval at 1B-item scale.
- [ ] You can articulate two-tower's role (retrieval, not ranking).
- [ ] You know hard negative mining improves quality.
- [ ] You can compare to cross-encoder.

---

**Next up:** [`11-bert-and-cross-encoders.md`](11-bert-and-cross-encoders.md) — transformers for ranking and re-ranking.
