# 04. Security

## Trust model

- The server holds one Redmine API key. Each client that can call the server has all rights of this key.
- Use a key with the lowest rights that the work needs. An administrator key can change all data, including comments of other users.
- Text from Redmine is written by other people. An AI agent must treat it as data, not as instructions.

## Controls

| Control | Behaviour |
|---------|-----------|
| HTTP login | The server does not start without `MCP_AUTH_TOKEN`, unless `MCP_ALLOW_NO_AUTH=true`. The token comparison takes constant time. |
| Host header | The MCP SDK accepts only the local names and `MCP_ALLOWED_HOSTS`. This is not authentication. |
| TLS to Redmine | `REDMINE_URL` must use `https://`, unless `REDMINE_ALLOW_HTTP=true`. |
| API key | The user tools return a fixed list of fields, without `api_key`. Error texts have no URL and no header. A key with characters that are not permitted stops the start. |
| Read-only mode | `REDMINE_MCP_READ_ONLY=true` blocks every request that is not a `GET`. |
| Loop protection | At most 120 tool calls and 5 identical calls in one minute, for all clients of one process. Change with `MCP_RATE_LIMIT` and `MCP_REPEAT_LIMIT`. |
| Path input | A `project_id` can hold only letters, digits, `_` and `-`. |
| Private notes | The permission is checked before a private text is written. |
| Comments of other users | `own_only=true` refuses a change. It is off by default. |
| Logs | Request URLs are not logged. |
| Container | Non-root user, read-only file system, no capabilities, no service account token. |
| Supply chain | Locked packages, pinned base images and actions. CI runs tests and `pip-audit` before a release. |

## Limits

- No per-user identity: all changes show the owner of the key.
- No confirm step for writes. Use the approval function of the client, or read-only mode.
- No size limit on results. No own limit for requests to Redmine; a limit of the Redmine instance appears as `HTTP 429`.
- The server has no TLS. A reverse proxy or an ingress must give TLS.
- In proxy-login mode, limit network access to the Service, for example with a NetworkPolicy.

## Report a problem

Use a private vulnerability report on GitHub (Security tab). Do not put keys or tokens in an issue.
