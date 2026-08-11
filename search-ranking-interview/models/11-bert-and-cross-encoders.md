# 11 — BERT and Cross-Encoders for Ranking

**The 60-second mental picture:** Cross-encoders take a (query, item) pair, concatenate them into one input, and feed both into a transformer (e.g., BERT). The transformer's attention lets every query token interact with every item token jointly, producing a single relevance score. **Best-in-class for precision** but expensive — must run a transformer per (query, candidate) pair, so unusable for retrieval. The production role: **final-stage re-ranker** over top-K candidates.

---

## Why this matters

For semantic ranking — synonyms, paraphrase, intent understanding — transformers dominate. The reason: their attention mechanism captures fine-grained interactions between query and item that lexical or embedding-based methods miss.

For an MegaMart-style search ranking interview, you should be able to:
- Articulate where transformers fit (re-ranking, not retrieval).
- Compare cross-encoder vs bi-encoder.
- Discuss ColBERT (the middle ground).
- Mention LLM-based rerankers.

---

## Cross-encoder architecture

```
Input: [CLS] query tokens [SEP] item tokens [SEP]
              ↓
        [BERT encoder]
              ↓
       Take [CLS] hidden state
              ↓
        [Linear → score]
```

The transformer's self-attention mechanism allows every query token to attend to every item token (and vice versa). The output at the [CLS] position aggregates the joint signal. A linear head projects it to a single relevance score.

Compare to bi-encoder (two-tower): there, query and item are encoded *independently*. The only interaction is the final dot product — much shallower.

---

## How attention captures fine-grained interactions

Consider query: "iPhone case waterproof"
Item title: "Apple iPhone protective sleeve resistant to water"

A bi-encoder might miss this — "case" ≠ "sleeve", "waterproof" ≠ "resistant to water" in surface form.

A cross-encoder's attention:
- "iPhone" attends to "Apple iPhone" (high attention).
- "case" attends to "sleeve" and "protective" (medium attention; learned synonyms).
- "waterproof" attends to "resistant to water" (high attention; learned via training).

The transformer learns these connections through training on labeled query-item relevance pairs.

---

## Training cross-encoders

### Data format

```
[CLS] query [SEP] item_text [SEP] → relevance_score
```

Inputs:
- Query (typically short).
- Item text: title, description, attributes concatenated.
- Label: relevance score (continuous or discrete).

### Loss functions

**Pointwise (regression)**:
```python
loss = F.mse_loss(model(query, item), relevance_score)
```

**Pairwise**:
```python
# (query, positive_item, negative_item)
score_pos = model(query, positive_item)
score_neg = model(query, negative_item)
loss = F.relu(margin - score_pos + score_neg).mean()    # hinge
```

**Listwise**: see LambdaMART concepts (file 05) — apply listwise losses to neural scores.

### Implementation in HuggingFace

```python
from transformers import AutoModel, AutoTokenizer
import torch
import torch.nn as nn


class CrossEncoder(nn.Module):
    def __init__(self, model_name="bert-base-uncased"):
        super().__init__()
        self.bert = AutoModel.from_pretrained(model_name)
        self.score_head = nn.Linear(self.bert.config.hidden_size, 1)
    
    def forward(self, input_ids, attention_mask, token_type_ids):
        outputs = self.bert(
            input_ids=input_ids,
            attention_mask=attention_mask,
            token_type_ids=token_type_ids,
        )
        cls_repr = outputs.last_hidden_state[:, 0, :]  # [CLS] token
        score = self.score_head(cls_repr).squeeze(-1)
        return score


tokenizer = AutoTokenizer.from_pretrained("bert-base-uncased")
model = CrossEncoder()

def encode_pair(query, item):
    return tokenizer(
        query, item,
        max_length=512,
        truncation=True,
        padding=True,
        return_tensors="pt",
    )

# Pairwise training
def train_step(query, pos_item, neg_item):
    pos_inputs = encode_pair(query, pos_item)
    neg_inputs = encode_pair(query, neg_item)
    
    pos_score = model(**pos_inputs)
    neg_score = model(**neg_inputs)
    
    loss = F.relu(1.0 - pos_score + neg_score).mean()
    return loss
```

### Pre-trained cross-encoder models

For ranking, several pre-trained options:

```python
from sentence_transformers import CrossEncoder

# Pre-trained on MS MARCO
model = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-12-v2")

scores = model.predict([
    ("query", "item 1 title and description"),
    ("query", "item 2 title and description"),
])
```

These are pre-trained on ranking benchmarks; fine-tune on your own labels for best results.

---

## Inference cost — the killer constraint

For each (query, candidate) pair: ~10-100ms on GPU, depending on model size.

For 1000 candidates per query: 10-100 seconds. **Unusable as a primary ranker.**

This is why cross-encoders are *re-rankers*. The pipeline:
1. Two-tower (or similar) retrieves top 1000 candidates: ~50ms total.
2. GBT/lambdamart ranks down to top 100: ~10ms total.
3. Cross-encoder re-ranks top 100: ~1-10 seconds → distill or use small model to make this practical.

For sub-second budgets, even cross-encoder over top-100 might be too slow with full BERT. Solutions:
- **Distillation**: train a small cross-encoder (DistilBERT, MiniLM) to mimic a large one.
- **Smaller K**: re-rank only top 20-50 instead of top 100.
- **Batch inference**: GPU can process many pairs in parallel.

---

## ColBERT — the middle ground

**The problem**: cross-encoder is precise but slow; bi-encoder is fast but lossy.

**ColBERT's solution**: late interaction.

Each token (query token, item token) gets its own contextualized embedding via BERT. Then score = sum over query tokens of max-similarity to any item token:

```
score(query, item) = Σ_qt max_it (query_token_qt · item_token_it)
```

```python
# Conceptually:
def colbert_score(query_tokens, item_tokens):
    # query_tokens: (Q, dim), item_tokens: (I, dim)
    similarities = query_tokens @ item_tokens.T    # (Q, I)
    max_per_query_token = similarities.max(dim=1).values    # (Q,)
    return max_per_query_token.sum()
```

The genius:
- Item token embeddings are **pre-computed** (like bi-encoder).
- Query token embeddings computed at query time (much smaller than full item).
- The score is computed via fast operations on pre-computed embeddings.

This lets ColBERT be:
- Faster than cross-encoder (no joint BERT pass).
- More precise than bi-encoder (token-level interactions).

ColBERTv2 (2022) added compression and is production-deployable. Used at Microsoft, Vespa.ai, others.

---

## LLM-based re-rankers

**The newest entrant**: use a large language model (GPT-4, Claude, Llama) as a relevance judge.

```python
prompt = f"""
Given the search query: "{query}"

Rate the following result's relevance to the query on a scale of 0-3:
0 = not relevant
1 = slightly relevant
2 = relevant
3 = highly relevant

Result: {item_text}

Output only the number.
"""
response = llm.complete(prompt)
score = parse_int(response)
```

Or batched:

```python
prompt = f"""
Query: "{query}"
Rank these items by relevance to the query (best first):
1. {items[0]}
2. {items[1]}
3. {items[2]}
...

Output: ranked list of indices.
"""
```

### Strengths
- **Zero-shot** (no training needed).
- Handles tail / novel queries well.
- Captures intent, sentiment, nuance.

### Weaknesses
- **Very expensive**: $0.001-0.01 per call.
- **Slow**: 100ms-1s per call.
- **Not calibrated** without prompting tricks.
- **Output variability** — needs prompt engineering.

### Production usage in 2026

- **Offline labeling**: use LLM to label training data; train a smaller ranker.
- **Distillation**: LLM as teacher; cross-encoder as student.
- **Top-K re-ranking**: only for the very top results, where the cost is justified.
- **Cold-start / tail queries**: where cheap rankers struggle.

For most production ranking, LLM rerankers are *experimental* in 2026. The cost is the bottleneck.

---

## Hyperparameters for cross-encoders

### Architecture
- **Model size**: BERT-base (110M params) → MiniLM (22M) for speed.
- **Max sequence length**: 512 tokens; longer for catalogs with rich item descriptions.

### Training
- **Optimizer**: AdamW with `lr=2e-5, weight_decay=0.01`.
- **Batch size**: 16-128 (limited by GPU memory).
- **Epochs**: 3-10 (transformers fine-tune fast).
- **Warmup**: 5-10% of steps.

### Loss
- Pairwise hinge with margin=1.0 is robust.
- Listwise (LambdaRank-style) with mini-batches of full lists is more sophisticated.

---

## Feature engineering for cross-encoders

The "feature" is text. So:

### Item text composition
```python
item_text = f"{title}. Category: {category}. Description: {description}. Price: ${price}."
```

What goes in:
- **Title** (highest priority).
- **Category, brand**.
- **Top attributes** (size, color, condition).
- **Truncated description**.

What to leave out:
- **Long descriptions** (truncate to first 200 tokens).
- **HTML, formatting**.
- **Boilerplate** (shipping policy, returns).

### Query preprocessing
- Lowercase.
- Remove special characters (or keep for code-related queries).
- Don't over-normalize — transformers handle messy input.

### Multi-language
For non-English markets, use multilingual BERT (mBERT) or XLM-RoBERTa.

---

## Strengths and weaknesses

**Strengths**:
- **State-of-the-art precision** on text-heavy ranking benchmarks.
- **Captures language understanding**: synonyms, paraphrase, intent.
- **Benefits from pre-training**: starts from a strong language model.
- **Composable with other signals**: combine cross-encoder score with traditional features in a final layer.

**Weaknesses**:
- **Expensive at inference**: 10-100ms per (query, item) pair.
- **Not for retrieval**: must re-rank a small candidate set.
- **GPU-dependent**: meaningful inference requires GPU; CPU is impractical.
- **Hard to interpret**: less feature importance, less SHAP.

---

## Where it fits in search ranking

Cross-encoders are typically the **final-stage re-ranker**:

```
Two-tower retrieval (1000) → GBT first-stage (100) → Cross-encoder re-ranker (10) → User
```

For MegaMart specifically:
- Their main item descriptions are short (titles + structured attributes), so cross-encoder benefit may be moderate.
- Likely used for re-ranking ambiguous queries.
- Probably not for default ranking due to cost at scale.

ColBERT-style late-interaction or distilled small cross-encoders (~6-layer DistilBERT) are more likely production choices than full BERT.

---

## Interview probes

### Q1: "When would you reach for a transformer-based ranker?"

**Answer**: "Three triggers:

1. **Text-heavy ranking** where lexical/embedding methods miss synonyms, paraphrase, or intent. E.g., 'iPhone case waterproof' → 'Apple protective sleeve water-resistant.' Cross-encoder's attention captures this.

2. **Tail queries** with sparse historical data. Pre-trained transformers bring language understanding; useful when there's no CTR history.

3. **Final-stage re-ranking** when precision matters more than throughput. Top-10 results matter most; cross-encoder over top-50 is affordable.

Caveats:
- Inference cost is 10-100ms per (query, item). Unusable for retrieval at scale.
- Need significant training data or strong pre-trained checkpoint.
- Operational complexity: GPU serving, model versioning.

For typical e-commerce ranking with strong CTR features, GBT (LambdaMART) often dominates because the wins from semantic matching are smaller than the wins from CTR signals. Cross-encoder helps mostly on tail."

### Q2: "What's the difference between a cross-encoder and a bi-encoder?"

**Answer**: "**Bi-encoder (two-tower)**: independent encoders for query and item. Each produces a vector. Score = dot product of vectors.

**Cross-encoder**: one encoder. Concatenate query and item; pass jointly through a transformer. Score = output of the joint computation.

Trade-off:
- **Bi-encoder**: item embeddings pre-computed offline; ANN at query time → fast retrieval over billions of items. But the only interaction is the final dot product; misses fine-grained query-item matching.
- **Cross-encoder**: full attention between query and item tokens → precise. But every (query, item) pair needs joint computation; can't pre-compute item embeddings; unusable for retrieval.

The pipeline pattern: bi-encoder for retrieval, cross-encoder for re-ranking.

Cross-encoder typically gets 5-15% better NDCG than bi-encoder on the same task — the precision premium is real but expensive.

ColBERT splits the difference: token-level embeddings can be pre-computed (like bi-encoder), but the score is sum-of-max similarities (like cross-encoder's interaction)."

### Q3: "How does ColBERT work?"

**Answer**: "ColBERT (Contextualized Late Interaction) keeps token-level embeddings instead of single-vector embeddings.

**Indexing time**: for each item, encode each token through BERT, store all token embeddings.

**Query time**: encode each query token through BERT.

**Scoring**: for each query token, find the *max similarity* to any item token. Sum across query tokens.

```
score(q, i) = Σ_{q_t} max_{i_t} (q_t · i_t)
```

The 'late interaction' name: query-item interaction happens *late* (after both are encoded), not during encoding (like cross-encoder).

Properties:
- **Pre-computable item embeddings** → can index billions of items.
- **Token-level interactions** → captures fine-grained matching (one query word can find one matching item word).
- **More memory than bi-encoder** (store T tokens × D dims per item, not just D dims).

Used at Vespa.ai, Microsoft Bing, etc. ColBERTv2 with quantization makes the memory cost manageable. It's a strong middle ground between bi-encoder (fast, lossy) and cross-encoder (slow, precise)."

### Q4: "What are the main practical concerns when deploying a cross-encoder?"

**Answer**: "Several:

1. **Latency budget**: BERT-base is ~50ms per pair on GPU. For top-100 re-ranking, that's 5 seconds — too slow. Solutions: smaller model (DistilBERT, MiniLM, ~10ms each), batch inference (process all pairs in parallel), reduce K.

2. **GPU serving**: needs GPU infrastructure for production. CPU inference is 10-50× slower.

3. **Model updates**: re-training is expensive. Plan: weekly or monthly fine-tuning, not daily.

4. **Cold start**: new items work fine (just text), but unlike cross-encoder the model doesn't know about them via embeddings.

5. **Multi-language**: need separate models or multilingual variants (mBERT, XLM-R).

6. **Calibration**: raw scores aren't probabilities; downstream business logic needs calibration.

7. **A/B testing**: cross-encoder gives different score distributions than other models; tests need careful design.

8. **Prompting / formatting**: how you concatenate query and item text matters. Experiment with templates."

### Q5: "What's distillation and why is it relevant here?"

**Answer**: "Distillation: train a small 'student' model to mimic a large 'teacher' model.

For cross-encoders:
1. Train a strong large cross-encoder (BERT-large) → expensive but accurate.
2. Use it to score (query, item) pairs from your training data.
3. Train a small cross-encoder (MiniLM, 6-layer DistilBERT) on those scores.

The student matches the teacher's predictions but at 5-10× faster inference.

In ranking practice:
- Teacher: BERT-base or BERT-large cross-encoder. Maybe LLM-based re-ranker.
- Student: DistilBERT or MiniLM cross-encoder.

Distillation is the standard path to making transformer ranking practical. Teachers like RankT5, LLM rerankers, or large cross-encoders distill into models that run in production latency budgets.

Specifically: take an LLM teacher (slow, expensive), distill into a cross-encoder (fast, cheap). Get most of the LLM's quality at production speed."

### Q6: "How would you fine-tune BERT for ranking?"

**Answer**: "Standard process:

1. **Start from a strong pre-trained checkpoint**: BERT, MiniLM, or a model already fine-tuned on a ranking benchmark like MS MARCO.

2. **Construct training pairs**: (query, item) with relevance labels. For ranking specifically: triples (query, positive_item, negative_item) for pairwise training.

3. **Choose loss**:
   - Pairwise hinge: simple, robust.
   - LambdaRank-style: more complex but optimizes NDCG.
   - Pointwise regression: weakest but easiest.

4. **Training setup**:
   - AdamW optimizer, lr=2e-5, weight_decay=0.01.
   - Warmup over first 5-10% of steps.
   - Batch size as large as memory allows (16-128).
   - 3-10 epochs.

5. **Validate frequently**: ranking metric (NDCG@10) on a held-out set. Early stop on plateau.

6. **Negative sampling matters a lot**: random negatives give a weak training signal. Mine hard negatives from BM25 or first-stage ranker results.

7. **Distill if needed**: large model teacher → small model student for production.

Pre-trained MS MARCO checkpoints (`cross-encoder/ms-marco-*`) are strong starting points for English ranking. For multilingual or domain-specific, expect to do more fine-tuning."

---

## Common pitfalls

### Using cross-encoder for retrieval

```python
# WRONG: scoring 1B items
for item in catalog:
    score = cross_encoder(query, item)
```

10 minutes per query. Use bi-encoder + ANN for retrieval; cross-encoder only for re-ranking.

### Truncation losing key text

If item description is long, BERT's 512-token limit truncates the end. Sometimes the title is at the beginning (good); sometimes it's elsewhere (bad). Always put title at the start.

### Mismatched tokenization between training and inference

Use the same tokenizer at train and inference time. Different versions or models have different vocab.

### Ignoring item structure

Concatenating "title description category attributes" loses structure. Some teams use special tokens to mark sections: `[TITLE] X [DESC] Y [CAT] Z`.

### Using BERT-base when DistilBERT is enough

For most ranking tasks, DistilBERT (6 layers) achieves 90-95% of BERT-base's quality at 2× speed. Profile first; don't default to the biggest model.

### Comparing cross-encoder offline NDCG to production CTR

Cross-encoders dominate offline metrics because they're trained on relevance labels. But in production, click signals also reflect display, fees, freshness, etc. Online A/B is where the real proof is.

---

## Interview-ready checklist

- [ ] You can describe cross-encoder architecture (concatenated input, joint attention).
- [ ] You know it's for re-ranking, not retrieval.
- [ ] You can compare cross-encoder vs bi-encoder on the precision/speed axis.
- [ ] You know ColBERT as the late-interaction middle ground.
- [ ] You're aware of LLM rerankers (cost-prohibitive in production today).
- [ ] You know distillation reduces inference cost.
- [ ] You can pick model size (BERT-base vs DistilBERT vs MiniLM).
- [ ] You know to mine hard negatives, not just random.

---

**Next up:** [`12-random-forest-and-others.md`](12-random-forest-and-others.md) — Random Forest and other models in context.
