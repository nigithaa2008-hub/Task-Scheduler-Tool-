"""SQLite storage for tasks and run history."""
import sqlite3
from datetime import datetime

from timing import next_run

SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    name     TEXT NOT NULL,
    command  TEXT NOT NULL,
    kind     TEXT NOT NULL,
    spec     TEXT NOT NULL,
    timeout  INTEGER NOT NULL,
    enabled  INTEGER NOT NULL DEFAULT 1,
    next_run TEXT
);
CREATE TABLE IF NOT EXISTS runs (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id   INTEGER NOT NULL,
    started   TEXT NOT NULL,
    finished  TEXT NOT NULL,
    exit_code INTEGER,
    output    TEXT
);
"""


def _iso(moment):
    # Fixed width, so text comparison matches time order.
    return moment.isoformat(sep=" ", timespec="seconds") if moment else None


class TaskStore:
    def __init__(self, path="tasks.db"):
        self.conn = sqlite3.connect(path, timeout=10)
        self.conn.row_factory = sqlite3.Row
        with self.conn:
            self.conn.executescript(SCHEMA)

    def close(self):
        self.conn.close()

    def add(self, name, command, kind, spec, timeout=300, now=None):
        if not name.strip() or not command.strip():
            raise ValueError("Name and command cannot be empty.")
        if timeout <= 0:
            raise ValueError("Timeout must be greater than 0.")
        first = next_run(kind, spec, now or datetime.now())
        if first is None:
            raise ValueError("That time is already in the past.")
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO tasks (name, command, kind, spec, timeout, next_run)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (name, command, kind, spec, timeout, _iso(first)),
            )
        return cur.lastrowid

    def get(self, task_id):
        row = self.conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if row is None:
            raise ValueError(f"No task with id {task_id}.")
        return row

    def all(self):
        return self.conn.execute("SELECT * FROM tasks ORDER BY id").fetchall()

    def remove(self, task_id):
        self.get(task_id)
        with self.conn:
            self.conn.execute("DELETE FROM runs WHERE task_id = ?", (task_id,))
            self.conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))

    def set_enabled(self, task_id, enabled, now=None):
        task = self.get(task_id)
        upcoming = None
        if enabled:
            upcoming = next_run(task["kind"], task["spec"], now or datetime.now())
            if upcoming is None:
                raise ValueError("This one-time task is in the past. Add a new one.")
        with self.conn:
            self.conn.execute(
                "UPDATE tasks SET enabled = ?, next_run = ? WHERE id = ?",
                (int(enabled), _iso(upcoming), task_id),
            )

    def claim_due(self, now):
        """Return the earliest due task and move its schedule forward.

        The UPDATE only succeeds if next_run is unchanged, so two schedulers
        sharing one database cannot both run the same occurrence.
        """
        while True:
            task = self.conn.execute(
                "SELECT * FROM tasks WHERE enabled = 1 AND next_run <= ?"
                " ORDER BY next_run, id LIMIT 1",
                (_iso(now),),
            ).fetchone()
            if task is None:
                return None
            upcoming = None
            if task["kind"] != "once":
                upcoming = next_run(task["kind"], task["spec"], now)
            with self.conn:
                cur = self.conn.execute(
                    "UPDATE tasks SET next_run = ?, enabled = ?"
                    " WHERE id = ? AND enabled = 1 AND next_run = ?",
                    (_iso(upcoming), int(upcoming is not None), task["id"], task["next_run"]),
                )
            if cur.rowcount == 1:
                return task

    def record_run(self, task_id, started, finished, exit_code, output):
        with self.conn:
            self.conn.execute(
                "INSERT INTO runs (task_id, started, finished, exit_code, output)"
                " VALUES (?, ?, ?, ?, ?)",
                (task_id, _iso(started), _iso(finished), exit_code, output),
            )

    def history(self, task_id=None, limit=20):
        where, args = ("WHERE task_id = ?", [task_id]) if task_id is not None else ("", [])
        return self.conn.execute(
            f"SELECT * FROM runs {where} ORDER BY id DESC LIMIT ?", args + [limit]
        ).fetchall()
