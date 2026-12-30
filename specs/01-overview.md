# 01. Overview

## Purpose

The Redmine MCP server makes a part of the Redmine REST API available as MCP tools.
An MCP client (an AI agent or an IDE) calls these tools to read and change Redmine issues.

- The server is written in Python and uses the `FastMCP` class of the `mcp` SDK.
- The server sends HTTP requests to one Redmine instance with one API key.
- All tool calls act as the owner of that API key. The server has no per-user identity.

## Users

| User | Use |
|------|-----|
| A developer on a workstation | Runs the server in a container or with stdio, and connects a local MCP client. |
| A team on Kubernetes | Installs the Helm chart and connects MCP clients over HTTP with a Bearer token. |
| The holder of the API key | Every change in Redmine shows this user as the author. |

## How a client uses the server

1. The operator sets `REDMINE_URL` and `REDMINE_API_KEY`.
2. The operator starts the server with stdio or with HTTP transport.
3. The client connects. For HTTP, the endpoint is `http://<host>:<port>/mcp` (`README.md:84`; the path is the SDK default, not verified in the SDK source).
4. The client reads the server instructions and the tool list.
5. The client calls a tool. The tool sends one or more requests to Redmine and returns a text result (JSON text or a short sentence).

## Supported Redmine features

| Area | Read | Write | Tools |
|------|------|-------|-------|
| Issues | yes | create, update, status, progress, assignee | `get_issue`, `list_issues`, `create_issue`, `update_issue`, `update_issue_status`, `update_issue_progress`, `assign_issue`, `unassign_issue` |
| Journals (comments) | yes | add, change, delete text | `get_issue_comments`, `get_issue_history`, `add_issue_comment`, `update_issue_comment`, `delete_issue_comment` |
| Issue relations | yes | add, remove | `get_issue_relations`, `add_issue_relation`, `remove_issue_relation` |
| Watchers | through `get_issue` | add, remove | `add_watcher`, `remove_watcher` |
| Project memberships | yes | no | `get_project_members`, `get_issue_participants` |
| Issue statuses | yes | no | `get_issue_statuses` |
| Users | yes | no | `get_current_user`, `get_user`, `list_users`, `search_users` |
| Search | yes | no | `search` |

These Redmine areas have no tool: projects (list, show), trackers, priorities, categories, versions, time entries, attachments, wiki, news, files, saved queries, custom fields, groups, roles.

## The Markdown rule

The server sends one instruction to every client:

- Redmine shows text fields (descriptions, comments, wiki pages) as Markdown.
- The client must use Markdown syntax and must not use HTML tags.

Limits of this rule:

- The rule is correct only if the Redmine instance uses the Markdown or CommonMark text format. A Redmine instance can use Textile. The server does not read the text format setting (not verified for the target instance).
- The server does not convert or check the text. The rule is advice to the client only.
