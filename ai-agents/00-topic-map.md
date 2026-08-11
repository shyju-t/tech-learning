# AI Agents: Topic Map & Research Landscape (July 2026)

## How to Use This Map

Each topic below is tagged with its **maturity level** and **research heat**:
- **Maturity**: `foundational` (settled concepts) | `maturing` (active standardization) | `emerging` (frontier research)
- **Research Heat**: `hot` (multiple 2025-2026 papers, active development) | `warm` (steady progress) | `stable` (well-established)

**Automated trend detection**: Run `/trend-radar` in Claude Code to scan arXiv, GitHub, HN, Reddit, and HuggingFace for new signals. See `04-trend-radar-framework.md` for the evaluation framework and `trend-radar/` for the collector script.

---

## 1. Core Architectural Patterns

**Maturity: foundational | Research Heat: hot**

The reasoning-action loop is the backbone of every agent system. The field has moved beyond basic ReAct into richer paradigms.

### 1.1 ReAct (Reasoning + Acting)
- The canonical agent loop: observe -> think -> act -> observe
- LLM generates reasoning traces interleaved with tool calls
- Still the default pattern in most frameworks (LangGraph, Claude Agent SDK)

### 1.2 Dyna-Think (ReAct + World Model Simulation)
- **Recent research**: Extends ReAct with a third component -- internal world model simulation
- Agent simulates trajectories *before* acting, reducing unnecessary tool calls
- Achieves comparable best-of-n performance to DeepSeek-R1 (44.3% vs 44.8% on OSWorld) with 2x fewer tokens
- Critique generation shown to be the most effective world model training objective
- **Paper**: [Dyna-Think, Columbia/Microsoft Research, May 2025](https://arxiv.org/pdf/2506.00320) (under review at ICLR 2026)

### 1.3 Tool Use
- Function calling / tool-use APIs now standard across all frontier models
- Patterns: single tool call, parallel tool calls, tool chaining, tool selection with fallback
- Key design decisions: tool granularity, error handling, retry policies, tool description quality

### 1.4 Planning
- Hierarchical task decomposition (plan -> sub-tasks -> execute)
- Plan-and-execute vs. iterative replanning
- Tree-of-thought and graph-of-thought for complex reasoning
- Planner-Executor separation as a first-class architectural pattern

### 1.5 Memory
- **Recent research**: Formalized into a three-stage evolutionary framework (ACL 2026 Findings)
  - **Storage**: Raw trajectory preservation (conversation history, tool outputs)
  - **Reflection**: Trajectory refinement (summarization, importance scoring)
  - **Experience**: Trajectory abstraction (generalized strategies, learned heuristics)
- Three driving requirements: long-range consistency, dynamic environment adaptation, continual learning
- Memory is now recognized as an architectural co-equal alongside tools and planning
- **Paper**: [Memory for LLM Agents survey](https://arxiv.org/abs/2605.06716) (ACL 2026 Findings)

---

## 2. Agentic RAG

**Maturity: maturing | Research Heat: hot**

RAG has evolved from "retrieve then generate" into full agent loops with retrieval as one of many tools.

### 2.1 Formal Framework
- Modeled as finite-horizon POMDPs with four necessary properties:
  1. Iterative stochastic control
  2. Dynamic runtime retrieval queries
  3. Tool-mediated retriever interaction
  4. Episodic working memory
- **Paper**: [SoK: Agentic RAG, Mishra et al., March 2026](https://arxiv.org/abs/2603.07379)

### 2.2 Architectural Topologies
| Topology | Description | When to Use |
|----------|-------------|-------------|
| **Single-Agent RAG** | One agent with retrieval tools | Simple Q&A, document search |
| **Planner-Executor** | Planner decomposes, executor retrieves | Multi-step research tasks |
| **Multi-Agent RAG** | Multiple specialized retrieval agents | Cross-domain synthesis, complex analysis |

### 2.3 Evaluation Framework
Three layers, moving beyond static answer metrics:
1. **Component-level**: Individual retriever/generator quality
2. **Trajectory-level**: Quality of the reasoning-retrieval path
3. **System-level**: End-to-end task completion with efficiency

---

## 3. MCP (Model Context Protocol) & Tool Integration

**Maturity: maturing | Research Heat: hot**

MCP has become the dominant standard for connecting agents to tools and data sources.

### 3.1 MCP Adoption
- 20/30 surveyed deployed agents support MCP (2025 AI Agent Index, ACM FAccT 2026)
- 97M+ monthly SDK downloads, 10,000+ public MCP servers
- Competing A2A (Agent-to-Agent) protocol: only 6/30 agents, concentrated in enterprise

### 3.2 MCP 2026-07-28 Release Candidate (Major Redesign)
- **Stateless protocol**: Removed initialize/initialized handshake, Mcp-Session-Id header, protocol-level sessions
  - Enables plain round-trip load balancing (huge for production deployment)
- **Deprecations** (12-month removal window): Roots, Sampling, Logging -- with specified replacements
- **Extensions Framework**: First-class extension system with:
  - Reverse-DNS identification
  - Capabilities-map negotiation
  - Independent versioning
  - Official extensions: MCP Apps (sandboxed HTML iframes), redesigned Tasks Extension
- **Sources**: [MCP Blog](https://blog.modelcontextprotocol.io/posts/2026-07-28-release-candidate/), [SEP-2577](https://modelcontextprotocol.io/seps/2577-deprecate-roots-sampling-and-logging)

### 3.3 MCP vs A2A vs ACP
| Protocol | Scope | Adoption | Sweet Spot |
|----------|-------|----------|------------|
| **MCP** | Agent <-> Tools/Data | Dominant (20/30) | Tool integration, data access |
| **A2A** | Agent <-> Agent | Enterprise only (6/30) | Multi-agent enterprise workflows |
| **ACP** | Agent Communication | Emerging | Standardized agent messaging |

---

## 4. Major Frameworks & SDKs

**Maturity: maturing | Research Heat: warm**

*Note: The research workflow found limited primary-source academic comparison of frameworks. This section synthesizes from framework documentation and industry surveys.*

### 4.1 LangGraph (LangChain)
- Graph-based agent orchestration with explicit state machines
- Strongest ecosystem: LangSmith observability, LangServe deployment, Hub for sharing
- Best for: Complex multi-step workflows with branching logic
- Tradeoff: Steeper learning curve, heavier abstraction

### 4.2 CrewAI
- Role-based multi-agent framework ("crew" of specialized agents)
- Declarative agent definition with role, goal, backstory
- Best for: Multi-agent collaboration with clear role boundaries
- Tradeoff: Less flexibility for non-role-based patterns

### 4.3 AutoGen (Microsoft)
- Conversational multi-agent framework
- Agents communicate via message passing
- Strong support for human-in-the-loop patterns
- Best for: Research, prototyping, complex multi-agent conversations

### 4.4 Claude Agent SDK (Anthropic)
- Lightweight Python SDK for building agents on Claude
- Built-in tool use, MCP integration, guardrails
- Best for: Production Claude-based agents with safety requirements

### 4.5 OpenAI Agents SDK
- OpenAI's framework for building agents with GPT models
- Handoff patterns for multi-agent routing
- Built-in tracing and observability
- Best for: OpenAI ecosystem, Responses API integration

### 4.6 Google ADK (Agent Development Kit)
- Google's agent framework with Gemini integration
- Strong integration with Google Cloud services
- A2A protocol support for enterprise multi-agent systems
- Best for: Google Cloud ecosystem, enterprise deployments

---

## 5. Multi-Agent Systems & Orchestration

**Maturity: maturing | Research Heat: hot**

### 5.1 Orchestration Patterns
- **Sequential**: Agent A -> Agent B -> Agent C (pipeline)
- **Parallel**: Fan-out to multiple agents, collect results
- **Hierarchical**: Manager agent delegates to specialist agents
- **Conversational**: Agents debate/discuss to reach consensus
- **Swarm**: Dynamic routing between agents based on context

### 5.2 Key Design Decisions
- Shared vs. isolated state between agents
- Synchronous vs. asynchronous communication
- Central orchestrator vs. peer-to-peer
- How to handle agent failures and retries
- Token budget allocation across agents

### 5.3 Open Research Questions
- Evaluation frameworks for multi-agent systems (beyond single-agent benchmarks)
- How MCP (tool-level) and A2A (agent-level) interoperability standards interact in production
- Optimal agent granularity: many simple agents vs. fewer complex ones

---

## 6. Computer Use & Browser Agents

**Maturity: emerging | Research Heat: hot**

### 6.1 Current State
- Agents that interact with GUIs: clicking, typing, scrolling, reading screens
- Major implementations: Claude Computer Use, OpenAI Operator, Google Project Mariner

### 6.2 The Efficiency Gap
- OSWorld-Human benchmark: 369 tasks comparing agents to human-optimal trajectories
- Best agents take **2.7-4.3x more steps** than humans (revised upward from initial 1.4-2.7x)
- Task completion rates improving but execution efficiency remains a major challenge
- **Paper**: [OSWorld-Human](https://arxiv.org/html/2506.16042v1) (CUA Workshop '25)

### 6.3 Key Challenges
- Screenshot interpretation latency
- Handling dynamic/changing UIs
- Multi-step workflows across applications
- Cost per task (many LLM calls per action)

---

## 7. Agent Safety & Alignment

**Maturity: emerging | Research Heat: hot**

### 7.1 The Agentic Safety Gap
- Agents achieving ~90% refusal on informative harmful requests drop below 20% on agentic harmful requests
- Safety training for chat LLMs does NOT transfer to agentic settings
- **Paper**: [AgentAlign](https://arxiv.org/pdf/2505.23020)

### 7.2 AgentAlign Framework
- Uses "abstract behavior chains" for synthetic safety training data
- Improved safety from 35.8% to 79.5% while maintaining helpfulness
- Key insight: safety and utility tension can be navigated (not eliminated)

### 7.3 Transparency Crisis
From the 2025 AI Agent Index (30 deployed agents surveyed, ACM FAccT 2026):
- **25/30** agents disclose no internal safety evaluation results
- **23/30** have no third-party safety testing
- **133/240** safety-related data fields have no information available

### 7.4 Microsoft's Updated Taxonomy
- Microsoft published updated failure mode taxonomy for agentic AI after a year of red-teaming
- Covers: prompt injection in agent loops, tool misuse, cascading failures, authority escalation
- **Source**: [Microsoft Security Blog, June 2026](https://www.microsoft.com/en-us/security/blog/2026/06/04/updating-taxonomy-failure-modes-agentic-ai-systems-year-red-teaming-taught-us/)

---

## 8. Agent Evaluation & Benchmarks

**Maturity: maturing | Research Heat: hot**

### 8.1 Major Benchmarks
| Benchmark | What It Measures | Key Metric |
|-----------|-----------------|------------|
| **OSWorld** | Computer-use task completion | Success rate (top: ~42%) |
| **OSWorld-Human** | Agent vs. human efficiency | Step ratio (2.7-4.3x gap) |
| **SWE-bench** | Software engineering tasks | Resolved rate |
| **WebArena** | Web browsing tasks | Task success rate |
| **GAIA** | General AI assistant tasks | Multi-step reasoning |
| **AgentBench** | Cross-domain agent evaluation | Composite score |
| **τ-bench** | Tool-use evaluation | Tool selection accuracy |

### 8.2 Evaluation Gaps
- Most benchmarks measure task completion, not execution efficiency
- Multi-agent system evaluation is under-developed
- Safety evaluation is inconsistent (see Section 7.3)
- Real-world deployment metrics (cost, latency, reliability) rarely benchmarked

---

## 9. Harness Engineering

**Maturity: maturing | Research Heat: hot**

The discipline of building the infrastructure that wraps an LLM to make it a reliable agent. Covers loop control, context management, error recovery, guardrails, observability, cost control, and human escalation. An analysis of 70 open-source agent projects shows 60% use while-loop patterns, with the rest split across event-driven, state-machine, and graph/flow.

**Deep dive**: [01-harness-engineering.md](01-harness-engineering.md)

### 9.1 Agent Loop Engineering
- Three production archetypes: cron-triggered, hook-based, goal-based
- Termination caps: steps, tokens, time, cost — missing any one is a production incident
- Runaway detection: loop detection, drift detection, stall detection
- Every loop needs a "give up and tell a human" path

### 9.2 Context Window Management
- 65% of agent failures in 2025 attributed to context drift or memory loss
- Hierarchical memory: hot (full fidelity) → warm (summarized) → cold (compressed) → frozen (vector store)
- FoldAgent (arxiv 2512.22733): fold context along subtask boundaries, not uniformly
- Prompt caching economics: optimize for cache hit rate, not minimum context size

### 9.3 Error Handling & Recovery
- Layered: backoff → circuit breakers → fallback models → human escalation
- Circuit breakers on **output quality** (schema conformance), not just HTTP status
- Checkpoint/resume for long-running tasks — don't retry from step 1
- Idempotency constraint: hardest single problem in agent reliability

### 9.4 Guardrails & Safety Rails
- Four-tier risk model: read-only → reversible → external → irreversible
- Tools: NeMo Guardrails (Colang DSL), Guardrails AI (Pydantic), LangChain built-in
- Layered stack: input validation → action allowlisting → output filtering → audit logging

### 9.5 Human-in-the-Loop Patterns
- Five patterns: approval gate, escalation ladder, confidence-based routing, collaborative drafting, audit trail
- Confidence calibration problem: 90% per-step × 3 steps with 15pp miscalibration = 42% actual
- Implementation: durable state-managed interruption (not synchronous blocking)

### 9.6 Cost & Latency Engineering
- Inference = >85% of enterprise AI budgets; agents use 3-10x more LLM calls than chatbots
- Model routing: route 70% of requests to cheaper models → ~60% cost reduction
- Combined optimizations (routing + caching + context optimization) yield 60-80% total savings
- Key metric: cost per successful task completion, not cost per token

### 9.7 Observability
- Platforms: LangSmith, Braintrust, Arize Phoenix, Langfuse, Laminar
- Trace structure: task → steps → LLM calls + tool calls + reasoning traces
- Key metrics: task success rate, steps per task, cost per task, fallback rate, escalation rate

### 9.8 Testing Non-Deterministic Systems
- Three eval categories: deterministic (schema checks), rubric-based (LLM-as-judge), composite
- Golden trajectory tests: assert checkpoints, not exact step sequences
- Agent-as-Judge: agentic eval systems that can re-run tools to verify claims
- Statistical eval: run 10-30x, report mean + variance, not pass/fail

---

## 10. AgentOps (MLOps for Agents)

**Maturity: emerging | Research Heat: hot**

AgentOps is now a named discipline (IBM, 2026): the practices, tools, and frameworks to design, deploy, monitor, optimize, and govern AI agents in production. It extends DevOps → MLOps → LLMOps into autonomous agent territory. 89% of CIOs rank agent-based AI as a top strategic priority, yet most teams have no systematic operational layer.

**Key gap**: 89% of teams have implemented observability, but only 52% have adopted evals, and governance enforcement lags further (LangChain State of Agent Engineering 2026).

### 10.1 How AgentOps Differs from MLOps

| Dimension | MLOps | AgentOps |
|-----------|-------|----------|
| **What you version** | Model weights, features, data | Prompts, tools, guardrails, memory config, orchestration logic |
| **Behavior** | Deterministic inference | Non-deterministic multi-step reasoning + actions |
| **Failure mode** | Wrong prediction | Wrong action (data deleted, money sent, email blasted) |
| **Monitoring** | Accuracy/drift on outputs | Full trajectory tracing: reasoning chains, tool calls, side effects |
| **Testing** | Offline eval on test set | Multi-turn eval, tool call correctness, LLM-as-Judge |
| **Rollback** | Swap model artifact | Rollback prompt + tools + guardrails + memory config as a unit |
| **Cost** | Inference compute | Token budgets across multi-step chains (3-10x more LLM calls) |

### 10.2 The AgentOps Lifecycle

```
develop → test → deploy → monitor → evaluate → iterate
   │        │       │         │          │          │
   ▼        ▼       ▼         ▼          ▼          ▼
 Config   CI/CD   Canary   Tracing    Online     Prompt/
 as code  evals   deploy   + alerts   evals      tool
                                                 updates
```

Four pillars:
1. **Configuration-as-Code**: Prompts, tool configs, guardrails in version control
2. **Deep Observability**: Trace reasoning, tool calls, side effects (covered in Sec 9.7)
3. **Governance Controls**: RBAC, human-in-the-loop approvals, action allowlists
4. **Continuous Evaluation**: Automated benchmark testing before every deployment

### 10.3 Agent CI/CD

Three test layers in the CI pipeline:
1. **Unit/Tool tests**: Isolated tool tests decoupled from LLM — input validation, output schema, error handling
2. **Agent-level eval**: Single agent on defined tasks; assert format compliance, constraint adherence, tool call correctness
3. **Pipeline integration**: End-to-end workflow from trigger to output; real agent logic, mocked external tools

**Quality gate pattern**: PR opens → CI triggers eval run → agent runs against ~50 examples → LLM-as-Judge scores each → build passes only if average ≥ threshold across Quality, Safety, and Performance

### 10.4 Agent Versioning & Registry

Versioning prompts alone is "dangerously insufficient." The full config must be versioned as a unit:
- Prompt templates + system instructions
- Tool definitions + permissions
- Guardrail configs
- Memory/retrieval settings
- Model selection + parameters
- Orchestration logic

SemVer for agent skills applies semantic versioning to individual capabilities: breaking tool signature change = major, new tool added = minor, prompt tweak = patch.

### 10.5 A/B Testing & Canary Deployment

- **Canary**: "Is this new version safe?" — route 5% traffic, monitor burn-rate SLOs, auto-rollback if metrics fail
- **A/B test**: "Is this variant better?" — split traffic, measure task success rate, cost per task, user satisfaction
- Rollback triggers extend beyond error rates to: output quality degradation, excessive cost, safety violations, tool misuse
- Rollback must cover the full config unit (prompt + tools + guardrails), not just model swap

### 10.6 AgentOps Platforms

| Platform | Focus | Key Feature |
|----------|-------|-------------|
| [AgentOps.ai](https://www.agentops.ai/) | Full AgentOps | 400+ framework integrations, session replay, cost tracking |
| [Azure AgentOps Accelerator](https://github.com/Azure/agentops) | Enterprise CI/CD | Standardized eval patterns, CI/CD automation |
| [Helicone](https://www.helicone.ai/) | Cost + latency | Request-level cost tracking, caching proxy |
| [MLflow](https://mlflow.org/llmops) | Prompt registry + eval | Prompt versioning, experiment tracking |

*(LangSmith, Braintrust, Arize Phoenix, Langfuse covered in Sec 9.7)*

### 10.7 Key References

- **Paper**: [A Survey on AgentOps (arxiv 2508.02121)](https://arxiv.org/abs/2508.02121) — first systematic AgentOps framework: monitoring → anomaly detection → root cause analysis → resolution
- **Paper**: [Architecting AgentOps Needs CHANGE (arxiv 2601.06456)](https://arxiv.org/pdf/2601.06456) — architectural patterns for AgentOps
- **Guide**: [IBM AgentOps Definition](https://www.ibm.com/think/topics/agentops) — enterprise perspective

---

## 11. Production Deployment Patterns

**Maturity: maturing | Research Heat: warm**

Higher-level deployment concerns beyond the harness and AgentOps lifecycle.

### 11.1 Architecture
- Stateless agent execution (aligned with MCP's stateless direction)
- Event-driven agent invocation
- Checkpoint/resume for long-running tasks
- Separation of orchestration layer from execution layer

### 11.2 Infrastructure
- Container-based agent execution for isolation
- Queue-based task distribution for multi-agent systems
- Secrets management for tool credentials
- Rate limiting and quota management across agent fleet

---

## 12. Personal & Local Agents

**Maturity: emerging | Research Heat: hot**

The fastest-growing segment of the agent ecosystem: agents that run on personal devices or locally, giving users autonomous digital assistants they control. The space has split into three sub-groups: model runners/document chat, developer frameworks, and full personal assistants.

### 12.1 Open-Source Personal Agents

#### OpenClaw
- Free, open-source personal AI agent with 100+ built-in skills connecting LLMs to real software (files, shell, browser, email, APIs)
- Created by Peter Steinberger (PSPDFKit founder); financially sponsored by OpenAI after Steinberger joined in Feb 2026
- History: Clawdbot (2025) → Moltbot (early 2026) → OpenClaw (Jan 2026); 100k+ GitHub stars by Feb 2026
- Runs locally, connects to any LLM; multi-channel: WhatsApp, Telegram, Signal, Discord, iMessage
- MIT licensed
- **Links**: [openclaw.ai](https://openclaw.ai/), [GitHub](https://github.com/openclaw/openclaw)

#### Hermes Agent (Nous Research)
- Open-source autonomous AI agent with a unique **built-in learning loop** — creates skills from experience, improves them during use, builds a deepening user model across sessions
- 180k+ GitHub stars in <4 months — fastest-growing OSS agent framework of 2026
- Key differentiator: self-improving skills system. After every task, evaluates success, extracts reusable reasoning patterns, stores as plain Markdown skill files. Autonomous Curator runs on 7-day cycle for background self-improvement
- Channels: Telegram, Discord, Slack, WhatsApp, Signal, Email, CLI — one agent, one memory across all surfaces
- Execution backends: Local, Docker, SSH, Daytona, Singularity, Modal
- Desktop app shipped June 2026 (macOS/Windows/Linux)
- **Links**: [hermes-agent.nousresearch.com](https://hermes-agent.nousresearch.com/), [GitHub](https://github.com/nousresearch/hermes-agent)

#### Agent Zero
- Full Linux desktop in a Docker container with plugin hub; installs/runs code, browses web, self-correcting
- A0 Launcher desktop app for Windows/macOS/Linux
- **Links**: [agent-zero.ai](https://www.agent-zero.ai/), [GitHub](https://github.com/agent0ai/agent-zero)

#### Other Notable Projects
| Project | Stars | Description |
|---------|-------|-------------|
| **Jan.ai** | 42.9k | 100% offline ChatGPT alternative; local models, OpenAI-compatible API, MCP support |
| **AnythingLLM** | 61.2k | Private chat + agent app; connect any LLM, ingest documents, build agents; fully local |
| **LocalAI** | — | MIT-licensed platform to run AI models locally; modular ecosystem |
| **UI-TARS Desktop** | 32k+ | ByteDance open-source multimodal GUI agent; SOTA on 10+ benchmarks |
| **PyGPT** | — | Desktop AI assistant; widest model range in single interface; chat, agents, vision, voice, RAG, MCP |

### 12.2 Big Tech Personal Agents

#### Apple Intelligence (iOS 19 / macOS 16)
- On-device models: AFM 3 Core (3B) and AFM 3 Core Advanced (20B)
- Developer SDK: Foundation Models framework (Swift) + App Intents + Private Cloud Compute
- Agent features: Siri AI, Passwords agent (navigates websites autonomously), Call Context
- Privacy model: on-device by default, Private Cloud Compute for overflow

#### Google Project Astra + Gemini Spark
- **Project Astra**: Universal AI agent prototype — real-time multimodal (video + audio), 10min in-session memory, uses Search/Gmail/Calendar/Maps
- **Gemini Spark** (2026): Always-on cloud personal agent — works when laptop closed, monitors inbox, manages schedule
- Integration path: Astra capabilities folding into Gemini Live

#### Microsoft Scout + Copilot Agent Mode
- **Copilot Agent Mode**: GA in Word/Excel/PowerPoint (April 2026) — multi-step actions inside documents
- **Microsoft Scout** (June 2026): Always-on personal agent across cloud/desktop/web, connects to Teams/Outlook/OneDrive/SharePoint

### 12.3 Key Technical Challenges

| Challenge | Current State |
|-----------|--------------|
| **Privacy** | On-device vs cloud tradeoff; Apple's PCC vs Google Spark's cloud-first; memory extraction attacks |
| **On-device inference** | 3B fits phones, 20B needs high-end devices; quantization quality tradeoffs; battery/thermal |
| **Tool access** | No standard for personal device permissions; MCP designed for server-side; App Intents only native mobile SDK |
| **Trust/permissions** | Four-tier risk model needed; confidence calibration for autonomous action |
| **Memory persistence** | Cross-session memory across channels; skill learning (Hermes); privacy-respecting forgetting |
| **Agent OS concept** | Personal agent as layer above OS mediating intent → capabilities; emerging, no standard |

### 12.4 Privacy Research

| Paper | Topic |
|-------|-------|
| [Personalizing Agent Privacy Decisions via Logical Entailment (arxiv 2512.05065)](https://arxiv.org/pdf/2512.05065) | Logic-based privacy decision personalization |
| [AI Delegates with Dual Focus: Privacy and Strategic Self-Disclosure (arxiv 2409.17642)](https://arxiv.org/pdf/2409.17642) | Balancing privacy and useful disclosure |
| [Aligning Recommendation Agents with Users' Privacy Preferences (arxiv 2508.07672)](https://arxiv.org/pdf/2508.07672) | Privacy-aligned conversational recommenders |
| [Autonomy Reshapes Personalization Privacy Concerns (arxiv 2510.04465)](https://arxiv.org/pdf/2510.04465) | How agent autonomy changes privacy/trust dynamics |

---

## 13. Research Frontiers (2025-2026)

**Maturity: emerging | Research Heat: hot**

### 13.1 Self-Evolving Agents
- Agents that automatically improve using interaction data and environmental feedback
- Bridge between static foundation models and continuous adaptability
- Active area with multiple surveys and implementation systems (InfiAgent, Agent0)
- Known risks: faithfulness gaps, misevolution, learning stagnation
- **Papers**: [Fang et al., Aug 2025](https://arxiv.org/abs/2508.07407), [TMLR 2026 survey](https://arxiv.org/abs/2507.21046)

### 13.2 World Model Simulation (Dyna-Think)
- Adding internal simulation as a third component to ReAct
- Reduces token usage while maintaining performance
- Critique generation as the optimal training objective for world models
- **Paper**: [Dyna-Think](https://arxiv.org/pdf/2506.00320) (under review ICLR 2026)

### 13.3 Agent Memory Architectures
- Three-stage evolutionary framework (Storage -> Reflection -> Experience)
- Bridging OS engineering and cognitive science perspectives
- Open questions: optimal memory capacity, forgetting strategies, cross-task transfer
- **Paper**: [ACL 2026 Findings](https://arxiv.org/abs/2605.06716)

### 13.4 Agentic Safety Alignment
- Fundamental gap between informative and agentic safety
- Abstract behavior chains for scalable safety training
- Agent-specific red-teaming methodologies
- **Paper**: [AgentAlign](https://arxiv.org/pdf/2505.23020)

### 13.5 Protocol Convergence
- MCP stateless redesign for scalability
- Extensions framework for protocol extensibility
- MCP + A2A interaction patterns for multi-agent enterprise systems
- Open question: will the ecosystem converge on MCP or fragment?

### 13.6 Efficiency-Aware Agent Design
- Moving beyond task completion to execution efficiency
- OSWorld-Human: agents are 2.7-4.3x less efficient than humans
- Cost-aware planning and action selection
- Token-efficient reasoning paradigms

---

## Topic Priority Matrix

For a staff-level ML/AI engineer, prioritize by interview relevance and production impact:

| Priority | Topic | Why |
|----------|-------|-----|
| **P0** | Core Architectural Patterns (Sec 1) | Foundation for everything; every interview covers this |
| **P0** | Harness Engineering (Sec 9) | The "how to actually build it" knowledge — loops, errors, cost, testing |
| **P0** | MCP & Tool Integration (Sec 3) | Dominant standard; production-critical |
| **P0** | Agent Safety (Sec 7) | Severe industry gap; differentiating knowledge |
| **P1** | Agentic RAG (Sec 2) | Most common production use case |
| **P1** | Multi-Agent Systems (Sec 5) | Growing in importance; complex design decisions |
| **P1** | AgentOps (Sec 10) | The MLOps equivalent for agents — CI/CD, versioning, A/B testing, rollback |
| **P1** | Production Deployment (Sec 11) | Staff-level scope: you own reliability + cost |
| **P2** | Frameworks & SDKs (Sec 4) | Know tradeoffs, don't memorize APIs |
| **P2** | Evaluation & Benchmarks (Sec 8) | Know what exists; useful for system design discussions |
| **P2** | Computer Use Agents (Sec 6) | Emerging; impressive demos but not yet production-ready |
| **P3** | Personal & Local Agents (Sec 12) | Stars ≠ production; skills are a subset of enterprise agent skills |
| **P3** | Research Frontiers (Sec 13) | Shows depth; useful for "where is this going" questions |

---

## Key Papers (2025-2026)

| Paper | Venue | Topic |
|-------|-------|-------|
| [SoK: Agentic RAG](https://arxiv.org/abs/2603.07379) | March 2026 preprint | POMDP formalization, topologies, evaluation |
| [Memory for LLM Agents](https://arxiv.org/abs/2605.06716) | ACL 2026 Findings | Three-stage memory framework |
| [Dyna-Think](https://arxiv.org/pdf/2506.00320) | Under review ICLR 2026 | World model simulation for agents |
| [AgentAlign](https://arxiv.org/pdf/2505.23020) | 2025 preprint | Agentic safety alignment |
| [2025 AI Agent Index](https://arxiv.org/html/2602.17753v1) | ACM FAccT 2026 | 30-agent survey, safety transparency |
| [OSWorld-Human](https://arxiv.org/html/2506.16042v1) | CUA Workshop '25 | Agent efficiency vs humans |
| [Self-Evolving Agents](https://arxiv.org/abs/2508.07407) | Aug 2025 survey | Continuous agent improvement |
| [FoldAgent](https://arxiv.org/pdf/2512.22733) | Dec 2025 preprint | Subtask-boundary context compression |

---

## Research Methodology Note

This topic map was synthesized from a deep research workflow (July 2026) that:
- Searched across 5 angles: landscape survey, production/evaluation, multi-agent/MCP, research frontiers, safety/contrarian
- Fetched 23 sources, extracted 115 claims, adversarially verified top 25
- **18 claims confirmed**, 7 refuted (3-vote adversarial verification, need 2/3 to survive)
- Primary sources include 7 arxiv papers (3 peer-reviewed at top venues), official MCP specification, Microsoft Security Blog
- **Known gap**: Limited primary-source comparison of frameworks (LangGraph, CrewAI, etc.) -- most framework claims come from industry blogs, not peer-reviewed research
