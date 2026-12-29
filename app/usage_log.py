"""Times, tokens and a local log. No pictures, no typed text. It never leaves this PC."""
import json, pathlib, threading, time
from paths import DATA
FOLDER = DATA / "logs"
_lock = threading.Lock()
_counts = {"since": 0, "task": 0, "cache": 0, "start": 0}  # only since opening, never saved
listener = None  # gets the new usage after every request


def today():
    return time.strftime("%Y-%m-%d")


def write(kind, **data):
    FOLDER.mkdir(exist_ok=True)
    with _lock, open(FOLDER / f"{today()}.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"time": time.strftime("%H:%M:%S"), "kind": kind, **data}, ensure_ascii=False, default=str) + "\n")
    if kind == "claude":
        with _lock:
            n = data.get("new", 0) + data.get("output", 0); _counts["since"] += n; _counts["task"] += n; _counts["cache"] += data.get("cache", 0)
        if listener:
            listener(usage())


def new_task():
    with _lock:
        _counts["task"] = 0


def reset_counter():
    """The app is ready: count from now on. What starting used stays visible in the tooltip."""
    with _lock:
        _counts.update(start=_counts["since"], since=0, task=0, cache=0)


def usage():
    """Tokens since opening the app, since the last task, reused, and for starting."""
    with _lock:
        return dict(_counts)


def tokens_today(fields=("new", "output")):
    p = FOLDER / f"{today()}.jsonl"; n = 0
    if p.exists():
        for z in p.read_text(encoding="utf-8").splitlines():
            try:
                d = json.loads(z)
            except ValueError:
                continue
            if d.get("kind") == "claude":
                n += sum(d.get(x, 0) for x in fields)
    return n


class Stopwatch:
    """Points in time of a task, relative to the end of speaking."""

    def __init__(self, start=None):
        self.t0 = start or time.perf_counter(); self.p = {}

    def lap(self, name, t=None):
        self.p.setdefault(name, round((t or time.perf_counter()) - self.t0, 3))
