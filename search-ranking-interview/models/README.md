# Models — Deep Dives

Per-model deep dives, in priority order for the MegaMart Search Ranking interview. Each file covers: the mental picture, the math, numpy-from-scratch where feasible (to demonstrate understanding), production library usage, feature engineering specifics, interview-ready probes, and where the model fits in the ranking stack.

For the **landscape view** (which model when, families compared), see [`../10-ml-models-for-ranking.md`](../10-ml-models-for-ranking.md). For **how to discuss models in the actual interview**, see [`../09-ml-implementation-format-update.md`](../09-ml-implementation-format-update.md). Those two files are the *map*; this folder is the *terrain*.

---

## Reading order

If you only have a few hours:
- `01-decision-trees.md` (foundation — every tree-based model builds on this)
- `02-gradient-boosted-trees.md` (the algorithm family)
- `03-xgboost.md` (the production default)
- `05-lambdamart.md` (the ranking-specific variant)
- `10-two-tower.md` (retrieval)

If you have a day:
- The above + `04-lightgbm.md`, `06-logistic-regression.md`, `08-mlp-and-dnn.md`

Full coverage:
- All 12 files in numerical order.

---

## Contents

| # | File | Family | Critical for ranking? |
|---|------|--------|------------------------|
| 01 | [`01-decision-trees.md`](01-decision-trees.md) | Tree | Foundation; understand to understand GBMs |
| 02 | [`02-gradient-boosted-trees.md`](02-gradient-boosted-trees.md) | Tree ensemble | The algorithm — must know |
| 03 | [`03-xgboost.md`](03-xgboost.md) | Tree ensemble | **The production default** |
| 04 | [`04-lightgbm.md`](04-lightgbm.md) | Tree ensemble | Common at scale |
| 05 | [`05-lambdamart.md`](05-lambdamart.md) | Tree (ranking) | **The ranking model** |
| 06 | [`06-logistic-regression.md`](06-logistic-regression.md) | Linear | Baseline |
| 07 | [`07-factorization-machines.md`](07-factorization-machines.md) | Linear+interactions | Historical; foundation for DeepFM |
| 08 | [`08-mlp-and-dnn.md`](08-mlp-and-dnn.md) | Neural | Foundation for neural rankers |
| 09 | [`09-dcn-and-deepfm.md`](09-dcn-and-deepfm.md) | Neural | Modern neural ranker |
| 10 | [`10-two-tower.md`](10-two-tower.md) | Neural (retrieval) | **The retrieval workhorse** |
| 11 | [`11-bert-and-cross-encoders.md`](11-bert-and-cross-encoders.md) | Transformer | Re-ranking; semantic |
| 12 | [`12-random-forest-and-others.md`](12-random-forest-and-others.md) | Tree (bagging) | For context vs GBMs |

---

## How each file is structured

Same shape per model:

1. **The 60-second mental picture** — what's happening, visualized.
2. **The math (intuition + key equations)**.
3. **From-scratch implementation** (numpy where it illuminates; pseudo-code where math gets heavy).
4. **Production library usage** (sklearn, XGBoost, LightGBM, PyTorch).
5. **Feature engineering** — what features work, what preprocessing matters.
6. **Hyperparameters that matter** — what to tune, what to leave alone.
7. **Strengths and weaknesses**.
8. **Where it fits in the search ranking stack**.
9. **Interview probes with detailed answers**.
10. **Common pitfalls**.
11. **Interview-ready checklist**.

The from-scratch implementations are *teaching*, not production. They illustrate the algorithm; you'd never ship them. The production library section shows what you'd actually run.

---

## Reading these for interview prep

Per the [revised ML round format](../09-ml-implementation-format-update.md), the round is *discussion-heavy*. So:

- **Skim each file for the mental picture and key intuitions.**
- **Internalize the "interview probes" sections** — these are likely conversation topics.
- **Don't memorize the code** — understand it.
- **Practice explaining each model in 60 seconds.**

The numpy implementations are study aids — implementing once helps you remember. You won't be asked to write LambdaMART from scratch in the interview.

---

**Start here:** [`01-decision-trees.md`](01-decision-trees.md).
