# Feed Ranking — Staff Engineer System Design Guide

**Context:** You are interviewing for a Staff Engineer role on the feed-ranking team at LinkedIn, Twitter/X, Instagram, Facebook, or TikTok. The prompt: *"Design the home feed."* The bar is not "use a DNN" — it's whether you can reason about a **write-heavy, real-time, social-graph, integrity-sensitive** system that interacts with a creator supply side and regulators on the other side.

**How to use this guide:** Files 1–10 are ordered. Treat yourself as the tech lead for the LinkedIn feed (or Twitter For-You, or Instagram Home — pick one and anchor). You own session engagement, 90-day retention, and the A/B velocity of ~40 engineers. Every file is written from that seat.

If you worked through `../ecommerce-search-ranking/` and `../recommendation-system/`, about 50% of the ML platform, experimentation, and reliability machinery carries over. Deltas are called out explicitly. The **unique** material is: write-side fan-out architecture, social-graph retrieval, real-time freshness with SLA-grade content aging, integrity/spam/harm policy layer, and the chronological-vs-algorithmic tension that is a product debate as much as an engineering one.

---

## What makes feed different from search and recs (drill these)

1. **Write-heavy and real-time.** In search, the catalog changes slowly; in recs, catalog changes daily. In feed, **new posts arrive per-second**, must be reachable in seconds, and decay in relevance over hours. Freshness is an SLO, not a nice-to-have.
2. **Social graph retrieval.** The primary candidate source is "posts from accounts you follow." This is an inverted problem — for each user, retrieve the union of their followees' recent posts. Sharding, fan-out, and cache design are dictated by this.
3. **Fan-out models.** Push vs. pull vs. hybrid. Celebrity problem. How you architect this determines write amplification and read latency.
4. **Integrity, spam, and harm.** Unlike e-commerce, feed content includes user-generated text, links, images, videos — subject to abuse. Integrity is a first-class ranker layer and a policy pipeline, not a filter.
5. **Content mix.** Feeds mix organic posts, shared posts, ads, recommended content from outside your graph, event notifications. Each has its own pipeline, ranker, and budget for feed real estate.
6. **Every post is cold.** A post is 3 seconds old when it needs to be rankable. No engagement history; all content-based signals at that moment.
7. **Well-being as a metric.** At scale, regulators and product leadership care about time-well-spent, not just time-spent. LinkedIn "meaningful interactions," Instagram "time-well-spent." These are real metrics you ship against.
8. **Chronological option exists.** Users can demand it. The "algorithmic" feed must consistently out-perform chronological on retention or trust collapses.
9. **Edge of the feed is adversarial.** Reply spam, engagement bait, coordinated inauthentic behavior, content farming. Ranker features must be robust to adversarial optimization.

---

## File map

| # | File | What it covers |
|---|------|----------------|
| 1 | [01-problem-framing.md](01-problem-framing.md) | Requirements, scale (users × posts × fanout), SLOs, metrics hierarchy with integrity, non-goals |
| 2 | [02-high-level-architecture.md](02-high-level-architecture.md) | Fan-out architecture, write and read paths, feed service, ranker, integrity |
| 3 | [03-fanout-and-retrieval.md](03-fanout-and-retrieval.md) | Push vs. pull vs. hybrid, celebrity handling, candidate pool assembly |
| 4 | [04-ranking-realtime.md](04-ranking-realtime.md) | Multi-objective with well-being, real-time features, near-zero-history posts, integrity signals |
| 5 | [05-integrity-and-policy.md](05-integrity-and-policy.md) | Spam/harm/misinfo layers, down-ranking vs removal, appeals, policy versioning — unique to feed |
| 6 | [06-ml-platform-deltas.md](06-ml-platform-deltas.md) | What differs from prior designs: real-time features, model freshness, policy-versioning |
| 7 | [07-experimentation-deltas.md](07-experimentation-deltas.md) | Network effects, virality-driven interference, integrity A/Bs, well-being metrics |
| 8 | [08-data-and-labels.md](08-data-and-labels.md) | Rich negative signals (hide/report/unfollow), engagement bait detection, survey-based well-being labels |
| 9 | [09-tradeoffs-and-deep-dives.md](09-tradeoffs-and-deep-dives.md) | Chronological vs algorithmic, creator fairness, virality under policy, celebrity write-amp |
| 10 | [10-mock-interview-flow.md](10-mock-interview-flow.md) | 60-minute script, grading rubric |

---

## Signals a Staff interviewer listens for

- **Quantifies the read/write asymmetry.** Most candidates only design the read path. Staff candidates draw write fan-out on minute 10.
- **Names push vs. pull vs. hybrid and explains the celebrity problem.** Without this, you're a junior candidate designing chat.
- **Integrity is a layer, not a feature.** Talks about down-ranking vs. removal, policy precedence, creator appeals.
- **Well-being alongside engagement.** Doesn't optimize time-spent naïvely.
- **Adversarial thinking.** Calls out engagement bait, coordinated inauthentic behavior, reply-guy games.
- **Chronological as a safety valve.** Offers users the option; measures trust.
- **Feedback loops are existentially dangerous here.** Viral content seeds viral content. Reinforcement is faster and harder to correct than in recs.
- **Real-time ML isn't free.** Model freshness, feature freshness, and compute cost are traded explicitly.
