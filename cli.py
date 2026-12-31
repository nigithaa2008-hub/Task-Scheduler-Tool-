"""Command-line interface: python cli.py <command> --help"""
import argparse
import logging
import sys

from db import TaskStore
from runner import run_forever, run_task
from timing import KINDS


def build_parser():
    parser = argparse.ArgumentParser(description="Task Scheduler Tool")
    parser.add_argument("--db", default="tasks.db", help="database file (default: tasks.db)")
    sub = parser.add_subparsers(dest="action", required=True)

    add = sub.add_parser("add", help="add a task")
    add.add_argument("name")
    add.add_argument("command", help="shell command, in quotes")
    add.add_argument("kind", choices=KINDS)
    add.add_argument("spec", help='"YYYY-MM-DD HH:MM", "5m" or "HH:MM"')
    add.add_argument("--timeout", type=int, default=300, help="seconds (default: 300)")

    sub.add_parser("list", help="list tasks")
    for name, text in (("remove", "delete a task"), ("enable", "resume a task"),
                       ("disable", "pause a task"), ("run", "run a task now")):
        sub.add_parser(name, help=text).add_argument("id", type=int)

    history = sub.add_parser("history", help="show past runs")
    history.add_argument("id", type=int, nargs="?")
    history.add_argument("--limit", type=int, default=10)

    sub.add_parser("start", help="start the scheduler")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    store = TaskStore(args.db)
    try:
        if args.action == "add":
            task_id = store.add(args.name, args.command, args.kind, args.spec, args.timeout)
            print(f"Added task #{task_id}.")
        elif args.action == "list":
            tasks = store.all()
            if not tasks:
                print("No tasks yet.")
            for t in tasks:
                state = "on" if t["enabled"] else "off"
                print(f"#{t['id']} [{state}] {t['name']} | {t['kind']} {t['spec']}"
                      f" | next: {t['next_run'] or '-'} | {t['command']}")
        elif args.action == "remove":
            store.remove(args.id)
            print("Removed.")
        elif args.action in ("enable", "disable"):
            store.set_enabled(args.id, args.action == "enable")
            print(f"Task {args.action}d.")
        elif args.action == "run":
            code, output = run_task(store, store.get(args.id))
            print(output, end="")
            return 0 if code == 0 else 1
        elif args.action == "history":
            runs = store.history(args.id, args.limit)
            if not runs:
                print("No runs yet.")
            for r in runs:
                result = "TIMEOUT" if r["exit_code"] is None else f"exit {r['exit_code']}"
                print(f"{r['started']}  task #{r['task_id']}  {result}")
                if r["output"].strip():
                    print("    " + r["output"].strip().replace("\n", "\n    "))
        elif args.action == "start":
            run_forever(store)
    except ValueError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    finally:
        store.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
