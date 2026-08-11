# Ad Ranking & Auction — Staff Engineer System Design Guide

**Context:** You are interviewing for a Staff Engineer role on Google Search Ads, Meta Ads, MegaMart Promoted Listings, or Amazon Sponsored Products. The prompt: *"Design ad ranking for [search results / feed / product page]."* The bar is whether you understand that this is **not a recommendation system with bids attached** — it's an *auction with mechanism design constraints, calibration as core safety, advertiser-side incentives, and budget pacing as a control system*.

**How to use this guide:** Files 1–10 are ordered. Anchor yourself as the tech lead for Search Ads at Google or Promoted Products at MegaMart — you own ad revenue, advertiser ROAS, query-level coverage, and integrity. Every file is from that seat.

If you worked through `../ecommerce-search-ranking/`, `../recommendation-system/`, and `../feed-ranking/`, the ML platform, data, and reliability machinery (~50%) carries over. Deltas are explicit. The unique material: **auction mechanics, calibration as the core, budget pacing as control theory, advertiser incentives, smart bidding, conversion attribution, click fraud / IVT**.

---

## Why ads is genuinely different from organic ranking

You will fail this interview if you treat ads like recs with bids tacked on. The differences are the interview.

1. **Multi-stakeholder optimization with hard constraints.**
   - Platform: revenue + user experience.
   - Advertiser: ROI / ROAS / conversions.
   - User: relevance + non-deceptive.
   - Each has a different objective; ads system must be *Pareto-aware*, not single-objective.

2. **Auction mechanism, not pure ranking.** Items have prices (bids); ranking is `bid × quality`; payment is via second-price (GSP/VCG) rules. Mechanism design dictates serving logic.

3. **Calibration is core safety, not an option.** A miscalibrated pCTR overcharges or undercharges advertisers; trust collapses; advertisers leave. Calibration is the constraint that gates everything else.

4. **Advertisers respond strategically.** They use smart bidding (tCPA, tROAS), they monitor pacing, they shift budgets if you under-deliver. The system is a closed loop with intelligent agents on the other side.

5. **Budget pacing is a control system.** A $1M/day advertiser must spend ~$42K/hour smoothly, not blow it in 30 minutes. Throttling, forecasting, smoothing — closer to network QoS than ML.

6. **Conversion is delayed and attributed.** A click today → conversion tomorrow → revenue attributed to which click? Multi-touch attribution is its own subsystem.

7. **Fraud is industrialized.** Click farms, bot networks, ad-stuffing pages. Filtering invalid traffic (IVT) is a billion-dollar problem.

8. **Quality and policy intersect in the auction.** Low-quality ads suppressed in auction (quality score); banned-category ads removed entirely. Policy compliance affects revenue.

9. **Reserve prices and floor optimization.** A second-price auction with no reserve under-monetizes; with too high a reserve it loses fill rate. Reserve optimization is a research-grade problem.

10. **Short-term revenue vs. long-term advertiser retention.** Squeeze advertisers today, lose them tomorrow. The system must respect both, often via measurement that takes months.

---

## File map

| # | File | What it covers |
|---|------|----------------|
| 1 | [01-problem-framing.md](01-problem-framing.md) | Requirements, scale, SLOs, multi-stakeholder objectives, non-goals |
| 2 | [02-high-level-architecture.md](02-high-level-architecture.md) | Ad serving end-to-end: retrieval → quality → auction → pacing → serve → measurement |
| 3 | [03-ad-retrieval-and-targeting.md](03-ad-retrieval-and-targeting.md) | Keyword, broad, semantic, audience targeting, candidate generation under constraints |
| 4 | [04-pCTR-quality-and-calibration.md](04-pCTR-quality-and-calibration.md) | Predicted CTR/CVR models, calibration, advertiser fairness, multi-task heads |
| 5 | [05-auction-mechanics.md](05-auction-mechanics.md) | GSP, second-price, VCG, reserves, bid shading, score formula — the unique part |
| 6 | [06-budget-pacing-and-bidding.md](06-budget-pacing-and-bidding.md) | Budget control, throttling, smart bidding (tCPA/tROAS), pacing forecasting |
| 7 | [07-experimentation-and-incrementality.md](07-experimentation-and-incrementality.md) | Why naive A/B fails for ads; incrementality, ghost ads, holdout economics |
| 8 | [08-integrity-fraud-and-ivt.md](08-integrity-fraud-and-ivt.md) | Click fraud, IVT, brand safety, policy enforcement |
| 9 | [09-tradeoffs-and-deep-dives.md](09-tradeoffs-and-deep-dives.md) | Curveballs: revenue vs UX, advertiser churn signals, calibration drift, blended ranking |
| 10 | [10-mock-interview-flow.md](10-mock-interview-flow.md) | 60-minute script with grading rubric |

---

## Signals a Staff interviewer listens for

- **Names "second-price auction" or GSP within the first 5 minutes.** Without this, you're treating ads as recs.
- **Calibration as the central safety property, not an afterthought.** Talks about ECE, calibration drift, isotonic refit cadence.
- **Treats budget pacing as control theory** — proportional-integral, forecasting, throttling — not "stop when out of budget."
- **Distinguishes ranking objective (revenue / value) from prediction objective (pCTR / pCVR).**
- **Knows incrementality is different from A/B.** Ghost ads, lift studies, advertiser-side measurement.
- **IVT and brand safety as first-class.** Industrialized fraud is real money.
- **Smart bidding and the closed loop.** Advertisers are intelligent agents responding to your system.
- **Long-term advertiser retention vs short-term revenue.** Knows the difference.
