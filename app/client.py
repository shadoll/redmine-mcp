import json
import logging
import httpx
from mcp.server.fastmcp.exceptions import ToolError
from . import config

# httpx logs each full URL, which holds search text and names.
logging.getLogger("httpx").setLevel(logging.WARNING)


def _headers() -> dict:
    return {
        "X-Redmine-API-Key": config.REDMINE_API_KEY,
        "Content-Type": "application/json",
    }


def _errors(response: httpx.Response) -> str:
    try:
        errors = response.json().get("errors")
    except (ValueError, AttributeError):
        return ""
    return " Redmine errors: " + "; ".join(str(e) for e in errors) if errors else ""


def _request(method: str, path: str, **kwargs) -> httpx.Response:
    """
    Send one request. The text of a raised error has no URL, header or library detail,
    because the client sees it.
    """
    if config.READ_ONLY and method != "GET":
        raise ToolError("The server is in read-only mode (REDMINE_MCP_READ_ONLY). Nothing changed.")
    try:
        with httpx.Client(timeout=15) as client:
            response = client.request(method, f"{config.REDMINE_URL}{path}", headers=_headers(), **kwargs)
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        raise httpx.HTTPStatusError(
            f"Redmine answered HTTP {status}.{_errors(exc.response)}",
            request=exc.request, response=exc.response,
        ) from None
    except httpx.RequestError as exc:
        raise type(exc)(f"No valid answer from Redmine ({type(exc).__name__}).") from None
    return response


def _get(path: str, params: dict | None = None) -> dict:
    return _request("GET", path, params=params or {}).json()


def _put(path: str, body: dict) -> dict:
    response = _request("PUT", path, content=json.dumps(body))
    return response.json() if response.content else {}


def _post(path: str, body: dict) -> dict:
    response = _request("POST", path, content=json.dumps(body))
    return response.json() if response.content else {}


def _delete(path: str) -> None:
    _request("DELETE", path)
