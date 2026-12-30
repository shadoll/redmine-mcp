"""
Shared Redmine logic: issue writes with a check of the result, and facts about the key owner.

Redmine answers 204 and drops a value that the user cannot set. For this reason the
tools read the object again after a write.
"""

import httpx
from mcp.server.fastmcp.exceptions import ToolError
from .client import _get, _put
from .errors import redmine_error

READ_ERRORS = (httpx.HTTPError, ValueError, KeyError)


def same_text(a: str, b: str) -> bool:
    """Compare two texts without regard to line endings and outer blank space."""
    def norm(s: str) -> str:
        return s.replace("\r\n", "\n").replace("\r", "\n").strip()
    return norm(a) == norm(b)


def read_journals(issue_id: int) -> list[dict]:
    return _get(f"/issues/{issue_id}.json", params={"include": "journals"})["issue"].get("journals", [])


def current_user(include: str = "") -> dict:
    """The key owner. CAUTION: the object holds the API key. Do not return or log it."""
    return _get("/users/current.json", params={"include": include} if include else None)["user"]


def can_set_private_notes(issue_id: int) -> bool:
    user = current_user("memberships")
    if user.get("admin"):
        return True
    project_id = _get(f"/issues/{issue_id}.json")["issue"]["project"]["id"]
    role_ids = {
        role["id"]
        for m in user.get("memberships", [])
        if m.get("project", {}).get("id") == project_id
        for role in m.get("roles", [])
    }
    return any(
        "set_notes_private" in _get(f"/roles/{role_id}.json")["role"].get("permissions", [])
        for role_id in role_ids
    )


def _matches(issue: dict, field: str, value) -> bool:
    if field == "description":
        return same_text(issue.get("description") or "", value)
    if field == "subject":
        return " ".join((issue.get("subject") or "").split()) == " ".join(value.split())
    if field in ("due_date", "done_ratio"):
        return str(issue.get(field) if issue.get(field) is not None else "") == str(value)
    # id fields: status_id -> status, parent_issue_id -> parent, and so on.
    name = "parent" if field == "parent_issue_id" else field.removesuffix("_id")
    return str((issue.get(name) or {}).get("id", "")) == str(value)


def write_issue(issue_id: int, payload: dict, action: str) -> str:
    """
    PUT an issue, then read it and compare each value. `notes` is not compared.

    Returns "" or a note for the result text. Raises ToolError if Redmine refused
    the request or did not store a value.
    """
    try:
        _put(f"/issues/{issue_id}.json", {"issue": payload})
    except httpx.HTTPError as exc:
        raise redmine_error(exc, action, {
            403: "The key owner is not allowed to edit this issue, or the project is closed. Nothing changed.",
            404: "The issue does not exist, or the key owner cannot see it. Nothing changed.",
            422: "Redmine rejected the values. Nothing changed.",
        }) from exc

    fields = [f for f in payload if f != "notes"]
    if not fields:
        return ""
    try:
        issue = _get(f"/issues/{issue_id}.json")["issue"]
    except READ_ERRORS:
        return " The result could not be read back; check it with get_issue."

    dropped = [f for f in fields if not _matches(issue, f, payload[f])]
    if dropped:
        applied = [f for f in payload if f not in dropped and f != "notes"]
        raise ToolError(
            f"Cannot {action}: Redmine did not store {', '.join(dropped)}. Possible causes: the key "
            "owner has no permission to edit the issue, the workflow does not allow the value, or "
            "the field is read-only or calculated."
            + (f" Stored: {', '.join(applied)}." if applied else "")
            + (" The comment is possibly added." if "notes" in payload else "")
        )
    return ""
