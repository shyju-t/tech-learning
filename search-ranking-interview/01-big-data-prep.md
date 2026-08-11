# 01 — Big Data Coding Round: Prep Guide

**The 60-second version:** This round is SQL + Spark applied to e-commerce data. The skills tested are joins (including skewed), aggregations, lookup tables, and pipeline design. The brief is explicit: syntax doesn't have to be perfect; *thinking* does. Show up with a framework — read schema, ask questions, sketch pseudocode, talk trade-offs, validate with a test case.

---

## The framework — how to approach any Big Data question

When the interviewer presents a problem, run this loop:

### 1. Read the schema and the goal (60 seconds)

Look at the inputs. What columns? What types? What grain (one row per click? per session? per day?). What's being asked for in the output?

Out loud:
> *"So we have a clicks table with `(user_id, item_id, timestamp, query)`, and an items table with `(item_id, category, price, seller_id)`. We want CTR by query and category. Let me confirm — one row per (query, category) per day in the output?"*

This 60 seconds is the highest-value time in the round.

### 2. Ask 1–3 clarifiers

Pick the highest-leverage:
- **Grain**: "What's the output row grain?"
- **Filtering**: "Should I exclude bots / null users / duplicate events?"
- **Time scope**: "Daily aggregation? Or all-time?"
- **Join behavior**: "Inner or left join — what if a click has no matching item?"
- **Skew**: "Is data skewed? Some queries way hotter than others?"
- **Volume**: "Roughly how many rows on each side?"

Don't ask all 6. Pick 1–3 most relevant.

### 3. Sketch the data flow

Pseudocode the steps before writing real code:

```
1. clicks → filter to last 30 days, deduplicate by (session_id, item_id)
2. items → broadcast (small lookup)
3. clicks join items → enriched clicks
4. group by (query, category) → count, distinct users
5. compute CTR
6. filter min impressions (e.g., > 100)
7. order by CTR desc, limit 100
```

Now you have a plan. Each step is small and testable.

### 4. Translate to SQL or Spark

Pick the medium they're testing on (the brief says either is fine; ask). Most candidates default to SQL — usually clearer. Spark for distributed-specific concerns (skew, broadcasts, partitioning).

### 5. Walk through with sample data

Pick 5–10 rows; trace them through. This catches off-by-one and grain mistakes before the interviewer does.

### 6. Discuss extensions / scale

Voice trade-offs:
- "If `clicks` is 10B rows, this works but takes hours. We could partition by date and process incrementally."
- "If `items` doesn't fit in memory, broadcast won't work — we'd need a sort-merge join."

---

## SQL fundamentals you need fluent

### Joins — the four kinds

```sql
-- INNER: only matched rows
SELECT * FROM clicks c JOIN items i ON c.item_id = i.id;

-- LEFT: all clicks; null when no item matches
SELECT * FROM clicks c LEFT JOIN items i ON c.item_id = i.id;

-- FULL OUTER: all rows from both sides
SELECT * FROM clicks c FULL OUTER JOIN items i ON c.item_id = i.id;

-- CROSS: cartesian product (rare; usually a sign of a missing condition)
SELECT * FROM small_table CROSS JOIN tiny_table;
```

Know which you're using. INNER drops unmatched; LEFT preserves the left side. The number of output rows is determined by the join type.

### Aggregations

```sql
SELECT
    query,
    COUNT(*) AS impressions,
    COUNT(DISTINCT user_id) AS unique_users,
    SUM(CASE WHEN clicked THEN 1 ELSE 0 END) AS clicks,
    AVG(price) AS avg_price,
    APPROX_COUNT_DISTINCT(user_id) AS approx_users  -- if available
FROM events
GROUP BY query
HAVING COUNT(*) > 100;
```

Know the difference: `COUNT(*)` vs `COUNT(col)` (skips nulls) vs `COUNT(DISTINCT col)` (slow!).

### Window functions — your secret weapon

Unranked candidates underuse window functions. Senior candidates reach for them.

```sql
-- Rank items by clicks within each query
SELECT
    query,
    item_id,
    clicks,
    ROW_NUMBER() OVER (PARTITION BY query ORDER BY clicks DESC) AS rank
FROM (...)
WHERE rank <= 10;

-- Cumulative sum
SELECT
    user_id,
    timestamp,
    SUM(amount) OVER (PARTITION BY user_id ORDER BY timestamp) AS running_total
FROM transactions;

-- Lag/lead — previous click time
SELECT
    user_id,
    timestamp,
    LAG(timestamp) OVER (PARTITION BY user_id ORDER BY timestamp) AS prev_ts,
    timestamp - LAG(timestamp) OVER (PARTITION BY user_id ORDER BY timestamp) AS delta
FROM clicks;

-- 7-day rolling window
SELECT
    date,
    SUM(events) OVER (
        ORDER BY date
        ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
    ) AS rolling_7day
FROM daily_counts;
```

The ranking ones (`ROW_NUMBER`, `RANK`, `DENSE_RANK`) come up constantly in MegaMart-style data work.

### CTEs for readability

```sql
WITH
    recent_clicks AS (
        SELECT user_id, item_id, query, timestamp
        FROM clicks
        WHERE date >= CURRENT_DATE - 30
    ),
    enriched AS (
        SELECT c.*, i.category, i.seller_id
        FROM recent_clicks c
        JOIN items i ON c.item_id = i.id
    ),
    aggregated AS (
        SELECT query, category, COUNT(*) AS clicks
        FROM enriched
        GROUP BY query, category
    )
SELECT * FROM aggregated WHERE clicks > 100 ORDER BY clicks DESC;
```

CTEs > nested subqueries every time. The interviewer can read your steps in order.

### Sessionization (the recurring MegaMart pattern)

```sql
-- Group consecutive clicks into sessions; new session if gap > 30 min
WITH gaps AS (
    SELECT
        user_id,
        timestamp,
        item_id,
        EXTRACT(EPOCH FROM (timestamp - LAG(timestamp) OVER (
            PARTITION BY user_id ORDER BY timestamp
        ))) AS gap_seconds
    FROM clicks
),
session_starts AS (
    SELECT
        *,
        CASE WHEN gap_seconds > 1800 OR gap_seconds IS NULL THEN 1 ELSE 0 END
            AS is_session_start
    FROM gaps
),
sessions AS (
    SELECT
        *,
        SUM(is_session_start) OVER (
            PARTITION BY user_id ORDER BY timestamp
        ) AS session_id
    FROM session_starts
)
SELECT user_id, session_id, MIN(timestamp) AS start, COUNT(*) AS click_count
FROM sessions
GROUP BY user_id, session_id;
```

The `LAG` + cumulative `SUM` pattern is the canonical sessionization recipe. Memorize it.

### Top-N per group

```sql
-- Top 5 items per query by clicks
SELECT * FROM (
    SELECT
        query, item_id, clicks,
        ROW_NUMBER() OVER (PARTITION BY query ORDER BY clicks DESC) AS rn
    FROM query_item_clicks
) WHERE rn <= 5;
```

`PARTITION BY` + `ROW_NUMBER` + outer filter. Standard pattern.

### Deduplication

```sql
-- Keep only the latest event per (user, item)
SELECT * FROM (
    SELECT
        *,
        ROW_NUMBER() OVER (PARTITION BY user_id, item_id ORDER BY timestamp DESC) AS rn
    FROM events
) WHERE rn = 1;
```

Window function with `ROW_NUMBER`. Often combined with `QUALIFY` in modern dialects (Snowflake, BigQuery):

```sql
SELECT * FROM events
QUALIFY ROW_NUMBER() OVER (PARTITION BY user_id, item_id ORDER BY timestamp DESC) = 1;
```

If the dialect supports `QUALIFY`, use it.

---

## Spark fundamentals

If they ask for Spark (or pseudocode), the patterns:

### DataFrame API basics

```python
from pyspark.sql import functions as F, Window

# Filter + select
clicks = spark.read.parquet("clicks/").filter(F.col("date") >= "2026-04-01")

# Join
enriched = clicks.join(items, clicks.item_id == items.id, "inner")

# Group + aggregate
agg = enriched.groupBy("query", "category").agg(
    F.count("*").alias("clicks"),
    F.countDistinct("user_id").alias("unique_users"),
)

# Window
w = Window.partitionBy("query").orderBy(F.desc("clicks"))
top = enriched.withColumn("rank", F.row_number().over(w)).filter(F.col("rank") <= 10)
```

### Broadcast joins (small lookup tables)

```python
# items is small enough to fit in memory of every executor
enriched = clicks.join(F.broadcast(items), "item_id")
```

When to use: lookup table is < few hundred MB. Massive speedup vs shuffle join — no shuffle. Spark may auto-broadcast tables under `spark.sql.autoBroadcastJoinThreshold` (default 10MB), but explicit `broadcast()` is clearer.

### Skewed join handling

The classic interview question. Three techniques (in order of likely preference):

#### Technique 1: Broadcast (if one side is small)

If the small side fits, broadcast it. No shuffle, no skew possible.

#### Technique 2: Adaptive Query Execution (AQE) — automatic

Spark 3.x+ has AQE on by default:

```python
spark.conf.set("spark.sql.adaptive.enabled", "true")
spark.conf.set("spark.sql.adaptive.skewJoin.enabled", "true")
```

AQE detects skew at runtime and splits skewed partitions automatically. Often "good enough." Mention it as the modern default.

#### Technique 3: Salting (manual, when you need control)

Add a random suffix to the join key to spread skewed values across partitions:

```python
# Add salt to the skewed side
SALT_BUCKETS = 50

clicks_salted = clicks.withColumn(
    "salt", (F.rand() * SALT_BUCKETS).cast("int")
)

# Replicate the small side across all salt buckets
items_replicated = items.crossJoin(
    spark.range(SALT_BUCKETS).withColumnRenamed("id", "salt")
)

# Join on the composite key (real_key, salt)
joined = clicks_salted.join(
    items_replicated,
    on=[clicks_salted.item_id == items_replicated.item_id,
        clicks_salted.salt == items_replicated.salt]
)
```

Salting fixes skew when the heavy side is too big to broadcast. Cost: the small side gets duplicated `N` times (where `N` is the salt bucket count). Trade-off: more work overall, but evenly distributed.

**Modern preference**: enable AQE first; fall back to salting only if AQE doesn't help.

### Partitioning for writes

```python
df.write.partitionBy("date", "country").parquet("output/")
```

Partitioning the output by frequently-filtered columns means downstream consumers can skip irrelevant partitions. Standard pattern for time-series data.

Don't over-partition: ~100 rows per partition file is bad. Aim for files in the 100MB–1GB range.

### Repartition vs coalesce

```python
df.repartition(200)              # full shuffle to 200 partitions
df.coalesce(10)                  # combine partitions to 10 (no shuffle)
df.repartition(50, "user_id")    # repartition by column for join optimization
```

- **`repartition(N)`**: full shuffle; use when you need balanced partitions or specific count.
- **`coalesce(N)`**: no shuffle; use to reduce partition count before write (avoids tiny output files).
- **`repartition(N, col)`**: hash-partition by column; useful before join/groupBy on the same column.

### Caching

```python
df.cache()    # persist in memory
df.persist(StorageLevel.MEMORY_AND_DISK)
```

Cache when you'll reuse a DataFrame multiple times. Don't cache by default — Spark's lineage handles single-use queries fine.

---

## Pipeline design fundamentals

If they ask "design a pipeline," here's the framework.

### The 5 questions of pipeline design

For any pipeline:

1. **What are the inputs?** Source, schema, volume, frequency, late-arrival behavior.
2. **What are the outputs?** Schema, grain, consumers, freshness SLA.
3. **What's the transformation?** Joins, aggregations, enrichments.
4. **How is it triggered?** Cron? Event? Streaming?
5. **What's the failure model?** Retries, idempotency, alerting, backfills.

A "ranking-features pipeline" example:

```
Inputs:
  - clicks/  (parquet, daily, ~1B rows/day, partitioned by date)
  - impressions/  (parquet, daily, ~10B rows/day)
  - listings/  (snapshot, daily, ~2B rows)
  - user_profiles/  (slowly changing, ~500M rows)

Outputs:
  - features/  (parquet, daily, ~5B rows of (query, item, features))
  - SLA: ready by 6am PT for next-day's training

Transformation:
  - Filter clicks/impressions to valid traffic
  - Join with listings on item_id
  - Aggregate to (query, item) grain over a 30-day window
  - Compute features: CTR, position bias, recency, price
  - Join with user_profiles for personalization features
  - Write partitioned by date

Trigger: Airflow DAG, runs at 1am PT, depends on clicks_daily and listings_snapshot

Failure handling:
  - Idempotent writes (overwrite the partition)
  - Retry policy: 3 retries, exponential backoff
  - Alert: PagerDuty if SLA misses 6am
  - Quality checks: row count within ±10% of yesterday; null rate < 1% per feature
```

Mention all 5 areas. Going deep on transformation while ignoring failure handling is a junior signal.

### Idempotency

A pipeline is idempotent if running it twice produces the same result as running it once.

```python
# Bad: appends, so re-runs duplicate data
df.write.mode("append").parquet("output/")

# Good: overwrites the affected partition
df.write.mode("overwrite").partitionBy("date").parquet("output/")
```

Idempotency lets you safely retry, backfill, and recover from partial failures. Always design for it.

### Backfills

If yesterday's pipeline broke, you re-run for that date. Idempotent design makes this trivial:

```python
# Re-run for a specific date
date = "2026-05-05"
df.filter(F.col("date") == date).write.mode("overwrite").parquet(f"output/date={date}")
```

If you have to re-run a week, run 7 daily jobs (parallel where possible).

### Quality checks

Common checks on output:
- **Row count**: within ±X% of the previous day.
- **Null rate**: per column, below a threshold.
- **Distribution**: numeric columns within expected ranges (mean, p99).
- **Cardinality**: distinct values of categorical columns within expected range.

Implement as assertions in the pipeline; alert on failure.

---

## Common e-commerce data shapes

Knowing these by heart saves time during the interview.

### Clicks / impressions / conversions

```
impressions: (timestamp, user_id, query, item_id, position, session_id)
clicks:      (timestamp, user_id, query, item_id, position, session_id)
purchases:   (timestamp, user_id, item_id, amount, currency)
```

Position bias matters: clicks at position 1 are far more common than position 10. Many features and metrics correct for this.

### Listings / items

```
listings: (item_id, title, category, price, seller_id, created_at, status, ...)
```

Slowly changing — you usually have daily snapshots.

### Users / sellers

```
users: (user_id, country, signup_date, total_purchases, ...)
sellers: (seller_id, country, total_listings, rating, ...)
```

Lookup tables — usually small enough to broadcast.

### Queries

```
queries: (query, normalized_query, intent, popular_categories, ...)
```

Smaller dimension table.

When the problem mentions "search clicks," "ranking events," or "user activity," picture this canonical shape. Most questions will look like a variation.

---

## Common features in ranking pipelines

Even though this round is data-engineering-focused, knowing the *shape* of ranking features is useful — it tells you what aggregations to expect.

| Feature | Computation |
|---------|-------------|
| Item CTR (last 30d) | `clicks / impressions` per item |
| Query–item CTR | `clicks / impressions` per (query, item) |
| Position-corrected CTR | adjust CTR by expected click rate per position |
| User affinity | clicks per (user, category) over a window |
| Seller rating | average rating from reviews |
| Item recency | `now - listing_created_at` |
| Price competitiveness | item price relative to category median |

These are typical aggregations; many interview questions are simplified versions of computing one of them.

---

## Common pitfalls in this round

### Diving into syntax before clarifying

```python
# Candidate hears "compute CTR" and immediately:
df.groupBy("item_id").agg(...)
```

Without confirming grain, time window, filtering. Wrong assumption = wrong code.

### Picking SQL when Spark is asked (or vice versa)

The brief allows either. But if they specifically say "in Spark," don't write SQL only. Use the DataFrame API.

### Forgetting null handling

```sql
-- Wrong: counts nulls as a category
SELECT category, COUNT(*) FROM items GROUP BY category;

-- If category can be null, ask: "Do we want null as its own group?"
SELECT COALESCE(category, '__null__') AS category, COUNT(*)
FROM items GROUP BY 1;
```

Always explicit about null behavior.

### Not handling skew when explicitly asked

If the brief mentions "skewed data," you *must* address it. Even if you'd default to "let AQE handle it," voice that. Don't skip the topic.

### Joining without considering the cardinality

```sql
SELECT * FROM clicks c JOIN sessions s ON c.user_id = s.user_id;
```

If a user has 100 sessions, this multiplies rows 100x. Always think about the join's cardinality.

### Slow `COUNT(DISTINCT)`

`COUNT(DISTINCT user_id)` over billions of rows is brutal. Use approximate:

```sql
APPROX_COUNT_DISTINCT(user_id)    -- HyperLogLog-based; < 1% error, 100x faster
```

Or pre-aggregate with `MAP` / `BITMAP`.

### Forgetting to discuss scale

For a billion-row pipeline, "this should be fast" is wrong without context. Mention partition strategy, expected runtime, and what changes at 10x scale.

### Not validating with a test case

Don't submit code without a mental walk-through. "Let me trace 5 sample rows: a click on item A from user X. Goes through filter, joins items, aggregates..." — this catches off-by-one and grain mistakes.

---

## What "good" looks like in this round

By minute 50 of 60, you should have:

- ✓ Correct, clear SQL or pseudocode for the main problem.
- ✓ At least one trade-off discussion (broadcast vs shuffle; AQE vs salting; daily vs streaming).
- ✓ A test case walked through.
- ✓ One quality / monitoring concern mentioned.
- ✓ A note on what would change at 10x scale.

What "great" looks like:
- ✓ All the above, plus
- ✓ A mention of idempotency and backfill strategy.
- ✓ A mention of pipeline observability (lag, freshness, anomaly checks).
- ✓ A clean handoff: "If we had more time, I'd extend this to handle X."

The first round you might not get to "great" — that's fine. Aim for "good"; "great" is a bonus.

---

## Interview-ready checklist for Big Data Coding

- [ ] You can read a schema and ask 1–3 high-leverage clarifiers.
- [ ] You're fluent with `JOIN`, `GROUP BY`, `ROW_NUMBER`, `LAG`, `SUM OVER`, CTEs.
- [ ] You can write the sessionization pattern from memory.
- [ ] You can write top-N-per-group from memory.
- [ ] You can explain skewed joins and three mitigations (broadcast, AQE, salting).
- [ ] You can sketch a pipeline with the 5 questions framework.
- [ ] You discuss idempotency and backfill on demand.
- [ ] You mention `APPROX_COUNT_DISTINCT` for billion-row distinct counts.
- [ ] You think out loud throughout.

---

**Next up:** [`02-big-data-question-bank.md`](02-big-data-question-bank.md) — 15 worked problems.
