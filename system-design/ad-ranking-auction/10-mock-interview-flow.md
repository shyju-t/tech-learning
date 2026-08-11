# 10 — Mock Interview Flow (60 minutes)

60-minute Staff interview script for "design ad ranking for Search Ads / Meta Ads / MegaMart Promoted."

---

## Minute 0–5: Framing

**You do:**
- Restate: which surface (search / feed / product page). Anchor search ads for cleanest auction story.
- Clarify auction format (GSP default), bid types (CPC + tCPA), scale (70K QPS ad-eligible, 10M advertisers, 50 ms budget), latency.
- State metrics hierarchy: NRPQ as north star, advertiser retention as long-term brake, calibration as core safety.
- Non-goals: billing, creative editing, conversion pixel, organic.
- Hard constraints: latency, calibration ECE < 1.5%, budget enforcement, policy compliance, click-fraud refunds, reproducibility.

**Key signal**: you name **"GSP auction" and "calibration as central safety"** in minute 3.

---

## Minute 5–15: Architecture

**You do:**
- Draw the pipeline: Ad Request → Retrieval → Quality+pCTR → Bid resolution → Pacing → Auction → Re-rank/Blend.
- Call out why stages are in this order (bid resolution depends on pCVR; pacing between bid resolution and auction; auction last and pure).
- Score formula: `bid × pCTR × quality`.
- GSP pricing.
- Per-layer SLO table.

**Likely interruption**: "Why GSP not VCG?" → VCG is more truthful but harder for advertisers to model; GSP is operationally simpler and industry default.

---

## Minute 15–25: Auction internals + calibration

This is the deep technical section. Spend time.

**You do:**
- GSP pricing walk-through with example: three ads, three scores; who pays what.
- Quality multiplier role — user protection inside the auction.
- Reserve prices, per-query optimization.
- Slot-specific CTR decay; position-corrected or position-aware pCTR.
- Calibration: daily isotonic refit; per-segment (vertical, device, ad-format); ECE monitored per segment.
- Multi-task DNN: pCTR / pCVR / value / quality heads, each calibrated.
- Cold ads with exploration budget.
- Calibrator versioned *with* model artifact — shipped together, not separately.

**Signal**: calibration-per-segment, calibrator-as-versioned-artifact, smart-bid effective-bid coupling to pCVR.

**Likely interruption**: "What happens if calibration drifts mid-day?" → file 9.2.

---

## Minute 25–35: Pacing, smart bidding, retrieval

**You do:**
- Pacing as control theory: PI controller per advertiser, setpoint based on diurnal × budget, look-ahead forecasting.
- Throttle factor in auction filter; hybrid throttle-bid-adjust.
- Hard cap at 100% budget with 2% tolerance.
- Smart bidding: tCPA / tROAS compute effective bid per query using pCVR. Tight calibration coupling.
- Retrieval: multi-axis intersection (keyword + audience + geo + device + schedule + negative keywords + frequency caps), inverted index per axis, embeddings for broad-match/semantic.
- Cold advertiser pacing — conservative first day.

**Signal**: pacing-as-control-theory (not "stop at budget"), smart-bid-calibration coupling.

**Likely interruption**: "What if pacing service goes down?" → default to last-known throttle; conservative defaults; alert; hard cap remains intact.

---

## Minute 35–45: Measurement, experimentation, integrity

**You do:**
- Incrementality: naive A/B over-attributes; ghost ads measure lift.
- Lift studies as advertiser-facing product.
- Geo/switchback for auction-affecting changes (per-user A/B is contaminated).
- Long-horizon advertiser retention (3–6 month holdouts).
- IVT: sync (fast, obvious) + async (deep, refund within 24 h). 1–5% industry refund rate.
- Click fraud detection, bot networks, click farms — defense in depth.
- Brand safety: context classification × advertiser preferences.
- Policy enforcement: pre-approval + continuous re-scan + user reports + classifiers. Action ladder.
- Audit logs sampled at 1% — reproducibility for advertiser disputes.

**Signal**: incrementality via ghost ads, auditability as trust, IVT as sync+async with refund SLA.

---

## Minute 45–52: Curveball

Pick one from §9. Most likely:
- Revenue vs UX curve (show the CFO the NPV curve).
- Advertiser overcharge investigation (audit tree).
- pCTR AUC up but ship-or-not (calibration/counterfactual checks gate it).
- New smart-bid type (privacy, attribution complexity).

3–4 minutes.

---

## Minute 52–60: Wrap

> "Three things I'd double-click on if I had more time: reserve price optimization per query segment, which I think most ad systems under-invest in; cross-region calibration consistency, which is operationally hard with multi-region models; and advertiser-side transparency tools, so disputes resolve in the advertiser's dashboard instead of escalating to account managers. I'd also push back on 'replace the pCTR model with an LLM.' Latency, calibration, and cost are not there yet for 70K QPS; better uses for LLMs today are creative-quality classification and policy compliance review, not the core bidding model."

Staff ending: know when not to build.

---

## Grading rubric

| Dimension | Weak | Strong |
|-----------|------|--------|
| Framing | "Rank ads" | GSP auction, calibration central, multi-stakeholder |
| Architecture | Linear ranking pipeline | Full pipeline with pacing between bid resolution and auction |
| Auction | "Second-price auction" | GSP math, score formula, quality multiplier rationale, reserve |
| Calibration | Mentions it | Per-segment, daily, versioned with model, smart-bid coupling |
| Pacing | "Stop at budget" | Control theory, PI controller, look-ahead forecast |
| Smart bidding | Doesn't mention | tCPA/tROAS effective bid, calibration tight-coupling |
| Experimentation | "A/B" | Incrementality, ghost ads, geo for auction changes |
| Integrity | "Spam filter" | IVT sync+async, brand safety, fraud taxonomy, refund SLA |
| Tradeoffs | Agrees | Brings data; quantifies NPV; pushes back structurally |
| Ops | "Monitor" | Auction logs for reproducibility, per-layer SLOs, refund ops |

Strong on 7+/10 = Staff. Drill weak rows.

---

## Self-practice

1. Recite GSP pricing from scratch, with a numeric example.
2. Recite the pipeline narrative (file 2) in under 2 minutes.
3. Pick a curveball (§9); 3-minute response.
4. Mock with a peer; practice defending auction mechanism design over an hour.

---

## Final note on ads interviews

The dominant failure mode for Staff-level candidates on ads interviews is **treating this as organic ranking + prices**. The auction is genuinely different. Calibration is genuinely a hard constraint. Pacing is genuinely control theory.

If you anchor the interview on these three points in minute 5, the rest of the conversation lifts. If you let the interview unfold as "recs with bids tacked on," you'll struggle to recover in the auction deep-dive.
