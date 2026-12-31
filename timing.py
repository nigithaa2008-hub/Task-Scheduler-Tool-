"""Schedule parsing and next-run calculation.

Three schedule kinds:
    once      "YYYY-MM-DD HH:MM"
    interval  "30s", "5m", "2h", "1d"
    daily     "HH:MM"
All times are the computer's local time.
"""
import re
from datetime import datetime, timedelta

KINDS = ("once", "interval", "daily")
_UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400}


def parse_interval(spec):
    match = re.fullmatch(r"(\d+)([smhd])", spec.strip().lower())
    if not match or int(match.group(1)) == 0:
        raise ValueError(f"Bad interval '{spec}'. Use e.g. 30s, 5m, 2h, 1d.")
    return timedelta(seconds=int(match.group(1)) * _UNITS[match.group(2)])


def next_run(kind, spec, now):
    """Return the next run time after `now`, or None if there is none."""
    if kind == "once":
        when = datetime.strptime(spec, "%Y-%m-%d %H:%M")
        return when if when > now else None
    if kind == "interval":
        return now + parse_interval(spec)
    if kind == "daily":
        t = datetime.strptime(spec, "%H:%M")
        when = now.replace(hour=t.hour, minute=t.minute, second=0, microsecond=0)
        return when if when > now else when + timedelta(days=1)
    raise ValueError(f"Unknown schedule kind '{kind}'.")
