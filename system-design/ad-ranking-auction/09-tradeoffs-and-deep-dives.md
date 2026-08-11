# 09 — Tradeoffs & Deep Dives

The last 15 minutes. Curveballs specific to ad systems. Each section: question, mediocre answer, Staff answer.

---

## 9.1 "Revenue vs user experience — the CFO wants more ads."

**Mediocre:** "We'd A/B it."

**Staff:** Treat the ad-load question as a quantified curve, not a negotiation.

- **Measure the curve** via historical and geo experiments: ad load (% of SERP) vs. user engagement, ad load vs. 30-day retention, ad load vs. organic engagement.
- **The curve has an inflection point** — below it, more ads = more revenue with small UX cost; above it, more ads = revenue flat or falling (substitution) and retention dropping.
- **NPV calculation**: short-term revenue bump vs. long-term retention loss. Most platforms find the NPV-optimal ad load *lower* than what short-term revenue maximization suggests.
- **Per-segment differentiation**: heavy users tolerate more ads; new users tolerate fewer. Segment ad load.
- **Negotiation**: bring the curve to the CFO. "Here's the curve — going from 15% to 20% ad load adds $X/quarter revenue but costs $Y/year in retention. Net NPV is negative."

Staff signal: **bring the data, not just an opinion**. Don't agree or refuse without the curve.

---

## 9.2 "Your pCTR model degraded — calibration drifted. What happened and how do you fix?"

**Staff:**

Possibilities (in order of likelihood):
1. **Distribution shift**: query mix changed (holiday, news event); training data no longer reflects current. Refit calibrator immediately on recent data; check if ECE recovers.
2. **Feature pipeline bug**: a feature silently broken, values out of expected range. Check feature distributions against training.
3. **Catalog churn**: new ad campaigns spike, dominating the distribution; model hasn't seen them. Cold-start features become disproportionately important.
4. **Deployed wrong calibrator**: model promoted without matching calibrator. Rollback and redeploy correctly.
5. **Reserve price miscalibration**: reserves set based on old CTR; auction behavior shifted. Recompute reserves.

Fix process:
- Immediate: refit calibrator on last 24 h.
- Verify segment calibration — per-segment re-fit if global doesn't recover.
- If drift persists: investigate feature pipeline; roll back model if feature issue not found.

**Staff signal: enumerate the tree, not debug the first hypothesis.**

---

## 9.3 "Advertiser X is complaining they're being over-charged. Investigate."

**Staff:**

Audit tree:
1. **Pull auction logs** for advertiser X's recent clicks. For each, verify:
   - pCTR, quality, bid used.
   - Second-place score.
   - GSP pricing formula.
   - Reserve price applied.
2. **Calibration check**: their realized CTR vs. predicted. Over-prediction = auction over-ranked them → they won more and paid more than their "true" effective rate.
3. **Pacing check**: were they under-paced such that their effective participation rate was lower than expected?
4. **Smart-bid check**: if tCPA, is their actual CPA over their target? If so, our pCVR is miscalibrated for their campaigns.
5. **Competitive check**: has a new aggressive bidder entered their keyword space? GSP prices may be legitimately up.

Resolution options:
- If calibration bug: re-fit, refund overcharges.
- If smart-bid drift: alert advertiser, suggest tuning.
- If legitimate market shift: explain to advertiser, offer tools to adjust.

Auditability is why we have auction logs sampled at 1%. Without them, advertisers lose trust.

---

## 9.4 "How do you handle a new advertiser with no historical data?"

**Staff:**

Cold advertiser:
- **Retrieval**: include them based on content-only targeting (no historical CTR).
- **Pricing**: they bid competitively; auction handles them.
- **pCTR**: default to category-mean CTR with wide confidence. Explicit "cold ad" prior.
- **Pacing**: first-day budget capped to 1.2× target. Conservative.
- **Exploration**: small budget-carve-out for "learning bids" on uncertain candidates. Without exploration, no signal → permanent uncertainty.
- **Early-signal ingestion**: as first ~1000 impressions accrue, update pCTR estimates, tighten intervals.

After 2–4 weeks, they're "warm" and behave normally.

**Staff note**: the exploration budget is a cost — advertiser pays for learning clicks that may not convert. Make this explicit and budget it.

---

## 9.5 "Design a new smart-bid type: 'maximize store visits.'"

**Staff:**

- **Signal**: store visits (geofenced mobile signal, loyalty-card swipes).
- **Attribution**: click/view → store visit within N days, at stores within advertiser's geofence.
- **Prediction head**: `P(store_visit | click)` or `P(store_visit | impression)`. Train with joint-signal labels.
- **Effective bid**: `target_cost_per_store_visit × predicted_P(store_visit | click)`.
- **Data**: requires partnerships or SDK signals — privacy-sensitive, consent-required.

Tradeoffs:
- Privacy: geolocation data is regulatory-sensitive. GDPR, CCPA compliance.
- Noise: store-visit signal is sparse and noisy.
- Attribution: view-through attribution (impression → store-visit without click) is methodologically contentious.

Staff signal: identify the product complexity (privacy, attribution model), not just the ML.

---

## 9.6 "Auction prices dropped across the board yesterday. Diagnose."

**Staff:**

Possibilities:
1. **Calibration change**: a new calibrator was deployed; pCTR scores shifted. Winner scores changed; GSP prices shifted. Check calibration-version change log.
2. **Reserve change**: reserve prices lowered (intentional or bug).
3. **Pacing change**: more advertisers throttled aggressively → less auction competition → second-place scores dropped → winners pay less.
4. **Retrieval change**: fewer candidates per auction → less competition.
5. **Market shift**: advertiser budgets genuinely lower (seasonality, macro).
6. **Model retrain**: L3 retrained, score distribution shifted.

Diagnosis:
- Audit change log for deployments in last 24 h.
- Check metrics: candidate count per auction, winner-second-score ratio, reserve-hit rate.
- Per-segment: drop uniform or localized? Segment-specific clue points to segment-specific cause.
- Revert candidate changes one at a time.

**Root-cause analysis is a Staff-level skill**. Enumerating, isolating, reverting with discipline.

---

## 9.7 "You win the auction but the advertiser's landing page is down. What happens?"

**Staff:**

- **Click is served** (we don't know landing is down until click).
- **User hits broken page.**
- **Billing**: advertiser charged (we served the click).
- **Advertiser complaint**: they don't want to pay for clicks to a broken page.

Resolution:
- **Landing page monitoring**: platform periodically checks landing pages; if DOWN flag is set, ad is de-prioritized / suspended at retrieval.
- **Post-hoc refund**: clicks during the DOWN window are refunded.
- **Advertiser notification**: alert advertiser of the issue.
- **Quality score impact**: repeated downs reduce quality score.

Staff signal: anticipate the multi-touch failure mode — broken page isn't just a click event, it's a trust event.

---

## 9.8 "How do you handle coordinated bidding (auction collusion)?"

**Staff:**

Rare but real: groups of advertisers (or one entity with multiple accounts) colluding to manipulate auction dynamics.

Detection:
- **Graph analysis**: advertiser accounts with suspicious ownership similarity (common billing, IPs, ad-text patterns).
- **Behavioral correlation**: accounts whose bids move in lockstep.
- **Synthetic competition**: fake accounts bidding just below real ones to inflate second-price.

Mitigations:
- Combine related-account bids into one — they compete as a single entity.
- Hidden floor prices — reduce effectiveness of synthetic-competition strategies.
- Policy actions: account suspension for coordinated abuse.

---

## 9.9 "Your pCTR model improves AUC by 5%. Ship?"

**Staff:**

Not automatically.

Checks:
- **Calibration**: AUC up doesn't imply calibration improved. Did ECE worsen or improve? If ECE worsened, auction behavior degrades.
- **Per-segment**: AUC up in aggregate could mask regressions in small segments (cold ads, specific verticals).
- **Counterfactual replay**: what would auction outcomes have been? Did winners shift? Do prices increase or decrease?
- **Revenue simulation**: simulated revenue change.
- **Advertiser-side impact**: would advertiser CPAs change dramatically? Tight coupling via smart bidding.

If all checks pass: shadow → canary → ramp with long-horizon advertiser-retention monitoring.

**Staff move**: AUC alone is not a ship decision for an ads model. Calibration and counterfactual revenue are gates.

---

## 9.10 "Pitch an experiment you'd run next quarter."

**Staff:**

Sample: "I'd run a reserve-price-optimization experiment for long-tail queries. Current reserves are flat per-site; I hypothesize they're too low for some query segments (low-competition, high-intent) and too high for others. Approach: segment queries by historical auction-depth and win-value; set per-segment reserves tuned to simulated revenue. Geo experiment (can't user-A/B this because auction competition shifts). 6 weeks. Primary metric: revenue per ad-eligible query. Guardrails: fill rate, ad relevance, advertiser retention for affected segments. Expected: 2–4% revenue lift on long-tail; minor fill-rate decline; advertiser retention stable."

Structure: problem identification → hypothesis → intervention → experiment design → predicted tradeoff → measurement. That's a Staff pitch.

---

## 9.11 "You're given a budget of $X engineering-years for integrity. Where do you invest?"

**Staff:**

Rank by ROI:
1. **Sync IVT improvements** — catches more at click-time, reduces refund volume, least complex to deploy.
2. **Active-learning pipeline** for adversarial ML — force-multiplies detector team.
3. **Cross-platform / industry data sharing** — IAB consortia; small investment, big signal.
4. **Brand safety classifier upgrades** — if advertisers are pulling ads over safety concerns, this is blocking revenue.
5. **Cloaking detection** — research-heavy, long horizon, high impact if done.
6. **Red team expansion** — proactive testing finds gaps before adversaries.

Avoid:
- Building every detector from scratch. Partner where possible.
- Over-investing in categories with low prevalence (novelty over impact).

Staff move: **prioritize by ROI × urgency, justify with metrics**.

---

## 9.12 "Tell me about a time a change regressed something unexpected."

**Staff** (sample story structure):

"We deployed a new pCTR model that improved aggregate AUC by 3%. Shadow was clean, canary metrics looked fine. But within 3 days on 10% traffic, a specific advertiser segment — large e-commerce advertisers on broad-match queries — reported a 40% CPC spike. Investigation: the new model had better calibration for tail queries but slightly worse calibration for one specific query-intent segment where these advertisers were concentrated. Their effective bids under tCPA shifted, winning positions they previously lost and paying more. Fix: per-segment calibrator layer; refit for the affected segment; advertiser CPA normalized within 48 h. Learning: shipped calibration-per-segment as a platform investment; advertisers in other segments would have had similar failures eventually."

Interviewer hears: specifics, diagnosis, fix, generalized learning that changed process.
