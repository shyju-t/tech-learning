# 07 — Experimentation

A search-ranking team that can't run 50 experiments per quarter will lose to one that can. Experimentation is **infrastructure**, not a feature. This file is about the scientific discipline and the platform that supports it — variance reduction, marketplace interference, sequential testing — and why each matters.

**Prerequisites:** `00-foundations-and-glossary.md` for acronym glossary (A/B, CUPED, IPS, FDR, mSPRT, PSI, TDI). For numbers cited (e.g., "CUPED cuts sample size by ~3×"), derivation logic is in the sections below.

---

## 7.1 What we're testing

Anything that affects what the buyer sees:
- A new ranker model (most common).
- A new feature added to the schema.
- New utility weights (re-balancing CTR vs GMB vs return-rate).
- New retrieval strategy (e.g., bumping ANN weight in fusion).
- UI changes that affect interaction (filters, infinite scroll vs pagination).
- Business rules (promoted-listing slot count, diversity floor).

Each is a **variant** — see §5.6 for how variants compose into the model registry.

---

## 7.2 The experimentation platform — minimum viable design

```
   ┌──────────────────────┐
   │  Experiment registry │  yaml: hypothesis, owner, KPIs, traffic split, variants
   └─────────┬────────────┘
             │
             ▼
   ┌──────────────────────┐
   │  Assignment service  │  hash(user_id, exp_id) → variant
   │  (sticky, fast)      │  cached at edge per session
   └─────────┬────────────┘
             │ variant_id in request header
             ▼
       Search stack consumes; each layer reads variant
             │
             ▼
       Impressions logged with variant_id
             │
             ▼
   ┌──────────────────────┐
   │  Metrics pipeline    │  daily rollup, per-variant
   └─────────┬────────────┘
             ▼
   ┌──────────────────────┐
   │  Stats engine        │  CUPED, CIs, sequential testing
   └─────────┬────────────┘
             ▼
       Decision dashboard
```

### Assignment

- **Hash-based**: `variant = hash(user_id || exp_id) mod 1000`. Sticky across sessions for the experiment lifetime.
- For logged-out users: hash a stable device id (anonymized).
- **Mutually exclusive layers**: experiments are partitioned into orthogonal "layers" so one user can be in multiple non-interacting experiments simultaneously (a UI experiment AND a ranking experiment). Layer = `hash(user_id || layer_id)` independently.

### Power calculation, before launch

Mandatory pre-flight check. The experiment registry yaml contains:

```yaml
hypothesis: "L3 v3 with new return-rate head improves GMB/session by ≥ 0.5% with no regression on latency"
primary_metric: gmb_per_session
mde: 0.005          # minimum detectable effect
baseline_value: 12.40   # $ GMB per session
baseline_std: 35.2
alpha: 0.01
power: 0.80
required_sample: 1.4M sessions per arm  # computed
duration_estimate: 7 days at 5% traffic
```

If MDE × required sample × duration is unreasonable, you don't run the experiment — you bundle it with related changes or drop it.

A common error to flag: **A/A tests** to validate the platform itself. Run a continuous A/A — same model on both arms — and verify your false-positive rate matches your alpha. If A/A shows "significant" wins, your stats engine is broken. Never trust A/B until A/A is clean.

---

## 7.3 The metrics — and the trap of CTR

Hierarchy:

| Tier | Metric | Why |
|------|--------|-----|
| North star | GMB per search session | What the business optimizes |
| Primary | Conversion rate per session, NDCG@10 (online, click-derived) | Faster signal, correlated |
| Secondary | CTR@10, dwell time, queries per session | Behavioral health |
| Guardrails | Latency P95, error rate, seller-exposure Gini, new-listing impression share, complaint rate | Things you must not break |
| Counter | Promoted revenue, return rate, refund rate | Catch gaming |

Common misreading the interviewer will probe:
- **CTR up + GMB flat = bad.** Buyers click more but don't buy more — usually clickbait listings winning.
- **GMB up + return rate up = bad.** Driving purchases of stuff people return — short-term GMB, long-term hit on margin and trust.
- **CTR up in head + CTR down in tail = bad.** You boosted popular listings at the expense of the long tail. Marketplace supply will erode in 3–6 months.

**Always look at metrics segmented**, not just aggregate: per category, per query segment (head/torso/tail), per device, per logged-in/out, per seller cohort.

---

## 7.4 Variance reduction — the staff-level move

Treatment effects are tiny: ranking changes that move GMB 0.5% are big wins. Detecting 0.5% on noisy purchase data needs many millions of sessions. Variance reduction is how you halve the experiment time.

### CUPED (Controlled-experiment Using Pre-Experiment Data)

The gold standard. For each user, you have a pre-period covariate (their GMB in the 28 days before the experiment). Subtract the user's pre-period from their in-experiment value:

```
Y_adjusted = Y - θ · (X_pre - mean(X_pre))
where θ = cov(Y, X_pre) / var(X_pre)
```

Variance of `Y_adjusted` < variance of `Y` by `(1 − ρ²)` where ρ is the correlation between pre and post. For GMB, ρ ≈ 0.6, so variance drops ~64% → required sample drops by the same factor → experiments end ~3× faster.

Mention CUPED unprompted. It's a free win and shows you've operated at scale.

### Stratification

Stratify the assignment hash on (country, device, logged-in, top-category). Ensures both arms have balanced cohorts; reduces variance from cohort imbalance.

### Trigger-based analysis

Most users never see the change you made. If your experiment only affects sessions where the buyer searched in Electronics, **only count those sessions**. Otherwise you're diluting the effect with non-triggered traffic and need 10× the sample to detect anything.

Example: an experiment that changes how auctions are scored — only sessions with at least one auction in the SERP are "triggered." Comment line: *"trigger gate is the highest-leverage variance lever after CUPED."*

---

## 7.5 Interleaving

For pure ranking experiments (which model orders the page), **interleaving** is dramatically more efficient than A/B:

- **Team Draft Interleaving (TDI):** the SERP is built by alternately picking from variant A's ranking and variant B's ranking. Each click attributed to the source variant. Wins go to whichever variant got more attributed clicks.
- **Sample size:** 10–100× smaller than equivalent A/B. Detects ranking quality differences in hours instead of days.

**Use it for:**
- L3 model swaps where the only change is ordering.
- Quick iteration ("does this one feature matter?").
- Pre-A/B gate: if TDI doesn't show A is better than B, don't bother running A/B.

**Don't use it for:**
- UI changes (changes the SERP appearance, not just ordering).
- Multi-objective tradeoffs (interleaving is click-only; can't measure GMB or downstream conversion well).
- Long-term effects (you need real session-level metrics for those).

The right way to phrase it in interview: *"I'd run TDI as a fast offline-online bridge, then A/B the survivors with full session-level metrics for the GMB read."*

---

## 7.6 The marketplace interference problem

This is the trap. MegaMart is not a recommendation feed where each user is independent. Buyers and sellers interact through inventory.

**Concrete failure:**
- Treatment arm boosts seller X's listings.
- Buyers in treatment buy out seller X's stock.
- Control arm now sees seller X out of stock.
- Control gets worse SERP through no fault of the control model.
- Naive A/B reads as "treatment is great." It isn't — it just stole the stock.

This is **interference / SUTVA violation** (Stable Unit Treatment Value Assumption). Standard A/B math assumes one user's treatment doesn't affect another user's outcome. In a marketplace, that's false.

**Mitigations, ordered by maturity:**

1. **Geo-based clustering.** Assign whole geographic regions (e.g., DMA, country) to a variant. Users in DMA-A see treatment; users in DMA-B see control. Inventory contention is mostly intra-DMA. **Costs you statistical power** (clusters are big), but it's the workhorse mitigation. Use cluster-robust standard errors.
2. **Time-based switchback.** Whole site flips between A and B every hour. Compare metrics in A-hours vs B-hours, controlling for time-of-day. Eliminates spatial interference; introduces temporal autocorrelation. Power is OK if you run for weeks.
3. **Seller-side clustering.** Assign sellers to arms — variant A only ranks sellers-in-A. Cleanest for inventory contention but limits buyer experience uniformity.
4. **Holdout group + budget tracking.** Reserve 5% of traffic permanently as a "true control" never exposed to any experiment, to monitor cumulative drift.

The interviewer's litmus test: when they ask "how do you measure if this ranker is better?" do you mention interference *before* they prompt? That's the Staff signal.

---

## 7.7 Sequential testing & early stopping

Naive interpretation: peek at p-value daily, stop when p < 0.05. **Inflates false-positive rate from 5% to 20%+.** A team that does this ships noise.

Two correct approaches:
- **Pre-registered fixed-horizon test.** Decide N upfront, peek nothing until you hit N, then read the p-value. Honest but slow.
- **Sequential test with always-valid p-values.** Use mSPRT (mixture sequential probability ratio test) or group-sequential designs. P-values valid at every peek. Lets you stop early on big wins or big losses.

Always-valid is what scaled platforms use. Mention by name.

---

## 7.8 Long-running effects & holdouts

Some effects only manifest weeks later: search churn, buyer LTV, seller retention. A/B that runs for 7 days and reads "ship it" can hide a 90-day buyer-churn regression.

Solution: **long-term holdout**. After ramping a winning model to 100%, keep a 1–5% holdout that continues to receive the *old* model for 30–90 days. Compare cumulative metrics (LTV, return rate, complaint rate) between holdout and treatment.

Cost: foregone GMB on the holdout group. Negotiate explicitly with finance — typical MegaMart-scale holdout costs ~0.05% of revenue but catches real regressions.

---

## 7.9 Multiple testing

If you run 100 experiments in a quarter at α=0.05, you expect 5 false positives just from chance. Without correction you ship noise.

- **Bonferroni** on guardrail metrics (multiply p-values by number of guardrails). Conservative; fine because guardrails should be the last thing to false-trigger.
- **Benjamini-Hochberg** for primary metrics across many experiments. Controls FDR rather than FWER; less conservative.
- Don't apply corrections post-hoc to a single experiment with one primary metric — that's just being honest about α upfront.

---

## 7.10 The decision

Three outcomes per experiment:

| Outcome | Criteria | Action |
|---------|----------|--------|
| **Ship** | Primary +ve significant, no guardrail regression, segment slices clean | Ramp to 100%, start long-term holdout |
| **Kill** | Primary −ve significant OR guardrail regression beyond budget | Roll back, post-mortem |
| **Iterate** | Flat or noisy | Investigate cause; usually means triggering rate too low or feature broken |

Decisions are reviewed weekly in a launch meeting. Decisions are *recorded* in the experiment registry — including the loser experiments. Loser learnings compound.

---

## 7.11 What an experimentation maturity ladder looks like

If asked "how would you assess where MegaMart is on experimentation maturity":

1. **Level 1 — Anyone can A/B test.** Self-serve assignment; standard reports.
2. **Level 2 — Variance reduction.** CUPED, stratification, triggers default-on.
3. **Level 3 — Interference handling.** Geo/switchback infra; mandatory for marketplace experiments.
4. **Level 4 — Sequential testing + always-valid p-values.** Faster iteration; safer early stops.
5. **Level 5 — Counterfactual offline + long-term holdouts** as standard before any large change.

This is the ladder; gauge current state and propose a 2-quarter plan to climb one rung.

---

## 7.12 What to say to demonstrate Staff-level on experimentation

- "Variance reduction first — CUPED + triggers cut sample size by half before I even talk about effect sizes."
- "Marketplace interference is real on MegaMart; I default to geo-clustered or switchback for any ranking change that can shift inventory exposure."
- "Always-valid p-values; we don't peek without sequential correction."
- "Long-term holdout for any model that affects buyer-seller matching — 30 days minimum, looking at LTV and return rate, not just GMB."
- "Ship/kill decisions go in the registry, including failures. The team's compounding asset is the loss log, not the win log."
