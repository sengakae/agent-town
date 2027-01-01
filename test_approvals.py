"""Offline checks for the approval queue."""
import asyncio
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from approvals import describe_change, describe_command, keep_inside, review, visible, workspace_file
from processes import below
from store import Store, claim_town


class ApprovalTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.workspace = Path(folder.name) / "workspace"
        self.workspace.mkdir()
        self.store = Store(":memory:")
        self.addCleanup(self.store.close)
        self.task_id = self.store.start_task("Write a note", "carpenter", "Write note.txt")

    def review(self, tool_name, tool_input, answer=None):
        def on_waiting(approval):
            if answer:
                self.assertTrue(self.store.settle_approval(approval["id"], answer))

        return asyncio.run(review(self.store, self.task_id, self.workspace, tool_name, tool_input, on_waiting))

    def kinds(self):
        return [event["kind"] for event in self.store.events(self.task_id)]

    def test_answer_decides_and_is_logged(self):
        for answer, behavior in (("approved", "allow"), ("denied", "deny")):
            result = self.review("Write", {"file_path": "note.txt", "content": "hi"}, answer)
            self.assertEqual(result.behavior, behavior)
        self.assertEqual(self.kinds(), ["delegated", "asked", "approved", "asked", "denied"])

    def test_approve_all_covers_one_task_only_and_never_what_is_refused(self):
        other = self.store.start_task("Another", "carpenter", "Other work")
        waiting = self.store.request_approval(self.task_id, "Create a.txt", "+a")
        self.store.trust_task(self.task_id)
        self.assertEqual(self.store.approval(waiting)["status"], "approved")  # what already waited goes too
        self.assertEqual(self.review("Write", {"file_path": "b.txt", "content": "b"}).behavior, "allow")
        self.assertEqual(self.review("Write", {"file_path": "../out.txt", "content": "x"}).behavior, "deny")
        self.assertEqual(self.kinds()[-1], "approved")
        self.assertFalse(self.store.trusted(other))
        self.store.finish_task(self.task_id, "done", "ok")
        self.assertFalse(self.store.trusted(self.task_id))  # finished tasks trust nothing
        self.store.trust_task(self.task_id)
        self.assertFalse(self.store.trusted(self.task_id))

    def test_only_workspace_file_changes_can_be_approved(self):
        outside = str(self.workspace.parent / "escape.txt")
        for tool_name, path in (
            ("Write", outside), ("Write", "../escape.txt"), ("Edit", ""), ("Read", outside), ("PowerShell", "note.txt"),
        ):
            result = self.review(tool_name, {"file_path": path, "content": "x"})
            self.assertEqual(result.behavior, "deny", (tool_name, path))
        self.assertEqual(self.store.pending_approvals(), [])
        self.assertIsNotNone(workspace_file(self.workspace, "sub/note.txt"))

    def test_reads_anywhere_in_the_workspace_need_no_approval(self):
        outside = str(self.workspace.parent / "secret.txt")
        for name, args, behavior in (
            ("Read", {"file_path": str(self.workspace / "AGENTS.md")}, "allow"),  # from a project folder, one up
            ("Grep", {"pattern": "x", "path": str(self.workspace / "sub")}, "allow"),
            ("Glob", {"pattern": "**/*.md"}, "allow"),
            ("Read", {"file_path": outside}, "deny"),
            ("Grep", {"pattern": "x", "path": ".."}, "deny"),
            ("Glob", {"pattern": "../*"}, "deny"),
        ):
            self.assertEqual(self.review(name, args).behavior, behavior, (name, args))
        self.assertEqual(self.store.pending_approvals(), [])
        self.assertEqual(self.kinds(), ["delegated"])

    def test_relative_paths_are_read_from_where_the_agent_starts(self):
        start = self.workspace / "proj"
        start.mkdir()
        (self.workspace / "AGENTS.md").write_text("proj/\n")
        before_tool = keep_inside(self.workspace, start)["PreToolUse"][0].hooks[0]

        def hook(name, **args):
            result = asyncio.run(before_tool({"tool_name": name, "tool_input": args}, None, None))
            return result.get("hookSpecificOutput", {}).get("permissionDecision")

        def check(name, args, answer=None):
            def on_waiting(approval):
                self.store.settle_approval(approval["id"], answer)

            return asyncio.run(review(self.store, self.task_id, self.workspace, name, args, on_waiting, start))

        self.assertIsNone(hook("Read", file_path="../AGENTS.md"))
        self.assertEqual(check("Read", {"file_path": "../AGENTS.md"}).behavior, "allow")
        self.assertEqual(hook("Read", file_path="../../secret.txt"), "deny")  # inside from the workspace, not from here
        self.assertEqual(check("Grep", {"pattern": "x", "path": "../.."}).behavior, "deny")
        self.assertEqual(hook("Glob", pattern="../../*"), "deny")
        self.assertEqual(hook("Write", file_path="x.py"), "ask")
        self.assertEqual(check("Write", {"file_path": "x.py", "content": "x"}, "approved").behavior, "allow")
        self.assertEqual(self.store.events(self.task_id)[-1]["body"], "Create proj/x.py")  # the file it will really make
        self.assertEqual(hook("Write", file_path="."), "deny")  # a folder, not a file

    def test_a_link_in_the_start_folder_is_followed_from_there(self):
        start = self.workspace / "proj"
        start.mkdir()
        secret = self.workspace.parent / "secret.txt"
        secret.write_text("private")
        try:
            (start / "link").symlink_to(secret)
        except OSError:
            self.skipTest("this account cannot make symbolic links")
        before_tool = keep_inside(self.workspace, start)["PreToolUse"][0].hooks[0]
        result = asyncio.run(before_tool({"tool_name": "Read", "tool_input": {"file_path": "link"}}, None, None))
        self.assertEqual(result["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_hook_keeps_every_file_tool_inside(self):
        before_tool = keep_inside(self.workspace)["PreToolUse"][0].hooks[0]

        def decide(name, **args):
            result = asyncio.run(before_tool({"tool_name": name, "tool_input": args}, None, None))
            return result.get("hookSpecificOutput", {}).get("permissionDecision")

        outside = str(self.workspace.parent / "secret.txt")
        self.assertEqual(decide("Write", file_path="note.txt"), "ask")
        self.assertEqual(decide("Edit", file_path=outside), "deny")
        self.assertEqual(decide("Write", file_path="bad\0name"), "deny")
        self.assertEqual(decide("Read", file_path=outside), "deny")
        self.assertEqual(decide("Grep", pattern="x", path=".."), "deny")
        self.assertEqual(decide("Glob", pattern="../*"), "deny")
        self.assertEqual(decide("Glob", pattern=str(self.workspace.parent / "**")), "deny")
        self.assertEqual(decide("Bash", command="ls"), "ask")
        self.assertEqual(decide("Bash", command="ls", run_in_background=True), "deny")
        for name, args in (
            ("Read", {"file_path": "note.txt"}), ("Grep", {"pattern": "../x"}), ("Glob", {"pattern": "**/*.txt"}),
            ("WebFetch", {"url": "https://example.com"}),
        ):
            self.assertIsNone(decide(name, **args), name)

    def test_command_waits_and_is_shown_whole(self):
        self.assertEqual(self.review("Bash", {"command": "python a.py"}, "approved").behavior, "allow")
        self.assertEqual(self.review("Bash", {"command": "python a.py"}, "denied").behavior, "deny")
        self.assertEqual(self.review("Bash", {"command": "x", "run_in_background": True}).behavior, "deny")
        summary, preview = describe_command("echo hi\n" + "x" * 500 + "\rrm")
        self.assertEqual(summary, "Run: echo hi…")
        self.assertIn("$ echo hi\n> " + "x" * 500 + "\\u000drm", preview)
        self.assertIn("Lines: 2.", preview)
        self.assertIn("Warning", preview)
        self.assertIn("p\\u0430ypal.com", describe_command("curl p\u0430ypal.com")[1])
        self.assertNotIn("Warning", describe_command("echo \\u00e9")[1])

    def test_stopping_ends_commands_but_not_the_town(self):
        script = (
            "import subprocess, sys; from processes import end_children, end_children_with_me; end_children_with_me();"
            "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)']);"
            "end_children(); p.wait(timeout=5); print('town still here')"
        )
        run = subprocess.run(
            [sys.executable, "-c", script], capture_output=True, text=True, timeout=15, cwd=Path(__file__).parent
        )
        self.assertEqual(run.stdout.strip(), "town still here", run.stderr)

    def test_commands_end_when_the_town_is_killed(self):
        town = subprocess.Popen(
            [sys.executable, "-c",
             "import subprocess, sys, time; from processes import end_children_with_me; end_children_with_me();"
             "subprocess.Popen([sys.executable, '-c', 'import time; print(1, flush=True); time.sleep(30)']); time.sleep(30)"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, cwd=Path(__file__).parent,
        )
        town.stdout.readline()  # the command is running
        town.kill()
        town.communicate(timeout=10)  # only returns once the command has let go of the pipe too

    @unittest.skipIf(sys.platform == "win32", "a Windows job needs no notes")
    def test_a_command_is_found_after_its_agent_has_ended(self):
        agent = "import subprocess, sys; subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'], start_new_session=True); input()"
        script = (
            "import subprocess, sys, time; from processes import end_children, end_children_with_me, note_children;"
            f"end_children_with_me(); agent = subprocess.Popen([sys.executable, '-c', {agent!r}], stdin=subprocess.PIPE);"
            "time.sleep(1); note_children(); agent.kill(); agent.wait(); end_children()"
        )
        # Returns only once the command has let go of the output too, so it times out if one was missed.
        run = subprocess.run(
            [sys.executable, "-c", script], capture_output=True, text=True, timeout=15, cwd=Path(__file__).parent
        )
        self.assertEqual(run.returncode, 0, run.stderr)

    def test_only_the_towns_own_processes_are_below_it(self):
        listing = "\n".join(
            [
                "  1   0   1 Ss   Mon Dec 21 09:00:00 2026",
                " 10   1  10 S    Mon Dec 21 10:00:00 2026",  # the town
                " 11  10  10 S    Mon Dec 21 10:00:01 2026",  # its agent
                " 12  11  12 S+   Mon Dec 21 10:00:02 2026",  # the agent's command, in a group of its own
                " 13  10  10 Z    Mon Dec 21 10:00:03 2026",  # already ended
                " 14   1  14 S    Mon Dec 21 10:00:04 2026",  # a command seen before that has lost its agent
                " 15  14  14 S    Mon Dec 21 10:00:05 2026",  # and what it started
                " 16   1  16 S    Mon Dec 21 11:00:00 2026",  # somebody else's, on a pid the town once had
                " 17   1  17 S    Mon Dec 21 10:00:06 2026",  # somebody else's
                " 18   1  10 S    Mon Dec 21 10:00:09 2026",  # never seen, but in the town's group
            ]
        )
        seen = {14: "Mon Dec 21 10:00:04 2026", 16: "Mon Dec 21 10:00:07 2026", 99: "Mon Dec 21 10:00:08 2026"}
        self.assertEqual(sorted(below(10, listing, seen)), [11, 12, 14, 15, 18])

    def test_first_answer_wins(self):
        approval_id = self.store.request_approval(self.task_id, "Create note.txt", "+hi")
        self.assertTrue(self.store.settle_approval(approval_id, "denied"))
        self.assertFalse(self.store.settle_approval(approval_id, "approved"))
        self.assertEqual(self.store.approval(approval_id)["status"], "denied")

    def test_stopping_while_waiting_expires_the_request(self):
        async def stop_early():
            waiting = asyncio.create_task(
                review(self.store, self.task_id, self.workspace, "Write",
                       {"file_path": "note.txt", "content": "hi"}, lambda approval: None)
            )
            await asyncio.sleep(0.05)
            waiting.cancel()
            await asyncio.gather(waiting, return_exceptions=True)

        asyncio.run(stop_early())
        self.assertEqual(self.store.pending_approvals(), [])
        self.assertEqual(self.kinds()[-1], "expired")

    def test_preview_says_what_will_change(self):
        target = self.workspace.resolve() / "note.txt"
        write = {"content": "new\n"}
        self.assertEqual(describe_change(self.workspace, target, "Write", write)[0], "Create note.txt")
        target.write_text("old\n", encoding="utf-8")
        summary, preview = describe_change(self.workspace, target, "Write", write)
        self.assertEqual(summary, "Overwrite note.txt")
        self.assertIn("-old\n+new", preview)
        self.assertEqual(visible("a\u202eb\x1b"), "a\\u202eb\\u001b")

    def test_edit_preview_shows_every_affected_line(self):
        target = self.workspace.resolve() / "code.py"
        target.write_bytes(b"a = 1  # note\r\nb = 1\r\n")

        def preview(old, new, **options):
            edit = {"old_string": old, "new_string": new, **options}
            return describe_change(self.workspace, target, "Edit", edit)[1]

        everywhere = preview("1", "100", replace_all=True)
        self.assertIn("+a = 100  # note", everywhere)
        self.assertIn("+b = 100", everywhere)
        self.assertIn("+a = 1  # noteb = 1", preview("# note\n", "# note"))
        self.assertIn("\\u2028evil", preview("b = 1", "b = 1\u2028evil"))

    def test_approval_is_void_if_the_file_changed_meanwhile(self):
        target = self.workspace / "note.txt"

        def on_waiting(approval):
            target.write_text("written meanwhile", encoding="utf-8")
            self.store.settle_approval(approval["id"], "approved")

        change = {"file_path": "note.txt", "content": "hi"}
        result = asyncio.run(review(self.store, self.task_id, self.workspace, "Write", change, on_waiting))
        self.assertEqual(result.behavior, "deny")

    def test_restart_closes_what_a_crash_left_open(self):
        self.store.request_approval(self.task_id, "Create note.txt", "+hi")
        self.store.log("user", "message", "hello")
        self.store.fail_interrupted()
        self.assertEqual(self.store.pending_approvals(), [])
        self.assertEqual(self.store.task(self.task_id)["status"], "failed")
        self.assertEqual(self.store.chat()[-1]["kind"], "failed")

    def test_only_one_process_can_run_the_town(self):
        path = self.workspace / "town.lock"
        lock = claim_town(path)
        with self.assertRaises(RuntimeError):
            claim_town(path)
        lock.close()
        claim_town(path).close()


if __name__ == "__main__":
    unittest.main()
