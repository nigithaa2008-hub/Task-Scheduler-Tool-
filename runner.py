"""Running commands and the main scheduler loop."""
import logging
import os
import signal
import subprocess
import time
from datetime import datetime

MAX_OUTPUT = 4000  # characters kept per run
log = logging.getLogger("scheduler")


def _kill_tree(process):
    """Stop the shell and everything it started."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True)
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def execute(command, timeout):
    """Run a shell command. Return (exit_code, output); exit_code None = timeout."""
    process = subprocess.Popen(
        command, shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, errors="replace", start_new_session=True,
    )
    try:
        output, _ = process.communicate(timeout=timeout)
        return process.returncode, output[-MAX_OUTPUT:]
    except subprocess.TimeoutExpired:
        _kill_tree(process)
        output, _ = process.communicate()
        return None, (output + f"\n[timed out after {timeout}s]")[-MAX_OUTPUT:]
    except BaseException:
        _kill_tree(process)
        raise


def run_task(store, task):
    started = datetime.now()
    log.info("Running #%s %s", task["id"], task["name"])
    code, output = execute(task["command"], task["timeout"])
    store.record_run(task["id"], started, datetime.now(), code, output)
    log.info("Finished #%s: %s", task["id"], "TIMEOUT" if code is None else f"exit {code}")
    return code, output


def run_pending(store):
    """Run everything due now, one task at a time. Return how many ran."""
    now = datetime.now()
    count = 0
    while (task := store.claim_due(now)) is not None:
        run_task(store, task)
        count += 1
    return count


def run_forever(store, poll=1.0):
    log.info("Scheduler started. Press Ctrl+C to stop.")
    try:
        while True:
            run_pending(store)
            time.sleep(poll)
    except KeyboardInterrupt:
        log.info("Scheduler stopped.")
