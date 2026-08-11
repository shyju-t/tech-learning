# 06 — Agentic Patterns

The brief explicitly says: *"the interview for this role will concentrate on agentic systems."*

This file is the agentic-pattern playbook. What is an "agent" vs a "chatbot"? Which patterns to surface during the interview? How to articulate them concretely for this specific prompt?

Heavy cross-reference to existing depth in [`../phone-assistant-interview/`](../phone-assistant-interview/) — especially file 03 (LLM orchestration), file 04 (dialog state), file 02 (async/streaming).

---

## What "agentic" actually means here

Not all systems with an LLM are agentic. The distinction:

| | Chatbot | Agentic system |
|--|---------|----------------|
| LLM role | Generates reply directly from prompt | Decides what to do; calls tools; reasons in steps |
| Tools | None (or token-pasting) | Yes; tool registry; structured calls |
| Multi-step | One LLM call → response | Multiple LLM calls + tool calls per user message |
| State | Conversation history at most | Explicit flow state, plus history |
| Adaptive | Same flow every time | Different paths based on context |
| Safety | Output filter at end | Layered (pre + during + post) |
| Self-correction | None | May retry / refine / escalate |

For the MediBook health-chat prompt, agentic patterns are *required*:
- Classify intent (decision).
- Retrieve relevant info (tool: RAG; tool: profile lookup).
- Sometimes ask follow-up questions (multi-step).
- Escalate when needed (decision + tool).
- Cite sources (structured output).

A "chatbot" answer that pipes user message → LLM → response misses the point.

---

## The 8 agentic patterns to surface

### Pattern 1: Intent routing

What it is: classify the user's request to dispatch to a specialized handler.

For this prompt: 3 main intents (symptom, appointment, general) + edge cases (urgent, out-of-scope, ambiguous).

Architecture:
```
user_msg → router (small LLM or classifier) → intent + confidence → dispatcher → flow_handler
```

Why agentic: the system makes a decision before producing a response. Different responses for different intents.

Why this prompt: each of the three intents has different optimal handling (different prompts, different tools, different output format).

Trade-off: an intent router can be wrong. Mitigations: confidence-aware routing, "did I get your intent right?" recovery, fallback to a generic flow.

### Pattern 2: Tool use

What it is: the model decides to call external functions to gather info or take actions.

For this prompt:
- `search_medical_kb(query)` — retrieve grounding context.
- `get_user_profile(user_id)` — personalization.
- `get_upcoming_appointments(user_id)` — appointment context.
- `escalate_to_doctor(user_id, summary)` — handoff action.

Architecture:
```
flow_handler → assemble_prompt(tools_schema) → LLM → tool_call(s) → execute → tool_results → LLM → final_response
```

Why agentic: the model isn't just generating text; it's deciding what info to gather, then synthesizing with that info.

Why this prompt: most useful answers require external context (medical content, user history). LLM alone can't produce good answers without retrieval.

For deeper coverage: [`../phone-assistant-interview/03-llm-orchestration-patterns.md`](../phone-assistant-interview/03-llm-orchestration-patterns.md).

### Pattern 3: Multi-turn state

What it is: explicit state tracking across multiple user messages within a conversation.

For this prompt: symptom flow especially. User says "I have a headache." Agent asks "How long? Where?". User answers. Agent asks more. Eventually agent synthesizes.

Architecture:
```
session_state = {
    "current_flow": "symptom",
    "slots_filled": {"duration": "3 days", "location": "frontal"},
    "slots_needed": ["severity", "triggers"],
    "turn_count": 4,
    "last_LLM_call_id": "..."
}
```

The handler reads state, decides what to ask next, updates state.

Why agentic: the system has a persistent goal across turns (gather enough info to give a useful response). Each turn moves toward the goal.

For deeper coverage: [`../phone-assistant-interview/04-dialog-state-management.md`](../phone-assistant-interview/04-dialog-state-management.md).

### Pattern 4: Reasoning / planning

What it is: the model decomposes a complex request into sub-steps.

For this prompt: appointment prep flow.
- User: "I have an appointment with my cardiologist next week."
- Agent (internal): "I need to (1) fetch the appointment, (2) check user's cardio-related conditions, (3) look up common cardiology consult topics, (4) personalize a list of questions."
- Calls each step.
- Synthesizes a personalized list.

Architecture options:
- **ReAct** (Reasoning + Acting): LLM emits thought → action → observation → loop.
- **Planning-first**: LLM produces a plan; then executes step-by-step.
- **Implicit**: LLM with tool-calling makes multi-call decisions naturally.

For this prompt, implicit tool-use is enough; you don't need explicit ReAct loops. But mentioning the pattern shows you know it.

### Pattern 5: Self-evaluation / self-correction

What it is: the system checks its own output and possibly retries.

For this prompt:
- Generate a response.
- Run a verifier model: "Does this response cite a source? Is it diagnostic? Is it safe?"
- If issues: retry with explicit correction, or escalate.

Architecture:
```
LLM_response → verifier → ok ? return : retry_with_critique
```

Cost: doubles or triples LLM calls. Benefit: catches problems before reaching users.

Use case: high-stakes flows (symptom assessment). For general low-stakes flows (recipe ideas), skip.

### Pattern 6: Escalation / handoff

What it is: the agent knows when to defer to a human.

For this prompt:
- Urgent symptoms → emergency response.
- Confused / repeated questions → human triage.
- Out-of-scope (administrative requests) → routing to appropriate non-AI flow.
- User explicit request → "Can I talk to a person?"

Architecture: escalation is a *tool* available to the agent. The agent decides when to call it.

```python
@tool
def escalate(reason: str, urgency: Literal["urgent", "standard", "convenience"], summary: str):
    """Hand off to a human. Use for urgent symptoms or when AI cannot help safely."""
    return route_to_human(reason, urgency, summary)
```

System prompt instructs: *"Always escalate when symptoms could be life-threatening, when you're uncertain about safety, or when the user requests a human."*

### Pattern 7: Memory architecture

What it is: separate short-term (session) and long-term (cross-session) memory.

For this prompt:
- **Short-term**: current conversation, slot fills, recent intents.
- **Long-term**: opted-in summaries (e.g., "user has migraine history per past conversations").

For long-term, two sub-patterns:
- **Summarization**: an LLM summarizes the conversation; summary stored as text.
- **Structured memory**: extract specific facts ("user has hypertension"); store in structured form.

For MediBook: explicit opt-in for long-term memory; default off. Privacy + GDPR consideration.

For deeper coverage: [`../phone-assistant-interview/04-dialog-state-management.md`](../phone-assistant-interview/04-dialog-state-management.md) covers memory patterns.

### Pattern 8: Eval-driven iteration

What it is: the system has a structured eval pipeline that drives prompt and tool improvements.

For this prompt:
- Reference dataset of (input, expected behavior).
- Each prompt change re-runs evals.
- Online sampling for grading by clinical team.
- Metrics feed back into improvements.

This isn't a runtime pattern; it's an architectural commitment. But for an interview, mention it. "Agentic systems require eval pipelines."

For deeper coverage: [`../phone-assistant-interview/06-testing-ai-systems.md`](../phone-assistant-interview/06-testing-ai-systems.md).

---

## How to surface these in the interview

You don't list all 8 patterns at once. Instead:

### During requirement gathering
Don't surface them; just gather info.

### During high-level design
Mention 2-3 in passing as you draw:
- "I'm splitting into an intent router and per-flow handlers — that's how we route different intents to specialized agents."
- "The flow handler calls tools — user profile, RAG, escalation. The agent decides which to use."

### During deep dive
This is where you go deep on whichever pattern the interviewer probes. Be ready with the 8 above.

### During the final wrap
Tie back: "The agentic part is what makes this more than a chatbot — explicit intent routing, tool use, state, safety, escalation."

---

## A concrete agent loop (the symptom flow example)

Walk through to make this concrete:

User: *"I have a bad headache in the evening for a few days."*

```
Step 1: Pre-filter
   - Urgent symptom check (chest pain? "kill myself"? severe bleeding?)
   - Result: not urgent. Pass.

Step 2: Intent router
   - LLM call with classification prompt.
   - Output: {"intent": "symptom", "confidence": 0.92}

Step 3: SymptomFlowHandler.handle(message, state)
   - Look up session state: this is turn 1, no slots filled.
   - Determine: need more info. What questions to ask?
   - LLM call with prompt: "User says 'bad headache evening few days'. What's the most useful follow-up?"
   - LLM responds: "I'd ask about specific symptoms (pulsing? sharp?), other co-symptoms, and prior history."
   - Generate follow-up message:
     "I'm sorry you're dealing with that. To better understand:
      - Is the headache on one side or both?
      - Have you noticed any nausea, light sensitivity, or vision changes?
      - Is there anything that seems to trigger it?"
   - Save state: in symptom flow, asked first set of questions.

User responds with follow-up info.

Step 3 (turn 2): SymptomFlowHandler.handle(message, state)
   - State: asked first round; user provided details.
   - LLM call: "Synthesize a response with seriousness assessment, possible causes, home care, when to see doctor."
   - Also: tool-call to KB for "evening headache causes adults".
   - LLM with retrieved context generates response.

Step 4: Post-filter
   - Diagnostic language? Trim.
   - Specific medication recs? Refuse.
   - Add disclaimer.

Step 5: Stream to user.
```

That's 2-3 LLM calls, 1 tool call, multi-turn state, decision-making. **That's an agent.**

A non-agentic version would be: user message → single LLM call → response. Faster, simpler, vastly less useful.

---

## Vocabulary to use during the interview

Use these terms; they signal agentic literacy:

- **Tool / function calling**
- **Tool registry / tool schema**
- **Intent routing / dispatching**
- **Slot filling**
- **State machine / FSM**
- **Multi-turn flow**
- **Memory hierarchy (short-term vs long-term)**
- **Self-correction / verifier model**
- **Escalation / human-in-the-loop**
- **Prompt assembly / prompt composition**
- **Context window management**
- **Output schema / structured outputs**
- **Eval pipeline / reference dataset**
- **Red-teaming**

Drop one in each meaningful section. *"I'm using a tool registry here so the orchestrator doesn't need to know about each tool's implementation."*

---

## Common interview probes on agentic design

### "How does your agent decide when to call a tool vs respond directly?"

Two approaches:
1. **Model-driven**: the LLM has access to tool schemas and decides when to call. Standard with modern providers' function calling.
2. **Flow-driven**: the flow handler decides; calls tools first, then LLM with results.

For this prompt: hybrid. Flow handlers always call certain tools (user profile, KB). Within the LLM call, the model can additionally call tools for clarification or escalation.

### "How do you handle a tool call that fails?"

- Retry once with exponential backoff (transient errors).
- If still fails: degrade — proceed without that tool's output.
- Inform the user if degradation affects quality: *"I couldn't pull your appointment info — is there a specific question about it?"*
- Log + alert if failure rate spikes.

### "How does your agent know when to stop multi-turn questioning?"

Three signals:
1. Slot completion: have we gathered enough required info?
2. User patience: have we asked too many turns? (After ~3-4 turns, give a tentative answer.)
3. Diminishing returns: each new question yielding less info.

The handler tracks state and applies these heuristics.

### "What if your intent router is wrong?"

Three layers of recovery:
1. **In-flow recovery**: each flow handler does a sanity check at the start. "This message doesn't seem to fit my flow. Let me check intent."
2. **User override**: explicit "did I get your intent right?" UX after first response.
3. **Confidence threshold**: if classifier confidence is low, ask the user to clarify directly.

### "How do you prevent the agent from getting stuck in a loop?"

- Max-turns guard (5 turns of follow-up → synthesize what we have).
- Repeat-question detection (asked same kind of question twice → stop and synthesize).
- LLM call limit per user message (e.g., 5 LLM calls → must produce response).
- Cost limit (running budget per session).

### "How do you measure agent quality beyond per-response metrics?"

Per-conversation:
- Did the conversation reach a satisfactory resolution? (escalation, full answer, user satisfaction)
- Number of turns to resolution.
- Tool calls per resolution.
- User return rate / re-engagement.

Per-flow:
- Aggregate satisfaction scores.
- Refusal / escalation rates.
- Specific safety events.

### "How would you build vs buy the agent framework?"

In 2026, you can use LangGraph, LangChain Agents, AutoGen, etc. For MediBook at this scale:

- **Build**: more control over privacy, performance, custom workflows.
- **Buy**: faster start; broader pattern coverage; community maintenance.

My pick: build the orchestrator core (we have specific privacy / clinical requirements); use libraries for utility (LLM client wrappers, schema parsing).

Mention LangGraph; it's the current leader for agent orchestration in 2026. MediBook likely uses something like it for the existing Phone Assistant.

---

## Anti-patterns (what NOT to surface)

### Anti-pattern: a single mega-prompt

> *"My prompt has 50K tokens of instructions and the LLM does everything."*

No. Decompose. Each step has its own prompt.

### Anti-pattern: relying on the LLM to be safe

> *"I'll just tell the LLM not to give bad medical advice."*

No. Layered safety: input filter, output filter, eval, red-team. System prompts are not security boundaries.

### Anti-pattern: state in the LLM's memory

> *"The LLM remembers the conversation."*

The LLM doesn't have memory. You give it conversation history as context. State lives outside the LLM, in your stores.

### Anti-pattern: no fallback for LLM failure

> *"What if the LLM is down? Then we have no service."*

No. Multi-provider fallback, degraded mode, graceful messages.

### Anti-pattern: synchronous everything

> *"Each user message blocks for 30 seconds while we wait for the LLM."*

No. Stream. Use SSE. First token <1s.

---

## Tying agentic patterns to MediBook's principles

MediBook emphasizes reliability + privacy + pragmatism (see [`08-medibook-tech-product-principles.md`](08-medibook-tech-product-principles.md)).

Map to agentic choices:
- **Reliability**: multi-provider fallback (pattern 2 ext); circuit breakers; degraded mode.
- **Privacy**: tool authorization checks; PII redaction; minimum context to LLM.
- **Pragmatism**: don't over-engineer; start with simple intent routing; add ReAct only if needed.

When you mention an agentic pattern, briefly tie back to a principle: *"I'd use tool authorization — fits MediBook's privacy stance, since clinical data access needs to be explicit and audited."*

---

## A 90-second elevator on "what makes this agentic"

If asked directly: *"What makes this an agentic system vs a chatbot?"*

> *"Three things. First, intent routing: the system makes a decision per message — symptom flow vs appointment-prep vs general — and dispatches accordingly. Different intents get specialized handling, not the same prompt.*
>
> *Second, tool use: the system calls external services to gather context. RAG for medical knowledge, user profile lookup, appointment fetch, escalation to a human. The LLM doesn't just generate — it decides what info it needs and calls for it.*
>
> *Third, multi-turn state and self-direction. For symptom flow, the system might ask follow-up questions. It tracks what it knows, what it still needs. It decides when to synthesize and respond, when to ask more, and when to escalate.*
>
> *Plus safety, evaluation, escalation as architectural concerns rather than after-thoughts. That's the difference between a chatbot and an agent."*

That's a strong answer. 90 seconds, three concrete distinctions, all anchored to this specific prompt.

---

## Interview-ready checklist

- [ ] You can name the 8 agentic patterns.
- [ ] You can describe each in 30 seconds with this prompt's specifics.
- [ ] You use agentic vocabulary fluently.
- [ ] You can walk through one full agent loop (e.g., symptom flow).
- [ ] You can answer the 7 common probes on agentic design.
- [ ] You can articulate "agent vs chatbot" in 90 seconds.

---

**Next up:** [`07-mock-walkthrough.md`](07-mock-walkthrough.md) — full 90-min simulated session.
