# 08 — Pre-Interview Checklist

The day-of and 30-minutes-before checklist. Don't try to learn anything new — refresh what you know, set up your environment, get into the right headspace.

---

## The night before

**Sleep matters more than one extra study hour.** Stop studying by 9pm. Tea. No screens for 30 min before bed. The cognitive cost of being tired is enormous in three back-to-back 60-min interviews.

Tomorrow:
- Light review only.
- Eat normally; don't skip breakfast.
- Be ready 30 minutes before the first call.

---

## 30 minutes before each round — the warm-up

A focused warm-up beats a long study session.

### For all rounds

1. **Re-read [`00-role-and-format.md`](00-role-and-format.md)** — refresh the role context and what each round measures.
2. **Glance at your story bank** (see [`05-resume-and-culture-prep.md`](05-resume-and-culture-prep.md)) — refresh the names and numbers.
3. **Drink water. Use the bathroom. Stretch.**

### Round-specific warm-ups

**Big Data Coding (30 min before)**:
- Skim [`01-big-data-prep.md`](01-big-data-prep.md) — the framework.
- Re-read the **5 questions of pipeline design**.
- Re-read **skewed join handling** (broadcast / AQE / salting).
- Mentally trace through the **sessionization** pattern (LAG + cumulative SUM).
- Mentally trace through **top-N per group** (PARTITION BY + ROW_NUMBER).

**ML Implementation (30 min before)** — ⚠️ **Format clarified by HR: discussion + code review, not coding from scratch**:
- Re-read [`09-ml-implementation-format-update.md`](09-ml-implementation-format-update.md) — the revised framework.
- Mentally rehearse the **5 most common scenarios** (metric drop, ship A vs B, tree vs DNN, position bias, online/offline divergence) — outline a 60-sec answer for each, aloud.
- Re-read the **code-review pyramid** (correctness → ML design → performance → production → quality).
- Glance at [`03-ml-implementation-prep.md`](03-ml-implementation-prep.md) for content refresh — don't re-implement.
- Remember: **discuss, don't dive into code unprompted**. Sketch only when asked.

**Resume + Culture (30 min before)**:
- Re-read your resume — make sure you can speak fluently to anything on it.
- Re-read your **8–10 stories**.
- Pick **4 questions** to ask. Don't memorize verbatim; just have the topics.
- Decide your "elevator pitch" sentences.

---

## Environment setup (15 min before)

- Close everything except the browser tab where you'll join the call and the editor (CoderPad, Google Doc, whatever they use).
- Test microphone and camera.
- Have water nearby. Have a notepad and pen for notes.
- Mute notifications: Slack, mail, calendar pop-ups.
- Bathroom break before. 60 minutes is long.
- For coding rounds: have a Python REPL or Jupyter notebook open in case you want to verify quickly.

---

## Mindset (last 5 min)

The brief's stance is unusually candid:
- *"Don't worry about perfect syntax."*
- *"We're not expecting deep research knowledge."*
- *"We're particularly interested in how you think about solutions."*

Internalize: **they're evaluating thinking, not perfection.** Take 3 deep breaths. You don't have to be flawless.

In each round:
- Listen first.
- Pause before answering. 2 seconds is fine.
- Talk through trade-offs.
- Ask questions back.

---

## During each round — the running checklist

Glance mentally throughout. Don't memorize; just have the categories.

### First 60 seconds (any round)
- [ ] Acknowledge the format.
- [ ] Confirm the goal / problem / focus.
- [ ] Get a "yes" before diving in.

### Big Data Coding
- [ ] Read schema; ask 1–3 clarifiers.
- [ ] Sketch in pseudocode before writing real SQL/Spark.
- [ ] Walk through with a sample (5–10 rows).
- [ ] Discuss at least one trade-off (broadcast/AQE/salting; daily/streaming).
- [ ] Mention idempotency and quality checks.
- [ ] Time-check at minute 40.

### ML Implementation
- [ ] Clarify the problem (label, features, scale, evaluation).
- [ ] Sketch the approach in 3 minutes.
- [ ] Get something running end-to-end first; optimize later.
- [ ] Vectorize where possible; no row-loops over pandas.
- [ ] Test with a small example.
- [ ] Voice trade-offs (model choice; efficiency; calibration).
- [ ] Time-check at minute 40.

### Resume + Culture
- [ ] Use STAR — Situation / Task / Action / Result.
- [ ] Quantify outcomes.
- [ ] Use "I" for individual contributions; "we" for joint.
- [ ] Show reflection ("what I'd do differently").
- [ ] Engage with probes; don't get defensive.
- [ ] Connect stories to MegaMart's values (customer focus, data-driven, ownership).
- [ ] Have 4 questions prepared to ask.

---

## Anti-checklist — what NOT to do

- Don't try to learn anything new in the last 30 minutes.
- Don't read deeply during warm-up — just refresh.
- Don't talk about competitors / former companies negatively.
- Don't pretend to know something you don't.
- Don't be silent for >30 seconds in coding rounds.
- Don't skip clarifying questions.
- Don't apologize for not finishing — wrap with what you'd do next.
- Don't argue defensively when challenged.

---

## Specific phrases to have ready

Phrases that cover common moments. Saying them once before the call locks them in.

### When you receive a problem:
> *"Just to make sure I have it — we want X with constraints Y. Right?"*

### When asking for time to think:
> *"Let me think about that for a moment."*

### When sketching a plan:
> *"My approach is going to be: first, X. Then Y. Then Z. Sound right before I dive in?"*

### When voicing a trade-off:
> *"Two options here. A is X, B is Y. I'd lean toward A because [reason], but B has [advantage]. Which fits your priorities?"*

### When stuck:
> *"I'm trying to decide between two approaches; let me trace through each."*

### When the interviewer probes:
> *"That's a fair point. Let me think through whether my reasoning holds..."*

### Wrap a coding round:
> *"That covers the main problem. With more time, I'd add X, Y, Z. The thing I'd watch for in production is W."*

### Wrap a behavioral story:
> *"Looking back, what I'd do differently is..."*

### Asking back:
> *"I have a few questions about the team and the work — can I jump to those?"*

---

## Recovery scripts — when things go wrong

Inevitable. Have these ready.

### If you can't get the SQL/code working:
> *"Hmm, this isn't quite right. Let me back up and trace through with a sample row."*

Don't panic-edit. Trace through; the bug usually surfaces.

### If you blank on a technical concept:
> *"I want to be careful — I don't want to fake an answer here. Let me think about what I do know about this..."*

Honesty + clear reasoning. Better than guessing wrong.

### If your code has a bug and the interviewer points it out:
> *"Good catch. Let me see — yeah, I should X instead. Fixing now."*

Acknowledge; fix; move on. Don't dwell.

### If you go over time:
> *"I realize I've spent a lot of time on this. Should I keep going or move on?"*

Time-awareness is a senior signal. The interviewer will redirect.

### If you don't know an answer to a behavioral question:
> *"Let me think — I'm not sure I have a perfect example for that. Closest is X."*

Don't manufacture a story. Better to engage with the closest real example than fabricate.

### If a probe surfaces a weakness:
> *"That's fair. I think the limitation in my approach was X. In hindsight I'd Y."*

Engage; don't deflect.

---

## The 10-minute "candidate questions" plan (for all rounds)

Each round will end with "any questions?" Don't waste it.

Have these ready, pick 2–3 per round:

**Technical (pick for Big Data and ML rounds):**
- "What's the actual scale of the data the team processes daily?"
- "How does the team think about offline metrics vs online A/B as the source of truth?"
- "What's a recent technical decision the team is debating?"
- "What does the data flow look like — from raw events through to ranking features?"
- "What ML frameworks does the team use? PyTorch / TensorFlow / XGBoost?"
- "How often do you retrain models?"

**Team and growth (pick for Culture round):**
- "What does the day-to-day look like for an engineer on the team?"
- "What's a recent project that didn't go as planned?"
- "How does this team work with PMs / data scientists / researchers?"
- "What's the on-call rotation like?"
- "What does success look like at 3 months / 12 months?"
- "Where do people on this team go next?"

**Strategic (any round):**
- "How does the team think about innovation vs reliability?"
- "What's the most interesting unsolved problem on the team?"
- "How is the team measured — what are the team OKRs?"

Don't ask questions you could've Googled (where is HQ, what's the company size). Don't ask compensation (that's for recruiters).

---

## After each round

Within 30 minutes (between rounds, ideally):
- Note what questions you got asked.
- Note what went well and what to do differently in the next round.
- Take 5 minutes to reset — water, stretch, breath.

Don't dwell. Don't ruminate. The next round is independent.

---

## After all three rounds

Within 60 minutes:
- Write down detailed notes — questions, your answers, what you'd improve.
- Email the recruiter a brief thank-you (template-style is fine).
- Decompress. Do not over-analyze.

Don't email interviewers directly with technical follow-ups unless they invited it. Anything you forgot won't change the outcome much; ruminating will.

---

## Final affirmations (the morning of)

You are interviewing for a role you're qualified for. They invited you because your resume said something. The interview is to:

- Calibrate where your skills fit.
- Calibrate culture fit.
- Give you information to decide.

It's bidirectional. You're evaluating them. That framing is empowering.

Stories you've prepared, frameworks you've drilled — they exist in your hands now. You can't make yourself smarter in 30 minutes; you can deploy what you have.

---

## Final checklist (60 seconds before joining)

- [ ] Water bottle nearby.
- [ ] Bathroom break done.
- [ ] Phone on silent.
- [ ] Notifications muted on laptop.
- [ ] Notepad and pen ready.
- [ ] Camera and mic tested.
- [ ] You know the interviewer's name (if shared).
- [ ] You have the conversation link / dial-in.
- [ ] You're at peak alertness — coffee or whatever helps you.
- [ ] You're 5 minutes early.

Click "Join."

Good luck.
