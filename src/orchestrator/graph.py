"""
LangGraph workflow definition — the main orchestration graph.

Nodes  = agent functions
Edges  = deterministic transitions
Conditional edges = routing decisions based on state
"""
from __future__ import annotations

import asyncio

from src.orchestrator.state import AgentState, Budget
from src.orchestrator.router import route_after_review, route_after_test
from src.utils.logging import get_logger, setup_logging

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Node wrappers — each takes a state dict, returns updated state dict
# ---------------------------------------------------------------------------

def node_analyze_task(state: dict) -> dict:
    s = AgentState(**state)
    from src.agents.task_analyzer import analyze_task
    return {**state, **analyze_task(s)}


def node_setup_repo(state: dict) -> dict:
    s = AgentState(**state)
    from src.agents.repo_analyst import setup_repo
    return {**state, **setup_repo(s)}


def node_retrieve_context(state: dict) -> dict:
    s = AgentState(**state)
    from src.agents.repo_analyst import retrieve_context
    return {**state, **retrieve_context(s)}


def node_plan(state: dict) -> dict:
    s = AgentState(**state)
    from src.agents.planner import plan
    return {**state, **plan(s)}


def node_code(state: dict) -> dict:
    s = AgentState(**state)
    from src.agents.coder import code_step
    return {**state, **code_step(s)}


def node_test(state: dict) -> dict:
    s = AgentState(**state)
    from src.agents.tester import run_tests
    return {**state, **run_tests(s)}


def node_debug(state: dict) -> dict:
    s = AgentState(**state)
    from src.agents.debugger import debug
    return {**state, **debug(s)}


def node_advance_step(state: dict) -> dict:
    """Advance to the next plan step and reset retry counter."""
    return {**state, "current_step": state.get("current_step", 0) + 1, "retry_count": 0}


def node_review(state: dict) -> dict:
    s = AgentState(**state)
    from src.agents.reviewer import review
    return {**state, **review(s)}


def node_security(state: dict) -> dict:
    s = AgentState(**state)
    from src.agents.security import security_scan
    return {**state, **security_scan(s)}


def node_open_pr(state: dict) -> dict:
    s = AgentState(**state)
    from src.agents.pr_writer import open_pr
    return {**state, **open_pr(s), "status": "success"}


def node_escalate(state: dict) -> dict:
    logger.warning("escalating_to_human", run_id=state.get("run_id"))
    return {
        **state,
        "status": "needs_human",
        "human_question": "Agent could not resolve the issue after maximum retries. Please review.",
    }


# ---------------------------------------------------------------------------
# Route adapter wrappers (take dict, return str)
# ---------------------------------------------------------------------------

def _route_after_test(state: dict) -> str:
    return route_after_test(AgentState(**state))


def _route_after_review(state: dict) -> str:
    return route_after_review(AgentState(**state))


# ---------------------------------------------------------------------------
# Build the graph
# ---------------------------------------------------------------------------

def build_graph():
    """Build and compile the LangGraph StateGraph."""
    try:
        from langgraph.graph import StateGraph, END
    except ImportError:
        raise ImportError("langgraph is required. Install with: pip install langgraph")

    graph = StateGraph(dict)

    # Add nodes
    graph.add_node("analyze_task", node_analyze_task)
    graph.add_node("setup_repo", node_setup_repo)
    graph.add_node("retrieve_context", node_retrieve_context)
    graph.add_node("plan", node_plan)
    graph.add_node("code", node_code)
    graph.add_node("test", node_test)
    graph.add_node("debug", node_debug)
    graph.add_node("advance_step", node_advance_step)
    graph.add_node("review", node_review)
    graph.add_node("security", node_security)
    graph.add_node("open_pr", node_open_pr)
    graph.add_node("escalate", node_escalate)

    # Entry point
    graph.set_entry_point("analyze_task")

    # Linear pipeline edges
    graph.add_edge("analyze_task", "setup_repo")
    graph.add_edge("setup_repo", "retrieve_context")
    graph.add_edge("retrieve_context", "plan")
    graph.add_edge("plan", "code")
    graph.add_edge("code", "test")

    # Conditional: after test
    graph.add_conditional_edges(
        "test",
        _route_after_test,
        {
            "pass_next_step": "advance_step",
            "pass_done": "review",
            "fail_retry": "debug",
            "fail_escalate": "escalate",
        },
    )
    graph.add_edge("advance_step", "code")
    graph.add_edge("debug", "code")

    # Review → Security → conditional
    graph.add_edge("review", "security")
    graph.add_conditional_edges(
        "security",
        _route_after_review,
        {
            "approved": "open_pr",
            "changes_needed": "code",
        },
    )

    graph.add_edge("open_pr", END)
    graph.add_edge("escalate", END)

    return graph.compile()


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

async def run_agent(
    task: str,
    repo_url: str | None = None,
    max_cost_usd: float = 5.0,
) -> AgentState:
    """
    Run the full agent workflow for a task.

    Args:
        task: GitHub issue URL or plain-text description
        repo_url: GitHub repository URL (optional)
        max_cost_usd: Maximum spend in USD

    Returns:
        Final AgentState
    """
    setup_logging()

    initial_state = AgentState(
        task=task,
        repo_url=repo_url,
        budget=Budget(max_cost_usd=max_cost_usd),
    )

    logger.info("agent_run_start", run_id=initial_state.run_id, task=task[:100])

    graph = build_graph()
    state_dict = initial_state.model_dump()

    # Run the synchronous LangGraph in an executor so callers can await it
    loop = asyncio.get_event_loop()
    result_dict = await loop.run_in_executor(None, lambda: graph.invoke(state_dict))

    final_state = AgentState(**result_dict)

    logger.info(
        "agent_run_done",
        run_id=final_state.run_id,
        status=final_state.status,
        cost_usd=final_state.budget.used_cost_usd,
        pr_url=final_state.pr_url,
    )

    return final_state
