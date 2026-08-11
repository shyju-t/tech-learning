# 10 — Pre-Interview Checklist

The day-of and night-before. Operational, not study.

---

## 24 hours before

### Setup

- [ ] **Excalidraw**: open it; create a fresh canvas; verify exports.
- [ ] **Browser tabs prepared**:
  - Excalidraw (the canvas).
  - This folder, with file 02 (high-level design) and file 07 (mock walkthrough) accessible.
  - The question list (file 01).
  - MediBook careers page / engineering blog for last-minute context.
- [ ] **Backup**: a screenshot of the high-level design diagram on your phone in case Excalidraw fails.
- [ ] **Internet**: backup connection ready (phone hotspot). If wifi dies, you don't want to scramble.
- [ ] **Test camera and mic**: same room you'll use; same lighting.

### Mental rehearsal

- [ ] **Run the mock from file 07** once aloud, watching the clock. ~75 min cold.
- [ ] **Practice the high-level architecture** drawing in Excalidraw, no notes. Aim for ~10 min to draw the full thing.
- [ ] **Verbalize the agentic-system 90-second answer** (from file 06) twice.
- [ ] **Memorize the capacity numbers** (from file 04): 50M users, 2.5M DAU, 220 RPS, 2500 peak, ~$30-50K/day LLM cost.

### Materials check

- [ ] Print or have visible: the 6-block timing plan, the question list, key numbers.
- [ ] Pen + paper for note-taking during requirement gathering.
- [ ] Water at hand.

### Sleep

- [ ] Aim for 7-8h. Don't cram past midnight.
- [ ] No more new material; only review what you know.

---

## 1 hour before

### Last-mile prep

- [ ] **Re-read file 02** (high-level design) — refresh memory of components.
- [ ] **Re-read file 01** (question list) — fluency on category names.
- [ ] **Re-read the prompt** (in README) — make sure you have it.
- [ ] **Skim file 08** (MediBook principles) — refresh terminology.

### Physical

- [ ] Bathroom.
- [ ] Hydrate (not too much — see above).
- [ ] Avoid heavy food in the hour before.
- [ ] Short walk if you can — calm and grounds you.

### Environment

- [ ] Clean desk; minimal visual distractions.
- [ ] Phone on silent, but visible (in case of call dropping).
- [ ] Calendar blocked through the interview + 15 min after.
- [ ] Tell housemates / family: don't interrupt.

---

## 5 minutes before

- [ ] **Open Excalidraw**, fresh canvas.
- [ ] **Open this folder's file 01**, ready to walk through.
- [ ] **Open file 02**, ready to reference if needed.
- [ ] **Deep breath, three times**. Calm yourself.
- [ ] **Light smile**. Genuine. The interview goes better if you start warm.

---

## During the call

### Opening (first 5 min)

- [ ] Smile, introduce briefly, acknowledge format.
- [ ] Confirm tool: *"I have Excalidraw open and tested."*
- [ ] Signal you have prep: *"I have a list of clarifying questions and a draft architecture; I'll walk through them in the relevant blocks."*

### Requirements (next 15 min)

- [ ] **You drive.** Open your question list visibly.
- [ ] **Read questions; listen actively; take notes.**
- [ ] **Time-check at 12 min.** Wrap by 15.
- [ ] **Capture constraints** on Excalidraw in a "Constraints" text block — these anchor later choices.

### High-level design (next 25 min)

- [ ] **Start with the data flow**, top-down.
- [ ] **Talk while drawing.** Don't draw silently.
- [ ] **Name components**, not generic boxes.
- [ ] **Voice trade-offs** at each major choice.
- [ ] **Time-check at 22 min.** Wrap by 25.
- [ ] **Close with**: *"Anywhere you'd like to go deeper, or should I keep going?"*

### Deep dive (next 20 min)

- [ ] **Let them choose.** Don't pivot.
- [ ] **Go 2-3 levels deep** on whatever they pick.
- [ ] **Reference the high-level** — show connection, not isolation.
- [ ] **Engage push-back.** Don't fold; don't dig in. Adjust if they have a point.

### Scale & security (next 10 min)

- [ ] **Numbers first.** Capacity math out loud.
- [ ] **GDPR / HDS / CNIL** dropped naturally where relevant.
- [ ] **Multi-region** mentioned.
- [ ] **Kill-switch** mentioned.

### Q&A (last 10+ min)

- [ ] **Ask 4-5 questions** from your prepared list.
- [ ] **Listen actively; one follow-up max per question.**
- [ ] **Take notes.**
- [ ] **Wrap warmly:** *"Thanks for spending the time — really enjoyed this."*

---

## During the call: things to remember

### When you feel stuck

- **Restate the question** out loud. Buys time; confirms understanding.
- **Acknowledge the difficulty.** *"That's a good push — let me think for a sec."*
- **Walk through what you know.** Don't try to immediately produce the answer.

### When they push back

- **Engage briefly with their point.**
- **If they're right, adjust.** *"Yeah, that's a better way — let me redraw that part."*
- **If you have a reason, defend it.** *"I'd actually keep that choice because [reason]. The trade-off is [X], which I think is acceptable here."*
- **Don't capitulate immediately.** Senior engineers defend with reasons.

### When you don't know something

- **Say so explicitly.** *"I don't know the specifics there; I'd look it up or ask the team."*
- **Don't bluff.** Senior engineers know what they don't know.
- **Suggest how you'd find out.** *"For HDS specifics, I'd consult the legal / compliance team or read the certification doc."*

### When time is tight

- **Self-time-check.** *"We've been on this for 8 min — should I keep going or move to next?"*
- **Skip nice-to-have.** *"I'll skip the optimization discussion to leave time for security."*
- **Acknowledge what you're leaving out.** *"I'd normally discuss eval pipeline depth here; happy to come back to it."*

### When you finish early

- **Don't fill silence with rambling.** Ask: *"Should I go deeper anywhere, or move on?"*
- **Offer extensions.** *"I could talk about how this would handle [edge case] if useful."*

---

## After the call

- [ ] **Decompress for 15 min.** Don't immediately analyze. Walk, drink water.
- [ ] **Write down what went well and what didn't.** While fresh. Useful for future interviews.
- [ ] **Don't obsess over mistakes.** No interview is perfect.
- [ ] **Thank-you note**: short, sincere, within 24h to the recruiter (and the interviewer if you have a direct line).

Example thank-you (to recruiter):

> Hi [name], thanks for setting up today's system design interview — I really enjoyed the conversation and working through the design. I appreciate the format and the thoughtful questions from the interviewer. Looking forward to next steps.

Short, warm, professional. Don't overthink it.

---

## What to remember if it goes wrong

It happens. Common failure modes and recovery:

### You're late to start

- Apologize once, briefly.
- Don't dwell — move forward.
- Don't ask to extend the time; respect the interviewer's calendar.

### Excalidraw crashes

- Switch to backup (Miro, draw.io, even pen and paper visible on camera).
- Acknowledge: *"Tooling hiccup — switching to [X]. One sec."*
- Don't let it derail you.

### You blank on a question

- Pause. *"Let me think about that."*
- Restate the question.
- Talk through what you know, even if it doesn't fully answer.
- It's OK to say: *"I don't have a strong answer to that immediately; my intuition is [X], but I'd want to think more."*

### You run out of time on a block

- Acknowledge: *"I've used my time on this block — should I push on or pivot?"*
- Let them decide.
- Don't pretend it didn't happen.

### The interviewer is quiet / hard to read

- Doesn't mean things are going badly.
- Some interviewers are stoic by design.
- Keep your energy steady; don't try to chase reactions.
- Ask: *"Want me to go deeper here, or move on?"* — gives them an opportunity to redirect.

### You realize mid-flow you made an error

- Acknowledge: *"Wait — I think I was off there. Let me correct."*
- Adjust.
- Don't dwell. Move forward.

### The connection drops

- Reconnect quickly.
- Apologize once, briefly.
- Don't restart from the beginning unless they ask.

---

## A few quiet reminders

- **They want you to do well.** Interviewers root for candidates. They're not looking for ways to fail you.
- **You've prepared rigorously.** You have material. You have a draft. You have answers. Trust it.
- **The bar is "thoughtful staff-level thinking", not "perfect omniscient genius."** They want to see you reason, not see you know everything.
- **One slow moment doesn't end the interview.** Recover and continue.
- **Energy and engagement matter as much as content.** Be present, be warm, be curious about *their* problems.

---

## Final mental frame

You're not auditioning. You're having a conversation with potential peers about how you'd build something. They're evaluating: would they want to work with you?

Be the version of yourself you'd want to work with.

---

**Good luck.**
