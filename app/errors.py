import httpx
from mcp.server.fastmcp.exceptions import ToolError


def redmine_error(exc: httpx.HTTPError, action: str, hints: dict[int, str] | None = None) -> ToolError:
    """
    Make a clear tool error from a failed Redmine write.

    Only the status code, the hint and the Redmine `errors` list go into the text.
    Request headers (API key) do not.
    """
    if not isinstance(exc, httpx.HTTPStatusError):
        return ToolError(
            f"Cannot {action}: no valid answer from Redmine ({type(exc).__name__}). "
            "The change is possibly applied. Read the issue before you try again."
        )

    status = exc.response.status_code
    text = f"Cannot {action}: Redmine answered HTTP {status}."
    hint = {401: "The API key is not valid, or the REST API is disabled.", **(hints or {})}.get(status)
    if hint:
        text += f" {hint}"

    try:
        errors = exc.response.json().get("errors")
    except (ValueError, AttributeError):
        errors = None
    if errors:
        text += " Redmine errors: " + "; ".join(str(e) for e in errors)

    return ToolError(text)
