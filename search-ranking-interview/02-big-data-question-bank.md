# 02 — Big Data Question Bank

15 problems with worked solutions, drawn from the patterns MegaMart tends to use. For each: the problem, clarifying questions, the solution (SQL by default; Spark when distributed concerns dominate), and the extensions.

**How to use:** Set a 25-min timer. Solve cold, talking out loud. Then read the solution. Note the gap between your answer and the worked one — that's your study target.

---

## Problem 1: Top items by CTR per query

**Problem:**
> *Given an `events` table with `(timestamp, user_id, query, item_id, event_type)` where `event_type` is `'impression'` or `'click'`, find the top 5 items by CTR per query, considering only the last 30 days, and only (query, item) pairs with at least 100 impressions.*

**Clarifying questions:**
- Output grain: one row per (query, item) ranked, or one row per query with a list?
- "Top 5" — by CTR, breaking ties on impression count?
- What's "last 30 days" — relative to today, or relative to data freshness?

**Solution (SQL):**

```sql
WITH agg AS (
    SELECT
        query,
        item_id,
        COUNT_IF(event_type = 'impression') AS impressions,
        COUNT_IF(event_type = 'click') AS clicks
    FROM events
    WHERE timestamp >= CURRENT_DATE - INTERVAL '30' DAY
    GROUP BY query, item_id
    HAVING COUNT_IF(event_type = 'impression') >= 100
),
ranked AS (
    SELECT
        query, item_id, impressions, clicks,
        clicks::FLOAT / impressions AS ctr,
        ROW_NUMBER() OVER (
            PARTITION BY query
            ORDER BY clicks::FLOAT / impressions DESC, impressions DESC
        ) AS rn
    FROM agg
)
SELECT query, item_id, impressions, clicks, ctr
FROM ranked
WHERE rn <= 5
ORDER BY query, rn;
```

Notes:
- `COUNT_IF(...)` (Snowflake / Trino syntax). For other dialects: `SUM(CASE WHEN ... THEN 1 ELSE 0 END)`.
- The `HAVING` clause filters before window function.
- Tie-breaking on `impressions DESC` — popular items win in ties.
- Cast to `FLOAT` to avoid integer division.

**Extensions:**
- **Position bias correction**: subtract baseline CTR by position. Track impressions and clicks separately by position, compute expected CTR, divide.
- **Time decay**: weight recent events more (`exp(-days_ago / 7)`).
- **Statistical confidence**: filter on Wilson score lower bound, not raw CTR, to handle low-impression noise.

---

## Problem 2: Sessionize click events

**Problem:**
> *Group user clicks into sessions where consecutive clicks (sorted by timestamp) belong to the same session if the gap is ≤ 30 minutes. Output: `(user_id, session_id, session_start, session_end, click_count)`.*

**Clarifying questions:**
- Is `session_id` user-scoped or globally unique?
- Open sessions (no end yet) — include or exclude?

**Solution (SQL):**

```sql
WITH gaps AS (
    SELECT
        user_id,
        timestamp,
        EXTRACT(EPOCH FROM (
            timestamp - LAG(timestamp) OVER (PARTITION BY user_id ORDER BY timestamp)
        )) AS gap_seconds
    FROM clicks
),
flagged AS (
    SELECT
        *,
        CASE WHEN gap_seconds > 1800 OR gap_seconds IS NULL THEN 1 ELSE 0 END
            AS is_session_start
    FROM gaps
),
with_session AS (
    SELECT
        *,
        SUM(is_session_start) OVER (
            PARTITION BY user_id ORDER BY timestamp
        ) AS session_id_within_user
    FROM flagged
)
SELECT
    user_id,
    session_id_within_user AS session_id,
    MIN(timestamp) AS session_start,
    MAX(timestamp) AS session_end,
    COUNT(*) AS click_count
FROM with_session
GROUP BY user_id, session_id_within_user;
```

The trick: `LAG` to compute gap, mark new sessions as `1` else `0`, cumulative `SUM` becomes the session ID.

**Extensions:**
- **Globally unique session IDs**: `user_id || '-' || session_id` or hash.
- **Different gap thresholds per user type** (e.g., logged-in vs anonymous): join with users, use a CASE for threshold.
- **Streaming**: same logic but in a streaming context — needs state per user, watermarks for closing sessions.

---

## Problem 3: Skewed join — clicks against user_profiles

**Problem:**
> *Join a `clicks` table (10B rows; some users have millions of clicks, most have 10s) against `user_profiles` (200M rows). The naive join is slow. How would you handle it?*

**Clarifying questions:**
- Is `user_profiles` small enough to broadcast?
- Do we need all clicks, or can we filter first?
- What's the output grain — enriched click rows?

**Solution (Spark, with discussion):**

```python
from pyspark.sql import functions as F

# Approach 1: Broadcast (if user_profiles is small enough — ~200M rows × ~100 bytes ≈ 20GB; usually too big)
# Skip; not feasible at this size.

# Approach 2: Adaptive Query Execution (let Spark handle it)
spark.conf.set("spark.sql.adaptive.enabled", "true")
spark.conf.set("spark.sql.adaptive.skewJoin.enabled", "true")

clicks.join(user_profiles, "user_id", "inner")
# AQE detects skewed partitions at runtime and splits them.

# Approach 3: Salting (manual)
# Add a random salt 0..N-1 to clicks; replicate user_profiles N times with each salt.
N_SALT = 50

clicks_salted = clicks.withColumn("salt", (F.rand() * N_SALT).cast("int"))

profiles_replicated = user_profiles.crossJoin(
    spark.range(N_SALT).withColumnRenamed("id", "salt")
)

joined = clicks_salted.join(
    profiles_replicated,
    (clicks_salted.user_id == profiles_replicated.user_id) &
    (clicks_salted.salt == profiles_replicated.salt),
    "inner"
)
```

**Discussion to voice:**
- "First, I'd check if user_profiles is small enough to broadcast — at 200M rows × ~100 bytes that's ~20GB, probably too big."
- "Modern Spark with AQE handles many skew cases automatically. I'd enable that first and measure."
- "If AQE isn't enough — say a single user has 100M clicks — I'd salt. Pick salt buckets based on the heaviest key (50 here is rough)."
- "Salting trades duplicated work on the small side for evenly distributed work overall."

**Extensions:**
- **Salt only the heavy keys** (skew-aware salting): identify the top-K skewed user_ids; salt only their rows. Less duplication overall.
- **Two-stage aggregation**: instead of joining, partial-aggregate clicks per user first, then join the aggregated form.

---

## Problem 4: Daily ranking-features pipeline

**Problem:**
> *Design a daily pipeline that produces (query, item, feature_vector) tuples used to train the ranking model. Inputs: clicks (1B/day), impressions (10B/day), listings (2B daily snapshot). Output: training data ready by 6am PT.*

**Clarifying questions:**
- What's "feature_vector" — give me 3 example features?
- What's the training window — last 30 days?
- Streaming or strict batch?

**Solution (pseudocode + design):**

```
INPUTS
  clicks/date=YYYY-MM-DD/ (parquet, partitioned by date)
  impressions/date=YYYY-MM-DD/
  listings/date=YYYY-MM-DD/  (daily snapshot)

OUTPUT
  training_features/date=YYYY-MM-DD/  (parquet)

DAG (Airflow):
  T-0: ingestion_clicks_daily → ingestion_impressions_daily → ingestion_listings_daily
  T-1: features_pipeline (depends on all 3)
       Steps:
         1. Filter to valid traffic (exclude bots; exclude duplicates within session_id)
         2. Aggregate impressions per (query, item) over 30-day window
         3. Aggregate clicks per (query, item) over 30-day window
         4. Compute CTR with position correction and minimum-impression threshold
         5. Join with listings (broadcast — listings is per-day snapshot, ~2B rows but only relevant items)
         6. Compute item-level features: price-vs-category-median, recency, seller rating
         7. Join with user-affinity (separate pipeline) for personalization features
         8. Write to training_features/date=YYYY-MM-DD/
  T-2: quality_checks (row count, null rate, distribution)
  T-3: alert if checks fail; success → trigger downstream training

PARTITIONING
  Output partitioned by date; downstream training reads last N days.

IDEMPOTENCY
  Step 8 uses overwrite mode for the partition. Re-running the day overwrites cleanly.

BACKFILL
  Re-run with --date=YYYY-MM-DD; targets one partition; safe.

FAILURE
  Per-step retries (3x exponential backoff).
  SLA: 6am PT. Alert if features_pipeline finishes after 5:30am.
  Job dashboards: lag, freshness, row counts, null rates.
```

**Discussion to voice:**
- "I'd partition the output by date so downstream training can read just the dates it needs."
- "30-day aggregations with daily output means we re-aggregate each day; could optimize with incremental aggregates if needed."
- "Quality checks at the end — row count within ±10% of yesterday catches obvious breakage."

**Extensions:**
- **Incremental features** (don't re-aggregate from scratch): maintain a 30-day rolling state, decrement old days, add new.
- **Streaming impressions**: ingest live but materialize daily — Lambda architecture.
- **Feature store**: write features to a serving DB so online inference matches offline training.

---

## Problem 5: Detect bot users

**Problem:**
> *Given `events`, identify likely bot users — characteristics include high click rate, low purchase rate, and unusual user-agent patterns. Output a list of suspect user_ids.*

**Clarifying questions:**
- What threshold counts as "high"?
- Do we have user-agent column in events?
- Is this batch (one-time) or recurring?

**Solution (SQL):**

```sql
WITH user_stats AS (
    SELECT
        user_id,
        COUNT_IF(event_type = 'click') AS clicks,
        COUNT_IF(event_type = 'purchase') AS purchases,
        COUNT(DISTINCT user_agent) AS distinct_user_agents,
        COUNT(DISTINCT DATE_TRUNC('hour', timestamp)) AS hours_active,
        MIN(timestamp) AS first_seen,
        MAX(timestamp) AS last_seen
    FROM events
    WHERE timestamp >= CURRENT_DATE - INTERVAL '30' DAY
    GROUP BY user_id
),
suspect AS (
    SELECT *,
        CASE
            WHEN clicks > 1000 AND purchases = 0 THEN 'high_clicks_no_purchase'
            WHEN clicks > 500 AND distinct_user_agents > 10 THEN 'multiple_user_agents'
            WHEN hours_active > 12 AND clicks / hours_active > 100 THEN 'unnatural_pace'
            ELSE NULL
        END AS bot_reason
    FROM user_stats
)
SELECT user_id, clicks, purchases, distinct_user_agents, bot_reason
FROM suspect
WHERE bot_reason IS NOT NULL
ORDER BY clicks DESC;
```

**Discussion to voice:**
- "These thresholds are arbitrary; in practice we'd calibrate against a labeled set."
- "More robust: train a classifier on labeled bot/human data. But for a heuristic first pass, rules give us 80%."
- "We'd want to whitelist legitimate high-volume users (research crawlers, MegaMart-internal)."

**Extensions:**
- **Statistical**: z-score user activity against population mean — flag outliers.
- **Click pattern analysis**: bots often have suspiciously regular timing.
- **Joint detection across signals**: same IP, same UA, similar timing patterns.

---

## Problem 6: Position bias correction

**Problem:**
> *Click-through rate naively biases toward top positions. Compute "position-corrected CTR" — the CTR an item would have if shown uniformly across positions.*

**Clarifying questions:**
- Do you have impressions broken out by position?
- Are we computing per query or globally?

**Solution (SQL):**

```sql
WITH position_stats AS (
    -- Average CTR by position (across all items) — the "expected" CTR per position
    SELECT
        position,
        COUNT_IF(event_type = 'click')::FLOAT / COUNT_IF(event_type = 'impression') AS expected_ctr
    FROM events
    GROUP BY position
),
item_position_stats AS (
    -- Per (query, item, position): impressions and clicks
    SELECT
        query,
        item_id,
        position,
        COUNT_IF(event_type = 'click') AS clicks,
        COUNT_IF(event_type = 'impression') AS impressions
    FROM events
    GROUP BY query, item_id, position
),
corrected AS (
    SELECT
        i.query,
        i.item_id,
        SUM(i.clicks) AS total_clicks,
        SUM(i.impressions) AS total_impressions,
        SUM(i.clicks)::FLOAT / SUM(i.impressions) AS raw_ctr,
        -- Expected clicks if this item had average per-position behavior
        SUM(i.impressions * p.expected_ctr) AS expected_clicks,
        SUM(i.clicks)::FLOAT / NULLIF(SUM(i.impressions * p.expected_ctr), 0) AS corrected_ctr
    FROM item_position_stats i
    JOIN position_stats p ON i.position = p.position
    GROUP BY i.query, i.item_id
)
SELECT *
FROM corrected
WHERE total_impressions >= 100
ORDER BY corrected_ctr DESC;
```

The math: corrected = (actual clicks) / (clicks expected if just by position). If `corrected_ctr > 1`, item over-performs its positions; if `< 1`, under-performs.

**Discussion to voice:**
- "This is a simple version of position-bias correction. Real systems use causal inference frameworks like inverse propensity scoring."
- "The expected_ctr per position assumes user behavior is the same across queries — usually approximately true."

**Extensions:**
- **Per-query position model**: compute expected_ctr per (query, position) for query-specific bias.
- **More principled**: implement IPW (inverse propensity weighting) using a position-aware propensity model.

---

## Problem 7: Slowly Changing Dimension (SCD Type 2) — sellers

**Problem:**
> *The `sellers` table is updated occasionally — name, country, rating change over time. Design an SCD Type 2 history table and a query to get the seller info as-of any historical date.*

**Clarifying questions:**
- How often do sellers change?
- Is the source append-only or do we get full snapshots?
- Is point-in-time query the only access pattern, or also "current state"?

**Solution:**

Schema for history:

```sql
CREATE TABLE sellers_history (
    seller_id BIGINT,
    name VARCHAR,
    country VARCHAR,
    rating FLOAT,
    valid_from TIMESTAMP,
    valid_to TIMESTAMP,    -- NULL means current
    is_current BOOLEAN
);
```

Each version of a seller is a row; `valid_from` and `valid_to` define its time window.

Daily SCD update logic (pseudocode):

```sql
-- Step 1: Identify changes between today's snapshot and current rows
WITH today AS (
    SELECT seller_id, name, country, rating
    FROM sellers_snapshot WHERE date = CURRENT_DATE
),
current AS (
    SELECT seller_id, name, country, rating
    FROM sellers_history WHERE is_current = TRUE
),
changes AS (
    SELECT t.* FROM today t
    LEFT JOIN current c USING (seller_id)
    WHERE c.seller_id IS NULL    -- new
       OR (t.name, t.country, t.rating) <> (c.name, c.country, c.rating)    -- changed
)

-- Step 2: Close out old current rows for changed sellers
UPDATE sellers_history
SET valid_to = CURRENT_DATE, is_current = FALSE
WHERE is_current = TRUE
  AND seller_id IN (SELECT seller_id FROM changes);

-- Step 3: Insert new current rows
INSERT INTO sellers_history
SELECT seller_id, name, country, rating, CURRENT_DATE, NULL, TRUE
FROM changes;
```

Point-in-time query:

```sql
SELECT *
FROM sellers_history
WHERE seller_id = 12345
  AND valid_from <= '2026-04-01'
  AND (valid_to IS NULL OR valid_to > '2026-04-01');
```

**Discussion to voice:**
- "SCD Type 2 keeps full history at the cost of extra rows. Type 1 overwrites; Type 4 keeps current + history table separately."
- "For point-in-time joins (e.g., 'enrich a click with the seller info as-of click time'), this is essential — you don't want today's seller rating biasing yesterday's click."

**Extensions:**
- **As-of join in queries**: SQL doesn't natively express "join on as-of time"; the WHERE form is standard.
- **Indexing**: index on `(seller_id, valid_from)` for efficient point-in-time lookups.

---

## Problem 8: Funnel analysis (impressions → clicks → purchases)

**Problem:**
> *For each query in the last 7 days, compute: impressions, clicks, purchases. Output the funnel conversion rates.*

**Clarifying questions:**
- Are purchases attributed to the query that drove the click, or to whatever the user did later?
- Same-session attribution, or any time within X hours?

**Solution (SQL, with same-session attribution):**

```sql
WITH events_7d AS (
    SELECT user_id, session_id, query, item_id, event_type, timestamp
    FROM events
    WHERE timestamp >= CURRENT_DATE - INTERVAL '7' DAY
),
clicks AS (
    SELECT DISTINCT session_id, query, item_id
    FROM events_7d
    WHERE event_type = 'click'
),
impressions AS (
    SELECT query, COUNT(*) AS imps
    FROM events_7d
    WHERE event_type = 'impression'
    GROUP BY query
),
purchases AS (
    -- Purchases attributed to the click in the same session
    SELECT c.query, COUNT(DISTINCT p.session_id) AS converted_sessions
    FROM clicks c
    JOIN events_7d p
        ON c.session_id = p.session_id
        AND c.item_id = p.item_id
        AND p.event_type = 'purchase'
    GROUP BY c.query
),
click_count AS (
    SELECT query, COUNT(*) AS clicks
    FROM clicks
    GROUP BY query
)
SELECT
    i.query,
    i.imps,
    COALESCE(c.clicks, 0) AS clicks,
    COALESCE(p.converted_sessions, 0) AS purchases,
    COALESCE(c.clicks, 0)::FLOAT / NULLIF(i.imps, 0) AS ctr,
    COALESCE(p.converted_sessions, 0)::FLOAT / NULLIF(c.clicks, 0) AS click_to_purchase_rate
FROM impressions i
LEFT JOIN click_count c USING (query)
LEFT JOIN purchases p USING (query)
ORDER BY i.imps DESC;
```

**Discussion to voice:**
- "Attribution model matters — same-session is conservative; some platforms use 30-day attribution windows."
- "DISTINCT session_id avoids double-counting clicks within the same session."
- "NULLIF prevents div-by-zero on rare queries."

**Extensions:**
- **Multi-touch attribution**: a purchase touches multiple queries; assign credit (last-click, first-click, linear).
- **Statistical significance**: confidence intervals on conversion rates for queries with low volume.

---

## Problem 9: Compute query–item co-click matrix

**Problem:**
> *Two items are "co-clicked" if the same user clicked both within a session. Output the top 10 co-clicked pairs per item, used for "you might also like."*

**Clarifying questions:**
- Within session only, or also across sessions?
- Any threshold (min co-click count) for inclusion?
- Symmetric pairs: count (A, B) and (B, A) separately or combine?

**Solution (SQL, within-session, combined symmetric pairs):**

```sql
WITH session_clicks AS (
    SELECT DISTINCT session_id, item_id
    FROM clicks
),
pairs AS (
    SELECT
        a.item_id AS item_a,
        b.item_id AS item_b,
        COUNT(*) AS co_click_count
    FROM session_clicks a
    JOIN session_clicks b
        ON a.session_id = b.session_id
        AND a.item_id < b.item_id    -- avoid duplicates and self-pairs
    GROUP BY a.item_id, b.item_id
    HAVING COUNT(*) >= 5
),
ranked AS (
    -- For each item_a, get top 10 item_b's
    SELECT
        item_a, item_b, co_click_count,
        ROW_NUMBER() OVER (PARTITION BY item_a ORDER BY co_click_count DESC) AS rn
    FROM (
        -- Symmetric: also include (b, a) views
        SELECT item_a, item_b, co_click_count FROM pairs
        UNION ALL
        SELECT item_b, item_a, co_click_count FROM pairs
    )
)
SELECT item_a, item_b, co_click_count
FROM ranked
WHERE rn <= 10;
```

**Discussion to voice:**
- "The `a.item_id < b.item_id` trick avoids duplicates and self-pairs in one go."
- "This is O(N^2) per session in worst case — for sessions with many clicks, it's expensive."
- "Real co-click systems use frequent-itemset mining or matrix factorization at scale."

**Extensions:**
- **Pruning**: cap session length to top-K items by recency; keeps the join small.
- **Approximate**: use MinHash to bucket items by user-click similarity, then exact-count within buckets.
- **Confidence**: use Pointwise Mutual Information (PMI) instead of raw count to find genuine associations.

---

## Problem 10: Late-arriving events

**Problem:**
> *Events sometimes arrive 1–6 hours late due to mobile-app sync or upstream pipeline delays. The daily features pipeline runs at midnight. How do you handle late events?*

**Clarifying questions:**
- Is "1–6 hours late" the upper bound, or are there longer tails?
- Do downstream consumers expect data to be "final" at midnight, or is later refresh OK?
- What's the freshness SLA?

**Solution (design):**

Three approaches:

### Approach 1: Wait for late data

Run pipeline at, say, 3am instead of midnight, giving most events time to arrive. Simple but delays the freshness SLA.

### Approach 2: Run twice — initial pass + re-run

```
Daily pipeline at midnight: produces "preliminary" output.
Daily pipeline at 6am: re-runs for yesterday with new late data.

Downstream: consumers know about the "preliminary" → "final" transition, refresh on 6am.
```

Cost: extra computation; consumer complexity.

### Approach 3: Watermarks (streaming-style)

Use a "watermark" — the time before which we consider data complete. Late events past the watermark are dropped (or routed to a separate "late" output for separate handling).

```python
# Spark Structured Streaming style
events_with_watermark = events.withWatermark("event_time", "6 hours")

# 6-hour late tolerance; data after watermark is dropped
windowed = events_with_watermark.groupBy(
    F.window("event_time", "1 day"),
    "query"
).count()
```

**Discussion to voice:**
- "Approach 1 (delayed run) is simplest; Approach 3 (streaming with watermarks) is most principled but requires streaming infrastructure."
- "For batch with daily output, Approach 2 is the usual compromise: produce 'preliminary' early, refresh later."
- "Need to decide: is dropping 6h-late events acceptable? For features used in next-day training, probably yes. For revenue dashboards, probably not."

**Extensions:**
- **Lambda architecture**: streaming layer for fresh-but-incomplete; batch layer for complete-but-delayed; serving layer merges.
- **Exactly-once processing**: idempotent writes + dedupe windows.

---

## Problem 11: Compute monthly active users (MAU) over time

**Problem:**
> *For each day in the last 90 days, compute the number of unique users active in the trailing 30 days.*

**Clarifying questions:**
- "Active" = had any event? Or specifically clicks/purchases?
- Output: one row per date, or for specific dates?

**Solution (SQL with window):**

```sql
WITH user_active_days AS (
    SELECT DISTINCT user_id, DATE(timestamp) AS active_date
    FROM events
    WHERE timestamp >= CURRENT_DATE - INTERVAL '120' DAY    -- buffer for the 30-day window
),
date_user AS (
    -- For each (date, user), did they have activity in the trailing 30 days?
    SELECT
        d.date,
        u.user_id,
        MAX(CASE
            WHEN ad.active_date BETWEEN d.date - INTERVAL '29' DAY AND d.date THEN 1
            ELSE 0
        END) AS was_active
    FROM (SELECT generate_series(CURRENT_DATE - INTERVAL '90' DAY, CURRENT_DATE, INTERVAL '1' DAY)::DATE AS date) d
    CROSS JOIN (SELECT DISTINCT user_id FROM user_active_days) u
    LEFT JOIN user_active_days ad ON u.user_id = ad.user_id
    GROUP BY d.date, u.user_id
)
SELECT date, SUM(was_active) AS mau
FROM date_user
GROUP BY date
ORDER BY date;
```

This is *expensive* — `dates × users × user_active_days`. For real systems:

```sql
-- Cleaner approach: for each user, find their first and last active dates in any rolling window
-- Use array_agg of distinct active dates, then check if any falls in the window
```

Or pre-aggregate to user-level:

```sql
WITH user_active AS (
    SELECT user_id, DATE(timestamp) AS active_date
    FROM events
    GROUP BY user_id, active_date
)
SELECT
    d.date,
    COUNT(DISTINCT u.user_id) AS mau
FROM (SELECT generate_series(...)) d
JOIN user_active u
  ON u.active_date BETWEEN d.date - INTERVAL '29' DAY AND d.date
GROUP BY d.date;
```

**Discussion to voice:**
- "For 100M+ users and 90 days, this is heavy. Production systems pre-aggregate per-user activity into bitmaps or HyperLogLog sketches by date."
- "HyperLogLog (HLL) gives you counts of distinct users per date with merge — you can union HLLs across a 30-day window for a daily rolling count."

**Extensions:**
- **HLL**: `HLL_COUNT.MERGE(HLL_AGG(user_id))` over a window. Fast, approximate, mergeable.
- **Bitmap**: for smaller user spaces, RoaringBitmap can compute exact MAU efficiently.

---

## Problem 12: Compute user affinity scores

**Problem:**
> *For each (user, category) pair, compute an "affinity score" — how much this user clicks on items of this category, normalized for both the user's overall activity and the category's overall popularity.*

**Clarifying questions:**
- Which normalization? PMI? Simple ratio?
- Time window?
- Min activity threshold?

**Solution (SQL with PMI):**

```sql
WITH user_cat AS (
    SELECT
        c.user_id,
        i.category,
        COUNT(*) AS clicks
    FROM clicks c
    JOIN items i ON c.item_id = i.id
    WHERE c.timestamp >= CURRENT_DATE - INTERVAL '30' DAY
    GROUP BY c.user_id, i.category
),
totals AS (
    SELECT SUM(clicks) AS total_clicks FROM user_cat
),
user_total AS (
    SELECT user_id, SUM(clicks) AS user_clicks FROM user_cat GROUP BY user_id
),
cat_total AS (
    SELECT category, SUM(clicks) AS cat_clicks FROM user_cat GROUP BY category
)
SELECT
    uc.user_id,
    uc.category,
    uc.clicks,
    uc.clicks::FLOAT / ut.user_clicks AS user_share,
    ct.cat_clicks::FLOAT / t.total_clicks AS cat_baseline,
    LN(
        (uc.clicks::FLOAT / ut.user_clicks) / NULLIF(ct.cat_clicks::FLOAT / t.total_clicks, 0)
    ) AS pmi_score
FROM user_cat uc
JOIN user_total ut USING (user_id)
JOIN cat_total ct USING (category)
CROSS JOIN totals t
WHERE uc.clicks >= 5;
```

PMI = log( P(category | user) / P(category) ). Positive PMI = user prefers this category more than average; negative = less.

**Discussion to voice:**
- "PMI is one option; raw ratio is simpler but misses popular categories."
- "Need a min-clicks threshold to avoid noisy scores from low-activity users."
- "For ranking model, this could be a feature: 'user_X_category_affinity'."

---

## Problem 13: Detect sudden traffic drops per query

**Problem:**
> *Build a query that flags queries whose impression count today is significantly below the trailing 7-day average.*

**Clarifying questions:**
- Define "significantly" — z-score threshold?
- Output one row per flagged query?

**Solution (SQL):**

```sql
WITH daily AS (
    SELECT query, DATE(timestamp) AS date, COUNT(*) AS impressions
    FROM events
    WHERE event_type = 'impression'
      AND timestamp >= CURRENT_DATE - INTERVAL '14' DAY
    GROUP BY query, DATE(timestamp)
),
stats AS (
    SELECT
        query,
        date,
        impressions,
        AVG(impressions) OVER (
            PARTITION BY query ORDER BY date
            ROWS BETWEEN 7 PRECEDING AND 1 PRECEDING
        ) AS trailing_7d_avg,
        STDDEV(impressions) OVER (
            PARTITION BY query ORDER BY date
            ROWS BETWEEN 7 PRECEDING AND 1 PRECEDING
        ) AS trailing_7d_stddev
    FROM daily
)
SELECT
    query,
    impressions AS today_impressions,
    trailing_7d_avg,
    trailing_7d_stddev,
    (impressions - trailing_7d_avg) / NULLIF(trailing_7d_stddev, 0) AS z_score
FROM stats
WHERE date = CURRENT_DATE
  AND trailing_7d_stddev > 0
  AND (impressions - trailing_7d_avg) / NULLIF(trailing_7d_stddev, 0) < -2.5
ORDER BY z_score ASC;
```

**Discussion to voice:**
- "Z-score threshold of -2.5 is a starting point; tune based on false-positive rate."
- "Need a min-volume threshold or low-traffic queries trigger spuriously."
- "Could extend to anomaly detection per (query, geography) for more granularity."

---

## Problem 14: Rolling 30-day distinct users per query

**Problem:**
> *For each query, on each day, compute the number of distinct users who searched it in the trailing 30 days.*

**Solution (with HLL approximation):**

```sql
-- Approximate using HLL (BigQuery / Snowflake style; syntax varies)
WITH daily_hll AS (
    SELECT
        query,
        DATE(timestamp) AS date,
        HLL_COUNT.INIT(user_id) AS users_hll    -- BigQuery
    FROM events
    WHERE event_type = 'search'
    GROUP BY query, DATE(timestamp)
),
rolling AS (
    SELECT
        query,
        date,
        HLL_COUNT.EXTRACT(
            HLL_COUNT.MERGE_PARTIAL(users_hll) OVER (
                PARTITION BY query ORDER BY date
                ROWS BETWEEN 29 PRECEDING AND CURRENT ROW
            )
        ) AS rolling_distinct_users
    FROM daily_hll
)
SELECT * FROM rolling;
```

Or with `APPROX_COUNT_DISTINCT` if your dialect doesn't support HLL window merging:

```sql
SELECT
    query,
    date,
    APPROX_COUNT_DISTINCT(user_id) OVER (
        PARTITION BY query ORDER BY date
        ROWS BETWEEN 29 PRECEDING AND CURRENT ROW
    ) AS rolling_distinct_users
FROM events;
```

(Note: not all dialects support APPROX_COUNT_DISTINCT in window functions; check the docs.)

**Discussion to voice:**
- "Exact distinct over a 30-day window per query is O(N×30) per query. HLL gives ~1% error at a fraction of the compute."
- "The mergeability of HLL is the unlock for window-style rolling distinct counts."

---

## Problem 15: Design a feature backfill

**Problem:**
> *We just deployed a new feature pipeline. We need to backfill the last 6 months of features for retraining. Inputs: daily click logs, listings snapshots. How do you do this efficiently?*

**Clarifying questions:**
- Cluster cost considerations?
- Is the data still available going back 6 months?
- Time pressure?

**Solution (design):**

```
PLAN

1. Verify input availability for all 180 days.
   - Run a smoke check: list partitions, count rows, sanity-check ranges.
   - If gaps: decide whether to skip those days, interpolate, or block.

2. Write the pipeline as a function f(date) → output for that date.
   - Idempotent (overwrite mode).
   - Self-contained: no dependencies on yesterday's output.

3. Choose parallelism strategy:
   a. Parallel-by-date: 180 cluster runs concurrently. Fast but expensive.
   b. Sequential daily: run T-180 to T-0 in sequence on one cluster.
   c. Chunked parallel: 30-day chunks × 6, run 6 in parallel.
   
   Likely choice: chunked parallel — balances speed and cost.

4. Submit via Airflow with backfill capability:
   airflow dags backfill -s 2025-11-06 -e 2026-05-05 features_pipeline

5. Quality check after each chunk:
   - Row counts match expectations.
   - Distribution similar to current daily output.
   - No null spikes.

6. Notify training pipeline:
   - When backfill complete, retraining job picks up new historical data.
```

**Discussion to voice:**
- "Idempotent design is the prerequisite — without it, retries during backfill cause duplicates."
- "Cost is the main constraint: 180 days × N TB/day of compute. Chunking lets us trade time for cost."
- "Always verify input availability first; backfilling against missing data is a debug nightmare."

**Extensions:**
- **Cluster sizing**: separate cluster for backfill so it doesn't compete with daily prod.
- **Spot instances**: backfill can tolerate interruption, so use spot/preemptible for big cost savings.
- **Resume from failure**: state-tracking ("which dates are done") lets you re-run only the failed chunks.

---

## How to drill these problems

For each:
1. **Set a timer (25 min).**
2. **Read the problem only.** Don't peek at the solution.
3. **Solve out loud** — record yourself if possible.
4. **Compare to the worked solution.**
5. **Note your gap** — what you missed, what was clearer.
6. **Re-solve** the next day from memory.

Aim to do 8–10 problems before the interview. The remaining 5–7 are stretch.

---

## Interview-ready checklist

- [ ] You're comfortable with all the SQL idioms in problems 1–15.
- [ ] You can write the sessionization pattern from memory.
- [ ] You can describe and code skewed-join handling (broadcast / AQE / salt).
- [ ] You can sketch a daily features pipeline with idempotency, backfill, quality checks.
- [ ] You know HLL / APPROX_COUNT_DISTINCT for rolling distinct counts.
- [ ] You voice trade-offs for every problem.

---

**Next up:** [`03-ml-implementation-prep.md`](03-ml-implementation-prep.md) — framework for the ML Implementation round.
