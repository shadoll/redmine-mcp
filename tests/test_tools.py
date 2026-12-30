"""Unit tests with a mocked HTTP layer. No Redmine server is necessary."""

import asyncio
import json
import os
import unittest
from unittest import mock

os.environ["REDMINE_URL"] = "http://redmine.test"
os.environ["REDMINE_API_KEY"] = "test-key-not-real"

import httpx  # noqa: E402
from mcp.server.fastmcp.exceptions import ToolError  # noqa: E402

from app import mcp  # noqa: E402
from app import config  # noqa: E402
from app.limit import CallLimiter  # noqa: E402
from app.entities import comments, issues, members, search, users  # noqa: E402

_Client = httpx.Client


class Base(unittest.TestCase):
    def serve(self, *responses):
        """Answer the requests in order. An exception instance is raised."""
        self.requests = []
        queue = list(responses)

        def handler(request):
            self.requests.append(request)
            item = queue.pop(0)
            if isinstance(item, Exception):
                raise item
            return item

        patcher = mock.patch.object(
            httpx, "Client", lambda **kw: _Client(transport=httpx.MockTransport(handler), **kw)
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def sent(self, i=0):
        r = self.requests[i]
        return r.method, r.url.path, json.loads(r.content) if r.content else None

    def error(self, func, *args, **kwargs):
        with self.assertRaises(ToolError) as ctx:
            func(*args, **kwargs)
        self.assertNotIn("test-key-not-real", str(ctx.exception))
        return str(ctx.exception)


class CommentTests(Base):
    def journals(self, *entries):
        return httpx.Response(200, json={"issue": {"journals": [
            {"id": i, "notes": n, "created_on": "d", "user": {"id": u, "name": "n"}, "private_notes": p}
            for i, n, u, p in entries
        ]}})

    def user(self, uid=1, **extra):
        return httpx.Response(200, json={"user": {"id": uid, "api_key": "test-key-not-real", **extra}})

    def test_add_returns_new_id(self):
        self.serve(self.journals((1, "x", 1, False)), httpx.Response(204),
                   self.journals((1, "x", 1, False), (2, "x", 1, False)))
        self.assertEqual(comments.add_issue_comment(5, "x"), "Comment #2 added to issue #5.")

    def test_add_dropped_text_is_an_error(self):
        self.serve(self.journals(), httpx.Response(204), self.journals())
        self.assertIn("did not store", self.error(comments.add_issue_comment, 5, "x"))

    def test_add_empty_text(self):
        self.serve()
        self.assertIn("empty", self.error(comments.add_issue_comment, 5, " "))

    def test_private_note_refused_without_permission(self):
        self.serve(self.user(memberships=[{"project": {"id": 3}, "roles": [{"id": 9}]}]),
                   httpx.Response(200, json={"issue": {"project": {"id": 3}}}),
                   httpx.Response(200, json={"role": {"permissions": ["add_issue_notes"]}}))
        self.assertIn("Set notes private", self.error(comments.add_issue_comment, 5, "x", True))
        self.assertEqual({r.method for r in self.requests}, {"GET"})

    def test_private_note_by_admin(self):
        self.serve(self.user(admin=True), self.journals(), httpx.Response(204), self.journals((2, "x", 1, True)))
        self.assertIn("#2", comments.add_issue_comment(5, "x", True))
        self.assertEqual(self.sent(2)[2], {"issue": {"notes": "x", "private_notes": True}})

    def test_own_only(self):
        self.serve(self.journals((7, "a", 2, False)), self.user(1))
        self.assertIn("another user", self.error(comments.delete_issue_comment, 7, 5, True))
        self.serve(self.journals((7, "a", 1, False)), self.user(1), httpx.Response(204))
        self.assertIn("deleted", comments.delete_issue_comment(7, 5, True))
        self.serve()
        self.assertIn("issue_id", self.error(comments.update_issue_comment, 7, "x", own_only=True))

    def test_private_edit_refused_before_the_write(self):
        self.serve(self.journals((7, "x", 1, False)), self.user(1),
                   httpx.Response(200, json={"issue": {"project": {"id": 3}}}))
        message = self.error(comments.update_issue_comment, 7, "secret", issue_id=5, private_notes=True)
        self.assertIn("Set notes private", message)
        self.assertEqual({r.method for r in self.requests}, {"GET"})
        self.serve(self.journals())
        self.assertIn("not listed", self.error(
            comments.update_issue_comment, 7, "secret", issue_id=5, private_notes=True))

    def test_history_shows_private_flag(self):
        self.serve(httpx.Response(200, json={"issue": {"id": 5, "subject": "s", "journals": [
            {"id": 1, "created_on": "d", "notes": "n", "private_notes": True}]}}))
        self.assertTrue(json.loads(comments.get_issue_history(5))["history"][0]["private_notes"])

    def test_private_flag_change_is_checked(self):
        self.serve(self.journals((7, "x", 1, False)), self.user(1, admin=True),
                   httpx.Response(204), self.journals((7, "x", 1, False)))
        message = self.error(comments.update_issue_comment, 7, "x", issue_id=5, private_notes=True)
        self.assertIn("private flag did not", message)

    def test_only_comments(self):
        self.serve(self.journals((1, "", 1, False), (2, "a", 1, False)))
        self.assertEqual([c["id"] for c in json.loads(comments.get_issue_comments(5, True))], [2])

    def test_update_sends_put(self):
        self.serve(httpx.Response(204))
        self.assertEqual(comments.update_issue_comment(7, "new **text**"), "Comment #7 updated.")
        self.assertEqual(self.sent(), ("PUT", "/journals/7.json", {"journal": {"notes": "new **text**"}}))

    def test_update_rejects_empty_text_without_request(self):
        self.serve()
        for text in ("", "  \n"):
            self.assertIn("empty", self.error(comments.update_issue_comment, 7, text))
        self.assertEqual(self.requests, [])

    def test_delete_sends_put_with_empty_notes(self):
        self.serve(httpx.Response(204))
        self.assertIn("Comment #7 deleted.", comments.delete_issue_comment(7))
        self.assertEqual(self.sent(), ("PUT", "/journals/7.json", {"journal": {"notes": ""}}))

    def test_refused_cases(self):
        for func, args in ((comments.update_issue_comment, (7, "x")), (comments.delete_issue_comment, (7,))):
            for status, words in ((401, "API key"), (403, "Edit own notes"), (404, "private note")):
                with self.subTest(func=func.__name__, status=status):
                    self.serve(httpx.Response(status))
                    message = self.error(func, *args)
                    self.assertIn(f"HTTP {status}", message)
                    self.assertIn(words, message)

    def test_redmine_error_list_is_shown(self):
        self.serve(httpx.Response(422, json={"errors": ["Notes is invalid"]}))
        self.assertIn("Notes is invalid", self.error(comments.update_issue_comment, 7, "x"))

    def test_timeout_says_result_is_unknown(self):
        self.serve(httpx.ReadTimeout("slow"))
        self.assertIn("possibly applied", self.error(comments.delete_issue_comment, 7))

    def test_add_refused(self):
        self.serve(self.journals(), httpx.Response(403))
        self.assertIn("Add notes", self.error(comments.add_issue_comment, 5, "x"))


class DescriptionTests(Base):
    def issue(self, description):
        return httpx.Response(200, json={"issue": {"id": 5, "description": description}})

    def test_stored_description_with_crlf(self):
        self.serve(httpx.Response(204), self.issue("a\r\nb"))
        self.assertEqual(issues.update_issue(5, description="a\nb"), "Issue #5 updated: ['description'].")
        self.assertEqual(self.sent(0), ("PUT", "/issues/5.json", {"issue": {"description": "a\nb"}}))
        self.assertEqual(self.sent(1)[:2], ("GET", "/issues/5.json"))

    def test_dropped_description_is_an_error(self):
        self.serve(httpx.Response(204), self.issue("old"))
        message = self.error(issues.update_issue, 5, description="new", watcher_user_ids=[3])
        self.assertIn("did not store description", message)
        self.assertEqual(len(self.requests), 2)

    def test_failed_read_back_is_reported(self):
        self.serve(httpx.Response(204), httpx.Response(500))
        self.assertIn("could not be read back", issues.update_issue(5, description="new"))

    def test_no_read_back_for_comment_only(self):
        self.serve(httpx.Response(204))
        issues.update_issue(5, comment="c")
        self.assertEqual(len(self.requests), 1)

    def test_rejected_update(self):
        self.serve(httpx.Response(422, json={"errors": ["Subject cannot be blank"]}))
        self.assertIn("Subject cannot be blank", self.error(issues.update_issue, 5, subject=" "))


class VerifiedWriteTests(Base):
    def issue(self, **fields):
        return httpx.Response(200, json={"issue": {"id": 5, **fields}})

    def test_status_dropped_by_workflow(self):
        self.serve(httpx.Response(204), self.issue(status={"id": 1}))
        self.assertIn("status_id", self.error(issues.update_issue_status, 5, 3))

    def test_status_stored(self):
        self.serve(httpx.Response(204), self.issue(status={"id": 3}))
        self.assertIn("status_id=3", issues.update_issue_status(5, 3, "c"))

    def test_progress_zero(self):
        self.serve(httpx.Response(204), self.issue(done_ratio=0))
        self.assertIn("0%", issues.update_issue_progress(5, 0))

    def test_assign_and_unassign(self):
        self.serve(httpx.Response(204), self.issue(assigned_to={"id": 4}))
        self.assertIn("user_id=4", members.assign_issue(5, 4))
        self.serve(httpx.Response(204), self.issue(assigned_to={"id": 4}))
        self.assertIn("assigned_to_id", self.error(members.unassign_issue, 5))
        self.serve(httpx.Response(204), self.issue())
        self.assertIn("unassigned", members.unassign_issue(5))

    def test_clear_fields(self):
        self.serve(httpx.Response(204), self.issue(description="", due_date=None))
        issues.update_issue(5, clear=["description", "due_date", "parent_issue_id"])
        self.assertEqual(self.sent(0)[2], {"issue": {"description": "", "due_date": "", "parent_issue_id": ""}})

    def test_clear_rejects_bad_input(self):
        self.serve()
        self.assertIn("Cannot clear", self.error(issues.update_issue, 5, clear=["subject"]))
        self.assertIn("set and clear", self.error(issues.update_issue, 5, due_date="2027-01-01", clear=["due_date"]))

    def test_get_issue_include(self):
        self.serve(self.issue())
        issues.get_issue(5, ["relations", "children"])
        self.assertEqual(self.requests[0].url.params["include"], "watchers,relations,children")
        self.assertIn("Unknown include", self.error(issues.get_issue, 5, ["journals"]))


class SecurityTests(Base):
    KEY = "test-key-not-real"

    def test_user_tools_do_not_return_the_key(self):
        user = {"id": 1, "login": "u", "api_key": self.KEY, "custom_fields": [{"value": "p"}]}
        for call in (users.get_current_user, lambda: users.get_user(1)):
            self.serve(httpx.Response(200, json={"user": user}))
            self.assertEqual(json.loads(call()), {"id": 1, "login": "u"})

    def test_project_id_cannot_leave_the_path(self):
        self.serve()
        for bad in ("../users/1.json?", "a/b", "a?x=1", "a#"):
            for call in (lambda: issues.list_issues(bad), lambda: members.get_project_members(bad),
                         lambda: search.search("q", project_id=bad)):
                self.assertIn("project_id", self.error(call))
        self.assertEqual(self.requests, [])

    def test_search_sends_only_selected_flags(self):
        self.serve(httpx.Response(200, json={"results": []}))
        search.search("q", project_id="p", wiki_pages=False)
        url = self.requests[0].url
        self.assertEqual(url.path, "/projects/p/search.json")
        self.assertEqual(sorted(url.params), ["all_words", "issues", "limit", "offset", "q"])

    def test_read_error_has_no_url(self):
        for failure in (httpx.Response(404), httpx.LocalProtocolError(f"Illegal header value {self.KEY}")):
            self.serve(failure)
            with self.assertRaises(httpx.HTTPError) as ctx:
                issues.get_issue(5)
            self.assertNotIn("redmine.test", str(ctx.exception))
            self.assertNotIn(self.KEY, str(ctx.exception))

    def test_read_only_mode(self):
        self.serve()
        with mock.patch.object(config, "READ_ONLY", True):
            self.assertIn("read-only", self.error(comments.delete_issue_comment, 7))
        self.assertEqual(self.requests, [])

    def test_startup_validation(self):
        for url, key in (("http://r.test", "abc"), ("https://r.test", "ab\nc")):
            with mock.patch.object(config, "REDMINE_URL", url), mock.patch.object(config, "REDMINE_API_KEY", key), \
                    mock.patch.object(config, "ALLOW_HTTP", False), mock.patch("sys.stderr"):
                with self.assertRaises(SystemExit):
                    config.validate()

    def test_bearer_token(self):
        from starlette.responses import Response
        from starlette.testclient import TestClient
        from app.auth import BearerAuthMiddleware

        app = BearerAuthMiddleware(Response("ok"), "t0ken")
        client = _Client  # keep the real httpx client for the test client
        with mock.patch.object(httpx, "Client", client):
            test = TestClient(app)
            for header, status in ((None, 401), ("Bearer x", 401), ("Bearer t0ken", 200)):
                response = test.get("/", headers={"Authorization": header} if header else {})
                self.assertEqual(response.status_code, status)


class LimitTests(unittest.TestCase):
    def limiter(self, total, repeat):
        self.now = 0.0
        return CallLimiter(total, repeat, clock=lambda: self.now)

    def test_identical_calls(self):
        limiter = self.limiter(100, 2)
        for _ in range(2):
            limiter.check("get_issue", {"issue_id": 5})
        with self.assertRaisesRegex(ToolError, "Loop protection"):
            limiter.check("get_issue", {"issue_id": 5})
        limiter.check("get_issue", {"issue_id": 6})
        self.now = 60.0
        limiter.check("get_issue", {"issue_id": 5})

    def test_total_calls(self):
        limiter = self.limiter(2, 0)
        limiter.check("a", {})
        limiter.check("b", {})
        with self.assertRaisesRegex(ToolError, "Rate limit"):
            limiter.check("c", {})
        self.assertEqual(len(limiter.calls), 2)

    def test_off(self):
        limiter = self.limiter(0, 0)
        for _ in range(500):
            limiter.check("a", {})

    def test_protocol_call_is_limited(self):
        from mcp import types

        async def call():
            handler = mcp._mcp_server.request_handlers[types.CallToolRequest]
            request = types.CallToolRequest(method="tools/call", params=types.CallToolRequestParams(
                name="update_issue_progress", arguments={"issue_id": 1, "done_ratio": 200}))
            return (await handler(request)).root

        with mock.patch.object(type(mcp), "limiter", CallLimiter(10, 1)):
            self.assertFalse(asyncio.run(call()).isError)
            self.assertIn("Loop protection", asyncio.run(call()).content[0].text)


class RegistrationTests(unittest.TestCase):
    def test_tools_and_schema(self):
        tools = {t.name: t for t in asyncio.run(mcp.list_tools())}
        self.assertEqual(len(tools), 26)
        schema = tools["update_issue_comment"].inputSchema
        self.assertEqual(sorted(schema["required"]), ["comment", "journal_id"])


if __name__ == "__main__":
    unittest.main()
