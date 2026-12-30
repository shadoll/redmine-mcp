# Redmine MCP Server

An MCP (Model Context Protocol) server that makes the Redmine REST API available as tools for AI clients.

- Use: personal. One Redmine API key, one user. All changes in Redmine show the owner of the key as the author.
- Transports: stdio (default) and streamable HTTP (`/mcp`).
- Documentation: [specs/](specs/).

## Tools

26 tools. Details, endpoints and limits: [specs/03-tools.md](specs/03-tools.md).

| Area | Read tools | Write tools |
|------|------------|-------------|
| Issues | `get_issue`, `list_issues` | `create_issue`, `update_issue`, `update_issue_status`, `update_issue_progress`, `assign_issue`, `unassign_issue` |
| Comments (journals) | `get_issue_comments`, `get_issue_history`, `get_issue_participants` | `add_issue_comment`, `update_issue_comment`, `delete_issue_comment` |
| Relations and watchers | `get_issue_relations` | `add_issue_relation`, `remove_issue_relation`, `add_watcher`, `remove_watcher` |
| Projects and statuses | `get_project_members`, `get_issue_statuses` | none |
| Users | `get_current_user`, `get_user`, `list_users`*, `search_users`* | none |
| Search | `search` | none |

\* Needs a Redmine administrator key. With another key, Redmine returns `403`.

Known limits:

- `create_issue` and `update_issue` cannot set the tracker, version, category, start date, estimated hours or custom fields.
- `list_issues` has no filters for tracker, subject or dates, and no sort.

### Comments

- `add_issue_comment` returns the ID of the new comment. It can write a private note.
- `update_issue_comment` replaces the text of a comment. `delete_issue_comment` removes the text. There is no undo tool.
- A field change of the same journal entry (for example a status change) stays.
- Redmine needs the permission "Edit own notes" for an own comment, and "Edit notes" for a comment of another user.
- With an administrator key, the tools can change all comments. Set `own_only` (with `issue_id`) to change only your own comments.

### Issues

- `get_issue` can also return relations, subtasks, attachments and the allowed statuses (`include`).
- `update_issue` can empty the description, the due date or the parent (`clear`).
- After a write, the tools read the issue again. They report an error if Redmine did not store a value.

## Requirements

- A Redmine instance with the REST API enabled (Administration, Settings, API).
- Your personal API key (Redmine: My account, API access key, Show).
- For a local run: [uv](https://docs.astral.sh/uv/). uv installs Python 3.14 (`.python-version`).
- For a container run: Docker or Podman.

## Configuration

| Variable | Required | Default | Purpose |
|----------|----------|---------|---------|
| `REDMINE_URL` | yes | none | Base URL of Redmine, for example `https://redmine.example.com`. Use `https://`. |
| `REDMINE_API_KEY` | yes | none | Your personal API key. |
| `MCP_TRANSPORT` | no | `stdio` (`http` in the image) | `stdio` or `http`. |
| `MCP_HOST` | no | `0.0.0.0` | Bind address for HTTP. Use `127.0.0.1` on a workstation. |
| `MCP_PORT` | no | `8000` | Bind port for HTTP. |
| `MCP_AUTH_TOKEN` | yes for HTTP | empty | Bearer token for HTTP. |
| `MCP_ALLOW_NO_AUTH` | no | `false` | `true` permits HTTP without a token. Use it only when a proxy does the login. |
| `REDMINE_ALLOW_HTTP` | no | `false` | `true` permits a `REDMINE_URL` without TLS. |
| `REDMINE_MCP_READ_ONLY` | no | `false` | `true` blocks all writes. |
| `MCP_RATE_LIMIT` | no | `120` | Maximum tool calls in one minute. `0` = no limit. |
| `MCP_REPEAT_LIMIT` | no | `5` | Maximum identical calls (same tool and arguments) in one minute. `0` = no limit. |
| `MCP_ALLOWED_HOSTS` | no | empty | Extra allowed `Host` header values, comma-separated. Needed behind a reverse proxy or an ingress. |

The server does not read `.env` itself. Give the variables through the client configuration, `uv run --env-file .env`, compose, or a Kubernetes Secret.

**WARNING: With `MCP_ALLOW_NO_AUTH=true`, any host that can reach the HTTP port gets your full Redmine access. Permit only the login proxy to reach the port. Use TLS for remote access.**

## Run the server

Choose one way. For personal use on one workstation, stdio is the simplest way: the AI client starts the server itself.

### A. stdio with uv (local clone)

```bash
git clone https://github.com/shadoll/redmine-mcp.git
cd redmine-mcp
uv sync
```

The client runs `uv --directory /path/to/redmine-mcp run python server.py`. See the client examples below.

### B. stdio with the container image (no Python needed)

The client runs:

```bash
docker run -i --rm -e REDMINE_URL -e REDMINE_API_KEY -e MCP_TRANSPORT=stdio \
  ghcr.io/shadoll/redmine-mcp:<appVersion>
```

Use the tag from `appVersion` in [helm/Chart.yaml](helm/Chart.yaml). CI publishes the tags `sha-<commit>` and `latest`.

### C. HTTP with compose

```bash
cp .env.example .env    # set REDMINE_URL, REDMINE_API_KEY, MCP_AUTH_TOKEN
docker compose up -d    # or: podman-compose up -d
```

Endpoint: `http://localhost:8765/mcp`.
Compose publishes the port on `127.0.0.1` only and needs `MCP_AUTH_TOKEN`.

### D. HTTP on Kubernetes (Helm)

```bash
kubectl create secret generic redmine-credentials \
  --from-literal=REDMINE_URL=https://redmine.example.com \
  --from-literal=REDMINE_API_KEY=<key> \
  --from-literal=MCP_AUTH_TOKEN=<token>

helm install redmine-mcp ./helm --set redmine.existingSecret=redmine-credentials
```

- With `existingSecret`, the chart ignores `auth.token` and `auth.allowedHosts`. Put `MCP_AUTH_TOKEN` and `MCP_ALLOWED_HOSTS` in the Secret.
- Set `auth.requireToken=true` so that the pod does not start without a token. The default `false` permits a login proxy without a token.
- The pod runs as a non-root user with a read-only file system.
- The chart has no Ingress. For a local test, run `kubectl port-forward svc/redmine-mcp 8000:8000` and use `http://localhost:8000/mcp`.

## Connect an AI client

In the examples:

- `/path/to/redmine-mcp` is the local clone (option A).
- `http://localhost:8765/mcp` is the HTTP endpoint (option C). Change it for your deployment.
- `REDMINE_MCP_TOKEN` is an environment variable in your shell that holds the value of `MCP_AUTH_TOKEN`.

**CAUTION: Do not commit a configuration file that holds the API key or the token. Use environment variables or the secret prompt of the client.**

### Claude Code

```bash
# stdio
claude mcp add --scope user --transport stdio \
  --env REDMINE_URL=https://redmine.example.com --env REDMINE_API_KEY=<key> \
  redmine -- uv --directory /path/to/redmine-mcp run python server.py

# HTTP
claude mcp add --scope user --transport http redmine http://localhost:8765/mcp \
  --header "Authorization: Bearer <token>"

claude mcp list
```

A project file `.mcp.json` can use `${VAR}` expansion:

```json
{
  "mcpServers": {
    "redmine": {
      "type": "http",
      "url": "http://localhost:8765/mcp",
      "headers": { "Authorization": "Bearer ${REDMINE_MCP_TOKEN}" }
    }
  }
}
```

### Claude Desktop

File: `claude_desktop_config.json` (Settings, Developer, Edit Config).

```json
{
  "mcpServers": {
    "redmine": {
      "command": "uv",
      "args": ["--directory", "/path/to/redmine-mcp", "run", "python", "server.py"],
      "env": {
        "REDMINE_URL": "https://redmine.example.com",
        "REDMINE_API_KEY": "<key>"
      }
    }
  }
}
```

For an HTTP endpoint with a Bearer token, use the `mcp-remote` bridge (needs Node.js):

```json
{
  "mcpServers": {
    "redmine": {
      "command": "npx",
      "args": ["-y", "mcp-remote", "http://localhost:8765/mcp", "--header", "Authorization:${AUTH_HEADER}"],
      "env": { "AUTH_HEADER": "Bearer <token>" }
    }
  }
}
```

Restart the application after a change.

### Codex CLI

File: `~/.codex/config.toml`.

```toml
# stdio
[mcp_servers.redmine]
command = "uv"
args = ["--directory", "/path/to/redmine-mcp", "run", "python", "server.py"]

[mcp_servers.redmine.env]
REDMINE_URL = "https://redmine.example.com"
REDMINE_API_KEY = "<key>"
```

```toml
# HTTP (the token is read from the variable REDMINE_MCP_TOKEN)
[mcp_servers.redmine]
url = "http://localhost:8765/mcp"
bearer_token_env_var = "REDMINE_MCP_TOKEN"
```

### Cursor

File: `~/.cursor/mcp.json` (all projects) or `.cursor/mcp.json` (one project).

```json
{
  "mcpServers": {
    "redmine": {
      "type": "stdio",
      "command": "uv",
      "args": ["--directory", "/path/to/redmine-mcp", "run", "python", "server.py"],
      "envFile": "/path/to/redmine-mcp/.env"
    }
  }
}
```

```json
{
  "mcpServers": {
    "redmine": {
      "url": "http://localhost:8765/mcp",
      "headers": { "Authorization": "Bearer ${env:REDMINE_MCP_TOKEN}" }
    }
  }
}
```

### VS Code (GitHub Copilot agent mode)

File: `.vscode/mcp.json`, or the user configuration (command "MCP: Open User Configuration"). VS Code asks for the secret once and stores it securely.

```json
{
  "inputs": [
    { "type": "promptString", "id": "redmine-token", "description": "Redmine MCP token", "password": true }
  ],
  "servers": {
    "redmine": {
      "type": "http",
      "url": "http://localhost:8765/mcp",
      "headers": { "Authorization": "Bearer ${input:redmine-token}" }
    }
  }
}
```

stdio variant:

```json
{
  "servers": {
    "redmine": {
      "type": "stdio",
      "command": "uv",
      "args": ["--directory", "/path/to/redmine-mcp", "run", "python", "server.py"],
      "envFile": "/path/to/redmine-mcp/.env"
    }
  }
}
```

### Gemini CLI

File: `~/.gemini/settings.json` or `.gemini/settings.json`. For streamable HTTP, use `httpUrl` (`url` is for SSE).

```json
{
  "mcpServers": {
    "redmine": {
      "httpUrl": "http://localhost:8765/mcp",
      "headers": { "Authorization": "Bearer <token>" }
    }
  }
}
```

stdio variant: `"command": "uv"`, `"args"` as above, and `"env": {"REDMINE_URL": "...", "REDMINE_API_KEY": "$REDMINE_API_KEY"}`.

### Zed

Settings key `context_servers` (or Settings, AI, MCP Servers, Add Server).

```json
{
  "context_servers": {
    "redmine": {
      "url": "http://localhost:8765/mcp",
      "headers": { "Authorization": "Bearer <token>" }
    }
  }
}
```

stdio variant: `"command": "uv"`, `"args"` and `"env"` as in the Claude Desktop example.

### Other clients

Most other clients (for example Windsurf, Cline, JetBrains AI Assistant) use the same `mcpServers` object as the Claude Desktop example. Check the client docs for the key of a remote URL (`url`, `serverUrl` or `httpUrl`) and for header support. If a client cannot send headers, use stdio or the `mcp-remote` bridge.

The formats for Claude Code, Codex CLI, Cursor, VS Code, Gemini CLI and Zed agree with the official client docs on 2026-11-06. The Claude Desktop and `mcp-remote` examples were not checked against current docs.

## Text format

The server tells clients to write Markdown in descriptions and comments, and no HTML. This is correct only if the Redmine text format is Markdown or CommonMark.

## Build and release

1. Push to `main`. CI builds the image, runs the tests and examines the locked packages for known vulnerabilities.
2. GitHub Actions builds the image for `linux/amd64` and `linux/arm64` and pushes `ghcr.io/shadoll/redmine-mcp:sha-<commit>`.
3. The same workflow increments `version` and sets `appVersion` in `helm/Chart.yaml`, then commits this change to `main` with `[skip ci]`.
4. Kubernetes gets the new version in one of two ways: a manual update of the cluster configuration, or the daily automatic update script that checks the repositories.

Details: [specs/07-build-and-run.md](specs/07-build-and-run.md).

## Documentation

- [specs/01-overview.md](specs/01-overview.md): purpose and supported Redmine features.
- [specs/02-architecture.md](specs/02-architecture.md): parts, transport, configuration.
- [specs/03-tools.md](specs/03-tools.md): all tools and the Redmine behaviour.
- [specs/04-security.md](specs/04-security.md): security model and limits.
- [specs/06-testing.md](specs/06-testing.md): tests.
- [specs/07-build-and-run.md](specs/07-build-and-run.md): build, run and release.
- [AGENTS.md](AGENTS.md): rules for AI agents in this repository.
