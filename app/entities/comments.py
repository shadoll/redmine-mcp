import json
import httpx
from mcp.server.fastmcp.exceptions import ToolError
from ..mcp import mcp
from ..client import _get, _put
from ..errors import redmine_error
from ..redmine import READ_ERRORS, can_set_private_notes, current_user, read_journals, same_text


@mcp.tool()
def get_issue_comments(issue_id: int, only_comments: bool = False) -> str:
    """
    Get the journal entries (comments and field changes) of a Redmine issue.

    Each entry has id, author, created_on, updated_on, updated_by (null if the
    entry was never edited), private_notes, notes and details.

    Args:
        issue_id:      Redmine issue ID
        only_comments: True = only the entries that have comment text
    """
    comments = [
        {
            "id": j["id"],
            "author": j.get("user", {}).get("name", "?"),
            "created_on": j["created_on"],
            "updated_on": j.get("updated_on"),
            "updated_by": j.get("updated_by", {}).get("name"),
            "private_notes": j.get("private_notes", False),
            "notes": j.get("notes", ""),
            "details": j.get("details", []),
        }
        for j in read_journals(issue_id)
        if not only_comments or j.get("notes")
    ]
    return json.dumps(comments, ensure_ascii=False, indent=2)


@mcp.tool()
def get_issue_history(issue_id: int) -> str:
    """
    Get the full change history of a Redmine issue with all field changes,
    comments, and a deduplicated participant list.

    Returns:
        - issue:        id, subject, author, created_on, current assignee,
                        current status, watchers
        - history:      chronological list of journal entries, each with:
                          user_id, user (name), created_on, notes (comment),
                          changes (list of field_name, old_value → new_value)
        - participants: deduplicated list of every user who interacted with
                        the issue (author, assignee, watchers, commenters,
                        editors) with their roles
    """
    data = _get(f"/issues/{issue_id}.json", params={"include": "journals,watchers"})
    issue = data["issue"]
    journals = issue.get("journals", [])

    participants: dict[int, dict] = {}

    def _add(uid: int, uname: str, role: str) -> None:
        if uid not in participants:
            participants[uid] = {"id": uid, "name": uname, "roles": []}
        if role not in participants[uid]["roles"]:
            participants[uid]["roles"].append(role)

    author = issue.get("author", {})
    if author.get("id"):
        _add(author["id"], author["name"], "author")

    assignee = issue.get("assigned_to", {})
    if assignee.get("id"):
        _add(assignee["id"], assignee["name"], "assignee")

    for w in issue.get("watchers", []):
        if w.get("id"):
            _add(w["id"], w["name"], "watcher")

    history = []
    for j in journals:
        user = j.get("user", {})
        uid = user.get("id")
        uname = user.get("name", "?")
        if uid:
            if j.get("notes"):
                _add(uid, uname, "commenter")
            if j.get("details"):
                _add(uid, uname, "editor")

        entry: dict = {
            "id": j["id"],
            "user_id": uid,
            "user": uname,
            "created_on": j["created_on"],
            "notes": j.get("notes", ""),
            "private_notes": j.get("private_notes", False),
            "changes": [
                {
                    "field": d.get("name", ""),
                    "property": d.get("property", ""),
                    "old_value": d.get("old_value"),
                    "new_value": d.get("new_value"),
                }
                for d in j.get("details", [])
            ],
        }
        history.append(entry)

    result = {
        "issue": {
            "id": issue["id"],
            "subject": issue["subject"],
            "author": author,
            "created_on": issue.get("created_on", ""),
            "assigned_to": assignee,
            "status": issue.get("status", {}),
            "watchers": issue.get("watchers", []),
        },
        "history": history,
        "participants": list(participants.values()),
    }
    return json.dumps(result, ensure_ascii=False, indent=2)


@mcp.tool()
def add_issue_comment(issue_id: int, comment: str, private_notes: bool = False) -> str:
    """
    Add a comment (journal note) to a Redmine issue. Returns the new comment ID.

    Args:
        issue_id:      Redmine issue ID
        comment:       Text of the comment. It must not be empty.
        private_notes: True = a private note. The tool adds nothing if the key
                       owner is not allowed to write private notes.
    """
    action = f"add a comment to issue #{issue_id}"
    if not comment.strip():
        raise ToolError(f"Cannot {action}: the text is empty. Nothing changed.")

    payload: dict = {"notes": comment}
    if private_notes:
        # Redmine would drop the flag and publish the text. Check before the write.
        try:
            allowed = can_set_private_notes(issue_id)
        except READ_ERRORS:
            allowed = False
        if not allowed:
            raise ToolError(
                f"Cannot {action}: the permission 'Set notes private' is missing or could not be "
                "confirmed, so the text could become public. Nothing changed."
            )
        payload["private_notes"] = True

    try:
        known = {j["id"] for j in read_journals(issue_id)}
    except READ_ERRORS:
        known = None

    try:
        _put(f"/issues/{issue_id}.json", {"issue": payload})
    except httpx.HTTPError as exc:
        raise redmine_error(exc, action, {
            403: "The key owner needs the permission 'Add notes' in this project, "
                 "and the project must be open. Nothing changed.",
            404: "The issue does not exist, or the key owner cannot see it. Nothing changed.",
        }) from exc

    unread = f"Comment added to issue #{issue_id}. Its ID could not be read."
    if known is None:
        return unread
    try:
        new = [
            j for j in read_journals(issue_id)
            if j["id"] not in known and same_text(j.get("notes") or "", comment)
        ]
    except READ_ERRORS:
        return unread
    if not new:
        raise ToolError(
            f"Cannot {action}: Redmine accepted the request but did not store the text. "
            "The key owner needs the permission 'Add notes'."
        )
    journal = new[-1]
    if private_notes and not journal.get("private_notes"):
        raise ToolError(f"WARNING: comment #{journal['id']} of issue #{issue_id} is PUBLIC, not private.")
    return f"Comment #{journal['id']} added to issue #{issue_id}."


def _find_journal(issue_id: int, journal_id: int) -> dict | None:
    try:
        journals = read_journals(issue_id)
    except httpx.HTTPError as exc:
        raise redmine_error(exc, f"read issue #{issue_id}") from exc
    return next((j for j in journals if j["id"] == journal_id), None)


def _require_own(issue_id: int, journal_id: int, action: str) -> None:
    """Refuse the change of a comment that another user wrote."""
    refuse = f"Cannot {action} comment #{journal_id}: "
    if not issue_id:
        raise ToolError(refuse + "own_only needs issue_id to read the author. Nothing changed.")
    journal = _find_journal(issue_id, journal_id)
    if journal is None:
        raise ToolError(refuse + f"it is not listed in issue #{issue_id}. Nothing changed.")
    try:
        me = current_user()["id"]
    except READ_ERRORS as exc:
        raise ToolError(refuse + "the key owner could not be read. Nothing changed.") from exc
    if journal.get("user", {}).get("id") != me:
        raise ToolError(refuse + "another user wrote it, and own_only is set. Nothing changed.")


def _write_journal(journal_id: int, journal: dict, action: str) -> None:
    """Change one journal. Redmine has no DELETE route for journals."""
    try:
        _put(f"/journals/{journal_id}.json", {"journal": journal})
    except httpx.HTTPError as exc:
        raise redmine_error(exc, f"{action} comment #{journal_id}", {
            403: "The key owner needs the permission 'Edit notes' (comments of all users), "
                 "or 'Edit own notes' when the key owner wrote the comment. "
                 "The project must be open. Nothing changed.",
            404: "The comment does not exist, or the key owner cannot see it "
                 "(for example, a private note). Nothing changed.",
        }) from exc


@mcp.tool()
def update_issue_comment(
    journal_id: int,
    comment: str,
    issue_id: int = 0,
    own_only: bool = False,
    private_notes: bool | None = None,
) -> str:
    """
    Replace the text of an existing comment (journal note) of a Redmine issue.

    The new text replaces the full old text. Field changes in the same journal
    entry (for example a status change) do not change.

    Args:
        journal_id:    The journal entry ID (obtainable from get_issue_comments)
        comment:       New full text of the comment. It must not be empty.
                       Use delete_issue_comment to remove a comment.
        issue_id:      Issue of the comment. Needed for own_only and private_notes.
        own_only:      True = refuse if another user wrote the comment
        private_notes: True = make private, False = make public, empty = keep
    """
    if not comment.strip():
        raise ToolError(
            f"Cannot change comment #{journal_id}: the new text is empty. "
            "Use delete_issue_comment to remove a comment. Nothing changed."
        )
    if private_notes is not None and not issue_id:
        raise ToolError(
            f"Cannot change comment #{journal_id}: private_notes needs issue_id to check "
            "the result. Nothing changed."
        )
    if own_only:
        _require_own(issue_id, journal_id, "change")
    if private_notes is not None:
        # All checks before the write: a text that must be private must never become public.
        refuse = f"Cannot change comment #{journal_id}: "
        if _find_journal(issue_id, journal_id) is None:
            raise ToolError(refuse + f"it is not listed in issue #{issue_id}. Nothing changed.")
        if private_notes:
            try:
                allowed = can_set_private_notes(issue_id)
            except READ_ERRORS:
                allowed = False
            if not allowed:
                raise ToolError(
                    refuse + "the permission 'Set notes private' is missing or could not be "
                    "confirmed. Nothing changed."
                )

    body: dict = {"notes": comment}
    if private_notes is not None:
        body["private_notes"] = private_notes
    _write_journal(journal_id, body, "change")

    if private_notes is not None:
        try:
            journal = _find_journal(issue_id, journal_id)
        except ToolError as exc:
            raise ToolError(
                f"The text of comment #{journal_id} changed, but the private flag could not be read."
            ) from exc
        if journal is None or journal.get("private_notes", False) != private_notes:
            raise ToolError(
                f"The text of comment #{journal_id} changed, but its private flag did not. "
                "The key owner needs the permission 'Set notes private'."
            )
    return f"Comment #{journal_id} updated."


@mcp.tool()
def delete_issue_comment(journal_id: int, issue_id: int = 0, own_only: bool = False) -> str:
    """
    Remove the text of a comment (journal note) of a Redmine issue.

    There is no undo: read the text first if you can need it again.
    If the journal entry also has field changes (for example a status change),
    the entry and the changes stay. Only the text is removed.

    Args:
        journal_id: The journal entry ID (obtainable from get_issue_comments)
        issue_id:   Issue of the comment. Needed for own_only.
        own_only:   True = refuse if another user wrote the comment
    """
    if own_only:
        _require_own(issue_id, journal_id, "delete")
    _write_journal(journal_id, {"notes": ""}, "delete")
    return (
        f"Comment #{journal_id} deleted. "
        "Field changes of the same journal entry, if any, stay in the history."
    )
