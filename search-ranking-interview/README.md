# MegaMart — Software Engineer, Search Ranking — Interview Prep

Prep folder for the **MegaMart Software Engineer, Search Ranking** position. The on-site has three confirmed 60-min interviews:

1. **Big Data Coding** — SQL + Spark + pipeline design. They build data pipelines to support experiments; they're testing how you think about joins, grouping, aggregations, lookup tables.
2. **ML Implementation** — A hypothetical ML problem; you implement part of a solution. Practical efficiency and adaptation matter more than research depth.
3. **Resume + Culture Fit** — Story-telling, decision-making, learning from challenges, fit with MegaMart culture.

This folder is the prep material. Modern (2026) patterns throughout, anchored to what's documented from public MegaMart interview reports plus the team's own brief.

---

## Why this folder exists

The brief from MegaMart is unusually clear about the format. That makes prep precise. This folder converts the brief into:

- **A framework** for each round (what's being graded, how to behave).
- **A question bank** with worked solutions you can drill against.
- **Behavioral answers** scaffolded against MegaMart's stated values.
- **Mock walkthroughs** — full simulated sessions for each interview.
- **A morning-of checklist** so you walk in with the right mental model.

Building on what already exists:
- [`../system-design/ecommerce-search-ranking/`](../system-design/ecommerce-search-ranking/) — staff-level system-design depth on the search ranking system (13 files). **Heavily referenced** for the ML interview's domain context.
- [`../python/sqlalchemy-deep-dive/`](../python/sqlalchemy-deep-dive/), [`../python/python-type-system-deep-dive/`](../python/python-type-system-deep-dive/) — language and DB depth (mentioned in passing).

---

## Anchors and assumptions

- **Date of prep**: May 2026.
- **Interviews**: 3 × 60 min as described in the brief.
- **The role**: Search Ranking team — works on the ML models and data pipelines that power MegaMart search ranking. Massive scale: billions of items, millions of queries/day, A/B-tested rigorously.
- **The tech context** (inferred): Spark / Hadoop for big data, Python (with PyTorch / sklearn / XGBoost) for ML, A/B testing infrastructure, SQL on Hive / Trino / Snowflake.

---

## Contents

| # | File | What it covers |
|---|------|----------------|
| — | [`README.md`](README.md) | This file |
| 00 | [`00-role-and-format.md`](00-role-and-format.md) | The role decoded, the 3-interview format, what each round measures |
| 01 | [`01-big-data-prep.md`](01-big-data-prep.md) | Big Data Coding round — framework, SQL idioms, Spark patterns, skew handling |
| 02 | [`02-big-data-question-bank.md`](02-big-data-question-bank.md) | 15 worked Big Data problems with full SQL/Spark solutions |
| 03 | [`03-ml-implementation-prep.md`](03-ml-implementation-prep.md) | ML content reference — ranking patterns, NDCG/MRR, feature engineering (background; see also 09) |
| 04 | [`04-ml-question-bank.md`](04-ml-question-bank.md) | 10 worked ML problems with code (background reference; see 09 for revised format) |
| 05 | [`05-resume-and-culture-prep.md`](05-resume-and-culture-prep.md) | Story-telling framework, STAR, MegaMart values, what to highlight |
| 06 | [`06-behavioral-question-bank.md`](06-behavioral-question-bank.md) | ~30 likely behavioral questions with answer scaffolds |
| 07 | [`07-mock-interview-walkthroughs.md`](07-mock-interview-walkthroughs.md) | Three full mocks — one per round (Note: ML mock is too coding-heavy; see 09) |
| 08 | [`08-pre-interview-checklist.md`](08-pre-interview-checklist.md) | Day-of checklist, mindset, opening lines |
| 09 | [`09-ml-implementation-format-update.md`](09-ml-implementation-format-update.md) | ⚠️ **REVISED FORMAT for ML round** per HR clarification — discussion + code review, not coding from scratch |
| 10 | [`10-ml-models-for-ranking.md`](10-ml-models-for-ranking.md) | The model landscape — XGBoost / LightGBM / LambdaMART / DCN / Two-tower / BERT-style — what to use when, with interview-ready signals |
| — | [`models/`](models/) | **12 per-model deep dives** (~6300 lines): decision trees → cross-encoders. Each: mental picture, math, numpy from-scratch, production library, feature engineering, interview probes with detailed answers |

---

## Suggested 1-2 week prep schedule

**Week 1 — Foundations**
| Day | Focus | Output |
|-----|-------|--------|
| Mon | `00`, `01` | Read; map your existing skills against the rubric |
| Tue | `02` problems 1–5 | Solve cold; compare to solutions; note gaps |
| Wed | `02` problems 6–10 | Same; pace yourself ~30 min each |
| Thu | **`09` (revised format)** + `03` | Internalize discussion patterns; skim `03` as content reference |
| Fri | `04` problems 1–3 (skim, treat as discussion topics) | For each: outline a 60-sec verbal answer, don't fully implement |
| Sat | `02` problems 11–15 (drill these) + practice ML code-critique on a flawed snippet | Drill the harder Big Data ones; ML side = critique practice |

**Week 2 — Polishing**
| Day | Focus | Output |
|-----|-------|--------|
| Mon | `05` | Build your story bank — 8–10 stories you can adapt to many questions |
| Tue | `06` | Write out 5–10 detailed STAR answers; recite aloud |
| Wed | `07` Big Data mock | Run with timer; record yourself |
| Thu | Practice ML round verbally — pick 5 scenarios from `09`, do them aloud | Don't run the `07` ML mock as-is; too coding-heavy. Use `09` patterns instead. |
| Fri | `07` Behavioral mock | Same |
| Sat | Re-run weakest mock; review notes | — |
| Sun | `08` checklist; light review only — sleep > grind | — |

If you have less than a week: prioritize `00` → `09` (revised ML format) → `01` → `02` problems 1–5 → `05` → `08`. That's the minimum viable prep.

---

## What this folder rewards

- **Showing up with a framework** for each round — not winging it.
- **Talking out loud** while coding (a recurring MegaMart rejection reason: silent debugging).
- **Voicing trade-offs** — accuracy vs. latency, batch vs. stream, offline vs. online metrics.
- **Quantifying** — your past projects, your assumptions, your impact.
- **Knowing MegaMart-specific scale** — billions of listings, sub-200ms ranking budgets, hundreds of features.
- **Distinguishing the "data engineer" round from the "ML engineer" round** — they value different things.

What it does *not* reward: leetcode grinding, memorized algorithms, generic interview content. MegaMart's three rounds are specific; your prep should match.

---

## A note on overlap with the existing system-design folder

The `system-design/ecommerce-search-ranking/` folder is a staff-level deep dive on the *technical system itself* — query understanding, candidate generation, ranking model architecture, A/B testing infra, etc. That folder is your **reference for the ML round's domain context**. This folder is the **interview prep**: how to answer their specific question types, behavioral framing, mock interviews.

When the ML round asks "design a ranker for MegaMart search," your answer comes from the system-design folder. When you need to know *how to behave* in that conversation — what to ask, how to scope, when to cut depth — that's this folder.

Read the system-design folder once before this prep starts; refer back when specific topics come up.

---

**Start here:** [`00-role-and-format.md`](00-role-and-format.md).
