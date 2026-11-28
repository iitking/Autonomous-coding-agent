# Architecture — Autonomous Coding Agent

> A fully autonomous, multi-agent system that reads a GitHub Issue and ships a
> tested, reviewed Pull Request — without human intervention.

---

## Table of Contents

1. [System Overview](#system-overview)
2. [High-Level Architecture](#high-level-architecture)
3. [Agent Pipeline](#agent-pipeline)
4. [State Machine](#state-machine)
5. [Module Reference](#module-reference)
6. [Data Flow](#data-flow)
7. [Safety & Guardrails](#safety--guardrails)
8. [Design Decisions](#design-decisions)
9. [Deployment Topology](#deployment-topology)

---

## System Overview

```
GitHub Issue URL
      │
      ▼
┌─────────────────────────────────────────────────────────┐
│                 Autonomous Coding Agent                 │
│                                                         │
│  Task Analyzer → Planner → [Coder ↔ Tester ↔ Debugger] │
│                                     │                   │
│                             Reviewer → Security         │
│                                     │                   │
│                               PR Writer                 │
└─────────────────────────────────────────────────────────┘
      │
      ▼
  GitHub PR (ready to merge)
```

The agent operates entirely inside a **Docker sandbox** (or native subprocess
when Docker is unavailable) to prevent host-system damage.  All LLM calls flow
through **LiteLLM** so any OpenAI-compatible model can be swapped in via a
single environment variable.

---

## High-Level Architecture

```
┌──────────────────────────────────────────────────────────────────────┐
│  User / CI                                                           │
│  ┌────────┐   CLI / REST API   ┌─────────────────────────────────┐   │
│  │  User  │ ─────────────────▶ │       FastAPI  (src/api/)        │   │
│  └────────┘                   │   POST /runs   WS /runs/{id}/ws  │   │
│                               └────────────┬────────────────────┘   │
│                                            │  asyncio               │
│                               ┌────────────▼────────────────────┐   │
│                               │   LangGraph Orchestrator         │   │
│                               │   (src/orchestrator/graph.py)    │   │
│                               │                                  │   │
│  ┌─────────────────────────── │   AgentState  ─────────────────┐ │   │
│  │ Agents (src/agents/)       │   Budget                       │ │   │
│  │  ┌────────────────────┐    │   Plan / Patches               │ │   │
│  │  │ TaskAnalyzer       │    └───────────────────────────────┘ │   │
│  │  │ RepoAnalyst        │                                        │   │
│  │  │ Planner            │   ┌────────────────────────────────┐   │   │
│  │  │ Coder              │◀─▶│  Tools (src/tools/)            │   │   │
│  │  │ Tester             │   │  FileTools  ShellTools         │   │   │
│  │  │ Debugger           │   │  GitTools   GitHubTools        │   │   │
│  │  │ Reviewer           │   │  SearchTools                   │   │   │
│  │  │ SecurityScanner    │   └────────────────────────────────┘   │   │
│  │  │ PRWriter           │                                        │   │
│  │  └────────────────────┘   ┌────────────────────────────────┐   │   │
│  │                           │  Sandbox (src/sandbox/)        │   │   │
│  │  LLM Client               │  DockerSandbox                 │   │   │
│  │  (src/llm/client.py)      │  run_tests_in_sandbox()        │   │   │
│  │  LiteLLM ──▶ Any LLM      └────────────────────────────────┘   │   │
│  └───────────────────────────────────────────────────────────────┘   │
└──────────────────────────────────────────────────────────────────────┘
```

---

## Agent Pipeline

| # | Agent | Input | Output | Model prompt |
|---|-------|-------|--------|-------------|
| 1 | **TaskAnalyzer** | Issue URL + body | `TaskSpec`, `task_type` | `task_analyzer.md` |
| 2 | **RepoAnalyst** | Repo URL | Cloned repo, context index | `repo_analyst.md` |
| 3 | **Planner** | TaskSpec + repo map | `List[PlanStep]` | `planner.md` |
| 4 | **Coder** | Current `PlanStep` + context | `List[Patch]` | `coder.md` |
| 5 | **Tester** | Patched repo | `TestResult` | — (runs pytest) |
| 6 | **Debugger** | `TestResult` failures | Updated `List[Patch]` | `debugger.md` |
| 7 | **Reviewer** | Full diff | `ReviewReport` | `reviewer.md` |
| 8 | **SecurityScanner** | Full diff | `SecurityReport` | (semgrep + LLM) |
| 9 | **PRWriter** | Patches + reports | PR URL | — |

Steps 4–6 form a **self-healing loop**: if tests fail, the Debugger patches
the code and Tester re-runs, up to `MAX_RETRIES` times.

---

## State Machine

```
                            ┌──────────────┐
                            │    START     │
                            └──────┬───────┘
                                   │
                         ┌─────────▼──────────┐
                         │   analyze_task     │
                         └─────────┬──────────┘
                                   │
                         ┌─────────▼──────────┐
                         │    setup_repo      │
                         └─────────┬──────────┘
                                   │
                         ┌─────────▼──────────┐
                         │  retrieve_context  │
                         └─────────┬──────────┘
                                   │
                         ┌─────────▼──────────┐
                         │       plan         │
                         └─────────┬──────────┘
                                   │
                   ┌───────────────▼───────────────┐
         ┌─────────►             code              │◄──────────────┐
         │         └───────────────┬───────────────┘               │
         │                         │                               │
         │                 ┌───────▼───────┐                       │
         │                 │     test      │                       │
         │                 └───┬───┬───┬───┘                       │
         │  pass_next_step     │   │   │     fail_retry            │
         │ ┌───────────────────┘   │   └──────────────────────┐    │
         │ │                       │ pass_done                │    │
 ┌───────┴──────┐                  │                 ┌────────▼────┴─┐
 │ advance_step │                  │                 │    debugger   │
 └──────────────┘                  │                 └───────────────┘
                                   │
                         ┌─────────▼──────────┐
                         │      review        │
                         └─────────┬──────────┘
                                   │
                         ┌─────────▼──────────┐
                         │     security       │
                         └───┬────────────┬───┘
                    approved │            │ changes_needed
                             │            └────────────────────────┘
                    ┌────────▼─────────┐
                    │    open_pr       │
                    └────────┬─────────┘
                             │
                    ┌────────▼─────────┐
                    │  END (success)   │
                    └──────────────────┘

 * Note: On test failure with retries >= MAX_RETRIES:
   test ──(fail_escalate)──► escalate ──► END (needs_human)
```

Routing is implemented in [`src/orchestrator/router.py`](../src/orchestrator/router.py):

- **`route_after_test`** — decides `pass_next_step | pass_done | fail_retry | fail_escalate`
- **`route_after_review`** — decides `approved | changes_needed`

---

## Module Reference

```
src/
├── config.py            # Pydantic Settings (env-driven)
├── cli.py               # Typer CLI  (`agent solve`, `agent serve`)
│
├── orchestrator/
│   ├── state.py         # AgentState, Budget, TaskSpec, PlanStep, Patch …
│   ├── router.py        # Conditional-edge routing functions
│   └── graph.py         # LangGraph graph construction & `run_agent()`
│
├── agents/              # One file per specialist agent
│   ├── task_analyzer.py
│   ├── repo_analyst.py
│   ├── planner.py
│   ├── coder.py
│   ├── tester.py
│   ├── debugger.py
│   ├── reviewer.py
│   ├── security.py
│   └── pr_writer.py
│
├── llm/
│   ├── client.py        # LiteLLM wrapper + cost estimation
│   └── prompts/         # Markdown system prompts (one per agent)
│
├── tools/
│   ├── file_tools.py    # read/write/patch/search files
│   ├── shell_tools.py   # run_command (sandboxed)
│   ├── search_tools.py  # grep / symbol search
│   ├── git_tools.py     # clone / diff / commit / push
│   └── github_tools.py  # issue fetch / PR creation via REST
│
├── sandbox/
│   └── docker_runner.py # DockerSandbox — isolated test execution
│
├── context/
│   ├── indexer.py       # Chunk files → embeddings index
│   └── repo_map.py      # Build tree-sitter repo map
│
├── memory/
│   └── episodic.py      # EpisodicMemory — per-run event log
│
├── guardrails/
│   ├── command_filter.py # Denylist for dangerous shell commands
│   ├── limits.py         # Token / cost / time budget enforcement
│   └── secrets.py        # Mask API keys / tokens in logs
│
├── utils/
│   ├── logging.py        # structlog setup
│   └── tokens.py         # Token counting helpers
│
└── api/
    └── main.py           # FastAPI app — /runs CRUD + WebSocket stream
```

---

## Data Flow

```
GitHub Issue URL
        │
        ▼
  parse_github_url()          ← github_tools.py
        │
        ▼
  get_issue()                 ← GitHub REST API
        │
        ▼
  TaskAnalyzer.analyze()      ← LLM (task_analyzer.md prompt)
        │  TaskSpec
        ▼
  RepoAnalyst.setup_repo()    ← git clone → sandbox dir
        │
  RepoAnalyst.retrieve_ctx()  ← indexer + repo_map
        │  repo_map str
        ▼
  Planner.plan()              ← LLM (planner.md prompt)
        │  List[PlanStep]
        ▼
  for step in plan:
      Coder.code_step()       ← LLM (coder.md prompt) → Patch list
      apply_patch()           ← file_tools.py
      Tester.run_tests()      ← DockerSandbox → pytest
      if failed:
          Debugger.debug()    ← LLM (debugger.md prompt) → new Patches
          (loop up to MAX_RETRIES)
        │
        ▼
  Reviewer.review()           ← LLM (reviewer.md prompt)
        │
        ▼
  SecurityScanner.scan()      ← semgrep + LLM
        │
        ▼
  PRWriter.open_pr()          ← git push + GitHub REST API → PR URL
```

---

## Safety & Guardrails

### Command Filter

Every shell command passes through `CommandFilter.check()` before execution.
Blocked patterns include:

| Pattern | Reason |
|---------|--------|
| `rm -rf /` | Destroy host filesystem |
| `sudo *` | Privilege escalation |
| `curl … \| sh` | Remote code execution |
| `mkfs.*`, `dd if=…` | Low-level disk writes |
| `shutdown`, `reboot` | Host lifecycle |
| `chmod -R 777 /` | World-writable root |

### Budget Enforcement

`Budget` (in `state.py`) tracks tokens, cost (USD), LLM calls, and wall-clock
time.  `BudgetEnforcer.check()` raises `BudgetExceededError` before any LLM
call that would exceed configured limits:

```
MAX_TOKENS   = 200,000
MAX_COST_USD = 2.00
MAX_LLM_CALLS = 100
MAX_WALL_SECONDS = 1800  (30 min)
```

### Secret Masking

`mask_secrets()` strips API keys from all log output using regex patterns for:
OpenAI (`sk-…`), Anthropic (`sk-ant-…`), GitHub (`ghp_…`, `ghs_…`),
AWS (`AKIA…`), and generic bearer tokens.

### Docker Sandbox

Tests always run inside an **ephemeral Docker container** (Python 3.11-slim
image, no network, read-only bind of host filesystem except the working copy).
The container is removed after each run.

---

## Design Decisions

### 1. Diff-Based Code Edits

The Coder agent emits **unified diffs** (or `<<<EDIT>>>` blocks) rather than
full file rewrites.  This:

- Keeps token usage proportional to change size, not file size
- Preserves context for the Reviewer and human readers
- Enables atomic rollback if a patch fails to apply

### 2. LangGraph for Orchestration

[LangGraph](https://github.com/langchain-ai/langgraph) was chosen over a
simple call-chain because:

- Conditional edges encode the test/debug retry loop declaratively
- State is a typed, immutable snapshot — easy to checkpoint and resume
- Nodes are pure functions — easy to unit-test in isolation

### 3. LiteLLM as LLM Abstraction

[LiteLLM](https://github.com/BerriAI/litellm) proxies all LLM calls so the
model can be swapped by changing `AGENT_MODEL` in `.env` with zero code
changes.  Supported: GPT-4o, Claude 3.5 Sonnet, Gemini 1.5 Pro, Mistral, …

### 4. Self-Healing Test Loop

The `Tester → Debugger → Coder` loop runs up to `MAX_RETRIES` (default 3)
before escalating.  On each iteration the full test output and current diff are
fed back to the Debugger as context, giving it progressively more information.

### 5. Episodic Memory

`EpisodicMemory` logs every significant event (plan generated, patch applied,
test result, review comment) as a structured record.  At the start of each LLM
prompt the most relevant episodes are injected as few-shot context, reducing
repeated mistakes within a run.

---

## Deployment Topology

```
┌─────────────────────────────────────────────────────┐
│  Docker Compose (docker-compose.yml)                │
│                                                     │
│  ┌──────────────┐    ┌──────────────┐               │
│  │  agent-api   │    │  redis       │               │
│  │  (FastAPI)   │◀──▶│  (task queue)│               │
│  │  port 8000   │    └──────────────┘               │
│  └──────┬───────┘                                   │
│         │ spawns                                    │
│  ┌──────▼───────────────────┐                       │
│  │  agent worker containers │                       │
│  │  (Python 3.11-slim)      │                       │
│  │  no network, ro mount    │                       │
│  └──────────────────────────┘                       │
└─────────────────────────────────────────────────────┘
```

> [!NOTE]
> For local development without Docker, set `AGENT_SANDBOX_TYPE=subprocess`
> in `.env` and the agent will run tests in a subprocess instead of a container.

---

## Advanced Features & Stretch Goals

The system implements the following advanced engineering capabilities:

### 1. Parallel Agents (Best-of-N)
Implemented in [`src/orchestrator/parallel.py`](../src/orchestrator/parallel.py). Spawns $N$ candidate solutions concurrently with temperature variations ($T \in [0.2, 0.8]$), runs tests and reviews in parallel isolated directories, scores each candidate ($0.6 \times \text{tests} + 0.4 \times \text{review}$), and selects the highest-scoring candidate.

### 2. Monte-Carlo Tree Search (MCTS)
Implemented in [`src/orchestrator/tree_search.py`](../src/orchestrator/tree_search.py). Explores code modification trajectories using the UCB1 selection algorithm ($C=1.414$), node expansion via Coder, test simulations, and backpropagation of test pass/coverage scores.

### 3. Self-Reflection (Reflexion Pattern)
Implemented in [`src/agents/reflection.py`](../src/agents/reflection.py). After any test failure, the agent extracts a structured `Lesson` (`FAILURE_SUMMARY`, `ROOT_CAUSE`, `WHAT_TO_AVOID`, `BETTER_APPROACH`) injected into subsequent prompt turns to prevent recurring mistakes.

### 4. Test-Driven Development (TDD) Mode
Implemented in [`src/agents/tdd_writer.py`](../src/agents/tdd_writer.py). Inverts execution: writes failing test cases based on task acceptance criteria before writing implementation code (`red` $\to$ `green` $\to$ `refactor`).

### 5. Model Context Protocol (MCP) Server
Implemented in [`src/mcp/`](../src/mcp/). Exposes tools (`read_file`, `list_dir`, `search_code`, `run_command`, `git_diff`, `get_issue`) via stdio JSON-RPC and HTTP/SSE transports for interoperability with Claude Desktop, Cursor, and Zed.

### 6. Multi-Language Support
Implemented in [`src/languages/`](../src/languages/). Modular language adapters for Python, JavaScript/TypeScript (Jest/npm/yarn), Java (Maven/Gradle/JUnit), and Go (`go test`, `golangci-lint`), automatically detected per repository.

### 7. Fine-Tuning & Trajectory Distillation
Implemented in [`src/training/`](../src/training/). Collects resolved multi-turn trajectories into curated datasets exported to OpenAI JSONL and ShareGPT formats for LoRA / QLoRA distillation into smaller models (e.g. Qwen-2.5-Coder-7B).

### 8. Cost-Aware Router & Prompt Caching
- **Cost Router** ([`src/llm/cost_router.py`](../src/llm/cost_router.py)): Classifies task difficulty and context size across CHEAP, MID, and STRONG tiers.
- **Prompt Cache** ([`src/llm/cache.py`](../src/llm/cache.py)): Disk-backed caching and Anthropic native prompt caching for static repo maps and documentation.

### 9. Checkpointing & Long-Running Resumption
Implemented in [`src/orchestrator/checkpoint.py`](../src/orchestrator/checkpoint.py). Atomic JSON state persistence after every node transition, allowing crashed or backgrounded runs to resume without re-computation.

### 10. Automated Evaluation & Regression Monitoring
Implemented in [`evals/auto_eval.py`](../evals/auto_eval.py). Nightly benchmark execution with baseline comparisons and automated alerts on metric regressions (resolve rate drop > 5% or cost spike > 30%).

### 11. GitHub App & VS Code Extension
- **GitHub App** ([`src/github_app/`](../src/github_app/)): Webhook endpoint listening for `@agent fix this` comments on issues and PRs with HMAC-SHA256 signature verification.
- **VS Code Extension** ([`vscode-extension/`](../vscode-extension/)): Native command palette actions to solve issues, launch servers, and monitor runs.

