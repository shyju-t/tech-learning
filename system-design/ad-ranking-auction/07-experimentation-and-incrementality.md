# 07 — Experimentation & Incrementality

Read `../ecommerce-search-ranking/07-experimentation.md` for the standard A/B machinery. This file covers what's *unique to ads*: incrementality measurement, ghost ads, advertiser-side evaluation, and why naive A/B mis-attributes ad effectiveness.

---

## 7.1 What stays the same

- Sticky hash assignment.
- CUPED, stratification, sequential testing.
- A/A continuous validation.
- Ship/kill registry.

---

## 7.2 The unique question: "incrementality"

**Naive A/B**: split users 50/50; measure conversions in treatment vs control. Difference = ad effectiveness.

Wrong because:
- Treatment users see ads that drive clicks → conversions.
- But some of those conversions would have happened anyway. The user would have searched the brand, found the website, and converted without the ad.

**Incremental conversions** = conversions caused *by* the ad, not just conversions that happened after the ad.

Distinction matters because:
- Advertiser ROI calculations should be based on incremental, not total.
- Platform revenue based on charges-for-non-incremental is fragile (advertiser eventually realizes and cuts spend).

---

## 7.3 Ghost ads

Method to measure incrementality without showing the ad:
- For control users, run the auction normally and **identify the ad that *would have* been shown (the "ghost ad")**.
- Don't actually show it.
- Track whether the user converts within attribution window.
- Compare conversion rate among (treatment users who saw ad) vs (control users who would-have-seen the same ad).

The difference is the incremental conversion rate of the ad.

Implementation:
- Auction runs identically in both arms.
- Treatment: ad served; click/impression billed.
- Control: ad not served; ghost-ad logged for attribution; advertiser not billed.
- Conversion attribution compares.

Cost: control users see fewer ads → less revenue from control. Manage as a sampled holdout (e.g., 1% of users).

---

## 7.4 Lift studies — the advertiser-facing version

Advertisers pay platforms for lift studies:
- Their campaign runs for N weeks.
- Platform measures incremental conversions vs holdout.
- Reports back: "your $1M ad spend drove $1.5M in incremental sales."

This is a productized incrementality measurement. Implementation similar to ghost ads but at advertiser-campaign level.

Tradeoffs:
- Holdout costs the advertiser ad reach and platform revenue.
- Statistical power requires significant scale; small advertisers can't run rigorous lift studies.
- Results can be unflattering — incrementality often substantially less than gross attributed conversions. Politically sensitive.

---

## 7.5 Geo / time-based experiments

For changes affecting auction dynamics (e.g., new pCTR model, new reserve prices), per-user randomization may not be enough — auction outcomes depend on the population.

**Geo experiments**: same idea as MegaMart marketplace — assign DMA-level cohorts to arms. Control auction is genuinely separate from treatment auction.

**Switchback experiments**: alternate site-wide between arms by time block. Eliminates spatial interference; introduces temporal variance.

Choose based on the change being tested.

---

## 7.6 Experimentation across measurement systems

A subtle complexity: ad systems have multiple measurement perspectives:
- **Platform metrics**: revenue, fill rate, advertiser retention.
- **Advertiser metrics**: their CPA, ROAS, conversion volume.
- **User metrics**: ad engagement, complaints, post-click satisfaction.

A change can win on one and lose on another. **Decide which metric system rules** before launching the experiment.

Common defensive move: require improvements (or non-regression) on platform AND user metrics; advertiser-side metrics are tracked but not blocking unless catastrophic.

---

## 7.7 Long-horizon — advertiser retention

A change that boosts short-term revenue can drive advertisers away over months. Analogous to recs binge-then-churn, but the customer here is the advertiser.

- **Quarterly retention** by cohort: % of advertisers in cohort X who continue to spend.
- **Spend churn**: advertisers who reduce spend by > 50% YoY.
- **Account mortality**: advertisers who deactivate.

Long-horizon holdouts (3-6 months) for major auction or pricing changes.

---

## 7.8 A/B for calibration changes

Calibration refits don't usually go through A/B — they're deployed in the same release as the model they calibrate. But a *new calibration approach* (e.g., switching from isotonic to per-segment isotonic) is an experiment.

Considerations:
- Calibration changes affect prices, which affect advertiser experience immediately.
- Per-segment calibration might over-fit small segments.
- Roll out per-segment: per-vertical, per-region.

---

## 7.9 Pacing experiments

Changes to pacing affect advertiser experience strongly. A new pacing algorithm might smooth spend better but produce a different bid landscape:
- Other advertisers see different competition pattern.
- Auction outcomes shift even for non-treatment ads.

Experiment carefully. Geo or switchback.

---

## 7.10 Specific pitfalls

- **Network effects**: changes that affect auction outcomes change *everyone's* prices, including non-treatment ads. Pure user-level A/B is contaminated.
- **Smart-bid models adapt**: an experiment that changes pCVR scoring affects smart bidders' effective bids. Their behavior in arm A is not what they'd do in arm B because the system itself behaves differently.
- **Advertisers respond**: if treatment arm has higher CPC, advertisers in that arm might cut budget — a real-world response that further confounds.
- **Holdout shrinkage over time**: an advertiser in long-term holdout may stop spending entirely; their "effect" is then zero; measurement distorts.

---

## 7.11 What to say to demonstrate Staff-level on experimentation

- "Naive A/B over-counts ad-attributed conversions; incrementality measurement via ghost ads is the gold standard."
- "Ghost ads in control arm: run auction, log would-have-shown ad, don't bill, measure ghost-attributed conversions vs treatment."
- "Lift studies are a productized incrementality offering; statistical power requires scale, small advertisers can't run them rigorously."
- "Auction-affecting changes need geo or switchback experiments — per-user randomization is contaminated by auction-wide effects."
- "Long-horizon retention is the advertiser equivalent of consumer churn. 3-6 month holdouts for major auction changes."
