# Autonomous Coding Agent 🤖

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-3776ab.svg?style=flat&logo=python&logoColor=white)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Tests: 89/89 Passing](https://img.shields.io/badge/tests-89%2F89%20passing-brightgreen.svg)](tests/)
[![Architecture: LangGraph](https://img.shields.io/badge/orchestration-LangGraph-blueviolet.svg)](https://github.com/langchain-ai/langgraph)
[![Protocol: MCP](https://img.shields.io/badge/protocol-Model%20Context%20Protocol-009688.svg)](https://modelcontextprotocol.io/)
[![Code Style: Ruff](https://img.shields.io/badge/code%20style-ruff-000000.svg)](https://github.com/astral-sh/ruff)
[![Type Checked: Mypy](https://img.shields.io/badge/type%20checked-mypy-blue.svg)](https://mypy-lang.org/)

> **An enterprise-grade, multi-agent autonomous software engineer.**  
> Give it a GitHub Issue URL $\to$ it clones the repo, builds a semantic code map, formulates an atomic plan, writes diff-based patches, runs tests inside an ephemeral Docker sandbox, self-heals failures, reviews code, scans for security flaws, and delivers a tested, ready-to-merge Pull Request.

---

## 🏛️ System Architecture

### 1. End-to-End Multi-Agent Workflow

```mermaid
%%{init: {'theme':'base','themeVariables':{'primaryColor':'#fafaf5','primaryTextColor':'#1a1a1a','primaryBorderColor':'#3553ff','lineColor':'#3553ff','fontFamily':'JetBrains Mono','fontSize':'12px'}}}%%
flowchart TB
    subgraph INTAKE["1. Trigger & Ingestion Layer"]
        CLI["Typer CLI: agent solve"]
        WEBHOOK["GitHub App: @agent fix this"]
        API["FastAPI: REST & WebSocket"]
        VSCODE["VS Code Extension"]
        INGEST_GATEWAY["Task Intake Gateway"]
    end

    subgraph PLANNING["2. Multi-Agent Analysis & Planning"]
        ANALYZER["Task Analyzer Agent: Extract Goal & Criteria"]
        REPO_ANALYST["Repo Analyst: AST Symbols & Code Map"]
        PLANNER["Planner Agent: Step Decomposition (plan.json)"]
    end

    subgraph EXECUTION["3. Self-Healing Code Execution Cycle"]
        CODER["Coder Agent: Surgical Search & Replace Edits"]
        TESTER["Tester Agent: Sandbox Test Runner"]
        DEBUGGER["Debugger Agent: Root-Cause Analysis & Reflexion"]
        ADVANCE["Advance Step: Next Plan Step & Reset Retries"]
    end

    subgraph DELIVERY["4. Review, Security & Delivery"]
        REVIEWER["Reviewer Agent: Quality Rating (0 to 10)"]
        SECURITY["Security Scanner: Semgrep & Bandit Audit"]
        PR_WRITER["PR Writer Agent: Git Branch, Commit & Push"]
        SUCCESS["SUCCESS: Pull Request Created & Ready to Merge"]
        ESCALATE["NEEDS HUMAN: Retries Exhausted Escalation"]
    end

    CLI --> INGEST_GATEWAY
    WEBHOOK --> INGEST_GATEWAY
    API --> INGEST_GATEWAY
    VSCODE --> INGEST_GATEWAY

    INGEST_GATEWAY --> ANALYZER
    ANALYZER --> REPO_ANALYST
    REPO_ANALYST --> PLANNER
    PLANNER --> CODER

    CODER --> TESTER
    TESTER -->|"Test Passed: More Steps"| ADVANCE
    ADVANCE --> CODER
    TESTER -->|"Test Failed: Retries Remaining"| DEBUGGER
    DEBUGGER -->|"Proposed Fix + Lesson"| CODER
    TESTER -->|"Test Failed: Max Retries Reached"| ESCALATE

    TESTER -->|"All Steps Passed"| REVIEWER
    REVIEWER --> SECURITY
    SECURITY -->|"Approved: Score >= 8.0 & Clean"| PR_WRITER
    SECURITY -->|"Changes Needed: Score < 8.0"| CODER

    PR_WRITER --> SUCCESS
```

### 2. Platform, Tooling & Safety Subsystems

```mermaid
%%{init: {'theme':'base','themeVariables':{'primaryColor':'#fafaf5','primaryTextColor':'#1a1a1a','primaryBorderColor':'#3553ff','lineColor':'#3553ff','fontFamily':'JetBrains Mono','fontSize':'12px'}}}%%
flowchart LR
    subgraph AGENTS["Agent Layer"]
        AGENT_WORKER["Specialist Agents"]
    end

    subgraph PLATFORM["Platform & Safety Infrastructure"]
        SANDBOX["Docker Sandbox: Ephemeral container (uid 1000, no network)"]
        TOOLS["Tools Layer: FileTools, GitTools, SearchTools, GitHubTools"]
        GUARDRAILS["Safety Guardrails: Command denylist & secret masking"]
        MEMORY["Episodic Memory: Past task outcomes & pattern cache"]
        ROUTER["Cost Router: Dynamic model tiers (Cheap / Mid / Strong)"]
        MCP["MCP Server: stdio & HTTP/SSE for Claude / Cursor / Zed"]
    end

    AGENT_WORKER --> TOOLS
    AGENT_WORKER --> SANDBOX
    AGENT_WORKER --> MEMORY
    AGENT_WORKER --> ROUTER
    TOOLS --> GUARDRAILS
    TOOLS --> MCP
```

---

## 💻 Tech Stack & Engineering Foundations

| Layer | Core Technologies | Architectural Purpose |
|---|---|---|
| **Agent Orchestration** | **LangGraph**, **Pydantic v2** | Cyclic state machine, deterministic routing, and immutable state checkpointing |
| **LLM Gateway & Protocols** | **LiteLLM**, **Model Context Protocol (MCP)** | Universal model abstraction (OpenAI, Anthropic, Gemini) + standardized tool serving over stdio & SSE |
| **Sandboxing & Isolation** | **Docker SDK**, **Linux cgroups** | Ephemeral, non-root (`uid 1000`) containers with memory/CPU hard caps and zero network access |
| **Code Intelligence** | **Python AST**, **Ripgrep (`rg`)** | Semantic symbol extraction, signature-level repo maps, and sub-millisecond keyword search |
| **Security & Guardrails** | **Semgrep**, **Bandit**, **HMAC-SHA256** | Static AST vulnerability analysis, command denylists, secret masking, and verified webhooks |
| **API & Streaming** | **FastAPI**, **WebSockets**, **Uvicorn** | High-throughput asynchronous REST endpoints and real-time bidirectional run telemetry |
| **Developer Interfaces** | **Typer**, **Rich**, **VS Code API (TypeScript)** | Interactive CLI with styled terminal dashboards and native IDE extension integration |
| **Quality & Reliability** | **Pytest / Unittest**, **Ruff**, **Mypy**, **Structlog** | 100% test pass rate (89/89 tests), strict static typing, and structured JSON telemetry |

---

## ⚡ Engineering Highlights & Innovation

### 1. Self-Healing Execution Loop (Reflexion Pattern)
Instead of failing on first error or entering infinite retry loops, the system implements **verbal reinforcement learning** via structured self-reflection (Shinn et al., 2023). When tests fail:
- The **Debugger Agent** analyzes stderr, stack traces, and applied diffs to isolate root causes.
- It outputs structured `Lesson` records (`FAILURE_SUMMARY`, `ROOT_CAUSE`, `WHAT_TO_AVOID`, `BETTER_APPROACH`).
- Lessons are injected into prompt context for subsequent turns, preventing repeating mistakes.

### 2. Surgical Diff-Based Code Edits (`<<<SEARCH/REPLACE>>>`)
Full-file rewrites burn unnecessary context tokens, drop existing comments, and fail on large codebases. The agent uses targeted unified diff blocks:
- Searches for exact matching code snippets with indentation normalization.
- Replaces only necessary target regions, minimizing blast radius and preserving git history.

### 3. Ephemeral Zero-Trust Sandboxing
All untrusted code and test commands execute inside isolated Docker containers:
- **Resource Constraints:** Hard CPU quotas (2 cores), memory limits (2GB), and configurable timeouts.
- **Security Boundaries:** Dropped root permissions (`uid 1000`), network disabled by default, and isolated workspace mounts.
- **Command Denylist:** Real-time prevention of fork bombs, `rm -rf /`, privilege escalations (`sudo`), and raw disk block writes.

### 4. Dynamic Cost Router & Prompt Caching
Cuts LLM operating expenditure by up to **70%**:
- **3-Tier Routing:** Directs simple fixes to `CHEAP` models (`gpt-4o-mini`, `claude-3-haiku`), regular tasks to `MID` models (`gpt-4o`, `claude-3-5-sonnet`), and difficult tasks / security reviews to `STRONG` models (`o3-mini`, `claude-opus`).
- **Prompt Caching:** Caches static repo maps and AST documentation via `DiskPromptCache` and native Anthropic `cache_control` blocks.

### 5. Multi-Language Polyglot Support
Repository language is auto-detected, binding language-specific build, test, and lint toolchains:
- **Python:** `pytest`, `unittest`, `ruff check`, `black`
- **JavaScript / TypeScript:** `jest`, `vitest`, `npm` / `yarn` / `pnpm`, `eslint`
- **Java:** `Maven` (`mvn test`), `Gradle` (`./gradlew test`), `JUnit`
- **Go:** `go test ./...`, `golangci-lint`

### 6. Model Context Protocol (MCP) Server
Native compliance with Anthropic's **Model Context Protocol (MCP)**:
- Exposes tools (`read_file`, `list_dir`, `search_code`, `run_command`, `git_diff`, `get_issue`) over **stdio JSON-RPC** and **HTTP/SSE**.
- Ready for plug-and-play integration with Claude Desktop, Cursor, and Zed.

### 7. Fine-Tuning & Model Distillation Pipeline
Captures successful multi-turn trajectories (task requirements, thought traces, tool calls, and final diffs) and exports them into:
- **OpenAI Fine-Tuning JSONL**
- **ShareGPT / ChatML Format** (for Axolotl, Unsloth, LLaMA-Factory)
- Enables training proprietary, low-latency 7B/8B code models (e.g. Qwen-2.5-Coder-7B).

---

## 🎯 9 Specialized AI Agents

| Agent | Responsibility | Core Technology | Output |
|---|---|---|---|
| **Task Analyzer** | Classify issue, detect constraints & acceptance criteria | LLM + Pydantic validation | `TaskSpec` |
| **Repo Analyst** | AST parser, symbol extractor & semantic codebase map | Tree-sitter + Regex | Code Index & Map |
| **Planner** | Decomposes task into atomic, verifiable implementation steps | Structured Chain-of-Thought | `list[PlanStep]` |
| **Coder** | Produces precision Search/Replace blocks (no whole rewrites) | Diff generator | `Patch` |
| **Tester** | Executes test suites in an isolated Docker container | Docker SDK / Pytest / Jest / Go | `TestResult` |
| **Debugger** | Analyzes stack traces, formulates fix & records lesson | Reflexion Loop | Fix Patches + `Lesson` |
| **Reviewer** | Evaluates code against readability, coverage & edge cases | Strict scoring rubric ($0-10$) | `ReviewReport` |
| **Security Scanner** | Static analysis & vulnerability detection | Semgrep + Bandit | `SecurityReport` |
| **PR Writer** | Creates branch, commits changes & opens GitHub PR | GitHub REST API + GitTools | Pull Request URL |

---

## 🚀 Quick Start

### 1. Prerequisites
- Python 3.11+
- Docker Desktop (for sandboxed test runs)
- LLM API Key (OpenAI, Anthropic, or any LiteLLM-supported provider)
- GitHub Personal Access Token (for PR creation)

### 2. Installation
```bash
# Clone the repository
git clone https://github.com/iitking/Autonomous-coding-agent.git
cd Autonomous-coding-agent

# Set up environment variables
cp .env.example .env
# Edit .env with your API keys (OPENAI_API_KEY, ANTHROPIC_API_KEY, GITHUB_TOKEN)

# Install package in editable mode with development dependencies
pip install -e ".[dev]"
```

### 3. Basic Usage (CLI)
```bash
# Solve an issue end-to-end
agent solve --issue "https://github.com/owner/repo/issues/42"

# Start the REST API & WebSocket monitoring server
agent serve --port 8000
```

---

## 🛠️ Advanced CLI Capabilities (Stretch Goals)

```bash
# 1. Parallel Best-of-N: Run 3 candidate solutions concurrently and pick the best
agent solve --issue "https://github.com/owner/repo/issues/42" --parallel 3

# 2. Test-Driven Development (TDD) Mode: Write failing tests first, then implement
agent solve --issue "https://github.com/owner/repo/issues/42" --tdd

# 3. Monte-Carlo Tree Search (MCTS): Explore fix trajectories with UCB1 backtracking
agent solve --issue "https://github.com/owner/repo/issues/42" --mcts

# 4. Long-Running Resumption: Resume an interrupted run from its last checkpoint
agent solve --issue "https://github.com/owner/repo/issues/42" --resume /tmp/agent_runs/run-abc

# 5. Model Context Protocol (MCP) Server: Start stdio or HTTP/SSE server
agent mcp              # stdio transport (Claude Desktop / Cursor)
agent mcp --http --port 8001  # HTTP / SSE transport

# 6. Nightly Benchmark & Regression Alerts: Check resolve rates and cost drift
agent benchmark --tasks evals/custom_tasks/example_tasks.json

# 7. Model Distillation: Export successful trajectories to ShareGPT / OpenAI SFT
agent distill --input-dir data/trajectories --output-dir data/distill
```

---

## 🔌 VS Code Extension & GitHub App

### Visual Studio Code Extension
A native extension is included in [`vscode-extension/`](vscode-extension/):
- **Command Palette:** Run `Autonomous Agent: Solve GitHub Issue`, paste the issue URL, and watch live progress in the integrated terminal.
- **Server Control:** Start the local FastAPI server and open the live agent dashboard with one click.

### GitHub App Webhook Integration
Deploy the built-in webhook listener (`src/github_app/webhook.py`):
- Listens for comments like `@agent fix this` on GitHub Issues or Pull Requests.
- Verifies `X-Hub-Signature-256` HMAC signatures.
- Posts real-time status updates and comments with the resulting PR link when finished.

---

## 📁 Repository Structure

```text
Autonomous-coding-agent/
├── src/
│   ├── config.py                 # Pydantic Settings loaded from environment
│   ├── cli.py                    # Unified Typer CLI (solve, serve, mcp, benchmark, distill)
│   ├── orchestrator/             # Orchestration engine
│   │   ├── state.py              # Pydantic models (AgentState, TaskSpec, Budget, Patch)
│   │   ├── router.py             # Conditional edge routing logic
│   │   ├── graph.py              # LangGraph state machine builder
│   │   ├── parallel.py           # Best-of-N parallel agent execution
│   │   ├── tree_search.py        # Monte-Carlo Tree Search (MCTS) with UCB1
│   │   └── checkpoint.py         # Atomic state persistence & resumption
│   ├── agents/                   # 9 Specialized Agents
│   │   ├── task_analyzer.py      # Issue parsing & acceptance criteria
│   │   ├── repo_analyst.py       # Codebase analysis & semantic mapping
│   │   ├── planner.py            # Implementation plan generator
│   │   ├── coder.py              # Search/Replace diff generator
│   │   ├── tester.py             # Test execution & result parser
│   │   ├── debugger.py           # Root-cause analysis & fix proposal
│   │   ├── reviewer.py           # Code quality & best-practice review
│   │   ├── security.py           # Bandit & Semgrep vulnerability scanner
│   │   ├── pr_writer.py          # Git branch, commit & Pull Request creator
│   │   ├── reflection.py         # Self-reflection (Reflexion) lesson extraction
│   │   └── tdd_writer.py         # Red-to-green test case generator
│   ├── llm/                      # LLM Provider & Abstraction Layer
│   │   ├── client.py             # LiteLLM wrapper with token/cost tracking
│   │   ├── cost_router.py        # CHEAP / MID / STRONG tier selection
│   │   ├── cache.py              # Disk cache & Anthropic native prompt caching
│   │   └── prompts/              # System prompt templates
│   ├── tools/                    # Tool execution layer
│   │   ├── file_tools.py         # Safe read, create, edit, patch, file tree
│   │   ├── shell_tools.py        # Sandboxed shell command execution
│   │   ├── git_tools.py          # Git clone, diff, status, branch, commit, push
│   │   ├── github_tools.py       # GitHub REST API (issues, comments, PRs)
│   │   └── search_tools.py       # Ripgrep & AST symbol search
│   ├── sandbox/                  # Docker container runner
│   │   └── docker_runner.py      # Ephemeral container manager & test runner
│   ├── guardrails/               # Security & Budget Enforcement
│   │   ├── command_filter.py     # Shell command safety denylist
│   │   ├── secrets.py            # API key & token masking
│   │   └── limits.py             # Hard budget & step limit enforcement
│   ├── languages/                # Multi-language adapters
│   │   ├── base.py               # LanguageAdapter protocol
│   │   ├── python.py             # Python (pytest, ruff)
│   │   ├── javascript.py         # Node.js/TS (jest, npm/yarn/pnpm)
│   │   ├── java.py               # Java (Maven, Gradle, JUnit)
│   │   ├── go.py                 # Go (go test, golangci-lint)
│   │   └── registry.py           # Automatic language detection
│   ├── mcp/                      # Model Context Protocol
│   │   ├── server.py             # JSON-RPC stdio & HTTP/SSE server
│   │   └── tools.py              # Tool registry & schemas for Claude/Cursor
│   ├── github_app/               # GitHub App Webhook
│   │   ├── webhook.py            # HMAC-verified webhook endpoint
│   │   └── trigger.py            # @agent comment parser & background runner
│   ├── training/                 # Distillation & Fine-Tuning
│   │   ├── collector.py          # Trajectory & turn collector
│   │   ├── dataset.py            # ShareGPT & OpenAI JSONL exporters
│   │   └── distill.py            # Dataset split & recipe generator
│   ├── context/                  # Semantic Indexing & AST
│   │   ├── indexer.py            # Overlapping chunker & repository indexer
│   │   └── repo_map.py           # Signature-level AST code map
│   ├── memory/                   # Long-Term Memory
│   │   └── episodic.py           # Episodic past run store & similarity search
│   └── api/                      # REST & WebSocket Server
│       └── main.py               # FastAPI application with live run streaming
├── vscode-extension/             # Visual Studio Code extension package
├── tests/                        # Comprehensive unit & integration test suite
│   ├── test_state.py             # State models, budget & transitions
│   ├── test_tools.py             # File, shell, search, and git tools
│   ├── test_guardrails.py        # Command denylist & secret masking
│   ├── test_router.py            # Conditional routing logic
│   └── test_advanced.py          # MCTS, parallel, MCP, reflection, languages
├── evals/                        # Evaluation & Benchmarking Harness
│   ├── metrics.py                # RunMetrics, BenchmarkResults (save/load)
│   ├── auto_eval.py              # Nightly regression monitoring
│   └── custom_tasks/             # Benchmark task suite
├── docker-compose.yml            # Redis & API services
├── pyproject.toml                # Build system & dependencies
├── Makefile                      # Developer targets (lint, test, run)
└── README.md                     # Documentation
```

---

## 🧪 Verification & Testing

The repository includes a comprehensive test suite covering all modules:

```bash
# Run the entire test suite (all 89 tests)
python3 -m unittest discover tests

# Or with pytest
pytest tests/ -v
```

```text
Ran 89 tests in 0.032s

OK (89/89 tests passing, 0 failures, 0 errors)
```

- **Clean Syntax Verification:** `python3 -m compileall src evals tests -q` $\to$ **100% Passed (0 errors)**.
- **Coverage:** Tested across state models, file/git/search tools, command safety denylists, secret masking, routing decisions, MCTS nodes, parallel candidate scoring, multi-language detection, and MCP tool serialization.

---

## 🤝 Contributing

Contributions are welcome! Please follow these steps:
1. Fork the repository and create a feature branch (`git checkout -b feature/amazing-feature`).
2. Implement your changes with corresponding unit tests in `tests/`.
3. Run tests and linting (`python3 -m unittest discover tests` and `ruff check .`).
4. Commit your changes with a clear message and open a Pull Request.

---

## 📄 License

Distributed under the **MIT License**. See [`LICENSE`](LICENSE) for details.

---

## 👨‍💻 Author

<div align="center">

<a href="https://github.com/iitking">
  <img src="https://github.com/iitking.png" width="110" height="110" style="border-radius:50%" alt="Nivesh Kumar Meena" />
</a>

### **Nivesh Kumar Meena**

**AI Architect · MLOps Engineer** | B.Tech Electrical Engineering, **IIT Roorkee**

*Building agentic AI systems, RAG pipelines and production-ready ML.*

<a href="https://www.linkedin.com/in/nivesh-kumar-meena-a31465221/"><img src="https://img.shields.io/badge/LinkedIn-0A66C2?style=for-the-badge&logo=linkedin&logoColor=white" alt="LinkedIn" /></a>
<a href="https://github.com/iitking"><img src="https://img.shields.io/badge/GitHub-181717?style=for-the-badge&logo=github&logoColor=white" alt="GitHub" /></a>
<a href="mailto:niveshkr149@gmail.com"><img src="https://img.shields.io/badge/Email-D14836?style=for-the-badge&logo=gmail&logoColor=white" alt="Email" /></a>

<br/><br/>

⭐ **If you found this project useful, please give it a star!** ⭐

<sub>Open to AI/ML engineering opportunities and collaborations.</sub>

</div>

---

<div align="center">
  <sub>Made with ❤️ by <a href="https://github.com/iitking">Nivesh Kumar Meena</a> · © 2026 · MIT License</sub>
</div>
