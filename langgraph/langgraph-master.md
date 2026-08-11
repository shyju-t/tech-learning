# LangGraph — Master Reference for Senior AI Engineers

> **Version context**: LangGraph 0.3.x+ / March 2026. Covers architecture, production patterns, deployment, observability, and advanced agent engineering.
>
> **Philosophy**: This document prioritizes *how things actually work* over API surface. Every section connects theory to production impact.

---

## Table of Contents

1. [Core Architecture & Internals](#1-core-architecture--internals)
2. [Checkpointing & Persistence](#2-checkpointing--persistence)
3. [Human-in-the-Loop (HITL)](#3-human-in-the-loop-hitl)
4. [Multi-Agent Architectures](#4-multi-agent-architectures)
5. [Tool Calling & Function Execution](#5-tool-calling--function-execution)
6. [Streaming](#6-streaming)
7. [Memory & Long-Term Context](#7-memory--long-term-context)
8. [Error Handling & Resilience](#8-error-handling--resilience)
9. [Development Pitfalls & Common Issues](#9-development-pitfalls--common-issues)
10. [Testing Strategies](#10-testing-strategies)
11. [Deployment & Infrastructure](#11-deployment--infrastructure)
12. [Monitoring & Observability (Without LangSmith)](#12-monitoring--observability-without-langsmith)
13. [Security & Safety](#13-security--safety)
14. [Performance Optimization](#14-performance-optimization)
15. [Advanced Patterns & Real-World Architectures](#15-advanced-patterns--real-world-architectures)
16. [LangGraph vs Alternatives](#16-langgraph-vs-alternatives)

---

## 1. Core Architecture & Internals

### 1.1 StateGraph vs MessageGraph

**StateGraph** is the general-purpose graph. You define an arbitrary state schema (TypedDict or Pydantic), and every node reads/writes to that shared state.

**MessageGraph** is a convenience wrapper where the entire state *is* a list of messages. It's syntactic sugar over `StateGraph` with a pre-defined `messages` key and the `add_messages` reducer.

```python
from langgraph.graph import StateGraph, MessagesState

# MessageGraph equivalent — use MessagesState (pre-built schema with messages key)
graph = StateGraph(MessagesState)

# Full control — custom state
from typing import TypedDict, Annotated
from langgraph.graph.message import add_messages

class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
    current_plan: str
    iteration_count: int
    tool_results: dict

graph = StateGraph(AgentState)
```

**When to use which:**
- Use `MessagesState` (the MessageGraph pattern) for simple chatbots or single-agent flows where messages are the only state you care about.
- Use custom `StateGraph` the moment you need *anything* beyond messages: plans, counters, intermediate results, routing flags, user metadata. This is 90% of production systems.

**Production rule**: Start with a custom StateGraph from day one. Migrating from MessagesState to a custom state mid-project is painful because every node's signature and return type changes.

---

### 1.2 State Schema Design

#### TypedDict vs Pydantic

```python
# TypedDict — lightweight, no runtime validation
class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
    plan: str
    step: int

# Pydantic — runtime validation, serialization control, defaults
from pydantic import BaseModel, Field

class AgentState(BaseModel):
    messages: Annotated[list, add_messages] = Field(default_factory=list)
    plan: str = ""
    step: int = 0

    class Config:
        arbitrary_types_allowed = True
```

**Trade-offs:**
| Aspect | TypedDict | Pydantic |
|--------|-----------|----------|
| Performance | Faster (no validation overhead) | Slight overhead per state update |
| Validation | None at runtime | Full field validation |
| Defaults | Manual handling | Built-in via `Field(default=...)` |
| Serialization | You handle it | `.model_dump()` / `.model_validate()` |
| Debugging | Silent corruption if types mismatch | Loud errors on type mismatches |

**Recommendation**: Use Pydantic for production systems. The runtime validation catches state corruption bugs that would otherwise be silent. Use TypedDict for prototyping or performance-critical paths.

#### Annotated Reducers

Reducers define *how* a state key is updated when multiple sources write to it.

```python
from typing import Annotated
import operator

class AgentState(TypedDict):
    messages: Annotated[list, add_messages]        # smart message merging (deduplication by ID)
    tool_calls: Annotated[list, operator.add]       # simple list concatenation
    error_count: Annotated[int, lambda a, b: a + b] # custom: accumulate errors
    final_answer: str                                # NO reducer = last-write-wins
```

**Critical distinction:**
- **With reducer**: Values are *merged*. Both parallel branches contribute.
- **Without reducer**: Last write wins. If two parallel branches write, one is silently dropped. This is the #1 source of data loss bugs in parallel graphs.

#### Custom Reducers

```python
def merge_tool_results(existing: dict, new: dict) -> dict:
    """Deep merge tool results, keeping the latest value for conflicts."""
    merged = {**existing}
    for key, value in new.items():
        if key in merged and isinstance(merged[key], dict) and isinstance(value, dict):
            merged[key] = merge_tool_results(merged[key], value)
        else:
            merged[key] = value
    return merged

class AgentState(TypedDict):
    tool_results: Annotated[dict, merge_tool_results]
```

**Reducer contract**: `reducer(existing_value, new_value) -> merged_value`. Must be pure (no side effects), deterministic, and ideally associative for parallel safety.

---

### 1.3 Nodes

Nodes are Python functions (sync or async) that receive the current state and return a partial state update.

```python
# Sync node
def research_node(state: AgentState) -> dict:
    # Only return the keys you want to update
    result = do_research(state["messages"])
    return {"messages": [result], "step": state["step"] + 1}

# Async node
async def llm_node(state: AgentState) -> dict:
    response = await llm.ainvoke(state["messages"])
    return {"messages": [response]}
```

**Key rules:**
1. **Return partial state** — only include keys you're updating. LangGraph merges the return dict into the full state via reducers.
2. **Never mutate the input state** — always return new values. Mutating `state["messages"].append(...)` causes subtle bugs (see Section 9).
3. **Async is preferred** for production — sync nodes in an async graph block the event loop.

#### Node Return Types

Nodes can return:
- `dict` — partial state update (most common)
- `Command` — state update + routing instructions (advanced)

```python
from langgraph.types import Command

def router_node(state: AgentState) -> Command:
    if state["needs_approval"]:
        return Command(
            update={"status": "pending_approval"},
            goto="human_review"
        )
    return Command(
        update={"status": "auto_approved"},
        goto="execute"
    )
```

---

### 1.4 Edges

```python
# Normal edge — always goes from A to B
graph.add_edge("research", "write")

# Conditional edge — routes based on state
def should_continue(state: AgentState) -> str:
    last_msg = state["messages"][-1]
    if last_msg.tool_calls:
        return "tools"
    return "end"

graph.add_conditional_edges("agent", should_continue, {
    "tools": "tool_node",
    "end": END
})

# Entry point
graph.set_entry_point("router")

# Conditional entry point — route from the start
graph.set_conditional_entry_point(route_by_intent, {
    "question": "qa_agent",
    "task": "task_agent",
    "chitchat": "chat_agent"
})
```

**Conditional edge vs conditional entry point**: Same mechanism, different position. Conditional entry points route at the start of the graph. Conditional edges route after a node executes. Under the hood, both are functions that examine state and return a node name.

---

### 1.5 Graph Compilation

```python
compiled = graph.compile(
    checkpointer=checkpointer,       # persistence backend
    interrupt_before=["human_node"],  # HITL breakpoints
    interrupt_after=["review_node"],
)
```

**What `.compile()` does:**
1. **Validates the graph** — checks all edges reference existing nodes, verifies no missing connections.
2. **Freezes the topology** — the compiled graph is immutable. You cannot add nodes/edges after compilation.
3. **Builds the execution plan** — determines which nodes can run in parallel, computes the dependency DAG.
4. **Binds the checkpointer** — attaches the persistence layer.

**Important**: Compilation is lightweight but not free. In hot-path scenarios (e.g., compiling per-request with different configs), cache compiled graphs.

---

### 1.6 Execution Model: Supersteps and Pregel

LangGraph uses a **Pregel-inspired execution model** (named after Google's Pregel system for graph processing).

**Superstep execution:**
1. All nodes with satisfied dependencies execute in the same superstep (parallel).
2. After all nodes in a superstep complete, their state updates are merged via reducers.
3. The merged state triggers the next set of edges/conditions, determining which nodes run in the next superstep.
4. Repeat until reaching `END` or hitting the recursion limit.

```
Superstep 0: [entry_node]
                |
        state merged
                |
Superstep 1: [research_node, context_node]  ← parallel (no dependency)
                |
        state merged (reducers handle conflicts)
                |
Superstep 2: [synthesis_node]
                |
        state merged
                |
Superstep 3: → END
```

**Fan-out / Fan-in:**

```python
# Fan-out: one node feeds multiple parallel nodes
graph.add_edge("planner", "researcher_a")
graph.add_edge("planner", "researcher_b")
graph.add_edge("planner", "researcher_c")

# Fan-in: all converge to one node
graph.add_edge("researcher_a", "synthesizer")
graph.add_edge("researcher_b", "synthesizer")
graph.add_edge("researcher_c", "synthesizer")
```

The synthesizer node only runs after *all three* researchers complete. Their state updates are merged via reducers before the synthesizer sees the state.

**Parallel state merging**: If `researcher_a` returns `{"findings": ["A"]}` and `researcher_b` returns `{"findings": ["B"]}`, the behavior depends on the reducer:
- With `operator.add` reducer: `findings = ["A", "B"]`
- Without reducer: either `["A"]` or `["B"]` (race condition — last writer wins)

---

### 1.7 Channels (Internal)

Under the hood, each state key maps to a **channel**:

- **LastValue channel**: Stores only the latest value. Used for keys *without* a reducer.
- **BinaryOperator channel**: Uses the reducer function to merge values. Used for keys *with* a reducer.

You rarely interact with channels directly, but understanding them explains:
- Why no-reducer keys have last-write-wins behavior
- Why parallel writes need reducers
- How checkpoints snapshot the channel state

---

### Interview Answer Framework

> **Q: How does LangGraph handle state merging when two parallel branches write to the same state key?**
>
> **A**: It depends on whether a reducer is defined for that key. With a reducer (e.g., `Annotated[list, operator.add]`), both branches' values are merged using the reducer function after the superstep completes. Without a reducer, it's a LastValue channel — one branch's write silently overwrites the other (non-deterministic ordering). This is why every state key that multiple nodes can write to *must* have a reducer in production.

> **Q: How does LangGraph decide node execution order?**
>
> **A**: It builds a dependency graph from the edges. Nodes with all dependencies satisfied run in the same superstep (parallel). Within a superstep, execution order of parallel nodes is non-deterministic. Across supersteps, the order is determined by the edge topology. Conditional edges are evaluated after each superstep to determine the next set of nodes.

---

## 2. Checkpointing & Persistence

### 2.1 Checkpointer Backends

| Backend | Use Case | Persistence | Concurrency |
|---------|----------|-------------|-------------|
| `MemorySaver` | Dev/testing only | In-memory, lost on restart | Single-process only |
| `SqliteSaver` | Local dev, small apps | File-based | Single-process (SQLite limitation) |
| `PostgresSaver` | Production | Durable, scalable | Multi-process safe |
| `AsyncPostgresSaver` | Production (async) | Durable, scalable | Multi-process safe, async-native |
| Custom | Specialized needs | Your choice | Your responsibility |

```python
# Production setup with PostgresSaver
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

async with AsyncPostgresSaver.from_conn_string(
    "postgresql://user:pass@host:5432/langgraph_checkpoints"
) as checkpointer:
    await checkpointer.setup()  # creates tables if needed
    graph = workflow.compile(checkpointer=checkpointer)
```

**Production rule**: Never use `MemorySaver` in production. It's a common mistake in tutorials that makes it to production — your agent loses all conversation state on restart.

---

### 2.2 Checkpoint Structure

Each checkpoint contains:
```
{
    "thread_id": "user-123-conv-456",     # conversation/session identifier
    "checkpoint_id": "1ef7...",            # unique checkpoint ID (UUID)
    "parent_checkpoint_id": "1ef6...",     # enables time-travel
    "channel_values": {                    # full state snapshot
        "messages": [...],
        "plan": "...",
        "step": 3
    },
    "channel_versions": {...},             # version counters per channel
    "pending_writes": [...]                # writes not yet committed
}
```

**Thread isolation**: Each `thread_id` is a completely independent conversation. Checkpoints don't leak across threads.

**Thread TS (timestamp)**: Used for time-travel. Each checkpoint has a timestamp, and you can replay from any historical point.

```python
# Invoke with thread config
config = {"configurable": {"thread_id": "user-123"}}
result = await graph.ainvoke(input, config)

# Time-travel: resume from a specific checkpoint
config = {
    "configurable": {
        "thread_id": "user-123",
        "checkpoint_id": "1ef6..."  # go back to this point
    }
}
result = await graph.ainvoke(new_input, config)
```

---

### 2.3 Time-Travel & Replay

Time-travel lets you:
1. **Replay from a past state** — useful for debugging, "undo" features.
2. **Branch from history** — fork a conversation from a past point with different input.

**How it works internally:**
1. Load the checkpoint at the requested `checkpoint_id`.
2. Restore all channel values to that point.
3. Execute the graph from that state with the new input.
4. New checkpoints fork from that point (creating a branch).

**Performance implications:**
- Loading a checkpoint is O(state_size) — if state is 50MB, every time-travel loads 50MB.
- Branching creates new checkpoint entries, increasing storage.
- The checkpoint chain (parent pointers) is a linked list — traversing deep history is O(n).

---

### 2.4 Serialization Gotchas

**Everything in state must be serializable.** Common traps:

```python
# BAD — database connections are not serializable
class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
    db_conn: Connection  # FAILS at checkpoint time

# GOOD — pass connection info, create connections in nodes
class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
    db_url: str  # serializable, node creates connection from this
```

**Non-serializable objects** (file handles, connections, locks, generators):
- Keep them out of state entirely.
- Pass them via `configurable` in the config dict (not checkpointed).
- Or create them fresh in each node that needs them.

```python
# Passing non-serializable resources via config
config = {
    "configurable": {
        "thread_id": "user-123",
        "db_pool": connection_pool  # not checkpointed, available via config
    }
}
```

---

### 2.5 Checkpoint Pruning Strategies

In production, checkpoints grow without bound. A chatbot with 100 messages creates ~100 checkpoints per thread.

**Strategies:**
1. **TTL-based cleanup**: Cron job deletes checkpoints older than N days.
   ```sql
   DELETE FROM checkpoints WHERE created_at < NOW() - INTERVAL '30 days';
   ```
2. **Keep only latest N per thread**: Prune old checkpoints, keep recent ones for time-travel.
3. **Archive to cold storage**: Move old checkpoints to S3/GCS for audit trails but remove from hot DB.
4. **State size limits**: Monitor state size per checkpoint and alert if it exceeds thresholds.

**The 500GB problem**: If you store DataFrames/large objects in state, every checkpoint contains a full copy. Solutions:
- Store large objects in external storage (S3, Redis) and keep only a reference (URI/key) in state.
- Compress state before checkpointing (custom serializer).
- Use checkpoint pruning aggressively.

---

### Interview Answer Framework

> **Q: Your agent stores a large DataFrame in state. After a week the checkpoint table is 500GB. How do you solve this?**
>
> **A**: Three-pronged approach: (1) Move the DataFrame out of state — store it in S3/Redis, keep only a reference URI in state. This reduces each checkpoint from MBs to KBs. (2) Implement checkpoint pruning — keep only the last N checkpoints per thread, or TTL-based cleanup. (3) Add monitoring: alert if any checkpoint exceeds a size threshold so this doesn't sneak up again. The root cause is treating agent state as a data store — state should be metadata, not data.

> **Q: How would you implement checkpoint migration when your state schema changes?**
>
> **A**: LangGraph doesn't have built-in schema migration. Options: (1) Add new fields with defaults — old checkpoints load with defaults for new fields. (2) For breaking changes, version your state schema and write a migration function that loads old checkpoints, transforms the state, and saves new checkpoints. (3) For ephemeral conversations, just let old threads expire — new conversations use the new schema. (4) Blue-green: run both schema versions simultaneously, route new conversations to the new version.

---

## 3. Human-in-the-Loop (HITL)

### 3.1 Interrupt Mechanism

HITL in LangGraph works by **pausing graph execution** at specified nodes and **persisting state to the checkpointer**. The graph doesn't hold any resources while waiting — it's fully stopped.

```python
graph = workflow.compile(
    checkpointer=checkpointer,
    interrupt_before=["approval_node"],   # pause BEFORE this node runs
    interrupt_after=["draft_node"],       # pause AFTER this node runs
)
```

**`interrupt_before` vs `interrupt_after`:**
- `interrupt_before`: The node hasn't executed yet. Useful for "approve before executing" (e.g., approve a tool call before it runs).
- `interrupt_after`: The node has executed, its output is in state. Useful for "review output before continuing" (e.g., review a draft before sending).

---

### 3.2 Approval Workflow Pattern

```python
from langgraph.graph import StateGraph, END
from typing import TypedDict, Annotated, Literal
from langgraph.graph.message import add_messages

class ApprovalState(TypedDict):
    messages: Annotated[list, add_messages]
    pending_action: dict
    approval_status: str  # "pending", "approved", "rejected"

def plan_action(state: ApprovalState) -> dict:
    # LLM decides what action to take
    action = llm.invoke(state["messages"])
    return {"pending_action": parse_action(action), "approval_status": "pending"}

def execute_action(state: ApprovalState) -> dict:
    if state["approval_status"] != "approved":
        return {"messages": [AIMessage(content="Action was rejected.")]}
    result = run_action(state["pending_action"])
    return {"messages": [AIMessage(content=f"Done: {result}")]}

def route_after_approval(state: ApprovalState) -> Literal["execute", "plan"]:
    if state["approval_status"] == "approved":
        return "execute"
    return "plan"  # rejected — re-plan

graph = StateGraph(ApprovalState)
graph.add_node("plan", plan_action)
graph.add_node("approve", lambda s: s)  # no-op — just an interrupt point
graph.add_node("execute", execute_action)

graph.set_entry_point("plan")
graph.add_edge("plan", "approve")
graph.add_conditional_edges("approve", route_after_approval)
graph.add_edge("execute", END)

compiled = graph.compile(
    checkpointer=checkpointer,
    interrupt_before=["approve"]  # pause here for human input
)
```

**Resuming after interrupt:**

```python
# Human reviews and approves
await compiled.aupdate_state(
    config,
    {"approval_status": "approved"},
    as_node="approve"  # pretend this update came from the approve node
)

# Resume execution
result = await compiled.ainvoke(None, config)  # None input = resume
```

---

### 3.3 Dynamic Breakpoints with NodeInterrupt

For conditional interrupts (not every execution needs approval):

```python
from langgraph.types import interrupt

def transfer_money(state: AgentState) -> dict:
    amount = state["transfer_amount"]

    if amount > 10_000:
        # Dynamically interrupt — only for large amounts
        human_response = interrupt(
            {
                "question": f"Approve ${amount} transfer?",
                "details": state["transfer_details"]
            }
        )
        if human_response["action"] != "approve":
            return {"messages": [AIMessage(content="Transfer cancelled by manager.")]}

    # Auto-approve small amounts
    execute_transfer(state)
    return {"messages": [AIMessage(content=f"Transferred ${amount}")]}
```

---

### 3.4 Timeout and Expiry Design

LangGraph doesn't have built-in timeout for HITL. You need to design it yourself.

```python
import time

def plan_action(state: ApprovalState) -> dict:
    return {
        "pending_action": action,
        "approval_status": "pending",
        "approval_requested_at": time.time()
    }

# In your API layer / cron job:
async def check_expired_approvals():
    """Run periodically to expire stale approvals."""
    pending_threads = await get_pending_threads()
    for thread in pending_threads:
        state = await compiled.aget_state(thread.config)
        requested_at = state.values.get("approval_requested_at", 0)
        if time.time() - requested_at > 86400:  # 24 hours
            await compiled.aupdate_state(
                thread.config,
                {"approval_status": "expired"},
                as_node="approve"
            )
            await compiled.ainvoke(None, thread.config)  # resume with expired status
```

---

### 3.5 Idempotency for Webhook-Based Resume

If a webhook fires twice (network retry), the second resume could corrupt state.

```python
# Idempotency key pattern
async def handle_approval_webhook(request):
    idempotency_key = request.headers.get("X-Idempotency-Key")

    # Check if we already processed this
    if await redis.exists(f"approval:{idempotency_key}"):
        return {"status": "already_processed"}

    # Process the approval
    config = {"configurable": {"thread_id": request.json["thread_id"]}}

    # Check the current state — is it actually waiting for approval?
    state = await compiled.aget_state(config)
    if state.values.get("approval_status") != "pending":
        return {"status": "not_pending"}

    await compiled.aupdate_state(config, {"approval_status": "approved"})
    await compiled.ainvoke(None, config)

    # Mark as processed
    await redis.set(f"approval:{idempotency_key}", "1", ex=86400)
    return {"status": "approved"}
```

---

## 4. Multi-Agent Architectures

### 4.1 Supervisor Pattern

A central agent that delegates to specialized workers.

```python
from langgraph.graph import StateGraph, END
from typing import Literal

class SupervisorState(TypedDict):
    messages: Annotated[list, add_messages]
    next_agent: str
    task_status: dict

def supervisor(state: SupervisorState) -> dict:
    """Central brain — decides which agent to call next."""
    response = llm.invoke([
        SystemMessage(content="""You are a supervisor managing these agents:
        - researcher: finds information
        - coder: writes code
        - reviewer: reviews code quality
        Route to the appropriate agent or respond 'FINISH' if done."""),
        *state["messages"]
    ])
    return {"next_agent": parse_routing(response), "messages": [response]}

def route_to_agent(state: SupervisorState) -> str:
    return state["next_agent"]

graph = StateGraph(SupervisorState)
graph.add_node("supervisor", supervisor)
graph.add_node("researcher", researcher_agent)
graph.add_node("coder", coder_agent)
graph.add_node("reviewer", reviewer_agent)

graph.set_entry_point("supervisor")
graph.add_conditional_edges("supervisor", route_to_agent, {
    "researcher": "researcher",
    "coder": "coder",
    "reviewer": "reviewer",
    "FINISH": END
})

# All workers report back to supervisor
graph.add_edge("researcher", "supervisor")
graph.add_edge("coder", "supervisor")
graph.add_edge("reviewer", "supervisor")
```

**Strengths**: Clear control flow, easy to debug, supervisor can maintain global context.
**Weaknesses**: Supervisor is a bottleneck, single point of failure, every interaction round-trips through supervisor.

---

### 4.2 Hierarchical Agents

Supervisors of supervisors — for large systems.

```
                    [Executive Supervisor]
                    /                    \
        [Research Supervisor]      [Engineering Supervisor]
        /         \                /           \
    [Web Search] [DB Query]   [Coder]      [Reviewer]
```

Each supervisor is itself a compiled subgraph:

```python
# Build the research team subgraph
research_graph = StateGraph(ResearchState)
research_graph.add_node("research_supervisor", research_supervisor_fn)
research_graph.add_node("web_search", web_search_agent)
research_graph.add_node("db_query", db_query_agent)
# ... edges ...
compiled_research = research_graph.compile()

# Use it as a node in the parent graph
executive_graph = StateGraph(ExecutiveState)
executive_graph.add_node("research_team", compiled_research)
executive_graph.add_node("engineering_team", compiled_engineering)
executive_graph.add_node("executive", executive_supervisor_fn)
```

---

### 4.3 Swarm / Handoff Pattern

Peer-to-peer — no central controller. Each agent decides who to hand off to.

```python
from langgraph.prebuilt import create_react_agent
from langgraph.types import Command

def sales_agent(state: AgentState) -> Command:
    response = llm.invoke(state["messages"])
    if needs_technical_help(response):
        return Command(
            update={"messages": [response]},
            goto="technical_agent"  # hand off directly
        )
    if needs_billing(response):
        return Command(
            update={"messages": [response]},
            goto="billing_agent"
        )
    return Command(
        update={"messages": [response]},
        goto=END
    )
```

**Strengths**: No bottleneck, agents are loosely coupled, scales well to many agents.
**Weaknesses**: Hard to debug (who handed off to whom?), risk of circular handoffs, no global oversight.

**Preventing infinite handoff loops:**
```python
class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
    handoff_count: int
    handoff_history: Annotated[list, operator.add]

def sales_agent(state: AgentState) -> Command:
    if state["handoff_count"] >= 5:
        return Command(
            update={"messages": [AIMessage(content="Escalating to human.")]},
            goto="human_escalation"
        )
    # ... normal logic ...
    return Command(
        update={
            "messages": [response],
            "handoff_count": state["handoff_count"] + 1,
            "handoff_history": [("sales", "technical")]
        },
        goto="technical_agent"
    )
```

---

### 4.4 Subgraphs — State Mapping

When a subgraph has a different state schema than its parent:

```python
# Parent state
class ParentState(TypedDict):
    user_query: str
    research_results: str
    final_answer: str

# Subgraph state
class ResearchState(TypedDict):
    messages: Annotated[list, add_messages]
    findings: str

# State mapping — translate between parent and child
def enter_research(state: ParentState) -> ResearchState:
    return {"messages": [HumanMessage(content=state["user_query"])]}

def exit_research(state: ResearchState) -> ParentState:
    return {"research_results": state["findings"]}
```

**What subgraphs can see**: Only the state explicitly mapped to them. They cannot access parent state keys not in their schema. This is by design — it enforces encapsulation.

**Gotcha**: If a subgraph modifies a state key not in the parent's schema, those changes are silently dropped when control returns to the parent. This is not an error — it's expected behavior but frequently surprises developers.

---

### Interview Answer Framework

> **Q: Design a multi-agent system where Agent A does research, Agent B writes code, Agent C reviews — but C can send work back to A or B. How do you prevent infinite loops?**
>
> **A**: Three mechanisms: (1) **Iteration counter** in state — hard cap at N cycles (e.g., 3 review rounds). After that, escalate to human or return best effort. (2) **Diff-based termination** — if the reviewer's feedback is substantially similar to the previous round, stop. (3) **Budget tracking** — track total LLM tokens/cost, stop when budget is exhausted. Implementation: add `review_count` and `review_history` to state. The supervisor (or the reviewer itself) checks these before routing back. Use the recursion limit as a safety net, not as the primary control.

---

## 5. Tool Calling & Function Execution

### 5.1 ToolNode

```python
from langgraph.prebuilt import ToolNode
from langchain_core.tools import tool

@tool
def search_web(query: str) -> str:
    """Search the web for information."""
    return web_search_api(query)

@tool
def query_database(sql: str) -> str:
    """Execute a read-only SQL query."""
    return db.execute(sql)

tools = [search_web, query_database]
tool_node = ToolNode(tools)

# In the graph
graph.add_node("tools", tool_node)
graph.add_edge("tools", "agent")  # results go back to agent
```

`ToolNode` automatically:
1. Reads `tool_calls` from the last AI message.
2. Dispatches to the matching tool function.
3. Returns `ToolMessage` results to the message list.

---

### 5.2 Tool Error Handling

```python
from langchain_core.tools import ToolException

@tool(handle_tool_error=True)  # auto-converts errors to ToolMessage
def risky_tool(query: str) -> str:
    """Tool that might fail."""
    try:
        return external_api(query)
    except APIError as e:
        raise ToolException(f"API error: {e}. Try rephrasing your query.")

# Custom error handler
def custom_error_handler(error: ToolException) -> str:
    return f"Tool failed: {error}. The agent should try a different approach."

@tool(handle_tool_error=custom_error_handler)
def another_tool(query: str) -> str:
    ...
```

**Without `handle_tool_error`**: An exception in a tool propagates up and crashes the graph.
**With `handle_tool_error=True`**: The error message becomes a `ToolMessage`, and the LLM sees the error and can decide how to recover.

---

### 5.3 Parallel Tool Calls

Modern LLMs (GPT-4, Claude, etc.) can return multiple tool calls in a single response.

```python
# LLM response with parallel tool calls:
# AIMessage(tool_calls=[
#     {"name": "search_web", "args": {"query": "LangGraph docs"}},
#     {"name": "query_database", "args": {"sql": "SELECT ..."}},
# ])

# ToolNode handles this automatically — executes all tool calls
# Returns multiple ToolMessages
```

**Partial failure handling** (one tool fails, others succeed):

```python
class ResilientToolNode(ToolNode):
    async def _arun(self, state):
        messages = state["messages"]
        tool_calls = messages[-1].tool_calls
        results = []

        for tc in tool_calls:
            try:
                result = await self._execute_tool(tc)
                results.append(ToolMessage(
                    content=result,
                    tool_call_id=tc["id"]
                ))
            except Exception as e:
                results.append(ToolMessage(
                    content=f"Error: {e}",
                    tool_call_id=tc["id"],
                    status="error"
                ))

        return {"messages": results}
```

---

### 5.4 Dynamic Tool Binding

Change available tools based on context:

```python
def agent_node(state: AgentState) -> dict:
    # Select tools based on current state
    available_tools = base_tools.copy()

    if state.get("user_role") == "admin":
        available_tools.extend(admin_tools)

    if state.get("step") == "research":
        available_tools = [t for t in available_tools if t.name.startswith("search_")]

    # Bind tools to LLM for this call
    llm_with_tools = llm.bind_tools(available_tools)
    response = llm_with_tools.invoke(state["messages"])
    return {"messages": [response]}
```

**50-tool problem**: LLMs degrade with too many tools. Solutions:
1. **Two-stage tool selection**: First LLM call selects a category, second call uses only tools in that category.
2. **Semantic tool retrieval**: Embed tool descriptions, retrieve top-K relevant tools per query.
3. **Tool groups**: Group tools by domain, let the LLM pick a group first.

---

### 5.5 Tool Sandboxing

For code execution tools:

```python
@tool
def execute_python(code: str) -> str:
    """Execute Python code in a sandboxed environment."""
    # NEVER do this:
    # exec(code)

    # Use container isolation
    result = docker_client.containers.run(
        "python:3.12-slim",
        command=["python", "-c", code],
        mem_limit="256m",
        cpu_period=100000,
        cpu_quota=50000,  # 50% of one CPU
        network_disabled=True,  # no network access
        timeout=30,
        remove=True
    )
    return result.decode("utf-8")
```

**Security layers for code execution tools:**
1. Container isolation (Docker/gVisor)
2. Network disabled by default
3. Resource limits (memory, CPU, time)
4. Read-only filesystem
5. No access to host volumes
6. Input sanitization (block imports of os, subprocess, etc. — defense in depth)

---

## 6. Streaming

### 6.1 Stream Modes

```python
# values — full state after each superstep
async for state in graph.astream(input, config, stream_mode="values"):
    print(state)  # complete state snapshot

# updates — only the changes from each node
async for update in graph.astream(input, config, stream_mode="updates"):
    # {"node_name": {"key": "new_value"}}
    print(update)

# messages — LLM message objects (tokens if the LLM streams)
async for msg, metadata in graph.astream(input, config, stream_mode="messages"):
    if isinstance(msg, AIMessageChunk):
        print(msg.content, end="", flush=True)

# events — fine-grained event stream (most flexible)
async for event in graph.astream_events(input, config, version="v2"):
    if event["event"] == "on_chat_model_stream":
        print(event["data"]["chunk"].content, end="")

# debug — full execution trace (dev only)
async for step in graph.astream(input, config, stream_mode="debug"):
    print(step)  # node entry/exit, state changes, edge decisions
```

**When to use which:**
| Mode | Use Case |
|------|----------|
| `values` | Backend processing, you need full state at each step |
| `updates` | Efficient state diffing, real-time dashboards |
| `messages` | Chat UIs that need token-by-token streaming |
| `events` | Fine-grained control, custom streaming logic |
| `debug` | Development, understanding execution flow |

---

### 6.2 Streaming from Multi-Agent Graphs

```python
# Filter events by subgraph namespace
async for event in graph.astream_events(input, config, version="v2"):
    # Events from subgraphs include a namespace
    ns = event.get("namespace", "")

    if "research_agent" in ns and event["event"] == "on_chat_model_stream":
        print(f"[Research] {event['data']['chunk'].content}", end="")
    elif "writer_agent" in ns and event["event"] == "on_chat_model_stream":
        print(f"[Writer] {event['data']['chunk'].content}", end="")
```

---

### 6.3 Streaming over HTTP

**Server-Sent Events (SSE)** — the standard approach:

```python
from fastapi import FastAPI
from fastapi.responses import StreamingResponse

app = FastAPI()

@app.post("/agent/stream")
async def stream_agent(request: AgentRequest):
    async def event_generator():
        async for msg, metadata in graph.astream(
            {"messages": [HumanMessage(content=request.query)]},
            config,
            stream_mode="messages"
        ):
            if isinstance(msg, AIMessageChunk):
                yield f"data: {json.dumps({'token': msg.content})}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream"
    )
```

**Reconnection strategy with SSE:**
```python
# Server: include sequence IDs
sequence = 0
async def event_generator():
    nonlocal sequence
    async for msg, metadata in graph.astream(...):
        sequence += 1
        yield f"id: {sequence}\ndata: {json.dumps({'token': msg.content})}\n\n"

# Client: reconnect with Last-Event-ID
# EventSource automatically sends Last-Event-ID header
# Server filters events <= Last-Event-ID
```

---

## 7. Memory & Long-Term Context

### 7.1 Memory Architecture

```
┌─────────────────────────────────────────────┐
│                 Agent State                  │
│  (short-term: current conversation)          │
│  - messages (sliding window or summarized)   │
│  - current task context                      │
├─────────────────────────────────────────────┤
│              Checkpoint Store                │
│  (medium-term: thread history)               │
│  - full conversation history per thread      │
│  - time-travel capable                       │
├─────────────────────────────────────────────┤
│             LangGraph Store                  │
│  (long-term: cross-thread persistence)       │
│  - user profiles, preferences                │
│  - learned patterns                          │
│  - shared knowledge across conversations     │
├─────────────────────────────────────────────┤
│          External Vector Store               │
│  (semantic memory)                           │
│  - embedded past interactions                │
│  - RAG-style retrieval of relevant history   │
└─────────────────────────────────────────────┘
```

---

### 7.2 LangGraph Store (Cross-Thread Memory)

```python
from langgraph.store.memory import InMemoryStore  # dev
# from langgraph.store.postgres import PostgresStore  # production

store = InMemoryStore()

# Store user preferences (accessible across all threads for this user)
await store.aput(
    namespace=("users", "user-123", "preferences"),
    key="communication_style",
    value={"tone": "concise", "detail_level": "expert"}
)

# Retrieve in any thread
prefs = await store.aget(
    namespace=("users", "user-123", "preferences"),
    key="communication_style"
)

# Use in a node
def personalized_agent(state: AgentState, store: BaseStore) -> dict:
    user_id = state["user_id"]
    prefs = store.get(("users", user_id, "preferences"), "communication_style")

    system_prompt = f"Respond in a {prefs.value['tone']} manner."
    response = llm.invoke([SystemMessage(content=system_prompt)] + state["messages"])
    return {"messages": [response]}
```

---

### 7.3 Memory Compression Strategies

**Sliding window:**
```python
def compress_messages(state: AgentState) -> dict:
    messages = state["messages"]
    if len(messages) > 20:
        # Keep system message + last 20 messages
        system_msgs = [m for m in messages if isinstance(m, SystemMessage)]
        recent = messages[-20:]
        return {"messages": system_msgs + recent}
    return {}
```

**Summarization:**
```python
def summarize_old_messages(state: AgentState) -> dict:
    messages = state["messages"]
    if len(messages) > 30:
        old_messages = messages[:-10]
        recent_messages = messages[-10:]

        summary = llm.invoke([
            SystemMessage(content="Summarize this conversation concisely:"),
            *old_messages
        ])

        return {
            "messages": [
                SystemMessage(content=f"Previous conversation summary: {summary.content}"),
                *recent_messages
            ]
        }
    return {}
```

**Hybrid approach** (recommended for production):
```python
def smart_memory_management(state: AgentState) -> dict:
    messages = state["messages"]

    # Tier 1: Last 10 messages — full fidelity
    recent = messages[-10:]

    # Tier 2: Messages 11-50 — summarized
    if len(messages) > 10:
        mid_range = messages[max(0, len(messages)-50):len(messages)-10]
        if mid_range:
            summary = summarize(mid_range)
            recent = [SystemMessage(content=f"Earlier context: {summary}")] + recent

    # Tier 3: Messages 51+ — semantic search only (stored in vector DB)
    if len(messages) > 50:
        old = messages[:len(messages)-50]
        store_in_vector_db(old, thread_id=state["thread_id"])

    return {"messages": recent}
```

---

### 7.4 Concurrent Memory Writes

In multi-agent systems, two agents might try to update the same memory simultaneously.

**Problem:**
```
Agent A reads user_profile: {"interests": ["python"]}
Agent B reads user_profile: {"interests": ["python"]}
Agent A writes: {"interests": ["python", "LangGraph"]}
Agent B writes: {"interests": ["python", "kubernetes"]}
Result: {"interests": ["python", "kubernetes"]}  ← Agent A's update is lost!
```

**Solutions:**
1. **Optimistic locking**: Store a version number, reject writes with stale versions.
2. **Reducer-based merging**: Use a reducer on the shared memory key.
3. **Single-writer principle**: Designate one agent as the owner of each memory namespace.
4. **CRDT-style merging**: Use conflict-free data structures (e.g., set-union for lists).

---

## 8. Error Handling & Resilience

### 8.1 Node-Level Error Handling

```python
async def llm_node(state: AgentState) -> dict:
    try:
        response = await llm.ainvoke(state["messages"])
        return {"messages": [response], "error": None}
    except RateLimitError:
        await asyncio.sleep(5)
        response = await llm.ainvoke(state["messages"])
        return {"messages": [response], "error": None}
    except Exception as e:
        return {
            "error": f"LLM call failed: {str(e)}",
            "messages": [AIMessage(content="I encountered an error. Let me try a different approach.")]
        }
```

---

### 8.2 Retry with Fallback Models

```python
from langchain_core.runnables import RunnableWithFallbacks

# Primary: Claude, Fallback: GPT-4
primary_llm = ChatAnthropic(model="claude-sonnet-4-20250514")
fallback_llm = ChatOpenAI(model="gpt-4o")

llm_with_fallback = primary_llm.with_fallbacks([fallback_llm])

async def resilient_llm_node(state: AgentState) -> dict:
    response = await llm_with_fallback.ainvoke(state["messages"])
    return {"messages": [response]}
```

**Retry strategy with exponential backoff:**
```python
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=30),
    retry=retry_if_exception_type((RateLimitError, TimeoutError))
)
async def call_llm_with_retry(messages):
    return await llm.ainvoke(messages)
```

---

### 8.3 Recursion Limit

```python
# Default recursion limit is 25 supersteps
result = await graph.ainvoke(input, config={"recursion_limit": 50})
```

**Detecting loops before hitting the limit:**
```python
class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
    iteration_count: int
    last_actions: Annotated[list, operator.add]

def agent_node(state: AgentState) -> dict:
    iteration = state["iteration_count"] + 1

    # Detect repetitive behavior
    last_3 = state["last_actions"][-3:] if len(state["last_actions"]) >= 3 else []
    if len(set(last_3)) == 1 and len(last_3) == 3:
        # Same action 3 times in a row — we're looping
        return {
            "messages": [AIMessage(content="I seem to be stuck. Let me try a different approach.")],
            "iteration_count": iteration,
            "last_actions": [("break_loop",)]
        }

    response = llm.invoke(state["messages"])
    action = parse_action(response)

    return {
        "messages": [response],
        "iteration_count": iteration,
        "last_actions": [(action,)]
    }
```

---

### 8.4 Graceful Degradation

```python
def research_with_degradation(state: AgentState) -> dict:
    results = {}
    errors = []

    # Try primary sources (parallel in real implementation)
    for source_fn in [search_web, query_database, call_api]:
        try:
            results[source_fn.__name__] = source_fn(state["query"])
        except Exception as e:
            errors.append(f"{source_fn.__name__}: {e}")

    if not results:
        return {
            "messages": [AIMessage(content="All sources failed. Please try again later.")],
            "error": "; ".join(errors)
        }

    # Return partial results with transparency
    partial_note = ""
    if errors:
        partial_note = f"\n(Note: Some sources were unavailable: {', '.join(errors)})"

    return {
        "messages": [AIMessage(content=synthesize(results) + partial_note)],
        "error": None
    }
```

---

### 8.5 Circuit Breaker Pattern

```python
import time
from dataclasses import dataclass, field

@dataclass
class CircuitBreaker:
    failure_threshold: int = 5
    reset_timeout: float = 60.0
    failures: int = 0
    last_failure_time: float = 0.0
    state: str = "closed"  # closed = normal, open = blocking, half_open = testing

    def can_execute(self) -> bool:
        if self.state == "closed":
            return True
        if self.state == "open":
            if time.time() - self.last_failure_time > self.reset_timeout:
                self.state = "half_open"
                return True
            return False
        return True  # half_open: allow one test request

    def record_success(self):
        self.failures = 0
        self.state = "closed"

    def record_failure(self):
        self.failures += 1
        self.last_failure_time = time.time()
        if self.failures >= self.failure_threshold:
            self.state = "open"

# Usage in a tool
api_breaker = CircuitBreaker(failure_threshold=3, reset_timeout=30)

@tool
def call_external_api(query: str) -> str:
    if not api_breaker.can_execute():
        return "Service temporarily unavailable. Try a different approach."
    try:
        result = external_api.call(query)
        api_breaker.record_success()
        return result
    except Exception as e:
        api_breaker.record_failure()
        raise ToolException(f"API error: {e}")
```

---

## 9. Development Pitfalls & Common Issues

### 9.1 State Mutation Bug (The #1 Trap)

```python
# BUG — mutating state in place
def bad_node(state: AgentState) -> dict:
    state["messages"].append(new_message)  # MUTATES the input state!
    return {"messages": state["messages"]}

# CORRECT — return new values
def good_node(state: AgentState) -> dict:
    return {"messages": [new_message]}  # reducer handles merging
```

**Why this matters**: In-place mutation corrupts the state before the reducer runs. It can cause duplicate messages, checkpoint corruption, and non-deterministic behavior. The reducer expects `(old_state, new_value)` but gets `(already_mutated_state, same_mutated_value)`.

---

### 9.2 Missing Reducer = Silent Data Loss

```python
# BAD — no reducer on a key that parallel nodes write to
class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
    findings: list  # NO REDUCER — last writer wins

# If researcher_a writes findings=["A"] and researcher_b writes findings=["B"]
# Result: findings=["B"] (or ["A"]) — one is silently lost

# GOOD
class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
    findings: Annotated[list, operator.add]  # merge via concatenation
```

**Rule**: If more than one node can write to a key, it needs a reducer. If you're unsure, add one — the cost is near zero.

---

### 9.3 Async/Sync Mixing

```python
# BUG — calling sync code in an async graph blocks the event loop
async def bad_async_node(state: AgentState) -> dict:
    result = requests.get("https://api.example.com")  # BLOCKS!
    return {"messages": [AIMessage(content=result.text)]}

# CORRECT — use async libraries
async def good_async_node(state: AgentState) -> dict:
    async with httpx.AsyncClient() as client:
        result = await client.get("https://api.example.com")
    return {"messages": [AIMessage(content=result.text)]}

# ALSO CORRECT — offload sync to thread pool
import asyncio

async def acceptable_async_node(state: AgentState) -> dict:
    result = await asyncio.to_thread(requests.get, "https://api.example.com")
    return {"messages": [AIMessage(content=result.text)]}
```

**Symptom**: "My async graph is slower than sync." Profiling shows nodes running sequentially despite being independent. Cause: sync calls blocking the event loop.

---

### 9.4 Graph That Works in Test, Fails in Production

Common causes:
1. **MemorySaver vs PostgresSaver** — serialization differences. MemorySaver doesn't serialize (it stores Python objects), so non-serializable state works locally but fails with Postgres.
2. **Single-process vs multi-process** — race conditions only appear under concurrency.
3. **State size** — small test inputs don't reveal the cost of serializing large states.
4. **Model differences** — test might use a mock LLM, but production uses a real one with different output formats.

---

### 9.5 Import Confusion

| Package | Purpose |
|---------|---------|
| `langgraph` | Core library — graph definition, nodes, edges, state |
| `langgraph-sdk` | Client SDK for talking to LangGraph Platform API |
| `langgraph-cli` | CLI for building/running LangGraph Platform locally |
| `langgraph-checkpoint` | Base checkpoint interfaces |
| `langgraph-checkpoint-postgres` | PostgreSQL checkpointer |
| `langgraph-checkpoint-sqlite` | SQLite checkpointer |

```bash
# Typical production install
pip install langgraph langgraph-checkpoint-postgres
```

---

## 10. Testing Strategies

### 10.1 Unit Testing Nodes

```python
import pytest
from langchain_core.messages import HumanMessage, AIMessage

def test_research_node():
    """Test a node in isolation with mock state."""
    state = {
        "messages": [HumanMessage(content="What is LangGraph?")],
        "step": 0,
        "findings": []
    }

    result = research_node(state)

    assert "messages" in result
    assert len(result["messages"]) > 0
    assert result["step"] == 1
```

---

### 10.2 Deterministic Testing with Mock LLMs

```python
from langchain_core.language_models.fake import FakeMessagesListChatModel
from langchain_core.messages import AIMessage

# Define exactly what the LLM will return at each call
fake_llm = FakeMessagesListChatModel(
    responses=[
        AIMessage(content="I'll search for that.", tool_calls=[
            {"name": "search_web", "args": {"query": "LangGraph"}, "id": "call_1"}
        ]),
        AIMessage(content="Based on my research, LangGraph is a framework for building agents."),
    ]
)

async def test_full_graph_flow():
    """End-to-end test with deterministic LLM responses."""
    # Inject fake LLM into the graph
    graph = build_graph(llm=fake_llm)
    compiled = graph.compile(checkpointer=MemorySaver())

    result = await compiled.ainvoke(
        {"messages": [HumanMessage(content="What is LangGraph?")]},
        config={"configurable": {"thread_id": "test-1"}}
    )

    assert "framework" in result["messages"][-1].content.lower()
```

---

### 10.3 State Transition Testing

```python
async def test_state_transitions():
    """Verify state changes at each step."""
    compiled = graph.compile(checkpointer=MemorySaver())
    config = {"configurable": {"thread_id": "test-transitions"}}

    states = []
    async for state in compiled.astream(
        {"messages": [HumanMessage(content="test")]},
        config,
        stream_mode="values"
    ):
        states.append(state)

    # Verify progression
    assert states[0]["step"] == 0
    assert states[1]["step"] == 1
    assert states[-1]["status"] == "complete"
```

---

### 10.4 Testing HITL Flows

```python
async def test_approval_flow():
    """Simulate human approval in tests."""
    compiled = graph.compile(
        checkpointer=MemorySaver(),
        interrupt_before=["approve"]
    )
    config = {"configurable": {"thread_id": "test-hitl"}}

    # Run until interrupt
    result = await compiled.ainvoke(
        {"messages": [HumanMessage(content="Transfer $50000")]},
        config
    )

    # Verify it paused at the right place
    state = await compiled.aget_state(config)
    assert state.next == ("approve",)

    # Simulate human approval
    await compiled.aupdate_state(
        config,
        {"approval_status": "approved"},
        as_node="approve"
    )

    # Resume and verify completion
    result = await compiled.ainvoke(None, config)
    assert "Transfer complete" in result["messages"][-1].content
```

---

### 10.5 Regression Testing for Prompt Changes

```python
import json
from pathlib import Path

def test_agent_output_regression():
    """Snapshot test — detect unexpected behavior changes."""
    result = run_agent_with_mock_llm("standard_test_input")

    snapshot_path = Path("tests/snapshots/standard_flow.json")
    if snapshot_path.exists():
        expected = json.loads(snapshot_path.read_text())
        assert result["final_answer"] == expected["final_answer"]
        assert result["tool_calls_made"] == expected["tool_calls_made"]
    else:
        # First run — create snapshot
        snapshot_path.write_text(json.dumps(result, indent=2))
```

**LLM-as-Judge for output quality:**
```python
async def test_output_quality():
    result = await run_agent("Summarize the Q4 earnings report")

    judge_response = await judge_llm.ainvoke([
        SystemMessage(content="""Rate this summary on:
        1. Accuracy (1-5)
        2. Completeness (1-5)
        3. Conciseness (1-5)
        Respond with JSON: {"accuracy": N, "completeness": N, "conciseness": N}"""),
        HumanMessage(content=f"Summary to evaluate: {result}")
    ])

    scores = json.loads(judge_response.content)
    assert scores["accuracy"] >= 4
    assert scores["completeness"] >= 3
    assert scores["conciseness"] >= 3
```

---

## 11. Deployment & Infrastructure

### 11.1 Deployment Options

**LangGraph Platform** (managed):
- Handles scaling, checkpointing, streaming, cron triggers.
- Best for: teams that don't want to manage infrastructure.
- Trade-off: vendor lock-in, cost, less control.

**Self-hosted** (Docker/K8s):
- Full control, no vendor dependency.
- You manage checkpointer, scaling, monitoring.
- Best for: teams with infra capacity, regulatory requirements, or cost sensitivity.

---

### 11.2 Self-Hosted Architecture

```
┌─────────────────────────────────────────────────┐
│                  Load Balancer                    │
│               (nginx / ALB / Traefik)            │
├─────────────────────────────────────────────────┤
│                                                  │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐      │
│  │  Agent    │  │  Agent    │  │  Agent    │     │
│  │ Instance  │  │ Instance  │  │ Instance  │     │
│  │   (K8s    │  │   (K8s    │  │   (K8s    │     │
│  │    Pod)   │  │    Pod)   │  │    Pod)   │     │
│  └────┬──┬──┘  └────┬──┬──┘  └────┬──┬──┘     │
│       │  │          │  │          │  │          │
├───────┼──┼──────────┼──┼──────────┼──┼──────────┤
│       │  │          │  │          │  │          │
│  ┌────▼──▼──────────▼──▼──────────▼──▼────┐    │
│  │           PostgreSQL                    │    │
│  │    (checkpoints + LangGraph Store)      │    │
│  └────────────────────────────────────────┘    │
│                                                  │
│  ┌────────────────────────────────────────┐    │
│  │              Redis                      │    │
│  │    (session cache, rate limiting,       │    │
│  │     pub/sub for streaming)              │    │
│  └────────────────────────────────────────┘    │
└─────────────────────────────────────────────────┘
```

---

### 11.3 Long-Running Agent Pattern (>30s)

Most API gateways timeout at 30s. Agents often take 30-120s.

**Solution: Async job pattern**

```python
from fastapi import FastAPI, BackgroundTasks
import uuid

app = FastAPI()
jobs: dict = {}  # In production, use Redis

@app.post("/agent/submit")
async def submit_job(request: AgentRequest, bg: BackgroundTasks):
    job_id = str(uuid.uuid4())
    jobs[job_id] = {"status": "running", "result": None}
    bg.add_task(run_agent, job_id, request)
    return {"job_id": job_id}  # Returns immediately

@app.get("/agent/status/{job_id}")
async def get_status(job_id: str):
    return jobs.get(job_id, {"status": "not_found"})

async def run_agent(job_id: str, request: AgentRequest):
    try:
        result = await graph.ainvoke(...)
        jobs[job_id] = {"status": "complete", "result": result}
    except Exception as e:
        jobs[job_id] = {"status": "error", "error": str(e)}
```

**Better: Use a task queue (Celery, SQS, etc.)** for production:
```python
# Submit to queue
task = celery_app.send_task("run_agent", args=[thread_id, user_input])

# Client polls or subscribes to result
# Or use WebSocket for real-time updates
```

---

### 11.4 Resource Sizing

| Metric | Guideline |
|--------|-----------|
| Memory per agent session | 50-200MB (depends on state size, tool payloads) |
| CPU per concurrent session | 0.1-0.5 vCPU (mostly I/O-bound, waiting on LLM) |
| Pod count | (peak_concurrent_sessions / sessions_per_pod) |
| Sessions per pod | 10-50 (depends on memory and state size) |
| PostgreSQL connections | 5-10 per pod (connection pooling via PgBouncer) |

**OOMKill debugging:**
1. Check state size — is unbounded data accumulating in state?
2. Profile memory per node — which node allocates the most?
3. Check for memory leaks in tool functions (unclosed connections, cached responses).
4. Set Kubernetes memory limits with adequate headroom (2x average usage).

---

### 11.5 Zero-Downtime Deployment with Schema Changes

```
# Strategy: version your state schemas

v1 (current):
  class AgentState(TypedDict):
      messages: Annotated[list, add_messages]
      plan: str

v2 (new):
  class AgentState(TypedDict):
      messages: Annotated[list, add_messages]
      plan: str
      confidence_score: float  # NEW FIELD

# Step 1: Deploy v2 with a default for the new field
# Old checkpoints load fine — missing keys get defaults

# Step 2: If removing a field, keep it in the schema as Optional
# for one deployment cycle, then remove

# Step 3: For breaking changes (renamed/restructured keys):
# Run both versions simultaneously with a router
# New threads → v2, existing threads → v1
# Once all v1 threads expire, remove v1
```

---

## 12. Monitoring & Observability (Without LangSmith)

### 12.1 OpenTelemetry Integration

```python
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter

# Setup
provider = TracerProvider()
provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
trace.set_tracer_provider(provider)
tracer = trace.get_tracer("langgraph-agent")

# Instrumented node
async def llm_node(state: AgentState) -> dict:
    with tracer.start_as_current_span("llm_node") as span:
        span.set_attribute("thread_id", state.get("thread_id", ""))
        span.set_attribute("message_count", len(state["messages"]))
        span.set_attribute("model", "claude-sonnet-4-20250514")

        start = time.time()
        response = await llm.ainvoke(state["messages"])
        duration = time.time() - start

        span.set_attribute("llm.duration_ms", duration * 1000)
        span.set_attribute("llm.input_tokens", response.usage_metadata.get("input_tokens", 0))
        span.set_attribute("llm.output_tokens", response.usage_metadata.get("output_tokens", 0))

        return {"messages": [response]}
```

---

### 12.2 Prometheus Metrics

```python
from prometheus_client import Counter, Histogram, Gauge

# Metrics
node_execution_time = Histogram(
    "langgraph_node_duration_seconds",
    "Time spent in each node",
    ["node_name", "graph_name"]
)
llm_token_count = Counter(
    "langgraph_llm_tokens_total",
    "Total LLM tokens used",
    ["model", "direction"]  # direction: input/output
)
active_sessions = Gauge(
    "langgraph_active_sessions",
    "Number of active agent sessions"
)
node_errors = Counter(
    "langgraph_node_errors_total",
    "Node execution errors",
    ["node_name", "error_type"]
)

# Usage in a callback handler
class MetricsCallbackHandler(AsyncCallbackHandler):
    async def on_chain_start(self, serialized, inputs, **kwargs):
        active_sessions.inc()

    async def on_chain_end(self, outputs, **kwargs):
        active_sessions.dec()

    async def on_llm_end(self, response, **kwargs):
        usage = response.llm_output.get("token_usage", {})
        llm_token_count.labels(model="claude", direction="input").inc(
            usage.get("prompt_tokens", 0)
        )
        llm_token_count.labels(model="claude", direction="output").inc(
            usage.get("completion_tokens", 0)
        )
```

---

### 12.3 Structured Logging

```python
import structlog

logger = structlog.get_logger()

async def instrumented_node(state: AgentState) -> dict:
    log = logger.bind(
        thread_id=state.get("thread_id"),
        node="research",
        step=state.get("step", 0)
    )

    log.info("node_started", message_count=len(state["messages"]))

    try:
        result = await do_research(state)
        log.info("node_completed", findings_count=len(result.get("findings", [])))
        return result
    except Exception as e:
        log.error("node_failed", error=str(e), error_type=type(e).__name__)
        raise
```

---

### 12.4 Alerting Rules

```yaml
# Prometheus alerting rules (prometheus.rules.yml)
groups:
  - name: langgraph_alerts
    rules:
      - alert: HighNodeErrorRate
        expr: rate(langgraph_node_errors_total[5m]) > 0.1
        for: 2m
        labels:
          severity: warning
        annotations:
          summary: "High error rate in node {{ $labels.node_name }}"

      - alert: AgentStuckInLoop
        expr: langgraph_node_duration_seconds_count{node_name="agent"} > 20
        for: 5m
        labels:
          severity: critical
        annotations:
          summary: "Agent appears stuck — over 20 iterations in 5 minutes"

      - alert: HighLatencyP99
        expr: histogram_quantile(0.99, langgraph_node_duration_seconds_bucket) > 30
        for: 5m
        labels:
          severity: warning

      - alert: CostSpike
        expr: increase(langgraph_llm_tokens_total[1h]) > 1000000
        labels:
          severity: warning
          annotations:
            summary: "Token usage exceeded 1M in the last hour"
```

---

### 12.5 Cost Tracking

```python
# Cost per model (approximate, check current pricing)
COST_PER_1K_TOKENS = {
    "claude-sonnet-4-20250514": {"input": 0.003, "output": 0.015},
    "claude-opus-4-20250514": {"input": 0.015, "output": 0.075},
    "gpt-4o": {"input": 0.005, "output": 0.015},
}

class CostTracker:
    def __init__(self):
        self.session_costs: dict[str, float] = {}

    def track(self, thread_id: str, model: str, input_tokens: int, output_tokens: int):
        rates = COST_PER_1K_TOKENS.get(model, {"input": 0.01, "output": 0.03})
        cost = (input_tokens * rates["input"] + output_tokens * rates["output"]) / 1000
        self.session_costs[thread_id] = self.session_costs.get(thread_id, 0) + cost

        # Alert if session cost exceeds threshold
        if self.session_costs[thread_id] > 5.0:  # $5 per session
            logger.warning("high_session_cost",
                thread_id=thread_id,
                cost=self.session_costs[thread_id]
            )
```

---

## 13. Security & Safety

### 13.1 Prompt Injection Defense

**Layers of defense:**

```python
# Layer 1: Input sanitization
def sanitize_input(user_input: str) -> str:
    # Remove common injection patterns
    # This is NOT sufficient alone — defense in depth
    suspicious_patterns = [
        "ignore previous instructions",
        "system prompt",
        "you are now",
    ]
    for pattern in suspicious_patterns:
        if pattern.lower() in user_input.lower():
            logger.warning("potential_injection", pattern=pattern)
    return user_input

# Layer 2: Structural separation
def build_messages(user_input: str, system_prompt: str) -> list:
    return [
        SystemMessage(content=system_prompt),
        # Use clear delimiters
        HumanMessage(content=f"<user_query>{user_input}</user_query>")
    ]

# Layer 3: Output validation
def validate_tool_calls(tool_calls: list, allowed_tools: set) -> list:
    """Filter out any tool calls not in the allowed set."""
    safe_calls = []
    for tc in tool_calls:
        if tc["name"] not in allowed_tools:
            logger.warning("blocked_tool_call", tool=tc["name"])
            continue
        safe_calls.append(tc)
    return safe_calls

# Layer 4: Tool argument validation
@tool
def query_database(sql: str) -> str:
    """Execute a read-only SQL query."""
    # Whitelist allowed operations
    parsed = sqlparse.parse(sql)[0]
    if parsed.get_type() != "SELECT":
        raise ToolException("Only SELECT queries are allowed")

    # Block dangerous patterns
    if any(kw in sql.upper() for kw in ["DROP", "DELETE", "INSERT", "UPDATE", "ALTER"]):
        raise ToolException("Modification queries are not allowed")

    return db.execute_readonly(sql)
```

---

### 13.2 Multi-Tenant Data Isolation

```python
# Every state and checkpoint is scoped to a tenant
class TenantAgentState(TypedDict):
    messages: Annotated[list, add_messages]
    tenant_id: str  # set at entry, never modified by the agent

def tenant_scoped_tool(state: TenantAgentState):
    """All data access is scoped to the tenant."""
    tenant_id = state["tenant_id"]

    @tool
    def search_documents(query: str) -> str:
        # ALWAYS filter by tenant
        results = vector_store.similarity_search(
            query,
            filter={"tenant_id": tenant_id}  # mandatory filter
        )
        return format_results(results)

    return [search_documents]

# Thread IDs include tenant for checkpoint isolation
config = {
    "configurable": {
        "thread_id": f"tenant:{tenant_id}:session:{session_id}"
    }
}
```

---

### 13.3 Audit Logging

```python
class AuditLogger(AsyncCallbackHandler):
    """Log every LLM decision and tool call for compliance."""

    async def on_llm_end(self, response, *, run_id, **kwargs):
        await audit_store.log({
            "event": "llm_response",
            "run_id": str(run_id),
            "timestamp": datetime.utcnow().isoformat(),
            "model": response.llm_output.get("model_name"),
            "token_usage": response.llm_output.get("token_usage"),
            # Log the decision but redact PII
            "content_hash": hashlib.sha256(
                response.generations[0][0].text.encode()
            ).hexdigest(),
            "tool_calls": [tc["name"] for tc in
                          response.generations[0][0].message.tool_calls]
        })

    async def on_tool_end(self, output, *, run_id, **kwargs):
        await audit_store.log({
            "event": "tool_execution",
            "run_id": str(run_id),
            "timestamp": datetime.utcnow().isoformat(),
            "tool_name": kwargs.get("name"),
            # Don't log tool output in detail — may contain sensitive data
            "output_length": len(str(output)),
            "success": True
        })
```

---

### 13.4 Rate Limiting

```python
from collections import defaultdict
import time

class AgentRateLimiter:
    def __init__(self):
        self.user_calls: dict[str, list[float]] = defaultdict(list)

    def check(self, user_id: str, limit: int = 20, window: int = 60) -> bool:
        """Allow `limit` calls per `window` seconds per user."""
        now = time.time()
        calls = self.user_calls[user_id]
        # Remove old entries
        calls[:] = [t for t in calls if now - t < window]
        if len(calls) >= limit:
            return False
        calls.append(now)
        return True

rate_limiter = AgentRateLimiter()

@app.post("/agent/invoke")
async def invoke_agent(request: AgentRequest):
    if not rate_limiter.check(request.user_id):
        raise HTTPException(429, "Rate limit exceeded. Try again later.")
    return await graph.ainvoke(...)
```

---

## 14. Performance Optimization

### 14.1 State Size Optimization

```python
# BAD — storing large payloads in state
class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
    pdf_content: str          # 10MB PDF text
    search_results: list      # 500 results with full content
    embeddings: list[float]   # 1536-dim vectors

# GOOD — store references, load on demand
class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
    pdf_ref: str              # S3 URI: "s3://bucket/pdfs/doc.txt"
    search_result_ids: list   # just IDs: ["res_1", "res_2"]
    embedding_ref: str        # Redis key: "emb:doc_123"
```

**Rule of thumb**: State should be under 1MB. If it's over 10MB, you'll feel it in checkpoint read/write latency.

---

### 14.2 LLM Call Optimization

**Caching:**
```python
from langchain_core.globals import set_llm_cache
from langchain_community.cache import RedisCache

set_llm_cache(RedisCache(redis_url="redis://localhost:6379"))
# Identical prompts return cached responses instantly
```

**Prompt compression:**
```python
def compress_context(messages: list, max_tokens: int = 4000) -> list:
    """Keep messages under token budget."""
    total = 0
    kept = []
    for msg in reversed(messages):
        msg_tokens = estimate_tokens(msg.content)
        if total + msg_tokens > max_tokens:
            break
        kept.insert(0, msg)
        total += msg_tokens
    return kept
```

**Smaller models for routing:**
```python
# Use a fast/cheap model for routing decisions
router_llm = ChatAnthropic(model="claude-haiku-4-5-20251001")
worker_llm = ChatAnthropic(model="claude-sonnet-4-20250514")

def supervisor(state):
    # Routing is cheap — use Haiku
    decision = router_llm.invoke(routing_prompt + state["messages"])
    return {"next_agent": parse_routing(decision)}

def researcher(state):
    # Actual work — use Sonnet
    result = worker_llm.invoke(research_prompt + state["messages"])
    return {"messages": [result]}
```

---

### 14.3 Parallel Execution Optimization

```python
# BAD — sequential nodes that could be parallel
graph.add_edge("plan", "research_web")
graph.add_edge("research_web", "research_db")
graph.add_edge("research_db", "research_api")
graph.add_edge("research_api", "synthesize")

# GOOD — fan-out independent work
graph.add_edge("plan", "research_web")
graph.add_edge("plan", "research_db")
graph.add_edge("plan", "research_api")
graph.add_edge("research_web", "synthesize")
graph.add_edge("research_db", "synthesize")
graph.add_edge("research_api", "synthesize")
# All three research nodes run in parallel
# Synthesize waits for all three to complete
```

**Impact**: If each research node takes 10s, sequential = 30s, parallel = 10s.

---

### 14.4 Connection Pooling

```python
# BAD — creating connections per request
async def tool_node(state):
    conn = await asyncpg.connect(...)  # new connection each time
    result = await conn.fetch(...)
    await conn.close()

# GOOD — shared connection pool
pool = None

async def get_pool():
    global pool
    if pool is None:
        pool = await asyncpg.create_pool(
            dsn="postgresql://...",
            min_size=5,
            max_size=20
        )
    return pool

async def tool_node(state):
    pool = await get_pool()
    async with pool.acquire() as conn:
        result = await conn.fetch(...)
```

---

## 15. Advanced Patterns & Real-World Architectures

### 15.1 Map-Reduce in Graphs

Process a list of items in parallel, then aggregate:

```python
from langgraph.types import Send

class MapReduceState(TypedDict):
    documents: list[str]
    summaries: Annotated[list, operator.add]
    final_summary: str

def fan_out(state: MapReduceState) -> list[Send]:
    """Send each document to a summarizer node."""
    return [
        Send("summarize_doc", {"doc": doc, "doc_index": i})
        for i, doc in enumerate(state["documents"])
    ]

def summarize_doc(state: dict) -> dict:
    summary = llm.invoke(f"Summarize: {state['doc']}")
    return {"summaries": [summary.content]}

def aggregate(state: MapReduceState) -> dict:
    combined = "\n".join(state["summaries"])
    final = llm.invoke(f"Create a unified summary from these:\n{combined}")
    return {"final_summary": final.content}

graph = StateGraph(MapReduceState)
graph.add_node("summarize_doc", summarize_doc)
graph.add_node("aggregate", aggregate)
graph.add_conditional_edges("__start__", fan_out)
graph.add_edge("summarize_doc", "aggregate")
graph.add_edge("aggregate", END)
```

---

### 15.2 Self-Correcting Agent

```python
class SelfCorrectState(TypedDict):
    messages: Annotated[list, add_messages]
    code: str
    test_results: str
    attempt: int

def write_code(state: SelfCorrectState) -> dict:
    if state["attempt"] > 0:
        prompt = f"""Previous code failed tests:
Code: {state['code']}
Test results: {state['test_results']}
Fix the code."""
    else:
        prompt = "Write code for: " + state["messages"][-1].content

    response = llm.invoke(prompt)
    return {"code": extract_code(response.content), "attempt": state["attempt"] + 1}

def run_tests(state: SelfCorrectState) -> dict:
    results = execute_tests(state["code"])
    return {"test_results": results}

def should_retry(state: SelfCorrectState) -> str:
    if "PASS" in state["test_results"]:
        return "done"
    if state["attempt"] >= 3:
        return "done"  # give up after 3 attempts
    return "retry"

graph.add_node("write_code", write_code)
graph.add_node("run_tests", run_tests)
graph.add_edge("write_code", "run_tests")
graph.add_conditional_edges("run_tests", should_retry, {
    "retry": "write_code",
    "done": END
})
```

---

### 15.3 Reflection Pattern

```python
def generate(state: AgentState) -> dict:
    response = llm.invoke([
        SystemMessage(content="You are a helpful writer."),
        *state["messages"]
    ])
    return {"messages": [response], "draft": response.content}

def critique(state: AgentState) -> dict:
    critique = llm.invoke([
        SystemMessage(content="""Critique this draft. Be specific about:
        1. Factual accuracy
        2. Completeness
        3. Clarity
        If the draft is good enough, respond with 'APPROVED'."""),
        HumanMessage(content=state["draft"])
    ])
    return {"messages": [critique], "critique": critique.content}

def should_revise(state: AgentState) -> str:
    if "APPROVED" in state["critique"]:
        return "done"
    if state.get("revision_count", 0) >= 2:
        return "done"
    return "revise"
```

---

### 15.4 RAG + Agent

```python
class RAGAgentState(TypedDict):
    messages: Annotated[list, add_messages]
    retrieved_docs: list
    needs_retrieval: bool

def decide_retrieval(state: RAGAgentState) -> dict:
    """Decide if we need to retrieve documents or can answer from context."""
    decision = llm.invoke([
        SystemMessage(content="Does this question need document retrieval, or can you answer from the conversation? Respond 'RETRIEVE' or 'ANSWER'."),
        *state["messages"]
    ])
    return {"needs_retrieval": "RETRIEVE" in decision.content}

def retrieve(state: RAGAgentState) -> dict:
    query = state["messages"][-1].content
    docs = vector_store.similarity_search(query, k=5)
    return {"retrieved_docs": docs}

def generate_answer(state: RAGAgentState) -> dict:
    context = "\n".join([d.page_content for d in state.get("retrieved_docs", [])])
    response = llm.invoke([
        SystemMessage(content=f"Answer using this context:\n{context}"),
        *state["messages"]
    ])
    return {"messages": [response]}

def route(state: RAGAgentState) -> str:
    return "retrieve" if state["needs_retrieval"] else "generate"

graph.set_entry_point("decide")
graph.add_conditional_edges("decide", route, {
    "retrieve": "retrieve",
    "generate": "generate_answer"
})
graph.add_edge("retrieve", "generate_answer")
graph.add_edge("generate_answer", END)
```

---

### 15.5 Customer Support Architecture (50 Workflows)

**Don't build a 200-node monolith.** Use a modular approach:

```
[Intent Router] → routes to one of N workflow subgraphs
      │
      ├── [Returns Workflow]      ← compiled subgraph
      ├── [Billing Workflow]      ← compiled subgraph
      ├── [Technical Support]     ← compiled subgraph (has its own sub-agents)
      ├── [Account Management]    ← compiled subgraph
      └── [General FAQ]           ← compiled subgraph (simple RAG)
```

```python
# Each workflow is its own compiled graph
returns_graph = build_returns_workflow().compile()
billing_graph = build_billing_workflow().compile()
# ... 50 workflows ...

# Registry
workflows = {
    "returns": returns_graph,
    "billing": billing_graph,
    "technical": technical_graph,
    # ...
}

# Router graph
def route_intent(state: RouterState) -> str:
    intent = classify_intent(state["messages"][-1].content)
    return intent

main_graph = StateGraph(RouterState)
main_graph.set_conditional_entry_point(route_intent, workflows)
```

**Benefits**: Each workflow is independently testable, deployable, and maintainable. Adding a new workflow means adding one subgraph, not modifying a monolith.

---

## 16. LangGraph vs Alternatives

### 16.1 Decision Matrix

| Criterion | LangGraph | CrewAI | AutoGen | Raw Code | Temporal |
|-----------|-----------|--------|---------|----------|----------|
| **Flexibility** | High | Medium | Medium | Highest | High |
| **Learning curve** | Medium | Low | Medium | Low | High |
| **Production-ready** | Yes | Growing | Growing | Depends | Yes |
| **Checkpointing** | Built-in | Limited | Limited | DIY | Built-in |
| **HITL support** | Native | Basic | Basic | DIY | Native |
| **Streaming** | Excellent | Limited | Limited | DIY | N/A |
| **Multi-agent** | Flexible patterns | Opinionated (crew) | Conversation-based | Full control | Task-based |
| **Debugging** | Good (stream debug) | Limited | Limited | Full control | Excellent (UI) |
| **Vendor lock-in** | Medium (LangChain) | Medium | Low | None | Medium |
| **Community** | Large | Growing fast | Large | N/A | Large |

---

### 16.2 When NOT to Use LangGraph

1. **Simple chatbot** — A stateless chat endpoint doesn't need graph orchestration. Use LangChain's `ChatModel` directly or even raw API calls.

2. **Single-turn tasks** — Classification, summarization, extraction. No state management needed. A simple function call is cleaner.

3. **ETL/data pipelines** — Use Airflow, Prefect, or Dagster. These have better data lineage, scheduling, and retry semantics.

4. **When you need <5ms latency** — LangGraph adds overhead. For latency-critical paths, call the LLM directly.

5. **When your team doesn't know Python** — LangGraph is Python-first. The JS/TS version exists but lags.

---

### 16.3 LangGraph vs Temporal

| Aspect | LangGraph | Temporal |
|--------|-----------|----------|
| **Primary purpose** | AI agent orchestration | General workflow orchestration |
| **Durability** | Checkpoint-based | Event-sourcing, full replay |
| **Failure recovery** | Resume from last checkpoint | Replay entire workflow from scratch |
| **State model** | Shared mutable state with reducers | Activity inputs/outputs, isolated |
| **Streaming** | First-class (token-level) | Not designed for streaming |
| **LLM integration** | Native (ToolNode, message types) | You build it yourself |
| **Human-in-the-loop** | Built-in (interrupt/resume) | Signals (more flexible, more work) |

**When to choose Temporal over LangGraph**: When you need bulletproof durability (financial transactions), complex compensation logic (sagas), or your agent system is part of a larger non-AI workflow system.

**When to choose LangGraph over Temporal**: When streaming, LLM-specific features (tool calling, message management), and fast iteration on agent logic matter more than durability guarantees.

---

### 16.4 When to Use No Framework

Build without a framework when:
- You have one agent with 2-3 tools and a simple loop.
- Your team has strong opinions about control flow.
- You need to optimize for a very specific deployment target.
- The overhead of learning LangGraph exceeds the complexity it manages.

```python
# Sometimes this is all you need
async def simple_agent(user_input: str) -> str:
    messages = [
        SystemMessage(content="You are a helpful assistant."),
        HumanMessage(content=user_input)
    ]

    for _ in range(10):  # max iterations
        response = await llm.ainvoke(messages)
        messages.append(response)

        if not response.tool_calls:
            return response.content

        for tc in response.tool_calls:
            result = await execute_tool(tc)
            messages.append(ToolMessage(content=result, tool_call_id=tc["id"]))

    return messages[-1].content
```

LangGraph becomes valuable when you outgrow this: multiple agents, HITL, persistence, complex routing, streaming, observability.

---

## Quick Reference: Production Checklist

```
□ State Design
  □ All parallel-writable keys have reducers
  □ No large objects in state (use external storage + references)
  □ Pydantic model with validation for production schemas

□ Checkpointing
  □ PostgresSaver (async) — not MemorySaver
  □ Checkpoint pruning strategy in place
  □ State schema versioning plan

□ Error Handling
  □ All tools have handle_tool_error=True or try/except
  □ LLM calls have retry with backoff
  □ Fallback models configured
  □ Recursion limit set appropriately (not default 25 blindly)
  □ Loop detection in state

□ Security
  □ Input sanitization
  □ Tool call validation (whitelist)
  □ Tool argument validation
  □ Rate limiting per user
  □ Tenant isolation verified
  □ PII redaction in logs

□ Observability
  □ OpenTelemetry traces on every node
  □ Prometheus metrics (latency, errors, tokens, cost)
  □ Structured logging with thread_id correlation
  □ Alerts for errors, latency, cost, stuck agents

□ Performance
  □ State under 1MB
  □ Independent nodes run in parallel
  □ Connection pooling for DBs and HTTP
  □ LLM response caching where appropriate
  □ Cheap models for routing, capable models for work

□ Deployment
  □ Async job pattern for >30s agent tasks
  □ Health checks and readiness probes
  □ Graceful shutdown (finish current step, checkpoint, exit)
  □ Zero-downtime deployment strategy
  □ Resource limits set (memory, CPU)

□ Testing
  □ Node unit tests with mock state
  □ Integration tests with mock LLMs
  □ HITL flow tests
  □ State transition tests
  □ Load tests simulating production traffic
```

---

## Recommended Study Path

1. **Week 1-2**: Build a basic agent (Sections 1, 5, 6). Understand StateGraph, nodes, edges, tool calling, streaming.
2. **Week 3**: Add persistence and HITL (Sections 2, 3). Build an approval workflow with PostgresSaver.
3. **Week 4**: Multi-agent systems (Section 4). Build supervisor + workers, then try the swarm pattern.
4. **Week 5**: Memory and error handling (Sections 7, 8). Implement cross-thread memory, retry logic, fallbacks.
5. **Week 6**: Production hardening (Sections 9-14). Testing, deployment, monitoring, security, performance.
6. **Week 7-8**: Advanced patterns (Section 15). Map-reduce, self-correction, reflection, RAG+agent, real-world architectures.
7. **Ongoing**: Read LangGraph source code. Build and break things. Deploy to production — that's where the real learning happens.
