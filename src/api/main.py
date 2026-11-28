"""FastAPI application — REST + WebSocket interface for the agent."""
from __future__ import annotations

import asyncio
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from src.utils.logging import get_logger, setup_logging

logger = get_logger(__name__)

# In-memory run store (replace with Postgres in production)
_runs: dict[str, dict[str, Any]] = {}


@asynccontextmanager
async def lifespan(app: FastAPI):  # type: ignore[type-arg]
    setup_logging()
    logger.info("api_startup")
    yield
    logger.info("api_shutdown")


app = FastAPI(
    title="Autonomous Coding Agent API",
    description="Multi-agent autonomous coding system",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount GitHub App webhook sub-application
try:
    from src.github_app.webhook import app as github_webhook_app
    app.mount("/github", github_webhook_app)
except Exception as _e:
    logger.debug("github_webhook_mount_deferred", error=str(_e))


# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------


class RunRequest(BaseModel):
    task: str
    repo_url: str | None = None
    max_cost_usd: float = 5.0


class RunResponse(BaseModel):
    run_id: str
    status: str
    created_at: str


class RunStatus(BaseModel):
    run_id: str
    status: str
    task: str
    created_at: str
    pr_url: str | None = None
    cost_usd: float = 0.0
    steps_completed: int = 0
    error: str | None = None


# ---------------------------------------------------------------------------
# WebSocket connection manager
# ---------------------------------------------------------------------------


class ConnectionManager:
    def __init__(self) -> None:
        self._connections: dict[str, list[WebSocket]] = {}

    async def connect(self, run_id: str, ws: WebSocket) -> None:
        await ws.accept()
        self._connections.setdefault(run_id, []).append(ws)

    def disconnect(self, run_id: str, ws: WebSocket) -> None:
        if run_id in self._connections:
            try:
                self._connections[run_id].remove(ws)
            except ValueError:
                pass

    async def broadcast(self, run_id: str, message: dict[str, Any]) -> None:
        for ws in list(self._connections.get(run_id, [])):
            try:
                await ws.send_json(message)
            except Exception:
                pass


manager = ConnectionManager()


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "version": "0.1.0"}


@app.post("/runs", response_model=RunResponse, status_code=201)
async def create_run(request: RunRequest) -> RunResponse:
    """Start a new agent run."""
    run_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()
    _runs[run_id] = {
        "run_id": run_id,
        "task": request.task,
        "repo_url": request.repo_url,
        "status": "queued",
        "created_at": now,
        "pr_url": None,
        "cost_usd": 0.0,
        "steps_completed": 0,
        "error": None,
    }
    asyncio.create_task(_run_agent_task(run_id, request))
    logger.info("run_created", run_id=run_id, task=request.task[:80])
    return RunResponse(run_id=run_id, status="queued", created_at=now)


async def _run_agent_task(run_id: str, request: RunRequest) -> None:
    """Background task that runs the agent workflow."""
    _runs[run_id]["status"] = "running"
    await manager.broadcast(run_id, {"type": "status", "status": "running"})
    try:
        from src.orchestrator.graph import run_agent

        final_state = await run_agent(
            task=request.task,
            repo_url=request.repo_url,
            max_cost_usd=request.max_cost_usd,
        )
        _runs[run_id].update(
            {
                "status": final_state.status,
                "pr_url": final_state.pr_url,
                "cost_usd": final_state.budget.used_cost_usd,
                "steps_completed": final_state.current_step,
            }
        )
        await manager.broadcast(
            run_id,
            {"type": "done", "status": final_state.status, "pr_url": final_state.pr_url},
        )
    except Exception as e:
        logger.error("run_failed", run_id=run_id, error=str(e))
        _runs[run_id]["status"] = "failed"
        _runs[run_id]["error"] = str(e)
        await manager.broadcast(run_id, {"type": "error", "error": str(e)})


@app.get("/runs/{run_id}", response_model=RunStatus)
async def get_run(run_id: str) -> RunStatus:
    """Get the status of a run."""
    if run_id not in _runs:
        raise HTTPException(status_code=404, detail="Run not found")
    return RunStatus(**_runs[run_id])


@app.get("/runs")
async def list_runs() -> dict[str, Any]:
    """List all runs."""
    return {"runs": list(_runs.values()), "total": len(_runs)}


@app.websocket("/runs/{run_id}/ws")
async def run_websocket(websocket: WebSocket, run_id: str) -> None:
    """WebSocket for live run updates."""
    await manager.connect(run_id, websocket)
    try:
        if run_id in _runs:
            await websocket.send_json({"type": "state", "data": _runs[run_id]})
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(run_id, websocket)
