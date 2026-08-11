# 00 — Format and Mindset

Decode the format before any technical prep. This round has a precise structure; mismatching the structure costs points regardless of how good your design is.

---

## The 90 minutes, blocked

```
0:00 ─────────────────────────────────────────
        Intro (5 min)                          → say hi; confirm flow
0:05 ─────────────────────────────────────────
        Requirement Gathering (15 min)         → YOU drive; ask questions
0:20 ─────────────────────────────────────────
        High-level Design (25 min)             → Excalidraw the system
0:45 ─────────────────────────────────────────
        Deep Dive & Trade-offs (20 min)        → interviewer picks topic
1:05 ─────────────────────────────────────────
        Scalability & Security (10 min)        → scale story, privacy
1:15 ─────────────────────────────────────────
        Q&A about MediBook (≥10 min)           → your turn
1:30 ─────────────────────────────────────────
```

Hard-stop blocks. The brief says *"we want to avoid significant departures from that flow."* Don't get stuck in requirements for 30 min — you owe the high-level design 25 min of airtime.

---

## What each block is grading

### Block 1: Intro (5 min)
**Grade**: ability to confirm framing without overdoing it.

What to do:
- Brief intros (don't recite your resume; they have it).
- Confirm the format: *"So 15 min requirements, 25 min design — sound right?"*
- Confirm tool: *"I have Excalidraw open. Should I start when you're ready?"*

What not to do:
- Long preamble.
- Asking deep technical questions (save for requirements).

### Block 2: Requirement Gathering (15 min)
**Grade**: do you ask the right questions before designing?

The brief specifically says: *"To ensure a fruitful discussion, please prepare the list of questions for requirement gathering prior to the System Design and share with the interviewers."* They want a **prepared list**.

You **drive** this block. Reading prepared questions, then probing on their answers, then maybe sharing the doc with them.

This is the lowest-effort high-leverage block — coming in with a strong question list signals seniority before you draw anything.

See [`01-requirement-gathering-questions.md`](01-requirement-gathering-questions.md).

### Block 3: High-level Design (25 min)
**Grade**: coherent architecture, naming, data flow; recognizable patterns.

The brief: *"Please prepare a draft high level design for the solution, while keeping in mind proper fit for MediBook's scale."*

You walk in with a **prepared draft**. In the interview, you'll either present what you prepared (and adjust based on the requirement-gathering output) or recreate parts on Excalidraw.

Aim for 25 min. By minute 45 they expect the diagram to be readable, complete, and named.

See [`02-high-level-design-draft.md`](02-high-level-design-draft.md).

### Block 4: Deep Dive & Trade-offs (20 min)
**Grade**: depth on the area they probe; ability to articulate trade-offs.

The interviewer will pick one or two components from your high-level design and ask *"go deeper here."* You don't pick.

You need to be ready to go deep on:
- Agent orchestrator / router.
- LLM serving and fallbacks.
- RAG / medical knowledge base.
- Conversation state & memory.
- Safety (escalation, urgent symptoms, harmful output filtering).
- Personalization (user context, EHR).
- Multi-turn conversation handling.

See [`03-component-deep-dives.md`](03-component-deep-dives.md).

### Block 5: Scalability & Security (10 min)
**Grade**: scale numbers, capacity math, GDPR awareness, threat modeling.

10 min is short — they want headline answers, not exhaustive treatment. Things to be ready with:
- Capacity math (QPS, tokens/sec, storage growth).
- Multi-region considerations.
- GDPR / healthcare PII handling.
- Threat model (prompt injection, data exfiltration, jailbreaks).
- Rollout / canary / kill-switch.

See [`04-scalability-and-reliability.md`](04-scalability-and-reliability.md) and [`05-privacy-and-security.md`](05-privacy-and-security.md).

### Block 6: Q&A about MediBook (≥ 10 min)
**Grade**: thoughtful questions that show you've researched the company.

This is **your** evaluation of them. Have 4–5 questions ready, ranging from technical (the team's specific challenges) to organizational (how the team works). See [`09-q-and-a-about-medibook.md`](09-q-and-a-about-medibook.md).

---

## What's *actually* being evaluated

The brief says:
> *"The interviewer will evaluate your thought process, decision-making, ability to handle trade-offs and to solve the problem in satisfactory ways for users."*

Decoded across 4 axes:

### Axis 1: Thought process

Do you reason out loud? Do you start from requirements, layer up the design, justify choices? Or do you parrot architecture patterns disconnected from the problem?

The brief literally says: *"There are no wrong answers, only unjustified ones."* This is the single most important sentence in the doc. Every diagram element you draw needs a reason you can articulate. *"I'd put Redis here because session state needs to be shared across stateless API workers and the access pattern is read-heavy"* beats *"Redis."*

### Axis 2: Decision-making

When you face a fork (managed LLM vs self-hosted; Postgres vs Mongo; vector DB choice), do you:
- State the alternatives.
- Pick one.
- Justify the pick.
- Acknowledge the trade-off you're accepting.

If you say *"I'd use a vector database for retrieval"* without naming which or why, that's a missed signal.

### Axis 3: Trade-off handling

When the interviewer pushes back (*"but what if X?"*), do you:
- Engage with X.
- Adjust if X is a good point.
- Defend if X is a known but acceptable cost.

The brief and the role title both emphasize this. Senior engineers don't fold under push-back; they don't dig in either.

### Axis 4: User-satisfactory solution

Will real patients be helped? Will their data be safe? Will doctors trust the system? *"Solve the problem in satisfactory ways for users"* — keep returning to the actual user (the patient asking about a headache, the pregnant user worried about diabetes).

A technically elegant design that ignores users (rare, but possible — e.g., 30-second response latency, no graceful degradation) misses the point.

---

## The "agentic systems" framing

The brief says: *"The interview for this role will concentrate on agentic systems, as the position involves work on such systems."*

What "agentic" means concretely in this prompt:

- **Not** "an LLM with system prompts."
- **Yes** "a system that uses tools, makes decisions, manages multi-step interactions, and adapts."

For the health-chat use case, agentic patterns to surface:

1. **Intent routing**: classify into 3 request types + edge cases (urgent, out-of-scope, escalation).
2. **Tool use**: lookup user profile, fetch upcoming appointments, retrieve medical content (RAG), check for urgent-symptom keywords, escalate.
3. **Multi-turn state**: follow-up questions for symptom understanding; building up a list for appointment prep.
4. **Safety actions**: escalate to doctor if symptom is urgent; refuse to diagnose; recommend in-person visit.
5. **Memory**: short-term (session) + long-term (user health profile).
6. **Self-correction**: if first attempt looks off, retry with refinement; have evaluator for output quality.

Mention "agentic" or "agent" at least once in your design. Show you understand the pattern.

For deeper agentic pattern coverage, see [`06-agentic-patterns.md`](06-agentic-patterns.md).

---

## How to behave in each block

### Requirement Gathering
- **You drive.** Don't wait for them to lead.
- **Read your prepared questions** as a checklist (it's OK to consult notes — it's prepared work).
- **Listen actively.** Their answers shape the design.
- **Take notes visibly.** They see you taking the answers seriously.
- **Don't ask 50 questions.** 10-15 sharp ones is right. The list in file 01 is grouped for triaging.
- **Time check at 12 min.** Wrap up by 15.

### High-level Design
- **Start by re-stating the constraints.** "OK so based on what we discussed: 3 request types, tens of M users, GDPR-bound healthcare data, agentic system. Let me sketch the big blocks."
- **Draw incrementally.** Layer by layer. Talk while drawing.
- **Use named components.** Not "service" — "Intent Router" or "Conversation Orchestrator."
- **Show the data flow.** Arrows are not optional.
- **Voice trade-offs at every choice.** "I'm picking Postgres for the relational data even though we could use a NoSQL — schema is well-known, and we need ACID for booking integration."
- **Time check at 22 min.** Wrap up by 25.

### Deep Dive
- **Don't choose for them.** They pick.
- **Stay on topic.** If they ask about the orchestrator, don't pivot to security.
- **Go 2–3 levels deep.** Not just "we cache" — *what* gets cached, *how* invalidated, *what* the consistency guarantee is.
- **Connect back to the high-level.** Don't pretend the deep dive is disconnected.

### Scalability & Security
- **Numbers first.** *"At 50 RPS per pod, 200ms tail latency, with N=10 pods we serve 500 RPS comfortable. Tens of M users at, say, 1% DAU and 5 sessions/day = 500K sessions/day = ~6 RPS average; peaks 20× at 120 RPS."* Concrete beats vague.
- **GDPR specifically.** Healthcare PII is *the* privacy axis. Right to deletion, retention, audit logging, lawful basis.
- **Multi-region.** MediBook is EU. Probably French data residency requirements.

### Q&A about MediBook
- **You ask.** No more design.
- **Specific questions about the team.** *"What's the on-call story for this system?"* beats *"What's the culture?"*
- **One curiosity question.** *"What's the most surprising thing you've learned shipping this product?"* always lands well.

---

## Communication patterns that win

Across all blocks:

### Restate before answering
> *"So you're asking about how we handle a user with no MediBook history — I'll cover that."*

Shows you understood the question. Buys you 3 seconds to think.

### Lead with the answer, then the why
> *"I'd use SSE for streaming, not WebSockets. The reason: server-to-client is the dominant direction, SSE has automatic reconnect, and HTTP/2 multiplexing means we don't pay extra connection overhead."*

Punchline first. Justification second. This reads as senior.

### Name the alternative you didn't pick
> *"Vector DB — I'd use Pinecone or Vespa for the medical KB. Could use pgvector if we want to keep stack count low; the trade-off is operational simplicity vs query latency at scale."*

Showing alternatives shows you considered them.

### Acknowledge constraints you're imposing
> *"I'm assuming we have a partnership with a medical-content provider for our KB content. If we don't, that's a separate procurement / clinical-review process."*

Naming assumptions explicitly is the senior move.

### Use phrases like "two options" / "the trade-off"
The interviewer is looking for these. They signal *"this candidate is thinking in trade-offs."*

### Time-check yourself
> *"We've been on this for 8 minutes — I'll wrap up the high-level here and dive deeper into whatever you'd like to explore."*

Self-awareness about time is a strong senior signal.

---

## Common failure modes

### Failure 1: Diving into Excalidraw before requirements

You skip past requirement gathering and start drawing. By minute 20 your design is wrong because you assumed things you didn't confirm. Recover: stop, ask questions, redraw.

### Failure 2: One giant "AI Service" box

Your diagram has a box labeled "AI" that does everything. No internal decomposition. Senior interviewers expect to see: intent classifier, orchestrator, tool registry, RAG, safety layer, memory store — separated.

### Failure 3: Ignoring the user

You talk about Kafka and Spark and never mention what the patient experience is. The brief explicitly mentions "satisfactory ways for users." If you don't reference the user, you miss the point.

### Failure 4: GDPR as an afterthought

You design the system, then at minute 80 say *"oh and we'd encrypt at rest."* GDPR / healthcare privacy should be baked in from minute 0. Mention it during requirements; design around it.

### Failure 5: One-shot LLM call as the entire system

The user's question goes straight to GPT-4 and back. No routing, no RAG, no safety, no memory. This is a *prototype*, not a system. Show layers.

### Failure 6: Over-engineering

You introduce 7 microservices, 4 message queues, and 3 databases for a chat app. Senior interviewers will push back. Match complexity to need; defend choices.

### Failure 7: Generic answers without MediBook context

MediBook is healthcare in Europe. GDPR, multi-language (FR/DE/IT), patient/doctor user split, regulated industry. Generic "B2C chat" answers miss this.

### Failure 8: Not preparing the question list

The brief explicitly asks for it. Showing up without one signals you don't take instructions seriously.

---

## Opening sentence that lands

After the intro, when they say *"OK, ready when you are"*:

> *"Great. I have a list of clarifying questions I'd like to walk through first — it covers user profile, scale assumptions, our data sources, and safety expectations. After that, I'll sketch a high-level architecture based on what we land on. Sound good?"*

This:
- Signals you have the list.
- Names the four areas (anchoring the conversation).
- Asks for their buy-in (collaborative, not lecturing).

Then walk through your prepared questions — see file 01.

---

## What makes a MediBook-shaped answer

A few stylistic notes that fit MediBook specifically:

### European tech context
- They operate in France, Germany, Italy primarily. Languages matter.
- GDPR is not "a consideration" — it's a design driver.
- Health data has its own regs (e.g., FR HDS certification; DE health data laws).
- Cloud preferences may lean European (OVH, Scaleway) or specific certified providers (some AWS regions are HDS-certified).

### Healthcare context
- Conservative on changes; reliable on uptime.
- Patient safety > clever AI.
- Doctors are users too — many features serve both patient and doctor.
- "Don't diagnose" is a hard line for chat.

### Their stated Tech and Product principles
HR linked to these. We don't have direct access to the document, but inferred from public material:
- Customer focus (patients and doctors).
- Reliability (healthcare is critical).
- Data privacy (regulated, EU).
- Pragmatic innovation.
- Move safely.

See [`08-medibook-tech-product-principles.md`](08-medibook-tech-product-principles.md) for how to reference these.

---

## Mindset for the day

Three frames to keep in mind:

### Frame 1: "I'm explaining my design to a senior colleague"

Not lecturing. Not selling. Not testing. You're walking a peer through how you'd build this. They'll push; you'll engage; you'll adjust.

### Frame 2: "This is a real product I'd be building"

You're not in a textbook. The system will serve real patients. Privacy matters. Reliability matters. The design has to actually work in production.

### Frame 3: "I have a budget of 90 minutes"

Every minute spent on requirement gathering is a minute not spent on deep dive. Pace yourself.

---

## Interview-ready checklist

- [ ] You can recite the 6-block flow with time targets.
- [ ] You know the prompt verbatim (or close).
- [ ] You have your question list prepared (file 01).
- [ ] You have your draft design prepared (file 02).
- [ ] You've practiced Excalidraw — basic shapes, arrows, copying.
- [ ] You can describe what "agentic" means concretely for this prompt.
- [ ] You can recite MediBook's tech/product principles in spirit.
- [ ] You have 4–5 questions ready for the Q&A block.

---

**Next up:** [`01-requirement-gathering-questions.md`](01-requirement-gathering-questions.md) — the list to bring.
