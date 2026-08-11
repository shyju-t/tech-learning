# 10 — Mock Interview Flow (60 minutes)

60-minute Staff interview script for "design the Netflix homepage recommender." Time-budgeted with the signals a hiring manager looks for.

---

## Minute 0–5: Framing

**You do:**
- Restate as page composition, not ranked list. Biggest tell.
- Clarify: surface (home), content (movies+series), latency (1s full page, 400ms first paint), scale (500M profiles, 50K catalog, 30M concurrent).
- State north-star retention, proxies (watch-hours, take rate, play-through), guardrails (thumbs-down, new-title exposure, creator Gini, diversity).
- Non-goals: catalog management, CDN, search, billing, kids-content filtering (upstream).
- Hard constraints: licensing, maturity, day-parting, Continue Watching precedence.

**Signal:** do you pronounce "page composition" in the first minute? Do you quantify?

---

## Minute 5–15: Architecture

**You do:**
- Draw: Session → CG fan-out (10 sources) → L2 → L3 → Shelf Builders → Page Composer → SERP.
- Justify multiple CG sources (no query → no single source suffices; sources are complementary).
- Explain composer as constrained combinatorial optimization over shelves.
- Per-layer SLOs; mention lazy-loading for below-fold.

**Signal:** separation between ranker output and page composition. Acknowledgement that this is not a search SERP.

**Likely interruption:** "Why 10 sources, not 2?" → complementarity; retrieval is the ceiling in query-less settings.

---

## Minute 15–25: Candidate generation + ranker

**You do:**
- Walk through the big sources: two-tower, CF, session-seq, BYW, trending, new arrivals, cold-start defaults.
- For each: strength, weakness, refresh cadence, cold-item handling.
- Ranker: multi-task DNN, session-transformer encoder, heads for click/play/complete/thumbs-down/watch-time.
- Calibration per head; utility is configured, not baked.

**Signal:** naming candidate-source-as-feature (ranker uses source tag). Talking about watch-time vs. retention tradeoff.

**Likely interruption:** "How do you avoid binge-induction?" → model predicts proxies, policy weights A/B against retention, not watch-time.

---

## Minute 25–35: Shelves, diversity, composition

**This is the file that separates Staff from Senior in this domain.** Spend time.

**You do:**
- Explain page composition objective: not additive utility; submodular with diversity and novelty.
- Greedy algorithm with coverage penalty and novelty decay.
- Intra-shelf MMR/DPP.
- Inter-shelf dedup (title in ≤ 2 shelves).
- Hero selection with its own constraints.
- Device-specific policy.

**Signal:** composition as a combinatorial problem. Multi-level diversity measurement (intra/inter/profile/catalog).

**Likely interruption:** "What if one title wins every shelf?" → dedup cap + coverage penalty; explain composition logic.

---

## Minute 35–42: ML platform & experimentation

Fast pass — reference the MegaMart folder's material, highlight deltas.

**You do:**
- Model registry with dependency graph (two-tower refresh triggers L3 compatibility check).
- User embedding at serving is the scale issue (256 GB stored, session-layer computed per request).
- Catalog version as lineage.
- Experimentation: **long-horizon holdouts are the real read**. 30-day minimum for retention. Creator-exposure Gini as guardrail. Novelty decay measured in A/B curves.

**Signal:** long-horizon holdouts, not just "A/B it." Creator-side metrics surfaced unprompted.

**Likely interruption:** "What's the retention read on your last ranker change?" → talk about long-horizon holdout design explicitly.

---

## Minute 42–50: Data, labels, reliability

**You do:**
- Labels are graded, not boolean. Reward function calibrated to retention.
- Skip negatives use viewport telemetry — no viewport = guesswork.
- Position bias is multi-axis (shelf × within-shelf × above-fold). Propensity from randomization.
- Delayed labels mean per-head training windows.
- Feedback loop countermeasures: exploration, IPS, union-of-variants training, ECS monitoring.
- Latency headroom, graceful degradation per layer, device-specific fallbacks.

**Signal:** randomization experiments for propensity, not assumed. Feedback loops named and bounded.

---

## Minute 50–57: Curveball

One of:
- Filter bubble — measure and budget exploration.
- Creator fairness — exposure floor per new upload, Gini guardrails.
- Watch-hours up but retention flat — investigate per-segment before shipping.
- Cold user design.
- Embedding rotation after retrain — warm-start + alignment layer.

Pick one, 3–4 min. Reference §9.

---

## Minute 57–60: Wrap

> "Three things I'd double-click on if I had more time: slate-level off-policy evaluation for composer changes, the household / multi-profile privacy and feature design, and an exploration-budget optimizer that allocates exploration real estate to where it generates the most retention lift per impression cost. I'd also push back on a common ask — 'replace the homepage ranker with an LLM.' Our latency budget is 1 s, our page is 800 items, and our lift-over-current-stack isn't proven. I'd start with LLMs for generating reason codes and shelf titles, not for ranking."

Staff signal: you know when not to build.

---

## Grading rubric

| Dimension | Weak | Strong |
|-----------|------|--------|
| Framing | Says "design recommendations" and dives in | "Page composition, not ranked list" within 1 minute |
| Architecture | Draws one ranker | Candidate sources + shelves + composer, three problems |
| Retrieval | "Use a two-tower" | Multi-source, complementary, cold-start handled, freshness |
| Ranking | "Predict P(click)" | Multi-task, watch-time, retention-policy-tuned, reward-hacking aware |
| Composition | Skips this | Formal composition problem with diversity, novelty, reason codes |
| ML platform | Generic | Dependency graph, catalog version, user-embedding serving |
| Experimentation | "A/B" | Long-horizon holdouts, novelty decay plots, creator-side guardrails |
| Data | "Use clicks" | Graded rewards calibrated to retention, multi-axis position bias |
| Tradeoffs | Agrees | Pushes back with reasoning; names exploration-budget as measurable |
| Ops | "Monitor" | Specific metrics, device-specific degradation, alert thresholds |

Strong on 7+/10 = Staff. Drill weak rows.

---

## Self-practice

1. Read files 1–5 out loud, recite key points without reading.
2. Recite the 2-minute "walk me through a home load" without notes.
3. Pick one curveball from file 9 randomly; 3-minute response.
4. Full 60-min mock with a peer; practice pushing back on one suggestion.
