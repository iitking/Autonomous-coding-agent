"""Monte-Carlo Tree Search (MCTS) for autonomous code repair.

Each *node* in the tree represents a (state, patches-applied-so-far) pair.
Children are alternative code edits branching from that state.

Algorithm
---------
1. **Selection** – Walk the tree via UCB1 to pick a promising leaf.
2. **Expansion** – Call the Coder agent to generate one new patch set.
3. **Simulation** – Run tests; score = pass-rate × coverage.
4. **Backpropagation** – Propagate the score up to the root.

The search runs for at most ``max_iterations`` steps or until a node with
``score >= winning_threshold`` is found.
"""
from __future__ import annotations

import copy
import math
import random
from dataclasses import dataclass, field
from typing import Any

from src.utils.logging import get_logger

log = get_logger(__name__)

# ---------------------------------------------------------------------------
# Tree node
# ---------------------------------------------------------------------------

@dataclass
class SearchNode:
    """One node in the MCTS search tree."""

    state: dict[str, Any]
    parent: "SearchNode | None" = field(default=None, repr=False)
    children: list["SearchNode"] = field(default_factory=list, repr=False)
    visits: int = 0
    total_score: float = 0.0
    patches_applied: list = field(default_factory=list)
    is_terminal: bool = False

    # ── UCB1 ──────────────────────────────────────────────────────────────────

    @property
    def average_score(self) -> float:
        return self.total_score / self.visits if self.visits > 0 else 0.0

    def ucb1(self, exploration_constant: float = 1.414) -> float:
        if self.visits == 0:
            return float("inf")
        parent_visits = self.parent.visits if self.parent else self.visits
        return self.average_score + exploration_constant * math.sqrt(
            math.log(parent_visits) / self.visits
        )

    # ── tree helpers ──────────────────────────────────────────────────────────

    def is_leaf(self) -> bool:
        return len(self.children) == 0

    def best_child(self, exploration_constant: float = 1.414) -> "SearchNode":
        return max(self.children, key=lambda c: c.ucb1(exploration_constant))


# ---------------------------------------------------------------------------
# Score helpers
# ---------------------------------------------------------------------------

def _score_state(state: dict[str, Any]) -> float:
    """Return a [0, 1] score for a terminal state."""
    result = state.get("test_result")
    if result is None:
        return 0.0
    base = 1.0 if result.passed else 0.0
    coverage = (result.coverage or 0.0) / 100.0
    return base * 0.7 + coverage * 0.3


# ---------------------------------------------------------------------------
# MCTS core
# ---------------------------------------------------------------------------

class MCTSSearch:
    """MCTS-based search over code repair trajectories."""

    def __init__(
        self,
        max_iterations: int = 20,
        max_depth: int = 5,
        winning_threshold: float = 0.85,
        exploration_constant: float = 1.414,
    ) -> None:
        self.max_iterations = max_iterations
        self.max_depth = max_depth
        self.winning_threshold = winning_threshold
        self.c = exploration_constant

    # ── selection ─────────────────────────────────────────────────────────────

    def _select(self, node: SearchNode) -> SearchNode:
        """Walk the tree using UCB1 until we reach a leaf."""
        depth = 0
        while not node.is_leaf() and not node.is_terminal and depth < self.max_depth:
            node = node.best_child(self.c)
            depth += 1
        return node

    # ── expansion ─────────────────────────────────────────────────────────────

    def _expand(self, node: SearchNode) -> SearchNode:
        """Generate one new child by calling the Coder agent."""
        from src.agents.coder import code_step

        child_state = copy.deepcopy(node.state)
        # Vary temperature slightly for diversity
        child_state["_llm_temperature"] = round(random.uniform(0.1, 0.9), 2)
        try:
            child_state = code_step(child_state)
        except Exception as exc:
            log.warning("mcts.expand_failed", error=str(exc))

        child = SearchNode(
            state=child_state,
            parent=node,
            patches_applied=child_state.get("patches", []),
        )
        node.children.append(child)
        return child

    # ── simulation ────────────────────────────────────────────────────────────

    def _simulate(self, node: SearchNode) -> float:
        """Run tests on the node's state; return a [0, 1] score."""
        from src.agents.tester import run_tests

        sim_state = copy.deepcopy(node.state)
        try:
            sim_state = run_tests(sim_state)
        except Exception as exc:
            log.warning("mcts.simulate_failed", error=str(exc))
            return 0.0

        node.state = sim_state  # keep test result
        score = _score_state(sim_state)

        if score >= self.winning_threshold:
            node.is_terminal = True

        return score

    # ── backpropagation ───────────────────────────────────────────────────────

    def _backpropagate(self, node: SearchNode, score: float) -> None:
        current: SearchNode | None = node
        while current is not None:
            current.visits += 1
            current.total_score += score
            current = current.parent

    # ── main search ───────────────────────────────────────────────────────────

    def search(self, root_state: dict[str, Any]) -> dict[str, Any]:
        """Run the MCTS search and return the best state found."""
        root = SearchNode(state=copy.deepcopy(root_state))
        best_node = root
        best_score = 0.0

        for iteration in range(self.max_iterations):
            log.info("mcts.iteration", i=iteration, best_score=round(best_score, 3))

            # 1. Selection
            leaf = self._select(root)

            # 2. Expansion (if not terminal)
            if not leaf.is_terminal:
                leaf = self._expand(leaf)

            # 3. Simulation
            score = self._simulate(leaf)

            # 4. Backpropagation
            self._backpropagate(leaf, score)

            # Track best
            if score > best_score:
                best_score = score
                best_node = leaf

            # Early exit
            if best_score >= self.winning_threshold:
                log.info("mcts.winning_solution_found", score=round(best_score, 3))
                break

        log.info("mcts.done", iterations=iteration + 1, best_score=round(best_score, 3))
        return best_node.state


# ---------------------------------------------------------------------------
# LangGraph node
# ---------------------------------------------------------------------------

def tree_search_node(state: dict[str, Any]) -> dict[str, Any]:
    """LangGraph-compatible node that replaces the standard coder+tester loop."""
    searcher = MCTSSearch(
        max_iterations=state.get("_mcts_iterations", 20),
        max_depth=state.get("_mcts_max_depth", 5),
        winning_threshold=state.get("_mcts_win_threshold", 0.85),
    )
    return searcher.search(state)
