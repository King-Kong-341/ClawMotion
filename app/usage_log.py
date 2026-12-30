"""Times, tokens and a local log. No pictures, no typed text. It never leaves this PC."""
import json, pathlib, threading, time
from paths import DATA
FOLDER = DATA / "logs"
_lock = threading.Lock()


def today():
    return time.strftime("%Y-%m-%d")


def write(kind, **data):
    FOLDER.mkdir(exist_ok=True)
    with _lock, open(FOLDER / f"{today()}.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"time": time.strftime("%H:%M:%S"), "kind": kind, **data}, ensure_ascii=False, default=str) + "\n")


class Stopwatch:
    """Points in time of a task, relative to the end of speaking."""

    def __init__(self, start=None):
        self.t0 = start or time.perf_counter(); self.p = {}

    def lap(self, name, t=None):
        self.p.setdefault(name, round((t or time.perf_counter()) - self.t0, 3))
