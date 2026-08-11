# AI Agents: Learning Resources

Organized by topic map section. Resources marked with a star are the best starting point for each topic.

---

## Living GitHub Repos (Actively Updated)

Curated awesome lists and paper collections that stay current. Star the top 5 and check monthly.

### Hands-On Tutorial Collection (NirDiamant)

Unlike most awesome lists (which are link directories), these are **executable textbooks** — clone, run, learn. Progressive difficulty with runnable Jupyter notebooks.

| Repo | Stars | Covers |
|------|-------|--------|
| [NirDiamant/GenAI_Agents](https://github.com/NirDiamant/GenAI_Agents) | ~7.2k | Agent implementations: foundational (ReAct, tool-use) → intermediate (multi-agent, RAG agents) → advanced (self-improving, orchestration, eval) |
| [NirDiamant/RAG_Techniques](https://github.com/NirDiamant/RAG_Techniques) | ~11.8k | RAG implementations from basic to advanced; runnable notebooks |
| [NirDiamant/Prompt_Engineering](https://github.com/NirDiamant/Prompt_Engineering) | ~3.5k | Prompt engineering techniques with implementations |
| [NirDiamant/Agent_Memory_Techniques](https://github.com/NirDiamant/Agent_Memory_Techniques) | ~600 | Agent memory patterns including Letta/MemGPT notebooks |
| [NirDiamant/agents-towards-production](https://github.com/NirDiamant/agents-towards-production) | ~19k | Production agent stack: orchestration, memory, observability, deployment, security |

### Hands-On Courses & Cookbooks

Structured courses and official vendor cookbooks with runnable code.

| Repo | Stars | Covers |
|------|-------|--------|
| [microsoft/ai-agents-for-beginners](https://github.com/microsoft/ai-agents-for-beginners) | High | 12-lesson course; written guide + video + Python code; Microsoft Agent Framework + Azure AI Foundry |
| [anthropics/claude-cookbooks](https://github.com/anthropics/claude-cookbooks) | Growing | Official Anthropic agent patterns: sub-agents, multi-agent orchestration, memory, tool use |
| [openai/openai-cookbook](https://github.com/openai/openai-cookbook) (agents section) | Very high | Official OpenAI agent recipes: Orchestrating_agents, Swarm patterns (routines + handoffs) |
| [microsoft/AgenticCookBook](https://github.com/microsoft/AgenticCookBook) | Growing | Microsoft's official agentic cookbook; AutoGen/MAF framework |
| [huggingface/agents-course](https://github.com/huggingface/agents-course) | Growing | Free 12-week course; smolagents + LangGraph + LlamaIndex |
| [FareedKhan-dev/all-agentic-architectures](https://github.com/FareedKhan-dev/all-agentic-architectures) | ~3.1k | 35 agentic architectures as runnable Python library + 17-task benchmark leaderboard |
| [victordibia/designing-multiagent-systems](https://github.com/victordibia/designing-multiagent-systems) | Growing | Book companion by AutoGen core maintainer; picoagents, browser agents, type-safe workflows |
| [nerdai/llm-agents-from-scratch](https://github.com/nerdai/llm-agents-from-scratch) | Growing | Build an agent framework from scratch (MCP, Skills, A2A) to understand internals |
| [talkpython/agentic-ai-for-python-course](https://github.com/talkpython/agentic-ai-for-python-course) | Growing | Talk Python course materials for agentic AI |
| [Marktechpost/AI-Agents-Projects-Tutorials](https://github.com/Marktechpost/AI-Agents-Projects-Tutorials) | Growing | Multi-agent, memory, planning notebooks using LangGraph + Claude + Mistral |

### Major Agent Projects (Reference Implementations)

Landmark projects worth studying for architecture and patterns, not just using.

| Repo | Stars | What | Why Study It |
|------|-------|------|--------------|
| [Significant-Gravitas/AutoGPT](https://github.com/significant-gravitas/autogpt) | ~165k | The original autonomous agent; now a platform with visual builder + marketplace | Historical landmark; most-starred agent project |
| [langflow-ai/langflow](https://github.com/langflow-ai/langflow) | ~146k | Visual drag-and-drop agent builder; DataStax's IDE for LangChain/LangGraph | Visual builder paradigm; MCP built in |
| [langgenius/dify](https://github.com/langgenius/dify) | ~136k | Production agentic workflow platform; full-stack TypeScript | All-in-one prototype-to-production |
| [geekan/MetaGPT](https://github.com/geekan/MetaGPT) | High | Multi-agent framework; agents as software company roles (PM, architect, engineer) | Influential multi-agent paradigm |
| [assafelovic/gpt-researcher](https://github.com/assafelovic/gpt-researcher) | ~27.8k | Autonomous deep research agent; web + local with citations | First open deep research agent |
| [huggingface/smolagents](https://github.com/huggingface/smolagents) | ~27.8k | Minimal agent framework — agents that think in code; ~1000 lines core | Code-based agents vs JSON tool calls |
| [yoheinakajima/babyagi](https://github.com/yoheinakajima/babyagi) | ~20k | First minimal task-driven autonomous agent (2023); archived Sept 2024 | Historical; influenced everything after it |

### Learning Roadmaps

| Repo | Stars | Description |
|------|-------|-------------|
| [rohitg00/ai-engineering-from-scratch](https://github.com/rohitg00/ai-engineering-from-scratch) | ~7.5k | 503-lesson free curriculum; Phase 15 covers autonomous agent systems |
| [Haozhe-Xing/agent_learning](https://github.com/Haozhe-Xing/agent_learning) | Growing | Systematic tutorial: LLM → RAG → tools → MCP → multi-agent → agentic RL; auto-tracks daily arXiv |
| [i10s/ai-agents-2025-roadmap](https://github.com/i10s/ai-agents-2025-roadmap) | Growing | 9-step roadmap: design patterns → memory → multi-agent → RAG → real-world workflows |
| [DAIR-AI/Prompt-Engineering-Guide](https://github.com/dair-ai/Prompt-Engineering-Guide) | ~72k | Comprehensive prompt engineering guide; includes ReAct agent prompting section |

### Integration & Tooling

| Repo | Stars | Description |
|------|-------|-------------|
| [composio](https://github.com/composio-tools/composio) | Growing | 1000+ tool integrations (Gmail, Salesforce, GitHub etc.) for agents |
| [phidata (now Agno)](https://github.com/agno-agi/phidata) | Growing | Multi-modal agents with memory, knowledge, tools, reasoning; beautiful Agent UI |
| [julep-ai/julep](https://github.com/julep-ai/julep) | Growing | Serverless AI workflow platform; "Firebase for AI agents" |
| [modelscope/agentscope](https://github.com/agentscope-ai/agentscope) | ~3k | Alibaba production multi-agent platform; MCP + A2A built in |
| [FlowiseAI/Flowise](https://github.com/FlowiseAI/Flowise) | ~51k | Visual LLM app builder; drag-and-drop chatflows |

### Top 5 (Most Signal, Least Noise)

| Repo | Stars | Covers | Update Cadence |
|------|-------|--------|----------------|
| [e2b-dev/awesome-ai-agents](https://github.com/e2b-dev/awesome-ai-agents) | 28.5k | Autonomous agent projects catalog; by E2B sandbox team | Monthly |
| [punkpeye/awesome-mcp-servers](https://github.com/punkpeye/awesome-mcp-servers) | 89.9k | MCP server directory; surpassed React in stars | Daily |
| [VoltAgent/awesome-ai-agent-papers](https://github.com/VoltAgent/awesome-ai-agent-papers) | Growing | 2026 arXiv papers only; memory, eval, multi-agent, security | Weekly (auto) |
| [ai-boost/awesome-harness-engineering](https://github.com/ai-boost/awesome-harness-engineering) | Growing | Tools, patterns, evals, memory, MCP, permissions, observability | Active |
| [bradAGI/awesome-cli-coding-agents](https://github.com/bradAGI/awesome-cli-coding-agents) | Growing | Terminal coding agents + harnesses (Claude Code, Codex, Gemini CLI, Aider) | Active |

### By Topic

**General Agent Landscape**

| Repo | Stars | Description |
|------|-------|-------------|
| [kyrolabs/awesome-agents](https://github.com/kyrolabs/awesome-agents) | 2.4k | Open-source tools and products to build agents; framework-focused |
| [Jenqyang/Awesome-AI-Agents](https://github.com/Jenqyang/Awesome-AI-Agents) | 1.1k | LLM-powered autonomous agents catalog |
| [ashishpatel26/500-AI-Agents-Projects](https://github.com/ashishpatel26/500-AI-Agents-Projects) | Growing | 500+ agent use cases across industries with open-source links |
| [yuxiaopeng/Github-Ranking-AI](https://github.com/yuxiaopeng/Github-Ranking-AI/blob/main/Top100/AI%20Agents.md) | — | Auto-generated top-100 AI agent repos by stars |

**Papers & Research**

| Repo | Stars | Description |
|------|-------|-------------|
| [luo-junyu/Awesome-Agent-Papers](https://github.com/luo-junyu/awesome-agent-papers) | 2.5k | LLM agent papers: construction, collaboration, evolution, tools, security, benchmarks |
| [DavidZWZ/Awesome-Deep-Research](https://github.com/DavidZWZ/Awesome-Deep-Research) | Growing | Agentic deep research resources (ACL 2026 KnowFM) |

**MCP & Protocols**

| Repo | Stars | Description |
|------|-------|-------------|
| [wong2/awesome-mcp-servers](https://github.com/wong2/awesome-mcp-servers) | 3.6k | Curated MCP servers (older, more selective than punkpeye's) |
| [gauravfs-14/awesome-mcp](https://github.com/gauravfs-14/awesome-mcp) | Growing | MCP tools, libraries, research papers, tutorials |
| [tolkonepiu/best-of-mcp-servers](https://github.com/tolkonepiu/best-of-mcp-servers) | Growing | Ranked MCP server list, updated weekly |

**Multi-Agent & Orchestration**

| Repo | Stars | Description |
|------|-------|-------------|
| [vivy-yi/awesome-agent-orchestration](https://github.com/vivy-yi/awesome-agent-orchestration) | Growing | AutoGen, CrewAI, MetaGPT, LangGraph, Swarms, A2A, MCP |
| [richardblythman/awesome-multi-agent-systems](https://github.com/richardblythman/awesome-multi-agent-systems) | Growing | Multi-agent resources, libraries, frameworks |
| [kyegomez/awesome-multi-agent-papers](https://github.com/kyegomez/awesome-multi-agent-papers) | Growing | Multi-agent research papers compilation |

**Self-Evolving Agents**

| Repo | Stars | Description |
|------|-------|-------------|
| [EvoAgentX/Awesome-Self-Evolving-Agents](https://github.com/EvoAgentX/Awesome-Self-Evolving-Agents) | Growing | Survey papers, benchmarks, projects |
| [XMUDeepLIT/Awesome-Self-Evolving-Agents](https://github.com/XMUDeepLIT/Awesome-Self-Evolving-Agents) | Growing | Companion to TMLR 2026 survey |
| [EvoMap/awesome-agent-evolution](https://github.com/EvoMap/awesome-agent-evolution) | Growing | Agent evolution, memory systems, multi-agent architectures |

**Harness & Efficiency**

| Repo | Stars | Description |
|------|-------|-------------|
| [RUCAIBox/awesome-agent-harness](https://github.com/RUCAIBox/awesome-agent-harness) | Growing | Companion to "Agent Systems with Harness Engineering" paper |
| [yxf203/Awesome-Efficient-Agents](https://github.com/yxf203/Awesome-Efficient-Agents) | Growing | Efficiency-guided agents: memory, tool learning, planning |

**Personal Agents & Human-Agent Interaction**

| Repo | Stars | Description |
|------|-------|-------------|
| [0xNyk/awesome-hermes-agent](https://github.com/0xNyk/awesome-hermes-agent) | Growing | Skills, tools, integrations for Hermes Agent |
| [HenryPengZou/Awesome-Human-Agent-Collaboration](https://github.com/HenryPengZou/Awesome-Human-Agent-Collaboration-Interaction-Systems) | Growing | Human-agent collaboration survey (ACL 2026 companion) |

---

## Start Here (Canonical Guides)

| Resource | Type | Description |
|----------|------|-------------|
| [Building Effective Agents (Anthropic)](https://www.anthropic.com/research/building-effective-agents) | Guide | Workflows vs agents, architecture patterns, real examples from Coinbase/Intercom/Thomson Reuters |
| [Effective Context Engineering for AI Agents (Anthropic)](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents) | Blog | The four pillars: instructions, retrieval, memory, tools |
| [Effective Harnesses for Long-Running Agents (Anthropic)](https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents) | Blog | Multi-context-window agent execution, progress files, shift-based harness design |
| [Harness Design for Long-Running Apps (Anthropic)](https://www.anthropic.com/engineering/harness-design-long-running-apps) | Blog | Follow-up — decoupling brain from hands, initializer agents |
| [Writing Effective Tools for AI Agents (Anthropic)](https://www.anthropic.com/engineering/writing-tools-for-agents) | Blog | Tool design principles from production experience |
| [Advanced Tool Use (Anthropic)](https://www.anthropic.com/engineering/advanced-tool-use) | Blog | Tool Search, programmatic tool calling, advanced patterns |

---

## Courses & Structured Learning

### University Courses

| Course | Institution | Description |
|--------|-------------|-------------|
| [CS329A: Self-Improving AI Agents](https://cs329a.stanford.edu/) | Stanford | Graduate seminar; self-improvement, tool use, multi-step reasoning; [YouTube playlist](https://www.youtube.com/playlist?list=PL3058ht9NqT1NG6Y663elpHSDh-AW1TIr) |
| [CS222: AI Agents and Simulations](https://explorecourses.stanford.edu/search?view=catalog&filter-coursestatus-Active=on&page=0&catalog=&academicYear=&q=cs222&collapse=) | Stanford | Agent design and simulation |
| [CS294/194-196: Agentic AI](https://rdi.berkeley.edu/agentic-ai/f25) | UC Berkeley | LLMs, reasoning, planning, frameworks; [MOOC video](https://www.youtube.com/watch?v=r1qZpYAmqmg) |
| [CS294/194-280: Advanced LLM Agents](https://rdi.berkeley.edu/adv-llm-agents/sp25) | UC Berkeley | Advanced — reasoning, AI for math, code gen, program verification |

### Industry Courses

| Course | Provider | Description |
|--------|----------|-------------|
| [Agentic AI (Andrew Ng)](https://www.deeplearning.ai/courses/agentic-ai) | DeepLearning.AI | 5 modules: reflection, tool use, planning, multi-agent; free to audit; vendor-neutral |
| [Hugging Face AI Agents Course](https://huggingface.co/learn/agents-course/en/unit0/introduction) | Hugging Face | smolagents, LangGraph, LlamaIndex; tracing + eval; ~3-4 hrs/week for 12 weeks; free |
| [AI Agents Vibe Coding](https://blog.google/innovation-and-ai/technology/developers-tools/kaggle-genai-intensive-course-vibe-coding-june-2026/) | Google + Kaggle | Hands-on Kaggle course, launched June 2026; free |
| [Intro to LangGraph](https://academy.langchain.com/courses/intro-to-langgraph) | LangChain Academy | State, Nodes, Edges, Memory for stateful agents; free |
| [Deep Agents with LangGraph](https://academy.langchain.com/courses/deep-agents-with-langgraph) | LangChain Academy | Advanced patterns for complex, long-running tasks; free |
| [Agentic AI with LangChain and LangGraph](https://www.coursera.org/learn/agentic-ai-with-langchain-and-langgraph) | Coursera | Structured course with graded assignments |
| [Building Agentic RAG with LlamaIndex](https://www.deeplearning.ai/courses/building-agentic-rag-with-llamaindex) | DeepLearning.AI | Router agents, tool calling, multi-document research agents |
| [Intro to MCP](https://anthropic.skilljar.com/introduction-to-model-context-protocol) | Anthropic Skilljar | Building MCP servers and clients with Python SDK |
| [MCP Advanced Topics](https://anthropic.skilljar.com/model-context-protocol-advanced-topics) | Anthropic Skilljar | Transport, server-client comms, production patterns |
| [A2A Protocol Course](https://www.deeplearning.ai/courses/a2a-the-agent2agent-protocol) | DeepLearning.AI | Build A2A agents with LangGraph + BeeAI Framework |
| [Intro to AI Agents with Letta](https://www.codecademy.com/learn/intro-to-ai-agents-with-letta) | Codecademy | Interactive course on MemGPT architecture |
| [Building AI Agents with ADK](https://codelabs.developers.google.com/devsite/codelabs/build-agents-with-adk-foundation) | Google Codelabs | Hands-on official Google ADK codelab |

---

## 1. Core Architectural Patterns

### ReAct

| Resource | Type | Description |
|----------|------|-------------|
| [ReAct: Synergizing Reasoning and Acting in Language Models](https://arxiv.org/abs/2210.03629) | Paper | Yao et al. 2022 (ICLR 2023); the foundational paper defining Thought-Action-Observation |
| [Reflexion: Autonomous Agent with Dynamic Memory](https://arxiv.org/abs/2303.11366) | Paper | Shinn et al. 2023; self-correction via verbal reinforcement; 91% HumanEval |
| [ReAct Prompting (Prompt Engineering Guide)](https://www.promptingguide.ai/techniques/react) | Reference | Original technique reference with examples |
| [What is a ReAct Agent? (IBM)](https://www.ibm.com/think/topics/react-agent) | Reference | Authoritative conceptual overview |

### Dyna-Think

| Resource | Type | Description |
|----------|------|-------------|
| [Dyna-Think (arxiv 2506.00320)](https://arxiv.org/pdf/2506.00320) | Paper | Columbia/Microsoft; ReAct + world model simulation; 2x fewer tokens; under review ICLR 2026 |

### Tool Use / Function Calling

| Resource | Type | Description |
|----------|------|-------------|
| [Tool Use with Claude (Official)](https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview) | Docs | Client tools, server tools, parallel tool calls |
| [Build a Tool-Using Agent (Anthropic Tutorial)](https://platform.claude.com/docs/en/agents-and-tools/tool-use/build-a-tool-using-agent) | Tutorial | Step-by-step official tutorial |
| [OpenAI Function Calling Guide](https://platform.openai.com/docs/guides/function-calling) | Docs | Official OpenAI function calling documentation |
| [Tool Calling Explained (Composio)](https://composio.dev/content/ai-agent-tool-calling-guide) | Tutorial | Cross-provider tool-calling walkthrough |
| [Tool Use Standards & Benchmarks (Zylos)](https://zylos.ai/research/2026-04-07-tool-use-function-calling-standards-benchmarks/) | Research | MCP, benchmarks, production patterns |

### Planning

| Resource | Type | Description |
|----------|------|-------------|
| [Tree of Thoughts (arxiv 2305.10601)](https://arxiv.org/abs/2305.10601) | Paper | Yao et al. (NeurIPS 2023); generalizes chain-of-thought into tree-search with backtracking |
| [Agentic Design Patterns 2026 Guide (SitePoint)](https://www.sitepoint.com/the-definitive-guide-to-agentic-design-patterns-in-2026/) | Tutorial | Plan-and-Execute, ReAct, Reflexion, critique-and-revise |
| [The Agentic AI Handbook (freeCodeCamp)](https://www.freecodecamp.org/news/the-agentic-ai-handbook/) | Tutorial | Free, beginner-friendly guide covering planning, tool use, multi-agent |

### Memory

| Resource | Type | Description |
|----------|------|-------------|
| [From Storage to Experience (arxiv 2605.06716)](https://arxiv.org/abs/2605.06716) | Paper | ACL 2026 Findings; three-stage evolutionary framework |
| [Memory for Autonomous LLM Agents (arxiv 2603.07670)](https://arxiv.org/abs/2603.07670) | Paper | March 2026; complementary survey on memory evaluation |
| [Letta (MemGPT) GitHub](https://github.com/letta-ai/letta) | Code | Open-source stateful agent framework with self-managing memory |
| [Agent Memory in 2026: Mem0 vs Zep vs Letta vs Cognee](https://dev.to/agdex_ai/ai-agent-memory-in-2026-mem0-vs-zep-vs-letta-vs-cognee-a-practical-guide-cfa) | Blog | Head-to-head practical comparison |
| [Agent Memory Techniques (GitHub)](https://github.com/NirDiamant/Agent_Memory_Techniques/blob/main/all_techniques/26_letta_memgpt_patterns/letta_memgpt_patterns.ipynb) | Notebook | Runnable Letta/MemGPT patterns |

---

## 2. Agentic RAG

| Resource | Type | Description |
|----------|------|-------------|
| [SoK: Agentic RAG (arxiv 2603.07379)](https://arxiv.org/abs/2603.07379) | Paper | POMDP formalization, 3 topologies, 3-layer evaluation framework |
| [LangGraph Agentic RAG (Official Docs)](https://docs.langchain.com/oss/python/langgraph/agentic-rag) | Tutorial | Official walkthrough for retrieval-augmented agent with LangGraph |
| [Building Agentic RAG with LlamaIndex (Coursera)](https://www.coursera.org/projects/building-agentic-rag-with-llamaindex) | Course | Taught by Jerry Liu; router, tool calling, multi-doc agents |
| [RAG Production Guide 2026 (Lushbinary)](https://lushbinary.com/blog/rag-retrieval-augmented-generation-production-guide/) | Guide | Hybrid search, reranking, chunking, RAGAS evaluation |
| [The 2026 Playbook: Basic RAG to Agents (Medium)](https://medium.com/@krtarunsingh/goodbye-basic-rag-hello-agents-the-2026-playbook-python-langgraph-llamaindex-27e9f70f3428) | Blog | Production-grade agentic RAG with critic loops |
| [Agentic RAG for Dummies (GitHub)](https://github.com/GiovanniPasq/agentic-rag-for-dummies) | Repo | Modular LangGraph-based agentic RAG with learning materials |

---

## 3. MCP (Model Context Protocol)

| Resource | Type | Description |
|----------|------|-------------|
| [MCP Official Docs](https://modelcontextprotocol.io/docs/getting-started/intro) | Docs | Canonical specification and getting-started guide |
| [MCP Specification (2025-11-25)](https://modelcontextprotocol.io/specification/2025-11-25) | Spec | Current stable specification |
| [2026-07-28 RC Blog Post](https://blog.modelcontextprotocol.io/posts/2026-07-28-release-candidate/) | Blog | Stateless redesign, extensions framework, deprecations |
| [2026 MCP Roadmap](https://blog.modelcontextprotocol.io/posts/2026-mcp-roadmap/) | Blog | Official roadmap |
| [MCP GitHub (81k+ stars)](https://github.com/modelcontextprotocol/modelcontextprotocol) | Repo | Full specification, TypeScript + Python SDKs |
| [MCP Servers Repository](https://github.com/modelcontextprotocol/servers) | Repo | Official reference server implementations |
| [MCP 2026 Complete Developer's Guide](https://essamamdani.com/blog/complete-guide-model-context-protocol-mcp-2026) | Tutorial | End-to-end guide with code examples |
| [Build and Deploy an MCP Server (Northflank)](https://northflank.com/blog/how-to-build-and-deploy-a-model-context-protocol-mcp-server) | Tutorial | Practical build-and-deploy walkthrough |
| [MCP Cheat Sheet 2026](https://www.webfuse.com/mcp-cheat-sheet) | Reference | Architecture, primitives, transports, SDK quick-starts, security |
| [SEP-2577: Deprecations](https://modelcontextprotocol.io/seps/2577-deprecate-roots-sampling-and-logging) | Spec | Formal deprecation of Roots, Sampling, Logging |

### A2A Protocol (for comparison)

| Resource | Type | Description |
|----------|------|-------------|
| [A2A Protocol Guide 2026 (Rapid Claw)](https://rapidclaw.dev/blog/a2a-protocol-complete-guide-2026) | Guide | Comprehensive guide with April 2026 updates |
| [A2A Protocol Explained (Stellagent)](https://stellagent.ai/insights/a2a-protocol-google-agent-to-agent) | Blog | 150+ orgs, v1.0 changes, comparison with MCP |
| [Security Threat Modeling: MCP, A2A, Agora, ANP](https://arxiv.org/pdf/2602.11327) | Paper | Comparative security analysis of agent protocols |
| [AI Agent Protocols 2026 Guide](https://www.ruh.ai/blogs/ai-agent-protocols-2026-complete-guide) | Guide | MCP vs A2A vs ACP comparison |

---

## 4. Major Frameworks & SDKs

### Framework Documentation

| Framework | Docs | GitHub | Course/Tutorial |
|-----------|------|--------|-----------------|
| **LangGraph** | [docs.langchain.com](https://docs.langchain.com/oss/python/langgraph/overview) | [langchain-ai/langgraph](https://github.com/langchain-ai/langgraph) | [LangChain Academy (free)](https://academy.langchain.com/courses/langgraph-essentials-python) |
| **CrewAI** | [docs.crewai.com](https://docs.crewai.com/en/quickstart) | [crewAIInc/crewAI](https://github.com/crewaiinc/crewai) | [Examples repo](https://github.com/crewAIInc/crewAI-examples) |
| **AutoGen → MAF** | [microsoft.github.io/autogen](https://microsoft.github.io/autogen/stable//index.html) | [microsoft/autogen](https://github.com/microsoft/autogen) | Now maintenance mode; [Microsoft Agent Framework](https://learn.microsoft.com/en-us/agent-framework/overview/) is successor |
| **Claude Agent SDK** | [code.claude.com/docs](https://code.claude.com/docs/en/agent-sdk/overview) | [anthropics/claude-agent-sdk-python](https://github.com/anthropics/claude-agent-sdk-python) | [Launch blog post](https://www.anthropic.com/engineering/building-agents-with-the-claude-agent-sdk); [workshop video](https://www.youtube.com/watch?v=TqC1qOfiVcQ) |
| **OpenAI Agents SDK** | [developers.openai.com](https://developers.openai.com/api/docs/guides/agents) | [openai/openai-agents-python](https://github.com/openai/openai-agents-python) | [Cookbook](https://developers.openai.com/cookbook/topic/agents) |
| **Google ADK** | [google.github.io/adk-docs](https://google.github.io/adk-docs/) | [google/adk-python](https://github.com/google/adk-python) | [Google Skills course](https://www.skills.google/focuses/125064?parent=catalog); [Codelab](https://codelabs.developers.google.com/devsite/codelabs/build-agents-with-adk-foundation) |

### Framework Comparisons

| Resource | Type | Description |
|----------|------|-------------|
| [LangGraph vs CrewAI vs AutoGen 2026 Benchmarks](https://pooya.blog/blog/ai-agents-frameworks-local-llm-2026/) | Blog | LangGraph leads enterprise; CrewAI fastest-growing; AutoGen → MAF |
| [LangGraph vs CrewAI vs AutoGen (DEV Community)](https://dev.to/pockit_tools/langgraph-vs-crewai-vs-autogen-the-complete-multi-agent-ai-orchestration-guide-for-2026-2d63) | Blog | Side-by-side comparison with code examples |
| [CrewAI vs LangGraph vs AutoGen (DataCamp)](https://www.datacamp.com/tutorial/crewai-vs-langgraph-vs-autogen) | Tutorial | Structured comparison with selection guide |
| [8 SDKs Compared (MorphLLM)](https://www.morphllm.com/ai-agent-framework) | Blog | Side-by-side framework comparison with code examples |
| [Best AI Agent Frameworks 2026 (AliceLabs)](https://alicelabs.ai/en/insights/best-ai-agent-frameworks-2026) | Blog | Broader comparison including Semantic Kernel |

---

## 5. Multi-Agent Systems

| Resource | Type | Description |
|----------|------|-------------|
| [Survey on LLM-based Multi-Agent Systems (arxiv 2412.17481)](https://arxiv.org/abs/2412.17481) | Paper | Comprehensive 2025 survey of advances and application frontiers |
| [Multi-Agent Systems: Classical to Foundation Model Futures (arxiv 2604.18133)](https://arxiv.org/html/2604.18133v1) | Paper | Bridges classical MAS with LLM-based approaches |
| [Multi-Agent Collaboration via Evolving Orchestration (arxiv 2505.19591)](https://arxiv.org/pdf/2505.19591) | Paper | Dynamic orchestration patterns |
| [AdaptOrch: Task-Adaptive Multi-Agent Orchestration (arxiv 2602.16873)](https://arxiv.org/pdf/2602.16873) | Paper | Orchestration in the era of LLM convergence |
| [AgentArk: Distilling Multi-Agent into Single Agent (arxiv 2602.03955)](https://arxiv.org/pdf/2602.03955) | Paper | Contrarian view: when multi-agent is overkill |
| [Multi-Agent AI in 2026: Build Production Systems (DEV Community)](https://dev.to/ottoaria/multi-agent-ai-in-2026-build-production-systems-with-crewai-langgraph-autogen-5e40) | Tutorial | Production patterns across CrewAI, LangGraph, AutoGen |

---

## 6. Computer Use & Browser Agents

| Resource | Type | Description |
|----------|------|-------------|
| [Claude Computer Use Tool (Official)](https://platform.claude.com/docs/en/agents-and-tools/tool-use/computer-use-tool) | Docs | Claude computer use API reference |
| [Anthropic Computer Use Demo](https://github.com/anthropics/anthropic-quickstarts/blob/main/computer-use-demo/README.md) | Repo | Docker-based reference implementation with agent loop |
| [OpenAI Computer-Using Agent](https://openai.com/index/computer-using-agent/) | Docs | CUA overview, safety, benchmarks |
| [OpenAI Computer Use API Guide](https://developers.openai.com/api/docs/guides/tools-computer-use) | Docs | Developer API documentation |
| [OpenAI CUA Sample App](https://github.com/openai/openai-cua-sample-app) | Repo | Learn CUA via the API on multiple environments |
| [UI-TARS (arxiv 2501.12326)](https://arxiv.org/html/2501.12326v1) | Paper | ByteDance's native GUI agent; SOTA on 10+ benchmarks |
| [UI-TARS Desktop (32k+ stars)](https://github.com/bytedance/UI-TARS-desktop) | Repo | Open-source multimodal AI agent stack |
| [browser-use](https://github.com/browser-use/browser-use) | Repo | Open-source browser agent framework, BYOM |
| [OSWorld (NeurIPS 2024)](https://github.com/xlang-ai/osworld) | Repo | Original computer-use benchmark |
| [OSWorld 2.0](https://github.com/xlang-ai/OSWorld-V2) | Repo | Long-horizon benchmark; 108 tasks, partial-credit scoring |
| [OSWorld-Human (arxiv 2506.16042)](https://arxiv.org/abs/2506.16042) | Paper | Agent vs human efficiency (2.7-4.3x gap) |

---

## 7. Agent Safety & Alignment

### Papers

| Resource | Type | Description |
|----------|------|-------------|
| [AgentAlign (arxiv 2505.23020)](https://arxiv.org/abs/2505.23020) | Paper | Agentic vs informative safety gap; abstract behavior chains |
| [2025 AI Agent Index (arxiv 2602.17753)](https://arxiv.org/abs/2602.17753) | Paper | ACM FAccT 2026; 30-agent survey; 25/30 disclose no safety results |
| [AI Agent Index Dataset](https://aiagentindex.mit.edu/) | Dataset | Structured annotations for 30 agents |
| [AgentMisalignment (arxiv 2506.04018)](https://arxiv.org/abs/2506.04018) | Paper | Measuring propensity for misaligned agent behaviour |
| [Redefining AI Red Teaming in the Agentic Era](https://arxiv.org/html/2605.04019v1) | Paper | Automated red-teaming achieves 69.5% vs 47.6% manual |

### Reports & Guides

| Resource | Type | Description |
|----------|------|-------------|
| [Microsoft: Updated Failure Modes Taxonomy (June 2026)](https://www.microsoft.com/en-us/security/blog/2026/06/04/updating-taxonomy-failure-modes-agentic-ai-systems-year-red-teaming-taught-us/) | Blog | 7 new failure modes after 1 year of red-teaming |
| [Microsoft Failure Modes Whitepaper (PDF)](https://cdn-dynmedia-1.microsoft.com/is/content/microsoftcorp/microsoft/final/en-us/microsoft-brand/documents/Taxonomy-of-Failure-Mode-in-Agentic-AI-Systems-Whitepaper.pdf) | Whitepaper | Full taxonomy document |
| [International AI Safety Report 2026](https://internationalaisafetyreport.org/publication/international-ai-safety-report-2026) | Report | 100+ experts, 30+ countries; [arxiv version](https://arxiv.org/abs/2602.21012) |
| [NIST AI Agent Red-Teaming Guidance (March 2026)](https://labs.cloudsecurityalliance.org/research/csa-research-note-nist-ai-agent-red-teaming-standards-202603/) | Report | 81% task-hijacking success rate against agents |
| [OWASP AI Security Landscape Q2 2026](https://genai.owasp.org/resource/ai-security-solutions-landscape-for-ai-and-agentic-red-teaming-q2-2026/) | Report | Comprehensive security solutions map |
| [8 Red Teaming Strategies for LLMs and Agents (Galileo)](https://galileo.ai/blog/llm-red-teaming-strategies) | Blog | Practical strategy guide |

### Guardrails Tools

| Resource | Type | Description |
|----------|------|-------------|
| [NeMo Guardrails Docs](https://docs.nvidia.com/nemo/guardrails/latest/index.html) | Docs | NVIDIA's Colang DSL, 6 guardrail types |
| [NeMo Guardrails GitHub](https://github.com/NVIDIA-NeMo/Guardrails) | Repo | Open-source programmable guardrails |
| [NeMo Guardrails Intro (Pinecone)](https://www.pinecone.io/learn/nemo-guardrails-intro/) | Tutorial | Practical walkthrough — "the missing manual" |
| [Guardrails AI GitHub](https://github.com/guardrails-ai/guardrails) | Repo | Pydantic-based output validation with RAIL specs |
| [NeMo + Guardrails AI Integration](https://guardrailsai.com/blog/nemoguardrails-integration) | Blog | Combining both tools |
| [Guardrails for Customer Service Agents (NVIDIA)](https://developer.nvidia.com/blog/how-to-safeguard-ai-agents-for-customer-service-with-nvidia-nemo-guardrails/) | Tutorial | Production agent safety walkthrough |

---

## 8. Agent Evaluation & Benchmarks

### Benchmarks

| Benchmark | Link | What It Measures |
|-----------|------|-----------------|
| **SWE-bench** | [swebench.com](https://www.swebench.com) | Software engineering task completion |
| **WebArena** | [webarena.dev](https://webarena.dev) | Web browsing task evaluation |
| **OSWorld** | [GitHub](https://github.com/xlang-ai/osworld) | Computer-use task completion (NeurIPS 2024) |
| **AgentBench** | [GitHub](https://github.com/THUDM/AgentBench) | Cross-domain agent evaluation (Tsinghua) |

### Evaluation Guides & Tools

| Resource | Type | Description |
|----------|------|-------------|
| [DeepEval GitHub](https://github.com/confident-ai/deepeval) | Framework | pytest-native, 50+ metrics, agent-specific evals; v4.0.3 |
| [Confident AI: Agent Eval Guide](https://www.confident-ai.com/blog/llm-agent-evaluation-complete-guide) | Guide | Three eval levels: end-to-end, trajectory, component |
| [Agent-as-a-Judge (arxiv 2508.02994)](https://arxiv.org/pdf/2508.02994) | Paper | Agentic evaluation of full reasoning trajectories |
| [Agent-Testing Agent (arxiv 2508.17393)](https://arxiv.org/pdf/2508.17393) | Paper | Meta-agent for automated agent testing |
| [LLM-as-a-Judge in 2026 (DeepEval)](https://deepeval.com/blog/llm-as-a-judge) | Guide | Techniques and best practices |
| [Braintrust Continuous Eval Guide](https://www.braintrust.dev/articles/continuous-evaluation-ai-agents-trace-classifications-2026) | Guide | Production trace classification and auto-scoring |
| [AI Agent Benchmarks 2026 (BenchmarkingAgents)](https://benchmarkingagents.com/agent-benchmarks/) | Reference | All 6 major benchmarks explained |
| [AI Agent Benchmarking on GPU Cloud (Spheron)](https://www.spheron.network/blog/ai-agent-benchmarking-gpu-cloud-swebench-gaia/) | Tutorial | How to run benchmarks at scale |

---

## 9. Harness Engineering

| Resource | Type | Description |
|----------|------|-------------|
| [awesome-harness-engineering](https://github.com/ai-boost/awesome-harness-engineering) | Repo | Curated list: tools, patterns, evals, memory, MCP, observability |
| [From Prompt to Harness Engineering (Medium)](https://medium.com/@cenrunzhe/from-prompt-engineering-to-harness-engineering-the-layer-that-makes-ai-agents-actually-work-466fe0489fbe) | Blog | Origin article defining the discipline |
| [Harness Engineering Complete Guide (NxCode)](https://www.nxcode.io/resources/news/what-is-harness-engineering-complete-guide-2026) | Guide | Definition, core components, principles |
| [Harness Engineering for Coding Agents (Augment Code)](https://www.augmentcode.com/guides/harness-engineering-ai-coding-agents) | Guide | Production constraints that ship reliable code |
| [Loop Engineering Complete Guide (Tosea)](https://tosea.ai/blog/loop-engineering-ai-agents-complete-guide-2026) | Blog | Prompt → context → harness engineering evolution |
| [Production-Ready Harness Engineering (Medium)](https://medium.com/@tort_mario/ai-agent-best-practices-production-ready-harness-engineering-2026-guide-c1236d713fac) | Blog | Best practices for production agent systems |
| [Context Engineering: Prompts to Multi-Agent Architecture (arxiv 2603.09619)](https://arxiv.org/pdf/2603.09619) | Paper | Academic treatment of context engineering |
| [Context Engineering for Agents in OSS (arxiv 2510.21413)](https://arxiv.org/html/2510.21413v1) | Paper | Formal treatment of context engineering |
| [FoldAgent (arxiv 2512.22733)](https://arxiv.org/pdf/2512.22733) | Paper | Subtask-boundary context compression |

### Observability Platforms

| Platform | Docs | GitHub | Key Feature |
|----------|------|--------|-------------|
| **LangSmith** | [docs.langchain.com/langsmith](https://docs.langchain.com/langsmith/observability) | — | Deepest LangGraph integration, node-by-node state diffs |
| **Braintrust** | [braintrust.dev/docs](https://www.braintrust.dev/docs/evaluate) | — | CI/CD eval-gated deployment, 1M free spans/month |
| **Arize Phoenix** | [docs.arize.com/phoenix](https://arize.com/docs/phoenix) | [Arize-AI/phoenix](https://github.com/Arize-AI/phoenix) | OpenTelemetry-native, open-source |
| **Langfuse** | [langfuse.com/docs](https://langfuse.com/docs) | [langfuse/langfuse](https://github.com/langfuse/langfuse) | Open-source, full self-host option |

### Observability Guides

| Resource | Type | Description |
|----------|------|-------------|
| [Agent Observability Complete Guide (Braintrust)](https://www.braintrust.dev/articles/agent-observability-complete-guide-2026) | Guide | End-to-end observability with eval-gated deployment |
| [Observability Platforms Compared (DigitalApplied)](https://www.digitalapplied.com/blog/agent-observability-platforms-langsmith-langfuse-arize-2026) | Blog | LangSmith vs Langfuse vs Arize comparison |
| [Top 6 Agent Observability Platforms (Laminar)](https://laminar.sh/article/2026-04-23-top-6-agent-observability-platforms) | Blog | Ranked developer guide |

### Cost Optimization

| Resource | Type | Description |
|----------|------|-------------|
| [AI Agent Cost Optimization (Requesty)](https://www.requesty.ai/blog/ai-agent-cost-optimization-how-to-cut-llm-spend-by-80-percent-with-routing) | Guide | Model routing for 60-80% cost reduction |
| [Token Economics for Agents (Zylos)](https://zylos.ai/research/2026-02-19-ai-agent-cost-optimization-token-economics/) | Research | Token budget management and prompt caching economics |
| [Agentic AI Costs at Scale (CockroachDB)](https://www.cockroachlabs.com/blog/agentic-ai-costs-at-scale/) | Blog | Real-world cost analysis for production workloads |

---

## 10. AgentOps (MLOps for Agents)

### Papers & Guides

| Resource | Type | Description |
|----------|------|-------------|
| [A Survey on AgentOps (arxiv 2508.02121)](https://arxiv.org/abs/2508.02121) | Paper | First systematic AgentOps framework: monitoring → anomaly detection → root cause → resolution |
| [Architecting AgentOps Needs CHANGE (arxiv 2601.06456)](https://arxiv.org/pdf/2601.06456) | Paper | Architectural patterns for AgentOps |
| [IBM: What is AgentOps?](https://www.ibm.com/think/topics/agentops) | Guide | Enterprise definition and overview |
| [Practitioner's Guide to AgentOps (ML Mastery)](https://machinelearningmastery.com/the-practitioners-guide-to-agentops/) | Guide | Four pillars: config-as-code, observability, governance, continuous eval |

### Agent CI/CD

| Resource | Type | Description |
|----------|------|-------------|
| [CI/CD for AI Agents (Red Hat)](https://developers.redhat.com/articles/2026/05/18/ci-cd-delivery-agentic-ai) | Guide | CI/CD pipeline patterns for agentic AI |
| [CI/CD for AI Agents: Testing & Deployment Pipelines (Mindra)](https://mindra.co/blog/ci-cd-for-ai-agents-testing-deployment-pipelines) | Guide | Three test layers: unit/tool, agent-level eval, pipeline integration |
| [AI Deployment in Production (Harness)](https://www.harness.io/blog/ai-deployment-in-production-orchestrate-llms-rag-agents) | Guide | Orchestrating LLMs, RAG, and agents in production |
| [LangSmith CI/CD Pipeline](https://docs.langchain.com/langsmith/cicd-pipeline-example) | Docs | CI/CD integration with eval-gated quality gates |
| [Braintrust Eval-Gated Deployment](https://www.braintrust.dev/docs/evaluate) | Docs | Build passes only if eval scores meet threshold |

### Agent Versioning

| Resource | Type | Description |
|----------|------|-------------|
| [Agent Versioning: Why Prompts Alone Are Insufficient (Lyzr)](https://www.lyzr.ai/blog/agent-versioning/) | Blog | Version the full config unit, not just prompts |
| [MLflow Prompt Registry](https://mlflow.org/prompt-registry) | Docs | Version control for prompts separated from code |
| [SemVer for Agent Skills (AIQuinta)](https://aiquinta.ai/blog/versioning-agent-skills-semver-compatibility-deprecation/) | Blog | Semantic versioning for agent capabilities |
| [AWS: Prompt, Agent, and Model Lifecycle](https://docs.aws.amazon.com/prescriptive-guidance/latest/agentic-ai-serverless/prompt-agent-and-model.html) | Docs | Full agent lifecycle management on AWS |

### A/B Testing & Canary

| Resource | Type | Description |
|----------|------|-------------|
| [A/B Testing AI Agents (BuildMVPFast)](https://www.buildmvpfast.com/blog/ab-testing-ai-agents-experiment-production-behavior-2026) | Guide | Experimentation patterns for production agents |
| [Canary Deployment with Burn-Rate SLOs (Antigravity Lab)](https://antigravitylab.net/en/articles/agents/antigravity-ai-agent-canary-deployment-burn-rate-slo) | Guide | Auto-rollback on burn-rate SLO violations |

### AgentOps Platforms & Repos

| Resource | Type | Description |
|----------|------|-------------|
| [AgentOps.ai](https://www.agentops.ai/) | Platform | 400+ framework integrations, session replay, cost tracking |
| [AgentOps-AI/agentops (GitHub)](https://github.com/agentops-ai/agentops) | Repo | Python SDK for monitoring, cost tracking, benchmarking |
| [Azure/agentops (GitHub)](https://github.com/Azure/agentops) | Repo | Enterprise accelerator; CI/CD eval automation for Azure AI Foundry |
| [natnew/awesome-agentops (GitHub)](https://github.com/natnew/awesome-agentops) | Repo | Curated guide: observability, eval, tracing, guardrails, deployment |
| [Helicone](https://www.helicone.ai/) | Platform | Request-level cost tracking, caching proxy |
| [MLflow LLMOps](https://mlflow.org/llmops) | Platform | Prompt versioning, experiment tracking |

---

## 11. Production Deployment

| Resource | Type | Description |
|----------|------|-------------|
| [IBM: The 2026 Guide to AI Agents](https://www.ibm.com/think/ai-agents) | Guide | Enterprise-oriented overview |
| [120+ Agentic AI Tools Mapped (StackOne)](https://www.stackone.com/blog/ai-agent-tools-landscape-2026/) | Reference | Full tooling landscape across 11 categories |
| [JetBrains: Top Agentic Frameworks 2026](https://blog.jetbrains.com/pycharm/2026/06/top-agentic-frameworks-for-building-applications-2026/) | Blog | Framework comparison with code |

---

## 12. Personal & Local Agents

### Open-Source Personal Agents

| Resource | Type | Description |
|----------|------|-------------|
| [OpenClaw](https://openclaw.ai/) | Project | 100+ skills, any LLM, multi-channel (WhatsApp/Telegram/Signal/Discord/iMessage); 100k+ stars; MIT licensed |
| [OpenClaw GitHub](https://github.com/openclaw/openclaw) | Repo | Source code and documentation |
| [OpenClaw Explained (KDnuggets)](https://www.kdnuggets.com/openclaw-explained-the-free-ai-agent-tool-going-viral-already-in-2026) | Blog | Comprehensive explainer |
| [Hermes Agent (Nous Research)](https://hermes-agent.nousresearch.com/) | Project | Self-improving agent with built-in learning loop; 180k+ stars; skills stored as Markdown |
| [Hermes Agent GitHub](https://github.com/nousresearch/hermes-agent) | Repo | Source code; v0.15.2; desktop app for macOS/Windows/Linux |
| [Hermes Desktop Launch (MarkTechPost)](https://www.marktechpost.com/2026/06/03/nous-research-releases-hermes-desktop-a-native-cross-platform-front-end-for-hermes-agent-v0-15-2-with-streaming-tool-output/) | Blog | Desktop app coverage |
| [Agent Zero](https://www.agent-zero.ai/) | Project | Full Linux desktop in Docker; plugin hub; self-correcting; [GitHub](https://github.com/agent0ai/agent-zero) |
| [Jan.ai](https://www.jan.ai/docs) | Project | 100% offline ChatGPT alternative; local models, OpenAI-compatible API, MCP; 42.9k stars; [GitHub](https://github.com/janhq/jan) |
| [AnythingLLM](https://anythingllm.com/) | Project | Private chat + agents; connect any LLM, ingest documents; fully local/offline; 61.2k stars |
| [LocalAI](https://localai.io/) | Project | MIT-licensed platform to run AI models locally; modular ecosystem |
| [UI-TARS Desktop (ByteDance)](https://github.com/bytedance/UI-TARS-desktop) | Repo | Open-source multimodal GUI agent; 32k+ stars; SOTA on 10+ benchmarks |

### Big Tech Personal Agents

| Resource | Type | Description |
|----------|------|-------------|
| [Apple Intelligence](https://www.apple.com/apple-intelligence/) | Docs | On-device AFM 3 (3B/20B), App Intents SDK, Private Cloud Compute |
| [Apple Intelligence Agent SDK Guide](https://www.buildmvpfast.com/blog/apple-intelligence-agent-sdk-third-party-developers-guide-2026) | Guide | Foundation Models framework (Swift) + App Intents for developers |
| [Google Project Astra](https://deepmind.google/models/project-astra/) | Docs | Real-time multimodal agent; video + audio; uses Search/Gmail/Calendar/Maps |
| [Gemini Spark Explainer](https://www.mindstudio.ai/blog/what-is-gemini-spark-google-personal-ai-agent) | Blog | Always-on cloud personal agent; works when laptop closed |
| [Microsoft Scout](https://www.microsoft.com/en-us/microsoft-365/blog/2026/06/02/introducing-microsoft-scout-your-always-on-personal-agent/) | Blog | Always-on personal agent across cloud/desktop/web; Teams/Outlook/OneDrive |
| [Copilot Agent Mode](https://redmondmag.com/articles/2026/04/23/microsoft-expands-copilot-agentic-capabilities.aspx) | Blog | GA in Word/Excel/PowerPoint; multi-step actions inside documents |

### Privacy Research

| Resource | Type | Description |
|----------|------|-------------|
| [Personalizing Agent Privacy Decisions (arxiv 2512.05065)](https://arxiv.org/pdf/2512.05065) | Paper | Logic-based privacy decision personalization |
| [AI Delegates: Privacy and Strategic Self-Disclosure (arxiv 2409.17642)](https://arxiv.org/pdf/2409.17642) | Paper | Balancing privacy and useful disclosure |
| [Aligning Agents with Privacy Preferences (arxiv 2508.07672)](https://arxiv.org/pdf/2508.07672) | Paper | Privacy-aligned conversational recommenders |
| [Autonomy Reshapes Privacy Concerns (arxiv 2510.04465)](https://arxiv.org/pdf/2510.04465) | Paper | How agent autonomy changes privacy/trust dynamics |
| [awesome-ai-agent-papers](https://github.com/VoltAgent/awesome-ai-agent-papers) | Repo | Curated 2026 agent papers including privacy topics |
| [Best Local AI Assistants (Vellum)](https://www.vellum.ai/blog/best-local-ai-assistants) | Blog | Comparison of local/offline AI assistant tools |

---

## 13. Research Frontiers

### Self-Evolving Agents

| Resource | Type | Description |
|----------|------|-------------|
| [Comprehensive Survey (arxiv 2508.07407)](https://arxiv.org/abs/2508.07407) | Paper | 15+ authors; bridging foundation models and lifelong agents |
| [Self-Evolving Agents Survey (TMLR 2026, arxiv 2507.21046)](https://arxiv.org/abs/2507.21046) | Paper | What, when, how, where to evolve |
| [Awesome-Self-Evolving-Agents](https://github.com/EvoAgentX/Awesome-Self-Evolving-Agents) | Repo | Curated papers, benchmarks, and projects |
| [EvoAgentX](https://github.com/EvoAgentX/EvoAgentX) | Repo | Implementation framework for self-evolving agents |
| [InfiAgent (arxiv 2509.22502)](https://arxiv.org/pdf/2509.22502) | Paper | Self-evolving pyramid agent framework |

---

## All Key Papers (Quick Reference)

| Paper | Venue/Date | Topic |
|-------|-----------|-------|
| [ReAct (arxiv 2210.03629)](https://arxiv.org/abs/2210.03629) | ICLR 2023 | Foundational reasoning + acting loop |
| [Tree of Thoughts (arxiv 2305.10601)](https://arxiv.org/abs/2305.10601) | NeurIPS 2023 | Tree-search planning for LLMs |
| [Reflexion (arxiv 2303.11366)](https://arxiv.org/abs/2303.11366) | NeurIPS 2023 | Self-correction via verbal reinforcement |
| [SoK: Agentic RAG (arxiv 2603.07379)](https://arxiv.org/abs/2603.07379) | Mar 2026 | POMDP formalization, topologies, evaluation |
| [Memory for LLM Agents (arxiv 2605.06716)](https://arxiv.org/abs/2605.06716) | ACL 2026 | Storage → Reflection → Experience |
| [Dyna-Think (arxiv 2506.00320)](https://arxiv.org/pdf/2506.00320) | Under review ICLR 2026 | World model simulation for agents |
| [AgentAlign (arxiv 2505.23020)](https://arxiv.org/abs/2505.23020) | 2025 preprint | Agentic safety alignment |
| [2025 AI Agent Index (arxiv 2602.17753)](https://arxiv.org/abs/2602.17753) | ACM FAccT 2026 | 30-agent survey, safety transparency |
| [OSWorld-Human (arxiv 2506.16042)](https://arxiv.org/abs/2506.16042) | CUA Workshop '25 | Agent efficiency vs humans |
| [Self-Evolving Agents (arxiv 2508.07407)](https://arxiv.org/abs/2508.07407) | Aug 2025 | Continuous agent improvement |
| [FoldAgent (arxiv 2512.22733)](https://arxiv.org/pdf/2512.22733) | Dec 2025 | Subtask-boundary context compression |
| [Context Engineering (arxiv 2510.21413)](https://arxiv.org/html/2510.21413v1) | Oct 2025 | Formal treatment of context engineering |
| [Agent-as-a-Judge (arxiv 2508.02994)](https://arxiv.org/pdf/2508.02994) | Aug 2025 | Agentic evaluation of reasoning trajectories |
| [AgentMisalignment (arxiv 2506.04018)](https://arxiv.org/abs/2506.04018) | Jun 2025 | Measuring misaligned agent behaviour |
| [Multi-Agent Systems Survey (arxiv 2412.17481)](https://arxiv.org/abs/2412.17481) | Dec 2024 | LLM-based multi-agent advances |
| [Security: MCP, A2A, Agora, ANP (arxiv 2602.11327)](https://arxiv.org/pdf/2602.11327) | Feb 2026 | Agent protocol security analysis |
| [International AI Safety Report 2026 (arxiv 2602.21012)](https://arxiv.org/abs/2602.21012) | Feb 2026 | 100+ experts on AI safety |
| [Agent Privacy Decisions (arxiv 2512.05065)](https://arxiv.org/pdf/2512.05065) | Dec 2025 | Logic-based privacy personalization for agents |
| [Autonomy Reshapes Privacy (arxiv 2510.04465)](https://arxiv.org/pdf/2510.04465) | Oct 2025 | How agent autonomy changes privacy dynamics |
| [A Survey on AgentOps (arxiv 2508.02121)](https://arxiv.org/abs/2508.02121) | Aug 2025 | First systematic AgentOps framework |
| [Architecting AgentOps (arxiv 2601.06456)](https://arxiv.org/pdf/2601.06456) | Jan 2026 | Architectural patterns for AgentOps |
