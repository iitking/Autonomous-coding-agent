"""GitHub App webhook handler.

Receives GitHub webhook events and triggers agent runs when it detects
the magic comment ``@agent fix this`` (or any variant) on an Issue or PR.

Deploy as a FastAPI sub-application mounted at ``/github`` inside the main
API server, or run standalone:

    uvicorn src.github_app.webhook:app --port 8002

Environment variables required:
    GITHUB_WEBHOOK_SECRET   — HMAC secret set in the GitHub App settings
    GITHUB_TOKEN            — PAT / App installation token for API calls
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
from typing import Any

from src.utils.logging import get_logger

log = get_logger(__name__)

app = FastAPI(title="Autonomous Agent — GitHub App Webhook", version="1.0.0")

_WEBHOOK_SECRET = os.getenv("GITHUB_WEBHOOK_SECRET", "")


# ---------------------------------------------------------------------------
# Signature verification
# ---------------------------------------------------------------------------

def _verify_signature(body: bytes, signature_header: str) -> bool:
    """Verify the ``X-Hub-Signature-256`` header from GitHub."""
    if not _WEBHOOK_SECRET:
        log.warning("github_app.no_webhook_secret")
        return True  # dev mode — skip verification
    if not signature_header.startswith("sha256="):
        return False
    expected = hmac.new(
        _WEBHOOK_SECRET.encode(), body, hashlib.sha256
    ).hexdigest()
    received = signature_header[len("sha256="):]
    return hmac.compare_digest(expected, received)


# ---------------------------------------------------------------------------
# Webhook endpoint
# ---------------------------------------------------------------------------

@app.post("/webhook")
async def github_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_github_event: str = Header(default=""),
    x_hub_signature_256: str = Header(default=""),
) -> JSONResponse:
    body = await request.body()

    if not _verify_signature(body, x_hub_signature_256):
        log.warning("github_app.invalid_signature")
        raise HTTPException(status_code=401, detail="Invalid webhook signature")

    try:
        payload: dict[str, Any] = json.loads(body)
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Invalid JSON payload")

    log.info("github_app.event", event=x_github_event)

    # We only act on issue_comment and pr_review_comment events
    if x_github_event in {"issue_comment", "pull_request_review_comment"}:
        trigger = parse_trigger(payload, event_type=x_github_event)
        if trigger is not None:
            log.info(
                "github_app.trigger_found",
                issue_url=trigger.get("issue_url"),
                command=trigger.get("command"),
            )
            # Kick off agent run in background so we can return 200 quickly
            background_tasks.add_task(run_agent_for_issue, trigger)
            return JSONResponse({"status": "triggered", "trigger": trigger})

    return JSONResponse({"status": "ignored", "event": x_github_event})


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------

@app.get("/health")
async def health() -> JSONResponse:
    return JSONResponse({"status": "ok", "service": "github-app-webhook"})
