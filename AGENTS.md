# AGENTS.md

Guide for AI agents that work in this repository. Write all text in ASD-STE100 Simplified Technical English.

## What the project is

A Python MCP server that makes a part of the Redmine REST API available as 26 MCP tools (issues, journals, relations, watchers, members, statuses, users, search).
It uses `FastMCP` from the `mcp` SDK and `httpx`. One Redmine API key is used for all calls.
Full description: [specs/README.md](specs/README.md).

## Layout

| Path | Content |
|------|---------|
| `server.py` | Entry point. Selects stdio or HTTP transport. |
| `main.py` | Runs `server.py`. |
| `app/mcp.py` | The `FastMCP` instance and the client instructions (Markdown rule). |
| `app/config.py` | Reads `REDMINE_URL`, `REDMINE_API_KEY`. |
| `app/client.py` | `_get`, `_put`, `_post`, `_delete` for Redmine. |
| `app/validate.py` | Checks of string arguments that go into a URL. |
| `app/errors.py` | Clear tool errors from failed Redmine requests. |
| `app/redmine.py` | Checked issue writes (`write_issue`) and facts about the key owner. |
| `app/auth.py` | Bearer token middleware for HTTP. |
| `app/entities/*.py` | The tools, one module per Redmine area. |
| `container/Containerfile` | Image build. |
| `compose.yml` | Local container run. |
| `helm/` | Kubernetes chart. |
| `.github/workflows/build.yml` | Image build and chart version update on push to `main`. |
| `tests/` | Unit tests with a mocked HTTP layer. |
| `specs/` | Specs, audit, security report, plans. |

## Commands

- Install: `uv sync`
- Run (stdio): `uv run python server.py`
- Run (HTTP): `MCP_TRANSPORT=http MCP_HOST=127.0.0.1 MCP_AUTH_TOKEN=<token> uv run python server.py`
- Build the image: `docker build -f container/Containerfile -t redmine-mcp .`
- Tests (in a container): build the image, then run `docker run --rm -v "$PWD/tests:/app/tests:ro" redmine-mcp python -B -m unittest tests.test_tools`.

## Rules for changes

1. Read [specs/03-tools.md](specs/03-tools.md) before you change a tool.
2. Add a new tool in the module of its Redmine area. Add a new module to `app/entities/__init__.py`.
3. Use the helpers in `app/client.py` for all Redmine calls. Do not add a second HTTP client.
4. Write an issue with `write_issue` (`app/redmine.py`). Redmine can drop a value and still answer `204`.
4a. Give each tool a docstring with all arguments. The client sees the docstring.
5. Return JSON text with `ensure_ascii=False` for data, as the other tools do.
6. Mark each new tool as read or write in [specs/03-tools.md](specs/03-tools.md).
7. Update `specs/` and the tool list in `README.md` in the same change.
8. Add a unit test with a mocked HTTP layer for each new or changed tool (`tests/`).
9. Use Markdown, not Textile and not HTML, in text that a tool writes to Redmine.
10. Do not commit, push or change the branch without an explicit approval of the owner.

## Do-not list

- Never read, print or copy `.env`. Read `.env.example` for the variable names.
- Never print, log or return a Redmine API key or the MCP token. A user object from Redmine holds `api_key`: return only the fields in `_USER_FIELDS`.
- Do not call a live Redmine server for tests. Use mocks or a throwaway test instance.
- Do not call a write tool against a production Redmine to "check" a change.
- Do not add `verify=False` or other TLS bypasses to `httpx`.
- Do not put a string argument into a URL path without a check (`app/validate.py`).
- Do not add names, addresses, host names or data of a real Redmine instance to the repository. Use `example.com` and test data.
- Do not make the HTTP endpoint less protected (no default bind change to public, no auth bypass).
- Do not change `helm/Chart.yaml` `version` or `appVersion` by hand. CI changes them.
- Do not add generated files (`__pycache__`, `.venv`) to git.
