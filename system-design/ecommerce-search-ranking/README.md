# MegaMart Search Ranking — Master Guide to Search & Ranking at Scale

This folder is a two-lens document:

**Learning lens.** A ground-up tour of how production search works at MegaMart / Amazon / Google Shopping scale. Query understanding, retrieval, ranking, the machine-learning platform, experimentation, data pipelines, reliability — how each piece is built, what models are used, how the numbers are derived, how the trade-offs land.

**Interview lens.** The same material, organized to carry you through a 60-minute Staff Engineer system-design interview on search ranking. Every number is derivable on a whiteboard; every architectural choice has a one-sentence justification.

Numbers in this corpus are not invented. They are derived from first-principles hardware limits, operational constraints, and observed production practice. When you read "1.5 KB per listing on disk" or "L2 ranker takes ~10 µs per candidate," the working math is in `00-foundations-and-glossary.md` §0.4.

---

## Start here

- **If you are new to search / ranking systems:** read `00-foundations-and-glossary.md` first. It defines every acronym, shows how every quoted number is derived, and builds the mental model before the files dive into specifics.
- **If you are interview-prepping:** skim `00`, then read files 01 → 02 → 04 → 05 → 06 → 07 → 12 in that order. Use `03` and `11` as deep-dive references when you need to reason about query understanding or alternative model choices.
- **If you want the full map from any angle:** files are ordered so reading top-to-bottom (00 → 12) compounds. Each file lists its prerequisites and links to deeper material.

---

## File map

| # | File | What it covers |
|---|------|----------------|
| 00 | [00-foundations-and-glossary.md](00-foundations-and-glossary.md) | Mental model, full acronym glossary, derivation patterns, reference numbers to memorize, canonical reading list |
| 01 | [01-problem-framing.md](01-problem-framing.md) | Requirements, scale math with every number derived, SLOs, success metrics, non-goals |
| 02 | [02-high-level-architecture.md](02-high-level-architecture.md) | End-to-end topology, per-layer latency budgets derived from work per stage, request and write paths |
| 03 | [03-query-understanding.md](03-query-understanding.md) | Tokenization, spell correction, entity recognition, intent, category prediction, attribute extraction, expansion, query embedding — the full flow from raw string to enriched query |
| 04 | [04-retrieval-candidate-generation.md](04-retrieval-candidate-generation.md) | Inverted-index lexical (BM25F), dense vector (two-tower + HNSW), behavioral retrieval; fusion, freshness, recall measurement |
| 05 | [05-ranking-ml-model.md](05-ranking-ml-model.md) | Composite utility, L2 LightGBM / LambdaMART, L3 multi-task deep neural network, calibration, multi-objective trade-offs, cold start |
| 06 | [06-ml-platform-versioning.md](06-ml-platform-versioning.md) | Model registry, feature store with train-serve parity, schema evolution, shadow → canary → ramp rollouts, reproducibility |
| 07 | [07-experimentation.md](07-experimentation.md) | A/B testing, CUPED variance reduction, interleaving, marketplace interference, sequential testing, long-term holdouts |
| 08 | [08-data-logging-pipeline.md](08-data-logging-pipeline.md) | Event schema, clickstream integrity, label generation, position-bias correction, counterfactual evaluation |
| 09 | [09-scalability-reliability.md](09-scalability-reliability.md) | Latency budget, fan-out tail management, graceful degradation, capacity math, incident catalog |
| 10 | [10-tradeoffs-and-deep-dives.md](10-tradeoffs-and-deep-dives.md) | Deep-dive case studies: exploration budget, feature leakage diagnosis, offline/online disagreement, 10× scale growth |
| 11 | [11-models-landscape.md](11-models-landscape.md) | Comprehensive model survey — retrieval (lexical → learned sparse → dense → hybrid), ranking (GBDT family → DLRM/DIN/DCN → rerankers), query understanding, embeddings, alternatives, when each wins |
| 12 | [12-mock-interview-flow.md](12-mock-interview-flow.md) | 60-minute interview script with grading rubric and self-practice loop |

---

## What MegaMart's search actually is (learning-mode framing)

Before the architecture, the concept.

An e-commerce search system converts a 20-character string typed by a buyer into a ranked page of (up to) 48 listings, in under 400 ms of total user-perceived latency, chosen from 500 million candidates, optimized not just for "relevance" but for the dollar value of the subsequent purchase.

That's a lot of moving parts. The way the system stays tractable is a layered decomposition:

- **Query understanding** — a pipeline of 7–9 small models (spell correction, entity recognition, category predictor, query embedder, etc.) that transforms the raw string into a structured query object in ~20 ms. File 03.
- **Retrieval** — a recall-oriented stage that looks at 500 million listings and picks ~1000 candidates in ~40 ms. Uses an inverted index (lexical matching via BM25F) and a dense-vector index (semantic matching via HNSW), fused with Reciprocal Rank Fusion. Also applies hard filters as bitsets — legal, inventory, ships-to, buyer facets, adult-content. File 04.
- **Ranking** — a precision-oriented two-stage cascade. A lightweight gradient-boosted model (LightGBM LambdaMART) scores *all 1000* candidates; the top 500 by L2 score are forwarded to a heavy multi-task deep neural network (DLRM-style trunk + transformer over user history), which scores *all 500*. Both rankers produce calibrated scores; nothing is filtered out, the downstream cache holds the full 1000 with two quality tiers. File 05.
- **Re-rank** — applies diversity (Maximal Marginal Relevance), seller-diversity caps, session stickiness, and soft-policy down-weights to the 500 L3-scored items. Does NOT run legal/inventory filters — those already happened at retrieval.
- **Page composer** — per-page slice of the re-ranked 500 plus promoted-ad injection at designated slots. Distinct from re-rank.

Around this request-path pipeline, four permanent planes operate:

- **ML platform and model registry** (file 06) — versioning, releases, the reproducibility contract.
- **Experimentation** (file 07) — how we know a change is actually better.
- **Data logging and labels** (file 08) — the feedback loop that trains tomorrow's model.
- **Scalability and reliability** (file 09) — how this survives real incidents.

The last two files (10 and 11) are deeper dives: case studies for hard edge cases, and a full model-landscape reference explaining every model family we considered and why we picked what we picked.

---

## Canonical learning questions to hold as you read

1. **Why do we split retrieval from ranking?** (Answer: economics. 500M × any ML model = blows the latency budget. File 02 §2.2.)
2. **Why is retrieval ceiling-bounded?** (Answer: if the right listing isn't in the top 1000, no ranker can surface it. File 04 §4.7.)
3. **Why don't we just use BM25?** (Answer: semantic queries and attribute implications. File 04 §4.2.)
4. **Why not just dense retrieval?** (Answer: exact identifiers and rare tokens are dense-model blind spots. File 04 §4.2.)
5. **Why is calibration a first-class concern, not a metric?** (Answer: downstream utility functions, ad blending, and policy rules treat ranker scores as probabilities. Misscalibration silently breaks them. File 05 §5.5.)
6. **Why is marketplace interference a special problem in A/B testing?** (Answer: buyers and sellers interact through shared inventory. File 07 §7.6.)
7. **Why does position bias correction need a randomization experiment?** (Answer: propensities can't be assumed; must be measured. File 08 §8.5.)

Good answers to these seven are what separate someone who has read about search from someone who has operated search.

---

## If you take only three things

1. Every number has a derivation. See `00-foundations-and-glossary.md` §0.4. If you can't derive your numbers, you don't understand the system.
2. Query understanding, retrieval, and ranking are three distinct problems with distinct models, metrics, and failure modes. Treat them separately.
3. The machine-learning platform (model registry, feature store, experimentation) is not a supporting cast — it *is* what lets the ranking team ship weekly without taking the site down. Read files 06 and 07 even if they feel less exciting than the models.
