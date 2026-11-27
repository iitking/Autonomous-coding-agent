"""MCP (Model Context Protocol) server.

Exposes the agent's tools as an MCP server so any MCP-compatible client
(Claude Desktop, Continue.dev, Zed, etc.) can call them directly.

Start with:
    python -m src.mcp.server          # stdio transport (default)
    python -m src.mcp.server --http   # HTTP/SSE transport on port 8001

Reference: https://modelcontextprotocol.io/docs/concepts/servers
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from typing import Any

from src.utils.logging import get_logger

log = get_logger(__name__)

# ---------------------------------------------------------------------------
# MCP message types (minimal subset — no external dep required for stubs)
# ---------------------------------------------------------------------------

class MCPRequest:
    def __init__(self, data: dict[str, Any]) -> None:
        self.id = data.get("id", "")
        self.method = data.get("method", "")
        self.params = data.get("params", {})


class MCPResponse:
    def __init__(self, id: str, result: Any = None, error: str | None = None) -> None:
        self.id = id
        self.result = result
        self.error = error

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"jsonrpc": "2.0", "id": self.id}
        if self.error:
            d["error"] = {"code": -32000, "message": self.error}
        else:
            d["result"] = self.result
        return d


# ---------------------------------------------------------------------------
# Tool registry
# ---------------------------------------------------------------------------

from src.mcp.tools import TOOL_REGISTRY, dispatch_tool


# ---------------------------------------------------------------------------
# Server handlers
# ---------------------------------------------------------------------------

async def handle_request(req: MCPRequest) -> MCPResponse:
    """Route an incoming MCP request to the correct handler."""

    if req.method == "initialize":
        return MCPResponse(
            id=req.id,
            result={
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {
                    "name": "autonomous-coding-agent",
                    "version": "1.0.0",
                },
            },
        )

    if req.method == "tools/list":
        return MCPResponse(
            id=req.id,
            result={"tools": [t.to_mcp_schema() for t in TOOL_REGISTRY.values()]},
        )

    if req.method == "tools/call":
        tool_name: str = req.params.get("name", "")
        arguments: dict[str, Any] = req.params.get("arguments", {})
        try:
            result = await dispatch_tool(tool_name, arguments)
            return MCPResponse(
                id=req.id,
                result={"content": [{"type": "text", "text": str(result)}]},
            )
        except KeyError:
            return MCPResponse(id=req.id, error=f"Unknown tool: {tool_name}")
        except Exception as exc:
            log.error("mcp.tool_error", tool=tool_name, error=str(exc))
            return MCPResponse(id=req.id, error=str(exc))

    return MCPResponse(id=req.id, error=f"Unknown method: {req.method}")


# ---------------------------------------------------------------------------
# stdio transport
# ---------------------------------------------------------------------------

async def run_stdio() -> None:
    """Read JSON-RPC requests from stdin, write responses to stdout."""
    log.info("mcp.server.stdio.start")
    loop = asyncio.get_event_loop()
    reader = asyncio.StreamReader()
    protocol = asyncio.StreamReaderProtocol(reader)
    await loop.connect_read_pipe(lambda: protocol, sys.stdin)

    while True:
        try:
            line = await reader.readline()
            if not line:
                break
            data = json.loads(line.decode("utf-8").strip())
            req = MCPRequest(data)
            resp = await handle_request(req)
            sys.stdout.write(json.dumps(resp.to_dict()) + "\n")
            sys.stdout.flush()
        except json.JSONDecodeError as exc:
            log.warning("mcp.invalid_json", error=str(exc))
        except Exception as exc:
            log.error("mcp.unhandled", error=str(exc))


# ---------------------------------------------------------------------------
# HTTP/SSE transport (FastAPI)
# ---------------------------------------------------------------------------

def build_http_app():
    """Build a FastAPI app that serves MCP over HTTP + Server-Sent Events."""
    try:
        from fastapi import FastAPI, Request
        from fastapi.responses import JSONResponse, StreamingResponse
    except ImportError:
        raise RuntimeError("FastAPI required for HTTP transport: pip install fastapi")

    app = FastAPI(title="Autonomous Agent MCP Server", version="1.0.0")

    @app.post("/mcp")
    async def mcp_endpoint(request: Request):
        body = await request.json()
        req = MCPRequest(body)
        resp = await handle_request(req)
        return JSONResponse(resp.to_dict())

    @app.get("/mcp/sse")
    async def sse_endpoint():
        async def event_generator():
            yield "data: {\"type\": \"connected\"}\n\n"
        return StreamingResponse(event_generator(), media_type="text/event-stream")

    return app


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="Autonomous Agent MCP Server")
    parser.add_argument("--http", action="store_true", help="Use HTTP transport")
    parser.add_argument("--port", type=int, default=8001, help="HTTP port")
    args = parser.parse_args()

    if args.http:
        try:
            import uvicorn
        except ImportError:
            print("Install uvicorn: pip install uvicorn", file=sys.stderr)
            sys.exit(1)
        app = build_http_app()
        uvicorn.run(app, host="0.0.0.0", port=args.port)
    else:
        asyncio.run(run_stdio())


if __name__ == "__main__":
    main()
