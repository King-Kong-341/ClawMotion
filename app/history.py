"""History: what the user wanted and exactly what was done. So the agent knows what it did last and can take it back."""
import json, os, re, threading, time
from collections import deque
import usage_log

MAX_COUNT = 60
HARMLESS = {"wait", "wait_calm", "wait_window", "note", "scroll", "look", "frame", "arrow", "circle", "label", "timer", "watch", "stop_watching", "long_task", "style", "follow", "teach"}  # there is nothing to take back about these
SECRET = re.compile(r"\b(?:passw\w*|passcode|pin|pincode|credit ?card\w*|card number|iban)\b", re.I)
OPPOSITE_KEY = {"volume_up": "volume_down", "volume_down": "volume_up", "mute": "mute", "play_pause": "play_pause"}


def ago(t):
    s = max(0, time.time() - t)
    return "just now" if s < 60 else f"{s / 60:.0f} min ago" if s < 3600 else time.strftime("%H:%M" if s < 43200 else "%b %d, %H:%M", time.localtime(t))


def step(a):
    """Action -> (text for the file, text with content that stays in memory only)."""
    short = a.short()
    if a.kind in ("note", "frame", "arrow", "circle", "label"):
        return "Answer", short  # answers can contain private things from the screen
    return short, f'type "{a.args[0][:60]}"' if a.kind == "type" else a.line[:110] if a.kind in ("move", "new_folder", "open") else short


class History:
    def __init__(self, file=None):
        self.file = file or (lambda: usage_log.FOLDER / "history.json"); self.e = deque(maxlen=MAX_COUNT); self.nr = 0; self.mutex = threading.RLock()

    def load(self):
        try:
            for x in json.loads(self.file().read_text(encoding="utf-8")):
                self.e.append(x); self.nr = max(self.nr, x["nr"])
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return self

    def _save(self):
        """What was typed never goes to the disk, only how much."""
        try:
            p = self.file(); p.parent.mkdir(exist_ok=True); fresh = p.with_suffix(".new")
            fresh.write_text(json.dumps([{**x, "steps": [{k: v for k, v in s.items() if k != "exact"} for s in x["steps"]]} for x in self.e if not x.get("session_only")], ensure_ascii=False), encoding="utf-8"); os.replace(fresh, p)
        except OSError as f:
            usage_log.write("error", where="History", text=repr(f))

    def add(self, text, done=(), position="", end="", session_only=False):
        with self.mutex:
            self.nr += 1; s = []
            for a in done:
                k, g = step(a); s.append({"kind": a.kind, "what": k, "exact": g, "revert": getattr(a, "undo", None)})
            self.e.append({"nr": self.nr, "t": time.time(), "text": "(private)" if SECRET.search(text) else text[:200], "place": position[:60], "ending": end[:160], "steps": s, "reverted": False, **({"session_only": True} if session_only else {})}); self._save()

    def clear_all(self):
        with self.mutex:
            self.e.clear(); self._save()

    def entry(self, nr):
        return next((x for x in self.e if x["nr"] == nr), None)

    def lines_(self, count=5, per=12):
        t = []
        for x in list(self.e)[-count:]:
            s = x["steps"]; w = "; ".join(y.get("exact") or y["what"] for y in s[-per:]).replace("\n", " / ") or "nothing done"
            t.append(f'{x["nr"]}. {ago(x["t"])}{", in " + chr(34) + x["place"] + chr(34) if x["place"] else ""}: "{x["text"][:150]}" -> {"(...) " if len(s) > per else ""}{w[:320]}{" (" + x["ending"] + ")" if x["ending"] else ""}{" [ALREADY TAKEN BACK]" if x["reverted"] else ""}')
        return "\n".join(t)

    def readable(self, count=8):
        """For people, newest first."""
        return "\n\n".join(f'{ago(x["t"])}: "{x["text"][:90]}"\n{", ".join(s["what"] for s in x["steps"][:4])[:140] or x["ending"] or "nothing done"}{" ..." if len(x["steps"]) > 4 else ""}{" (taken back)" if x["reverted"] else ""}' for x in list(self.e)[-count:][::-1]) or "Nothing done yet."

    def mark_reverted(self, x):
        with self.mutex:
            x["reverted"] = True; self._save()

    def __bool__(self):
        return bool(self.e)
