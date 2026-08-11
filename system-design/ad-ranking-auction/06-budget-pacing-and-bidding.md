# 06 — Budget Pacing & Smart Bidding

Pacing is closer to control theory and operations research than to ML. Smart bidding turns the advertiser's high-level intent (target CPA, target ROAS) into per-query effective bids. Both are platform infrastructure that the auction depends on.

---

## 6.1 Why pacing exists

An advertiser's daily budget is $10K. Without pacing:
- Morning peak: 70% of impressions happen between 9am–noon.
- Advertiser spends $10K by 11am.
- Rest of day: zero participation.

Outcomes:
- Advertiser misses afternoon/evening audience.
- Platform misses revenue from this advertiser in the afternoon.
- Auction in afternoon less competitive → lower revenue overall (other advertisers don't increase bids as if this one were participating).

**Pacing flattens spend over the day** — preferably matching the advertiser's preferred audience exposure curve.

---

## 6.2 Pacing as control theory

Treat each advertiser as a control system:
- **Setpoint**: target spend at time T = (T / 24h) × daily_budget × diurnal_multiplier(T).
- **Measured**: actual cumulative spend at T.
- **Error**: setpoint − actual.
- **Control output**: throttle factor in [0, 1] that scales advertiser's participation in auctions.

Closed loop:
- If actual < setpoint (under-pacing): throttle = 1 (full participation).
- If actual > setpoint (over-pacing): throttle < 1 (probabilistic skip).

Implementation: PI (proportional-integral) controller per advertiser. Updated every minute or so based on rolling spend.

---

## 6.3 Throttle factor in the pipeline

Pacing service maintains per-advertiser throttle factor:
```
throttle[advertiser] = 0.0 .. 1.0
```

Auction-time pacing filter:
```
for each candidate c:
    if random() > throttle[c.advertiser]:
        skip  # this auction
```

So if throttle=0.5, advertiser participates in 50% of eligible auctions on average.

This is statistical, not deterministic — works because the advertiser is in many auctions per minute and law of large numbers smooths.

Alternative (more sophisticated): adjust the *bid* downward instead of skipping participation entirely. Reduces revenue per impression but maintains visibility. Hybrid: skip in over-paced state; reduce bid in moderately-paced state.

---

## 6.4 Forecasting and look-ahead pacing

Naive pacing reacts after over-spending. Better: forecast.

- Predict next-hour spend if throttle = 1.
- If predicted spend > remaining budget × (remaining_hours / 24), throttle proactively.
- Forecast model: per-advertiser rolling average hourly spend, with diurnal correction.

Look-ahead pacing reduces "burst-then-throttle" oscillation that hurt advertiser KPIs.

---

## 6.5 Diurnal patterns

Spend distribution across the day:
- Search ads: peak 9am–noon and 7pm–10pm in user-local timezones.
- Feed ads: more uniform across waking hours.
- B2B: heavily weekday-and-business-hours.

Pacing setpoint curves should match expected traffic, not be linear-by-hour. Per-advertiser overrides allow advertisers to specify "spend more in 7pm peak."

---

## 6.6 Pacing failure modes

- **Cold-start advertiser**: no historical spend rate, throttle starts at 1.0 (no throttling). Risk of over-spend on day 1; cap with a sane "first day budget at most 1.2× target" rule.
- **Sudden traffic surge**: unexpected event drives 5× normal QPS. Pacing reacts but lags; advertisers blow budget before throttle catches up. Mitigation: aggressive look-ahead based on real-time QPS.
- **Pacing service outage**: throttle defaults to last-known. After 5 min of outage, can drift. Hard cap: never participate without recent throttle update; default conservative.
- **Throttle-induced selection bias**: throttling preferentially affects close-call auctions (low-bid auctions where throttle decisions matter more). Bias in data flowing into training.

---

## 6.7 Budget enforcement vs pacing

Pacing ≠ budget enforcement. Two layers:
- **Pacing**: smooths spend over the day (continuous, gentle).
- **Hard cap**: stops participation entirely at 100% budget (binary, hard).

Hard cap typically allows ~2% overspend tolerance because real-time auction can't be perfectly synchronized. Larger overspend triggers refund. Industry norm.

---

## 6.8 Smart bidding — tCPA, tROAS

Advertiser specifies a *target* (e.g., "I want conversions at $50 each"). Platform computes per-query effective bid:

```
tCPA: effective_bid_per_click = target_CPA × predicted_pCVR
tROAS: effective_bid_per_click = target_ROAS × predicted_pCVR × predicted_value
```

Per-query, per-user bid varies based on prediction.

Effects:
- High-conversion-prob queries → high effective bid → wins auction.
- Low-conversion-prob queries → low effective bid → loses auction.
- Advertiser's overall CPA approaches target over time; high-variance per-auction but mean converges.

This is good for advertisers (they don't need to think about per-query bidding) and for platform (better-targeted ads).

But: **tightly coupled to model calibration.** Mis-calibration on pCVR distorts effective bids. A 2× over-prediction → effective bids 2× too high → advertiser overspends.

---

## 6.9 Smart bidding controls

Advertisers want guardrails:
- **Max bid limit**: cap how high effective bid can go.
- **Conversion delay tolerance**: how long after click before conversion is attributed.
- **Conversion type weighting**: certain conversion types worth more (purchases > sign-ups).

Platform side: **reactive learning**. If actual achieved CPA over rolling window > target, internally adjust bidding aggression downward. Within-day correction loop.

---

## 6.10 Bidding under uncertainty

For new ads or new queries, pCVR has high uncertainty. Naive smart-bid might:
- Bid 0 if predicted_pCVR is nearly 0 → never explore.
- Bid 100x if uncertain spike → blow budget on noise.

Solution: **bid with uncertainty awareness**:
- Bid using upper confidence bound (UCB) on pCVR for explorers.
- Cap maximum effective bid based on pCVR's uncertainty.
- Allocate exploration budget per advertiser (a small % of budget for "learning" bids on uncertain candidates).

---

## 6.11 Pacing × smart bidding interaction

Smart bidding wants to bid high on high-conversion-prob queries. Pacing wants to flatten spend.

Conflict: if pacing throttles during a high-converting hour, smart bidding's strategy is broken.

Resolution:
- Smart bidding budget allocation across hours respects pacing setpoint.
- Pacing setpoint can be tuned per-advertiser based on predicted hourly conversion-density.
- Co-optimize: solve the joint problem of "where in the day to spend budget" given expected conversion distribution.

This is real research / engineering. Not solved cleanly anywhere; production systems use approximations.

---

## 6.12 Multi-day and weekly budgets

Some advertisers use weekly budgets ("$70K/week, daily can vary"). Pacing then operates on a longer horizon — Monday low-spend OK if balanced by Friday high-spend.

Implementation: nest hourly pacing within daily budget within weekly budget.

---

## 6.13 What to say to demonstrate Staff-level on pacing

- "Pacing as a control loop, PI controller per advertiser, setpoint based on diurnal-curve-times-budget. Look-ahead forecasting to avoid burst-then-throttle oscillation."
- "Two layers: pacing for smoothness, hard cap for budget. Hard cap with ~2% tolerance because real-time auction can't be perfectly synchronized."
- "Smart-bid effective bid is our pCVR times target. Tight coupling to calibration — model changes affect advertiser KPIs without their action."
- "Smart-bid + pacing co-optimization: hourly budget allocation respects predicted conversion-density. Approximations in production; not solved cleanly."
- "Cold-start advertiser pacing is conservative until baseline rate established. First-day spending capped to prevent runaway."
