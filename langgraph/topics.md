# LangGraph — Senior AI/Agent Engineer Interview Topics

> Advanced-level syllabus covering architecture, development pitfalls, deployment, monitoring (without LangSmith), and production-grade agent engineering.

---

## 1. Core Architecture & Internals

- **StateGraph vs MessageGraph** — when to use which, internal differences
- **State schema design** — TypedDict vs Pydantic models, annotated reducers, custom reducers
- **Reducer functions** — how `add_messages`, `operator.add`, custom reducers merge parallel branch outputs
- **Nodes** — sync vs async nodes, node return types, partial state updates
- **Edges** — normal edges, conditional edges, entry points, `END` node
- **Graph compilation** — what `.compile()` actually does, validation, immutability of compiled graph
- **Execution model** — how the executor traverses the graph, supersteps, parallel node fan-out/fan-in
- **Channels** — internal channel system, LastValue vs BinaryOperator channels
- **Pregel execution engine** — understanding the underlying Pregel-inspired execution model

### Interview Questions
- How does LangGraph handle state merging when two parallel branches write to the same state key?
- What happens if a reducer is not defined for a state key that multiple nodes update?
- Explain the difference between a conditional edge and a conditional entry point.
- How does LangGraph decide the order of node execution in a graph with multiple branches?

---

## 2. Checkpointing & Persistence

- **Checkpointer backends** — MemorySaver (dev only), SqliteSaver, PostgresSaver, custom checkpointers
- **Checkpoint structure** — thread_id, checkpoint_id, parent checkpoint, channel values, pending writes
- **Thread management** — thread-level isolation, thread_ts for time-travel
- **Time-travel & replay** — replaying from a specific checkpoint, branching from historical state
- **Serialization** — what gets serialized, custom serializers, handling non-serializable objects (db connections, file handles)
- **Checkpoint pruning** — managing storage growth, TTL strategies, archival vs deletion

### Interview Questions
- Your agent stores a large DataFrame in state. After a week of production traffic, your PostgreSQL checkpoint table is 500GB. How do you solve this?
- How would you implement checkpoint migration when your state schema changes between deployments?
- Explain how time-travel works internally. What are the performance implications?
- A user reports that their conversation "forgot" context. Walk through how you'd debug this using checkpoints.

---

## 3. Human-in-the-Loop (HITL)

- **Interrupt mechanism** — `interrupt_before`, `interrupt_after` on nodes
- **Approval workflows** — pausing graph execution, collecting human input, resuming
- **State editing during interruption** — modifying state before resuming via `update_state`
- **Dynamic breakpoints** — `NodeInterrupt` exception for conditional interrupts
- **Multi-step approval** — chaining multiple interrupt points
- **Timeout handling** — what happens when human never responds, designing expiry logic
- **UI integration patterns** — webhook-based resume, polling-based resume, WebSocket push

### Interview Questions
- Design a HITL flow where a financial agent requires manager approval for transactions over $10K, but auto-approves below that. How do you handle the case where the manager doesn't respond in 24 hours?
- How do you prevent state corruption when a user edits state during an interrupt and the edit conflicts with pending writes?
- Your HITL system uses webhooks to resume. A webhook fires twice due to a network retry. What happens and how do you make it idempotent?

---

## 4. Multi-Agent Architectures

- **Supervisor pattern** — central orchestrator delegating to worker agents
- **Hierarchical agents** — supervisors of supervisors, nested delegation
- **Swarm / handoff pattern** — peer-to-peer agent handoff, no central controller
- **Subgraphs** — compiled graphs as nodes, state mapping between parent and child graphs
- **Shared state vs isolated state** — what subgraphs can and cannot see
- **Cross-agent communication** — message passing, shared memory stores, event buses
- **Agent specialization** — tool-specific agents, domain-specific agents, critic agents
- **Deadlock and livelock** — circular delegation, agents passing tasks back and forth endlessly

### Interview Questions
- You have a supervisor with 5 worker agents. Two workers need to collaborate on a subtask. How do you design this without creating a cyclic dependency?
- When would you choose the swarm pattern over the supervisor pattern? What are the failure modes of each?
- A subgraph modifies state that the parent graph doesn't expect. How does LangGraph handle this? How would you debug it?
- Design a multi-agent system where Agent A does research, Agent B writes code, and Agent C reviews — but Agent C can send work back to A or B. How do you prevent infinite loops?

---

## 5. Tool Calling & Function Execution

- **ToolNode** — built-in tool execution node, automatic tool call parsing
- **Tool error handling** — `ToolException`, `handle_tool_error` flag, fallback strategies
- **Parallel tool calls** — handling LLMs that return multiple tool calls in one response
- **Tool result injection** — feeding tool results back into the message list
- **Dynamic tool binding** — changing available tools based on state/context
- **Long-running tools** — tools that take minutes (API calls, code execution), timeout management
- **Tool sandboxing** — security implications of code execution tools, container isolation

### Interview Questions
- An LLM returns 5 parallel tool calls but one fails. What's the default behavior? How would you implement partial failure handling?
- How do you implement a tool that needs to stream its output (e.g., a code execution tool showing live logs)?
- Your agent has 50 available tools but the LLM performs worse with too many tools. How do you implement dynamic tool selection?
- A tool calls an external API with a 30-second timeout, but your LLM provider has a 60-second total timeout. Design the timeout hierarchy.

---

## 6. Streaming

- **Stream modes** — `values`, `updates`, `messages`, `events`, `debug`
- **Token-level streaming** — streaming LLM tokens as they're generated
- **Event streaming** — `astream_events` for fine-grained control
- **Streaming from subgraphs** — namespacing events, filtering by subgraph
- **Custom streamable output** — streaming from non-LLM nodes
- **Backpressure** — what happens when the consumer is slower than the producer
- **Streaming over HTTP** — SSE vs WebSocket, reconnection strategies, message ordering

### Interview Questions
- How do you stream tokens from a specific agent in a multi-agent graph while filtering out internal routing decisions?
- Your SSE stream drops mid-response due to a network blip. How do you implement reconnection without losing or duplicating messages?
- Explain the difference between `stream_mode="messages"` and `stream_mode="events"`. When would you use each?

---

## 7. Memory & Long-Term Context

- **Short-term memory** — within-thread conversation history in state
- **Long-term memory** — cross-thread persistence, user profiles, learned preferences
- **LangGraph Store** — key-value store for cross-thread data, namespaces
- **Memory compression** — summarizing old messages, sliding window strategies
- **Semantic memory** — embedding-based retrieval of past interactions
- **Shared memory in multi-agent** — which agents share memory, isolation boundaries
- **Memory conflicts** — concurrent writes to the same memory from parallel agents

### Interview Questions
- Your agent handles 10K concurrent users. Each user has a conversation history and a long-term profile. Design the memory architecture.
- How do you implement "the agent remembers what the user said 3 months ago" without loading 3 months of checkpoints?
- Two agents in a supervisor architecture both try to update the user's profile simultaneously. What happens? How do you resolve conflicts?

---

## 8. Error Handling & Resilience

- **Node-level error handling** — try/except in nodes, returning error state
- **Graph-level error handling** — `on_error` callbacks, dead letter queues
- **Retry strategies** — exponential backoff for LLM calls, retry budgets
- **Fallback models** — switching from GPT-4 to Claude if one fails, model routing
- **Recursion limit** — default limit (25), tuning it, detecting infinite loops before hitting the limit
- **Partial failure in parallel branches** — one branch fails, others succeed
- **Graceful degradation** — returning partial results instead of failing entirely
- **Circuit breaker pattern** — stopping calls to a failing external service

### Interview Questions
- Your agent hits the recursion limit in production. Logs show it's looping between a "research" and "clarify" node. How do you debug and fix this without just increasing the limit?
- Design an error handling strategy for an agent that calls 3 different LLM providers and 5 external APIs. What gets retried? What gets fallback?
- A node throws an unhandled exception mid-graph. What happens to the checkpoint? Can you resume from before the failure? What are the caveats?

---

## 9. Development Pitfalls & Common Issues

- **State mutation bugs** — accidentally mutating state in-place instead of returning new state
- **Reducer mismatches** — forgetting reducers on list/dict state keys, getting overwrite instead of merge
- **Async/sync mixing** — calling sync code in async nodes, event loop blocking
- **Graph cycle detection** — LangGraph doesn't prevent all cycles, developer responsibility
- **Non-deterministic routing** — LLM-based conditional edges giving inconsistent results
- **Message ordering** — messages getting out of order in parallel branches
- **Large state payloads** — state growing unbounded, slowing down serialization
- **Checkpoint corruption** — partial writes during crashes, recovery strategies
- **Version mismatches** — langgraph vs langchain-core version incompatibilities
- **Import confusion** — `langgraph` vs `langgraph-sdk` vs `langgraph-cli` vs `langgraph-checkpoint-*`

### Interview Questions
- You have a node that appends to a list in state, but after running, the list has duplicates. What's the most likely cause?
- Your async graph is running slower than expected. Profiling shows nodes are running sequentially despite no dependencies. What's wrong?
- A graph works perfectly in testing but produces different results in production. The LLM responses are identical. What could cause this?

---

## 10. Testing Strategies

- **Unit testing nodes** — testing individual nodes in isolation with mock state
- **Integration testing graphs** — end-to-end graph execution with mock LLMs
- **Deterministic testing** — using fake/mock LLMs for reproducible tests
- **Snapshot testing** — comparing graph outputs against known-good results
- **State transition testing** — verifying state changes at each step
- **Edge case testing** — empty inputs, maximum recursion, concurrent access
- **Load testing** — simulating production traffic patterns
- **Evaluation frameworks** — using LLM-as-judge for output quality, custom metrics
- **Testing HITL flows** — simulating human input in automated tests
- **Regression testing** — detecting behavior changes when updating LangGraph or LLM versions

### Interview Questions
- How do you test a graph that has 3 conditional edges and 2 HITL interrupts? Walk through your test strategy.
- Your agent passes all unit tests but fails in production. What types of tests are you missing?
- How do you test for prompt regression when you update an LLM model version?

---

## 11. Deployment & Infrastructure

- **LangGraph Platform** — managed deployment, when to use it vs self-hosted
- **Self-hosted deployment** — Docker, Kubernetes, serverless considerations
- **Stateless vs stateful deployment** — implications of checkpoint storage on scaling
- **Horizontal scaling** — multiple instances sharing a checkpoint store, race conditions
- **Cold start** — graph compilation time, model loading, connection pooling
- **Resource management** — memory limits per agent execution, CPU-bound tool nodes
- **Configuration management** — `configurable` fields, runtime config vs build-time config
- **API design** — REST vs GraphQL vs gRPC for agent endpoints, request/response schemas
- **Queue-based architectures** — using Celery/RQ/SQS for long-running agent tasks
- **Blue-green / canary deployment** — rolling out graph changes without downtime
- **Infrastructure as code** — Terraform/Pulumi for agent infrastructure

### Interview Questions
- Your agent takes 45 seconds to complete on average. You're deploying behind an API gateway with a 30-second timeout. Design the architecture.
- You need to deploy a multi-agent system that handles 1000 concurrent sessions. Each session uses ~50MB of state. Design the infrastructure.
- How do you do zero-downtime deployment when your state schema changes between versions?
- Your Kubernetes pod running the agent gets OOMKilled. How do you debug and prevent this?

---

## 12. Monitoring & Observability (Without LangSmith)

### Tracing
- **OpenTelemetry integration** — custom spans for nodes, edges, LLM calls
- **Distributed tracing** — tracing across multi-agent systems, correlation IDs
- **Trace context propagation** — parent-child span relationships for subgraphs
- **Trace exporters** — Jaeger, Zipkin, Datadog, Honeycomb, Grafana Tempo

### Metrics
- **Prometheus metrics** — node execution time, LLM token counts, error rates
- **Custom metrics** — tool success rates, recursion depth, state size
- **Dashboards** — Grafana dashboards for agent health, SLOs/SLIs
- **Cost tracking** — per-request token usage, cost per agent task, cost anomaly alerts

### Logging
- **Structured logging** — JSON logs with thread_id, node_name, checkpoint_id
- **Log aggregation** — ELK stack, Loki, CloudWatch for agent logs
- **Sensitive data redaction** — stripping PII from logs and traces
- **Debug logging** — `stream_mode="debug"` for development

### Alerting
- **Error rate alerts** — spike in node failures, LLM API errors
- **Latency alerts** — p99 latency exceeding SLOs
- **Cost alerts** — daily/hourly cost exceeding thresholds
- **Stuck agent alerts** — agents that haven't progressed in N minutes
- **Recursion limit alerts** — agents approaching the recursion ceiling

### Custom Callbacks
- **LangChain callback handlers** — building custom handlers for logging, metrics, tracing
- **Async callback handlers** — non-blocking callbacks for production
- **Callback handler composition** — chaining multiple handlers

### Interview Questions
- Design a full observability stack for a production LangGraph agent without using LangSmith. What do you trace, what metrics do you collect, and how do you alert?
- How do you track cost per user session when a single session may involve multiple LLM calls across multiple agents?
- Your agent's p99 latency jumped from 5s to 30s overnight. Walk through how you'd diagnose this using traces and metrics.
- How do you implement log redaction for an agent that processes medical records?
- Design an alerting rule that detects when an agent is "stuck" in a loop without hitting the recursion limit.

---

## 13. Security & Safety

- **Prompt injection** — user inputs manipulating agent behavior, defense strategies
- **Tool call validation** — preventing agents from calling dangerous tools or with dangerous arguments
- **Output sanitization** — preventing XSS/injection in agent outputs
- **Rate limiting** — per-user, per-session, per-tool rate limits
- **Authentication & authorization** — who can invoke agents, who can resume HITL flows
- **Data isolation** — multi-tenant state isolation, preventing cross-tenant data leaks
- **Secrets management** — API keys in tool configurations, not leaking them in state/logs
- **Audit logging** — tracking all agent actions for compliance
- **Guardrails** — input/output guardrails, content filtering, NeMo Guardrails integration

### Interview Questions
- A user discovers they can make your agent execute arbitrary SQL by crafting a specific prompt. How do you fix this systemically, not just for SQL?
- Design a multi-tenant LangGraph deployment where Tenant A's agent can never access Tenant B's data, even if the LLM hallucinates a cross-tenant tool call.
- How do you implement audit logging that captures every LLM decision and tool call without impacting latency?

---

## 14. Performance Optimization

- **State size optimization** — keeping state lean, offloading large payloads to external storage
- **Checkpoint optimization** — selective checkpointing, checkpoint frequency tuning
- **LLM call optimization** — caching, prompt compression, batching
- **Parallel execution** — maximizing fan-out, minimizing sequential bottlenecks
- **Connection pooling** — database connections, HTTP connections for tools
- **Graph compilation caching** — avoiding recompilation on every request
- **Lazy loading** — deferring expensive initialization until needed

### Interview Questions
- Your agent makes 15 LLM calls per session on average, costing $0.50 per session. The business wants to cut it to $0.15. What do you optimize?
- A graph with 10 nodes takes 60 seconds. Profiling shows 3 nodes take 50 seconds total and are independent. How do you restructure the graph?
- Your checkpoint store is the bottleneck. Every node execution reads and writes the full state. How do you optimize this?

---

## 15. Advanced Patterns & Real-World Architectures

- **Map-reduce in graphs** — fanning out to process items in parallel, aggregating results
- **Self-correcting agents** — agents that detect and fix their own errors
- **Planning agents** — plan-then-execute patterns, dynamic plan modification
- **Reflection patterns** — agents that critique and improve their own output
- **RAG + agents** — combining retrieval with agentic reasoning
- **Multi-modal agents** — handling images, audio, video in state and tool calls
- **Event-driven agents** — agents triggered by external events (webhooks, queues, cron)
- **Stateful API agents** — agents managing OAuth flows, session cookies, paginated APIs
- **Agent handoff to humans** — escalation patterns, context transfer to human operators
- **Hybrid graph-chain architectures** — when to use LangGraph vs plain LangChain chains

### Interview Questions
- Design an agent that processes a 500-page PDF: extracts key information, cross-references with a database, generates a summary, and allows the user to ask follow-up questions. What's your graph architecture?
- You're building a customer support agent that needs to handle 50 different workflows (returns, billing, technical issues, etc.). How do you structure this without a 200-node monolith graph?
- Design a self-healing agent that detects when its tool calls fail due to an API schema change and adapts its behavior.

---

## 16. LangGraph vs Alternatives

- **LangGraph vs CrewAI** — orchestration approach, flexibility, production-readiness
- **LangGraph vs AutoGen** — conversation patterns, multi-agent philosophy
- **LangGraph vs raw LLM + code** — when LangGraph adds value vs unnecessary complexity
- **LangGraph vs workflow engines (Temporal, Prefect)** — durability, fault tolerance comparison
- **When NOT to use LangGraph** — simple chatbots, single-turn tasks, non-agentic workflows

### Interview Questions
- A team wants to use LangGraph for a simple Q&A chatbot with RAG. Would you recommend it? Why or why not?
- Compare LangGraph's checkpointing with Temporal's workflow durability. What does each handle better?
- When would you choose to build an agent system without any framework vs using LangGraph?

---

## Study Approach

1. **Build first** — implement each pattern before studying the theory
2. **Break things intentionally** — trigger every error mode listed above
3. **Read the source** — LangGraph's source code is the best documentation for internals
4. **Trace everything** — use debug stream mode to understand execution flow
5. **Deploy to production** — local notebooks hide most of the hard problems
