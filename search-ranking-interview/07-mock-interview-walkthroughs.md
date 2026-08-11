# 07 — Mock Interview Walkthroughs

Three full mock sessions — one per round. Read each cold to feel the rhythm, then run them yourself with a timer.

The interviewer's words are in **bold**. Yours in *italics*. Code is fenced. Out-loud thinking in [brackets].

---

## Mock 1: Big Data Coding (60 min)

### t=0–3 — Intros

**Hi, thanks for joining. I'm an engineer on the search ranking data team. Today's session is the Big Data Coding interview. We'll spend about 60 minutes; the format is mostly working through a problem together. Sound good?**

*Sounds good. Quick check — should I write SQL or Spark, or whichever fits the problem better?*

**Whichever fits. Most folks use SQL; we'll move to Spark if we hit a distributed concern.**

*Got it. Ready when you are.*

### t=3–5 — Problem statement

**Okay. We have two tables. `impressions` has columns `(timestamp, user_id, query, item_id, position, session_id)` — one row per shown listing. About 10 billion rows per day. `clicks` has the same shape — one row per click. The team wants to compute the click-through rate per (query, item_id), but only for pairs with at least 100 impressions in the last 30 days. We want to find the top 10 items per query by CTR. Walk me through how you'd approach this.**

*Got it. Let me restate to make sure I understand. We have impressions and clicks; same schema. We want CTR per (query, item_id), filtered to pairs with ≥100 impressions in the last 30 days, and the top 10 items per query by CTR.*

*A few quick clarifications. Are clicks deduplicated? E.g., if a user clicks the same item twice in the same session, is that two click rows or one?*

**Assume one click row per (session, item) — already deduped.**

*Are impressions also deduped per session?*

**No, impressions are raw — same item can be shown multiple times in a session.**

*And the output — one row per (query, item) with rank ≤ 10? Or one row per query with a list?*

**One row per (query, item, rank) for the top 10.**

*Last one — is `query` already normalized, or should I lowercase / strip?*

**Already normalized.**

*Great.*

### t=5–8 — Sketch

[Out loud]: "Plan: filter both tables to last 30 days; aggregate impressions per (query, item) to count; aggregate clicks to count; join the two; compute CTR; filter to ≥100 impressions; rank within each query by CTR descending; take top 10. Let me write that as SQL."

[Writes:]

```sql
WITH
imps AS (
    SELECT query, item_id, COUNT(*) AS impressions
    FROM impressions
    WHERE timestamp >= CURRENT_DATE - INTERVAL '30' DAY
    GROUP BY query, item_id
),
clk AS (
    SELECT query, item_id, COUNT(*) AS clicks
    FROM clicks
    WHERE timestamp >= CURRENT_DATE - INTERVAL '30' DAY
    GROUP BY query, item_id
),
combined AS (
    SELECT
        i.query,
        i.item_id,
        i.impressions,
        COALESCE(c.clicks, 0) AS clicks,
        COALESCE(c.clicks, 0)::FLOAT / i.impressions AS ctr
    FROM imps i
    LEFT JOIN clk c USING (query, item_id)
    WHERE i.impressions >= 100
),
ranked AS (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY query ORDER BY ctr DESC, impressions DESC) AS rn
    FROM combined
)
SELECT query, item_id, impressions, clicks, ctr, rn AS rank
FROM ranked
WHERE rn <= 10
ORDER BY query, rn;
```

*A few notes on what I did. LEFT JOIN from impressions to clicks — clicks ⊆ impressions, but there can be (query, item) with impressions and zero clicks. COALESCE handles those. Tie-breaker on impressions descending — popular items win on ties so we don't promote noisy 1-click items. Also: I'm casting to float for the division.*

### t=8–12 — Walking through

**Looks reasonable. Walk me through with a small example. Say we have 3 items for query 'shoes': item A with 1000 impressions, 50 clicks; item B with 50 impressions, 5 clicks; item C with 200 impressions, 30 clicks. What's the output?**

*Item A: 1000 ≥ 100, kept. CTR = 50/1000 = 5%.*
*Item B: 50 < 100, filtered out.*
*Item C: 200 ≥ 100, kept. CTR = 30/200 = 15%.*
*Top 10 for query 'shoes': item C rank 1 (CTR 15%), item A rank 2 (CTR 5%).*
*Item B excluded.*

**Good. Now — the team is concerned about scale. 10 billion impressions per day × 30 days is 300 billion rows. The team's running this in Spark. How would you optimize?**

[Out loud]: "Several levers. Let me think through them."

*1. **Partition on date.** Both tables are partitioned by date in storage. The WHERE on timestamp becomes partition pruning — we read only the relevant 30 days, not the whole table. That's the first and biggest win.*

*2. **Group on (query, item_id).** Aggregating reduces 300B impressions to maybe 10B distinct (query, item) pairs. Probably less. Spark handles that fine if partitions are reasonably balanced.*

*3. **Skew check.** If some queries are much more popular — "iPhone" might be 1% of all queries — those `(query, *)` groups become hot partitions. With AQE enabled, Spark detects and splits skewed partitions automatically. I'd enable that:*

```python
spark.conf.set("spark.sql.adaptive.enabled", "true")
spark.conf.set("spark.sql.adaptive.skewJoin.enabled", "true")
```

*4. **Pre-aggregate.** If we run this daily, we could pre-aggregate to (date, query, item) → (impressions, clicks) tables. Then the 30-day rollup is just a sum over 30 days, not a re-aggregation of raw events. This is the canonical pattern for ranking-features pipelines.*

**Tell me more about pre-aggregation.**

*Yeah. We'd have a daily job that produces:*

```sql
CREATE TABLE daily_query_item_metrics (
    date DATE,
    query STRING,
    item_id BIGINT,
    impressions BIGINT,
    clicks BIGINT
) PARTITIONED BY (date);
```

*Then the 30-day query becomes:*

```sql
SELECT query, item_id,
       SUM(impressions) AS impressions,
       SUM(clicks) AS clicks
FROM daily_query_item_metrics
WHERE date >= CURRENT_DATE - 30
GROUP BY query, item_id;
```

*Much cheaper — we're aggregating ~10B rows × 30 days vs 300B raw events. Plus the daily table is much smaller; we can keep more history.*

### t=12–22 — Skewed join extension

**Good. Now suppose we want to enrich the output with seller information — country, rating. We have a `sellers` table with 200M rows. How would you join?**

*Depends on the data sizes and the post-aggregation row count. Let me think.*

*Top-10-per-query output — assuming millions of distinct queries — is, say, 10M rows tops. Sellers table is 200M rows but we only need a subset. Two options:*

*1. **Broadcast the sellers** — 200M × ~100 bytes = ~20GB. Probably too big to broadcast in most cluster configs. Even with enough memory, broadcasts of >5GB tend to be slow.*

*2. **Shuffle join** — both sides hash by seller_id. Output has seller_id; sellers has seller_id. Works fine for our 10M × 200M join.*

*Most likely I'd do shuffle. AQE handles any skew (e.g., one seller with disproportionate inventory).*

*If we needed to do this at billions-of-rows scale on the left side, I'd think about salting if a seller is super-skewed. For example, MegaMart's biggest seller might have 100M items. Joining a billion clicks → billions of joined rows for that seller, all going to one reducer. Salting splits that.*

**Walk me through salting concretely.**

*Sure. Suppose seller_X is the skewed one — billions of rows.*

*1. Add a random salt 0..49 to the click side (the heavy side):*

```python
clicks_salted = clicks.withColumn("salt", (F.rand() * 50).cast("int"))
```

*2. Replicate the sellers side 50 times, each with a different salt value:*

```python
sellers_replicated = sellers.crossJoin(
    spark.range(50).withColumnRenamed("id", "salt")
)
```

*3. Join on `(seller_id, salt)`:*

```python
joined = clicks_salted.join(
    sellers_replicated,
    on=["seller_id", "salt"],
    how="inner"
)
```

*Now seller_X's rows are spread across 50 reducers. Cost: sellers data is duplicated 50x, but it's the small side, so the cost is bearable.*

*Alternative: salt only the skewed seller's rows, not all sellers. Reduces the duplication cost but more code.*

**Why use salting vs just relying on AQE?**

*AQE works well for "moderate skew" — a partition that's 10x the median. For extreme skew — one key with billions of rows — AQE can split, but the splitting introduces overhead, and a single key still has to fit on one task. Salting is more controlled. The trade-off: salting requires code changes; AQE is automatic.*

*In practice, I'd start with AQE; profile; switch to manual salting only if AQE doesn't cut it.*

### t=22–32 — Pipeline design extension

**Good. Now, design a daily pipeline that produces this top-10-per-query data, ready for downstream training every day at 6am PT.**

[Out loud]: "Let me walk through the 5 questions of pipeline design."

*1. **Inputs.** Raw impressions (`impressions/date=YYYY-MM-DD/`, parquet, partitioned by date). Same for clicks. Sellers — daily snapshot (`sellers/date=YYYY-MM-DD/`).*

*2. **Outputs.** `top_items_per_query/date=YYYY-MM-DD/` — partitioned by date. Schema: (date, query, item_id, impressions, clicks, ctr, rank).*

*3. **Transformation.** As we just discussed: aggregate to daily (query, item) → roll up over 30 days → filter ≥ 100 impressions → rank → top 10. Optional join with sellers.*

*4. **Trigger.** Airflow DAG. Runs at 1am PT to leave 5 hours for late data and computation. Depends on yesterday's clicks and impressions ingestion completing.*

*5. **Failure handling.** Idempotent writes (overwrite mode for the date partition). Alembic-style: re-run a date overrides cleanly. 3 retries with exponential backoff. SLA: ready by 6am — alert if breaches.*

*Also — quality checks.*

```python
# Row count within ±10% of yesterday
# Nulls in critical columns < 1%
# Distribution of CTR is plausible (mean within historical range)
# At least N distinct queries
```

*If any check fails, alert; don't promote to "ready."*

**What about late-arriving data?**

*Two strategies. (1) Run the pipeline late — e.g., at 3am instead of 1am — to give more time. (2) Run twice — produce a "preliminary" output at 1am, refresh at 6am with updated counts. Most teams do option 2 for ranking pipelines: train on preliminary; refresh nightly.*

*For very late data — events arriving 24h+ after the fact — we'd typically drop them or route to a separate "late_arrivals" stream. Past 24h, the staleness usually isn't worth the complexity.*

### t=32–40 — Wrap

**Anything else you'd want to mention?**

*A couple of things:*

*1. **Position bias** — the CTR we're computing here is biased by position. Items shown at position 1 will have CTR maybe 5x higher than position 10, regardless of actual relevance. For ranking training, we'd want position-corrected CTR. That's a separate feature pipeline.*

*2. **Time decay** — recent clicks should weight more than 30-day-old ones. We could add an exponential decay. Adds complexity; usually a tier 2 enhancement.*

*3. **Cold start** — new (query, item) pairs with zero impressions get filtered out by the ≥100 threshold. We need a separate strategy for cold-start ranking — usually fall back to query-level or category-level features.*

*4. **Min-volume threshold tuning** — 100 might not be the right number. With Bayesian smoothing, we can include lower-volume items at correct uncertainty. That's a more sophisticated approach.*

*5. **Monitoring** — beyond pipeline-level checks, I'd add metric-level monitoring: detect sudden CTR shifts per (query, item) day-over-day. Catches data quality issues early.*

**Great. I think we're at time. Any questions for me?**

[Time check: ~40 min. The interviewer is ahead of schedule because the candidate worked efficiently. Good place to ask 2 quick questions.]

*A few:*

*1. What's the actual scale of the impressions table at MegaMart?*
*2. Does the team use Spark or another engine — Trino, Snowflake, etc.?*
*3. What's the most interesting data-engineering problem the team is wrestling with right now?*

[Interviewer answers...]

*Great, thanks for the conversation.*

---

### Post-mortem on Mock 1

**What went well**:
- Clarifying questions before diving in.
- Sketched plan in pseudocode before writing SQL.
- Walked through example explicitly when asked.
- Articulated trade-offs (AQE vs salting; broadcast vs shuffle).
- Voiced extensions: position bias, time decay, cold-start.
- Asked sharp questions back.

**Where it could improve**:
- Could've asked about output volume earlier (it informs join strategy).
- Did the salting code in pseudocode rather than checking syntax — fine in a "syntax doesn't matter" interview, but in a more strict round, might want to verify.
- The pipeline design was solid but could have included more detail on backfill strategy.

**Drill suggestion**: re-do this mock with a stricter clock (50 min total). Force yourself to compress the discussion phase.

---

## Mock 2: ML Implementation (60 min)

### t=0–3 — Setup

**Hi! Thanks for joining. I'm an ML engineer on the search ranking team. Today's the ML implementation interview. We'll work through a problem together for about 60 minutes. Should be fairly hands-on — you'll be writing Python code in a shared editor.**

*Sounds good. Just to confirm — am I using a particular framework, or Python with pandas/numpy/sklearn?*

**Pandas, numpy, sklearn for sure. Use whatever you're comfortable with for ML — sklearn, XGBoost, LightGBM are fine.**

*Got it.*

### t=3–5 — Problem

**Here's the setup. We have a CSV with click logs from search. Each row is a (query, item, position, clicked) tuple — 1 if the user clicked that listing, 0 otherwise. Imagine we have 10 million rows over 30 days. Your task: write a function that takes this data and produces ranking training data — meaning, for each click (positive), we sample some non-clicks as negatives. Then implement a simple pointwise ranker using XGBoost. We'll evaluate with NDCG@10.**

*Okay. Let me clarify a few things:*

*1. Are positives and negatives at the (query, item) granularity, or (session, item)?*
*2. For the ranker — what features should I assume? Position? CTR-derived?*
*3. Is there a ground-truth relevance label, or just clicks?*

**Use (session, item) granularity — same session means consistent context. For features, assume position is available; you can also engineer CTR-based features. Click is the only label — treat clicked=1 as relevant, non-clicked=0 as not.**

*Got it.*

### t=5–10 — Plan

[Out loud]: "Plan: read the CSV; aggregate to compute features (CTR per query-item, item position-corrected CTR); split positives and negatives; sample negatives per session; train XGBoost ranker; evaluate NDCG@10 on held-out queries. Let me start with the data loading and feature engineering."

[Sketches in pseudocode]:

```
1. Load CSV
2. Compute features: query-item CTR, item CTR, position-corrected CTR
3. For each session with at least one click:
   - Positives: clicked rows
   - Negatives: sample N non-clicked rows from same session
4. Group-aware train/test split (no query in both)
5. Train XGBoost ranker (rank:ndcg)
6. Evaluate NDCG@10
```

*Sound right?*

**Looks good. Go ahead.**

### t=10–25 — Implementation

```python
import pandas as pd
import numpy as np
import xgboost as xgb
from sklearn.model_selection import GroupShuffleSplit


def load_data(path):
    return pd.read_csv(path)


def add_features(df):
    """Compute features for each row."""
    df = df.copy()
    
    # Item CTR (overall)
    item_stats = df.groupby("item_id")["clicked"].agg(
        item_clicks="sum",
        item_impressions="count"
    )
    item_stats["item_ctr"] = item_stats["item_clicks"] / item_stats["item_impressions"]
    df = df.merge(item_stats[["item_ctr"]], on="item_id", how="left")
    
    # Query-item CTR
    qi_stats = df.groupby(["query", "item_id"])["clicked"].agg(
        qi_clicks="sum",
        qi_impressions="count"
    )
    qi_stats["qi_ctr"] = qi_stats["qi_clicks"] / qi_stats["qi_impressions"]
    df = df.merge(qi_stats[["qi_ctr"]], on=["query", "item_id"], how="left")
    
    # Position bias correction: average CTR per position
    pos_ctr = df.groupby("position")["clicked"].mean().to_dict()
    df["expected_ctr"] = df["position"].map(pos_ctr)
    df["pos_corrected_ctr"] = df["item_ctr"] / df["expected_ctr"].clip(lower=1e-6)
    
    return df


def sample_training_data(df, neg_per_pos=4, random_seed=42):
    """For each click, sample N non-clicks from same session as negatives."""
    rng = np.random.default_rng(random_seed)
    
    positives = df[df["clicked"] == 1].copy()
    positives["label"] = 1
    
    # For each session with positives, sample non-clicks
    sessions_with_pos = positives["session_id"].unique()
    candidates = df[(df["clicked"] == 0) & df["session_id"].isin(sessions_with_pos)]
    
    # Sample neg_per_pos negatives per session
    negatives = (
        candidates
        .groupby("session_id", group_keys=False)
        .apply(lambda g: g.sample(min(neg_per_pos * (g["session_id"].iloc[0] in sessions_with_pos), len(g)),
                                  random_state=random_seed))
    )
    negatives["label"] = 0
    
    return pd.concat([positives, negatives], ignore_index=True)
```

[Out loud]: "Wait, my apply lambda is wrong. Let me fix."

```python
def sample_training_data(df, neg_per_pos=4, random_seed=42):
    rng = np.random.default_rng(random_seed)
    
    positives = df[df["clicked"] == 1].copy()
    positives["label"] = 1
    
    # Count positives per session
    pos_per_session = positives.groupby("session_id").size().to_dict()
    
    # Negatives: from same sessions
    candidates = df[df["clicked"] == 0]
    candidates = candidates[candidates["session_id"].isin(pos_per_session)]
    
    def sample_group(g):
        n_target = pos_per_session[g["session_id"].iloc[0]] * neg_per_pos
        return g.sample(min(n_target, len(g)), random_state=random_seed)
    
    negatives = candidates.groupby("session_id", group_keys=False).apply(sample_group)
    negatives["label"] = 0
    
    return pd.concat([positives, negatives], ignore_index=True)
```

[Out loud]: "OK, I'll come back to vectorize this if I have time. The apply pattern is slow on large data, but for 10M rows it'll still finish."

*Now the model.*

```python
def train_ranker(train_df, feature_cols):
    """Train XGBoost ranker with rank:ndcg objective."""
    train_df = train_df.sort_values("query")
    group_sizes = train_df.groupby("query").size().values
    
    dtrain = xgb.DMatrix(train_df[feature_cols], label=train_df["label"])
    dtrain.set_group(group_sizes)
    
    params = {
        "objective": "rank:ndcg",
        "eval_metric": "ndcg@10",
        "max_depth": 6,
        "eta": 0.1,
        "tree_method": "hist",
    }
    
    model = xgb.train(params, dtrain, num_boost_round=100)
    return model


def evaluate_ndcg_at_10(test_df, model, feature_cols, label_col="label"):
    """Compute mean NDCG@10 across queries."""
    test_df = test_df.sort_values("query").copy()
    test_df["pred"] = model.predict(xgb.DMatrix(test_df[feature_cols]))
    
    def per_query_ndcg(g, k=10):
        sorted_by_pred = g.sort_values("pred", ascending=False)
        relevances = sorted_by_pred[label_col].values[:k]
        ideal = np.sort(g[label_col].values)[::-1][:k]
        if ideal.sum() == 0:
            return None
        dcg = np.sum(relevances / np.log2(np.arange(2, len(relevances) + 2)))
        idcg = np.sum(ideal / np.log2(np.arange(2, len(ideal) + 2)))
        return dcg / idcg
    
    per_query = test_df.groupby("query").apply(per_query_ndcg).dropna()
    return per_query.mean()
```

*And the main pipeline:*

```python
def run_pipeline(csv_path):
    # Load
    df = load_data(csv_path)
    
    # Features
    df = add_features(df)
    
    # Training data
    training = sample_training_data(df)
    
    # Group-aware split
    splitter = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=42)
    train_idx, test_idx = next(splitter.split(training, groups=training["query"]))
    train = training.iloc[train_idx]
    test = training.iloc[test_idx]
    
    # Train
    feature_cols = ["position", "item_ctr", "qi_ctr", "pos_corrected_ctr"]
    model = train_ranker(train, feature_cols)
    
    # Evaluate
    ndcg = evaluate_ndcg_at_10(test, model, feature_cols)
    print(f"Mean NDCG@10: {ndcg:.4f}")
    
    return model, ndcg
```

### t=25–32 — Discussion

**Walk me through what the model is learning.**

*XGBoost ranker with `rank:ndcg` is LambdaMART under the hood — a listwise gradient-boosted tree model. It's optimizing a smoothed approximation of NDCG. The trees learn split rules over my features — position, item CTR, query-item CTR, position-corrected CTR — to predict relevance scores per query.*

*Important caveat: I'm using clicks as relevance labels. That's a noisy signal — clicks are biased by position, by visibility, by page layout. The position-corrected CTR feature mitigates this somewhat, but the labels themselves are still position-biased. A more robust approach would use Inverse Propensity Weighting (IPW) at training time.*

**What would IPW look like?**

*Each training example gets a weight 1/p(position), where p is the probability of click given position alone. Items shown at position 1 get a smaller weight (since they're 'over-represented' by position bias). Items at position 10 that get clicked get a larger weight (rare event, more informative).*

*XGBoost supports per-row weights — I'd compute `weights = 1 / df["expected_ctr"]` and pass `weight=weights` to `DMatrix`.*

**Good. What about the evaluation — how reliable is your NDCG number?**

*A few caveats:*

*1. **Test-train leakage**: I used GroupShuffleSplit on query, so no query in both — good.*
*2. **Label is binary**: NDCG with 0/1 relevance is essentially MAP@10. Lower-discrimination than graded relevance.*
*3. **Position bias still in test labels**: clicks at higher positions are more likely. This makes our "ideal" ranking biased.*
*4. **Cold-start bias**: queries with few examples have high-variance NDCG. I should weight by query volume or report median NDCG instead of mean.*

*A more robust eval would: bucket queries by volume; report NDCG separately for head/torso/tail; also measure offline metrics like AUC and Recall@K.*

### t=32–45 — Extension: vectorize the negative sampling

**One thing — your `sample_training_data` uses `apply` which is slow. Can you vectorize it?**

*Yeah — let me think.*

[Out loud]: "The pattern is: for each session with positives, sample N negatives from that session's non-clicks. I want to do this without a groupby-apply."

*Approach: number rows within each session, then for each session, pick N random row numbers among the non-clicks.*

```python
def sample_training_data_vectorized(df, neg_per_pos=4, random_seed=42):
    rng = np.random.default_rng(random_seed)
    
    positives = df[df["clicked"] == 1].copy()
    positives["label"] = 1
    
    # Compute target negative count per session
    pos_per_session = positives.groupby("session_id").size()
    
    # Candidates: non-clicks from sessions with at least one positive
    candidates = df[df["clicked"] == 0].copy()
    candidates = candidates[candidates["session_id"].isin(pos_per_session.index)]
    
    # Add a random number per row
    candidates["rand"] = rng.random(len(candidates))
    
    # Rank candidates by random within session
    candidates["rank"] = candidates.groupby("session_id")["rand"].rank(method="first")
    
    # Compute target_negs per session and merge
    target_negs = (pos_per_session * neg_per_pos).rename("target_negs")
    candidates = candidates.merge(target_negs, on="session_id")
    
    # Filter to top-N negatives per session
    negatives = candidates[candidates["rank"] <= candidates["target_negs"]].copy()
    negatives["label"] = 0
    negatives = negatives.drop(columns=["rand", "rank", "target_negs"])
    
    return pd.concat([positives, negatives], ignore_index=True)
```

*This is fully vectorized — no groupby-apply. Should be 10–50x faster for large datasets.*

**Nice. What about scale? What if this is a billion rows?**

*Pandas can't handle a billion. I'd switch to Spark — same logic, distributed:*

```python
# Pseudocode
positives = df.filter("clicked = 1").withColumn("label", F.lit(1))

pos_per_session = positives.groupBy("session_id").count().withColumnRenamed("count", "pos_count")

candidates = (
    df.filter("clicked = 0")
    .join(pos_per_session, "session_id")  # only sessions with positives
    .withColumn("rand", F.rand())
)

w = Window.partitionBy("session_id").orderBy("rand")
negatives = (
    candidates
    .withColumn("rn", F.row_number().over(w))
    .filter(F.col("rn") <= F.col("pos_count") * F.lit(neg_per_pos))
    .drop("rn", "rand", "pos_count")
    .withColumn("label", F.lit(0))
)

training = positives.union(negatives.select(positives.columns))
```

*Window function for rank within session — same idea, Spark style.*

### t=45–55 — Wrap and what's next

**Good. We're at minute 45. What would you want to add if we had more time?**

*A few things:*

*1. **More features** — query-level features (length, type, has-numerics), item features (price, category, recency), user features (purchase history, device).*

*2. **IPW weighting** as discussed.*

*3. **Hard negative mining** — for each positive, sample negatives that look similar (high feature similarity) rather than random. Usually improves training significantly.*

*4. **Cross-validation** for hyperparameter tuning — instead of single 80/20 split, GroupKFold(5).*

*5. **Calibration** — XGBoost's raw scores aren't probabilities. If we want to use them as P(click), apply isotonic regression on a calibration set.*

*6. **Online evaluation plan** — offline NDCG is necessary but not sufficient. The actual win is in an A/B test. I'd plan that next.*

*7. **Production concerns** — feature parity (training and serving must compute same features), monitoring (model drift, feature drift), retraining cadence.*

**Great. Any questions for me?**

*A few:*

*1. What's the team's actual approach — pointwise/pairwise/listwise?*
*2. Do you use IPW or other position-bias correction in production?*
*3. How often do you retrain models?*

[Interviewer answers...]

### Post-mortem on Mock 2

**What went well**:
- Clarified granularity, label, features upfront.
- Started with a plan, then implemented.
- Pivoted when the apply was slow — vectorized.
- Voiced extensions: IPW, hard negatives, calibration, monitoring.
- Connected offline eval to online A/B testing.

**Where to improve**:
- The first attempt at `sample_training_data` had a buggy lambda — caught and fixed in real-time, which is fine, but on a real interview that'd cost time.
- Could have written a simple test case for `add_features` early on.
- Spent more time on the ML side; could have spent more on the data prep side too.

**Drill suggestion**: re-do this mock; this time write tests as you go, not at the end.

---

## Mock 3: Resume + Culture Fit (60 min)

### t=0–5 — Intros

**Hi, thanks for joining. I'm a director on the search ranking team. Today is more of a conversation about your background and your fit with the team. About 60 minutes; we'll cover your projects, decisions, and have time for your questions. Sound good?**

*Sounds good.*

**Why don't you start by walking me through your background and how you got here?**

*Sure. I started as a data engineer at [Company A] in 2020 — built Spark pipelines for clickstream and ad-impression data. After two years I moved into ML — I was tired of just feeding the models and wanted to be on the ML side. At [Company B] I was on a recommendations team, three years there. I built our first listwise ranker, owned the feature pipeline, ran A/B tests. Now at [Company C] I'm leading a small team on search relevance — similar problem to MegaMart, just smaller scale. The role at MegaMart is appealing because the search ranking problem at your scale is something I haven't seen — billions of items, an established team, decades of accumulated wisdom about what works. I'd love to learn from that and contribute.*

[~70 seconds. Tells the story without reading the resume.]

### t=5–15 — Project deep-dive

**Tell me about a project at [Company B] you're particularly proud of.**

*Sure. The listwise ranker migration — that's the one. We had a pointwise classifier — predict P(click) per item, sort. We'd been stuck on click-through metrics for 6 months. The team was frustrated; we felt we were leaving improvements on the table.*

*I proposed and led the migration to LambdaMART. Why I'm proud — three things:*

*1. **Technical depth** — I had to understand listwise loss functions, build the new training pipeline, validate offline before launching.*

*2. **Cross-functional work** — convinced the PM the test was worth it, worked with data engineering on the pipeline, worked with the serving team on the model handoff.*

*3. **End-to-end ownership** — I prototyped, A/B tested, fixed a serving bug we found in week 2, rolled out, monitored.*

*Outcome: 1.8% lift in click-through, statistically significant, p<0.01. Held steady for 4 months. The pattern became the team's default for new ranking models.*

*The thing I learned — and I'd do differently — was the serving bug. Online and offline computed one feature differently due to a unit difference. We caught it because of the monitoring we'd set up. If I were doing it again, I'd build online/offline parity tests *before* launching, not catch them in production.*

[~2 min, full STAR with reflection.]

**The serving bug — talk me through that.**

*Sure. The feature was something like 'time since last click on this item'. Offline, it was computed in seconds since the click event. Online, the serving code was reading the click timestamp from a different table that stored times in milliseconds. So the offline value was, say, 3600 (one hour); online value was 3,600,000. The model expected seconds; in serving it was getting numbers a thousand times bigger.*

*Effect: the model saw 'this item was last clicked in 1000 hours' on every item — the feature was essentially constant in serving. CTR was ~5% lower than expected from the offline eval.*

*We caught it because I had set up a comparison: offline-computed score vs serving-computed score for a sampled set of (query, item, user) tuples. The mismatch surfaced quickly.*

*Fix was a one-line unit conversion in the serving code. Restarted the test; it worked.*

*Lessons: parity tests matter; build them before launch, not after. I've done that on every project since.*

### t=15–25 — Probing

**Tell me about a time you disagreed with a teammate.**

*Yeah, this came up on that same project actually. The PM wanted us to measure success purely on click-through rate. I felt that was incomplete — we'd seen models that improve clicks but reduce conversion, and that's net-negative for the business.*

*I pushed back. I made the case in our 1:1 — explained the click-conversion relationship with data, showed a counter-example from a previous experiment that improved CTR by 3% but hurt conversion by 2%, net-bad.*

*The PM was initially skeptical — they cared about CTR because it was the easier signal to read. We compromised: CTR as primary metric, conversion as a guardrail (test fails if conversion drops > 1%). That worked. The launch hit both metrics positive.*

*What I learned: PMs care about metrics they can act on quickly. Conversion has more variance, takes longer to read. That's a real constraint. The right move was to acknowledge that and propose a structure that respected it — guardrail rather than co-equal primary.*

**That sounds like a productive disagreement. Tell me about a less productive one.**

[Out loud]: "Hmm. Let me think."

*There was one — I disagreed with a senior engineer on the team about a refactor. They wanted to rewrite a piece of the feature pipeline. I felt the existing version was fine; the rewrite would burn 3 months for marginal gain.*

*I pushed back; I think I pushed back too hard. I made the case in design review, which felt confrontational. The senior engineer felt I was undermining their judgment. The conversation became tense; we had to bring our manager in.*

*Looking back, the substantive question — was the rewrite worth it — was probably valid. I think I was actually right on the substance. But I prosecuted it badly. Public design review wasn't the right venue for "we shouldn't do this at all"; that's a 1:1 conversation. I should have raised it privately first.*

*What I do differently now — for substantive disagreements, especially with senior people, I always have the conversation in a 1:1 first. If we still disagree, I bring it to the broader group with framing like "we have two perspectives, both legitimate — which one fits our priorities?"*

[Real failure story, real reflection. Lands well.]

### t=25–40 — More probing

**You said you're at [Company C] now leading a small team. Tell me about a hard call you've had to make as a lead.**

*Yeah — about 6 months ago we had a feature drift incident. Our key feature, query-item CTR, was computed from a 30-day rolling window. We'd had a data ingestion bug 3 weeks earlier; missing data for one day. The 30-day aggregate became wrong for that period.*

*Two options. (1) Roll back the model to the previous version. (2) Re-run the feature pipeline with the missing day backfilled, then retrain.*

*Option 1 was fast — 1 hour. Option 2 was ~2 days because of the retrain.*

*Hard call: roll back loses 4 weeks of model improvements; re-run loses 2 days of relative production performance.*

*I went with option 2 — re-run. Reasoning: the regression from rolling back was bigger than the 2-day loss. Plus, doing the re-run would force us to fix the broken backfill tooling, which was a known tech debt.*

*Outcome: 2 days of slightly degraded production. Full model came back; we fixed the backfill tooling for good. Net win.*

*What I learned: when both options have real cost, optimize for the long-term — don't take the easy short-term win.*

**Why didn't you escalate to your manager?**

*I did, briefly. But the call was clearly within my scope and my manager trusted me to make it. I described the trade-offs in a Slack message, said I was going with re-run, and they replied "agreed, keep me posted." That's how my manager and I work.*

*If the call had been more contested — say, requiring resources from another team — I would have escalated more formally.*

**Good. What's something you've learned this past year?**

*A real one — how to communicate ML to PMs. When I was an IC, I'd dive into ranking metrics, NDCG, AUC, loss functions. PMs would zone out. I learned to frame ML in terms of the user experience: "with this model, users find the item they want one position higher on average — which means more buyers convert."*

*Translating ML wins into product wins is a real skill. I had to deliberately practice it. Now it's reflexive.*

### t=40–50 — Why MegaMart

**Why MegaMart specifically?**

*A few specific reasons:*

*1. The marketplace ranking problem is harder than retail. There's no canonical product page — every listing is unique. Long tail of seller listings, varied quality. Query understanding is harder. That's a richer technical problem than I've worked on.*

*2. The team has a track record of measurable improvements. From outside, I see the search experience iterate — it's not stagnant.*

*3. The role description mentioned data pipelines for experiments — that matches how I think about ML. Instrument first, model second.*

*4. Personally — I'm at the right point in my career to operate at higher scale. Not bigger team or bigger title — bigger problem. MegaMart's ranking problem is the size I want to grow into.*

**What concerns you about MegaMart or this role?**

*Honestly — a few things I'd want to understand:*

*1. Velocity. Big companies sometimes have slower iteration cycles. I've heard mixed things about MegaMart specifically. I'd want to understand how often you ship, what experiments look like end-to-end.*

*2. Team structure. From the brief, this team works closely with PMs and data scientists. I'd want to understand who decides what. I work best with clear ownership boundaries.*

*3. Tooling maturity. Some big companies have great tooling; others have legacy. I'd want to know what the day-to-day developer experience is.*

*Those are things I'd ask if you offered, and probably during my own due diligence call with someone on the team.*

[Honest concerns; not deal-breakers, but real questions. Good signal for a senior candidate.]

### t=50–60 — Their questions

**Great. What questions do you have for me?**

*A few prepared:*

*1. What does the day-to-day look like for someone on the team — split between coding, modeling, experiments, design discussions?*

*2. What's a recent project that didn't work out as planned, and what did the team learn?*

*3. How does this team integrate with candidate generation and query understanding teams? Are those one team or separate?*

*4. What does success look like for a new hire at 3 months and 12 months?*

[Pick 2-3 based on what time allows; save the others.]

[Interviewer answers...]

*Last one — how does the team think about innovation vs reliability? It's a tension on every ranking team I've worked on.*

[Interviewer answers...]

*Great. Thanks for the conversation. It was useful for me.*

---

### Post-mortem on Mock 3

**What went well**:
- Strong opening narrative.
- Stories had specific numbers.
- Reflection ("what I'd do differently") on every story.
- Engaged with hard probes (the unproductive disagreement).
- Asked sharp questions back, with one final "tension" question that signals depth.

**Where to improve**:
- The "less productive disagreement" answer was good but a bit risky — admits a real failure. A weaker candidate might over-explain or get defensive. Practice this kind of vulnerable answer; the delivery matters.
- Could have proactively connected each story to MegaMart's stated values more explicitly (customer focus, ownership, etc.).
- Self-aware at the end about concerns but could've been more confident — "those are questions I'd want to understand" lands well; "those are dealbreakers" wouldn't have.

**Drill suggestion**: record yourself doing this mock. Listen back. Note where you said "uh," where you went too long, where you were vague.

---

## How to use these mocks

1. **Read each cold once** — feel the rhythm.
2. **Re-do yourself with a timer** — record audio.
3. **Listen back** — note vagueness, fillers, opportunities for stronger answers.
4. **Re-do once more** — compare to first attempt.

Do all three mocks at least once before the interview. Two of them twice if time allows.

The point isn't to memorize; it's to internalize the *pacing* and *style*. Real interviews vary; the rhythm doesn't.

---

**Next up:** [`08-pre-interview-checklist.md`](08-pre-interview-checklist.md) — day-of mindset and setup.
