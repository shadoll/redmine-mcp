# 03. Tools

The server registers 26 tools. A unit test checks the count.
All tools return text. "JSON" in this document means JSON text made by `json.dumps(..., ensure_ascii=False, indent=2)`.

Common behaviour for all tools:

- Errors: a failed request gives a tool error with the HTTP status and the Redmine `errors` list, without the URL (`app/client.py`). The tools that write an issue or a journal add a hint (`app/errors.py`).
- Loop protection: a call above the limit gives a tool error and no request to Redmine (see [04-security.md](04-security.md)).
- Read-only mode: with `REDMINE_MCP_READ_ONLY=true`, each write tool gives a tool error.
- Checked writes: Redmine answers `204` and drops a value that the user cannot set. `update_issue`, `update_issue_status`, `update_issue_progress`, `assign_issue` and `unassign_issue` read the issue after the write and compare each value (`app/redmine.py`). A difference gives a tool error that names the fields. The comment text of the same request is possibly stored. If the read fails, the result text says that the value was not checked.
- Paging: Redmine pages lists with `offset` and `limit` (default 25, maximum 100; Redmine `application_controller.rb` `api_offset_and_limit`). Only `list_issues`, `list_users` and `search` expose `offset` and `limit`.
- Text from Redmine (descriptions, comments, names) goes to the client without change.

## Summary table

| # | Tool | R/W | Method and endpoint | File |
|---|------|-----|---------------------|------|
| 1 | `create_issue` | W | `POST /issues.json`, then `POST /issues/{id}/relations.json` per relation | `app/entities/issues.py:23-72` |
| 2 | `get_issue` | R | `GET /issues/{id}.json?include=watchers` | `app/entities/issues.py:75-92` |
| 3 | `list_issues` | R | `GET /issues.json` or `GET /projects/{project_id}/issues.json` | `app/entities/issues.py:95-137` |
| 4 | `update_issue` | W | `PUT /issues/{id}.json`, `POST /issues/{id}/watchers.json`, `POST /issues/{id}/relations.json`, then `GET /issues/{id}.json` to check the values | `app/entities/issues.py:140-214` |
| 5 | `update_issue_status` | W | `PUT /issues/{id}.json`, then `GET` to check | `app/entities/issues.py:217-231` |
| 6 | `update_issue_progress` | W | `PUT /issues/{id}.json`, then `GET` to check | `app/entities/issues.py:234-250` |
| 7 | `get_issue_comments` | R | `GET /issues/{id}.json?include=journals` | `app/entities/comments.py:10-36` |
| 8 | `get_issue_history` | R | `GET /issues/{id}.json?include=journals,watchers` | `app/entities/comments.py:39-122` |
| 9 | `add_issue_comment` | W | `PUT /issues/{id}.json` | `app/entities/comments.py:125-186` |
| 10 | `update_issue_comment` | W | `PUT /journals/{journal_id}.json` | `app/entities/comments.py:227-294` |
| 11 | `delete_issue_comment` | W | `PUT /journals/{journal_id}.json` | `app/entities/comments.py:297-317` |
| 12 | `get_project_members` | R | `GET /projects/{project_id}/memberships.json` | `app/entities/members.py:8-26` |
| 13 | `assign_issue` | W | `PUT /issues/{id}.json`, then `GET` to check | `app/entities/members.py:29-43` |
| 14 | `unassign_issue` | W | `PUT /issues/{id}.json`, then `GET` to check | `app/entities/members.py:46-59` |
| 15 | `get_issue_participants` | R | `GET /issues/{id}.json?include=journals,watchers` | `app/entities/members.py:62-108` |
| 16 | `get_issue_relations` | R | `GET /issues/{id}/relations.json` | `app/entities/relations.py:6-13` |
| 17 | `add_issue_relation` | W | `POST /issues/{id}/relations.json` | `app/entities/relations.py:16-45` |
| 18 | `remove_issue_relation` | W | `DELETE /relations/{relation_id}.json` | `app/entities/relations.py:48-58` |
| 19 | `add_watcher` | W | `POST /issues/{id}/watchers.json` | `app/entities/relations.py:61-71` |
| 20 | `remove_watcher` | W | `DELETE /issues/{id}/watchers/{user_id}.json` | `app/entities/relations.py:74-84` |
| 21 | `search` | R | `GET /search.json` | `app/entities/search.py:7-60` |
| 22 | `get_issue_statuses` | R | `GET /issue_statuses.json` | `app/entities/statuses.py:6-13` |
| 23 | `get_current_user` | R | `GET /users/current.json` | `app/entities/users.py:16-23` |
| 24 | `get_user` | R | `GET /users/{id}.json?include=groups,memberships` | `app/entities/users.py:26-36` |
| 25 | `list_users` | R | `GET /users.json` | `app/entities/users.py:39-78` |
| 26 | `search_users` | R | `GET /users.json?status=1&limit=50` | `app/entities/users.py:81-99` |

Read tools: 13. Write tools: 13.

## Issues (`app/entities/issues.py`)

### create_issue (W)

- Parameters: `project_id: str` (required), `subject: str` (required), `description=""`, `assigned_to_id=0`, `priority_id=0`, `due_date=""`, `parent_issue_id=0`, `watcher_user_ids=None`, `relations=None`.
- Empty or zero values are not sent.
- Calls `POST /issues.json`. Then, for each item of `relations`, calls `POST /issues/{id}/relations.json`. The default relation type is `relates`.
- Returns JSON `{"id", "subject"}`.
- Not supported: `tracker_id`, `status_id`, `category_id`, `fixed_version_id`, `start_date`, `done_ratio`, `estimated_hours`, `custom_fields`, `is_private`, `uploads`. Redmine uses the default tracker of the project.
- Errors: a relation item without `issue_id` raises `KeyError`. If a relation fails, the issue stays created and the tool returns an error. A retry by the client can create a second issue.
- No validation of the `due_date` format or of the relation type.

### get_issue (R)

- Parameters: `issue_id: int`, `include: list[str] | None`.
- Calls `GET /issues/{id}.json?include=watchers` plus the values of `include`: `relations`, `children`, `attachments`, `allowed_statuses`. Another value gives a tool error.
- Returns the `issue` object from Redmine without change. Redmine leaves out empty lists. It does not include journals.

### list_issues (R)

- Parameters: `project_id=""`, `status_id="open"`, `assigned_to_id=""`, `limit=25`, `offset=0`.
- `limit` is cut to 100. Values below 1 and negative `offset` are not checked.
- Calls `GET /projects/{project_id}/issues.json` if `project_id` is set, else `GET /issues.json`.
- Returns JSON `{"total", "issues": [{"id", "subject", "status", "priority", "assigned_to", "done_ratio", "updated_on"}]}`.
- Confirmed limits: no filter by tracker, subject, author, version, category, created or updated date, parent, custom field, or saved query; no `sort` parameter; no project name, tracker, due date or author in the rows.
- A row without an assignee shows `—`.

### update_issue (W)

- Parameters: `issue_id: int` (required), `subject=""`, `description=""`, `priority_id=0`, `due_date=""`, `comment=""`, `parent_issue_id=0`, `watcher_user_ids=None`, `relations=None`, `clear=None`.
- Calls `PUT /issues/{id}.json` with the non-empty fields. `comment` becomes `notes`. Then one `POST /issues/{id}/watchers.json` per watcher and one `POST .../relations.json` per relation.
- Returns the sentence `Issue #<id> updated: [<field names>].`. If all fields are empty, returns `Nothing to update — all fields are empty.`.
- `description` replaces the full text of the issue body. Markdown is allowed.
- The values are checked after the write (see "Checked writes"). If a check fails, watchers and relations are not added.
- `clear` empties `description`, `due_date` or `parent_issue_id`. A field cannot be set and cleared in one call.
- Errors: `403`, `404` and `422` give a clear tool error.
- Not supported: `tracker_id`, `status_id` (separate tool), `category_id`, `fixed_version_id`, `start_date`, `done_ratio` (separate tool), `estimated_hours`, `custom_fields`, `private_notes`, `is_private`.
- An empty value means "keep". Use `clear` to empty a field.
- Partial writes are possible: the PUT can succeed and a later watcher or relation call can fail.

### update_issue_status (W)

- Parameters: `issue_id: int`, `status_id: int`, `comment=""`.
- Calls `PUT /issues/{id}.json` with `status_id` and optional `notes`.
- Returns `Issue #<id> status updated to status_id=<n>.`. The status is checked after the write. A transition that the workflow does not allow gives a tool error.

### update_issue_progress (W)

- Parameters: `issue_id: int`, `done_ratio: int`, `comment=""`.
- Returns an error text if `done_ratio` is outside 0 to 100.
- Calls `PUT /issues/{id}.json` with `done_ratio`. The value is checked after the write. Redmine ignores it if the done ratio is calculated; the tool then gives an error.

## Journals (`app/entities/comments.py`)

### get_issue_comments (R)

- Parameters: `issue_id: int`, `only_comments=False`.
- Calls `GET /issues/{id}.json?include=journals`.
- Returns a JSON list `[{"id", "author", "created_on", "updated_on", "updated_by", "private_notes", "notes", "details"}]`. `updated_by` is a name, or `null` if the entry was not edited. `only_comments` leaves out the entries without text.
- Redmine does not list a journal that has no notes and no visible field changes. A removed comment without field changes is thus not in the list.
- No paging. A long issue returns all journals in one text.

### get_issue_history (R)

- Parameters: `issue_id: int`.
- Calls `GET /issues/{id}.json?include=journals,watchers`.
- Returns JSON `{"issue": {...}, "history": [...], "participants": [...]}`. Each history entry has `private_notes`. Each history entry has `id`, `user_id`, `user`, `created_on`, `notes`, `changes` (field, property, old and new value).
- The participant logic is a copy of `get_issue_participants` (`comments.py:50-79` and `members.py:76-104`).

### add_issue_comment (W)

- Parameters: `issue_id: int`, `comment: str`, `private_notes=False`.
- Calls `PUT /issues/{id}.json` with `notes`. It reads the journals before and after, to find the new ID.
- Returns `Comment #<journal id> added to issue #<id>.`.
- Empty text gives a tool error and no request.
- With `private_notes`, the tool first checks the permission "Set notes private" (`/users/current.json`, the issue, `/roles/{id}.json`). Without it, or if the check fails, nothing is added: Redmine would publish the text.
- If no new journal has the text, the tool gives an error.
- Errors: `403` and `404` give a clear tool error.

### update_issue_comment (W)

- Parameters: `journal_id: int`, `comment: str`, `issue_id=0`, `own_only=False`, `private_notes: bool | None`.
- Calls `PUT /journals/{journal_id}.json` with `notes` and, if given, `private_notes`.
- The new text replaces the full old text. Field changes of the same journal entry stay.
- An empty or blank `comment` gives a tool error and no request.
- `own_only` needs `issue_id`. The tool refuses if another user wrote the comment or if the comment is not listed.
- `private_notes` needs `issue_id`. Before the write, the tool checks that the comment is in the issue and, for `true`, that the permission "Set notes private" exists. After the write, it checks the flag.
- Returns `Comment #<id> updated.`.

### delete_issue_comment (W)

- Parameters: `journal_id: int`, `issue_id=0`, `own_only=False`.
- Calls `PUT /journals/{journal_id}.json` with `{"journal": {"notes": ""}}`. Redmine has no route that deletes a journal.
- `own_only` works as in `update_issue_comment`.
- Returns `Comment #<id> deleted. Field changes of the same journal entry, if any, stay in the history.`.
- No confirm step and no undo tool.

### Redmine behaviour for journal changes

Checked on Redmine 7.0.4: source code and a throwaway instance (2026-12-30).

| Case | Result |
|------|--------|
| Own comment, permission "Edit own notes" | Edit and delete are allowed. |
| Comment of another user, only "Edit own notes" | `403`. |
| Comment of any user, permission "Edit notes" or administrator | Edit and delete are allowed. |
| No edit permission, own comment | `403`. |
| Own comment, another user replied after it | Edit and delete are allowed. Core Redmine has no rule for replies. A plugin can add one. |
| Unknown journal, or private note that the user cannot see | `404`. |
| `DELETE /journals/{id}.json` | `404` (no route). |
| Delete, journal without field changes | The entry is no longer listed. The database row stays (from Redmine 6.1.4). A later update with the same ID shows it again. |
| Delete, journal with field changes (for example a status change) | The text is removed. The entry and the changes stay. |
| Request without the `journal` object | `500`. The tools always send it. |

- Redmine answers `204` for a successful change. The journal API has no read route, so the tools cannot read one journal back.
- WARNING: with an administrator key, the tools can change and delete the comments of all users. Use `own_only` to prevent a change of another user's comment.

## Members and assignment (`app/entities/members.py`)

### get_project_members (R)

- Parameters: `project_id: str`.
- Calls `GET /projects/{project_id}/memberships.json` without `limit` or `offset`.
- Returns a JSON list `[{"id", "name", "roles"}]`. Group memberships are skipped.
- Limit: Redmine returns the first page only (default 25; Redmine `members_controller.rb` L35-45). Projects with more than 25 memberships lose members.

### assign_issue (W)

- Parameters: `issue_id: int`, `assigned_to_id: int`, `comment=""`.
- Calls `PUT /issues/{id}.json` with `assigned_to_id`.
- Returns `Issue #<id> assigned to user_id=<n>.`.
- The assignee is checked after the write (see "Checked writes").

### unassign_issue (W)

- Parameters: `issue_id: int`, `comment=""`.
- Calls `PUT /issues/{id}.json` with `assigned_to_id: ""`.
- Returns `Issue #<id> unassigned.`.
- The assignee is checked after the write (see "Checked writes").

### get_issue_participants (R)

- Parameters: `issue_id: int`.
- Calls `GET /issues/{id}.json?include=journals,watchers`.
- Returns a JSON list `[{"id", "name", "roles"}]`. Roles: `author`, `assignee`, `watcher`, `commenter`, `editor`.

## Relations and watchers (`app/entities/relations.py`)

### get_issue_relations (R)

- Parameters: `issue_id: int`. Calls `GET /issues/{id}/relations.json` (`relations.py:12`). Returns the `relations` list without change.

### add_issue_relation (W)

- Parameters: `issue_id: int`, `related_issue_id: int`, `relation_type="relates"`, `delay=0` (`relations.py:17-22`).
- Calls `POST /issues/{id}/relations.json` (`relations.py:41-44`). Returns the new `relation` object.
- The docstring lists `copied_to` and `copied_from` (`relations.py:37-38`). `create_issue` and `update_issue` do not list them. No local validation of the type.

### remove_issue_relation (W)

- Parameters: `relation_id: int`. Calls `DELETE /relations/{id}.json` (`relations.py:57`). Returns `Relation #<id> removed.`.

### add_watcher (W)

- Parameters: `issue_id: int`, `user_id: int`. Calls `POST /issues/{id}/watchers.json` (`relations.py:70`).

### remove_watcher (W)

- Parameters: `issue_id: int`, `user_id: int`. Calls `DELETE /issues/{id}/watchers/{user_id}.json` (`relations.py:83`).

## Search (`app/entities/search.py`)

### search (R)

- Parameters: `query: str` (required), `project_id=""`, `scope="all"`, `issues=True`, `wiki_pages=True`, `news=False`, `documents=False`, `changesets=False`, `messages=False`, `projects=False`, `titles_only=False`, `open_issues=False`, `attachments=False`, `limit=25`, `offset=0`.
- Calls `GET /search.json`, or `GET /projects/{project_id}/search.json`. Returns JSON `{"total", "results"}`.
- Only the selected flags are sent, because Redmine reads each value that is not blank as true. If no type is selected, Redmine searches all types.
- `scope="my_projects"` applies only without `project_id`. `all_words` is fixed to `1`. `limit` is cut to 100.

## Statuses (`app/entities/statuses.py`)

### get_issue_statuses (R)

- No parameters. Calls `GET /issue_statuses.json` (`statuses.py:12`). Returns the list without change.

## Users (`app/entities/users.py`)

### get_current_user (R)

- No parameters. Calls `GET /users/current.json`.
- Returns the fields `id`, `login`, `firstname`, `lastname`, `mail`, `admin`, `status`, `created_on`, `last_login_on`, `groups`, `memberships`, if Redmine sends them. Other fields, for example `api_key` and custom fields, do not leave the server.

### get_user (R)

- Parameters: `user_id: int`. Calls `GET /users/{id}.json?include=groups,memberships`.
- Returns the same fields as `get_current_user`.
- `include=groups` gives data only to an administrator caller.

### list_users (R)

- Parameters: `status=1`, `name=""`, `group_id=0`, `limit=25`, `offset=0` (`users.py:30-36`).
- Calls `GET /users.json` (`users.py:55`). Needs administrator rights in Redmine.
- Returns JSON `{"total", "users": [{"id", "login", "name", "mail", "created_on", "last_login_on"}]}`.
- The docstring values `0 = anonymous` and `4 = all` (`users.py:41-43`) are wrong. Both give an empty list. `*` gives all users.

### search_users (R)

- Parameters: `name: str`. Calls `GET /users.json` with `status=1` and `limit=50` (`users.py:79`).
- Returns a JSON list `[{"id", "login", "name", "mail"}]`. No paging: results after the first 50 are lost without a notice.
- Needs administrator rights. It duplicates `list_users` with fixed arguments.
