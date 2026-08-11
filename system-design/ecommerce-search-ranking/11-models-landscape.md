# 11 — Models Landscape

A comprehensive survey of the model families used across retrieval, ranking, query understanding, and embedding at scale. Previous files introduce models as they appear; this file is the "map" — what exists, how it evolved, what's in production today, and when each technique wins.

This file is organized by problem (retrieval, ranking, query understanding, embedding), then by approach within each. For each approach: what it is, when it was introduced, when it wins, its limits, and example production deployments where known.

---

## 11.1 Retrieval models

The job: given a query, produce a candidate set of ~1000 documents from a catalog of millions to billions, in milliseconds, with high recall.

### 11.1.1 Lexical retrieval — BM25 and its variants

**BM25 (Best Match 25).**
- **Introduced:** 1994 (Okapi at TREC-3, Robertson and Walker).
- **What:** A probabilistic scoring function that ranks documents by term frequency, inverse document frequency, and length normalization.
- **Formula sketch:** `score(q, d) = Σ_{term ∈ q} IDF(term) × TF(term, d) × (k1+1) / (TF(term, d) + k1 × (1 − b + b × |d|/avgdl))`.
  - `k1` controls TF saturation (typical default: 1.2).
  - `b` controls length normalization (typical default: 0.75).
  - `IDF = log((N − df + 0.5) / (df + 0.5))`.
- **Why it still matters:** Free to evaluate inside a Lucene-class inverted index (postings traversal); exact-term matches have no neural-model substitute for identifiers / MPNs; 30-year track record of robust behavior.
- **Where deployed:** the default in Elasticsearch / OpenSearch / Solr / Lucene; every e-commerce and enterprise search system starts here.

**BM25F (Fielded BM25).**
- **Introduced:** early 2000s (Robertson, Zaragoza, Taylor).
- **What:** Extends BM25 across multiple fields (title, description, attributes) with per-field weights and per-field length normalization.
- **Why:** Titles are far more informative than descriptions; give them a weight of ~3, descriptions ~0.5.
- **Where deployed:** Any search system with structured docs uses this, often with different weights learned per query segment.

**BM25L, BM25-variants.**
- **BM25L** handles very long documents better.
- Other tweaks exist. Rarely the highest-ROI knob to turn.

**When lexical retrieval wins (alone):**
- Exact identifiers, model numbers, catalog IDs, ISBNs.
- Rare tokens with high IDF.
- Structured fielded search.
- Low-latency environments where neural ranking is not feasible.

**Where lexical loses:**
- Semantic queries (`running shoes` should match a listing titled `marathon sneakers`).
- Misspellings and dialect variants.
- Attribute-implied queries (`gaming laptop` implies "has strong GPU" not a literal title match).

### 11.1.2 Learned sparse retrieval

A middle ground — produces sparse term weights like BM25 but learned via neural models. Retains inverted-index efficiency while adding semantic awareness.

**SPLADE (Sparse Lexical and Expansion model).**
- **Introduced:** 2021 (Formal, Piwowarski, Clinchant at Naver).
- **What:** A BERT-based model that outputs a sparse vector in vocabulary space — each position is the importance of that vocabulary token for this document. Includes learned term expansion (documents get scored on tokens they don't literally contain but are semantically related).
- **Inference:** encode document → sparse vector → index in inverted-index-style store.
- **Why:** Recall gains over BM25 on semantic queries; still uses inverted-index infrastructure.

**uniCOIL, DeepImpact.**
- Similar spirit: BERT-learned weights for existing vocabulary tokens, without term expansion. Simpler, smaller gains.

**When learned sparse wins:**
- You already have inverted-index infrastructure.
- Want semantic improvement without a full dense-retrieval stack.
- Latency-sensitive (inverted-index retrieval is faster than HNSW at the same recall for some workloads).

**Production adoption:** emerging. Less widespread than dense retrieval; still researchy. Some enterprise vendors include it.

### 11.1.3 Dense retrieval — two-tower / bi-encoder

Encode query and document into the same vector space; find nearest neighbors.

**Two-tower (bi-encoder) foundations.**
- **Earliest deployed:** YouTube recs (2016), Airbnb search (2019), Google search (2019 onward — BERT for search).
- **What:** Two transformers — a query tower and a document tower — each producing a fixed-size vector (128–768 d). Similarity = cosine or dot product.
- **Training:** contrastive loss with positive pairs (query, clicked-document) and in-batch negatives. Plus **hard negatives** — documents shown for this query but not clicked, especially ranked above the clicked one.

**Sentence-BERT (SBERT).**
- **Introduced:** 2019 (Reimers and Gurevych).
- **What:** Fine-tuned BERT with pooling to produce sentence-level embeddings. Standard starting point for semantic similarity tasks.
- **Why:** Easy, well-documented, open-source.

**E5, BGE, GTE, Nomic.**
- Open-weight dense retrieval models released 2022–2024.
- **E5 (Microsoft, 2022):** contrastive-trained on web-scale pairs; strong off-the-shelf; usually a production starting point.
- **BGE (BAAI, 2023):** top of MTEB benchmark for retrieval; heavily fine-tuned.
- **GTE, Nomic:** alternatives with similar quality / different licensing.
- Production recipe: take one of these, fine-tune on domain click-through data.

**DPR (Dense Passage Retrieval).**
- **Introduced:** 2020 (Karpukhin et al, Meta).
- **What:** Bi-encoder trained with question-passage pairs for open-domain QA. The paper that popularized dense retrieval in the modern era.

**When dense retrieval wins:**
- Semantic / paraphrase queries.
- Tail queries where lexical coverage is thin.
- Multilingual — embeddings transfer across languages if trained multilingually.
- Image / multimodal (image embedding → text embedding in shared space).

**Where dense retrieval loses:**
- Exact identifiers (an MPN embedded close to other MPNs structurally, far from the query string match).
- Small catalogs where brute-force lexical suffices.
- Cold documents with no training signal yet.

### 11.1.4 Cross-encoder (for rescoring, not retrieval)

Input `(query, document)` pair; output a scalar relevance score. The accuracy ceiling for relevance; the latency floor.

**BERT cross-encoder.**
- **Introduced:** ~2019 adaptations; many variants.
- **What:** BERT taking `[CLS] query [SEP] document [SEP]` and outputting a relevance score via a classification head.
- **Why:** Full cross-attention between query and document; model can see fine-grained interactions.
- **Latency:** 5–50 ms per pair depending on model size. Not feasible over 1000 candidates; feasible over top ~20 as a re-ranker.

**MonoT5, MonoBERT.**
- T5-based and BERT-based rerankers, trained on query-document relevance judgments (MS MARCO dataset).

**Use:** Stage 3+ re-ranker over a small candidate set from retrieval. Not for bulk retrieval.

### 11.1.5 Multi-vector / late-interaction models

**ColBERT (Contextualized Late Interaction).**
- **Introduced:** 2020 (Khattab, Zaharia at Stanford).
- **What:** Like a bi-encoder, but each document is represented by *multiple* vectors (one per token), and scoring does token-level max-similarity then sum. More accurate than single-vector bi-encoder; more storage.
- **Storage:** 10–30× more than single-vector. ~30 tokens × 128-d × fp16 = ~8 KB per document vs ~1.5 KB for a single vector. At 500M documents, 4 TB instead of 750 GB.
- **Latency:** roughly 2–5× slower than single-vector HNSW.
- **Quality:** typically 2–5% NDCG better than bi-encoder, approaching cross-encoder.
- **Deployment:** ColBERTv2 (2022) adds compression to bring storage down. Emerging in production; not yet dominant.

### 11.1.6 Fusion — combining retrieval arms

**Reciprocal Rank Fusion (RRF).**
- **Introduced:** 2009 (Cormack, Clarke, Buettcher).
- **Formula:** `score(d) = Σ_i 1/(k + rank_i(d))` across retrieval sources, `k=60`.
- **Why:** No training, no tuning, no score normalization needed. The baseline to beat.

**Learned fusion.**
- A small model taking per-source ranks/scores as features, outputting a fused score.
- Better quality (often 1–3% recall) but adds training infrastructure.
- Typical: starts with RRF in production, upgrades to learned fusion when mature.

**CombSUM, CombMNZ, Borda.** Classic unsupervised fusion alternatives; generally inferior to RRF except in narrow cases.

### 11.1.7 Approximate nearest neighbor algorithms (for dense retrieval)

**HNSW (Hierarchical Navigable Small World).**
- **Introduced:** 2016 (Malkov, Yashunin).
- **What:** Multi-layer proximity graph. Search starts at the top (coarse) layer, greedily navigates to nearest, descends to finer layers.
- **Parameters:** `M` (connections per node, 16–64), `efConstruction` (search depth at build, 200–500), `efSearch` (search depth at query, 50–200).
- **Strengths:** Best recall-latency tradeoff in most benchmarks; easy to tune.
- **Weaknesses:** High memory (~2–3× vector size in graph overhead); deletions are tombstones (periodic rebuild needed).

**IVF (Inverted File Index).**
- K-means cluster vectors; at query, search top-N clusters.
- **Strengths:** low memory, easy to shard.
- **Weaknesses:** recall-latency worse than HNSW at the same memory.

**PQ (Product Quantization).**
- Split vectors into subvectors; quantize each to a codebook.
- **Compression:** 8–32× memory reduction.
- **Cost:** ~5–10% recall loss.

**IVF-PQ.** IVF + PQ. The workhorse for billion-scale (Meta, Microsoft) where memory is the constraint.

**ScaNN (Google).** Adds anisotropic quantization. State of the art for high-dimensional dense vectors.

**FAISS (Meta).** Reference library supporting all of the above.

---

## 11.2 Ranking models

### 11.2.1 The classic lineage: RankNet → LambdaRank → LambdaMART

**RankNet (Microsoft, 2005).**
- **What:** Neural network trained with pairwise cross-entropy loss. For each pair `(d_i, d_j)` where `d_i` should rank higher, compute `P(d_i > d_j) = σ(s_i − s_j)` and train to match target (1 for correctly-ordered pairs).
- **Limit:** pairwise loss is agnostic to position — swaps far down the list count as much as swaps at the top, which doesn't match NDCG.

**LambdaRank (Microsoft, 2007, Burges et al.).**
- **What:** RankNet but with gradients weighted by how much NDCG would change if the pair were swapped.
- **Why it matters:** First approach to directly optimize a non-differentiable ranking metric. Best pre-deep-learning approach.

**LambdaMART.**
- **What:** LambdaRank loss used to train MART (Multiple Additive Regression Trees — i.e., gradient-boosted trees).
- **Why:** Tabular features, fast, interpretable, strong. Production standard since ~2010.
- **Still deployed widely** as L2 rankers at Bing, MegaMart, Pinterest, many others.

### 11.2.2 Gradient-boosted decision trees

The workhorses of tabular-feature ranking.

**LightGBM (Microsoft, 2017).**
- **What:** Optimized GBDT with histogram-based splits and leaf-wise tree growth. Trains faster than XGBoost on most datasets.
- **Use:** default for L2 ranking; tens of millions of training samples trained in minutes.

**XGBoost (2014, DMLC).**
- **What:** The first GBDT library that dominated Kaggle and industry. Slightly slower training, mature ecosystem, strong distributed support.

**CatBoost (Yandex, 2017).**
- **What:** GBDT with built-in categorical feature handling via ordered target statistics.
- **Strength:** when you have many high-cardinality categorical features (category IDs, brand IDs, user IDs), CatBoost often beats competing libraries.

**Training data size:** 10⁷–10⁸ rows feasible for a weekly retrain. Multi-GPU training of GBDTs is less mature than DNNs; CPUs still competitive.

### 11.2.3 Deep learning rankers

Deep models shine when features include embeddings, when feature interactions are high-order, and when you can afford GPU inference.

**Wide & Deep (Google, 2016).**
- **Paper:** "Wide & Deep Learning for Recommender Systems," Cheng et al.
- **What:** Linear "wide" component for memorization (cross-features engineered by hand) + "deep" neural net for generalization (dense embeddings). Trained jointly.
- **Deployed:** Google Play recommendations (the paper example); many imitators in industry.
- **Still relevant:** the conceptual split (memorization vs generalization) guides modern hybrid architectures.

**DeepFM (Guo et al., 2017).**
- **What:** Factorization-machine (captures second-order feature interactions automatically) + deep component.
- **Why:** Replaces the "wide" side's hand-crafted crosses with automatic pairwise interactions.

**Deep & Cross Network (DCN, Wang et al., Google, 2017; DCN-v2, 2020).**
- **What:** A "cross network" that computes explicit polynomial feature interactions through stacked cross-layers, alongside a deep MLP.
- **DCN-v2 (2020):** uses low-rank factorization inside the cross layer, much more efficient.
- **Deployed:** Google ads, YouTube ranking, many e-commerce systems since.

**DLRM (Meta, 2019).**
- **Paper:** "Deep Learning Recommendation Model for Personalization and Recommendation Systems," Naumov et al.
- **What:** Meta's open-source reference architecture. Dense features and categorical embeddings, concatenated, through an MLP. Canonical for click-prediction at scale.
- **Scale:** Meta trains DLRMs on hundreds of billions of rows; embedding tables alone reach terabytes.

**DIN (Deep Interest Network, Alibaba, 2018).**
- **What:** Attention over user's historical interactions, weighted by similarity to the candidate item.
- **Why:** User-history encoding improved ad CTR prediction by ~10% at Alibaba.

**DIEN (Deep Interest Evolution Network, Alibaba, 2019).**
- **What:** DIN + GRU to capture temporal evolution of user interests.
- **Trade:** higher compute, marginal gain over DIN.

**SIM (Search-based Interest Model, Alibaba, 2020).**
- **What:** Efficient long-history attention by retrieving a relevant subset of user history first, then attending over it.
- **Scale:** handles ~10,000-event user histories in production latency budgets.

**TWIN (Alibaba, 2023).**
- **What:** two-stage SIM. Further improvements on long-sequence attention.

**Transformer-based rankers.**
- Increasingly common for user-history sequences. Self-attention over last N interactions with learned position encodings.
- Typical in current recommendation and ads production stacks.

### 11.2.4 Multi-task learning

Most modern production rankers are multi-task.

**Common setup:** shared trunk → multiple heads (click, conversion, dwell, complete, return, etc.). Each head has its own loss; total loss is weighted sum.

**MMoE (Multi-gate Mixture of Experts, Google, 2018).**
- **What:** Multiple expert sub-networks; gates decide which experts contribute per task. Task-specific gating prevents negative transfer.

**PLE (Progressive Layered Extraction, Tencent, 2020).**
- **What:** Multi-task extension of MMoE with per-task and shared experts explicitly separated.

**SNR, CGC.** Variants of multi-task architectures for recommendations.

**Rule of thumb:** start with shared-trunk multi-head. Move to MMoE/PLE when per-task metrics fight each other.

### 11.2.5 Calibration layers

After the main model, a calibration layer maps raw scores to probabilities.

**Isotonic regression.** Non-parametric, monotone, fits piecewise-constant. Standard post-hoc calibrator.

**Platt scaling.** Sigmoid fit on raw scores; parametric; works better on small data.

**Per-segment calibration.** Separate calibrators per query type, device, or category. Often needed in practice.

---

## 11.3 Query understanding models

Covered in depth in file 03; summarized here.

### 11.3.1 Tokenization / spell correction
- **Classical:** Porter stemmer, Krovetz, Snowball; Damerau-Levenshtein edit distance; BK-tree / SymSpell for candidate generation; GBDT for candidate reranking.
- **Neural:** seq2seq character-level models; BERT MLM for context-aware correction.

### 11.3.2 Entity recognition / segmentation
- **Classical:** BiLSTM+CRF (Lample et al., 2016).
- **Modern:** fine-tuned BERT / DistilBERT token classifier, sequence-labeling with BIO tagging.

### 11.3.3 Query classification (intent, category)
- **Classical:** SVM or logistic regression over TF-IDF features.
- **Modern:** fine-tuned transformer encoders, often hierarchical for category trees with thousands of classes.

### 11.3.4 Query rewriting
- **Classical:** statistical phrase alignment; synonym tables.
- **Modern:** T5 / BART seq2seq models; LLM-based rewriting for hard cases.

---

## 11.4 Embedding models

### 11.4.1 Word embeddings (historical)

**Word2Vec (Mikolov et al., Google, 2013).**
- The pivot paper: dense word vectors learned from co-occurrence.
- Historical importance; not used directly today for production retrieval, but the ideas underpin everything that followed.

**GloVe (Pennington et al., Stanford, 2014).**
- Alternative word-embedding approach using global co-occurrence statistics.

**fastText (Facebook, 2016).**
- Word-level embeddings with subword information (character n-grams). Handles out-of-vocabulary tokens. Still used for language identification and quick text classification.

### 11.4.2 Contextual embeddings (the transformer era)

**ELMo (Peters et al., 2018).** Bidirectional LSTM context; deprecated by BERT.

**BERT (Devlin et al., Google, 2018).**
- **What:** Bidirectional transformer pre-trained with masked-language-modeling. Fine-tuned for downstream tasks.
- **Importance:** the foundational pre-trained encoder for a generation of NLP and IR work.

**RoBERTa (Meta, 2019).** Better-tuned BERT.

**DistilBERT (Hugging Face, 2019).** ~40% smaller than BERT, ~97% quality. Common for latency-sensitive deployments.

**MiniLM (Microsoft, 2020).** Further distilled; even smaller. Widely deployed for CPU inference.

**ELECTRA (Google, 2020).** More sample-efficient pre-training.

### 11.4.3 Retrieval-focused embeddings

**Sentence-BERT (Reimers, 2019).** BERT with pooling, fine-tuned for sentence similarity.

**DPR (Meta, 2020).** Bi-encoder for question answering; popularized dense retrieval.

**ANCE (Xiong et al., 2020).** Hard-negative mining via asynchronous ANN updates.

**E5 (Microsoft, 2022).** Large-scale contrastive pretraining; strong off-the-shelf.

**BGE (BAAI, 2023).** Top of MTEB benchmark. Standard production starting point in 2024.

**GTE, Nomic, Jina, Cohere embeddings.** Alternatives with differing licensing / performance.

**OpenAI embeddings (`text-embedding-3-large`, `text-embedding-3-small`).** Commercial API; quality competitive with open-weights.

### 11.4.4 Multimodal embeddings

**CLIP (OpenAI, 2021).** Image + text in shared embedding space. Enables text-to-image retrieval.

**SigLIP, BLIP, OpenCLIP.** Variants. Deployed in visual search at MegaMart, Pinterest, Google Lens.

### 11.4.5 Specialized / domain-tuned

Production embeddings are almost always fine-tuned on domain data. Starting from E5 or BGE and running contrastive training on `(query, clicked-listing)` pairs yields 5–15% retrieval gains over off-the-shelf.

---

## 11.5 When to use which — a decision matrix

For an e-commerce search system at ~500M listings / ~100K QPS:

| Component | Default choice | When to upgrade |
|-----------|---------------|-----------------|
| Lexical retrieval | BM25F in Lucene/Elasticsearch | Learned sparse if you hit recall ceilings on semantic queries |
| Dense retrieval | Two-tower fine-tuned from E5 or BGE, HNSW index | ColBERT if you can afford 10× storage and need semantic-precision gains |
| Fusion | RRF (k=60) | Learned fusion after 6–12 months of operational maturity |
| L2 ranker | LightGBM LambdaMART, 200 trees, depth 6 | Deep ranker if feature interactions saturate GBDT capacity |
| L3 ranker | Multi-task DLRM-style with session transformer | DCN-v2 cross layers if explicit feature crosses matter |
| Re-ranker on top-20 | Cross-encoder (distilled BERT) | LLM re-ranker if quality matters more than 10× cost |
| Calibration | Isotonic regression refit daily | Per-segment calibration when ECE drift localized |
| User-history encoder | Transformer over last 50 events | SIM/TWIN if user histories exceed ~200 events |
| Query embedding | Fine-tuned E5 or BGE bi-encoder | Multi-lingual E5 if serving > 3 languages |
| Spell correction | SymSpell + GBDT reranker | Seq2seq neural for novel brand names and low-resource languages |
| Entity recognition | DistilBERT sequence tagger, BIO tags | Larger model if rare entity types underperform |
| Category prediction | Hierarchical GBDT or neural | Transformer hierarchical classifier for 10K+ category taxonomies |

Practical advice: default choices cover 90% of cases. Upgrade when the default is provably the bottleneck, measured on production metrics. Don't upgrade because a new model is on Twitter.

---

## 11.6 LLMs in search — where they fit in 2024–2026

Large Language Models (GPT-4-class, Claude-class, open-source Llama-3, Mistral-class) are not (yet) latency-feasible for the main retrieval or ranking pipeline. Where they fit:

**Offline:**
- **Training label generation.** Use LLMs to generate relevance judgments for training rerankers, augmenting scarce human-labeled data.
- **Query rewriting.** Generate multiple reformulations of a query to train query-expansion models.
- **Synonym mining.** LLM evaluates candidate synonym pairs.
- **Evaluation:** LLM-as-judge for offline relevance scoring, calibrated against human judgments.

**Online but peripheral:**
- **Query-understanding edge cases.** Fall back to LLM for queries the standard pipeline fails on (< 1% of traffic can afford an LLM call).
- **Result explanation / "why this result" descriptions.**
- **Conversational search** (fundamentally different UX, sometimes a separate surface).
- **Autocomplete for tail queries** (with aggressive caching).

**Not online in main path** (as of 2026):
- Main retrieval — latency and cost prohibitive at 100K QPS.
- Main ranker — similarly.
- Real-time personalization scoring.

Expect this to shift as model distillation and specialized-hardware inference advance. The question is always "is the LLM-driven quality win worth 10–100× the cost."

---

## 11.7 Summary — the canonical production stack

If you could describe one "standard" production stack for e-commerce search in 2026:

```
Query understanding:
  - fastText language detection
  - Rule-based + MiniLM entity recognition
  - Hierarchical category predictor (fine-tuned BERT)
  - SymSpell + GBDT spell correction, with BERT-MLM fallback
  - Fine-tuned E5 or BGE for query embedding

Retrieval:
  - BM25F on Lucene/OpenSearch inverted index
  - Two-tower fine-tuned dense embeddings in HNSW
  - RRF fusion
  - Precomputed behavioral retrieval from query-log co-clicks

Ranking:
  - LightGBM LambdaMART for L2 — scores all 1000, flags top 500 for L3
  - Multi-task DNN (DLRM-style + transformer session encoder) for L3 — scores all 500
  - Isotonic calibrators per head, daily refit

Re-rank (business-rule layer, operates on 500 L3-scored):
  - Diversity (MMR)
  - Seller-diversity caps
  - Session stickiness tiebreaker
  - Soft-policy down-weights (T&S risk, low-trust demotion)
  - Session-seen / 24h dedup

Page composer (per-page at render):
  - Slice re-ranked 500 by requested page number
  - Inject promoted-ad slots from ad auction
  - Assemble response payload

Optional heavy re-scorer (top ~20 only, page 1 only):
  - Distilled cross-encoder for semantic precision
  - LLM re-scorer for head queries if latency budget permits

Legal, inventory, ships-to filters: applied as bitsets at retrieval (L1), not re-rank.
```

Every box can be upgraded. Usually the fastest gains come from data and labels (files 08), not from swapping models.
