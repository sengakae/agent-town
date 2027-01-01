"""Offline checks: no model calls. Run with: python -m unittest"""
import asyncio
import contextlib
import io
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from claude_agent_sdk import CLINotFoundError, ResultError

import town
from store import Store
from town import (
    DELEGATE,
    ORCHESTRATOR,
    ROOT,
    SPECIALISTS,
    ask,
    data_folders,
    delegate,
    orchestrator_options,
    project_folder,
    project_path,
    specialist_options,
    start_new_chat,
)

JOB = {"specialist": "carpenter", "title": "Write a note", "brief": "Write note.txt"}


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
                with mock.patch.object(Path, "exists", return_value=False):
                    self.assertEqual(data_folders(), (local / "MomenTown data", Path.home() / "momentown"))
                with mock.patch.object(Path, "exists", return_value=True):  # from before the app was renamed
                    self.assertEqual(data_folders(), (local / "Agent town data", Path.home() / "Agent town"))

    def test_the_project_folder_comes_from_settings_when_it_is_usable(self):
        with tempfile.TemporaryDirectory() as folder:
            settings = Path(folder) / "settings.json"
            chosen = str(Path(folder).resolve() / "projects")
            for text, expected in (
                (json.dumps({"project_folder": chosen}), Path(chosen)),
                (json.dumps({"project_folder": "relative/path"}), None),
                (json.dumps({"project_folder": 7}), None),
                ("[1, 2]", None),
                ("not json", None),
            ):
                settings.write_text(text, encoding="utf-8")
                self.assertEqual(project_folder(settings), expected, text)
            self.assertIsNone(project_folder(Path(folder) / "missing.json"))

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

    def test_small_talk_is_kept_but_not_sent_to_the_specialist(self):
        run = mock.AsyncMock(return_value=SimpleNamespace(result="ok", total_cost_usd=0))
        self.delegate({**JOB, "talk": {"ask": "Got a minute?"}}, run)
        self.assertEqual(json.loads(self.store.task(1)["talk"]), {"ask": "Got a minute?"})
        self.assertNotIn("Got a minute?", run.await_args.args[0])
        self.assertTrue(run.await_args.args[0].endswith(JOB["brief"]))

    def test_a_database_from_before_small_talk_still_opens(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "town.db"
            old = sqlite3.connect(path)
            old.execute(
                "CREATE TABLE tasks (id INTEGER PRIMARY KEY, title TEXT, specialist TEXT, brief TEXT, status TEXT,"
                " result TEXT, cost_usd REAL, created_at TEXT, finished_at TEXT)"
            )
            old.execute("INSERT INTO tasks (title, specialist, status) VALUES ('Old', 'builder', 'done')")
            old.commit()
            old.close()
            for _ in range(2):
                store = Store(path)
                task = store.task(1)
                self.assertEqual(
                    (task["title"], task["talk"], task["asker"], task["specialist"], task["project"], task["trusted"]),
                    ("Old", None, "orchestrator", "carpenter", "General", 0),
                )
                store.close()

    def test_tasks_keep_their_project_and_a_passed_on_task_stays_in_it(self):
        handles = []

        async def run(prompt, options, on_event):
            if prompt == "Who?":
                await handles[0]({"specialist": "researcher", "title": "Look it up", "brief": "Who won?"})
            return SimpleNamespace(result="ok", total_cost_usd=0)

        self.delegate({**JOB, "project": "Garden"}, succeeds)
        self.delegate({**JOB, "project": "  "}, succeeds)
        with mock.patch("town.delegation", side_effect=lambda helpers, handle: handles.append(handle)):
            self.delegate({"specialist": "librarian", "title": "Winner", "brief": "Who?", "project": "Race"}, run)
        self.assertEqual([t["project"] for t in self.store.tasks()], ["Garden", "General", "Race", "Race"])
        self.assertEqual(self.store.projects(), ["Garden", "General", "Race"])

    def test_only_the_carpenter_is_told_its_project_folder(self):
        briefs = []

        async def run(prompt, options, on_event):
            briefs.append(prompt)
            return SimpleNamespace(result="ok", total_cost_usd=0)

        self.delegate({**JOB, "project": "Garden plans"}, run)
        self.delegate({**JOB, "specialist": "researcher", "project": "Garden plans"}, run)
        folder = project_path("Garden plans")
        told = f"Project: Garden plans, in the folder {folder}/. Commands start in the workspace root.\n\n"
        self.assertEqual(briefs, [told + "Write note.txt", "Write note.txt"])
        self.assertEqual(self.store.task(1)["brief"], "Write note.txt")  # the task list shows the brief as written

    def test_a_coding_task_starts_its_commands_in_the_project_folder(self):
        seen = []

        async def run(prompt, options, on_event):
            seen.append((prompt.split("\n")[0], options.cwd))
            before_tool = options.hooks["PreToolUse"][0].hooks[0]
            up = await before_tool({"tool_name": "Read", "tool_input": {"file_path": "../AGENTS.md"}}, None, None)
            allowed = await options.can_use_tool("Read", {"file_path": "../AGENTS.md"}, None)
            reads_up.append((up, allowed.behavior))
            return SimpleNamespace(result="ok", total_cost_usd=0)

        reads_up = []
        with tempfile.TemporaryDirectory() as root, mock.patch("town.WORKSPACE", Path(root)):
            self.delegate({**JOB, "project": "Photo renamer", "coding": True}, run)
            folder = Path(root) / project_path("Photo renamer")
            self.assertTrue(folder.is_dir())
            self.assertEqual(reads_up[0], ({}, "allow"))  # from the project folder, AGENTS.md is one up and inside
            self.delegate({**JOB, "project": "Photo renamer", "coding": False}, run)
            self.delegate({**JOB, "specialist": "researcher", "coding": True}, run)  # only the carpenter has files
        self.assertEqual([cwd for _, cwd in seen], [folder, Path(root), Path(root)])
        self.assertTrue(seen[0][0].endswith("Commands start in your project folder, as this is a coding project."))

    def test_only_a_delegate_tool_that_reaches_the_carpenter_offers_coding(self):
        schemas = []
        with mock.patch("town.tool", lambda name, about, schema: schemas.append(schema) or (lambda handle: handle)):
            with mock.patch("town.create_sdk_mcp_server"):
                town.delegation(SPECIALISTS, None)
                town.delegation(("researcher",), None)
        self.assertEqual(["coding" in s["properties"] for s in schemas], [True, False])

    def test_each_project_gets_one_safe_folder_name(self):
        self.assertEqual(project_path("Garden plans"), project_path("Garden plans"))  # the same every time
        self.assertRegex(project_path("Garden plans"), r"^garden-plans-[0-9a-f]{6}$")
        self.assertRegex(project_path("Café / Bakery!!"), r"^caf-bakery-[0-9a-f]{6}$")
        self.assertRegex(project_path("Con"), r"^con-[0-9a-f]{6}$")  # Windows cannot make a folder called con
        self.assertRegex(project_path("庭園"), r"^project-[0-9a-f]{6}$")
        self.assertEqual(len(project_path("x" * 100)), 40 + 7)
        alike = ["Garden plans", "Garden plans!", "garden plans", "Garden-plans", "庭園", "花", "x" * 60 + "a", "x" * 60 + "b"]
        self.assertEqual(len({project_path(name).lower() for name in alike}), len(alike))  # Windows ignores case

    def test_a_project_keeps_one_folder_however_its_name_is_padded(self):
        briefs = []

        async def run(prompt, options, on_event):
            briefs.append(prompt.split("\n")[0])
            return SimpleNamespace(result="ok", total_cost_usd=0)

        self.delegate({**JOB, "project": "Garden "}, run)
        self.delegate({**JOB, "project": "Garden"}, run)
        self.assertEqual(briefs[0], briefs[1])
        self.assertEqual(self.store.projects(), ["Garden"])

    def test_a_busy_specialist_takes_no_second_task(self):
        self.store.start_task("First", "carpenter", "Busy")
        reply = self.delegate(JOB, succeeds)
        self.assertTrue(reply["is_error"])
        self.assertIn("busy", reply["content"][0]["text"])
        self.assertEqual(len(self.store.tasks()), 1)
        self.assertFalse(self.delegate({**JOB, "specialist": "researcher"}, succeeds)["is_error"])

    def test_a_side_message_forks_the_chat_and_the_next_one_hears_it(self):
        seen = []

        async def answers(prompt, options, on_event=None, on_session=None):
            seen.append((prompt, options.resume, options.fork_session))
            on_session("fork" if options.fork_session else "kept")
            return SimpleNamespace(result="sure", total_cost_usd=0)

        self.store.save_session(ORCHESTRATOR, "kept")
        with mock.patch("town.run_agent", answers):
            asyncio.run(ask(self.store, "on the side", side=True))
            asyncio.run(ask(self.store, "next", missed=[("on the side", "sure")]))
        self.assertEqual(seen[0], ("on the side", "kept", True))
        self.assertIn("<user>on the side</user>\n<you>sure</you>", seen[1][0])
        self.assertTrue(seen[1][0].endswith("next"))
        self.assertEqual(self.store.session(ORCHESTRATOR), "kept")  # the fork's own session is never kept
        self.assertEqual([e["body"] for e in self.store.chat()], ["on the side", "sure", "next", "sure"])

    def test_the_orchestrator_reads_attachments_but_only_inside_the_workspace(self):
        options = orchestrator_options(self.store, None)
        self.assertEqual((options.tools, options.allowed_tools), (["Read"], [DELEGATE, "Read"]))
        check = options.hooks["PreToolUse"][0].hooks[0]
        inside = asyncio.run(check({"tool_name": "Read", "tool_input": {"file_path": "uploads/a.png"}}, None, None))
        outside = asyncio.run(check({"tool_name": "Read", "tool_input": {"file_path": str(ROOT / "town.py")}}, None, None))
        self.assertEqual(inside, {})
        self.assertEqual(outside["hookSpecificOutput"]["permissionDecision"], "deny")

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

    def test_librarian_passes_on_what_she_cannot_answer(self):
        handles, briefs, replies = [], [], []

        async def run(prompt, options, on_event):
            briefs.append(prompt)
            if len(briefs) > 1:
                return SimpleNamespace(result="Anton won", total_cost_usd=0.2)
            for name in ("carpenter", "researcher", "researcher"):  # not allowed, passed on, too late
                next_job = {"specialist": name, "title": "Find the winner", "brief": "Who won? I think Anton."}
                replies.append((await handles[0](next_job))["is_error"])
            self.assertEqual([t["status"] for t in self.store.tasks()], ["working"])
            return SimpleNamespace(result="Passed on.", total_cost_usd=0.01)

        with mock.patch("town.delegation", side_effect=lambda helpers, handle: handles.append(handle)):
            reply = self.delegate({"specialist": "librarian", "title": "Winner", "brief": "Who won?"}, run)
        self.assertEqual(replies, [True, False, True])
        self.assertEqual(briefs, ["Who won?", "Who won? I think Anton."])
        self.assertIn("done by the researcher.\n<report>\nAnton won", reply["content"][0]["text"])
        self.assertEqual(
            [(t["asker"], t["specialist"], t["status"], t["result"]) for t in self.store.tasks()],
            [
                ("orchestrator", "librarian", "done", "Passed on to researcher: Find the winner"),
                ("librarian", "researcher", "done", "Anton won"),
            ],
        )

    def test_only_the_librarian_can_pass_work_on(self):
        for name, tools in (("librarian", [DELEGATE]), ("researcher", ["WebSearch", "WebFetch"]), ("carpenter", [])):
            options = specialist_options(SPECIALISTS[name], None, None)
            self.assertEqual((options.allowed_tools, bool(options.mcp_servers)), (tools, name == "librarian"))
        self.assertEqual(SPECIALISTS["librarian"].tools, [])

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
