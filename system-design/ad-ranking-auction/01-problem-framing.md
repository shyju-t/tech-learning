# 01 — Problem Framing

The first 10 minutes. The signal that separates ad-ranking interviews from search/recs is whether you frame this as **mechanism design with ML inside**, or as "a recs system with bids."

---

## 1.1 Clarify the problem

- **Surface:** Search ads (Google Search), feed ads (Meta/LinkedIn/Twitter), product page sponsored (Amazon/MegaMart), display network (banner)? *Anchor: Search Ads (cleanest auction model). Then mention how feed ads differ.*
- **Auction format:** GSP (generalized second-price), VCG (Vickrey-Clarke-Groves), first-price, hybrid? *Assume GSP — Google's pre-2019 default and still the most-taught.*
- **Bid types:** CPC (cost-per-click), CPM (cost-per-thousand-impressions), CPA (cost-per-acquisition / conversion), tCPA (target CPA), tROAS (target return on ad spend)? *All five exist; assume primary CPC + tCPA smart bidding.*
- **Targeting modes:** keyword, broad-match, audience, retargeting, contextual? *All; pin "keyword + broad-match" for search.*
- **Latency SLO:** Auction within search SERP latency budget. *Assume 50 ms for the entire ad pipeline (search SERP P95 is 300 ms total; ads is one component).*
- **Scale:** *Assume Google-search-class: 100K QPS peak with ad opportunities, 10M+ active advertisers, billions of ad creatives, queries seeking ads ~70% of search traffic.*
- **Objective:** Revenue, advertiser satisfaction, user experience? *Composite: short-term revenue × long-term advertiser retention × user-cost penalty.*

**Restatement:** "Design a Search Ads system that runs a GSP-with-quality auction in 50 ms P95 over 10M+ advertisers and billions of creatives, optimizing long-term revenue subject to advertiser ROAS, user experience, calibration, and integrity guardrails, with smart-bidding support and budget pacing."

---

## 1.2 Scale math

**Query side:**
- 100K peak QPS × 0.7 ad-eligible = 70K QPS to ad pipeline.
- Each query: ~1000 candidate ads after retrieval; ranked to top ~5 ad slots.
- 70K × 86,400 = **6B ad auctions/day**.
- Each auction returns 0–5 ads; expected ads-per-page ~3 if competitive.

**Advertiser side:**
- 10M active advertisers.
- Average ~50 active campaigns per advertiser.
- Average ~100 ad groups per campaign with ~10 keywords each.
- Total active keyword-targets: ~5B.
- Total active creatives: ~50B (multiple creatives per ad group, A/B'd internally by advertiser).

**Conversion side:**
- 6B auctions × ~2% CTR × ~3% CVR = **3.6M conversions/day**.
- Each tracked, attributed (potentially across multi-touch).

**Storage:**
- Bid landscape (advertiser × keyword × match-type × geo × etc.): tens of TB.
- Conversion attribution graph: petabytes over time.
- Click logs: 100B clicks/year × ~500 bytes = 50 TB/year hot.

These numbers force shard design and multi-region architecture.

---

## 1.3 Success metrics

The metric hierarchy is fundamentally different from organic ranking.

**Platform north stars:**
- **Net revenue per query (NRPQ).** Auction revenue minus user-experience cost. Long-term proxy for ad business health.
- **Advertiser retention rate.** % of advertisers who renew quarterly. Lagging indicator that catches over-extracting.

**Platform secondary:**
- Revenue per mille queries (RPM).
- Coverage (% of queries with ≥ 1 ad served).
- Average ad position fill rate (% of slots filled).

**Advertiser-side:**
- Average advertiser ROAS (return on ad spend).
- Cost per acquisition (CPA) variance — high variance means our calibration is off.
- Budget delivery rate — fraction of budget spent on planned schedule.
- Account churn rate.

**User-side:**
- Click rate on ads (CTR).
- Post-click satisfaction (bounce rate, return-to-search rate).
- Ad load (% of SERP that is ads).
- User-reported ad complaints.

**Calibration / integrity guardrails:**
- ECE (expected calibration error) on pCTR / pCVR.
- IVT (invalid traffic) rate served to advertisers.
- Policy violation rate (% of impressions of policy-violating ads).
- Brand safety — % of ads served on appropriate context.

**Counter-metrics:**
- Organic CTR change when ad load changes — substitution effect.
- "Top ad" CPC vs. expectation — advertisers paying surprising amounts.
- Refund / make-good rate to advertisers (a sign of system errors).

**Single-line summary:** maximize long-term net revenue, calibrated and policy-compliant, without overcharging advertisers or degrading user experience.

---

## 1.4 The advertiser interface (know this cold)

You will be asked. Advertisers configure:
- **Campaigns** with daily budget, schedule, geo/device targeting.
- **Ad groups** with keywords (or audiences for display) + bids.
- **Match types** (exact, phrase, broad, negative).
- **Bid strategies**: manual CPC, max-clicks, target-CPA, target-ROAS, max-conversions.
- **Creatives**: headlines, descriptions, images, sitelinks, etc.
- **Conversion tracking**: pixel/SDK installed on advertiser's site for conversion attribution.

The platform provides: keyword research tools, conversion forecast, bid suggestions, recommendations engine. These are products that consume the same data the auction uses.

---

## 1.5 Non-goals

- **Advertiser onboarding / billing.** Upstream.
- **Creative editing / preview.** Upstream.
- **Conversion-tracking pixel on advertiser site.** Upstream.
- **Customer support, account management.** Upstream.
- **Search quality / organic ranking.** Other team (`../ecommerce-search-ranking/` for that flavor).
- **Ad measurement / lift studies sold to advertisers as a separate product.** Adjacent.
- **Generative ad creative (auto-generating headlines).** Possibly upstream; not core.

---

## 1.6 Hard constraints

- **Latency:** 50 ms ad pipeline budget.
- **Calibration:** ECE on pCTR < 1.5%; per-segment too. If we miscalibrate, advertisers overpay or underpay → trust loss.
- **Budget enforcement:** never over-spend an advertiser's daily budget by > 2%. Industry norm: small overspend allowed (system can't be perfectly precise on a real-time auction), but overspend > 20% is a refund event.
- **Policy compliance:** policy-violating ads never served (or served and instantly removed; refund advertiser).
- **Click-fraud refunds:** invalid clicks must not be charged. IVT detection within 24 h.
- **Reproducibility:** every served impression must be reproducible — the auction it won, the price it paid, the model versions used. Auditable for advertiser disputes.
- **GDPR / CCPA:** tracking cookies, retargeting, audience features all subject to user consent / right-to-erasure.
- **Multi-region:** EU traffic served from EU; data residency.

---

## 1.7 What to say in the first 60 seconds

```
"One-sentence: design Search Ads — 70K QPS ad-eligible, 50 ms ad pipeline budget,
 10M advertisers, GSP-with-quality auction, optimizing long-term revenue subject to
 advertiser ROAS, calibration, user experience, and integrity guardrails.

 North star: Net Revenue Per Query, with advertiser retention as the long-term brake.
 Calibration is core safety: ECE < 1.5% on pCTR is non-negotiable.

 Non-goals: advertiser billing, creative editing, conversion pixel deployment, organic.

 Three structural points: this is mechanism design with ML, not pure ranking. Calibration
 is a constraint, not a metric. Budget pacing is control theory, not 'stop on empty.'
 I'll start with the architecture, then auction internals, then pacing, then measurement."
```

~70 seconds. You've signaled all three of the major Staff differentiators.
