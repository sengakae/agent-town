"""Task table and append-only event log, in one SQLite file."""
import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    specialist TEXT NOT NULL,
    brief TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('working', 'done', 'failed')),
    result TEXT,
    cost_usd REAL,
    talk TEXT,
    asker TEXT NOT NULL DEFAULT 'orchestrator',
    project TEXT NOT NULL DEFAULT 'General',
    trusted INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    finished_at TEXT
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY,
    task_id INTEGER REFERENCES tasks(id),
    actor TEXT NOT NULL,
    kind TEXT NOT NULL,
    body TEXT NOT NULL,
    at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS sessions (
    agent TEXT PRIMARY KEY,
    session_id TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS approvals (
    id INTEGER PRIMARY KEY,
    task_id INTEGER NOT NULL REFERENCES tasks(id),
    summary TEXT NOT NULL,
    preview TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'denied', 'expired')),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    decided_at TEXT
);
"""
CHAT_LIMIT = 200
DEFAULT_PROJECT = "General"


def claim_town(path: str | Path) -> sqlite3.Connection:
    """Let one process at a time run agents. Keep the result: the lock goes when it closes, even in a crash."""
    lock = sqlite3.connect(path, timeout=0, isolation_level=None)
    try:
        lock.execute("BEGIN EXCLUSIVE")
    except sqlite3.OperationalError as error:
        lock.close()
        raise RuntimeError("MomenTown is already running. Use its page, or stop it first.") from error
    return lock


class Store:
    def __init__(self, path: str | Path):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript(SCHEMA)
        columns = {column["name"] for column in self.db.execute("PRAGMA table_info(tasks)")}
        if "talk" not in columns:  # a database from before 0.4.0
            self.db.execute("ALTER TABLE tasks ADD COLUMN talk TEXT")
        if "asker" not in columns:  # from before 0.5.0
            self.db.execute("ALTER TABLE tasks ADD COLUMN asker TEXT NOT NULL DEFAULT 'orchestrator'")
        if "project" not in columns:  # from before 0.6.0
            self.db.execute(f"ALTER TABLE tasks ADD COLUMN project TEXT NOT NULL DEFAULT '{DEFAULT_PROJECT}'")
            self.db.execute("ALTER TABLE tasks ADD COLUMN trusted INTEGER NOT NULL DEFAULT 0")
        with self.db:  # the Builder became the Carpenter in 0.6.0
            self.db.execute("UPDATE tasks SET specialist = 'carpenter' WHERE specialist = 'builder'")
            self.db.execute("UPDATE tasks SET asker = 'carpenter' WHERE asker = 'builder'")
            self.db.execute("UPDATE events SET actor = 'carpenter' WHERE actor = 'builder'")

    def close(self) -> None:
        self.db.close()

    def log(self, actor: str, kind: str, body: str, task_id: int | None = None) -> None:
        with self.db:
            self._insert_event(actor, kind, body, task_id)

    def start_task(
        self,
        title: str,
        specialist: str,
        brief: str,
        talk: str | None = None,
        asker: str = "orchestrator",
        project: str = DEFAULT_PROJECT,
    ) -> int:
        """talk is what the villagers say about it on the map, as JSON."""
        with self.db:
            task_id = self.db.execute(
                "INSERT INTO tasks (title, specialist, brief, talk, asker, project, status)"
                " VALUES (?, ?, ?, ?, ?, ?, 'working')",
                (title, specialist, brief, talk, asker, project.strip() or DEFAULT_PROJECT),
            ).lastrowid
            self._insert_event(asker, "delegated", f"Passed to {specialist}: {title}", task_id)
        return task_id

    def finish_task(self, task_id: int, status: str, result: str, cost_usd: float | None = None) -> None:
        with self.db:
            row = self.db.execute(
                "UPDATE tasks SET status = ?, result = ?, cost_usd = ?, finished_at = datetime('now')"
                " WHERE id = ? AND status = 'working' RETURNING specialist",
                (status, result, cost_usd, task_id),
            ).fetchone()
            if row is None:
                raise ValueError(f"task {task_id} is not in progress")
            self._insert_event(row["specialist"], status, result, task_id)

    def delete_task(self, task_id: int) -> bool:
        """Remove a finished task and its history for good. Returns False if there is no such finished task."""
        return self.delete_tasks([task_id]) == 1

    def delete_tasks(self, task_ids: list[int]) -> int:
        """Remove these finished tasks and their history for good, all in one go. Returns how many went."""
        marks = ", ".join("?" * len(task_ids)) or "NULL"
        finished = f"SELECT id FROM tasks WHERE id IN ({marks}) AND status != 'working'"
        with self.db:
            for table in ("events", "approvals"):
                self.db.execute(f"DELETE FROM {table} WHERE task_id IN ({finished})", task_ids)
            return self.db.execute(f"DELETE FROM tasks WHERE id IN ({finished})", task_ids).rowcount

    def projects(self) -> list[str]:
        return [row[0] for row in self.db.execute("SELECT project FROM tasks GROUP BY project ORDER BY MIN(id)")]

    def trust_task(self, task_id: int) -> None:
        """Approve every later request of this one task, and those already waiting. Never any other task."""
        with self.db:
            self.db.execute("UPDATE tasks SET trusted = 1 WHERE id = ? AND status = 'working'", (task_id,))
        for approval in self.pending_approvals():
            if approval["task_id"] == task_id:
                self.settle_approval(approval["id"], "approved")

    def trusted(self, task_id: int) -> bool:
        row = self.task(task_id)
        return bool(row and row["trusted"] and row["status"] == "working")

    def tasks(self) -> list[sqlite3.Row]:
        return self.db.execute("SELECT * FROM tasks ORDER BY id").fetchall()

    def task(self, task_id: int) -> sqlite3.Row | None:
        return self.db.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()

    def events(self, task_id: int) -> list[sqlite3.Row]:
        return self.db.execute("SELECT * FROM events WHERE task_id = ? ORDER BY id", (task_id,)).fetchall()

    def chat(self) -> list[sqlite3.Row]:
        """The current chat, oldest first."""
        rows = self.db.execute(
            "SELECT * FROM events WHERE task_id IS NULL AND id >"
            " (SELECT COALESCE(MAX(id), 0) FROM events WHERE task_id IS NULL AND kind = 'new_chat')"
            " ORDER BY id DESC LIMIT ?",
            (CHAT_LIMIT,),
        ).fetchall()
        return rows[::-1]

    def linked_texts(self) -> list[str]:
        """What the page draws links in: the current chat and each finished task's result."""
        done = self.db.execute("SELECT body FROM events WHERE kind = 'done' AND task_id IS NOT NULL").fetchall()
        return [row["body"] for row in (*self.chat(), *done)]

    def request_approval(self, task_id: int, summary: str, preview: str) -> int:
        with self.db:
            approval_id = self.db.execute(
                "INSERT INTO approvals (task_id, summary, preview) VALUES (?, ?, ?)", (task_id, summary, preview)
            ).lastrowid
            self._insert_event(self.task(task_id)["specialist"], "asked", summary, task_id)
        return approval_id

    def settle_approval(self, approval_id: int, status: str, actor: str = "user") -> bool:
        """Record an answer. Returns False if it was already settled, so the first answer wins."""
        with self.db:
            row = self.db.execute(
                "UPDATE approvals SET status = ?, decided_at = datetime('now')"
                " WHERE id = ? AND status = 'pending' RETURNING task_id, summary",
                (status, approval_id),
            ).fetchone()
            if row is None:
                return False
            self._insert_event(actor, status, row["summary"], row["task_id"])
        return True

    def approval(self, approval_id: int) -> sqlite3.Row:
        return self.db.execute("SELECT * FROM approvals WHERE id = ?", (approval_id,)).fetchone()

    def pending_approvals(self) -> list[sqlite3.Row]:
        return self.db.execute(
            "SELECT approvals.*, tasks.title AS task_title, tasks.specialist FROM approvals"
            " JOIN tasks ON tasks.id = task_id WHERE approvals.status = 'pending' ORDER BY approvals.id"
        ).fetchall()

    def fail_interrupted(self) -> None:
        """Close whatever a crashed process left open. Only call this while holding the town lock."""
        for approval in self.pending_approvals():
            self.settle_approval(approval["id"], "expired", "orchestrator")
        for task in self.tasks():
            if task["status"] == "working":
                self.finish_task(task["id"], "failed", "Interrupted: the town stopped before this finished")
        chat = self.chat()
        if chat and chat[-1]["actor"] == "user":
            self.log("orchestrator", "failed", "Interrupted: the town stopped before this was answered")

    def session(self, agent: str) -> str | None:
        row = self.db.execute("SELECT session_id FROM sessions WHERE agent = ?", (agent,)).fetchone()
        return row["session_id"] if row else None

    def save_session(self, agent: str, session_id: str) -> None:
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO sessions VALUES (?, ?)", (agent, session_id))

    def forget_session(self, agent: str) -> None:
        with self.db:
            self.db.execute("DELETE FROM sessions WHERE agent = ?", (agent,))

    def _insert_event(self, actor: str, kind: str, body: str, task_id: int | None) -> None:
        self.db.execute(
            "INSERT INTO events (task_id, actor, kind, body) VALUES (?, ?, ?, ?)",
            (task_id, actor, kind, body),
        )
