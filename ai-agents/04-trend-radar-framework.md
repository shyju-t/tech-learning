# Trend Radar Framework

How to detect what's emerging in any technology field *before* it's mainstream — so you can be among the first to learn and write about it.

The system is **topic-agnostic**. Each topic (AI agents, small language models, etc.) is a **profile** — a JSON config that defines what to search for. The collector, the 5-filter test, the report format, and the `/trend-radar` command all work the same regardless of topic.

## How to Use the Trend Radar

### Prerequisites (one-time setup)

```bash
cd ai-agents/trend-radar
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Optional but recommended — for GitHub API to not get rate-limited:
```bash
export GITHUB_TOKEN=your_github_personal_access_token
```

### Running a Scan

Open Claude Code in this project directory and type:

```
/trend-radar                  # ai-agents profile, last 14 days (default)
/trend-radar 7                # ai-agents profile, last 7 days
/trend-radar slm              # small language models profile, 14 days
/trend-radar slm 7            # small language models profile, 7 days
/trend-radar ai-agents 30     # ai-agents profile, last 30 days
```

### Available Profiles

| Profile | Topic | What It Tracks |
|---------|-------|---------------|
| `ai-agents` (default) | AI Agents | Agent frameworks, MCP, harness engineering, multi-agent, safety, AgentOps |
| `slm` | Small Language Models | On-device inference, distillation, quantization, pruning, edge deployment, model merging |

To list profiles from the command line:
```bash
.venv/bin/python collector.py --list-profiles
```

### Creating a New Profile

To add a new topic, create a JSON file in `profiles/`:

```bash
cp profiles/ai-agents.json profiles/your-topic.json
```

Then edit it to change the search terms, repos, subreddits, and packages. The profile structure:

```json
{
  "_meta": {
    "topic": "Your Topic Name",
    "description": "One-line description of what this profile tracks",
    "last_updated": "2026-06-28",
    "update_reason": "Initial profile"
  },
  "arxiv":          { "categories": [...], "title_terms": [...] },
  "github":         { "queries": [...], "keywords": [...] },
  "github_awesome": { "repos": [...] },
  "hackernews":     { "queries": [...], "keywords": [...], "min_points": 10 },
  "reddit":         { "subreddits": [...], "query": "..." },
  "huggingface":    { "keywords": [...] },
  "pypi":           { "packages": [...] }
}
```

Any source section can be omitted — the collector skips sources with empty config.

### What Happens When You Run It

The `/trend-radar` command is a Claude Code custom slash command (defined in `.claude/commands/trend-radar.md`). When you run it, Claude executes a 5-phase pipeline:

```
Phase 1 — GATHER CONTEXT
  Claude reads the profile JSON, any topic-specific files (topic map,
  framework doc), and the most recent previous report for this profile.

Phase 2 — EVOLVE PROFILE
  Claude reviews the profile against what it learned from the last
  report. It adds new search terms that emerged (e.g., a new framework
  name, a new research concept), removes stale terms (deprecated
  projects, renamed packages), and adds new repos/subreddits/packages
  worth tracking. Every change is logged in _meta.update_reason.

Phase 3 — COLLECT DATA
  Claude runs collector.py with the profile, which scans up to
  7 sources in parallel:
    • arXiv — papers matching profile's categories + title terms
    • GitHub Search — new repos matching profile's queries
    • GitHub Awesome-lists — commits to profile's tracked repos
    • Hacker News — discussions matching profile's search terms
    • Reddit — posts in profile's subreddits
    • HuggingFace — daily papers matching profile's keywords
    • PyPI — download velocity for profile's tracked packages
  Raw JSON is saved to reports/<profile>/raw/YYYY-MM-DD.json.
  Claude then runs 3-5 web searches to catch signals APIs miss.

Phase 4 — SYNTHESIZE REPORT
  Claude reads the raw JSON, applies the 5-Filter Test (Part 2 below)
  to every signal cluster, and writes a structured markdown report to
  reports/<profile>/YYYY-MM-DD.md. The report includes:
    • Executive summary — what to learn/write about this week
    • A/B/C tier trends with evidence and content opportunities
    • Top papers, rising repos, community discussions
    • PyPI adoption trends with velocity indicators
    • Updated watch list with tier changes tracked

Phase 5 — UPDATE MASTER FILES
  For ai-agents: updates the watch list in this file (Part 4 below).
  For other profiles: the report's watch list carries forward between runs.
```

### What You Get

After each run, two files are created per profile:

| File | What's In It |
|------|-------------|
| `reports/<profile>/raw/YYYY-MM-DD.json` | Raw signal data from all sources (for reference/re-analysis) |
| `reports/<profile>/YYYY-MM-DD.md` | Synthesized trend report with A/B/C tiers, papers, repos, and action items |

Plus the profile JSON may be updated with new terms/repos/packages discovered during the scan.

### Reading the Report

The most important sections to read first:

1. **Executive Summary** — one paragraph on what matters most right now
2. **A-Tier: Act Now** — trends to learn and write about within 72 hours (see Part 5 below for the write-up playbook)
3. **Package Adoption Trends** — PyPI downloads reveal real adoption, not hype

### Recommended Cadence

Run `/trend-radar` weekly (Sunday or Monday) for your primary profile. Run secondary profiles monthly or when you want to explore a new area. Between runs, spend ~15 min on manual sources the collector can't reach (newsletters, X/Twitter). See Part 3 for the weekly routine.

### Project Structure

```
trend-radar/
├── collector.py          # Data fetcher — reads profile, scans APIs, returns JSON
├── profiles/             # One JSON config per topic (self-evolving)
│   ├── ai-agents.json    # AI agents search config
│   └── slm.json          # Small language models search config
├── requirements.txt      # Python deps: requests, feedparser
├── .venv/                # Python virtual environment
├── .gitignore
└── reports/
    ├── ai-agents/        # Reports for ai-agents profile
    │   ├── raw/          # Raw JSON (gitignored)
    │   └── *.md          # Synthesized trend reports
    └── slm/              # Reports for slm profile
        ├── raw/
        └── *.md

.claude/commands/
└── trend-radar.md        # The Claude Code command that orchestrates everything
```

---

## Part 1: The Signal Stack

Not all sources are equal. Stack them in a pipeline: **raw signals** (high noise, early) -> **filtered feeds** (curated, 1-2 week lag) -> **analysis layer** (synthesized, 2-4 week lag). You want to operate between raw and filtered — catching things after the noise settles but before everyone writes about them.

Sources marked with **[automated]** are scanned by `collector.py`. The rest require manual checking or are used by Claude's web search supplement.

### Tier 1: Raw Signals (Earliest, Noisiest)

These surface things 2-6 weeks before they hit newsletters.

| Source | What to Watch | Cadence | Why It Matters |
|--------|--------------|---------|----------------|
| **arXiv cs.MA + cs.AI** [automated] | Papers with "agent" in title, search terms from `queries.json` | `/trend-radar` | Agent papers appear here 3-6 months before conference publication |
| **Hugging Face Daily Papers** [automated] | Top-voted papers matching agent keywords | `/trend-radar` | Community upvotes filter noise — top 5 daily papers are almost always worth reading |
| **GitHub Search** [automated] | New repos matching queries, sorted by stars | `/trend-radar` | Early star velocity predicts which projects will matter |
| **GitHub Awesome-lists** [automated] | Recent commits to curated agent/MCP lists | `/trend-radar` | What's being added to curated lists = what curators think matters |
| **Hacker News** [automated] | Agent discussions sorted by points | `/trend-radar` | Builder community signal — high-point HN posts reflect practitioner interest |
| **Reddit** [automated] | Agent posts in r/LocalLLaMA, r/MachineLearning, r/ClaudeAI | `/trend-radar` | Reddit catches practitioner buzz before Twitter influencers amplify it |
| **PyPI Downloads** [automated] | Download velocity for 15 agent packages | `/trend-radar` | Real adoption signal — downloads don't lie like stars can |
| **star-history.com** | Repos crossing inflection points (hockey-stick curves) | Manual | Distinguishes real traction from launch-day hype |
| **OSSInsight** (ossinsight.io/trending/ai) | Real-time AI repo rankings with weekly/monthly velocity | Manual | Quantitative GitHub trend tracking — shows momentum, not just snapshots |
| **X/Twitter key accounts** | Simon Willison, Swyx, Lilian Weng, framework maintainers | Manual | These people surface papers/tools 1-2 weeks before newsletters cover them |

### Tier 2: Filtered Feeds (Curated, 1-2 Week Lag)

Things that made it past the noise filter. If you only have 15 min/week, use these.

| Source | What It Covers | Cadence |
|--------|---------------|---------|
| **Latent Space** (latent.space) | Deepest agent engineering analysis. Swyx & Alessio interview builders. | Weekly podcast + newsletter |
| **AlphaSignal** (alphasignal.ai) | Weekly ML research digest, 180k+ subscribers. Agent papers are a regular section. | Weekly |
| **Chain of Thought** (chainofthought.xyz) | Strategic agentic AI analysis — connects research to industry moves | Weekly |
| **The Rundown AI** (therundown.ai) | Broad daily AI news, 2M+ readers. Good for catching product launches. | Daily |
| **VoltAgent/awesome-ai-agent-papers** | Weekly-updated 2026 agent papers — memory, eval, workflows, security | GitHub (weekly) |
| **caramaschiHG/awesome-ai-agents-2026** | 300+ resources, monthly updates. New additions = new trends. | GitHub (monthly) |

### Tier 3: Analysis Layer (Synthesized, 2-4 Week Lag)

Useful for understanding *why* something matters, not for catching it first.

| Source | What It Covers | Cadence |
|--------|---------------|---------|
| **Gartner Hype Cycle for Agentic AI** | First agent-specific Hype Cycle (2026 edition). Maps 25+ technologies by maturity. Agentic AI currently at Peak of Inflated Expectations. | Annual |
| **Google Cloud AI Agent Trends Report** | Industry adoption data, enterprise patterns | Annual |
| **Exploding Topics** (explodingtopics.com) | Early keyword/topic detection before mainstream. Search "agent" monthly. | Monthly |
| **Google Trends** | Compare term velocity — e.g. "MCP" vs "function calling" vs "context engineering" | Monthly |
| **Benchmark leaderboards** | SWE-bench Verified, GAIA, WebArena, TAU-bench, AgentBench — tracked at benchmarkingagents.com | Ongoing |

---

## Part 2: The Trend Evaluation Framework

Detecting a signal is step one. The harder problem: **is this a real trend or noise?**

### The 5-Filter Test

Run every new signal through these filters before investing time:

```
Signal detected (new paper/repo/tool/term)
    │
    ▼
┌─────────────────────────────────────────────┐
│  Filter 1: PROBLEM FILTER                   │
│  Does it solve a real production problem?    │
│  Or is it a solution looking for a problem?  │
│                                             │
│  Pass: "context windows overflow at 50       │
│         tool calls" → real pain point        │
│  Fail: "agents that write poetry about       │
│         their own reasoning" → academic toy  │
└──────────────────┬──────────────────────────┘
                   ▼
┌─────────────────────────────────────────────┐
│  Filter 2: ADOPTION VELOCITY                │
│  Is it growing fast relative to its age?    │
│                                             │
│  Check: star-history.com slope, npm weekly  │
│  downloads trend, pip install counts        │
│                                             │
│  Heuristic: >1000 stars/month in months 2-4 │
│  (month 1 is launch hype, ignore it)        │
└──────────────────┬──────────────────────────┘
                   ▼
┌─────────────────────────────────────────────┐
│  Filter 3: BUILDER SIGNAL                   │
│  Are serious builders (not influencers)      │
│  talking about it?                          │
│                                             │
│  Check: Are framework maintainers, company  │
│  eng blogs, or benchmark authors engaging?  │
│  Or only Twitter hype accounts?             │
│                                             │
│  Strong signal: PR merged into a major      │
│  framework. Weak signal: viral tweet.       │
└──────────────────┬──────────────────────────┘
                   ▼
┌─────────────────────────────────────────────┐
│  Filter 4: CONVERGENCE                      │
│  Are multiple independent teams arriving    │
│  at the same idea from different angles?    │
│                                             │
│  Example: "context engineering" appeared in  │
│  3 papers, 2 blog posts, and 1 framework   │
│  update within 4 weeks → real trend         │
│                                             │
│  Counter: single-paper, single-author idea  │
│  with no follow-up → wait and watch         │
└──────────────────┬──────────────────────────┘
                   ▼
┌─────────────────────────────────────────────┐
│  Filter 5: TIMING WINDOW                    │
│  Can you be early enough to matter?         │
│                                             │
│  Too early: no tooling, can't build with it │
│  Too late: >5 Medium posts already exist    │
│  Sweet spot: tooling exists, <3 good        │
│  write-ups, practitioners are confused      │
│                                             │
│  "When smart people are asking questions    │
│   but no one has good answers yet"          │
└──────────────────┬──────────────────────────┘
                   ▼
         INVEST TIME HERE
```

### Scoring Shortcut

Quick decision matrix when you don't have time for the full analysis:

| Signal | Score | Action |
|--------|-------|--------|
| Passes all 5 filters | **A — Act Now** | Drop what you're studying. Learn this. Write about it this week. |
| Passes 3-4 filters | **B — Queue** | Add to your next 2-week study block. Bookmark key resources. |
| Passes 1-2 filters | **C — Watch** | Add to your monthly check list. Don't invest time yet. |
| Passes 0 filters | **D — Ignore** | Move on. Don't even bookmark it. |

---

## Part 3: The Self-Evolving Profile System

The hardest part of trend detection is keeping your search terms fresh. A query for "AutoGen" in January 2026 is stale by July if the project rebranded. The system solves this with **profiles** — JSON config files in `profiles/` that Claude reviews and updates every time you run `/trend-radar`.

### How Profiles Work

Each topic gets its own profile (`profiles/ai-agents.json`, `profiles/slm.json`, etc.). The collector reads all search parameters from the active profile — nothing is hardcoded. Example structure:

```json
{
  "_meta": {
    "topic": "AI Agents",
    "last_updated": "2026-06-28",
    "update_reason": "Added context engineering terms after A-tier detection"
  },
  "arxiv":      { "categories": [...], "title_terms": [...] },
  "github":     { "queries": [...], "keywords": [...] },
  "hackernews": { "queries": [...], "min_points": 10 },
  "reddit":     { "subreddits": [...], "query": "..." },
  "pypi":       { "packages": [...] }
}
```

### What Gets Evolved Each Run

Before collecting data, Claude evaluates the active profile against what it learned from the last report:

| Check | Example |
|-------|---------|
| **Stale terms** | Framework renamed → update search query |
| **Missing new terms** | Last report surfaced "instruction bleed" → add to arXiv title_terms |
| **New repos to watch** | Awesome-list with rapid growth → add to github_awesome.repos |
| **New packages** | New SDK launched → add to pypi.packages |
| **Dead packages** | Project archived → remove from pypi.packages |
| **New communities** | Topic-focused subreddit grew → add to reddit.subreddits |

Every change is logged in `_meta.update_reason` so you can trace how your radar evolved over time.

### The Weekly Routine

```
Step 1: Run /trend-radar                                      [~3 min]
        → Collector scans 7 sources, Claude synthesizes report
        → Read the executive summary and A-tier findings

Step 2: Read Latent Space + AlphaSignal newsletters            [10 min]
        → These are filtered feeds the collector can't reach
        → Note anything the automated scan missed

Step 3: Quick X/Twitter scroll                                 [5 min]
        → Follow framework maintainers, not influencers
        → If you spot a signal, note it for next /trend-radar run

Total: ~18 min/week (down from 45 min manual)
```

---

## Part 4: The Trend Watch List

Maintain a living list. This is your radar screen.

### Template

```markdown
## Trend Watch List — Updated: [DATE]

### A-Tier: Act Now (learning + writing this month)
| Trend | First Spotted | Filters Passed | My Content Plan |
|-------|--------------|----------------|-----------------|
| ...   | ...          | ...            | ...             |

### B-Tier: Queued (next 2-week study block)
| Trend | First Spotted | Filters Passed | Key Resource to Read First |
|-------|--------------|----------------|---------------------------|
| ...   | ...          | ...            | ...                       |

### C-Tier: Watching (monthly check)
| Trend | First Spotted | Why Watching | Next Check Date |
|-------|--------------|-------------|-----------------|
| ...   | ...          | ...         | ...             |

### Graveyard (Dropped — and why)
| Trend | Was | Dropped Because |
|-------|-----|----------------|
| ...   | B   | Adoption stalled after month 2, only 1 paper |
```

### Current Watch List (July 2026 Snapshot)

Based on our topic map research:

| Trend | Tier | Rationale |
|-------|------|-----------|
| Context engineering (replacing "agentic RAG") | A | Term convergence across 3+ sources, practitioners confused, <5 good write-ups |
| Harness engineering as named discipline | A | Multiple blog posts + our deep dive, still no canonical reference |
| MCP stateless redesign (July 2026) | A | Ships this month, every framework will need to adapt |
| AgentOps / agent CI/CD | B | Real problem, early tooling (Braintrust, AgentOps.ai), few good comparisons |
| Agent safety / AgentAlign findings | B | 90%→20% refusal drop is alarming, few practitioners discussing implications |
| Benchmark reward-hacking (UC Berkeley) | B | Invalidates how people compare agents, under-discussed |
| Self-evolving / self-improving agents | C | Hot research, zero production tooling. Watch for framework support. |
| Computer use agents | C | 2.7-4.3x less efficient than humans. Watch for efficiency improvements. |
| FoldAgent / protein-domain agents | C | Narrow domain, but shows agent pattern spreading beyond software |

---

## Part 5: The "First to Write" Playbook

Detecting a trend is worthless if you don't act on it. Here's how to be the person who writes the definitive early piece.

### The 72-Hour Rule

When you spot an A-tier trend:

```
Hour 0-4:    Read the primary source (paper, repo, announcement)
Hour 4-8:    Build something small with it (or reproduce key claims)
Hour 8-24:   Write a first draft — focus on "what this means for builders"
Hour 24-48:  Edit, add code examples, add your take on implications
Hour 48-72:  Publish. Share on X, Reddit, HN.
```

Why 72 hours? In AI agents, the "first good write-up" window is about 1-2 weeks after a paper/tool drops. Most people:
- Week 1: Notice it, bookmark it, tweet "interesting"
- Week 2: A few shallow summaries appear
- Week 3: Good analysis starts appearing

If you publish a thoughtful piece with code in **week 1**, you own the search results for that topic.

### Content Templates That Work

**Template 1: "I tried X so you don't have to"**
- Build with the new tool/technique
- Show what worked, what broke, what's missing
- Compare to the thing it's replacing
- Give a verdict: ready for production or not?
- *Best for: new frameworks, tools, APIs*

**Template 2: "What [PAPER] actually means for practitioners"**
- Translate the paper's contribution into plain English
- Identify the 1-2 insights that matter for builders
- Show where this fits in the current landscape
- Predict what it enables that wasn't possible before
- *Best for: research papers, benchmarks*

**Template 3: "The [CONCEPT] landscape in [MONTH YEAR]"**
- Map all the players/approaches in an emerging area
- Create a comparison table no one else has made
- Identify gaps and predictions
- *Best for: emerging categories (like "context engineering" or "AgentOps")*

### Where to Publish (Ranked by Agent Community Reach)

1. **Your own blog/Substack** — you own the SEO, it compounds
2. **Dev.to or Hashnode** — technical audience, good distribution
3. **Reddit r/MachineLearning or r/LocalLLaMA** — if it's a research breakdown
4. **Hacker News** — if it's a genuine "I built/tried X" post (not marketing)
5. **X/Twitter thread** — for quick takes that link to the full post

---

## Part 6: GitHub Orgs & Repos to Watch

These orgs and repos are tracked automatically via the `ai-agents` profile → `collector.py`. The awesome-list repos are checked for recent commits (new additions = new trends). GitHub search queries surface new repos from these orgs.

To add a new org or repo to the automated scan, update `profiles/ai-agents.json`:
- New awesome-list → add to `github_awesome.repos`
- New search angle → add to `github.queries`
- New keyword to filter by → add to `github.keywords`

### Orgs (in github.queries search scope)

| Org | Why |
|-----|-----|
| `anthropics` | Claude Agent SDK, MCP spec |
| `langchain-ai` | LangGraph, LangSmith — market leader signals |
| `google` | ADK, Gemini agent capabilities |
| `microsoft` | AutoGen, Semantic Kernel |
| `crewAI` | Multi-agent orchestration |
| `NousResearch` | Open-source agent models |
| `bytedance` | deer-flow and other agent infra |
| `e2b-dev` | Agent sandboxing (code execution) |
| `NirDiamant` | GenAI_Agents, RAG_Techniques — educational repos |

### Awesome-lists (in github_awesome.repos — commit-tracked)

| Repo | What It Tells You |
|------|-------------------|
| `punkpeye/awesome-mcp-servers` (89.9k) | MCP ecosystem growth — new entries = new integration patterns |
| `e2b-dev/awesome-ai-agents` (28.5k) | New agent projects getting recognized |
| `VoltAgent/awesome-ai-agent-papers` | Weekly paper curation — saves you arXiv scanning time |
| `caramaschiHG/awesome-ai-agents-2026` | Monthly snapshot of the whole landscape |
| `NirDiamant/GenAI_Agents` | Educational agent implementations |

---

## Part 7: Conferences & Benchmarks Calendar

### Key Dates to Watch

| Event | When | What to Watch For |
|-------|------|-------------------|
| **ICML 2026** | July 2026 | AIWILD workshop (agent safety/security), new agent papers |
| **MCP Stateless Redesign** | July 2026 | Breaking changes, migration patterns |
| **AAMAS 2026** | TBD | Primary multi-agent systems venue, OptLearnMAS workshop |
| **NeurIPS 2026** | Dec 2026 | Agent tracks, benchmark papers, new paradigms |
| **Agents 4 Science** (Stanford) | TBD | Agents as research tools — bleeding edge |

### Benchmark Watch

When a benchmark leaderboard shuffles significantly, it usually means a new technique works. Track these:

| Benchmark | What It Measures | Where to Check |
|-----------|-----------------|----------------|
| SWE-bench Verified | Coding agents | swebench.com |
| GAIA | General AI assistants | huggingface.co/gaia-benchmark |
| WebArena | Web navigation agents | webarena.dev |
| TAU-bench | Tool-augmented agents | github.com/sierra-research/tau-bench |
| AgentBench | Multi-environment agent performance | agentbench.org |

**Caveat**: UC Berkeley showed all 8 major agent benchmarks are reward-hackable to ~100% (April 2026). Read benchmark results critically — improvements may reflect gaming, not capability.

---

## Quick Reference: The System in One Glance

```
/trend-radar [profile] [days]
    │
    ▼
EVOLVE PROFILE ──► COLLECT DATA ──► SYNTHESIZE REPORT
(Claude reviews    (collector.py     (Claude applies
 profiles/*.json,   hits 7 APIs       5-Filter Test,
 adds/removes       in parallel,      produces dated
 terms based on     saves raw JSON)   markdown report
 last report)                         with A/B/C/D tiers)
    │                                        │
    ▼                                        ▼
profiles/ai-agents.json              reports/ai-agents/YYYY-MM-DD.md
profiles/slm.json                    reports/slm/YYYY-MM-DD.md
(self-evolving                       (actionable: what to
 per-topic configs)                   learn + write about)

PROFILES:  ai-agents (default), slm, ... (add your own)
AUTOMATED: 7 sources — arXiv, GitHub, HN, Reddit, HuggingFace,
           awesome-lists, PyPI downloads
MANUAL:    Newsletters, X/Twitter, star-history.com, Google Trends

TIME: /trend-radar (~3 min) + newsletters + X scroll (~15 min) = ~18 min/week
GOAL: 1 A-tier write-up per month = 12/year = recognized expert
```
