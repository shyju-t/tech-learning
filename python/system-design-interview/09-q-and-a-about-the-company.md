# 09 — Q&A About MediBook

The final block: **≥10 minutes for you to ask questions about MediBook, the team, the role**. This block is graded as well — thoughtful questions show you've researched and are evaluating them as much as they are evaluating you.

Bring **5-7 prepared questions**. Use 4-5 in the actual interview, depending on time and how their answers branch.

---

## Question categories

Mix from at least 3 of these to show breadth:

1. **The team and the role** — daily work, growth, expectations.
2. **The product and AI** — what's challenging, what's surprising.
3. **Technical infrastructure** — stack, scale, decisions made.
4. **Process and collaboration** — clinicians, PMs, deploys, on-call.
5. **Culture and values** — how decisions get made; what's celebrated.

---

## Strong questions, by category

### Category 1: Team and role

**Q1.1.** *"What does a typical week look like for an engineer on the Phone Assistant team? How much time goes to feature work vs improving the existing system vs incidents?"*

What it reveals: the team's maturity stage. New team = more building; mature = more iterating. Either is fine; you want to know.

**Q1.2.** *"What's the on-call story? Is the team on-call for the AI system itself, or is there a tier-1 ops team that filters?"*

What it reveals: operational maturity. Senior engineers care about on-call burden.

**Q1.3.** *"Where do you see this role having the biggest impact in the first 6 months?"*

What it reveals: the team's priorities; what success looks like; whether they have a clear answer.

**Q1.4.** *"What's the team composition? AI engineers, ML researchers, platform engineers, clinicians, PMs?"*

What it reveals: how the team is structured; who you'd work with daily.

### Category 2: Product and AI

**Q2.1.** *"What's the most interesting unsolved problem the team is wrestling with right now? Not a planned roadmap item — a genuinely open challenge."*

What it reveals: candor about hard problems. Strong teams have genuine puzzles; weak teams default to "we're shipping features."

**Q2.2.** *"What's been the most surprising thing about shipping AI in healthcare? Either technically or in user behavior."*

What it reveals: real lessons learned. Stories beat platitudes. Also great signal for whether the team reflects.

**Q2.3.** *"How does the team approach the line between AI helpfulness and doctor handoff? What's been pushed back on by the clinical team?"*

What it reveals: how the clinical/engineering interface works. MediBook has clinicians involved; this question probes how meaningful that involvement is.

**Q2.4.** *"How do you measure success for the Phone Assistant? Is it call resolution rate, doctor time saved, patient NPS, something else?"*

What it reveals: how the team thinks about value. AI metrics that map to real outcomes are senior-team signals.

### Category 3: Technical

**Q3.1.** *"What's the current LLM provider strategy? Multi-provider, self-hosted, hybrid?"*

What it reveals: practical infrastructure. Useful for you to know.

**Q3.2.** *"What's the eval pipeline look like in practice today? How do you decide a prompt change is safe to ship?"*

What it reveals: rigor. Eval-driven teams are strong; "we test in prod" is a flag.

**Q3.3.** *"Are there parts of the stack you'd want to rebuild if you had unlimited time? What's the tech-debt picture?"*

What it reveals: candor + maturity. Every team has debt; how they talk about it matters.

**Q3.4.** *"How do you handle multi-language quality? French, German, Italian — same prompts adapted, or separately developed?"*

What it reveals: how serious the multilingual investment is.

### Category 4: Process and collaboration

**Q4.1.** *"How does a new feature go from idea to live? Walk me through a recent example."*

What it reveals: process maturity, speed, who's involved.

**Q4.2.** *"What's the clinical review process for AI changes? Is it a sign-off step, an embedded clinician, an async review queue?"*

What it reveals: how meaningfully clinicians shape the AI; how much friction this adds.

**Q4.3.** *"How are you organized across the EU? Is the team in one city, multi-site, remote?"*

What it reveals: working norms; whether you'll be working remote or in-office.

### Category 5: Culture and values

**Q5.1.** *"What's something you've changed your mind about in the last year, working on this team?"*

What it reveals: intellectual honesty. The best interviewers have a story; weak ones don't.

**Q5.2.** *"How does the team handle disagreement on technical direction? Who decides; how does it stay healthy?"*

What it reveals: conflict patterns. Healthy teams have a clear answer.

**Q5.3.** *"What's celebrated at MediBook? What kinds of work get visibility?"*

What it reveals: incentive structure. Avoid teams where only flashy work is rewarded.

---

## My recommended 5-question set

These cover breadth and land well:

1. **Q1.1** — daily work breakdown.
2. **Q2.1** — interesting unsolved problem.
3. **Q3.2** — eval pipeline / prompt change safety.
4. **Q4.2** — clinical review process.
5. **Q5.1** — something changed your mind about.

Total time: ~10-12 min if they give substantive answers.

If they go deep on one, drop a later question. Don't rush through the list mechanically.

---

## Questions to NOT ask

### "What's the work-life balance like?"

Too generic; signals you're already thinking about exit. Better phrasing: *"How does the team handle on-call burden?"* — focused on a specific dimension.

### "What's the salary range?"

Save for the recruiter or offer stage. Not for the system design interview.

### "Do you offer remote work?"

Recruiter question; not for technical interview.

### "What technologies do you use?"

Generic. You can find this on their engineering blog. Better: *"I noticed your engineering blog mentioned Ruby on Rails for the core platform — how does the AI stack integrate with the monolith?"*

### "How big is the company?"

Public info. Don't waste the question slot.

### Anything you could Google in 10 seconds

Wastes a high-leverage slot. Ask things only the people in the room can answer.

---

## How to ask well

### Phrasing tips

**Open-ended over yes/no.**
- Bad: *"Do you have a code review process?"* (yes, obviously)
- Good: *"How does code review work for AI prompt changes specifically? Is it the same as code, or does it have a different track?"*

**Anchored to specifics.**
- Bad: *"What's the team like?"*
- Good: *"What's a recent thing the team got wrong, and how did you adjust?"*

**Show research without showing off.**
- Bad: *"I read your CTO's blog post about distributed systems, do you still use Kafka?"*
- Good: *"I saw the engineering blog mention you've been investing in observability — what's been the focus there?"*

### Active listening

When they answer:
- Take notes (visibly is fine — it signals interest).
- Ask one *follow-up* per question, not three. Going too deep on one question means fewer total questions.
- Sometimes their answer prompts a different next question. Adapt; don't rigidly follow your list.

### Don't push back

If they give an answer you find disappointing (*"we don't have an eval pipeline yet"*), don't argue. Note it; ask what's coming; move on.

You're gathering info, not negotiating.

### Wrap with warmth

At end: *"Thanks for spending the time today — I really enjoyed working through this with you."*

It's good manners. Costs nothing. Lands well.

---

## What their answers signal

A useful filter as you listen:

### Strong-team signals
- Specific examples ("Last quarter we shipped X; we learned Y").
- Candor about gaps ("Our eval pipeline is still maturing — we know it's a priority").
- Clear opinions ("I'd argue for managed providers because...").
- Energy when discussing the work.

### Weak-team signals
- Generic answers ("We have a great culture").
- Defensive responses to gentle questions.
- No specific stories.
- Vague metrics ("Lots of users").
- Buzzword-heavy without depth.

You're evaluating them. Note what comes back.

---

## A few specific lines that land well

To close: *"This has been really helpful — I'm even more excited about the team after this conversation."* (only if true).

If something resonates: *"That's the kind of problem I'd love to be working on."*

If you want to leave a mark: *"One thing I appreciated about your description — the way you frame [X] feels like it comes from actual experience, not just slide decks."*

These work because they're specific and sincere. They don't sound like polished interview answers.

---

## Interview-ready checklist

- [ ] You have 5-7 questions prepared, mixed across categories.
- [ ] You've avoided generic / Google-able questions.
- [ ] You can adapt the order based on their answers.
- [ ] You'll take notes visibly during their answers.
- [ ] You have a graceful wrap line ready.
- [ ] You're prepared to ask a follow-up to at least 2 of your questions.

---

**Next up:** [`10-pre-interview-checklist.md`](10-pre-interview-checklist.md) — day-of.
