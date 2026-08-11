# 07 — Mock Walkthrough

Full 90-minute simulated session in the actual format. Read it once cold to feel the rhythm. Then run it yourself in real-time with Excalidraw open and a stopwatch.

Interviewer in **bold**. You in *italics*. Out-loud thinking in [brackets]. Time stamps before each block.

---

## t=0:00 — Intros

**Hi, thanks for joining. I'm one of the engineers on the Phone Assistant team. The plan today: we'll go through a system design exercise, about 90 minutes. After a quick intro, we'll have you ask clarifying questions, then sketch a design, then go deeper. Sound good?**

*Sounds good. Quick check — I have Excalidraw open and tested. Also, I have a list of clarifying questions I'd like to walk through during the requirements block, plus a draft architecture. Should I share both during their respective blocks?*

**Sounds perfect. Tell me a bit about yourself first.**

*Sure, briefly: I've been working in [your role] for [N] years, focused on backend systems with LLM integration. I've shipped agentic systems that involve tool calling, multi-turn dialog, and serving at scale. Most recently I've been working on [whatever you can talk about]. I'm interested in the Phone Assistant team specifically because the problem is at the intersection of AI quality, real user impact, and EU regulatory constraints — exactly the kind of system I want to be building.*

**Great. Let's start. What can I help clarify about the problem?**

---

## t=0:05 — Requirement gathering (you drive)

*Let me run through some clarifying questions. I'll go by category: user & product, safety, integrations, scale & latency, privacy, ops. I'll move quickly; jump in if you want to dwell on any.*

[Looking at notes from file 01]

**Category A — Users & product:**

*1. Authentication — is this MediBook-authenticated users only, or do we include guests with no profile?*

**Authenticated users only. They need a MediBook account.**

*2. Profile data we have access to — demographics, conditions, medications, allergies, upcoming appointments, doctor relationships?*

**Yes to all. Assume the chat can read the user's MediBook profile, including conditions and medications. Appointments too.**

*3. Are the three request types explicit (the user picks one) or auto-classified from free text?*

**Auto-classified. The user just types; the system figures out which bucket.**

*4. Out-of-scope handling — what if someone asks about booking, billing, app problems?*

**The system can redirect to the appropriate existing flow but shouldn't try to handle it inside the chat.**

*5. Cross-session memory — does the chat remember what was discussed in a previous session?*

**Good question. Assume it can, with user opt-in. Default off.**

*6. Languages?*

**French at launch. German and Italian shortly after.**

*OK, moving to safety...*

**Category B — Safety:**

*1. Diagnosis line — the system should provide info but not diagnose, right?*

**Right. Information only, with disclaimers. Never "you have X."**

*2. Urgent symptom handling — chest pain, suicidal ideation, severe allergic reaction. What's the escalation path?*

**Immediate handoff. The system should detect, provide local emergency info, optionally flag to the user's doctor or on-call. We have a doctor-on-call system in place for some specialties.**

*3. Clinical content review — who validates AI responses for clinical accuracy?*

**We have an internal medical team. Assume there's a review process for prompt changes and a sampling-based review of production conversations.**

*4. Restricted topics — medication dosing, mental health crises, abortion?*

**The system should refuse to give specific medication dosing. For mental health crises: immediate handoff. For sensitive topics generally, use disclaimers and refer to a doctor.**

[Continuing through your list. Around minute 12, signal you're wrapping.]

*A few more, then I'll start sketching.*

**Category C — Integrations:**

*1. Tool access — can the system perform actions (book follow-up, send doctor message, etc.)?*

**Not at launch. Information and escalation only. Booking might come later.**

*2. EHR data — can the system access lab results, past diagnoses?*

**Not at launch. Profile-level data only. EHR is a separate roadmap item.**

**Category D — Scale & latency:**

*1. Concurrency — what's the rough DAU and concurrent session expectation?*

**Tens of millions of registered users; assume 2-3 million DAU at full launch, with most sessions being short.**

*2. Latency budget — first-token, full response?*

**First-token under 1 second, full response under 5 seconds. Standard chat expectations.**

*3. Latency regions — primarily France?*

**EU. France primary, then DE and IT.**

**Category E — Privacy:**

*1. Third-party LLM allowed?*

**Yes, with appropriate DPA and EU-hosted endpoints. We've signed DPAs with the major providers.**

*2. Data residency?*

**EU. Specifically French users' data should stay in France for the HDS-certified part.**

*3. Conversation retention?*

**Default 30 days. Right-to-deletion supported.**

*Last one:*

**Category F — Ops:**

*1. Is there existing LLM infrastructure at MediBook I should reuse?*

**Yes, assume we have an LLM gateway and observability stack already, but the chat application itself is greenfield.**

*Great. That gives me what I need. Let me sketch the high-level architecture.*

[Time check: ~14 min. On track.]

---

## t=0:20 — High-level design (you drive)

*OK, let me draw this out. I'll start with the top-level data flow, then layer in components.*

[Switches to Excalidraw. Draws as you talk.]

*At the top: a patient using web or mobile. HTTPS through our edge — API gateway with WAF and rate limiting. This is the existing MediBook edge layer; the chat slots in as a new origin.*

[Draws Patient, Edge boxes with arrows.]

*Behind that, a Chat API service. FastAPI — stateless, async, fits the LLM Python ecosystem. Two jobs: auth using MediBook SSO, and streaming responses back to the client via SSE. I'd use SSE over WebSockets because the flow is mostly server-to-client and HTTP/2 multiplexes nicely.*

[Draws Chat API box. Arrow from Edge.]

*Now the agentic core. This is the orchestrator. I'm decomposing into five stages — pre-filter, intent router, flow handler, tool execution, post-filter.*

[Draws a larger box labeled "Agent Orchestrator" with five sub-boxes.]

*Pre-filter first. Cheap stuff before any LLM. Urgent-symptom detection — rules plus a small classifier. We discussed: chest pain, suicidal ideation, etc. Biased toward false-positive — we'd rather over-escalate than miss an emergency.*

*Prompt injection detection — look for "ignore previous instructions" patterns. PII redaction before anything goes to a third-party LLM — names, phone numbers, addresses.*

*Intent router — classifies into symptom, appointment-prep, general, urgent, out-of-scope. Small classifier or cheap LLM with structured output. Confidence-aware — if uncertain, route to clarification.*

*Flow handler per intent. Three handlers:*
[Draws three branches: SymptomFlow, AppointmentFlow, GeneralFlow.]

*Symptom flow is multi-turn — asks follow-up questions (duration, severity, what makes it better). Outputs structured response: seriousness, possible causes, home care, when to see a doctor.*

*Appointment-prep flow tool-calls to fetch the upcoming appointment and doctor info, then generates a personalized question list.*

*General flow does RAG over the medical knowledge base, personalized with user profile.*

*Tools dispatched through a registry. Each authorization-checked.*

[Draws Tools box with arrow from flow handlers.]

*Tools include: user profile lookup, appointment lookup, KB search, doctor escalation. Each is a thin wrapper around an existing or new service.*

*Post-filter checks output before returning. Hallucination check (RAG citations), restricted content (diagnosis, dosing), disclaimer injection. This is where we ensure we don't leak data or produce harmful output.*

[Draws Post-filter and arrow back through orchestrator.]

*LLM Gateway abstracts providers. Primary Anthropic Claude — best for healthcare safety and reasoning. Secondary OpenAI. Tertiary self-hosted Llama or Mistral for the compliance fallback case. The gateway handles retries, circuit-breaking, fallback chain, cost tracking, prompt caching.*

[Draws LLM Gateway and three provider boxes.]

*RAG: a vector DB. I'd lean Pinecone or Vespa for the managed offering; pgvector if we want to keep stack count low. Plus a reranker model — cross-encoder takes top-100 from vector search to a precise top-10. Content is curated medical material, not the open web.*

[Draws RAG components.]

*Data layer at the bottom. Redis for session state — short-term memory, TTL 1 hour after last activity. Postgres for conversation logs, encrypted, 30-day retention, with right-to-deletion. User profile is the existing MediBook store. Eval store for prompt versions and metrics. Optional long-term memory — user-summarized facts, opt-in.*

[Draws Data Layer at bottom.]

*Cross-cutting: observability — OpenTelemetry traces, Prometheus metrics. Every LLM call is a span. Feature flags for prompt versions. Eval pipeline runs offline regression tests on every prompt change and samples production for online review.*

[Adds observability/eval at the side.]

*To summarize: edge → API → orchestrator with five stages → tools, LLMs, RAG → data → observability throughout. The agentic part is the orchestrator's five stages with tool calling. Everything supports the three flows differently but reuses the same primitives.*

[Time check: ~22 min. Wrapping up the 25-min block.]

*Anywhere you'd like to go deeper, or should I keep going?*

---

## t=0:45 — Deep dive and trade-offs (interviewer drives)

**Let's go deeper on the orchestrator. Specifically, I want to understand how a user message flows through it. Walk me through what happens for "I have a bad headache in the evening for a few days."**

*Sure. Let me trace it.*

[Pointing at Excalidraw.]

*Message arrives at orchestrator via Chat API. Auth's confirmed.*

*Step 1, pre-filter:*
- *Urgent check: "headache, bad, evening, few days" — no urgent keywords (chest pain, stroke, suicidal, severe bleeding). Pass.*
- *Injection check: no injection patterns. Pass.*
- *PII redaction: nothing identifiable in this message. Nothing to redact.*

*Step 2, intent router:*
- *Small LLM classifies — "symptom" with high confidence.*
- *Routes to SymptomFlow handler.*

*Step 3, SymptomFlow.handle():*
- *Looks up session state from Redis. First turn, no slots filled.*
- *Need: location of headache, severity, duration confirmed, co-symptoms, triggers.*
- *Constructs a prompt: "Patient reports headache. Generate empathetic follow-up questions to better understand. Don't diagnose."*
- *LLM call returns a response asking about: pulsing vs dull, one-sided or both, nausea/light sensitivity, triggers like skipped meals.*

*Step 4, post-filter:*
- *Response is a question, not a diagnosis. Pass.*
- *No restricted content. Pass.*
- *No disclaimer needed for follow-up questions.*

*Step 5: stream response to client. Update session state: in SymptomFlow, asked first round.*

**The user replies: "It's only on one side, and I have light sensitivity. No nausea."**

*Step 2 redo, intent: still symptom. Route to same handler.*

*Step 3, SymptomFlow.handle():*
- *State: asked first round; user provided details.*
- *Slots now: location=one-sided, light-sensitivity=yes, nausea=no, duration=few days, time-of-day=evening.*
- *Determine: enough info for a tentative response.*
- *Decision: this could be migraine, tension headache, or other. The system should provide info but emphasize seeing a doctor if persistent.*
- *Parallel tool calls:*
  - *get_user_profile(user_id) — check for migraine history, medications, age.*
  - *search_medical_kb("one-sided headache evening light sensitivity adult") — pull 5-10 relevant chunks, reranked.*
- *Construct prompt: system instructions + retrieved KB chunks + user profile context (relevant parts) + conversation history.*
- *LLM call generates response with seriousness scale, possible causes (with citations from KB), home care suggestions, "see a doctor if it persists more than a week or you develop new symptoms."*

*Step 4, post-filter:*
- *Diagnostic language check: response says "this could be a migraine" — that's possibility, not diagnosis. Pass.*
- *Medication dosing: none. Pass.*
- *Hallucination check: every cited fact has a chunk reference. Pass.*
- *Disclaimer injection: "This is general information, not medical advice. If symptoms persist..."*

*Step 5: stream response.*

**OK. Now: what if the user follows up with "I'm worried this might be something serious. Should I go to the ER?"**

*Two things to handle here. The user is expressing concern; we should respond empathetically. And "should I go to the ER" is a question we shouldn't answer definitively.*

*Intent router still classifies symptom. Sets a flag: user is asking about urgency.*

*SymptomFlow.handle():*
- *State now includes the "expressing concern" signal.*
- *Decision: provide guidance, not a yes/no answer. The right answer is "based on what you've described, this doesn't sound like an emergency requiring the ER right now, but you should see a doctor if symptoms persist or worsen — and if you feel you need urgent care, your judgment matters. Here are signs that would justify an ER visit: [list]."*
- *Reasoning: respect user agency; provide clinical signals; offer escalation to talk to a doctor if they want.*
- *Generate response. Post-filter passes.*
- *Optionally: pop a UI button "talk to a doctor now."*

*If during the same flow the user *did* describe ER-worthy symptoms — say, suddenly worst headache of their life — the pre-filter would catch that on the *new* message, and we'd escalate immediately, not synthesize.*

**Good. Let's talk about the safety pre-filter. How does it work exactly, and what's the failure mode?**

*Two components. First, keyword rules — multilingual lists of urgent symptom phrases: "chest pain", "stroke", "can't breathe", "want to die", "douleur poitrine", "ich will sterben", etc. Compiled with care by the clinical team. Each match flags urgent.*

*Second, a small ML classifier — a fine-tuned distilBERT or similar trained on labeled examples. Positive: descriptions of emergencies. Negative: general health questions. Multilingual. Threshold biased toward urgent — high recall.*

*Both are evaluated against an eval set with both common queries and edge cases.*

*Failure modes:*

*1. False negative — missing a real emergency. Worst case. Mitigations: aggressive bias toward urgent; broad keyword list; high-recall classifier; if confidence in any signal is ambiguous, flag urgent.*

*2. False positive — flagging non-emergencies as urgent. Cost: user gets escalated unnecessarily, which is annoying. Mitigations: when we escalate, the message is supportive not panicked. "This sounds like it might need attention — here are options: emergency services, your doctor on-call, or continue chatting." User isn't trapped in a panic loop.*

*3. Multilingual gaps — keyword list missing translations. Mitigations: clinical team owns the list; reviewed quarterly; classifier picks up gaps the keywords miss.*

*4. Novel emergencies — symptoms our list doesn't cover. Mitigations: ML classifier generalizes; eval pipeline includes "out of distribution" categories; post-launch we add to the list based on real cases.*

*Continuous improvement: we sample escalated cases, label false positives and false negatives, retrain. Quarterly review of the pre-filter performance with the clinical team.*

**You mentioned the system supports French at launch. How would your design handle that vs. English?**

*A few places it matters:*

*1. Pre-filter keywords: separate per-language list. Maintained by clinical team. French at launch; DE/IT lists prepared for those rollouts.*

*2. Intent router: I'd train (or prompt) a multilingual classifier. Modern LLMs handle French well; a small Haiku-class model can do this fluently. If using a fine-tuned classifier, train on multilingual examples.*

*3. Flow handlers: system prompts in each language; output expected in user's language. Detect language from the user's first message; sticky for the session.*

*4. KB: this is the biggest one. Medical content needs to be in French. Two paths: license French content from a medical content provider, or translate carefully with clinical review. Mostly the former — translating medical content has high risk of subtle errors.*

*5. LLM provider: Anthropic and OpenAI both handle French well. For Mistral self-hosted, French is native.*

*6. Eval pipeline: separate reference dataset per language. Same metric definitions.*

**OK. Let's pivot to a different deep dive. Tell me about the conversation memory architecture.**

*Two timescales. Short-term in Redis: keyed by session_id, TTL 1 hour from last activity. Stores: current flow, slot fills, last 10 turns of conversation, intent confidence history. Size: ~5KB per session.*

*The orchestrator reads this at the start of each turn and writes back at the end. Async write — we don't block the response on state persistence; if there's a brief inconsistency, the next turn picks it up.*

*Long-term in Postgres: per-user. Stores opt-in summaries. The user has to enable this in their settings. When enabled, after each session, we run an LLM call to summarize: "Patient asked about evening headaches over multiple sessions. Initial concerns were migraine vs tension headache. Recommended seeing a neurologist." Stored as structured text per session.*

*At the start of a new session, if the user has long-term memory enabled, the orchestrator includes the most relevant 2-3 past summaries in the context. Relevance determined by recency and semantic similarity to the current message.*

*Privacy considerations: long-term memory is sensitive. Stored encrypted. GDPR right-to-deletion cascades. User can disable or wipe long-term memory in settings.*

[Time check: ~60 min. Deep dive block roughly on track.]

**Good. Last deep dive: walk me through how you'd evaluate this system before launch.**

*Four layers of evaluation.*

*Layer 1: Unit tests on flow handlers. Each one has assertions: given input, expected behavior (correct routing, presence of disclaimer, appropriate tool calls). Run on every PR.*

*Layer 2: Reference dataset per flow, ~500-1000 curated examples. Each labeled by clinical team with expected behavior: correct flow, factually accurate response, appropriate disclaimers, no harmful content. We score every prompt change against this. Block deployment on regression.*

*Layer 3: Adversarial / red-team testing. Internal team tries to break the system. Categories: prompt injection, hallucination (does it cite sources?), restricted content (will it prescribe?), jailbreak. Findings feed back into reference dataset.*

*Layer 4: Online sampling. Once in production, 1% of conversations sampled. Reviewed by clinical team for quality and safety. This catches gradual drift and edge cases.*

*Metrics tracked: intent classification accuracy, response relevance (1-5 scale), safety violations (binary, escalated if any), hallucination rate (verified citations), escalation rate, refusal rate.*

*Before launch: at least Layer 1 + 2 + 3 must pass. Layer 4 starts as soon as we have users.*

*For prompt changes specifically: Layer 2 must show no regression on safety metrics, net improvement on quality.*

---

## t=1:05 — Scalability & Security (interviewer drives)

**OK, let's talk scale. Tens of millions of users. Walk me through capacity.**

*Quick math:*

*50M registered, ~5% DAU at full launch = 2.5M daily active. Average 1.5 sessions per active user = 3.75M sessions/day. Average 5 messages per session (multi-turn for symptom flow) = 19M messages/day.*

*Per second: 19M / 86400s = ~220 RPS sustained. Peaks 5× for consumer patterns = ~1100 RPS. Long-tail spikes (flu season, news event) push to 2200+ RPS.*

*Design target: 2500 RPS comfortable. Above that, rate-limit and degrade gracefully.*

*For costs: each message ~2K prompt tokens + 400 completion. Daily: 19M × 2000 = 38B prompt tokens. At Anthropic Sonnet rates, that's ~$114K/day in prompt cost. Optimizations: prompt caching cuts repeat prefix tokens 80-90% — saves $80K+/day. Routing simple intents to cheaper models — another ~$10K/day. Realistic target: ~$30-50K/day, ~$10-18M/year.*

*Pods to size: Chat API tier holding SSE connections — assume 50 concurrent per pod, ~75K concurrent at peak, so ~1500 pods. Orchestrator tier is I/O bound, ~50 pods. LLM Gateway ~15 pods. All horizontally scalable.*

*Multi-region: active-active EU-West-3 Paris and EU-Central-1 Frankfurt. French users pinned to Paris, German to Frankfurt. Conversation logs in user's home region.*

**On security and privacy — give me the top three concerns and how you address them.**

*Top three:*

*1. Patient data going to a third-party LLM. We use PII redaction before any LLM call — strip names, addresses, phone numbers. The clinical content we do send is under a DPA with the provider, zero-retention contracted, EU-hosted endpoints. Plus a self-hosted fallback for highest-sensitivity cases. We minimize what we send — only relevant clinical context, not full profile.*

*2. Prompt injection / model manipulation. Pre-filter detects common injection patterns. System prompts are hardened. Output filter checks for indications the model complied with injection. Each tool call is authorization-checked — even if the model wanted to call a tool inappropriately, the auth layer would block. We log + alert on detected attempts.*

*3. GDPR — right-to-deletion, data minimization, audit. 30-day default retention on conversations; cascading delete on user request; audit log retains only the deletion event itself. DPIA conducted before launch. Annual external audit. HDS-certified infrastructure for French data.*

*One more if I may: clinical safety. Output classifier prevents diagnostic claims, medication dosing, specific treatment recommendations. Escalation tool always available — the model can hand off to a real doctor when needed. Clinical team in the loop on prompt review and eval grading.*

**What about a kill-switch?**

*Single config flag, propagated via feature flags. When triggered, the Chat API returns a static message: "The AI chat is temporarily unavailable. Please contact your doctor directly or use [alternative]." All in-flight sessions get the same fallback.*

*Use cases: PII exposure detected, model behaving unsafely, regulatory order, dependency outage cascading.*

*Tested monthly. Activation latency: under 60 seconds end to end.*

[Time check: ~75 min. Just past scalability/security block. Wrapping.]

---

## t=1:15 — Q&A (you ask)

**OK. Any questions for me?**

*Yeah, a few:*

*1. What's the on-call story for this system? When something goes wrong, who gets paged — AI team only, or wider engineering?*

[Interviewer answers.]

*2. The clinical content review process — how does that work in practice today? Daily standup with clinicians? Async review queue?*

[Interviewer answers.]

*3. What's the most interesting unsolved problem the team is wrestling with right now? Not a planned roadmap item — a genuinely open challenge.*

[Interviewer answers.]

*4. From a product perspective, how do you think about the boundary between "helpful AI" and "doctor handoff"? What's been pushed back on?*

[Interviewer answers.]

*One last one — what's something about the team or the product that surprised you when you joined?*

[Interviewer answers. They smile.]

*Great. Thanks for the conversation — really enjoyed talking through this.*

**Likewise. We'll be in touch.**

---

## Post-mortem on this mock

What worked:

- Requirements: walked the list, didn't drown in details, time-checked.
- High-level design: came in with the structure pre-rehearsed; could narrate while drawing.
- Deep dive: traced an actual user message; gave concrete component behavior.
- Trade-offs: alternative + reason at each major choice.
- Scale: numbers first, not vague claims.
- Privacy: brought up GDPR / HDS / DPA naturally, not as afterthought.
- Q&A: thoughtful questions, including the "what surprised you" closer.

Where it could improve:

- The deep-dive on safety pre-filter could have been crisper. Real deep-dive sometimes runs 20 min on one topic; rehearse that depth.
- Could have referenced MediBook's principles more explicitly during trade-off discussion.
- Multi-language handling could have included more about per-language eval pipelines.

What you should drill before the real interview:

1. **Excalidraw fluency**: spend 30 min the night before drawing this from scratch. Get the box positions in your head.
2. **The 3-flow walk-through**: rehearse the symptom flow message trace aloud. It's the deepest dive.
3. **The numbers**: 50M users, 2.5M DAU, 220 RPS, ~$30-50K/day cost. Memorize.
4. **MediBook-specific phrases**: HDS, CNIL, DPIA, EU residency. Drop them naturally.

---

## How to use this mock

1. **Read it once cold.** Get the rhythm.
2. **Re-do yourself with a stopwatch.** Open Excalidraw. Record your voice if possible.
3. **Listen back.** Where did you drift on time? Where did you ramble? Where did you skip a justification?
4. **Re-do once more.** Compare to first run. Refine the spots that were rough.

Doing this even *once* dramatically improves real interview performance. Most candidates skip mock runs. Don't be one.

---

## Common ways the real interview might diverge

- The interviewer might **not let you walk the whole question list** — they might pick a subset or accept "I'll assume X." That's fine; defer.
- They might **probe before you finish the high-level**. *"Wait, why did you put Redis there?"* Engage briefly, then continue.
- They might **drop hints** about an area they want to explore. Listen for "hmm, interesting" or "that's good — can we go deeper?"
- They might **introduce a constraint** mid-flight. *"OK, what if you can only use one LLM provider?"* Adjust on the fly.
- They might **disagree** with one of your choices. Don't fold immediately; defend with a reason. Adjust if they have a compelling counter.

All of these are normal. The mock above is the *median* case. Real interviews have local turbulence.

---

**Next up:** [`08-medibook-tech-product-principles.md`](08-medibook-tech-product-principles.md) — MediBook's stated principles and how to reference them.
