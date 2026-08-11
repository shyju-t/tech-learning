# 05 — Auction Mechanics

The unique heart of an ads system. This file is what separates an "ML systems" interview from an "ads systems" interview. You can't fake mechanism design — you either understand the math or you don't.

---

## 5.1 Why an auction?

We have:
- N candidate ads.
- K available slots (often K = 1–10).
- Each advertiser has a private valuation (their bid).
- Platform wants efficient allocation (best ads to best slots) AND competitive pricing.

Allocation alone is straightforward: rank by score, take top K. The hard problem is **pricing** — what does each winner pay? If we charge them their bid (first-price), they have incentive to shade bids downward, leading to inefficient bidding behavior. If we charge them less, the platform under-monetizes.

Auction theory gives mechanisms with desirable properties (truthful bidding, efficient allocation, individual rationality). The most common ones in ads:

- **First-price auction (FPA)**: pay your bid. Simple but advertisers shade. Resurging in display ads.
- **Vickrey (second-price)**: single-slot, pay the second-highest bid. Truthful (advertiser bids true valuation).
- **GSP (Generalized Second Price)**: multi-slot extension. Each slot's winner pays just enough to maintain its position. NOT strictly truthful but operationally simpler than VCG.
- **VCG (Vickrey-Clarke-Groves)**: multi-slot, pay the *externality* you impose on others. Truthful, complex, harder for advertisers to understand.

Most legacy ad platforms use GSP. Some have moved to VCG (Facebook display, sometimes). First-price has surged in display because of header bidding dynamics.

For this interview: **default to GSP**, mention you know VCG and first-price exist.

---

## 5.2 GSP allocation and pricing

Single-slot first:
- Sort by `ad_score = effective_bid × pCTR × quality`.
- Top score wins.
- Winner pays: `(second_score / (pCTR_winner × quality_winner)) + ε`.
- Reason: the winner pays the minimum bid that would still beat the second-place ad's score.

Algebraically: if winner needs `bid_required × pCTR_w × q_w ≥ score_2`, then `bid_required = score_2 / (pCTR_w × q_w)`.

Multi-slot:
- Slot 1 to slot K, in score-descending order.
- Slot j winner pays: `(score_{j+1} / (pCTR_j × quality_j)) + ε` — minimum bid to maintain slot j.
- Last slot (slot K) winner pays based on score of slot K+1 candidate (the highest non-winner).

This generalizes single-slot Vickrey to multiple slots in a clean way that advertisers can understand.

---

## 5.3 Reserve prices

Without a reserve price, in low-competition queries, winners pay almost nothing — under-monetization.

- Hard reserve: `score_winner ≥ R`. If no candidate clears R, no ad served.
- Soft reserve: floor on the *price* — winner pays max(GSP price, R).

Reserve setting:
- Per-query (different keywords have different competition).
- Optimized via auction theory: Myerson reserve in single-item; approximations for multi-slot GSP.
- A/B tested. Higher reserves → lower fill rate, higher CPC; tradeoff curve has an optimum per query.

Reserve optimization is a real research area. Mention it; have an opinion that it's worth investing in for query-segment-specific reserves vs. flat global reserves.

---

## 5.4 Quality multiplier in scoring

```
ad_score = effective_bid × pCTR × quality_score
```

Variants:
- `bid × pCTR` only (revenue maximization).
- `bid × pCTR × quality` (revenue with quality penalty).
- `bid × pCTR × quality + λ × user_value` (explicit user-experience term).

Most platforms use the second. The third is more principled but the user_value term is harder to estimate.

Effect of quality multiplier on user behavior:
- Penalizes spammy advertisers via lower scores at same bid.
- Rewards good advertisers with cheaper effective CPC.
- Long-term user retention benefit.

---

## 5.5 Slot-specific click probability

A subtle correction in GSP: pCTR is *conditional on the slot*. An ad in slot 1 has different real CTR than the same ad in slot 5.

Two approaches:
- **Position-corrected pCTR**: model predicts pCTR-at-position-1; auction multiplies by per-slot decay factor (e.g., slot 2 = 0.7×, slot 3 = 0.5×).
- **Position-aware pCTR**: model takes slot as feature; predicts per-slot pCTR directly. More accurate, more computational cost.

Position decay measured via randomization experiments (analogous to organic search). Periodic recalibration.

---

## 5.6 Bid shading and first-price

In a first-price auction, optimal bid < true valuation. Advertisers shade bids based on win probability. Platform offers "auto bid shading" tools to help advertisers.

In GSP, the equilibrium bidding strategy is also not "bid your true valuation" — it's a more complex envelope. GSP is **not strategy-proof**, but most advertisers approximate truthful bidding because the deviation gain is small. This is "good enough" for industry use.

VCG is strictly truthful (bidders' optimal strategy is always to bid true valuation), but the math is harder to communicate to advertisers.

---

## 5.7 The blended ranking question (when ads mix with organic)

In search, ads appear above organic. In feed, ads are interleaved. In product pages, sponsored results sit alongside organic.

The blender layer has to decide:
- How many ads to show given organic context.
- Where to place them.
- Whether to show fewer ads if organic results are particularly strong.

A common design: compute organic-results-quality and use it as input to ad-load decisions. Strong organic = fewer ads (don't degrade UX). Weak organic = more ads (organic isn't satisfying anyway).

**Blended ranking research**: jointly optimize over (ad_score, organic_score) at the page level. Complex; few teams do this in production.

---

## 5.8 Click probability vs. auction position

The auction sorts by score, but the slot order shown to user is by score. Once shown, slot 1 gets 30% CTR, slot 2 gets 15%, slot 5 gets 3%. These curves are key:

- Used in pCTR calibration.
- Used in advertiser-facing forecasting tools.
- Updated quarterly via randomization.

The geometry of the page also matters: ads above-fold get systematically higher CTR than below-fold. Mobile vs. desktop differs.

---

## 5.9 Smart-bid resolution within the auction

Smart bidding (tCPA, tROAS) computes effective_bid per query at scoring time:
- `tCPA bid: effective_bid = target_CPA × predicted_pCVR`
- `tROAS bid: effective_bid = target_ROAS × predicted_value`
- `Max-conversions bid: effective_bid = something proportional to predicted_pCVR`

These rely on accurate pCVR / value predictions. Calibration matters again — a 2× over-prediction of pCVR means tCPA bids too high, advertiser overspends per conversion.

A subtle complication: under tCPA, advertiser doesn't see their own bid; they specify a target. The effective_bid is a function of *our* model output. If our model changes, their effective bids change without them touching anything. This requires careful change management — abrupt swings in pCVR predictions cause advertiser confusion.

---

## 5.10 Auction implementation

Concretely, the auction logic per request:
```python
candidates = scored_candidates  # list of (ad_id, bid, pCTR, quality)
# 1. Filter eligible (pacing, policy, budget)
candidates = [c for c in candidates if eligible(c)]
# 2. Compute scores
for c in candidates:
    c.score = c.effective_bid * c.pCTR * c.quality
# 3. Sort descending
candidates.sort(key=lambda c: c.score, reverse=True)
# 4. Apply reserve
candidates = [c for c in candidates if c.score >= reserve(query)]
# 5. Take top K
winners = candidates[:K]
# 6. GSP pricing
for i, w in enumerate(winners):
    next_score = candidates[i+1].score if i+1 < len(candidates) else 0
    w.price = next_score / (w.pCTR * w.quality) + epsilon
    w.price = max(w.price, reserve(query))  # never below reserve
return winners
```

This runs in O(N log N) sort + O(N) processing. For N=200, milliseconds. Auction is fast; ML scoring above it is the cost.

---

## 5.11 Edge cases

- **Tie-breaking**: identical scores → deterministic tie-break by (advertiser_id, ad_id) hash. Predictable, prevents flicker.
- **Single advertiser fills all top-K slots**: unlikely if quality varies, but possible. Often capped: max ads per advertiser per page (e.g., 1 in top 4).
- **Auction-vs-no-ad decision**: if no candidate clears reserve, don't serve ads. Better than spammy fills.
- **Pacing flip mid-auction**: candidate enters auction but pacing throttle kicks in by the time auction completes? Resolve with a final eligibility check after auction; if winner is throttled, pick next.

---

## 5.12 Auction observability

Per auction, log:
- All candidates considered (with scores).
- Winners and prices.
- Reserve applied.
- Pacing decisions.
- Random tie-break decisions.

This is the bedrock of auction debugging. An advertiser asks "why did I lose this auction?" → look up the auction log → see scores. Without this, you cannot debug.

Storage: cost-aware, sample 1% full-detail, full-summary on all.

---

## 5.13 What to say to demonstrate Staff-level on auction

- "GSP for the cleaner extension to multi-slot. VCG is more truthful but harder for advertisers to model. First-price is reemerging in display."
- "Score = bid × pCTR × quality. Quality is the user-protection mechanism inside the auction; without it, deep-pocket advertisers dominate."
- "Reserve prices set per query segment, optimized empirically. Flat global reserve under-monetizes head queries and over-restricts long-tail."
- "Smart-bid effective bids depend on our pCVR. Our calibration becomes their CPA — tightly coupled, change carefully."
- "Auction logs sampled at 1% full-detail. Without these, advertiser disputes are unresolvable."
