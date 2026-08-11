# 07 — Pre-Interview Checklist

The morning of and 30 minutes before. Don't try to learn anything new — refresh the things you already know, set up your environment, and get into the right headspace.

---

## The night before

### Sleep

Sleep matters more than one extra study hour. Stop studying by 9 PM. Tea. No screens for 30 min before bed. The cognitive cost of being tired is enormous in a 75-min talking-while-coding session.

### Tomorrow's schedule

- Light review only (no deep dives).
- Eat normally; don't skip breakfast.
- Be ready 30 minutes before the call. No last-minute scramble.

---

## 30 minutes before — the warm-up

A focused warm-up beats a long study session. Hit these:

### 1. Refresh the format (3 min)

Re-read [`00-format-and-rules.md`](00-format-and-rules.md), specifically the table at the top:

- **Phase 1** (~25 min): Code critique. **AI off.**
- **Phase 2** (~40 min): Feature building. **AI on.**
- **Phase 3** (~10 min): Your questions.

Internalize: AI off → AI on is a *visible signal*. Closing/opening the assistant pane is the action that proves you understood.

### 2. Refresh the critique pattern (3 min)

For every issue you raise: **where → what → why → fix → risk.**

Skim [`01-code-critique-toolkit.md`](01-code-critique-toolkit.md)'s smell checklist headers (1–20). Don't re-read the bodies. Just remind yourself the categories exist:
1. Function does too much
2. Primitive obsession
3. Mutable default args
4. Catching too broadly
5. Tight coupling to deps
6. No input validation
7. Prompt injection
8. PII in logs/responses
9. Sync I/O in async
10. No timeouts
11. Magic constants
12. Missing tests
13. Poor naming
14. Unclosed resources
15. Module-level mutable state
16. If-elif chains over registries
17. Comments instead of better code
18. Untyped public API
19. Inconsistent return shapes
20. Heavy `__init__`

These are the categories your eye should scan for in the first 3 minutes of reading the starter code.

### 3. Refresh the AI rhythm (2 min)

**Prompt → review → run → confirm → move on.**

What good prompts look like:
- *"Sketch a Pydantic model for X with these fields and constraints."*
- *"Help me write the test for the Y edge case."*
- *"What's the asyncio pattern for Z?"*

What bad prompts look like:
- *"Solve this problem"*
- *"Make this better"*
- *"Add error handling"*

### 4. Re-read the mock transcript (5 min)

Skim [`06-mock-interview-walkthrough-v2.md`](06-mock-interview-walkthrough-v2.md). Don't read every word — re-read the timestamps and the rhythm. Internalize the pacing: ~12 min critique, ~40 min build (with AI), ~5 min wrap.

### 5. Mental rehearsal (3 min)

Close your eyes. Walk through the first 60 seconds:

> *Hi, thanks for joining. So just to confirm the format — first I'll review the code with AI off, then build features with AI on, then we have time at the end for my questions. Right? … Great. For the critique, I'll read through it once before commenting.*

Run through that script once, out loud if possible. The first 60 seconds is the highest-leverage moment to set tone.

### 6. Set up your environment (5 min)

- Close everything except the browser tab where you'll join the call and CoderPad.
- Test microphone and camera.
- Have water nearby. Have a notepad and pen for jotting (helps with critique listing).
- If you take notes during, type in CoderPad (visible) or in your notepad (not visible). Don't open separate tabs — they look like you're searching.
- Mute notifications: Slack, mail, calendar pop-ups.
- Bathroom break before. 75 minutes is long.

### 7. Mindset (last 5 min)

The brief explicitly said *"Completion isn't expected"* and *"thoughtful, incremental approach over speed alone."* Internalize:

- You don't have to finish everything. You have to *think well in front of someone*.
- Being wrong about a detail is fine. Being silent for a minute is not.
- Disagreeing politely is rewarded. Caving on every pushback is not.
- A working v1 with one test beats a half-built v3.

Don't read more material in the last 5 minutes. Drink water. Stretch. Get into the call window 5 minutes early.

---

## During the call — the running checklist

A short list to glance at mentally throughout. Don't memorize; just have the *categories* in mind.

### First 60 seconds
- [ ] Repeat the problem back in your words.
- [ ] Confirm the AI on/off rule for each phase.
- [ ] Get a "yes."
- [ ] Then start.

### Code critique (Phase 1, ~25 min)
- [ ] AI assistant CLOSED. Visible signal.
- [ ] Read the whole snippet first. Don't comment in real-time during read.
- [ ] Group your issues into priority buckets before talking.
- [ ] Lead with critical/high. Don't frontload micro-style nits.
- [ ] For each: where, what, why, fix, risk.
- [ ] Defend politely when pushed back; concede when wrong.
- [ ] Time-check at minute 18: *"How are we for time on this?"*

### Feature building (Phase 2, ~40 min)
- [ ] AI assistant OPEN. Visible signal.
- [ ] Plan out loud. Confirm scope with interviewer.
- [ ] Smallest end-to-end version first.
- [ ] AI for boilerplate, you for design.
- [ ] Read every line AI generates, out loud.
- [ ] Run code after every chunk.
- [ ] Write at least one test per feature.
- [ ] Time-check at minute 25 of this phase: *"How are we for time?"*
- [ ] At minute 35 of this phase: stop coding, start wrapping.

### Wrap (last 5 min of Phase 2)
- [ ] Run everything one more time.
- [ ] Walk through what's done.
- [ ] Walk through what you'd do next, in priority order.
- [ ] Mention 1–2 things you'd watch for in production.

### Candidate questions (10 min)
- [ ] Have 3–4 prepared questions.
- [ ] Listen to the answers; ask follow-ups.
- [ ] One should be about the day-to-day stack.
- [ ] One should be about team / role / growth.
- [ ] One should be about the hardest unsolved problem.

---

## Anti-checklist — things you should *not* do

- Don't read existing material in the last 30 minutes.
- Don't open ChatGPT or other external AI before the call.
- Don't have other tabs open during the interview.
- Don't apologize for not finishing.
- Don't grind silently when stuck for more than 60 seconds.
- Don't say "uh, this is hard" — say "let me think about how to approach this."
- Don't argue defensively when challenged.
- Don't try to impress with metaclasses, descriptors, or unusual syntax.
- Don't paste AI code without reading.
- Don't refactor the starter code as part of the feature build.
- Don't run out of time on critique because you went too deep on issue #1.

---

## Specific phrases to have ready

Phrases that cover common moments. Saying them out loud once before the call locks them in.

### When you receive the problem:
> *"Just to make sure I have it right — the goal is X, and the constraints are Y. Let me ask one or two clarifying questions before I dig in."*

### When you start the critique:
> *"Mind if I read through it once before commenting? It'll take me a couple of minutes."*

### When you walk through critique findings:
> *"There are several things here. Let me lead with what I think are the most important — there are three or four critical/high-priority issues — and then go from there."*

### When pushed back on a critique point:
> *"That's fair — in this codebase the cost of that change is higher than I assumed. I'd skip that one."* (Concede)
>
> Or: *"I hear that, but my concern is X. Even at the cost of Y, I'd argue for the change because Z."* (Defend)

### When transitioning to the coding phase:
> *"Great, switching to AI-on for the coding part."* (Visible action: open the assistant.)

### Before any meaningful AI prompt:
> *"My plan here is to do X. I'll prompt for Y to save typing on the boilerplate."*

### When AI output isn't quite right:
> *"AI suggested X, but I'd actually do Y because Z. Let me adjust."*

### When stuck on syntax/API:
> *"Let me ask the assistant for the right pattern here."* (Then prompt; then read; then move on.)

### When stuck on logic:
> *"Let me trace through with input X, see if that surfaces it."*

### Time check:
> *"Quick time check — we're at minute 50; I'd been planning to land Y next. Should I keep going or shift to a different priority?"*

### Wrap:
> *"Let me run this end-to-end once more, then walk you through what's done and what I'd do next."*

### Candidate questions opener:
> *"I've got a few questions about the team and the work. First..."*

---

## Recovery scripts — when things go wrong

Inevitable. Have these ready.

### If you can't get something to compile:
> *"Hmm, this isn't doing what I expected. Let me back up and trace through."*
> Don't panic-edit. Trace through one variable at a time. If still stuck after 2 minutes, simplify and move on.

### If a test fails unexpectedly:
> *"The test is failing on assertion X. The likely causes are A, B, or C. Let me check A first."*
> Walk through systematically; verbalize each hypothesis.

### If AI gives you something completely wrong:
> *"That's not quite what I want — let me write this part myself."*
> Don't iterate with AI more than twice. If round 2 still isn't right, type it.

### If you hit a knowledge gap:
> *"I haven't worked with this specific library before — let me ask the assistant for the right call signature."*
> Honesty + a concrete next step. Better than pretending.

### If the interviewer says you're going in the wrong direction:
> *"Got it — let me re-orient. So the goal is more X than Y. I'll switch approach."*
> Don't argue or get defensive. Adapt and continue.

### If you're running out of time:
> *"Given the time, I'm going to stop adding features and instead make sure what I have works cleanly. Then I'll walk through what I'd do next."*
> Strong wrap > weak completion.

### If you completely blank on something:
> *"I'm drawing a blank on the right name for this — let me describe what I want and we can figure it out together."*
> Lean into collaboration.

---

## The 10-minute "candidate questions" plan

This is part of the interview. Don't waste it.

### Questions worth asking (pick 3–4)

**About the work:**
- What does the day-to-day stack look like? Specifically, what are you using for LLM orchestration?
- What's the most interesting unsolved problem on the team right now?
- How does the team think about the tradeoff between LLM autonomy (more flexible) and constrained dialog flows (more predictable)?
- What's a recent project that didn't go as planned, and what was learned?

**About the team:**
- What's the team structure — is the AI engineer working with ML researchers / data scientists, or more independently?
- What does the on-call rotation look like? What are the most common bug categories?
- How big is the team? Where are people based?

**About growth:**
- What does success look like in this role at 3 months and 12 months?
- Where do people on this team go next (promotion paths, internal moves)?
- What's an area where this role would be expected to push the team forward?

**About the company:**
- How does MediBook think about regulation across markets (France/Germany have different rules)?
- What's the relationship between the Phone Assistant team and the rest of MediBook's product?

### Questions NOT to ask (saved for later rounds)

- Compensation, benefits, vacation. (Recruiter handles those.)
- "Do you offer remote?" (Should already know.)
- Anything that sounds like you're interviewing them about whether you'd take the job. (You're still in evaluation mode.)
- Anything you could've Googled. ("Where is the company HQ?")

---

## After the interview

Within 30 minutes, while it's fresh, write down:

- What questions you got asked.
- What went well.
- What you'd do differently.
- Any technical detail you want to look up later.

If you do another loop interview, this material is gold for the next prep round. Even if you don't, the reflection is valuable for the *next* interview anywhere.

Do *not* email the interviewer about specifics of what you struggled with. A short thank-you email through the recruiter is fine; technical post-mortems aren't.

---

## A final note

The interview is one signal among many. You bring three weeks of focused prep, real engineering experience, and judgment. The interviewer is reading for fit, not perfection. *"Completion isn't expected."*

You can lose this interview by:
- Not using AI in Phase 2 (or using it badly).
- Not articulating reasoning.
- Spending the critique phase on style nits.
- Pasting AI code without reading.
- Caving on every pushback.

You can win it by:
- Reading the starter code carefully and prioritizing well in the critique.
- Using AI as a fast junior pair, with you in the lead.
- Shipping something working with at least one test.
- Wrapping with a clear "what next" picture.
- Asking sharp candidate questions.

The signal is **"this is someone I'd want to work with on Monday."** Make it easy for them to see that.

Good luck. Go.
