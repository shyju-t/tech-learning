# 05 — Shelves, Diversity & Page Composition

This is the file that doesn't have an analog in the MegaMart search design. It's the make-or-break for Staff at a recs company. In search, the ranker's output is the SERP (modulo re-rank). In recs, the ranker's output is *inputs* to a page-level combinatorial optimization. Treat this as the main event.

---

## 5.1 Why page composition is a distinct problem

The page has:
- ~20–30 shelves.
- Each shelf has ~40 items.
- Each item has a base utility from the ranker.
- But **additive utility across the page is the wrong objective** — it over-rewards repetition.

Concrete: if Ted Lasso is the highest-utility item for Alice:
- It wins Shelf 1 (top personalized).
- It wins "Comedies" (top in genre).
- It wins "Because You Watched The Bear."
- It wins "Top 10 in US."
- The hero banner is Ted Lasso.

Five Ted Lasso slots on one page. Alice clicks one — or gets bored of seeing it and scrolls. **All the utility after the first slot is wasted.** The composer's job is to avoid this.

---

## 5.2 The composition problem formulated

Inputs:
- Candidate shelves: ~30 candidate shelves with (source, reason code, candidate items with per-item utility).
- Global constraints: hero slot, max shelves on page (20–25), max duplicates per title (≤ 2).
- Per-profile novelty: impression counts for each item in last 7 / 30 days.
- Licensing, maturity filters.

Objective (loosely):
```
maximize     Σ_shelf shelf_expected_value(shelf, position_on_page) 
           · novelty_discount(shelf for this profile)
           · coverage_bonus(shelf vs other selected shelves)

subject to   ≤ N total shelves
             each item in ≤ K shelves
             certain shelf types forced (Continue Watching, hero)
             intra-shelf diversity (MMR/DPP)
             filters: licensing, maturity, device
```

This is a submodular maximization problem with constraints — NP-hard in general, but greedy approximations give > 63% of optimal (classical result for submodular objectives), which is plenty.

---

## 5.3 Greedy composition algorithm

In practice:

1. **Force Continue Watching** into position 1 if non-empty.
2. **Select hero** (single highest-utility-under-constraints title, reserved for full-bleed slot).
3. **For each page slot** (2..N): pick the candidate shelf with highest marginal benefit, where marginal benefit is shelf_EV adjusted for:
   - **Novelty decay.** If user has seen this shelf's theme recently (e.g., 'Top 10' every day), discount.
   - **Coverage penalty.** If shelf's top items overlap with already-selected shelves, discount (this is the submodular diminishing-returns property).
   - **Editorial or rotation requirements.** Include a "New Releases" shelf at least once if the profile is engagement-heavy but hasn't seen new titles recently.
4. **Remove** the selected shelf's items from the pool of items available to later shelves (or apply a strong penalty — "already shown" flag). This enforces inter-shelf dedup.
5. **Intra-shelf MMR** for the selected shelf: among its candidates (after dedup), pick top-40 balancing utility and diversity.

Rinse to 20–25 total shelves. Stop when marginal benefit drops below threshold.

**Runtime:** 20 iterations × 30 shelves × 40 items = small. ~10 ms implemented in C++ / Go. Well within the 60 ms budget.

---

## 5.4 Diversity measures

Diversity is a first-class metric.

### Intra-shelf
- Pairwise cosine in item embedding space; MMR with λ ∈ [0.3, 0.7] (0.3 = diversity-favoring, 0.7 = relevance-favoring).
- Genre-tag Jaccard as interpretable alternative.

### Inter-shelf
- Item overlap coefficient between shelves.
- Theme overlap — two shelves labeled "Comedies" and "Because You Watched Ted Lasso" are highly thematically overlapped.

### Page-level (profile-level)
- Over 7 days of homepages for this profile, the Gini of items shown (inequality of exposure across catalog).
- Expected Popularity Complement (EPC) — how much non-popular content is in the top-N across the profile's history.

### Catalog-level
- Effective Catalog Size (ECS) across all profiles (see §1.3 of problem framing).

**Staff signal:** you treat diversity as a multi-level metric with different measurement points, not as a vague "MMR."

---

## 5.5 Novelty and repeat exposure

Some shelves (Continue Watching, Top 10) repeat every day. Some (BYW for a specific anchor) repeat until the anchor decays. Staff candidates distinguish:

- **Intentional repetition** — Continue Watching must show the same items until played.
- **Novelty decay** — a shelf seen 10 times without engagement should be discounted or dropped.
- **Re-introduction** — an item shown 7 days ago without engagement might be worth showing again with different framing. But an item thumbs-downed should never be shown again (hard negative).

Track:
- Per (profile, item): last 30 days of impressions, clicks, plays, completions, thumbs.
- Per (profile, shelf_type): last 30 days of shelf impressions, engagement rate.

Feeds back into novelty discount at composition time.

---

## 5.6 Explainability / reason codes

"Because you watched X" is a shelf title that's also a product feature. Reason codes matter.

Good reason codes:
- "Because you watched Ted Lasso"
- "Top 10 in United States Today"
- "Comedies you might enjoy"
- "New Releases this week"

Bad reason codes (things to avoid):
- "Recommended for you" — meaningless, tells the user nothing.
- "You might also like" — same.

Reason codes are emitted by the CG source (e.g., BYW with anchor title; genre shelf with genre name). The composer selects which shelves to surface, which means it's also selecting which reason codes to show. Users with too many same-themed shelves ("4 different BYW shelves") read as broken.

---

## 5.7 Hero banner

Full-bleed top-of-page real estate. Special rules:
- Single item.
- Usually a new or high-priority title (editorial override common).
- Must have hero-quality assets (4K still, trailer, billboard art).
- Often a business lever — the hero drives 20%+ of first-day views on new titles.

Implementation: hero is selected with its own constraints before shelf composition, and removed from shelf candidate pools (so it doesn't appear in "Top 10" below itself).

---

## 5.8 Infinite scroll & pagination

A homepage is lazy-loaded. First 3 shelves painted immediately; shelves 4-onwards load as user scrolls.

- Above-fold latency (first 3 shelves) dominates page-paint P95.
- Below-fold shelves can be computed async and cached; can include lower-priority shelves that didn't make the above-fold cut.
- Client prefetches on scroll-approach; server pre-computes next 5 shelves while sending current 3.

Implications for latency budget: shelf composition for above-fold must be fast; below-fold composition can trade latency for quality.

---

## 5.9 Per-device composition

- **TV (remote navigation):** big art, fewer shelves per view, D-pad navigation → fewer items per shelf (20), larger thumbnails.
- **Mobile:** 2-wide shelf, 40 items, denser page.
- **Web:** hybrid.

Not just a styling difference — different composition policy. TV users are more passive; they need higher-confidence recommendations (they don't type, they don't filter). Mobile users snack — more exploration value. Device is a feature in the composer's objective function.

---

## 5.10 A/B testing the composer

This is subtle because composer experiments change *the entire page layout*, not a single ranking. Key points:
- Experiment at the composer level, not the ranker level. The ranker output is shared across variants; only the composition differs.
- Guardrails: first-shelf engagement rate; total session engagement; 30-day retention.
- Long-horizon measurement because composer changes affect user browsing habit more than ranker changes do.

---

## 5.11 Common failure modes

- **Over-diversification.** MMR λ too low → shelves look random → user scrolls past everything because nothing is compelling. Tune λ per device, per user cohort.
- **Under-diversification.** Single anchor (Ted Lasso, just completed) dominates the page. Composer penalty for anchor overuse.
- **Shelf churn.** Every day user sees entirely different shelves → loses mental map → harder to navigate. Stable shelf scaffolding (Continue Watching, Top 10, genre shelves with familiar titles) mixed with fresh shelves.
- **Editorial blind spots.** Composer doesn't know an editorial shelf was a marketing push and drops it. Mitigate: editorial shelves have a minimum-position constraint configurable by the marketing team.
- **Session length collapse.** Composer over-optimizes first-shelf engagement → user plays from first shelf every session → below-fold shelves never explored → content discovery stalls. Measure session depth as a guardrail.

---

## 5.12 What to say to demonstrate Staff-level on composition

- "Page composition is a constrained submodular maximization; greedy gets you 63% + of optimal, fast enough to run online."
- "Diversity is a multi-level metric: intra-shelf, inter-shelf, profile-level over 7 days, catalog-level ECS. Each has a measurement and a knob."
- "Reason codes are a product surface — shelves without comprehensible reason codes erode trust. Composer manages reason-code diversity too."
- "Device-specific composition policy, not just device-specific styling. TV users need higher-confidence, fewer shelves; mobile can afford exploration."
- "A/B composer changes require long-horizon metrics; they affect browsing habit more than ranker changes do."
