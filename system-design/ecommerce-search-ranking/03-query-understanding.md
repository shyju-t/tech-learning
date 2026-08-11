# 03 — Query Understanding

If retrieval is the ceiling of ranking, then query understanding is the ceiling of retrieval. A system that mis-understands the query cannot recover downstream: retrieval misses the right candidates, the ranker has the wrong material to rank, the user sees irrelevant results. At MegaMart, Amazon, and similar scales, query understanding is responsible for **roughly a third of the relevance engineering effort** and yields outsized quality improvements because it affects every query that flows through.

This file covers the full flow — from raw string to enriched query object — with derivations for every latency claim, explanations of every acronym, and explicit coverage of the models used.

---

## 3.1 What is query understanding, and why is it hard?

The user types `iphne 15 pro 256gb`. That string is the entire signal we have. From it, we must decide:

- What did they mean? (Spelling: `iphone`; attribute extraction: brand=Apple, model=iPhone 15 Pro, storage=256 GB.)
- What kind of query is this? (Specific-product search, not browsing. Probably transactional intent — they want to buy.)
- What category? (Cell Phones > iPhone, with high confidence. Not accessories.)
- What should retrieval do? (Exact-model match primary; accessories secondary; used/refurbished are legitimate expansions; cases/screen-protectors should not dominate.)
- What should ranking do? (Weight price competitiveness highly; weight seller trust highly; don't over-reward listings with just "iphone" in the title — demand the specific model.)

All of this has to happen in ~15–25 ms so there's budget left for retrieval and ranking within the 300 ms page-load SLO.

The hard part: **natural language is ambiguous, and e-commerce queries are especially so.** Consider:
- `jordan 4` — the sneaker model, not the country and not the basketball player.
- `apple watch` — the brand's product, not fruit timekeeping.
- `nikon d850 body only` — the modifier "body only" matters enormously (the body is $3,000; with lens is $5,500).
- `bmw e46 m3 manual` — four constraints stacked (make, generation, trim, transmission).
- `size 10 running shoes mens` — underspecified in brand, heavily constrained in attributes.
- `a4 paper` — paper size, not the Audi car.

A system that treats queries as bag-of-words falls over at every one of these.

---

## 3.2 The end-to-end flow

The query understanding pipeline is a sequence of transformations. Each stage can succeed or fail; each stage emits outputs consumed by later stages and by retrieval.

```
 raw query: "iphne 15 pro 256gb case"
        │
        ▼
 ┌────────────────────────────────┐
 │ 1. Tokenize + normalize        │  → ["iphne", "15", "pro", "256gb", "case"]
 │    - language detection        │
 │    - lowercasing               │
 │    - unicode canonicalization  │
 │    - whitespace                │
 │    - punctuation handling      │
 └───────┬────────────────────────┘
         ▼
 ┌────────────────────────────────┐
 │ 2. Spell correction            │  → ["iphone", "15", "pro", "256gb", "case"]
 │    - edit-distance candidates  │
 │    - learned reranker          │
 │    - context-aware (brand KB)  │
 └───────┬────────────────────────┘
         ▼
 ┌────────────────────────────────┐
 │ 3. Segmentation + entity       │  → "iphone 15 pro" [PRODUCT]
 │    recognition                 │     "256gb" [STORAGE_ATTR]
 │    - named entity extraction   │     "case" [ACCESSORY_TYPE]
 │    - multi-word phrase detect  │
 └───────┬────────────────────────┘
         ▼
 ┌────────────────────────────────┐
 │ 4. Intent classification       │  → intent=accessory_for_known_product
 │    - navigational / info /     │     confidence=0.82
 │      transactional             │
 │    - product vs browse         │
 │    - accessory-for vs the item │
 └───────┬────────────────────────┘
         ▼
 ┌────────────────────────────────┐
 │ 5. Category prediction         │  → {Cases&Covers: 0.74, Cell Phones: 0.15, ...}
 │    - multi-label distribution  │
 └───────┬────────────────────────┘
         ▼
 ┌────────────────────────────────┐
 │ 6. Attribute extraction        │  → brand=Apple
 │    - from entity + category    │     model=iPhone 15 Pro
 │                                │     storage=256GB
 │                                │     product_type=case
 └───────┬────────────────────────┘
         ▼
 ┌────────────────────────────────┐
 │ 7. Query expansion             │  → synonyms: {case → cover, phone case}
 │    - synonyms (curated + mined)│  → translations (multi-locale)
 │    - stem variants             │
 └───────┬────────────────────────┘
         ▼
 ┌────────────────────────────────┐
 │ 8. Query embedding             │  → dense vector (768-d)
 │    - two-tower query encoder   │
 └───────┬────────────────────────┘
         ▼
 ┌────────────────────────────────┐
 │ 9. Query performance prediction│  → expected_recall=high, ambiguity=low
 │    (optional)                  │
 └───────┬────────────────────────┘
         ▼
 enriched query object → retrieval + ranking
```

Total latency budget: **15–25 ms P95**. Per-stage budget derivation:

- Tokenize + normalize: ~500 µs (pure string processing; fast).
- Spell correction: ~3–5 ms (candidate generation + small model rerank).
- Entity recognition: ~2–4 ms (BERT-small-class model on ~5 tokens).
- Intent classification: ~1–2 ms (small feed-forward model).
- Category prediction: ~2–4 ms (usually shares backbone with entity recognition).
- Attribute extraction: ~1 ms (rules + small model on top of NER output).
- Query expansion: ~1–2 ms (lookup in precomputed tables).
- Query embedding: ~3–5 ms (transformer encoder forward pass).
- Performance prediction: ~1 ms (simple features).

Sum: ~15–25 ms. Several stages run in parallel (category prediction and entity recognition typically share a model), shrinking the critical path.

---

## 3.3 Stage 1 — Tokenization and normalization

"Split the string into tokens." Sounds trivial. Is not.

**Language detection first.** MegaMart serves ~20 sites with different base languages. Before tokenization, detect language — usually from the site (`megamart.de` → German) but override with content detection for mixed-language queries. Fast-detect library (fastText language ID) runs in ~100 µs.

**Tokenization strategy depends on language:**
- **English / Romance languages:** whitespace split, handle punctuation, preserve hyphens inside words (`t-shirt`, not `t` + `shirt`).
- **German:** compound splitting. `damenhandtasche` (ladies-hand-bag) must split into `damen`, `hand`, `tasche` or retrieval for any component misses. Often uses a learned compound-splitter.
- **Chinese / Japanese / Korean (CJK):** no whitespace separators. Need a segmenter — statistical (jieba for Chinese, MeCab for Japanese) or neural.
- **Right-to-left (Arabic, Hebrew):** reversal handling, different punctuation conventions.

**Normalization steps:**
- Lowercase (Unicode-aware — uppercase `İ` in Turkish doesn't lowercase to `i` the way it does in English).
- Diacritic folding: `café` → `cafe`, optional; some platforms keep them.
- Unicode NFC normalization: `é` (single code point) vs. `é` (e + combining acute) must canonicalize.
- Punctuation: handle hyphens, apostrophes (`men's` → `mens`?), slashes, parentheses.
- Numbers: keep as-is; don't stem.
- Special characters in brand names: `&`, `+`, `!` (`at&t`, `panera`, `yahoo!`).

**Stop words:** filler words like "the", "a", "of". Traditional search removed them; modern search does *not*. Why: `the who` (band) becomes empty if you strip both tokens. Better approach: keep stop words, downweight via IDF.

**Stemming vs. lemmatization:**
- **Stemming:** algorithmic suffix stripping. Porter stemmer (1980) reduces `running`, `runs`, `runner` → `run` but also `phonics` → `phonic` (wrong). Aggressive; corrupts proper nouns.
- **Lemmatization:** dictionary-based; maps `ran` → `run`, `better` → `good`. Slower, more accurate.
- **Krovetz stemmer:** lighter than Porter, preserves word identity better. Common in production English search.
- **Snowball:** multi-language stemmer family by Martin Porter.

Production choice: apply stemming *only* to non-entity tokens, and only conservatively. Over-stemming a brand name (`Nike` → `Nik`) destroys retrieval. Usually: detect entities first (stage 3), stem everything else.

**Output of stage 1:** a token list with each token tagged (normalized form, original surface, position). Cost: ~500 µs.

---

## 3.4 Stage 2 — Spell correction

One of the highest-ROI components. ~10% of e-commerce queries contain a typo. If spell correction doesn't fix them, that's a 10% recall hit at the door.

### Candidate generation

Given token `iphne`, generate plausible corrections.

**Edit distance.** Count the minimum insertions / deletions / substitutions / transpositions to transform one word to another (Damerau-Levenshtein distance). A typo of 1–2 edits is common; `iphne` → `iphone` is one insertion.

Approach: for the input token, enumerate all tokens in a known vocabulary (from the catalog + historical query logs) within edit distance 2. Implemented efficiently via:
- **BK-tree (Burkhard-Keller tree).** A metric tree that prunes on the triangle inequality. Log-ish lookup.
- **SymSpell (Wolf Garbe).** Precomputes deletion variants; trades memory for lookup speed. Sub-millisecond for a 10M-word dictionary.
- **Trie + beam search.** Explore edit-paths in a trie of the dictionary.

Typical result: 5–50 candidate corrections per token.

### Candidate ranking

Which candidate is the *right* correction? Multiple signals:

- **Edit distance** (fewer edits = more likely).
- **Dictionary frequency / query log frequency** (common corrections more likely).
- **Co-occurrence with surrounding context** (given neighboring tokens, does this correction form a plausible query?).
- **Phonetic similarity** (Soundex, Metaphone — useful for `philips` vs. `phillips`).
- **Catalog presence** (does the corrected token appear in titles/attributes?).
- **Keyboard layout proximity** (typos are often adjacent keys).

**Classic approach: noisy channel model.** Frame spell correction as `argmax P(intended | typed) = argmax P(typed | intended) × P(intended)`. `P(typed | intended)` is the error model (edit distance); `P(intended)` is the language model (corpus frequency). Multiply, rank.

**Modern approach: learned reranker.** Generate candidates, featurize (edit distance, log frequencies, context embedding similarity), run through a small gradient-boosted tree or neural reranker. Better quality.

**Neural models for spell correction:**
- **Seq2seq (character-level LSTM or transformer).** Trained on `(typed, correct)` pairs mined from click-through logs. Handles novel tokens not in dictionary. Slower.
- **BERT masked language model.** Given context `iphone [MASK] pro 256gb`, predict the masked token. Useful for contextual disambiguation (the typo `iphne` in context → `iphone` with near-certainty).

### Which models MegaMart-scale systems use

Production hybrid:
- **Catalog + query-log vocabulary** as the dictionary (10–100 M tokens).
- **SymSpell or BK-tree** for candidate generation (< 1 ms).
- **Gradient-boosted reranker** on candidate features (< 2 ms).
- **Context-aware fallback** (small transformer) for ambiguous cases (< 5 ms).

Total: ~3–5 ms for spell correction.

### Data for training

The gold source: **click-through data**. When users type a query, view results, don't click, reformulate, then click — the reformulation is often the correction. Mine these `(original, reformulated)` pairs. Filter for quality (time proximity, similar click pattern).

### Caveats

- **Brand names are treacherous.** `adiddas` is a typo for `adidas`; `adida` is a legitimate brand. Maintain a curated brand list with protected forms.
- **Dialect spelling.** UK `tyre` vs US `tire`; `colour` vs `color`. Don't correct across dialects on the wrong site.
- **Alphanumeric codes.** MPN `MK7281A` should never be "corrected." Detect-and-skip numeric-heavy tokens.
- **Over-correction is worse than under-correction.** User who typed `MacBook` (legitimate brand capitalization in title) being "corrected" to `Macbook` loses exact-match. When in doubt, present as "did you mean?" rather than silently correcting.

---

## 3.5 Stage 3 — Segmentation and entity recognition

We have correctly-spelled tokens. Now: what are the entities?

`[iphone, 15, pro, 256gb, case]` → is it the entity `iphone 15 pro` followed by `256gb` and `case`? Or `iphone` + `15 pro` + `256gb` + `case`?

This is **query segmentation** — grouping contiguous tokens into semantic phrases.

### Approaches

**Statistical / pointwise mutual information.** For pairs of adjacent tokens, compute `PMI = log P(a, b) / (P(a) × P(b))`. High PMI means they co-occur more than chance — likely a phrase. Works surprisingly well; deployed at many places.

**Named entity recognition (NER).** Classify each token (or span) into a type: BRAND, MODEL, PRODUCT_TYPE, COLOR, SIZE, etc. Uses:
- **Rule-based + dictionaries.** Brand list, model list, color list; match via finite-state machines. Fast and debuggable. Covers 80% of traffic.
- **Sequence-labeling models.** BiLSTM + CRF (classical, 2015) or BERT-based token classifiers (current). Fine-tuned on hand-labeled query data. Covers the tail that dictionaries miss.
- **Joint NER + segmentation.** Output both span boundaries and entity types in one model.

### Models in production

Modern production systems typically run a **small transformer (DistilBERT, MiniLM, or a 4-layer in-house model)** trained for sequence labeling on query data. Input: tokens. Output: per-token tag like `B-BRAND`, `I-BRAND`, `B-MODEL`, `I-MODEL`, `O` (other), following the BIO tagging scheme (Begin, Inside, Outside).

Model size: 20–50 M parameters, INT8 quantized. CPU inference: 2–5 ms on a batch of 5–15 query tokens.

**Entity-type vocabulary (MegaMart-like):**
- BRAND
- MODEL / PRODUCT
- PRODUCT_TYPE (shoes, phone, watch)
- COLOR
- SIZE
- MATERIAL
- CONDITION (new, used, refurbished)
- GENDER
- AGE_GROUP
- STORAGE_CAPACITY
- SCREEN_SIZE
- RAM
- YEAR
- NUMBER (generic)
- PLATFORM (ps5, xbox, switch)

50–200 entity types is typical; highly category-dependent.

### Training data

Hand-labeled query datasets (expensive; 10K–100K queries labeled by an annotation team) plus **weak supervision** (use catalog attribute fields to auto-label queries that match). Active learning surfaces uncertain cases for review.

---

## 3.6 Stage 4 — Intent classification

What is the user trying to do?

### The taxonomy

Classic information-retrieval taxonomy (Broder, 2002):
- **Navigational:** user has a specific site / product in mind. `amazon.com`, `iphone 15 pro official apple`.
- **Informational:** user wants to learn. `how to clean airpods`.
- **Transactional:** user intends to buy / act. `buy iphone 15 pro 256gb`.

For e-commerce specifically, a richer taxonomy:
- **Specific product:** `iphone 15 pro 256gb` — a specific SKU or tight product cluster.
- **Browse category:** `running shoes` — broad intent, open to many products.
- **Accessory-for:** `iphone 15 case` — product type + anchor product.
- **Replacement-part:** `bmw e46 cabin filter`.
- **Gift:** `gift for dad birthday` — very different intent; different retrieval strategy.
- **Deal / sale:** `cheapest airpods`, `airpods under 100`.
- **Condition-specific:** `used vinyl records`, `refurbished macbook`.

### Models

Usually a **small feed-forward or shallow transformer** taking tokens + embeddings + entity tags from stage 3 → multi-class softmax. Runs in ~1–2 ms.

Training: click-through-derived labels (queries that led to a specific product → specific-product intent; queries that led to many different products → browse intent).

### Why this matters downstream

- Retrieval expansion: a browse query allows more aggressive synonym expansion; a specific-product query tightens.
- Ranking weights: transactional queries upweight price; informational queries may not be served ads aggressively.
- UI hints: the SERP can show different affordances (compare, similar products, gift wrap option).

---

## 3.7 Stage 5 — Category prediction

Which of MegaMart's ~20,000 leaf categories does this query target?

### Why it's hard

- Categories overlap. `iphone case` could go into Cases & Covers (primary) or Cell Phones (incorrect). Both contain matching listings.
- Multi-intent queries. `basketball shoes gift` spans categories.
- Rare categories. The long tail has thousands of categories with few queries each; learning from them is data-sparse.
- Hierarchical. Categories form a tree (top → subcategory → leaf); a prediction at the wrong level is a wrong prediction.

### Models

**Gradient-boosted tree over token features.** Classic baseline. Input: TF-IDF sparse features over tokens, plus query-log co-click category frequencies. Output: per-category scores. Fast, interpretable.

**Neural multi-label classifier.** A small transformer encoder → MLP head with ~20K outputs (one per leaf category). Outputs a probability distribution. Trained on `(query, clicked-listing-category)` pairs.

**Hierarchical classifier.** Predict top-level category first (~30 classes), then subcategory given top, then leaf given subcategory. Each stage smaller; cumulative accuracy better on rare categories.

### The critical output

**Don't emit a single category — emit a probability distribution over top 3–5 categories.** Retrieval consumes the distribution; if the model is confident (top-1 > 0.85), retrieval boosts that category's listings. If it's uncertain (top-1 = 0.4, top-2 = 0.35), retrieval broadcasts across multiple categories.

Passing an argmax is brittle — one misprediction cascades. Passing a distribution is robust.

---

## 3.8 Stage 6 — Attribute extraction

Given entity tags (stage 3) and category (stage 5), extract structured attributes:

- `iphone 15 pro 256gb` → `{brand: Apple, model: iPhone 15 Pro, storage: 256GB, category: Cell Phones}`
- `nike air max size 10` → `{brand: Nike, model: Air Max, size: 10, category: Athletic Shoes, gender: mens}` (gender inferred from size "10" with no "W" suffix in US sizing)

### Approaches

Hybrid:
- **Lookup tables** for known attributes per category (brand list, color list, size formats).
- **Regex patterns** for structured attributes (storage sizes like `256GB`, screen sizes like `13"`, RAM like `16GB RAM`).
- **Neural attribute classifier** for ambiguous cases.

Output consumed by:
- Retrieval filters: include attribute match in scoring (`brand=Apple` boost).
- Facet generation: drive the UI facet panel.
- Ranking features: attribute-match features for the ranker.

### Tricky cases

- **Size 10.** In shoes: US men's. In dresses: US women's. Category-dependent.
- **Color "black".** Exact match? Or `jet black`, `matte black`, `midnight`? Synonyms matter.
- **Capacity "1T".** 1 TB or 1 T? Context determines.
- **Model "4".** `iPhone 4`, `Jordan 4`, `PS4`, `Nintendo Switch Sports game 4`. Needs surrounding context.

Attribute extraction is one of the **most maintenance-heavy** parts of query understanding — thousands of category-specific rules and models that drift when the catalog changes.

---

## 3.9 Stage 7 — Query expansion

Add related forms of tokens so retrieval matches more broadly.

### Types of expansion

- **Synonyms.** `tv ↔ television`, `couch ↔ sofa`, `cellphone ↔ mobile phone`.
- **Translations / transliterations.** `nike` matches both Latin and Cyrillic renderings on a multilingual site.
- **Stem variants.** `running`, `runner`, `run`.
- **Acronym / full-form.** `gpu ↔ graphics card`, `hdd ↔ hard drive`.
- **Brand alternate spellings.** `mercedes benz ↔ mercedes-benz ↔ mercedes`.
- **Misspell forgiveness.** Not re-correcting at this stage (spell correction did that) but allowing for user-typed variants the catalog titles have.

### Data sources

- **Curated.** Human-maintained synonym lists. High precision, low recall, slow to update.
- **Mined from query logs.** Click-through behavior: if users type `sofa` and click listings with `couch` in the title, that's evidence. Statistical validation.
- **Embedding-based.** Query embedding nearest neighbors in a learned semantic space. Recent: high recall, noisy precision; requires thresholding.
- **Knowledge-base driven.** Structured sources like Wikipedia, Wikidata, MegaMart's own Product ID catalog provide canonical aliases.

### Controls

Expansion is a **precision-vs-recall knob**. Aggressive expansion → more candidates but more noise. Tight expansion → higher precision but lower recall.

Tune per-query-segment:
- Tail queries (rare, unseen) benefit from aggressive expansion; recall is the bottleneck.
- Head queries (popular, well-covered) benefit from tight expansion; precision is the bottleneck.

### Where expansion is applied

Apply to the **query**, not the **documents**. Expanding documents during indexing bloats the index 5–10×. Expanding the query costs only the per-query lookup.

---

## 3.10 Stage 8 — Query embedding

Produce a dense vector (768-d typical) representing the query's meaning for dense retrieval.

### The model

Usually a **two-tower encoder's query-side tower** — a transformer (BERT-small, MiniLM, or in-house distillation) fine-tuned with contrastive loss on `(query, clicked-listing)` pairs.

Variant: **shared encoder for query and document** (a single bi-encoder, different input tokens). Simpler; sometimes better when query and document distributions are similar.

### Training objective

Standard: **contrastive loss with in-batch negatives plus hard negatives.**

- For each `(query, positive-listing)` pair in a batch, treat other batch listings as negatives.
- Add **hard negatives** — listings that were shown for this query but not clicked, especially those ranked higher than the clicked one (stronger negative signal).
- Optimize: make `cosine(query, positive) > cosine(query, negative)` with margin.

### Architectures

- **Sentence-BERT (Reimers & Gurevych, 2019).** The foundational paper for pooled BERT embeddings. Good baseline.
- **MiniLM (Microsoft).** Distilled, smaller, faster. Popular for latency-sensitive deployments.
- **E5 (Microsoft, 2022).** Trained on contrastive web-scale data; strong off-the-shelf performance.
- **BGE (BAAI, 2023).** Chinese + English; top of MTEB leaderboard as of 2024.
- **In-house fine-tuned.** Starting from E5 or BGE and fine-tuning on domain query-click data is the default production recipe.

### Latency

- 768-d transformer encoder on CPU: 3–10 ms per query.
- On GPU: <1 ms (but GPU for query encoding is overkill).
- ONNX Runtime or TensorRT INT8 quantization: CPU latency < 3 ms.

### Cache

Embedding the same query twice is wasted work. Cache by `hash(corrected_query_string)` with TTL of hours. Hit rates for head queries: 70–90%. Effective average encoding cost: < 1 ms when amortized.

---

## 3.11 Stage 9 — Query performance prediction (optional)

Sometimes called **pre-retrieval prediction**: given only the query, predict how well retrieval will do.

Useful signals:
- **Clarity.** How concentrated is the query's term distribution? A query with one distinctive term is clearer than one with many common terms.
- **Specificity.** Average IDF of query terms.
- **Coverage.** How many documents in the catalog match at least one term?
- **Ambiguity.** How many distinct categories does the query map to?

Output: expected recall, expected NDCG, suggested expansion aggressiveness.

Downstream uses:
- **Hard queries get broader retrieval** (more candidates, more expansion, ANN weight increased).
- **Uncertain queries get UI cues** ("did you mean…?", clarifying facets).
- **Analytics:** segment metric reporting by query hardness.

Not universally deployed; useful at scale.

---

## 3.12 Zero-result handling

A query that returns no candidates is a terrible UX. Every modern search system has multi-stage fallback.

**Cascade:**
1. Original query → retrieval.
2. If < threshold candidates: relax spell-correction strictness (accept edit-distance-2 corrections).
3. If still too few: drop attribute filters the user didn't explicitly provide (e.g., drop the `new` condition filter that was auto-applied from intent).
4. If still too few: expand synonyms more aggressively.
5. If still too few: broaden category (collapse subcategory → category).
6. If still too few: semantic retrieval only (drop lexical match).
7. If nothing: return "no results" UI with suggested queries and category browse.

Each fallback step logged so you can measure where queries land. Goal: zero-result rate < 0.5% at the end of the cascade.

---

## 3.13 Models summary — what's used where

| Stage | Model class | Typical size | Latency | Refresh cadence |
|-------|------------|--------------|---------|-----------------|
| Language detection | fastText classifier | ~400K params | 100 µs | Quarterly |
| Tokenization | Rule-based + per-language models | n/a | 500 µs | Rarely |
| Spell correction | SymSpell + GBDT reranker + small transformer fallback | 5M + dictionary | 3–5 ms | Monthly; continuously on click data |
| Entity recognition | DistilBERT / MiniLM sequence tagger | 25–50 M params | 2–4 ms | Monthly |
| Intent classifier | Shallow transformer or FFN | 5–20 M params | 1–2 ms | Monthly |
| Category prediction | Hierarchical neural or GBDT | 50–100 M params | 2–4 ms | Weekly (catalog changes) |
| Attribute extraction | Rules + neural postprocess | n/a + 10 M | 1 ms | Weekly, heavy maintenance |
| Synonym / expansion | Lookup tables; embedding-based discovery offline | n/a | < 1 ms | Continuous (mined daily) |
| Query embedding | Two-tower encoder (BERT-family) | 20–100 M params | 3–5 ms CPU | Weekly fine-tune |

---

## 3.14 Evaluation — how do you know your query understanding is good?

Each stage has its own metrics.

### Offline metrics

- **Spell correction:** precision / recall on a hand-labeled set of `(typed, correct)` pairs. Target > 95% P and > 90% R on head traffic.
- **Entity recognition:** per-entity-type F1 on labeled queries. Target > 0.85 on top types (BRAND, MODEL).
- **Category prediction:** top-1 and top-3 accuracy on click-derived labels (the category of the clicked listing). Target top-1 > 70%, top-3 > 90%.
- **Intent classification:** accuracy on labeled set.
- **Query embedding:** retrieval quality (recall@K) against a held-out click set.

### Online metrics

The single best measure is **end-to-end impact on search quality metrics** (NDCG@10, click-through on position 1, zero-result rate, query reformulation rate). Isolate a query-understanding change via an A/B that only changes one stage at a time.

Also track:
- **Correction application rate** for spell (how often corrections fire).
- **Correction acceptance rate** (when we show "did you mean", click-through on correction).
- **Zero-result rate per cascade level.**
- **Query reformulation rate** (users typing a second query within 30s of the first — failure signal).

---

## 3.15 Common failure modes to know

- **Over-correction of brand names.** `Macbook` silently lowercased + "corrected" to `mac book` → match breaks. Preserve proper nouns.
- **Under-segmentation.** `iphone 15 pro` treated as three independent tokens; retrieval returns listings with just `iphone` in title → noise. Entity recognition must link the span.
- **Category confidence miscalibration.** Model says 0.9 confidence on the wrong category; downstream trusts it and over-boosts; query quality collapses. Calibrate category confidence daily.
- **Synonym explosion.** Aggressive expansion introduces noise; precision falls even while recall rises. Tune per segment.
- **Zero-result cascade failure.** A query that should have returned something falls off all fallbacks. Usually a rare attribute + rare brand combination. Alert on zero-result rate; investigate long-tail.
- **Language-detection bias.** Minority-language queries routed to the majority-language pipeline → garbage tokenization. Check language detection accuracy on minority traffic.
- **Model staleness.** New brand launched ("Humane AI Pin"), entity recognition has never seen it. Hot fixing: add to dictionary; queue retraining.

---

## 3.16 Summary — what to remember

- Query understanding is a pipeline of 7–9 stages, each transforming an enriched query object.
- Total latency budget ~15–25 ms P95; individual stages range from < 1 ms (lookup) to ~5 ms (neural models).
- Spell correction catches ~10% of queries; fixing them is the single highest-ROI piece of infrastructure.
- Emit distributions, not argmaxes — category prediction, intent, etc., should be uncertainty-aware so downstream can route appropriately.
- Zero-result cascade is mandatory; without it, rare queries fail silently.
- Models are small (< 100M params each); CPU inference; ensemble-of-small-models beats one-big-model when latency matters.
- Evaluation is per-stage *and* end-to-end; a per-stage win can hurt the overall pipeline if the outputs mislead downstream.
- Most of the engineering effort in production is **maintenance**: new brands, new attribute types, new category taxonomy changes, new synonyms mined from yesterday's logs.
