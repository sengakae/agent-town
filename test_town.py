"""Offline checks: no model calls. Run with: python -m unittest"""
import asyncio
import contextlib
import io
import os
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from claude_agent_sdk import CLINotFoundError, ResultError

from store import Store
from town import ORCHESTRATOR, ROOT, SPECIALISTS, ask, data_folders, delegate, start_new_chat

JOB = {"specialist": "builder", "title": "Write a note", "brief": "Write note.txt"}


async def succeeds(prompt, options, on_event):
    on_event("tool", "Write note.txt")
    return SimpleNamespace(result="Wrote note.txt", total_cost_usd=0.01)


def raises(error):
    async def run(prompt, options, on_event):
        raise error

    return run


class FoldersTest(unittest.TestCase):
    def test_only_the_packaged_town_keeps_data_outside_its_own_folder(self):
        self.assertEqual(data_folders(), (ROOT, ROOT / "workspace"))
        for platform, local in (("win32", Path("local")), ("darwin", Path.home() / "Library/Application Support")):
            with (
                mock.patch("sys.frozen", True, create=True),
                mock.patch("sys.platform", platform),
                mock.patch.dict(os.environ, LOCALAPPDATA="local"),
            ):
                self.assertEqual(data_folders(), (local / "Agent town data", Path.home() / "Agent town"))

    def test_problems_the_user_can_fix_are_explained(self):
        store = Store(":memory:")
        self.addCleanup(store.close)
        for error, told, session in (
            (CLINotFoundError("cli_path=..."), "not installed on this computer", "s1"),
            (ResultError("Not logged in: Please run /login"), "not signed in", "s1"),
            (ResultError("No conversation found with session ID: s1"), "no longer has this conversation", None),
        ):
            store.save_session(ORCHESTRATOR, "s1")
            with mock.patch("town.run_agent", mock.AsyncMock(side_effect=error)), self.assertRaises(type(error)):
                asyncio.run(ask(store, "hello"))
            self.assertIn(told, store.chat()[-1]["body"])
            self.assertEqual(store.session(ORCHESTRATOR), session)


class DelegateTest(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:")
        self.addCleanup(self.store.close)

    def delegate(self, job, run):
        with contextlib.redirect_stderr(io.StringIO()):
            return asyncio.run(delegate(self.store, job, run))

    def test_success_is_recorded_in_order(self):
        reply = self.delegate(JOB, succeeds)
        self.assertFalse(reply["is_error"])
        task = self.store.task(1)
        self.assertEqual((task["status"], task["result"], task["cost_usd"]), ("done", "Wrote note.txt", 0.01))
        self.assertEqual([e["kind"] for e in self.store.events(1)], ["delegated", "tool", "done"])

    def test_failure_is_recorded_and_reported(self):
        reply = self.delegate(JOB, raises(RuntimeError("out of budget")))
        self.assertTrue(reply["is_error"])
        self.assertIn("out of budget", reply["content"][0]["text"])
        self.assertEqual(self.store.task(1)["status"], "failed")

    def test_failed_run_keeps_its_cost(self):
        self.delegate(JOB, raises(ResultError("over budget", data={"total_cost_usd": 1.02})))
        self.assertEqual(self.store.task(1)["cost_usd"], 1.02)

    def test_web_access_and_file_access_never_mix(self):
        for name, specialist in SPECIALISTS.items():
            has_web = any(t.startswith("Web") for t in specialist.tools)
            has_files = any(not t.startswith("Web") for t in specialist.tools)
            self.assertFalse(has_web and has_files, name)

    def test_failed_request_is_remembered_and_new_chat_forgets(self):
        seen = []

        async def fails_midway(prompt, options, on_event=None, on_session=None):
            seen.append(options.resume)
            on_session(f"session-{len(seen)}")
            raise RuntimeError("stopped")

        with mock.patch("town.run_agent", fails_midway):
            for new_chat in (False, False, True):
                if new_chat:
                    start_new_chat(self.store)
                with self.assertRaises(RuntimeError):
                    asyncio.run(ask(self.store, "hi"))
        self.assertEqual(seen, [None, "session-1", None])
        self.assertEqual(self.store.session(ORCHESTRATOR), "session-3")

    def test_interrupted_task_does_not_stay_working(self):
        with self.assertRaises(asyncio.CancelledError):
            self.delegate(JOB, raises(asyncio.CancelledError()))
        self.assertEqual(self.store.task(1)["status"], "failed")

    def test_unknown_specialist_creates_no_task(self):
        self.assertTrue(self.delegate({**JOB, "specialist": "wizard"}, succeeds)["is_error"])
        self.assertEqual(self.store.tasks(), [])

    def test_finished_task_cannot_finish_twice(self):
        self.delegate(JOB, succeeds)
        with self.assertRaises(ValueError):
            self.store.finish_task(1, "failed", "late")


if __name__ == "__main__":
    unittest.main()
