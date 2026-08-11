# 03 — Fan-out & Retrieval

The single most-asked question in feed interviews. Get this right and the rest of the design follows naturally; get it wrong and you'll fight the architecture for the rest of the hour.

---

## 3.1 The fundamental tradeoff

For each (user, post) pair where user follows post-author, we need a way for the user's feed query to reach that post.

**Option A — Push (fanout-on-write):**
- On publish, write the post-ID into each follower's "timeline cache."
- Follower's feed read = "scan my timeline cache."
- Fast reads, slow writes for big accounts.

**Option B — Pull (fanout-on-read):**
- On publish, do nothing extra.
- Follower's feed read = "for each followee, fetch their recent posts; merge."
- Slow reads (lots of fan-in), fast writes.

**Option C — Hybrid:**
- Push for low-follower accounts (most users).
- Pull for celebrities (high-follower accounts).
- Mix at read time.

Almost every feed at scale is hybrid. The interesting interview question is how you draw the boundary.

---

## 3.2 The math that forces hybrid

Distribution of followers is power-law. Numbers are illustrative for LinkedIn:
- 70% of users have < 500 followers.
- 99% have < 10K.
- 1% have > 10K.
- 0.01% have > 1M.
- A handful have > 50M.

If you push everything:
- A 50M-follower account publishes → 50M timeline writes. At ~1 KB per write × 50M = 50 GB of writes for one post.
- These accounts post often (PR teams, news organizations).
- Concentration: a few hundred accounts generate the bulk of write load.

If you pull everything:
- An average user has 500 followees. Each read = 500 sub-queries.
- At 1.6M QPS read load × 500 sub-queries = 800M sub-queries/sec. Read-amp untenable.

Hybrid splits the cost: push for the 99% (cheap writes, cheap reads); pull for the 1% (skip the 50M write but pay 1 extra fetch at read).

---

## 3.3 Where to draw the push/pull boundary

Common heuristic: push if follower count ≤ T, pull otherwise. Pick T:

| T | Effect |
|---|--------|
| 100 | Almost everyone is push; pull list small but per-user pull adds 0–1 fetches |
| 10K | Push for typical users; ~1% are pull; pull adds 0–5 fetches per read |
| 1M | Push covers nearly all accounts; only ~100 accounts are pull |

**A more robust rule:** push if `follower_count × posts_per_day < threshold`. Some 100K-follower accounts post once a quarter (push is fine); some 5K-follower accounts post 50× a day (still push for that load).

Better still: per-account decision based on **expected fan-out write load**, recomputed weekly.

---

## 3.4 The pull side — celebrity feeds

For pull-list accounts, store their recent posts in a hot cache keyed by `author_id` → list of post-IDs (last N hours).

Read flow:
- For each pull-list followee of the user, fetch their recent posts from the celebrity-cache.
- Merge into the candidate pool.
- Cache user's "celebrity followee list" itself; it's small (typically < 100).

Cost per read: a handful of celebrity-cache lookups, parallelized. Fast.

---

## 3.5 Timeline cache schema

For push side. Per user:
```
 timeline_cache[user_id] = sorted list of (post_id, timestamp, author_id, source_score)
                          (capped at ~1000 most recent posts)
```

- Sorted by timestamp; newest first.
- Capped because users only ever read top ~500.
- TTL on entries: posts older than 30 days are evicted (most users won't scroll that far in one session; older posts are pulled on demand).

Storage: 200M users × 500 entries × ~200 bytes = **20 TB** for the active cache. Sharded by user_id, replicated 3×, served from a hot KV store (Redis-like or specialized).

Hot key risk: massively-active users (read frequently) shard-hot. Mitigate with consistent hashing + per-user replica selection.

---

## 3.6 Fanout dispatcher

When a post is published:
1. Look up author's follower list.
2. Decide: push or pull mode for this author (per the T threshold).
3. If push: enqueue per-follower writes via Kafka or a dedicated fanout queue. Batched per shard for efficiency.
4. If pull: skip; just write to the celebrity cache.

Worker pool consumes the queue and writes to timeline caches. Parallelizable; bounded queue depth to apply backpressure.

**Failure mode:** queue backlog during a viral event. Mitigation: per-author rate limit, shed lowest-priority writes (if 50M followers and queue backs up, fall back to pull for this post and update celebrity cache instead).

---

## 3.7 Edge cases

**New follow:** when Alice follows Bob, Bob's recent push posts won't be in Alice's timeline cache. Solutions:
- **Backfill on follow:** a job copies Bob's last 50 posts into Alice's timeline cache. Async, eventual consistency, OK for "new follow" UX.
- **Pull-style read on first feed load after a new follow:** treats Bob as a pull-list followee for the next session.

**Unfollow:** Alice's timeline cache may contain Bob's post-IDs. Two options:
- Lazy filter at read (check follow-graph for each post-ID). Cheap if follow-graph lookup is fast.
- Background scrub. Slow, eventual.

**Block:** harder. Same as unfollow but with bidirectional removal (Alice blocks Bob → neither sees other). Lazy filter at read with block-list lookup.

**Account deletion:** all post-IDs from the deleted account must vanish from every timeline cache within hours. Background scrub job; concurrently, lazy filter at read prevents serving deleted-account content during the scrub window.

**Post edit / delete:** post-ID still in cache; serve from posts DB which returns the new/missing content. The cache doesn't need invalidation if it stores only post-IDs (not content).

---

## 3.8 Beyond timeline — the other candidate sources

Recap from architecture (file 2). The candidate pool isn't just the timeline:

**Outside-graph recommended posts.**
- A separate recommendation system (possibly a sister team) generates "you might like these creators / posts" candidates.
- 1000–2000 candidates per feed load.
- Treated as a CG source with its own integrity scoring.

**Trending / topical.**
- Posts about current topics in the user's region/interests.
- Sourced from a trending-detection service.

**Event cards / live.**
- Live videos starting now, scheduled events.
- Sparse; ~10–50 candidates max.

**Notifications inline.**
- "X reacted to your post," "Y commented on a post you follow."
- Generated by notification service; injected into feed candidates.

**Ads.**
- From the ad-ranking system (`../ad-ranking-auction/`).
- Ranked separately, blended at fixed slots/density.

Each source has independent retrieval, distinct features, independent SLO.

---

## 3.9 Filter layer

Applied to candidate pool before ranker:
- **Blocked / muted users** (user-specific).
- **Already-seen this session** (session-dedup).
- **Already-seen recently** (24h dedup against day-seen set).
- **Legal filter** (regional takedowns, Article 17 EU compliance).
- **Hard policy violations** (banned content).
- **Maturity filter** for restricted accounts.

Implemented as bitsets / bloom filters where possible for speed.

---

## 3.10 Integrity scoring (overlap with file 5)

After hard filters, each remaining candidate gets a soft integrity score:
- Spam probability.
- Misinfo probability.
- Borderline policy score.
- Engagement-bait detector.

Posts with high scores are down-ranked or removed depending on policy. Down-ranking happens at ranker integration; removal happens here. See file 5 for policy detail.

---

## 3.11 Performance characteristics

| Scenario | Read pattern | Cost |
|----------|--------------|------|
| Average user, 500 followees, all push | 1 timeline cache read | ~10 ms |
| User with 5 celebrity followees | 1 timeline + 5 celebrity-cache reads | ~15 ms |
| User with 50 celebrity followees | 1 timeline + 50 celebrity-cache reads | ~30 ms (parallelize) |
| User with stale timeline cache | 1 timeline (low yield) + fallback-pull | ~80 ms |
| Cold user (no follows yet) | Skip in-graph, all out-of-graph + trending | ~50 ms |

Within the 70 ms candidate-assembly budget; parallelism makes this work.

---

## 3.12 Failure modes specific to fan-out

- **Fanout queue backlog.** A viral post or fan-out worker outage causes posts to take minutes to reach feeds. Mitigations: per-source rate limit, fallback to pull, alert on queue lag P99.
- **Timeline cache hot key.** A specific user's timeline cache is read 1000× normal rate. Mitigations: read-replicas, per-key sharding, hot-key promotion to in-memory cache.
- **Follower list staleness.** Fanout dispatcher uses a cached follower list; new followers added in last minute miss the post. Mitigations: backfill job for recent follows.
- **Cross-region replication lag.** Post published in US-East; fanout queue in EU lags. Mitigations: regional fanout dispatchers, eventual consistency, monitor cross-region lag.

---

## 3.13 What to say to demonstrate Staff-level on fan-out

- "Hybrid fan-out, threshold based on expected write load not raw follower count. Recomputed weekly per author."
- "Pull side has a celebrity cache — readers do small parallel fetches; not a posts-DB scan."
- "Timeline cache stores post-IDs, not content. Edits and deletes don't invalidate the cache."
- "Backfill on new follow keeps UX consistent without waiting for fanout."
- "Queue backlog has a fallback: drop to pull for this post and update celebrity cache. Never block publish on fan-out completion."
