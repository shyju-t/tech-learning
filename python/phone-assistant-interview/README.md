# MediBook Phone Assistant — Python Interview Prep

Targeted prep for the **Senior AI Engineer (x/f/m)** role on MediBook's Phone Assistant team. Format assumed: **live pair-coding, 60–90 min, with iterative problem extension**.

This folder is *not* a Python tutorial. It assumes you can read Python, you've worked through `python/expert-syllabus.md` for fundamentals, and you want to walk into the interview with the right *patterns at your fingertips* and the right *tradeoff vocabulary*.

---

## Contents

| # | File | What it covers |
|---|------|----------------|
| — | [`README.md`](README.md) | This file — index + 3-week schedule |
| 00 | [`00-role-and-interview-context.md`](00-role-and-interview-context.md) | What the role is, what this interview tests, how to behave in pair coding |
| 01 | [`01-pythonic-idioms-cheatsheet.md`](01-pythonic-idioms-cheatsheet.md) | Polyglot → Pythonic translations: what to reach for in live coding |
| 02 | [`02-async-and-streaming-patterns.md`](02-async-and-streaming-patterns.md) | asyncio for voice agents — streaming, cancellation, queues, timeouts |
| 03 | [`03-llm-orchestration-patterns.md`](03-llm-orchestration-patterns.md) | Tool calling, structured outputs, prompt assembly, retries |
| 04 | [`04-dialog-state-management.md`](04-dialog-state-management.md) | FSMs, conversation memory, slot filling, barge-in |
| 05 | [`05-scheduling-domain-primitives.md`](05-scheduling-domain-primitives.md) | Slot/Interval/Calendar models, overlap detection, timezones, DST |
| 06 | [`06-testing-ai-systems.md`](06-testing-ai-systems.md) | pytest fast-track, mocking LLMs, eval-based tests, snapshot testing |
| 07 | [`07-practice-problems.md`](07-practice-problems.md) | 10 MediBook-shaped problems with worked solutions and extensions |
| 08 | [`08-mock-interview-walkthrough.md`](08-mock-interview-walkthrough.md) | Full 75-min simulated session, transcript-style |
| 09 | [`09-system-design-followups.md`](09-system-design-followups.md) | "How do you scale / measure / handle failure" patterns |
| 10 | [`10-pitfalls-and-debugging.md`](10-pitfalls-and-debugging.md) | Python + AI-engineering footguns that surface live |

---

## 3-week study schedule

Sized for ~5–7 hours per week. Re-read short, write long.

### Week 1 — Foundations and instincts

| Day | Focus | Output |
|-----|-------|--------|
| Mon | `00-role-and-interview-context.md` | Decide your "elevator description" of the role; write it down |
| Tue | `01-pythonic-idioms-cheatsheet.md` | Re-implement 3 routines you wrote recently in another language using the Pythonic version |
| Wed | `02-async-and-streaming-patterns.md` (part 1: mental model + streaming) | Write the `StreamingDialog` worked example yourself, no copy-paste |
| Thu | `02-async-and-streaming-patterns.md` (part 2: cancellation + producer/consumer) | Add interruption to the `StreamingDialog` |
| Fri | `03-llm-orchestration-patterns.md` | Build the `ToolRegistry` worked example end-to-end |
| Sat/Sun | `04-dialog-state-management.md` | Implement `AppointmentBookingDialog` with at least 4 states |

### Week 2 — Domain depth and testing

| Day | Focus | Output |
|-----|-------|--------|
| Mon | `05-scheduling-domain-primitives.md` (interval math + sweep line) | Implement `Calendar.find_slots` simple version |
| Tue | `05-scheduling-domain-primitives.md` (timezones + DST + recurring) | Add timezone-correct rendering and a recurring-availability test |
| Wed | `06-testing-ai-systems.md` | Write a pytest suite for `AppointmentBookingDialog` with a mocked LLM |
| Thu | `07-practice-problems.md` problems 1–3 (no looking at solutions first) | Solutions with extensions |
| Fri | `07-practice-problems.md` problems 4–6 | Solutions with extensions |
| Sat/Sun | `07-practice-problems.md` problems 7–10 | Solutions with extensions |

### Week 3 — Integration and dress rehearsal

| Day | Focus | Output |
|-----|-------|--------|
| Mon | `08-mock-interview-walkthrough.md` — read once cold | Note where your instincts diverged from the script |
| Tue | Run the mock yourself in a real Coderpad / VS Code, with a 75-min timer | Capture what you couldn't recall under time |
| Wed | `09-system-design-followups.md` | Pick 3 followups — talk them through out loud, recorded |
| Thu | `10-pitfalls-and-debugging.md` | Re-implement 1 problem from week 2 trying to *avoid* the listed pitfalls |
| Fri | Re-do the mock from `08`, second time | Note the speedup |
| Sat | Free practice — pick a weak area | — |
| Sun | Light review only — sleep > grind | — |

If you have less than 3 weeks: prioritize `00`, `01`, `04`, `05`, `07` (3 problems), `08`. The async and orchestration files are valuable but the *interviewer can guide you* if you've done the dialog and scheduling work well.

---

## Pointers to existing material in this repo

These files are referenced throughout this folder. **Do not re-read them cover to cover**, but know where they live.

- [`python/expert-syllabus.md`](../expert-syllabus.md) — Python fundamentals, OOP, decorators, generators, `asyncio` basics, dataclasses, pytest essentials. The "I forgot the syntax for X" reference.
- [`python/tricky-questions.md`](../tricky-questions.md) — 60 subtle Python behaviors. Skim Q1–Q20 the night before the interview.
- [`python/internals-deep-dive.md`](../internals-deep-dive.md) — CPython internals. Likely *not* needed for this interview but useful if asked about GIL implications.
- [`langgraph/langgraph-master.md`](../../langgraph/langgraph-master.md) — Comprehensive LangGraph reference. The Phone Assistant team probably uses LangGraph or a similar graph-based orchestrator. Worth skimming the "graph", "state", and "tool" sections.
- [`system-design/`](../../system-design/) — Staff-level system design framing. Borrow the framing language for `09-system-design-followups.md`.

---

## How to use this material

- **Read once for understanding, code it once for retention.** Reading without typing the worked examples won't stick.
- **Talk out loud while you practice.** This interview is pair-coding; your bottleneck will be your ability to think aloud, not your ability to type.
- **Write tests in your practice solutions.** Most candidates skip them. Doing them naturally is a strong differentiator.
- **Time yourself on at least one full mock.** Twenty minutes feels like five when you're nervous.
- **Don't overprepare on async basics.** Asyncio confusion is normal — the interviewer cares more about your *instincts under uncertainty* than about you reciting `gather` vs `as_completed` from memory.
