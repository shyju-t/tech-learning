# 06 — Behavioral Question Bank

30 likely questions with answer scaffolds. For each: what they're really probing, what to highlight, watch-outs.

**How to use:** Pick 8–12 questions; write out full STAR answers using your own stories. Practice aloud. Don't memorize — internalize the *shape*.

---

## Section 1: Background and self-introduction (5 questions)

### Q1. "Tell me about your background and how you got here."

**What they're probing:** Narrative coherence; sense of direction; ability to summarize.

**Scaffold:**
- One sentence on starting point.
- 2–3 transitions.
- Current role and why this role next.
- ~75 seconds.

**Watch-outs:** Don't read your resume. Don't list every job; pick the arc.

### Q2. "Walk me through your most recent role."

**What they're probing:** Ability to articulate technical work clearly; depth of involvement.

**Scaffold:**
- The team's mission.
- Your role / scope.
- 1–2 specific projects with metrics.
- What you learned.

**Watch-outs:** Don't go deep on every project. Pick 1–2 most relevant to ranking.

### Q3. "What's a project you're most proud of?"

**What they're probing:** What you value; ability to explain technical work.

**Scaffold:** Full STAR. Pick something with real outcome.

**Watch-outs:** Pick something you can defend technically. Interviewer may probe.

### Q4. "Why are you looking for a change now?"

**What they're probing:** Honesty; nothing alarming.

**Scaffold:** Forward-looking framing — what you're seeking, not what you're escaping.

**Example:**
> *"I've been at [Company] for 3 years and learned a ton, especially on the data engineering side. The next thing I'm looking for is more depth in ML — particularly ranking and retrieval at scale. My current role's ML work is shallow because we don't have scale. MegaMart's ranking team is one of the best places in the industry to deepen there."*

**Watch-outs:** Don't say "I hate my manager" or "I'm being laid off" (even if true). Frame positively.

### Q5. "Why MegaMart? Why search ranking?"

**What they're probing:** Did you do your homework; specific interest vs generic.

**Scaffold:**
- Specific to ranking as a problem.
- Specific to MegaMart's domain (marketplace, long tail, scale).
- Specific to what you'd contribute.

**Example:**
> *"Search ranking is one of the few applied ML problems that's both deeply researched and still has obvious wins available. The marketplace context at MegaMart makes it harder than retail — every listing is unique, queries are noisy, sellers compete. From the role description, the team values data pipelines for experiments — that matches how I think about ML, instrument first, model second. And I've been building ranking systems at smaller scale for 3 years; I want to operate at MegaMart's scale to see what's different."*

**Watch-outs:** Vague answers ("I love MegaMart's culture") signal you didn't research.

---

## Section 2: Technical decision-making (8 questions)

### Q6. "Tell me about a hard technical trade-off you made."

**What they're probing:** Decision frameworks; alternatives considered; clarity of reasoning.

**Scaffold:**
- The two (or three) options.
- The criteria.
- Your decision and why.
- What happened.
- What you'd watch in retrospect.

**Watch-outs:** A trade-off with one obvious answer isn't a trade-off. Pick something genuinely hard.

### Q7. "Tell me about a time you had to choose between two technologies / approaches."

**What they're probing:** Pragmatism; ability to evaluate.

**Scaffold:**
- What the choice was.
- Your evaluation criteria (often: time, cost, reliability, performance, team familiarity).
- The decision and supporting evidence.
- The outcome.

**Example flavors that work:**
- "Spark MLlib vs custom Horovod for distributed training"
- "XGBoost vs DNN for ranking"
- "Online learning vs nightly retraining"

### Q8. "Describe a system or model you designed end-to-end."

**What they're probing:** Holistic thinking; not just modeling but data, serving, monitoring.

**Scaffold:**
- Inputs / outputs at the system boundary.
- Architecture overview.
- Specific design choices and why.
- How you tested.
- How you monitor in production.

**Watch-outs:** Don't dive into pure modeling. They want the system view.

### Q9. "Walk me through how you'd evaluate whether a new ranker is better than the current one."

**What they're probing:** Evaluation discipline; understands offline / online split.

**Scaffold:**
- Offline metrics first (NDCG@K, MRR, calibration).
- Backtest on historical data.
- Online A/B with primary and guardrail metrics.
- Confidence intervals; stat significance.
- Long-term effects (look beyond first week).

**Example:**
> *"I'd start with offline NDCG@10 on a held-out test set, broken down by query type. If offline is positive, I'd run a 5% A/B test for 3 weeks, primary metric click-through, guardrails on conversion and latency. I'd power for 1% MDE. Beyond the test, I'd watch 30-day cohorts to catch any shift in long-term engagement — sometimes a model wins on click and loses on retention."*

### Q10. "Tell me about a time you found a bug in production."

**What they're probing:** Ownership; debugging skill; calm under pressure.

**Scaffold:** STAR. Bonus: how the bug was prevented going forward (post-mortem, monitoring, tests).

**Watch-outs:** Don't make it sound like you alone saved the day. Acknowledge the team.

### Q11. "Describe a time you had to debug something complex."

**What they're probing:** Debug methodology, not just luck.

**Scaffold:**
- The symptom (concrete).
- Your hypotheses (in order).
- How you eliminated each.
- The fix.
- The post-mortem learning.

**Watch-outs:** Don't tell a debug-by-accident story ("I happened to notice..."). Show systematic thinking.

### Q12. "Tell me about a time you optimized something — performance, cost, or quality."

**What they're probing:** Quantitative thinking; before/after measurement.

**Scaffold:**
- The baseline (with numbers).
- The constraints (why did you need to optimize?).
- Your approach.
- The result (with numbers).
- Trade-offs accepted.

**Example flavors:**
- "Reduced training from 7h to 90min."
- "Cut cluster cost 40% by switching to spot instances."
- "Improved model NDCG by 3.5% via better features."

### Q13. "Have you ever advocated for a technical investment that didn't seem urgent?"

**What they're probing:** Long-term thinking; ability to influence.

**Scaffold:**
- The investment (e.g., "rebuilding the feature pipeline" or "adding online/offline parity tests").
- Why it wasn't urgent on the surface.
- How you made the case.
- What you got buy-in for.
- The outcome.

**Watch-outs:** A weak version is "I told my boss we should do X and they said yes." A strong one shows the friction and how you navigated it.

---

## Section 3: Collaboration and conflict (6 questions)

### Q14. "Tell me about a time you disagreed with a teammate."

**What they're probing:** How you engage with disagreement; ability to be wrong.

**Scaffold:**
- The disagreement (concrete, specific).
- Your initial position.
- How you engaged — listened first, then articulated.
- How it resolved (often: through data or shared framing).
- What you learned.

**Watch-outs:** Don't bash the colleague. Don't pretend it was easy.

### Q15. "Tell me about a time you disagreed with your manager."

**What they're probing:** Same as Q14, but with hierarchy. They want to see you push back respectfully.

**Scaffold:** STAR. Show that you advocate but ultimately commit (the "disagree and commit" pattern).

**Example:**
> *"My manager wanted to ship a model that I felt wasn't ready — we hadn't done the offline parity tests. I voiced this in our 1:1, gave specific risks. They felt the velocity pressure was higher than the risk. We compromised: ship it, but with extra production monitoring and a quick rollback plan. The model launched fine, but we caught a feature mismatch in week 2 — caught early because of the monitoring. In hindsight, my concern was right, but the launch wasn't as risky as I'd estimated."*

**Watch-outs:** Don't end with "and I was right." End with what you learned.

### Q16. "Describe a time you had to influence without authority."

**What they're probing:** Influence skills; how you work with peer engineers and other teams.

**Scaffold:**
- The change you wanted.
- Why you couldn't just mandate it.
- Your approach (data, prototype, conversations).
- Outcome.

### Q17. "Tell me about a time you worked with a difficult team member."

**What they're probing:** Maturity; perspective-taking.

**Scaffold:**
- The dynamic (without character assassination).
- What you tried.
- Outcome.
- What you learned about yourself or working with others.

**Watch-outs:** Don't blame. Show that you tried to understand the other person's perspective.

### Q18. "Describe a time you collaborated with a PM or designer."

**What they're probing:** Cross-functional fluency; ability to translate between technical and product.

**Scaffold:**
- The project.
- Where you and the PM/designer aligned and where you didn't.
- How you worked through it.
- The outcome.

**Search-ranking specific example:** PM wants to optimize for "buyer satisfaction" — vague. You translate to specific ML metrics (NDCG, conversion). You discuss trade-offs together.

### Q19. "Have you ever mentored someone or led a project?"

**What they're probing:** Leadership signals (even informal).

**Scaffold:**
- Who and what you helped with.
- Your approach (what you did vs let them do).
- Outcome — both for them and for the project.

**Watch-outs:** "Mentoring" doesn't require being a manager. Helping a junior teammate ramp up counts.

---

## Section 4: Failure and learning (5 questions)

### Q20. "Tell me about a failure."

**What they're probing:** Self-awareness; ability to learn.

**Scaffold:**
- What failed (real, with stakes).
- Your role / responsibility.
- What you did when you realized.
- Outcome.
- What you changed afterward.

**Watch-outs:** Don't pick a "humble brag" failure. Real failures have real consequences.

### Q21. "Tell me about a project that didn't go as planned."

**What they're probing:** Same as Q20 but framed to allow positive endings.

**Scaffold:** STAR. May not be a failure overall, but had setbacks.

### Q22. "What's something you got wrong technically?"

**What they're probing:** Technical humility.

**Scaffold:**
- The decision you made.
- Why you thought it was right.
- What turned out to be wrong.
- How you noticed.
- What you'd do differently.

**Example:**
> *"I picked an LSTM-based model for sequence ranking when the dataset was small. It overfit; XGBoost on engineered features ended up better. Lesson: match model complexity to data size; don't reach for sequence models out of taste."*

### Q23. "What's an area you've grown in over the past year?"

**What they're probing:** Self-aware learner; growth mindset.

**Scaffold:**
- Something specific (not vague like "communication").
- Concrete steps you took.
- How you can tell you've grown.

**Examples:**
- "Online experimentation discipline — I used to ship and watch metrics; now I design tests with explicit hypotheses, MDE, and guardrails."
- "Cross-functional communication with PMs — I learned to frame ML in business terms."

### Q24. "What's a piece of feedback you received that changed how you work?"

**What they're probing:** Ability to receive feedback; willingness to change.

**Scaffold:**
- The feedback (concrete).
- Initial reaction (honest if it stung).
- What you did with it.
- How you've changed.

**Watch-outs:** Trivial feedback ("write better commit messages") doesn't show much growth. Pick something deeper.

---

## Section 5: Ambiguity and decision-making (4 questions)

### Q25. "Tell me about a time you had to make a decision with incomplete information."

**What they're probing:** Comfort with ambiguity; how you handle uncertainty.

**Scaffold:**
- The decision context.
- What you didn't know.
- What you did to reduce uncertainty.
- The decision and rationale.
- Outcome and learning.

**Common ML scenarios:** Choosing between models without long-term outcome data; deciding to ship before the A/B test is fully powered; picking between alternative architectures with no benchmark.

### Q26. "Describe a time you had to scope an underdefined problem."

**What they're probing:** Problem framing; ability to break down ambiguity.

**Scaffold:**
- How the problem came to you (vague).
- How you sharpened it (questions, conversations, prototypes).
- The scope you settled on.
- Outcome.

**Example:**
> *"PM said 'make search better.' I asked: better for whom? Sellers or buyers? On what metric? Globally or for a specific query type? After 2 weeks of conversations and looking at the data, I scoped it to: buyers searching for collectibles, NDCG@10, focus on 'uncommon-rare' inventory because we had higher abandonment there. That became a 3-month project with a clear bar."*

### Q27. "How do you decide when to stop investigating and ship?"

**What they're probing:** Pragmatism; risk-tolerance.

**Scaffold:**
- Your framework: when does the marginal info gain > marginal time cost?
- How you de-risk shipping (gradual rollout, monitoring, rollback).
- An example where you applied this.

### Q28. "Tell me about a time you had to make a hard prioritization call."

**What they're probing:** Ability to say "no"; resource trade-offs.

**Scaffold:**
- Multiple competing priorities.
- The criteria you used.
- The choice.
- What you communicated and to whom.
- Outcome.

---

## Section 6: Customer focus and impact (3 questions)

### Q29. "Tell me about a time you advocated for the user."

**What they're probing:** Customer-first instinct; willingness to push back on internal pressure.

**Scaffold:**
- The proposed change that wasn't user-friendly.
- How you articulated the user impact.
- Outcome.

**Search-ranking flavor:** "PM wanted to demote certain query types because they had low revenue. I pushed back — these queries had high engagement (long dwell time, returning visitors). We compromised: keep the rankings, but add a separate revenue-aware ranker for shopping queries. Best of both."

### Q30. "Describe a time your work had a measurable user impact."

**What they're probing:** Connecting technical work to outcomes.

**Scaffold:** STAR with strong outcome metrics. Multiple metrics if possible (technical, business, user-facing).

---

## Drilling these questions

For each question you'd plausibly get:

1. **Pick a story** from your bank.
2. **Write the STAR** in 4 lines.
3. **Practice aloud** — record yourself or use a friend.
4. **Time it** — aim for 90 seconds.
5. **Note the gap** — was it too long, too vague, missing the reflection?

If you do this for ~10 questions, you'll have stories for many more. Most behavioral questions are variants of others.

---

## What "good" sounds like in this round

By the end of 60 minutes, the interviewer should think:
- ✓ "I understand who they are and what they've done."
- ✓ "They make thoughtful technical decisions."
- ✓ "They communicate clearly, even when admitting failures."
- ✓ "They're someone I'd want on my team."
- ✓ "They asked good questions about us."

What "great" sounds like:
- ✓ All the above, plus
- ✓ "Their stories had specific numbers and concrete actions."
- ✓ "They showed genuine reflection — they've thought about their work."
- ✓ "They've clearly researched MegaMart specifically — not just any company."

---

## Things to internalize about delivery

- **Slow down.** Nervous candidates speed up. Take breaths.
- **Pause before answering.** 2 seconds is fine; rushing isn't.
- **Use silence.** "Let me think for a moment" is *strong*, not weak.
- **Quantify.** Numbers > vague descriptors.
- **Use "I" for individual actions, "we" for joint ones.**
- **Reflect.** "What I'd do differently" lands well.
- **Engage with probes.** When they push back, don't get defensive.
- **End on an upswing.** Outcome → learning → relevance to this role.

---

## Interview-ready checklist

- [ ] You've written out STAR for at least 10 of these questions.
- [ ] Each story has specific numbers.
- [ ] Each story includes a reflection ("what I'd do differently").
- [ ] You can deliver any in ~90 seconds.
- [ ] You have 4–5 questions prepared to ask back.
- [ ] You've practiced aloud.
- [ ] You've connected your background to MegaMart's specific values.

---

**Next up:** [`07-mock-interview-walkthroughs.md`](07-mock-interview-walkthroughs.md) — three full mocks, one per round.
