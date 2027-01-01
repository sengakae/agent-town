"""Hold each file change and command until the user answers."""
import asyncio
import difflib
from pathlib import Path

from claude_agent_sdk import HookMatcher, PermissionResultAllow, PermissionResultDeny

from store import Store

POLL_SECONDS = 0.3
CHANGES = ("Write", "Edit")
READS = ("Read", "Glob", "Grep")
COMMAND = "Bash"
SUMMARY_CHARS = 80
REFUSED = "Refused: file tools only work inside the workspace, and commands cannot run in the background."
DECLINED = "The user declined this. Do not retry it or work around it. Finish, and report that it was declined."

STALE = "The file changed while this waited, so the approval no longer matches. Read it again, then ask again."


async def review(
    store: Store, task_id: int, workspace: Path, tool_name: str, tool_input: dict, on_waiting, start: Path | None = None
):
    """Queue one tool call and wait for the answer, however long it takes.

    start is the folder the agent works in, which its relative paths are read from; it defaults to the workspace.
    """
    if tool_name in READS:  # Claude Code asks about reads outside the folder it started in, such as ../AGENTS.md
        inside = _resolve_inside(workspace, _place(tool_name, tool_input), start)
        return PermissionResultAllow() if inside else PermissionResultDeny(message=REFUSED)
    request = describe(workspace, tool_name, tool_input, start)
    if request is None:
        return PermissionResultDeny(message=REFUSED)
    if store.trusted(task_id):  # the user chose "Approve all" for this task; still logged, still kept inside
        store.log("user", "approved", f"{request[0]} (approved with all of this task)", task_id)
        return PermissionResultAllow()
    approval_id = store.request_approval(task_id, *request)
    try:
        on_waiting(store.approval(approval_id))
        while (status := store.approval(approval_id)["status"]) == "pending":
            await asyncio.sleep(POLL_SECONDS)
    finally:
        store.settle_approval(approval_id, "expired", "orchestrator")  # does nothing once answered
    if status != "approved":
        return PermissionResultDeny(message=DECLINED)
    if describe(workspace, tool_name, tool_input, start) != request:
        return PermissionResultDeny(message=STALE)
    return PermissionResultAllow()


def keep_inside(workspace: Path, start: Path | None = None) -> dict:
    """A hook for every tool call. can_use_tool alone is not enough: Claude Code lets some paths through unasked.

    start is the folder the agent works in, which its relative paths are read from; it defaults to the workspace.
    """

    async def before_tool(call, _tool_use_id, _context):
        name, args = call["tool_name"], call["tool_input"]
        if name == COMMAND:
            decision = "deny" if args.get("run_in_background") else "ask"
        elif name in CHANGES:
            decision = "ask" if workspace_file(workspace, args.get("file_path", ""), start) else "deny"
        else:
            decision = None if _resolve_inside(workspace, _place(name, args), start) else "deny"
        if decision is None:
            return {}
        reason = REFUSED if decision == "deny" else "This needs the user's approval."
        return {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": decision,
                "permissionDecisionReason": reason,
            }
        }

    return {"PreToolUse": [HookMatcher(hooks=[before_tool])]}


def _place(name: str, args: dict) -> Path:
    """Where a tool other than a change or a command looks."""
    place = Path(args.get("file_path") or args.get("path") or "")
    return place / args.get("pattern", "") if name == "Glob" else place


def workspace_file(workspace: Path, file_path: str, start: Path | None = None) -> Path | None:
    """The real path of a file in the workspace, or None if it is anywhere else or is a folder."""
    target = _resolve_inside(workspace, file_path, start)
    return None if target is None or target.is_dir() else target


def _resolve_inside(workspace: Path, path: str | Path, start: Path | None = None) -> Path | None:
    """The real path, with a relative one read from start as the agent reads it, if it is inside the workspace."""
    root = workspace.resolve()
    if "\0" in str(path):
        return None  # no real file has one, and Python 3.13 on Windows stops following links when it meets one
    try:
        target = ((start or workspace).resolve() / path).resolve()  # follows links and ..
    except (OSError, ValueError):
        return None
    return target if target.is_relative_to(root) else None


def describe(workspace: Path, tool_name: str, tool_input: dict, start: Path | None = None) -> tuple[str, str] | None:
    """The summary and preview to approve, or None for something the user must not even be asked."""
    if tool_name == COMMAND:
        return None if tool_input.get("run_in_background") else describe_command(tool_input["command"])
    target = workspace_file(workspace, tool_input.get("file_path", ""), start)
    if tool_name not in CHANGES or target is None:
        return None
    return describe_change(workspace, target, tool_name, tool_input)


def describe_command(command: str) -> tuple[str, str]:
    raw = command.split("\n")
    # Only plain ASCII is shown as itself: lookalike letters could pass off one web address as another.
    lines = [visible(line, lambda c: c.isascii() and c.isprintable()) for line in raw]
    cut = len(lines) > 1 or len(lines[0]) > SUMMARY_CHARS
    summary = f"Run: {lines[0][:SUMMARY_CHARS]}{'…' if cut else ''}"
    notes = [
        "Starts in the Carpenter's folder, but can reach anything your account can.",
        f"Lines: {len(lines)}. Characters: {len(command)}.",
    ]
    if lines != raw:
        notes.append("Warning: hidden or non-ASCII characters are shown as codes like \\u00e9.")
    return summary, "\n".join([*notes, "$ " + "\n> ".join(lines)])


def describe_change(workspace: Path, target: Path, tool_name: str, tool_input: dict) -> tuple[str, str]:
    name = visible(target.relative_to(workspace.resolve()).as_posix())
    exists = target.is_file()
    before = _lf(target.read_bytes().decode("utf-8", errors="replace")) if exists else ""
    if tool_name == "Edit":
        old, new = _lf(tool_input["old_string"]), _lf(tool_input["new_string"])
        verb = "Edit"
        if old in before:
            after = before.replace(old, new, -1 if tool_input.get("replace_all") else 1)
        else:  # the tool will most likely refuse this one; show the text it was given
            verb, before, after = "Edit (text not found in the file)", old, new
    else:
        after = _lf(tool_input["content"])
        verb = "Overwrite" if exists else "Create"
    # Split on \n only: other separators must reach visible() instead of passing for real line breaks.
    diff = list(difflib.unified_diff(before.split("\n"), after.split("\n"), lineterm=""))[2:]
    preview = "\n".join(visible(line) for line in diff) or "No visible change: only line endings differ, or it is empty."
    return f"{verb} {name}", preview


def _lf(text: str) -> str:
    return text.replace("\r\n", "\n")


def visible(line: str, is_plain=str.isprintable) -> str:
    """Spell out hidden characters, so nothing can disguise what it does on the page or in a terminal."""
    return "".join(c if is_plain(c) or c == "\t" else f"\\u{ord(c):04x}" for c in line)
