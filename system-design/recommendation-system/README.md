# Recommendation System — Staff Engineer System Design Guide

**Context:** You are interviewing for a Staff Engineer role on the home-recommendations team at Netflix, Spotify, YouTube, or TikTok. The prompt: *"Design the home page recommender."* The bar is not "use a two-tower" — it's "can you reason about a query-less, session-driven, diversity-constrained, multi-stakeholder system where the feedback loop is deeply adversarial to the ranker you just shipped."

**How to use this guide:** Files 1–10 are ordered; work them linearly first, then drill weak spots. Imagine you lead the ranking team for Netflix's homepage — you own watch-time, member retention, and the A/B velocity of 30 engineers. Every file is written from that seat.

If you worked through `../ecommerce-search-ranking/`, 60% of the ML platform, experimentation, and reliability machinery carries over. I call out deltas explicitly — do not re-read what you already know. The **unique** material is: query-less retrieval, sequence modeling, shelves/carousel composition, diversity as a first-class constraint, creator/content-supply fairness, and long-term engagement measurement.

---

## What makes recommendations different from search (drill these)

You will be penalized if you treat this like MegaMart search. The differences are the interview.

1. **No query.** Intent is latent. You infer it from sequence history, time-of-day, device, location, and session so far. Cold users have no sequence — 15–30% of sessions.
2. **Watch-time, not click.** Click is ~5 seconds of commitment; a completed episode is 45 minutes. Utility is watch-time × satisfaction, not pCTR.
3. **Diversity is existential.** Showing 10 thrillers in a row trains users to scroll past. "Similar-to-item" recs must be *usefully similar*, not *trivially similar*.
4. **Multiple shelves.** The page is not a ranked list — it's 15–30 shelves ("Because you watched X", "Trending", "New arrivals", "Continue watching"). Each shelf has its own candidate source, ranker, and diversity constraint; the **page composer** blends them.
5. **Catalog churn & new items.** New music/videos/shows arrive daily; they need exposure before engagement signal exists. The cold-start problem is permanent, not transitional.
6. **Multi-stakeholder.** Users want good recs; creators want exposure; the platform wants retention and (on streaming) margin-by-title licensing economics. Ranking is a policy problem, not a pure ML problem.
7. **Feedback is ambiguous.** Skip ≠ dislike. Watch-through ≠ love. The labels are noisier than clicks-for-search.
8. **No "ground truth."** In search, the purchased listing is a strong positive. Here, there is no purchase — watch-time is a proxy, but a user could binge 4 episodes and hate it.
9. **Session state.** A user who just watched a horror movie wants something different next, not more horror. Short-term session signal can contradict long-term preference. You must model both.

---

## File map

| # | File | What it covers |
|---|------|----------------|
| 1 | [01-problem-framing.md](01-problem-framing.md) | Requirements, scale math, SLOs, success metrics (short-term + long-term), non-goals |
| 2 | [02-high-level-architecture.md](02-high-level-architecture.md) | Candidate sources → shelf builders → page composer; request + learning paths |
| 3 | [03-candidate-generation.md](03-candidate-generation.md) | Two-tower, collaborative filtering (MF), sequence models (SASRec), content-based, editorial |
| 4 | [04-ranking-and-sequence-models.md](04-ranking-and-sequence-models.md) | Multi-task DNN, watch-time prediction, session transformer, uncertainty, calibration |
| 5 | [05-shelves-diversity-page-composition.md](05-shelves-diversity-page-composition.md) | Shelf design, MMR/DPP, inter-shelf dedup, slate-level optimization — unique to recs |
| 6 | [06-ml-platform-deltas.md](06-ml-platform-deltas.md) | What differs from the MegaMart platform: embedding freshness, item churn, offline eval via counterfactuals |
| 7 | [07-experimentation-deltas.md](07-experimentation-deltas.md) | Long-horizon metrics, novelty effects, creator-side impact, retention A/Bs |
| 8 | [08-data-and-labels.md](08-data-and-labels.md) | Implicit feedback (skip vs complete vs like), session boundaries, position-bias on infinite scroll |
| 9 | [09-tradeoffs-and-deep-dives.md](09-tradeoffs-and-deep-dives.md) | Filter bubble, exploration cost, creator fairness, recency vs depth, offline/online disagreement |
| 10 | [10-mock-interview-flow.md](10-mock-interview-flow.md) | 60-minute script, grading rubric |

---

## Signals a Staff interviewer listens for

- **Names the homepage problem as page-composition, not a ranked list.** Single biggest tell.
- **Treats diversity as a constraint, not a feature.** MMR/DPP mentioned unprompted.
- **Quantifies session length, retention, long-term metrics.** Not just CTR.
- **Recognizes that retrieval is the hard problem** — with no query, candidate generation carries most of the weight.
- **Has an opinion on sequence modeling** — RNN vs. Transformer, when each wins, and what breaks them.
- **Knows the creator side.** New-content exposure matters for supply health.
- **Cites long-term holdouts and novelty-decay measurement.** Short-term A/B isn't enough on this surface.
- **Knows what they don't know.** Filter-bubble measurement is an open research problem; Staff candidates say "here's how I'd operationalize it" rather than "we wouldn't have one."
