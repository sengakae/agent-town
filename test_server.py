"""Offline checks for the web page's server: it is called directly, with no network and no model."""
import asyncio
import contextlib
import io
import json
import os
import socket
import unittest
from unittest import mock

from server import TownServer, create_app
from store import Store
from usage import limits_in

OWN_ORIGIN = "http://127.0.0.1:8765"


async def send(app, method, path, body=None, host="127.0.0.1:8765", origin=OWN_ORIGIN):
    headers = {"host": host, "content-type": "application/json", **({"origin": origin} if origin else {})}
    incoming = [{"type": "http.request", "body": b"" if body is None else json.dumps(body).encode()}]
    outgoing = []

    async def receive():
        return incoming.pop() if incoming else await asyncio.Event().wait()

    async def collect(message):
        outgoing.append(message)

    scope = {
        "type": "http", "http_version": "1.1", "method": method, "path": path, "raw_path": path.encode(),
        "root_path": "", "scheme": "http", "query_string": b"", "client": None, "server": None,
        "headers": [(k.encode(), v.encode()) for k, v in headers.items()],
    }
    await app(scope, receive, collect)
    content = b"".join(m.get("body", b"") for m in outgoing[1:])
    return outgoing[0]["status"], dict(outgoing[0]["headers"]), content


class ServerTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.store = Store(":memory:")
        self.addCleanup(self.store.close)
        self.read_usage = mock.AsyncMock(return_value=[{"name": "5-hour limit", "percent": 29, "resets_at": None}])
        patch = mock.patch("server.read_usage", self.read_usage)
        patch.start()
        self.addCleanup(patch.stop)
        self.app = create_app(self.store)
        task_id = self.store.start_task("Write a note", "builder", "Write note.txt")
        self.approval_id = self.store.request_approval(task_id, "Create note.txt", "+hi")
        self.approve = ("POST", f"/api/approvals/{self.approval_id}", {"decision": "approved"})

    async def test_other_sites_cannot_approve(self):
        for origin in ("https://evil.example", "http://127.0.0.1:3000", "null", None):
            status, _, _ = await send(self.app, *self.approve, origin=origin)
            self.assertEqual(status, 403, origin)
        status, _, _ = await send(self.app, *self.approve, host="evil.example", origin="http://evil.example")
        self.assertEqual(status, 400)
        self.assertEqual(self.store.approval(self.approval_id)["status"], "pending")

    async def test_approval_shows_in_state_and_is_answered_once(self):
        _, _, body = await send(self.app, "GET", "/api/state")
        self.assertEqual(json.loads(body)["approvals"][0]["summary"], "Create note.txt")
        self.assertEqual((await send(self.app, "POST", self.approve[1], {"decision": "maybe"}))[0], 400)
        self.assertEqual((await send(self.app, *self.approve))[0], 200)
        self.assertEqual((await send(self.app, *self.approve))[0], 409)

    async def usage_in_state(self):
        await send(self.app, "GET", "/api/state")  # starts a check if one is due
        await asyncio.sleep(0.01)
        return json.loads((await send(self.app, "GET", "/api/state"))[2])["usage"]

    async def test_usage_is_checked_now_and_then_not_on_every_poll(self):
        self.assertEqual((await self.usage_in_state())["limits"][0]["percent"], 29)
        self.assertEqual(self.read_usage.await_count, 1)
        self.read_usage.side_effect = RuntimeError("no answer")
        with mock.patch("server.ask", mock.AsyncMock()), self.assertLogs(level="ERROR"):
            await send(self.app, "POST", "/api/messages", {"text": "hello"})  # a finished request makes a check due
            await asyncio.sleep(0.01)
            usage = await self.usage_in_state()
        self.assertEqual(self.read_usage.await_count, 2)
        self.assertIsNone(usage["limits"])  # never an old number as if it were current
        self.assertIn("unavailable", usage["problem"])

    def test_usage_report_is_read_carefully(self):
        report = {"rate_limits": {"five_hour": {"utilization": 0, "resets_at": "x"}, "seven_day": None}}
        self.assertEqual(limits_in(report), [{"name": "5-hour limit", "percent": 0, "resets_at": "x"}])
        self.assertEqual(limits_in({"rate_limits_available": False, "rate_limits": None}), [])
        with self.assertRaises(RuntimeError):
            limits_in({"rate_limits_available": True, "rate_limits": None})

    async def test_one_message_at_a_time(self):
        release = asyncio.Event()

        async def slow_ask(store, text):
            await release.wait()

        with mock.patch("server.ask", slow_ask):
            message = ("POST", "/api/messages", {"text": "hello"})
            self.assertEqual((await send(self.app, *message))[0], 202)
            self.assertEqual((await send(self.app, *message))[0], 409)
            self.assertEqual((await send(self.app, "POST", "/api/new-chat", {}))[0], 409)
            release.set()
            await asyncio.sleep(0.01)
            self.assertEqual((await send(self.app, *message))[0], 202)
            await asyncio.sleep(0.01)

    async def test_stop_cancels_the_running_request(self):
        async def endless(prompt, options, **_callbacks):
            await asyncio.Event().wait()

        stop = ("POST", "/api/stop", {})
        self.assertEqual((await send(self.app, *stop))[0], 409)
        with mock.patch("town.run_agent", endless):
            await send(self.app, "POST", "/api/messages", {"text": "hello"})
            await asyncio.sleep(0.01)
            self.assertEqual((await send(self.app, *stop))[0], 200)
        self.assertEqual(self.store.chat()[-1]["kind"], "stopped")
        self.assertEqual((await send(self.app, *stop))[0], 409)

    async def test_it_reports_to_the_desktop_app_and_stops_with_it(self):
        async def endless(prompt, options, **_callbacks):
            await asyncio.Event().wait()

        async def printed(line):
            while line not in lines.getvalue().splitlines():
                await asyncio.sleep(0.01)

        lines = io.StringIO()
        server_end, app_end = os.pipe()
        self.addCleanup(os.close, server_end)
        door = socket.socket()
        door.bind(("127.0.0.1", 0))
        address = f"127.0.0.1:{door.getsockname()[1]}"
        with contextlib.redirect_stdout(lines), mock.patch("server.REPORT_SECONDS", 0.01), \
                mock.patch("town.run_agent", endless):
            server = TownServer(self.store, server_end)
            serving = asyncio.create_task(server.serve([door]))
            await asyncio.wait_for(printed("waiting 1"), 5)
            self.assertEqual(lines.getvalue().splitlines()[0], f"ready http://{address}")
            self.store.settle_approval(self.approval_id, "approved")
            await asyncio.wait_for(printed("waiting 0"), 5)
            message = ("POST", "/api/messages", {"text": "hello"})
            await send(server.config.loaded_app, *message, host=address, origin=f"http://{address}")
            await asyncio.wait_for(printed("working 1"), 5)
            os.close(app_end)
            await asyncio.wait_for(serving, 5)
        self.assertEqual(self.store.chat()[-1]["kind"], "stopped")

    async def test_bad_input_is_refused(self):
        for body in ({"text": "  "}, {"text": 5}, {"text": "x" * 20_001}, [], None):
            self.assertEqual((await send(self.app, "POST", "/api/messages", body))[0], 400)
        self.assertEqual((await send(self.app, "GET", "/api/tasks/99"))[0], 404)

    async def test_only_a_finished_task_can_be_deleted(self):
        other = self.store.start_task("Another", "builder", "Other work")
        self.store.finish_task(other, "done", "ok")
        delete = ("POST", "/api/tasks/1/delete", {})
        self.assertEqual((await send(self.app, *delete))[0], 409)  # still being worked on
        self.assertEqual(len(self.store.events(1)), 2)
        self.store.settle_approval(self.approval_id, "approved")
        self.store.finish_task(1, "done", "ok")
        self.assertEqual((await send(self.app, *delete, origin="https://evil.example"))[0], 403)
        self.assertEqual((await send(self.app, *delete))[0], 200)
        self.assertEqual((await send(self.app, *delete))[0], 409)  # already gone
        self.assertEqual([task["id"] for task in self.store.tasks()], [other])
        self.assertEqual((self.store.events(1), self.store.approval(self.approval_id)), ([], None))
        self.assertEqual(len(self.store.events(other)), 2)

    async def test_page_cannot_be_framed(self):
        status, headers, body = await send(self.app, "GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b"MomenTown", body)
        self.assertIn(b"frame-ancestors 'none'", headers[b"content-security-policy"])


if __name__ == "__main__":
    unittest.main()
