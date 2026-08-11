# 09 — ML Implementation Round: Format Update

> **HR clarification (received after initial prep):**
>
> *"You can expect a discussion around common situations engineers face when working with ML systems. For example, how to approach a problem, choose techniques, or reason about implementation decisions. There may also be a small code snippet that you'll review and discuss."*
>
> *"You might be asked to write a bit of Python, but this is not a traditional coding interview — we're not evaluating strict syntax or complex data structures. It's more about your thought process and how you approach implementation."*

This significantly shifts the round from what was originally documented. This file is the **updated framework** for the round. Read this *before* [`03-ml-implementation-prep.md`](03-ml-implementation-prep.md) and [`04-ml-question-bank.md`](04-ml-question-bank.md) — those are still useful as content reference, but the *format* described there is too coding-heavy.

---

## What the round actually is now

Decoded from HR's wording:

| HR phrase | What it means |
|-----------|---------------|
| "Discussion around common situations" | Open conversation; you don't drive — you respond and elaborate |
| "How to approach a problem" | They'll pose a scenario; you reason aloud about how you'd start |
| "Choose techniques" | Comparing alternatives — pointwise vs pairwise, batch vs online, this model vs that |
| "Reason about implementation decisions" | Trade-offs, especially around production constraints |
| "Small code snippet to review and discuss" | Code critique — like a PR review, applied to ML code |
| "Bit of Python" | Maybe sketch a function or modify a snippet — not implement-from-scratch |
| "Not traditional coding" | They're not timing you on speed-of-typing |
| "Thought process and how you approach implementation" | Senior signal: how you *think*, not whether you can write `model.fit(X, y)` from memory |

The round is closer to **a senior code review meeting** than a leetcode round. It's also similar in shape to **MediBook's feature-building interview** (see [`../python/feature-building-interview/`](../python/feature-building-interview/) — the code critique patterns there transfer well).

---

## What gets evaluated

The brief lays out four implicit axes:

### 1. **How you approach problems** (the biggest one)

When asked "how would you handle X?" — the ideal response:
- Restate to confirm understanding.
- Ask 1-2 clarifying questions.
- Outline a plan in plain language.
- Walk through the plan, naming choices.
- Voice trade-offs at decision points.
- Leave room for them to redirect.

Not ideal: jumping to code; one-shot answers; rigid "here's the algorithm" responses.

### 2. **Technique choice**

When asked "which model would you use?" — show:
- A small set of candidates (2-4).
- Criteria for choosing (data size, label type, latency, interpretability).
- A recommendation with rationale.
- What you'd measure to validate.

Not ideal: "Always XGBoost." or "Probably a transformer." Generic answers without reasoning.

### 3. **Reasoning about implementation**

The "implementation" they care about isn't typing code — it's:
- Where features live.
- How the model gets retrained.
- Online/offline parity.
- Monitoring and rollback.
- Computational cost.
- Failure modes.

Show that you've thought about *production*, not just *prototype*.

### 4. **Code review**

For a snippet they show you:
- Read it once silently.
- Identify the high-level concerns first (design, structure, correctness).
- Then the smaller issues (style, micro-optimization).
- Propose specific fixes, not vague "this is bad."
- Engage with the *intent* — what was the author trying to do, and how can it be improved?

---

## Discussion patterns for common scenarios

MegaMart's ML engineers face certain situations every week. Expect these as discussion prompts. For each: a framework for engaging.

### Scenario 1: "We're seeing a CTR drop in production. How would you investigate?"

**Framework — diagnose layer by layer:**

1. **Confirm the symptom**: Is the drop real or measurement-issue? Logging working? Date filter correct? Confidence interval crossing zero?

2. **Stage 1 — Data side**: Is the feature pipeline healthy? Did a data source change? Schema drift? Missing partition? Late data?

3. **Stage 2 — Model side**: Did the model just rotate? Was a new version deployed? Is online inference consistent with offline (parity check)?

4. **Stage 3 — Population side**: Did traffic mix change? New geography rollout? Different device distribution? Holiday/seasonal effect?

5. **Stage 4 — Downstream side**: Did the UI change? New layout that affects click behavior? A/B test bleeding into control?

The narrative:
> *"The first thing I'd want is to confirm the drop is real. Plot CTR with confidence intervals — if the CI crosses the historical mean, it might be noise. If real, I'd cut by date, geography, device, and query type to localize. Then by which layer in the stack — data, model, population, or UX — has changed. Each has its own debug path."*

This shows: structured thinking, awareness of failure modes, knowing what data to look at.

### Scenario 2: "How would you approach building a new feature for ranking?"

**Framework — feature lifecycle:**

1. **Hypothesis**: What signal is this feature capturing? What's the theoretical reason it should help?

2. **Computability**: Can we compute it offline (training)? Online (serving)? At what latency cost?

3. **Coverage**: For what fraction of (query, item) pairs is it defined? What's the fallback for the missing case?

4. **Distribution**: What does the histogram look like? Outliers? Skew?

5. **Correlation with target**: Single-feature AUC against clicks. Is there signal at all?

6. **Independence**: Is it correlated with existing features? Adding a redundant feature is wasted complexity.

7. **Online/offline parity**: Can we guarantee the same value computed at training time and serving time?

8. **Cost**: What's the storage and compute cost over the full traffic? Do we save it back to the feature store, or compute on demand?

9. **A/B test**: Hypothesis, primary metric, sample size, expected lift.

The narrative:
> *"Before writing any code, I'd want to articulate what signal this feature captures and why it should improve ranking. Then I'd check coverage and distribution — if half the rows are null, the model can't use it well. Then offline — does it improve NDCG@10 in a holdout backtest? If yes, ship it via A/B test with click-through as primary and conversion as guardrail."*

### Scenario 3: "We have two ranking models. How would you decide which to ship?"

**Framework:**

1. **Offline**: NDCG@10 (or whatever the team's primary). Bootstrap CI on the difference. Per-segment breakdown (head queries vs tail; new vs returning users).

2. **Cost / latency**: Inference time, model size, training cost. Constraints?

3. **A/B test**: Primary metric (CTR or conversion); guardrails (latency, error rate). Power analysis: how many days to read 1% lift?

4. **Long-tail effects**: Watch 30-day retention. A model that wins on click can lose on satisfaction.

5. **Failure mode**: How does each model degrade? One might fail on cold-start; the other on rare queries.

6. **Rollback**: How fast can we revert if something goes wrong?

The narrative:
> *"Offline NDCG is necessary but not sufficient — models can over-fit to historical click data. The decision happens in A/B testing. I'd want primary metric directional, guardrails healthy, and a plan to monitor 30-day post-launch for any retention shift. The rollout cadence — 1% → 10% → 50% → 100% — protects against surprises."*

### Scenario 4: "How do you decide between a tree-based model and a neural model for ranking?"

**Framework — tree vs DNN:**

| Dimension | Trees (XGBoost / LightGBM) | DNN |
|-----------|---------------------------|-----|
| Tabular features | Excellent default | Often comparable or worse |
| High-cardinality categoricals | OK with target encoding | Strong (embeddings) |
| Text / image features | Need pre-processing | Native via embeddings |
| Sample efficiency | Strong on small data | Needs lots of data |
| Interpretability | SHAP works well | Harder |
| Inference latency | Fast | Variable; often slower |
| Training infrastructure | Mature, single-machine | GPU / distributed |
| Online updates | Hard | Possible (online learning) |

**The recommendation pattern:**

> *"For the typical ranking problem with mostly tabular features and tens of millions of training rows, my default is XGBoost or LightGBM with `rank:ndcg` objective. They train fast, serve fast, are interpretable, and are competitive in offline metrics. I'd reach for a DNN when I have high-cardinality features that benefit from embeddings — long-tail items, query embeddings — or when I want to share a backbone across multiple ranking tasks. The trade-off is more infrastructure and longer training cycles."*

This shows: knowledge of both worlds, principled choice, awareness of operational cost.

### Scenario 5: "How would you handle position bias in click data?"

**Framework — three approaches:**

1. **Position as a feature**: Include position in training; at inference, use a fixed "expected position" or position-1 to score. Cheap, partially effective.

2. **Position-corrected CTR features**: Compute CTR / expected_CTR_at_position. Pre-aggregate offline. Used as input feature.

3. **Inverse Propensity Weighting (IPW)**: Train with weights = 1/p(click | position). Theoretical foundation in causal inference; harder to implement.

The narrative:
> *"The cheapest approach is treating position as a feature; at inference time, predict at position 1 to get a 'how attractive is this item' signal. The next step up is computing position-corrected features offline. The most principled is IPW — but the propensity estimation has its own challenges. I'd start with feature-level approaches and reach for IPW only if simpler methods plateau."*

### Scenario 6: "How would you debug a model that performs well offline but poorly online?"

**Framework — the parity playbook:**

1. **Same input, same output?** Pick a few real serving requests. Reproduce them in the offline pipeline. Same prediction?

2. **Feature parity**: Is the feature pipeline identical online and offline? Common bugs: timezone, units (seconds vs ms), null handling, missing-value imputation.

3. **Time-of-day effects**: Maybe offline metrics are aggregated; online has time-of-day bias.

4. **Distribution shift**: Are the inputs at serving time distributed differently than training data? Plot histograms.

5. **Latency**: Is some component degrading under serving load that's fine offline?

The narrative:
> *"This is one of the most common ML system bugs. The first thing I'd check is feature parity — for a sample of serving requests, recompute the features offline and verify they match. Most often the bug is at the feature level — wrong units, different aggregation window, missing-value handling. If features match, then I'd look at distribution shift between training data and live traffic."*

### Scenario 7: "How would you reduce inference latency for a slow ranker?"

**Framework — the latency ladder:**

1. **Reduce candidates**: Two-stage ranking. Cheap retriever cuts to top-1000; expensive ranker scores those.

2. **Smaller model**: Distill a small model from the big one. 80% of the quality at 20% of the cost.

3. **Quantization**: int8 or fp16 instead of fp32. Often 2-4× speedup with minimal accuracy loss.

4. **Caching**: Pre-compute features for common queries. Cache full scores for navigational queries.

5. **Batch optimization**: Vectorize feature lookups; serve multiple candidates in one model call.

6. **Hardware**: GPU inference, dedicated CPUs, faster instances.

The narrative:
> *"I'd start by profiling — where does the time actually go? Often, 80% is in feature computation, not the model. Two-stage ranking with a cheap retriever is the biggest single win. Distillation and quantization stack on top. Hardware changes are last resort because they don't address the root cost."*

---

## Code review patterns for ML snippets

### What to look for in ML code

A pyramid of concerns, top-down:

#### 1. **Correctness** (the highest priority)
- Does the code do what the comment / function name claims?
- Are off-by-one errors hiding (window sizes, top-K)?
- Is train/test contamination possible?
- Are null/missing values handled?
- Are there silent type coercions that could change semantics?

#### 2. **ML-specific design**
- Is the train/test split appropriate (e.g., GroupShuffleSplit for queries)?
- Is the evaluation metric appropriate for the task?
- Are loss function and metric aligned?
- Is feature normalization consistent between train and inference?
- Is there leakage from future data?

#### 3. **Performance**
- Are loops over DataFrame rows hidden in `.apply()` or `.iterrows()`?
- Is data loaded into memory that should stream?
- Could vectorization replace iteration?
- For training: is this batchable / parallelizable?

#### 4. **Production readiness**
- Are random seeds set for reproducibility?
- Are hyperparameters externalized (not magic numbers)?
- Is there error handling for known failure modes?
- Is the model output bounded / sane?

#### 5. **Code quality**
- Is naming meaningful?
- Are functions small and testable?
- Are types annotated where useful?
- Is there premature abstraction or under-abstraction?

### A worked example: critiquing an ML snippet

Here's a snippet that might come up in interview. Try to spot the issues before reading the critique.

```python
import pandas as pd
import numpy as np
from sklearn.model_selection import train_test_split
import xgboost as xgb

df = pd.read_csv("clicks.csv")

# Engineer features
df["ctr"] = df.groupby("item_id")["clicked"].transform("mean")
df["query_item_ctr"] = df.groupby(["query", "item_id"])["clicked"].transform("mean")

# Train test split
X = df[["ctr", "query_item_ctr", "position"]]
y = df["clicked"]
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

# Train
model = xgb.XGBClassifier()
model.fit(X_train, y_train)

# Evaluate
preds = model.predict_proba(X_test)[:, 1]
print(f"AUC: {(preds > 0.5).astype(int).mean()}")
```

Take a moment. What's wrong here?

---

**The critique** — issues from most to least important:

#### Critical: **Data leakage in feature computation**

```python
df["ctr"] = df.groupby("item_id")["clicked"].transform("mean")
```

This computes CTR using the *entire* dataset, including the test rows. Every test prediction's `ctr` feature was computed using its own clicked label. Massive leakage.

**Fix**: compute CTR on the train set only, then *merge* into both train and test. Even better, use a time-based split — earlier days train, later days test — so the CTR computation only uses past data.

```python
train_df = df[df["date"] < cutoff]
test_df = df[df["date"] >= cutoff]
ctr = train_df.groupby("item_id")["clicked"].mean()
df["ctr"] = df["item_id"].map(ctr).fillna(global_default_ctr)
```

#### Critical: **Wrong train/test split for ranking**

```python
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
```

For ranking, items from the same query end up in both train and test. The model learns query-specific patterns from training, then "tests" them on the same query. Inflated metrics.

**Fix**: `GroupShuffleSplit` on `query`:

```python
from sklearn.model_selection import GroupShuffleSplit
splitter = GroupShuffleSplit(test_size=0.2, random_state=42)
train_idx, test_idx = next(splitter.split(df, groups=df["query"]))
```

#### Critical: **Wrong evaluation metric**

```python
print(f"AUC: {(preds > 0.5).astype(int).mean()}")
```

This is *not* AUC — it's the rate of predictions above 0.5. (And even if it were AUC, AUC isn't the right metric for ranking; NDCG is.)

**Fix**: use a real ranking metric:

```python
# For ranking
from sklearn.metrics import ndcg_score
# or compute NDCG manually per query and average
```

If using AUC for click prediction (still arguable):

```python
from sklearn.metrics import roc_auc_score
auc = roc_auc_score(y_test, preds)
```

#### High: **No grouping for XGBoost ranking**

Using `XGBClassifier` for ranking treats it as binary classification. To do listwise ranking properly:

```python
from xgboost import XGBRanker

train_groups = train_df.groupby("query").size().values
model = XGBRanker(objective="rank:ndcg")
model.fit(X_train, y_train, group=train_groups)
```

#### High: **No reproducibility seeds**

```python
model = xgb.XGBClassifier()
```

No `random_state` for the model. Results vary run to run. For comparison studies, this is critical.

#### Medium: **CSV for non-trivial data**

```python
df = pd.read_csv("clicks.csv")
```

For real ranking data: use parquet or similar. CSV loses types and is slow.

#### Medium: **Position used directly without correction**

`position` as a feature without bias correction means the model learns "predict click rate based on position" — which conflates relevance with display order.

#### Medium: **No pipelines, no validation**

Direct `.fit()` with no cross-validation, no hyperparameter tuning, no validation set during training.

#### Low: **Bare-bones types and lacking comments**

For a critique snippet, sometimes intentional. In production code: type hints, docstrings.

---

**How to deliver this critique in the interview:**

> *"There are a few things to discuss. The biggest issue is data leakage — `df.groupby("item_id")["clicked"].transform("mean")` computes CTR over the whole dataset including test rows. Test-time predictions get the test labels baked into their CTR feature. That's an artificial uplift; the real deployment-time CTR has only past data."*
>
> *"Second is the train/test split — `train_test_split` randomly samples rows, but rows from the same query end up in both. For ranking, we need GroupShuffleSplit on query, or a time-based split."*
>
> *"Third is the metric — what's labeled AUC is actually mean prediction. Even if it were AUC, AUC isn't the natural metric for ranking; NDCG is."*
>
> *"Smaller things: XGBClassifier vs XGBRanker for listwise; no random seed; no validation set."*
>
> *"To prioritize: I'd fix data leakage first — it invalidates everything else. Then the split. Then move to a ranking-aware loss and metric."*

That's how a senior reviews. Hierarchical: critical issues first, with rationale, with a fix path. Not a bullet list of nitpicks.

---

## How to behave in the round

### Opening (first 60 seconds)

Same as any senior round:

1. **Confirm the format.** *"Just to confirm — we'll be discussing approaches and looking at some code together, right? Less coding from scratch?"*
2. **Set expectations.** *"I'll think out loud — apologies if I ramble; redirect me if I'm going the wrong direction."*

### When given a scenario

1. **Restate.** Make sure you have it right.
2. **Clarify.** 1-2 questions. Specifics matter.
3. **Frame.** "Let me think about this in layers" / "There are 3 things I'd consider" / "I'd separate the data side from the model side."
4. **Walk through.** One topic at a time. Pause for engagement.
5. **Tradeoffs.** Voice the choices you're not making and why.
6. **Conclude.** "If I were doing this, I'd start with X, then Y, then Z."

### When given a code snippet

1. **Read silently** for ~60 seconds. Don't comment yet.
2. **Frame.** *"Let me share what I see — there are a few categories of concerns; I'll go from most to least important."*
3. **Critical first.** What would break in production?
4. **Then design.** What's wrong with the structure?
5. **Then style.** Naming, length, comments.
6. **Wrap.** *"Overall, the path forward would be: fix the leakage, fix the split, change the metric. Style and refactoring later."*

### When asked "how would you write..."

This is the light-Python part. Some patterns:

- **Sketch, don't compile.** Pseudo-code is fine. *"I'd do something like:"* and write the gist.
- **Voice while writing.** *"Here I'm computing X. This assumes Y. If Y doesn't hold, we'd need Z."*
- **Stop early.** *"That's the gist. Want me to flesh it out, or shall we move on?"*

Don't optimize for compilable code — optimize for *legibility* of your reasoning.

### When you don't know something

> *"I haven't worked directly with [specific technique]. Here's how I'd think about it from first principles, and what I'd want to learn..."*

Beats:
> *"Yeah I think it's like..."*

Senior signal is intellectual honesty. They're not testing breadth; they're testing whether you'll BS in production.

---

## Common scenarios — quick reference

A list to mentally rehearse. For each, draft a 60-second answer outline.

| Scenario | Frame |
|----------|-------|
| Production metric drops | Layer-by-layer (data → model → population → UX) |
| Ship model A vs B | Offline + A/B + cost + rollback |
| Tree vs DNN | Tabular vs unstructured; data scale; latency; interpretability |
| Position bias | Feature; corrected feature; IPW |
| Online/offline divergence | Parity check; feature pipeline; distribution shift |
| Reduce latency | Two-stage; distillation; quantization; cache; hardware |
| New feature lifecycle | Hypothesis → coverage → distribution → correlation → A/B |
| Cold start | Heuristics; fallback features; multi-armed bandit |
| Model retraining cadence | Drift signal; cost; staleness budget |
| Debugging a hung pipeline | Logs; sample; binary search; reproduce locally |
| Adding a new objective | Multi-task; weighted sum; Pareto front |
| Calibration | Why care; isotonic; Platt; per-segment |
| Train-time data quality | Filter rules; outlier detection; counts vs freshness |
| Feature store | Online/offline parity; storage; computational cost; consistency |
| Negative sampling | Random vs hard; in-batch; ratio |
| Multi-objective ranking | Reward shaping; constrained optimization; downstream evaluation |

For the highest-likelihood scenarios (top 5 in this table), have a rehearsed answer outline. For the rest, have the framework.

---

## What "good" looks like

Across the round, the interviewer should leave thinking:

- ✓ "They thought about ML problems holistically — data, model, evaluation, production."
- ✓ "They had clear frameworks for common decisions, not just memorized facts."
- ✓ "They voiced trade-offs at every choice point."
- ✓ "They engaged with the *intent* of the code, not just the syntax."
- ✓ "They asked clarifying questions and listened to my answers."
- ✓ "They could write a sketch when needed without freezing."

What "great" looks like:
- ✓ All the above.
- ✓ "They referenced specific production concerns I care about — parity, monitoring, rollback."
- ✓ "They knew when to push back on my assumptions."
- ✓ "They closed each topic neatly before moving on."
- ✓ "They had concrete MegaMart-shaped intuitions — scale, query distributions, marketplace specifics."

---

## What to NOT do in this format

Specific to this round (some overlap with the original prep):

### Don't dive into code unprompted

If they ask "how would you choose between X and Y," you don't need to write code. Verbal is fine.

### Don't recite implementation details when asked for design

If they ask "how would you approach feature engineering for ranking," they don't want to see `df.groupby(...).transform(...)`. They want the *thinking*.

### Don't be exhaustive

Pick the 3 most important things and discuss them well. Don't list 20 considerations superficially.

### Don't optimize the snippet's syntax

If asked to review a snippet and you spend 5 minutes saying "you should rename `df` to `clicks_df`" — you've missed the point. Save naming for the bottom of the critique.

### Don't pretend to know specifics you don't

If you've never used Faiss, say so. Reason from first principles. The interviewer respects that.

### Don't go silent

Especially on harder questions. *"Let me think about this — actually, I'm not sure offhand. Let me reason from..."* is much better than 30 seconds of silence.

### Don't argue against the interviewer's framing

If they say "let's assume X" — accept and proceed. Don't litigate the assumption unless it's clearly broken.

---

## Pre-round mental model

The round is a **structured conversation** with a senior engineer, not a coding test.

Your goal: *show that you'd be a useful colleague when discussing ML decisions in their team*.

Their goal: *figure out if you'd be one*.

The brief explicitly says they're testing thought process, not coding skill. Take it at face value.

---

## How this changes the prep

What's still useful from the original prep:

- [`03-ml-implementation-prep.md`](03-ml-implementation-prep.md) — the *content* (NDCG, position bias, two-tower, etc.) is still relevant. You should know these. You just won't necessarily code them.
- [`04-ml-question-bank.md`](04-ml-question-bank.md) — the *patterns* are useful. Treat each problem as "things you might be asked to discuss" rather than "things you'll be asked to implement."

What's now **more important**:

- This file — discussion patterns, code review, how to engage.
- The *system-design* perspective on ML — see [`../system-design/ecommerce-search-ranking/`](../system-design/ecommerce-search-ranking/) for context on real ranking systems.
- Concrete MegaMart-shaped scenarios.

What's now **less critical**:

- Memorizing exact NDCG implementations.
- Hand-coding XGBoost training boilerplate.
- Vectorization micro-optimizations.

You should still *know* these so you can sketch them when needed. You won't be timed on writing them.

---

## A revised practice plan

For the remaining time before the round:

1. **Read this file fully.** Internalize the discussion patterns.
2. **Re-skim** [`03-ml-implementation-prep.md`](03-ml-implementation-prep.md) — refresh the content but don't re-code from it.
3. **Pick 5 scenarios** from the table above. For each, draft a 60-second answer outline. Speak them aloud.
4. **Find a flawed ML snippet** — from old PRs, from blog posts, from ChatGPT — and practice the critique pattern (read, prioritize, articulate).
5. **Skim** [`../system-design/ecommerce-search-ranking/05-ranking-ml-model.md`](../system-design/ecommerce-search-ranking/05-ranking-ml-model.md) and `06-ml-platform-versioning.md` — these inform the production-perspective answers.
6. **Practice the discussion rhythm** — restate, clarify, frame, walk through, conclude. Out loud. With a friend if possible.

The day before:
- Re-read this file.
- Re-read [`05-resume-and-culture-prep.md`](05-resume-and-culture-prep.md) — same conversation style applies.
- Sleep.

---

## Interview-ready checklist (revised)

- [ ] You know the round is discussion-heavy, not code-implementation-heavy.
- [ ] You can engage with "how would you approach X?" using a layered framework.
- [ ] You can compare technique alternatives (tree vs DNN, pointwise vs listwise, batch vs online).
- [ ] You can review an ML code snippet, prioritizing critical → design → quality.
- [ ] You can sketch Python pseudocode without obsessing over compilable correctness.
- [ ] You voice trade-offs at every decision.
- [ ] You ask clarifying questions before responding.
- [ ] You're comfortable saying "I'd reason from first principles here" when you don't know something.
- [ ] You have rehearsed answers for the top 5 common scenarios.

---

**Reference back:**
- [`00-role-and-format.md`](00-role-and-format.md) — overview of all three rounds
- [`03-ml-implementation-prep.md`](03-ml-implementation-prep.md) — ML content reference (still useful as background)
- [`04-ml-question-bank.md`](04-ml-question-bank.md) — patterns for ML problems (re-read as "discussion topics")
- [`07-mock-interview-walkthroughs.md`](07-mock-interview-walkthroughs.md) — old mock; the ML mock there is *too coding-heavy* given this update. Use the discussion patterns from this file instead.
- [`../python/feature-building-interview/01-code-critique-toolkit.md`](../python/feature-building-interview/01-code-critique-toolkit.md) — code critique patterns; transfer cleanly to this round.
