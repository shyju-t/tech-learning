# 02 — High-Level Architecture

The shape of an ad system is more pipeline-like than recs/feed because each stage has a defined role with a hard constraint: retrieval finds candidates, models predict probabilities, the auction decides allocation and pricing. Get the pipeline right; every component has its own design depth.

---

## 2.1 The diagram

```
 user query (or feed view, etc.)
      │
      ▼
 ┌──────────────────────┐
 │  Ad Request Service  │
 │  - resolve user      │
 │  - geo, device       │
 │  - SERP context      │
 └──────┬───────────────┘
        │
        ▼
 ┌──────────────────────┐
 │  Ad Retrieval        │
 │  - keyword match     │
 │  - broad / semantic  │
 │  - audience targeting│  ~1000 candidates
 │  - hard policy filter│
 └──────┬───────────────┘
        │
        ▼
 ┌──────────────────────┐
 │  Quality + pCTR pred │
 │  - L2: light GBDT    │  cut to 200
 │  - L3: DNN, batched  │  pCTR + pCVR per candidate
 └──────┬───────────────┘
        │
        ▼
 ┌──────────────────────┐
 │  Bid Resolution      │
 │  - manual CPC: bid   │
 │  - tCPA: bid = CPA × pCVR   (effective bid)
 │  - tROAS: bid = ROAS × pConv × value
 └──────┬───────────────┘
        │
        ▼
 ┌──────────────────────┐
 │  Pacing Filter       │  drop ads whose advertisers
 │  - per-advertiser    │  are over-pacing
 │  - throttle factor   │
 └──────┬───────────────┘
        │
        ▼
 ┌──────────────────────┐
 │  Auction             │
 │  - Score = bid × pCTR × quality
 │  - Reserve price filter
 │  - Sort by score desc
 │  - GSP pricing       │
 │  - assign to slots   │
 └──────┬───────────────┘
        │
        ▼
 ┌──────────────────────┐
 │  Re-rank / Blend     │  with organic results
 │  - position rules    │
 │  - density limits    │
 └──────┬───────────────┘
        │
        ▼
   ads + organic page → user
        │
        ▼ impressions, clicks, conversions
 ┌──────────────────────┐
 │  Event Logging        │──▶ Kafka ──▶ training, billing, attribution
 └──────────────────────┘
        │
        ▼
 ┌──────────────────────┐
 │  IVT / Fraud Filter  │  flag invalid clicks (sometimes async, hours)
 └──────┬───────────────┘
        ▼
 ┌──────────────────────┐
 │  Conversion Service  │  receive conversion events from advertiser pixel
 │  - attribute to clicks│
 │  - feed back to model │
 └──────────────────────┘
```

Planes throughout: feature store (online + offline), model registry, experimentation, policy/budget service, billing/attribution, integrity, observability.

---

## 2.2 Per-component SLO and ownership

| Component | P95 latency | Owner | Release | Failure mode |
|-----------|-------------|-------|---------|--------------|
| Ad Request | 5 ms | Platform | weekly | Reject query — no ads served |
| Retrieval | 15 ms | Targeting team | weekly | Reduce candidate count |
| Quality / pCTR | 15 ms | Modeling | 2×/week + canary | Use last-known scores; halt experiments |
| Bid resolution | 3 ms | Platform | weekly | Default to manual CPC bid |
| Pacing filter | 2 ms | Pacing team | hourly config | Skip filter; rely on next-tick reconciliation |
| Auction | 5 ms | Auction core | rare (high stability) | If auction fails, no ads served |
| Re-rank | 5 ms | SERP team | daily | Default position template |
| **Total** | **~50 ms** | — | — | Per-layer fallback; never serve random ads |

Total under 50 ms with headroom. The auction itself is fast (5 ms) — most time is ML scoring.

---

## 2.3 Why this stage decomposition

- **Retrieval and modeling are heavy** (lots of candidates, expensive ML).
- **Bid resolution sits between** because tCPA/tROAS bids depend on pCVR (model output).
- **Pacing is between bid resolution and auction** because pacing throttles based on the *effective bid*, not raw bid (under tCPA, throttling on raw bid would distort relative spend).
- **Auction is last and pure** — given finalized scores, mechanism is deterministic.

You can't reorder these without breaking semantics. Walk the interviewer through *why*.

---

## 2.4 The score formula (must know)

```
ad_score = effective_bid × pCTR × quality_score
```

Where:
- `effective_bid` = advertiser's bid for a click (CPC) — for tCPA, computed as `target_CPA × predicted_pCVR`.
- `pCTR` = predicted CTR for this user × query × ad combination, calibrated probability.
- `quality_score` = a combined quality factor: ad relevance to query, landing page experience, expected user satisfaction, ad creative quality. Conceptually a multiplier in [0.1, 10] or normalized 1–10.

**Why score = bid × pCTR × quality:**
- `bid × pCTR` = expected revenue per impression (eCPM-equivalent, since revenue per click × click rate = revenue per impression).
- `× quality` adds non-revenue user-experience penalty/boost.
- Sorting by this score → the ad with the highest expected platform value (revenue + quality-weighted UX) wins.

In a pure auction without quality, a low-quality high-bid ad would always win. Quality multiplier means low-quality advertisers must bid higher to compete, which both protects users *and* the auction (high bid + low quality → still considered, but harder).

---

## 2.5 Pricing — GSP basics

After ranking by `ad_score`, the winner pays the **minimum bid required to maintain its position**:

```
price_winner = (next_ad_score / (pCTR_winner × quality_winner)) + ε
```

So winner pays just enough to beat the second-highest score, normalized by their own pCTR × quality. This is "Generalized Second-Price" — the natural extension of single-slot Vickrey to multi-slot.

GSP is **not strategy-proof** (advertisers have weak incentive to shade bids) but is operationally simpler than VCG. Industry standard for many platforms.

Detail in file 5.

---

## 2.6 Pacing as a control loop

Each advertiser has a daily budget (say $10K/day). Without pacing:
- Morning: high-traffic queries; advertiser spends $10K by 11am.
- Rest of day: zero spend, zero ads served.
- Bad for advertiser (poor reach), bad for platform (lost revenue).

Pacing solution: throttle each advertiser's participation rate so spend smooths out to ~$1/$X per hour matching expected traffic distribution.

Closed-loop: monitor spend rate vs. target, adjust throttle factor. Discussed in detail in file 6.

---

## 2.7 Conversion attribution

Distinct subsystem.
- Advertiser installs a conversion pixel on their site.
- Pixel fires when user converts (purchase, signup, etc.).
- Conversion event sent to ad system with click-id (or fingerprint) reference.
- Attribution rules: last-click, multi-touch, view-through. Configurable per advertiser.
- Conversion feeds back into pCVR training and into tCPA bidding.

Latency: typically near-real-time (seconds) for conversion event ingest, hours for full attribution and model update.

---

## 2.8 IVT / fraud filtering

Synchronous filter at click time blocks obviously-invalid clicks (known-bad IPs, click farms, headless browsers). Async deeper analysis (hours) flags retroactively; advertiser is refunded.

A click charged today might be refunded next week; revenue accounting handles it. Industry IVT rates for advertiser refunds: 1–5% of clicks.

---

## 2.9 Walk-me-through narrative (~2 minutes)

```
"User searches for 'best running shoes.' SERP triggers ad request.

 1. Ad Request Service identifies user (logged-in or cookied), geo, device, SERP context.

 2. Retrieval finds candidate ads:
    - Keyword match: ads bidding on 'running shoes' or related (1000 candidates).
    - Broad-match expansion via query embedding similarity (500 more).
    - Audience targeting: ads targeted to user's audience segments (200 more).
    Combined ~1500, deduped by ad_id, hard-policy-filtered (no banned categories) → 1000.

 3. Quality + pCTR/pCVR scoring:
    - L2 GBDT scores 1000 on cheap features (~80), cuts to 200.
    - L3 DNN scores 200 on rich features including query embedding,
      user history, ad creative embedding. Outputs calibrated pCTR, pCVR.

 4. Bid resolution: for each ad, compute effective bid.
    - Manual CPC: take advertiser's bid.
    - tCPA: effective_bid = target_CPA × predicted_pCVR.
    - tROAS: effective_bid = target_ROAS × predicted_pConv × predicted_value.

 5. Pacing filter: each advertiser has a throttle factor for current minute (computed
    by pacing service). If spend is over-pacing, throttle reduces participation. Some
    candidates drop out probabilistically.

 6. Auction: compute ad_score = effective_bid × pCTR × quality_score for each remaining.
    Sort descending. Apply reserve price filter (drop candidates below floor). Take top
    K to fill K ad slots. GSP pricing computed: each winner pays the bid required to
    maintain position.

 7. Re-rank: blend with organic SERP results — top 4 ads above organic, 3 ads below;
    enforce ad density per page limits.

 8. Render. User sees ads + organic.

 9. On click: log click, charge advertiser, fire IVT sync filter, record click-id.
    Advertiser pixel fires conversion later → attribute to click → update feature store
    and feed billing.

10. Async: deeper IVT analysis, refund for invalid clicks within 24 h."
```

Practice this. It hits every architectural component the interviewer needs to hear.
