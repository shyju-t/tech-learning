# 07 — Experimentation Deltas from MegaMart Search

Read `../ecommerce-search-ranking/07-experimentation.md` first. This file covers what's **different** for recs.

---

## 7.1 What stays the same

- Hash-based assignment with layered experiments.
- CUPED, stratification, trigger gating.
- Interleaving for pure ranking changes (within-shelf reordering).
- Sequential testing with always-valid p-values.
- Ship/kill decisions in registry.

---

## 7.2 Key difference: time horizon

MegaMart A/B tests converge in days because GMB signals land within the session. Recs experiments need **weeks or months** because retention is the north star.

- **Short-horizon A/B (7–14 days):** catches watch-hours changes, session-length changes, takes/plays.
- **Long-horizon A/B (30–60 days):** catches retention changes, churn, LTV.

Shipping based on short-horizon only is how you binge-induce and then bleed users at day 28.

### Long-horizon holdout design

- 1–5% long-term holdout group receives the **baseline** ranker for the full horizon (30–90 days).
- After ramp to 100%, holdout continues → compares cumulative retention.
- Cost: foregone engagement on holdout.
- Worth it: any major model or composer change goes through a 30-day holdout post-ramp.

The *experiment doesn't end* when you ramp to 100%. Long-horizon holdout is the actual read.

---

## 7.3 Novelty & primacy effects

First-time exposure to a new UX / new ranker generates short-term engagement lift regardless of quality. "Ooh, something new." Then it decays.

- A/B reading week 1 may be +3% play rate; week 4 it's +0.5%.
- Ship decisions based on week-1 numbers over-ship.
- Mitigate: never ship on the first week's metrics alone; require at least 2 weeks post-stabilization.
- Staff move: plot the treatment-effect-over-time chart. If the line is monotone decay, flag it.

---

## 7.4 Creator-side measurement

Unique to recs: the items you recommend have owners — shows have studios, videos have channels, tracks have labels. A ranker change redistributes attention across creators, which has business and legal implications.

- **Creator exposure distribution Gini** — inequality in impressions across creators. Changes in this over A/B must be monitored.
- **Specific-creator impact.** If ranker reduces exposure to a large licensor's content by 30%, that licensor notices and renegotiates terms.
- **Supply-side churn.** If new creators (new channels / new artists) get less exposure, they stop uploading. Real for YouTube, Spotify, less for Netflix.

Add these to the guardrail dashboard. Block experiments that move creator exposure Gini by > 5%, absent a narrative.

---

## 7.5 Marketplace interference — recs version

Less acute than MegaMart (items don't run out of stock) but still present:
- **Exposure interference.** Treatment boosts item X; item X's popularity signal rises for downstream models → control learns from polluted data if model retrains during experiment.
- **Creator behavior interference.** Creators change upload strategy in response to exposure changes observed in one arm.
- **Content substitution.** User satisfies taste in treatment → doesn't need to re-check in control when test ends.

Mitigations:
- **Freeze training during experiment.** Models under experiment don't absorb A/B data until experiment ends. Complexity: requires parallel training pipelines.
- **Geo-clustered experiments** for composer changes that broadly affect exposure. Country-level cohorts.
- **Creator-level holdouts** when changes directly affect creator experience.

---

## 7.6 Interleaving — use and limits here

Interleaving works for **within-shelf reordering** (same items, different order): fast signal, good power.

Interleaving **doesn't work** for:
- CG changes (different candidate sets).
- Composer changes (different shelves).
- Slate-level changes.

For these, full A/B is required. Know which class your change is.

---

## 7.7 Metrics catalog specific to recs

Primary:
- Weekly unique plays / profile.
- Weekly watch-hours / profile.
- 30-day retention (north star, lagged).

Secondary:
- Take rate (impressions → plays).
- Play-through rate.
- Session length.
- Time-to-first-play.

Guardrails:
- Thumbs-down rate.
- Effective Catalog Size.
- New-title exposure share.
- Creator exposure Gini.
- Short/long session ratio (sign of binge-then-churn).

Counter:
- Post-play regret signal (pause/exit within first 5 min of a 90 min movie).
- Support ticket "nothing to watch" rate.

---

## 7.8 Variance reduction

Same techniques as search (CUPED, stratification, triggers). Nuances:
- **CUPED covariate choice:** pre-period watch-hours works. Pre-period retention probability (modeled) works better but harder to explain.
- **Trigger definition:** a session must have included at least one impression from the changed CG source to be "triggered." Dilution is a serious power loss if not gated.
- **Stratify** by (country, device, profile age in days, historical watch-hours bucket). Many dimensions — use hash-based stratification, not full factorial.

---

## 7.9 Multiple testing

Same Bonferroni / Benjamini-Hochberg as search. Plus:
- Composer changes usually have 10+ secondary metrics moving in both directions; formal FDR control or you ship narrative noise.

---

## 7.10 Specific pitfalls

- **Shipping based on "most-popular" A/B metric.** Take rate goes up but retention doesn't move. Don't ship yet — wait for retention read.
- **Interacting experiments.** Two ranker experiments running simultaneously in overlapping user cohorts, not orthogonal. Layer them properly.
- **Weekend effects.** Watch-hours spike on weekends, collapse Monday. An experiment launched Monday with a Thursday read has 3× the weekend contribution from days 5–6 of the test. Always 14+ day experiments for metric stability.
- **Holiday effects.** Thanksgiving week is not a normal week. Don't ship during holiday. (Formal: exclude known-anomaly days from metrics.)

---

## 7.11 What to say to demonstrate Staff-level on experimentation deltas

- "Long-horizon holdouts for any major change. 30-day retention is the real read; shipping on 7-day watch-hours is how you binge-induce."
- "Novelty decay is measured, not assumed. Plot treatment effect over time; if it's decaying, re-evaluate."
- "Creator-side guardrails are in the dashboard. Gini changes are blocking."
- "Interleaving is a tool for shelf-reorder experiments, not composer experiments. I use both."
- "14-day minimum for weekly-stability. Holiday weeks are excluded or flagged."
