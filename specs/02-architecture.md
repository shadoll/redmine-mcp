# 02. Architecture

## Parts

| Part | File | Function |
|------|------|----------|
| Entry point | `server.py` | Validates the configuration. Starts stdio or HTTP transport. |
| Alias entry point | `main.py` | Runs `server.py` with `runpy`. The container does not use it (`container/Containerfile`). |
| MCP instance | `app/mcp.py` | Creates `FastMCP("redmine")` with the Markdown instruction. |
| Tool registration | `app/__init__.py`, `app/entities/__init__.py` | Imports all entity modules. Each `@mcp.tool()` decorator registers a tool at import time. |
| Configuration | `app/config.py` | Reads the Redmine variables and the switches. `validate()` stops the process if a value is missing or not safe. |
| HTTP client | `app/client.py` | `_get`, `_put`, `_post`, `_delete`. One `httpx.Client` per call, 15 s timeout. Read-only mode and safe error texts. |
| Authentication | `app/auth.py` | ASGI middleware that compares the `Authorization: Bearer` header with a static token. |
| Loop protection | `app/limit.py` | Limits the tool calls per minute (`app/mcp.py`). |
| Shared logic | `app/redmine.py`, `app/errors.py` | Checked writes, permission check, clear errors. |
| Tools | `app/entities/*.py` | 26 tools in 7 modules. See [03-tools.md](03-tools.md). |
| Container | `container/Containerfile` | Image based on `python:3.14-slim`, HTTP transport on port 8000. |
| Compose | `compose.yml` | Runs the image `ghcr.io/shadoll/redmine-mcp:latest`, publishes port 8765 on the local interface. |
| Helm chart | `helm/` | Deployment, Service, Secret. |
| CI | `.github/workflows/build.yml` | Tests, then builds and pushes the image, then increments the chart version. |

## Transport

| Transport | Selection | Bind | Authentication |
|-----------|-----------|------|----------------|
| stdio | `MCP_TRANSPORT` empty or not `http` | none | none (the parent process owns the pipe) |
| Streamable HTTP | `MCP_TRANSPORT=http` | `MCP_HOST`, default `0.0.0.0`; `MCP_PORT`, default `8000` | Bearer token (`MCP_AUTH_TOKEN`), or none with `MCP_ALLOW_NO_AUTH=true` |

- HTTP mode runs `uvicorn`.
- HTTP mode adds the values of `MCP_ALLOWED_HOSTS` to the Host header allow list of the SDK. The default allow list of the SDK holds localhost names only (comment at `server.py`; not verified in the SDK source).
- The server has no TLS. TLS must come from a reverse proxy or an ingress.

## Configuration (environment variable names only)

| Name | Required | Default | Read at |
|------|----------|---------|---------|
| `REDMINE_URL` | yes | none | `app/config.py` (a trailing `/` is removed) |
| `REDMINE_API_KEY` | yes | none | `app/config.py` |
| `MCP_TRANSPORT` | no | `stdio` | `server.py` (the container sets `http`, `container/Containerfile`) |
| `MCP_HOST` | no | `0.0.0.0` | `server.py` |
| `MCP_PORT` | no | `8000` | `server.py` |
| `MCP_AUTH_TOKEN` | yes for HTTP, unless `MCP_ALLOW_NO_AUTH` | empty | `server.py` |
| `MCP_ALLOWED_HOSTS` | no | empty | `server.py` |
| `MCP_ALLOW_NO_AUTH` | no | `false` | `app/config.py` |
| `REDMINE_ALLOW_HTTP` | no | `false` | `app/config.py` |
| `REDMINE_MCP_READ_ONLY` | no | `false` | `app/config.py` |
| `MCP_RATE_LIMIT` | no | `120` | `app/config.py` |
| `MCP_REPEAT_LIMIT` | no | `5` | `app/config.py` |

`.env.example` holds two names only: `REDMINE_URL` and `REDMINE_API_KEY`.

## Request flow

1. The client sends a `tools/call` request (stdio, or HTTP `POST /mcp`).
2. HTTP only: `BearerAuthMiddleware` checks the header if a token is set. A wrong header gives `401 Unauthorized`.
3. HTTP only: the SDK checks the Host header against the allow list (SDK behaviour, not verified).
4. The SDK validates the arguments against the function signature and calls the tool function.
5. The tool builds a path and a body, then calls `_get`, `_put`, `_post` or `_delete`.
6. The client function adds the header `X-Redmine-API-Key` and sends the request to `REDMINE_URL + path`.
7. The tool converts the JSON response to text with `json.dumps(..., ensure_ascii=False, indent=2)` or returns a short sentence.

All tool functions are synchronous and use a synchronous `httpx.Client`. In HTTP mode, a slow Redmine call can block other requests (SDK behaviour for synchronous tools, not verified).

## Error flow

| Case | Behaviour | Evidence |
|------|-----------|----------|
| Value missing or not safe at start | Prints an error to stderr and exits with code 1. | `app/config.py` |
| Redmine returns 4xx or 5xx | Tool error with the status and the Redmine `errors` list, without the URL. | `app/client.py`, `app/errors.py` |
| Network error or timeout | `httpx` raises an exception after 15 s. No retry. | `app/client.py` |
| Missing key in the Redmine JSON | `KeyError`, returned as a tool error. | `app/entities/` |
| Invalid argument in the tool | A tool error, or an error text for `done_ratio`. | `app/entities/` |
| Multi-step write fails in the middle | The steps before the failure stay in Redmine. No rollback. | `app/entities/issues.py` |
