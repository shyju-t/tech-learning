# 00 — Role and Format

Before any prep, you need to know what MegaMart is actually evaluating across these three rounds. The brief is precise — let's decode it.

---

## The role

**Software Engineer, Search Ranking.** The team owns the ranking layer of MegaMart search — the model(s) and pipeline(s) that decide *what order* listings appear in for a given query.

Three things you can assume about the daily work:

1. **Data pipelines feed experiments.** The team builds offline pipelines that produce features, training data, evaluation sets, and experiment metrics. SQL and Spark are daily tools.
2. **ML models are a means, not an end.** The job is to ship rankers that move business metrics. That means feature engineering, evaluation, A/B-testing, and iterating — not novel architectures.
3. **Scale is the constraint.** Billions of listings; tens of millions of queries per day; sub-second latency budgets for online ranking. Every design choice is shaped by scale.

The "Search Ranking" framing puts you at the intersection of:
- **Data engineering** — pipelines, data quality, lineage.
- **ML engineering** — training, serving, monitoring, online vs offline parity.
- **Product/business** — relevance, conversion, revenue, fairness.

The interviews mirror this triangle. Round 1 is data engineering. Round 2 is ML. Round 3 (resume + culture) probes the product/business sense and your fit.

---

## The three rounds — at a glance

| Round | Time | Focus | What's graded |
|-------|------|-------|---------------|
| **Big Data Coding** | 60 min | SQL / Spark / pipeline design | Joins, aggregations, lookup tables, skew, problem decomposition |
| **ML Implementation** | 60 min | ML coding | Practical implementation, efficiency, trade-offs, adaptability |
| **Resume + Culture** | 60 min | Story-telling | Past decisions, learning, fit, ownership |

Total: ~3 hours. The rounds are conceptually distinct — different rubrics, different muscles. Don't confuse them.

---

## Round 1: Big Data Coding (60 min)

> *"In this session, we'll explore how you approach working with data. Hiring team often builds data pipelines to support experiments, so we're interested in your understanding of core data processing concepts like joins, grouping, aggregations, and working with lookup tables. You don't need to worry about perfect syntax; we're more interested in how you think through problems and structure your approach. You might be asked to work through examples such as aggregating data by key, handling joins (including skewed data), or designing simple data pipelines. This could involve pseudocode, SQL, or Spark-style examples."*

### What they're really evaluating

The brief signals it explicitly:

- **"How you approach working with data"** → problem decomposition.
- **"Joins, grouping, aggregations, lookup tables"** → SQL/Spark fundamentals, applied.
- **"Skewed data"** → you know what skew is and how to mitigate.
- **"Designing simple data pipelines"** → you've thought about ingestion, scheduling, idempotency.
- **"Don't need to worry about perfect syntax"** → think out loud; drafts are OK; reasoning matters more than syntax fidelity.

What this is **not**:
- Not a SQL trivia quiz.
- Not a Spark API memorization test.
- Not a leetcode round.

It's an applied data-engineering session.

### Likely question shapes

Based on public MegaMart interview reports + the brief:

1. **Aggregation by key**: "Given a clicks table and an impressions table, compute CTR by query and item, with a minimum-impression threshold."
2. **Skewed join**: "Join clicks (1B rows, with a few hot users) against user_profiles (100M rows). How do you handle skew?"
3. **Lookup table**: "Enrich a click stream with the seller's country from a 100M-row sellers table."
4. **Sessionization**: "Group click events into sessions where consecutive clicks are within 30 minutes."
5. **Top-N per group**: "Find the top 5 listings by click count per query."
6. **Pipeline design**: "Walk me through a daily pipeline that produces ranking-training data from raw click logs and listing snapshots."
7. **Late data / backfill**: "How would you handle a click event that arrives 3 hours late?"
8. **Quality checks**: "How would you detect that a feature pipeline broke yesterday?"

You'll get **2–3** of these in depth, not all 8 superficially.

### How to behave

- **Read the problem twice.** Confirm the schema and the goal.
- **Ask 1–2 clarifying questions.** "Are clicks deduplicated?" "How big is the lookup?" "Are we batch or streaming?"
- **State the grain of the output.** "I'll produce one row per (query, item) per day."
- **Sketch in pseudocode first.** Don't dive into Spark syntax; outline the steps.
- **Discuss trade-offs aloud.** Broadcast vs shuffle join. Salting vs AQE. Streaming vs batch.
- **Validate with a mental test case.** Walk through with 5 sample rows.
- **Don't sweat exact syntax.** They said so explicitly.

For deeper coverage: [`01-big-data-prep.md`](01-big-data-prep.md), [`02-big-data-question-bank.md`](02-big-data-question-bank.md).

---

## Round 2: ML Implementation (60 min)

> ⚠️ **Format clarified by HR after the original brief.** See [`09-ml-implementation-format-update.md`](09-ml-implementation-format-update.md) for the **revised** framework. This round is **discussion + light code review**, NOT a from-scratch coding round. The summary below is preserved as background context; the *behavior* prep should follow file 09.

> *"This interview focuses on how you apply machine learning concepts in practice. You'll be given a hypothetical problem and asked to implement part of an ML solution. We're not expecting deep research knowledge; rather, we're interested in how you approach implementation, your understanding of efficiency, and how you adapt different techniques to solve a problem."*

> **HR clarification (later):** *"You can expect a discussion around common situations engineers face when working with ML systems. For example, how to approach a problem, choose techniques, or reason about implementation decisions. There may also be a small code snippet that you'll review and discuss. You might be asked to write a bit of Python, but this is not a traditional coding interview — it's more about your thought process and how you approach implementation."*

### What they're really evaluating

- **"Apply ML concepts in practice"** → no theory dumps; show you've shipped.
- **"Implement part of an ML solution"** → you'll write actual code (in Python typically).
- **"Not expecting deep research knowledge"** → don't need to derive backprop; need to use models.
- **"Understanding of efficiency"** → vectorize where possible, avoid loops over rows in pandas, batch where possible.
- **"Adapt different techniques"** → if a task says "score these candidates," knowing both XGBoost-style scoring and a neural ranker as alternatives matters.

What this is **not**:
- Not "implement a transformer from scratch."
- Not "derive the gradient of NDCG."
- Not "explain attention mechanisms."

It's an applied ML coding session.

### Likely question shapes

For a Search Ranking team specifically:

1. **Implement a ranking metric**: "Write a function that computes NDCG@10 given predicted scores and ground-truth labels."
2. **Feature engineering**: "Given a clickstream, compute a 'historical CTR' feature for each (query, item) pair."
3. **Online/offline parity**: "Given training data and a serving function, write code to verify they produce the same scores."
4. **Loss function**: "Implement a pairwise hinge loss for learning to rank."
5. **Sampling strategy**: "We have a click log; design negative sampling for ranking training. Implement it."
6. **Calibration / scoring**: "Given a trained classifier's probabilities, calibrate them with isotonic regression."
7. **Ranker scoring**: "Given features per (query, item) and a model, score and rank candidates."
8. **Model selection / evaluation**: "Given a baseline model and a candidate, design and code an offline eval."
9. **Efficient retrieval**: "Pre-compute a lookup table that, given a query embedding, returns top-K candidates by cosine similarity in O(log N)."

You'll get **1 main problem** with possibly 2 extensions, not 5 unrelated ones.

### How to behave

- **Clarify the problem first.** Ranking is full of ambiguity — "rank by what relevance signal? Click? Purchase? Review score?"
- **Voice the trade-offs.** Pointwise vs pairwise vs listwise. Online vs batch.
- **Start simple.** A working v1 with one extension beats a half-built v3.
- **Vectorize.** No `for` loops over rows of a pandas DataFrame if numpy / pandas built-ins exist.
- **Test as you go.** A small example with known answer.
- **Mention efficiency considerations.** "This is O(NK) for N items × K rankings; for billions of items we'd need to..."

For deeper coverage: **start with [`09-ml-implementation-format-update.md`](09-ml-implementation-format-update.md) (revised format)**, then refer to [`03-ml-implementation-prep.md`](03-ml-implementation-prep.md) and [`04-ml-question-bank.md`](04-ml-question-bank.md) for ML content reference.

---

## Round 3: Resume + Culture Fit (60 min)

> *"This is a chance for us to learn more about your experience and for you to share your story. We'll discuss your most recent roles, the projects you've worked on, and the decisions you made along the way. We're particularly interested in how you approached challenges, what you learned, and how you think about solutions. This conversation also helps both sides assess whether the team and environment would be a great match for you."*

### What they're really evaluating

- **"Share your story"** → narrative coherence. Why did you choose what you chose?
- **"Decisions you made along the way"** → ownership; you weren't just executing tickets.
- **"How you approached challenges"** → thoughtful framing of hard situations.
- **"What you learned"** → growth mindset; you reflect on your work.
- **"Match for you"** → bidirectional. They're evaluating fit; you should be too.

What this is **not**:
- Not a resume read-through (they have your resume).
- Not a deep technical dive.
- Not a quiz.

It's a structured conversation about your past work and how you think.

### Likely question shapes

- "Walk me through your most recent role."
- "Tell me about a project you're proud of."
- "Tell me about a time you disagreed with a teammate / manager."
- "Describe a time you had to make a hard trade-off."
- "What's something you got wrong, and what did you learn?"
- "Why MegaMart? Why search ranking?"
- "What's a technical decision you'd make differently in hindsight?"
- "How do you handle ambiguity?"
- "What questions do you have for us?"

### How to behave

- **Use STAR**: Situation → Task → Action → Result. Concise. Measurable result.
- **Have 8–10 stories ready.** They cover common themes: ownership, conflict, trade-offs, failure, learning, leadership.
- **Quantify.** "Improved click-through by 4.2%" beats "made search better."
- **Show reflection.** "What I'd do differently is..." beats "it was perfect."
- **Ask great questions.** This is your assessment of *them*. Show curiosity about the team.

For deeper coverage: [`05-resume-and-culture-prep.md`](05-resume-and-culture-prep.md), [`06-behavioral-question-bank.md`](06-behavioral-question-bank.md).

---

## What MegaMart culturally values

From MegaMart's published material and recurring interview themes:

- **Customer focus.** Every decision should ladder up to "is this better for the buyer / seller?"
- **Data-driven decisions.** "I think this will improve relevance" is weak. "We A/B-tested this and saw a 3% lift in NDCG" is strong.
- **Ownership.** End-to-end responsibility. You ship, you monitor, you fix.
- **Collaboration.** Cross-functional work with PMs, data scientists, ML researchers. Not lone heroes.
- **Innovation pragmatism.** Bold ideas welcome, but they ship measurable improvements.
- **Inclusion.** They explicitly emphasize this; reflect it in how you describe team work.

When a behavioral question gives you a choice of stories, pick the one that hits multiple of these values.

---

## Common patterns in MegaMart interview reports

Aggregating what's been published:

- **The interviews are open and collaborative.** Interviewers help if you're stuck (modestly). It's not adversarial.
- **Communication > correctness.** Multiple reports stress: "the candidate explained their thinking clearly, even when they didn't finish."
- **Practical > theoretical.** They consistently de-emphasize academic/research depth.
- **Trade-offs > one right answer.** Voicing alternatives wins.
- **Silence is the failure mode.** Stuck for 30s without saying anything is worse than thinking aloud and being wrong.

These patterns are consistent across the Big Data and ML rounds. The behavioral round is its own thing but values the same communication clarity.

---

## What to NOT do across all three rounds

- **Don't memorize answers verbatim.** Your delivery becomes robotic and obvious.
- **Don't pretend to know something you don't.** Senior engineers say "I haven't worked with X but here's how I'd think about it" — that's stronger than guessing.
- **Don't rant about previous companies / managers.** Even if true.
- **Don't go over time.** If you sense you're using too much, ask: "Should I keep going or move on?"
- **Don't skip clarifying questions.** Rushing into a solution loses points.
- **Don't be defensive on push-back.** Interviewers will probe; engage with the probe.

---

## Your "elevator pitch" for the role

Write this and recite it before the call:

> "Search ranking sits at the intersection of three things I care about: thoughtful ML applied at massive scale, real customer impact (better search means more buyers find what they want), and tight collaboration between data, ML, and product. I'm interested in MegaMart specifically because the ranking problem is rich — billions of items, billion-dollar consequences, and a long history of iterative improvement. The rounds you described — big data coding, ML implementation, culture fit — fit how I work: pragmatic, practical, conversational. I'd love to see what the team is wrestling with right now."

That gets adapted to whatever opening question they ask. It signals: you know the problem, you know yourself, you know why MegaMart specifically.

---

## The first 60 seconds of each round

Same shape across all three:

1. **Acknowledge the format.** "So we have 60 minutes — sounds like we'll do X. Right?"
2. **Confirm the framing.** Especially for Big Data and ML — "Just to confirm, the goal here is..."
3. **Ask a clarifier or two.** Cheap; signals care.
4. **State your plan.** "I'll start by sketching the data flow, then write pseudocode, then test on an example."
5. **Begin.**

This rhythm is the same as good engineering: clarify, plan, execute, validate. Don't skip the clarify-and-plan steps.

---

## Interview-ready checklist for the meta

- [ ] You can summarize the role in 30 seconds.
- [ ] You know what each round measures (data eng vs ML vs culture).
- [ ] You have stories prepped for 8 common behavioral themes.
- [ ] You know MegaMart's stated values and can match stories to them.
- [ ] You've practiced thinking out loud while coding.
- [ ] You've practiced asking clarifying questions before diving in.

---

**Next up:** [`01-big-data-prep.md`](01-big-data-prep.md) — framework for the Big Data Coding round.
