# 07. Build and run

## Requirements

- Python `>=3.14` (`pyproject.toml`, `.python-version:1`).
- `uv` for local work (`uv.lock` exists).
- A Redmine instance with the REST API enabled, and an API key.

## Local run with uv (stdio)

1. Run `uv sync`.
2. Set `REDMINE_URL` and `REDMINE_API_KEY` in the environment or in `.env`. Copy `.env.example` to `.env` first.
3. Run `uv run python server.py`. The default transport is stdio (`server.py`).
4. Register the command in the MCP client as a stdio server.

Note: `server.py` does not load `.env` itself. The variables must be in the process environment (for example through the client configuration, `docker compose`, or `uv run --env-file .env`). No `python-dotenv` call exists in the code.

`main.py` runs `server.py` with `runpy` (`main.py`). It gives the same result.

## Local run with HTTP

1. Set `MCP_TRANSPORT=http` and `MCP_HOST=127.0.0.1`.
2. Set `MCP_AUTH_TOKEN`. The server does not start without it.
3. Run `uv run python server.py`.
4. Connect the client to `http://127.0.0.1:8000/mcp` with the header `Authorization: Bearer <token>`.

## Container

- File: `container/Containerfile`. Base: `python:3.14-slim`, pinned by digest.
- Dependencies: `uv sync --frozen` from `uv.lock`.
- Runs as the user `10001`. Works with a read-only file system.
- Build: `docker build -f container/Containerfile -t redmine-mcp .` (or `podman build`).

## Compose

- Set `REDMINE_URL`, `REDMINE_API_KEY` and `MCP_AUTH_TOKEN` in the shell or in `.env`.
- Run `docker compose up -d`. Endpoint: `http://localhost:8765/mcp`, on the local interface only.

## Helm

- Chart: `helm/`. CI sets `version` and `appVersion`.
- Secret: made from the values, or give `redmine.existingSecret` with `REDMINE_URL`, `REDMINE_API_KEY` and, if used, `MCP_AUTH_TOKEN` and `MCP_ALLOWED_HOSTS`.
- `auth.requireToken=false` (default) permits HTTP without a token, for a login proxy. `true` makes the token mandatory.
- Service: `ClusterIP` on port `8000`. No Ingress template: add TLS and login with your ingress.

## CI and release flow

File: `.github/workflows/build.yml`. Trigger: each push to `main`.

1. `check`: refuses `.env` files in the history, builds the image, runs the unit tests and `pip-audit`.
2. `build`: pushes `ghcr.io/<owner>/<repo>` with the tags `sha-<commit>` and `latest`.
3. `update-chart`: increments the chart version, sets `appVersion`, commits with `[skip ci]`.

## Deployment with Flux

A `GitRepository` on `main` and a `HelmRelease` of `./helm` install each new chart version without a manual step.

After a release, make sure that the image of the deployment has the tag from `appVersion`, that the pod is ready and that the tool list is complete.
