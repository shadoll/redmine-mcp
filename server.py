#!/usr/bin/env python3
"""
Redmine MCP Server — entry point.

Environment variables:
  REDMINE_URL     — base URL, e.g. https://redmine.example.com
  REDMINE_API_KEY — your personal API key (My account → API access key)
  MCP_TRANSPORT   — "stdio" (default) or "http"
  MCP_HOST        — bind host for HTTP transport (default: 0.0.0.0)
  MCP_PORT        — bind port for HTTP transport (default: 8000)
  MCP_AUTH_TOKEN  — Bearer token for HTTP transport auth
  MCP_ALLOW_NO_AUTH — "true" permits HTTP without a token (a proxy does the login)
  REDMINE_ALLOW_HTTP — "true" permits a REDMINE_URL without TLS
  REDMINE_MCP_READ_ONLY — "true" blocks all writes
  MCP_ALLOWED_HOSTS — Comma-separated extra allowed Host headers, e.g. redmine.mcp.example.com
                      (FastMCP only allows localhost by default — required when behind a reverse proxy)
"""

import os
import sys
import uvicorn
from app import config
from app.config import validate
from app import mcp  # imports entities as a side effect via __init__

if __name__ == "__main__":
    validate()
    transport = os.environ.get("MCP_TRANSPORT", "stdio")
    if transport == "http":
        host = os.environ.get("MCP_HOST", "0.0.0.0")
        port = int(os.environ.get("MCP_PORT", "8000"))
        token = os.environ.get("MCP_AUTH_TOKEN", "").strip()
        if not token and not config.ALLOW_NO_AUTH:
            print(
                "ERROR: MCP_AUTH_TOKEN is not set. Set it, or set MCP_ALLOW_NO_AUTH=true "
                "when a proxy does the login.",
                file=sys.stderr,
            )
            raise SystemExit(1)

        allowed_hosts = os.environ.get("MCP_ALLOWED_HOSTS", "")
        if allowed_hosts:
            for h in (h.strip() for h in allowed_hosts.split(",")):
                mcp.settings.transport_security.allowed_hosts.append(h)

        app = mcp.streamable_http_app()

        if token:
            from app.auth import BearerAuthMiddleware
            app = BearerAuthMiddleware(app, token)
            print("Auth: Bearer token enabled.", flush=True)
        else:
            print("Auth: disabled (MCP_AUTH_TOKEN not set).", flush=True)

        uvicorn.run(app, host=host, port=port)
    else:
        mcp.run(transport="stdio")
