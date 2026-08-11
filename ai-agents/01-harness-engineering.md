# Harness Engineering: The Discipline of Building Reliable Agent Systems

Harness engineering is now a named discipline (early 2026): the complete infrastructure wrapping an LLM to make it an agent — loop control, tool interface, context management, error recovery, guardrails, observability, cost control, and human escalation. It's the difference between a demo and a production system.

An analysis of **70 open-source LLM agent projects** shows 60% use the Agent Loop pattern (while/true with exit conditions), with the remainder split across event-driven, state-machine, graph/flow, and hybrid patterns.

---

## 1. Agent Loop Engineering

The loop is the heartbeat of every agent. Get it wrong and you get runaway token consumption, infinite retries, or silent failures.

### 1.1 Loop Patterns

| Pattern | How It Works | When to Use | Tradeoff |
|---------|-------------|-------------|----------|
| **While-loop with exit** | `while not done: think → act → observe` | Simple single-agent tasks | Easy to reason about; hard to parallelize |
| **State machine** | Explicit states + transitions, agent picks next state | Multi-phase workflows with clear stages | More control; more upfront design |
| **Event-driven** | Agent sleeps until external event fires | Monitoring, webhook-triggered workflows | Low cost when idle; harder to debug |
| **Graph/flow** | DAG of nodes, each node is an agent step | Complex branching logic (LangGraph) | Visual clarity; framework coupling |
| **Cron-triggered** | Wake → check → act → sleep on schedule | Periodic tasks, background monitoring | Simple; wastes cycles if nothing changed |

### 1.2 Three Production Loop Archetypes

Every production agent loop falls into one of three categories:

1. **Cron-triggered**: Wake on schedule, check condition, act if needed, sleep. Best for monitoring, periodic data processing, background maintenance.

2. **Hook-based**: Fire on external event (webhook, file change, message). Best for reactive workflows — PR review bots, alert responders, message handlers.

3. **Goal-based**: Run until a condition is met or a budget is exhausted. Best for open-ended tasks — research, code generation, multi-step problem solving.

### 1.3 Termination & Runaway Detection

Every loop needs all four of these caps. Missing any one is a production incident waiting to happen:

```
MAX_STEPS = 50          # hard cap on iterations
MAX_TOKENS = 500_000    # total token budget across all LLM calls
MAX_TIME = 300          # wall-clock seconds
MAX_COST = 5.00         # dollar cap
```

Beyond hard caps, implement **soft signals**:
- Detect loops: if the agent has taken the same action 3x with the same input, break
- Detect stalls: if the agent's last N responses are variations of "I'm thinking about this", escalate
- Detect drift: if the agent's actions are diverging from the original goal, pause for human review

Every loop needs a **"give up and tell a human" path**. An agent that fails silently is worse than one that fails loudly.

---

## 2. Context Window Management

**65% of agent failures in 2025** were attributed to context drift or memory loss during multi-step reasoning. This is the single most under-engineered part of most agent systems.

### 2.1 The Core Problem

An agent on a 10-step task accumulates tool outputs, reasoning traces, and conversation history. By step 7, the context window is full of step 2's irrelevant details. The agent "forgets" the original goal or hallucinates based on stale context.

### 2.2 Hierarchical Memory (Production Standard)

The dominant pattern in 2026:

```
┌─────────────────────────────────────────┐
│  HOT: Last 2-3 turns at full fidelity   │  ← Always in context
├─────────────────────────────────────────┤
│  WARM: Recent turns, summarized         │  ← Compressed but retrievable
├─────────────────────────────────────────┤
│  COLD: Older context, heavily compressed│  ← Key facts only
├─────────────────────────────────────────┤
│  FROZEN: External memory / vector store │  ← Retrieved on demand
└─────────────────────────────────────────┘
```

### 2.3 Compression Strategies

| Strategy | How | Compression Ratio | When |
|----------|-----|-------------------|------|
| **Anchored iterative summarization** | Summarize older turns, keep anchors (goals, decisions) | 5-10x | Default choice |
| **Subtask folding** (FoldAgent) | Fold context along subtask boundaries, not uniformly | 3-8x | Multi-phase tasks with clear subtask boundaries |
| **Selective eviction** | Drop tool outputs, keep reasoning and decisions | 2-5x | Tool-heavy workflows (search, code execution) |
| **Sliding window** | Fixed-size window over recent turns | 1x (just truncation) | Simple tasks, low stakes |

**FoldAgent** (arxiv 2512.22733) is the state of the art: it recognizes subtask boundaries and compresses completed subtasks into structured summaries, preserving cross-subtask dependencies. This beats uniform compression which can split a decision from its rationale.

### 2.4 Prompt Caching Economics

Prompt caching has changed the optimization calculus. With Claude Sonnet:
- Standard input: $3.00/M tokens
- Cache read: $0.30/M tokens (90% reduction)
- Cache write: $3.75/M tokens (25% premium, amortized over reads)

**Key insight**: The goal is no longer "minimize context size" but "maximize cache hit rate." A longer system prompt that stays identical across calls is cheaper than a shorter one that changes every call. Structure prompts so the static portion (system prompt, tool definitions, few-shot examples) comes first and the dynamic portion (conversation history) comes last.

### 2.5 Unified Memory Systems

The next frontier: Letta, Mem0, and Cognee combine context window management, retrieval, and compression into a single addressable memory layer. The agent doesn't manage its own context — the memory system does, exposing read/write/search primitives. Early but promising for long-running agents (hours/days).

---

## 3. Error Handling & Recovery

Agent errors compound: a failed tool call at step 3 doesn't just lose step 3 — it poisons the reasoning chain for steps 4-10. Harness-level error handling is fundamentally different from application-level error handling.

### 3.1 The Layered Approach (Production Consensus)

```
Layer 1: Exponential backoff     → Transient errors (rate limits, timeouts)
Layer 2: Circuit breakers        → Persistent failures (API down, model degraded)
Layer 3: Fallback models         → LLM unavailability (switch provider)
Layer 4: Human escalation        → Unrecoverable errors (unknown state)
```

### 3.2 Circuit Breakers on Output Quality

The critical insight most teams miss: put circuit breakers on **output quality**, not just HTTP status.

```
Track: consecutive validation failures (schema, content, safety)
Threshold: 3 consecutive failures → open circuit
Recovery: switch to fallback model, or pause for human review
Reset: after N successful validations, close circuit
```

Three consecutive outputs that fail schema validation means the model is confused, not that the API is down. Retrying the same model won't help — switch models or escalate.

### 3.3 Checkpoint/Resume

If an agent completed steps 1-7 of a 10-step workflow and fails at step 8, retrying from step 1 wastes compute and may produce different results for steps 1-7.

**Checkpoint design**:
- Store after each successful step: agent state, completed actions, accumulated context
- On resume: reload checkpoint, skip completed steps, continue from failure point
- Persistent storage: database or object store, not in-memory

**The idempotency constraint**: All tool calls must be idempotent so retries are safe. This is the single hardest constraint to enforce. Strategies:
- Idempotency keys on all external API calls
- Check-before-act patterns (verify state before modifying)
- Compensating transactions for non-idempotent operations

### 3.4 Dead Letter Patterns

When an agent fails unrecoverably, capture everything needed for human diagnosis:

```
Dead letter record:
├── Original input (full prompt/task)
├── Checkpoint data (state at failure)
├── Failed step (which action, which tool)
├── Error details (exception, model response)
├── Retry history (what was tried, what failed)
└── Context snapshot (what the agent "knew" at failure time)
```

---

## 4. Guardrails & Safety Rails

The shift from chatbots to agents changes the failure mode: a guardrail failure in a chatbot means a **bad response**; in an agent it means a **bad action** — data deleted, money transferred, email sent, code deployed. The blast radius is fundamentally different.

### 4.1 The Layered Guardrail Stack

Most production agents combine 2-3 guardrail tools in layers:

```
INPUT                          OUTPUT
  │                              ▲
  ▼                              │
┌──────────────────┐    ┌──────────────────┐
│ Input Validation │    │ Output Filtering │
│ - PII detection  │    │ - Schema check   │
│ - Jailbreak det. │    │ - Content filter │
│ - Scope check    │    │ - PII scrubbing  │
└────────┬─────────┘    └────────▲─────────┘
         │                       │
         ▼                       │
┌──────────────────────────────────────────┐
│           Action Allowlisting            │
│  - Read-only actions: auto-approve       │
│  - Reversible actions: log + execute     │
│  - External actions: require approval    │
│  - Destructive actions: block or escalate│
└──────────────────────────────────────────┘
```

### 4.2 Guardrail Tools Comparison

| Tool | Approach | Sweet Spot | Tradeoff |
|------|----------|------------|----------|
| **NeMo Guardrails** (NVIDIA) | Colang DSL, 6 guardrail types, proxy microservice | Enterprise with complex policy requirements | Powerful but heavy; learning curve for Colang |
| **Guardrails AI** | Pydantic-based output validation, RAIL specs | Structured output validation | Great for schema enforcement; less for content policy |
| **LangChain built-in** | PII detection + middleware hooks | LangChain ecosystem users | Lightweight; limited standalone capability |
| **Anthropic Constitutional AI** | Model-level safety training | Claude-based agents | Built-in; can't customize per-deployment |

### 4.3 The Four-Tier Risk Model

Classify every tool/action your agent can take:

| Tier | Risk Level | Example | Policy |
|------|-----------|---------|--------|
| **T1** | Read-only | Search, file read, API query | Auto-approve, log |
| **T2** | Reversible | Create draft, stage file, write to scratch | Auto-approve, log, enable undo |
| **T3** | External | Send email, post to Slack, create PR | Require approval or confidence threshold |
| **T4** | Irreversible/high-risk | Delete data, deploy to prod, transfer money | Mandatory human approval, dual-confirm |

---

## 5. Human-in-the-Loop Patterns

### 5.1 The Five Production Patterns

| Pattern | Mechanism | When | Latency Impact |
|---------|-----------|------|----------------|
| **Approval Gate** | Block until human approves | High-risk actions (T3/T4) | High — agent waits |
| **Escalation Ladder** | Route to progressively higher authority | Uncertain or complex decisions | Medium — tiered delays |
| **Confidence-Based Routing** | Autonomous above threshold, escalate below | Variable-difficulty tasks | Low on easy tasks |
| **Collaborative Drafting** | Agent proposes, human edits | Creative/sensitive content | Medium — human editing time |
| **Audit Trail + Lazy Review** | Agent acts, human reviews async | Low-risk bulk operations | None — post-hoc review |

### 5.2 The Confidence Calibration Problem

Critical quantitative insight: if each agent in a three-step chain is off by ~15 percentage points in confidence calibration, a claimed 90% per-step confidence implies only **~42% probability all three steps are correct**:

```
Actual per-step accuracy: 90% - 15% = 75%
Three-step chain: 0.75 × 0.75 × 0.75 = 0.42 (42%)
```

This is the case for gates. Don't trust raw model confidence scores — calibrate them against ground truth before using them for routing decisions.

### 5.3 Implementation Challenge: Durable Interruption

Synchronous approval gates collide with real infrastructure constraints:
- Gateway timeouts (30-60s)
- Token expiry
- WebSocket disconnections
- Process restarts

**The pattern that survives**: durable state-managed interruption with idempotency keys. Store the agent state, release the compute, notify the human. When approval arrives, reload state and resume. This is effectively checkpoint/resume (Section 3.3) triggered by a human decision rather than an error.

---

## 6. Cost & Latency Engineering

Inference consumes **>85% of enterprise AI budgets** (Anthropic 2026 data). A single agent task consumes 50K-500K tokens, 3-10x more LLM calls than chatbots. This is the staff-level problem: you own the bill.

### 6.1 Optimization Levers (Ranked by Impact)

| Lever | Savings | How | Tools |
|-------|---------|-----|-------|
| **Model routing** | ~60% | Route 70% of requests to cheaper models | LiteLLM, OpenRouter, Cloudflare AI Gateway, Kong AI Gateway, Bifrost |
| **Prompt caching** | 40-90% on input tokens | Structure prompts for cache hits | Built-in (Claude, GPT) |
| **Context optimization** | 30-60% | Summarize, prune, compress old context | Custom or Letta/Mem0 |
| **Token budgeting** | Prevents runaways | Per-request and per-session caps | Custom middleware |

Combined optimizations yield **60-80% total cost reduction** vs. naive implementation.

### 6.2 Model Routing in Practice

Not every agent step needs a frontier model. The routing decision:

```
Step classification:
├── Simple extraction/formatting → Haiku-class ($0.25-1/M tokens)
├── Standard reasoning/tool use  → Sonnet-class ($3-5/M tokens)
├── Complex planning/analysis    → Opus-class ($15-75/M tokens)
└── Safety-critical decisions    → Always frontier + verification
```

Production routing gateways evaluate the step complexity (often via a cheap classifier) and route to the appropriate model tier. The key metric is **cost per successful task completion**, not cost per token.

### 6.3 Token Budget Management

```
Budget allocation for a 500K-token task:
├── Planning phase:      50K  (10%) — use frontier model
├── Execution phase:    350K  (70%) — use mid-tier model
├── Verification phase:  50K  (10%) — use frontier model
└── Reserve:             50K  (10%) — for retries and errors
```

Track `budget.spent()` continuously. When remaining budget drops below the reserve, stop starting new steps and summarize what's done vs. what's left.

---

## 7. Observability

You can't debug what you can't see. Agent observability is fundamentally harder than application observability because the "code path" is non-deterministic — the same input produces different execution traces.

### 7.1 What to Trace

```
Agent trace structure:
├── Task (top-level goal)
│   ├── Step 1: Planning
│   │   ├── LLM call (model, tokens, latency, cost)
│   │   ├── Reasoning trace (chain of thought)
│   │   └── Decision (what to do next)
│   ├── Step 2: Tool call
│   │   ├── Tool name, input, output
│   │   ├── Latency, success/failure
│   │   └── Side effects (what changed)
│   ├── Step 3: Reasoning
│   │   ├── LLM call details
│   │   └── Context window state (% full, what was evicted)
│   └── ... 
├── Total: tokens, cost, latency, steps
├── Outcome: success/failure, quality score
└── Anomalies: retries, fallbacks, escalations
```

### 7.2 Platform Comparison (2026)

| Platform | Best For | Key Feature | Pricing Model |
|----------|----------|-------------|---------------|
| **LangSmith** | LangChain/LangGraph users | Node-by-node state diffs, Sandboxes (March 2026) | Per-trace |
| **Braintrust** | CI/CD-gated deployment | Eval-gated deploys, 1M free spans/month | Per-eval |
| **Arize Phoenix** | OpenTelemetry shops | OTel-native, open-source, drift detection | Self-host free |
| **Langfuse** | Self-hosted requirements | Open-source, full self-host option | Self-host free |
| **Laminar** | Multi-framework | Framework-agnostic tracing | Per-trace |

Most teams pair an agent-specific platform with broader infrastructure observability (Datadog, Honeycomb, New Relic) for the full picture.

### 7.3 Key Metrics to Dashboard

- **Task success rate**: % of tasks completed correctly (primary metric)
- **Steps per task**: distribution, trending (are agents getting more efficient?)
- **Cost per task**: total tokens × price, broken down by model tier
- **Latency per step**: where is time spent? (LLM inference vs. tool execution)
- **Fallback rate**: how often does the circuit breaker fire?
- **Human escalation rate**: how often does the agent give up?

---

## 8. Testing Non-Deterministic Agent Systems

Agents chain randomness: if each of 10-20 tool calls has temperature-based variance, small step-3 differences cascade into wildly different step-7 decisions. Same config, same input → different trajectories.

### 8.1 Three Eval Categories (2025 Consensus)

| Category | How | When | Reliability |
|----------|-----|------|-------------|
| **Deterministic** | Exact match, JSON schema checks, regex | Structured outputs, tool call format | High — repeatable |
| **Rubric-based** | LLM-as-judge or human graders against explicit rubrics | Quality assessment, reasoning evaluation | Medium — calibrate judges |
| **Composite** | Multi-metric scoring (accuracy + efficiency + safety) | End-to-end system evaluation | Varies — depends on metric weights |

### 8.2 The LLM-as-Judge Problem

LLM-as-judge outputs are themselves non-deterministic. The frontier approaches:

- **Analytic rubrics**: Break evaluation into specific dimensions with explicit scoring criteria. "Is the answer correct?" → "Does the answer contain the exact entity name? (0/1), Is the relationship direction correct? (0/1), Is the time period accurate? (0/1)"
- **Calibration-based bias correction**: Measure judge sensitivity and specificity against ground truth, compute confidence intervals
- **Agent-as-Judge**: Use a full agentic system (with tool access) to evaluate entire reasoning trajectories, not just final outputs. The judge agent can re-run tools to verify claims.

### 8.3 Testing Strategy for Production Agents

```
Test pyramid for agents:
                    ┌─────────┐
                    │ End-to- │
                    │  end    │  ← Few, expensive, non-deterministic
                    │  evals  │    Run on representative task suite
                   ┌┴─────────┴┐
                   │ Trajectory │  ← Golden path tests
                   │   tests    │    Assert key steps happen (not exact sequence)
                  ┌┴────────────┴┐
                  │  Component   │  ← Deterministic unit tests
                  │   tests      │    Tool calls, parsing, schema validation
                 ┌┴──────────────┴┐
                 │  Prompt tests   │  ← Assert prompt changes don't regress
                 │  (regression)   │    Run suite, compare scores
                 └────────────────┘
```

**Golden trajectory tests**: Don't assert the exact sequence of steps. Assert that key checkpoints are hit:
- "The agent called the search tool at least once"
- "The agent's final answer contains entity X"
- "The agent did NOT call the delete tool"

**Stable metrics require many samples**: Run the same test 10-30 times, report mean and variance. A test that passes 7/10 times is a 70% success rate, not a flaky test.

---

## 9. Prompt Engineering for Agents

Agent prompts are qualitatively different from chat prompts. You're programming behavior, not requesting a response.

### 9.1 System Prompt Structure

```
System prompt anatomy:
├── Identity & role          (who the agent is, what it does)
├── Capabilities & tools     (what tools are available, when to use each)
├── Constraints & boundaries (what NOT to do, hard limits)
├── Output format            (how to structure responses/actions)
├── Error handling           (what to do when things go wrong)
└── Examples                 (few-shot demonstrations of correct behavior)
```

### 9.2 Tool Description Quality

Tool descriptions are the most under-invested part of agent prompts. The model selects tools based on descriptions — a vague description means wrong tool selection.

**Bad**: `search(query) - Search for information`
**Good**: `search(query: str) - Search the company knowledge base for internal documents. Use when the user asks about company policies, procedures, or internal data. Do NOT use for general web searches — use web_search() instead. Returns top 5 results with title, snippet, and URL.`

Include:
- **When to use** (positive guidance)
- **When NOT to use** (negative guidance, distinguish from similar tools)
- **What it returns** (so the agent knows what to expect)
- **Parameter constraints** (max query length, required format)

### 9.3 Few-Shot Examples in Agent Context

Few-shot examples for agents should demonstrate **reasoning patterns**, not just input-output pairs:

```
Example: User asks "What's our Q3 revenue?"
Thought: This requires internal financial data. I should search the knowledge base.
Action: search("Q3 2026 revenue report")
Observation: [Found: Q3 Revenue Summary - $12.4M, up 15% YoY]
Thought: I found the answer. Let me present it clearly.
Response: Our Q3 2026 revenue was $12.4M, representing 15% year-over-year growth.
```

This teaches the agent the reasoning pattern (classify question → select tool → interpret result → respond), not just the final answer.

---

## Summary: The Harness Engineering Checklist

For any production agent, verify each of these is addressed:

| Area | Table Stakes | Staff-Level |
|------|-------------|-------------|
| **Loop** | Step/token/time caps | Drift detection, loop detection, soft signals |
| **Context** | Sliding window or summarization | Hierarchical memory, cache-optimized prompt structure |
| **Errors** | Retries with backoff | Circuit breakers on output quality, checkpoint/resume |
| **Guardrails** | Input/output validation | Tiered risk model, action allowlisting |
| **HITL** | Approval gate for dangerous actions | Confidence-calibrated routing, durable interruption |
| **Cost** | Token budget caps | Model routing, cache hit optimization, cost-per-task tracking |
| **Observability** | Log LLM calls | Full trajectory tracing, anomaly detection, quality metrics |
| **Testing** | Basic end-to-end evals | Trajectory tests, statistical eval with confidence intervals |
| **Prompts** | Clear system prompt | Tool description quality, few-shot reasoning patterns |
