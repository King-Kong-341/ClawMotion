"""Remembers simple, fixed ways of operating programs that worked: one readable text file per program in the folder learned/. It starts empty.
Claude suggests a way, but only what the app can verify is saved: every step was really carried out, nothing that was typed,
no file names, no content from lists or chats. A way is only a tip for Claude, never a fixed script."""
import os, re, threading, time
from rapidfuzz import fuzz
import usage_log, safety
from actions import LineError, parse_line
from paths import DATA

FOLDER = DATA / "learned"; GENERAL = "general"
PER_FILE, MAX_STEPS, SENT_ALONG, WAIT_SECONDS = 40, 6, 8, 8.0  # ways per program, steps per way, how many go along, seconds to object
HEADER = "# Ways ClawMotion learned by itself. Delete a line to make it forget.\n"
TEXT = "(enter text)"; OTHER = "(something else)"  # something happened here that cannot be repeated
ON_THE_SIDE = {"wait", "wait_calm", "scroll", "note", "frame", "arrow", "circle", "label", "style", "timer", "watch", "stop_watching", "follow"}
NUMBER = re.compile(r"(?<!\w)\d+(?!\w)")  # "Step 5", "12": a choice, not a way of operating
REMEMBER = re.compile(r'\s*remember "([^"]{4,70})" = (.+?)\s*')
FIXED = {50000, 50002, 50003, 50011, 50013, 50019, 50031}  # button, check box, combo box, menu item, radio button, tab, split button. Lists, links and text are content
CREATING = re.compile(r"\b(?:construct\w*|draw\w*|sketch\w*|compos(?:e|es|ing)|writ(?:e|es|ing)|draft\w*|cod(?:e|ing)|calculat(?:e|es|ing)|comput(?:e|es|ing)|build(?:s|ing)?|play(?:s|ing)?|(?:paint|model|design)(?: me)? (?:a|an|the|some)|(?:make|create)(?: me)? (?:a|an) (?!new\b))\b", re.I)  # making something is different every time
WRONG = re.compile(r"^\s*(?:no|nope|nah)\b|\b(?:wrong|undo|revert|not (?:that|this|right|correct)|never ?mind|take (?:it|that) back|didn'?t (?:want|work)|like before|the way it was)\b", re.I)
PERSONAL = re.compile(r"[\\/:@?*%<>|]|\d{3,}|\.\w{2,4}\b| [-–—] ")  # paths, addresses, long numbers, file names, window titles with a document


def _clean(name, length=40):
    return 2 <= len(name) <= length and not PERSONAL.search(name) and not safety.SECRET.search(name) and safety.word_level(name)[0] == safety.FREE


def fixed_step(a, browser=False):
    """Action -> a step that works the same next time, otherwise OTHER. None if it only happened on the side."""
    if a.kind in ON_THE_SIDE:
        return None
    if a.kind == "type":
        return TEXT
    if a.kind == "key":
        return OTHER if a.args[0].isdigit() else f"key {a.args[0]}"
    if a.kind in ("click", "click_name"):
        n, type_ = getattr(a, "target", ("", 0))
        return f'click_name "{n}"' if type_ in FIXED and not (browser and type_ == 50019) and '"' not in n and _clean(n) and not NUMBER.search(n) else OTHER
    if a.kind in ("open", "wait_window") and '"' not in a.args[0] and _clean(a.args[0], 30):
        return f'{a.kind} "{a.args[0]}"'
    return OTHER


def read_way(line):
    """Line of a file -> (task, steps) or None. Lines edited by hand have to follow the rules too."""
    task, _, way = line.strip().partition(" = "); steps = [x.strip() for x in way.split(";") if x.strip()]
    if line.startswith("#") or not steps or len(steps) > MAX_STEPS or not _clean(task, 70):
        return None
    for x in steps:
        if x == TEXT:
            continue
        try:
            a = parse_line(x)
        except LineError:
            return None
        if a.kind not in ("key", "click_name", "open", "wait_window") or a.kind != "key" and not _clean(a.args[0]):
            return None
        if a.kind == "key" and (keys := safety.key_set(a.args[0])) and any(b <= keys for b in safety.BLOCKED_KEYS):
            return None
    return (task, steps) if any(x != TEXT for x in steps) else None


class Notebook:
    """ask(text, answer): asks Claude a small question in the background, answer(lines) comes later."""

    def __init__(self, ask=None, on=True, folder=None):
        self.ask, self.on, self.folder = ask, on, folder or FOLDER; self.lock = threading.RLock(); self.pending = None; self.latest = None; self.nr = 0
        if on:
            self.folder.mkdir(parents=True, exist_ok=True)

    # ----- Files -----
    def _path(self, name):
        return self.folder / f"{name}.txt"

    @staticmethod
    def name(window):
        if window and window.process.lower() == "applicationframehost.exe" and _clean(t := window.title.rsplit(" - ", 1)[-1].strip("\u200e\u200f "), 30):
            return re.sub(r"\W", "_", t.lower())  # many store apps share this process, the window title ends with their name
        return re.sub(r"\W", "_", window.process.lower().removesuffix(".exe")) if window and window.process else GENERAL

    def all(self, name):
        try:
            return dict(w for z in self._path(name).read_text(encoding="utf-8-sig").splitlines() if (w := read_way(z)))
        except (OSError, UnicodeError):
            return {}

    def _save(self, name, ways):
        p = self._path(name); p.parent.mkdir(parents=True, exist_ok=True); fresh = p.with_suffix(".new")
        fresh.write_text(HEADER + "".join(f"{t} = {'; '.join(s)}\n" for t, s in list(ways.items())[-PER_FILE:]), encoding="utf-8"); os.replace(fresh, p)

    def forget(self, name, task):
        with self.lock:
            w = self.all(name)
            if w.pop(task, None):
                self._save(name, w)

    # ----- Using -----
    def matching(self, window, request):
        """[(file, task, steps)]: what applies to the open program and everywhere. If there are many, the ones most similar to the request."""
        if not self.on:
            return []
        found = [(n, t, s) for n in dict.fromkeys((self.name(window), GENERAL)) for t, s in self.all(n).items()]
        if len(found) > SENT_ALONG:
            best = sorted(found, key=lambda x: -fuzz.token_set_ratio(x[1].lower(), request.lower()))[:SENT_ALONG]; found = [x for x in found if x in best]
        return found

    def lines(self, window, request):
        return "\n".join(f"{t}: {'; '.join(s)}" for _, t, s in self.matching(window, request))

    # ----- Learning -----
    def new_request(self, text):
        """If "no, that's wrong" follows, the last way was not good: do not remember it, or forget it again."""
        with self.lock:
            if WRONG.search(text):
                self.pending = None
                if self.latest and time.monotonic() - self.latest[2] < 90:
                    self.forget(*self.latest[:2])
                self.latest = None

    def candidate(self, request, done, rounds, status, window):
        """Only what worked, was simple and needed a detour. What works at once Claude already knows."""
        if not self.on or status != "done" or rounds < 2 or not 1 <= len(done) <= 14 or CREATING.search(request) or safety.SECRET.search(request):
            return None
        if any(a.kind in ("drag", "song", "edit_song", "long_task", "revert") for a in done) or sum(len(a.args[0]) for a in done if a.kind == "type") > 80 or (window and safety.chat_window(window)):
            return None
        browser = bool(window and window.process.lower() in safety.BROWSER); s = [z for a in done if (z := fixed_step(a, browser))]
        return s if s and s[-1] != OTHER and any(z not in (TEXT, OTHER) for z in s) else None

    def note_down(self, request, done, rounds, status, window):
        """After a task. Claude is asked only after a short pause, so nothing gets slower and nothing wrong gets in."""
        if status in ("limit", "error", "no_effect") and self.on:
            steps = {z for a in done if (z := fixed_step(a))} - {TEXT, OTHER}
            for n, t, s in self.matching(window, request):
                if steps & set(s) and fuzz.token_set_ratio(t.lower(), request.lower()) > 60:
                    self.forget(n, t)  # this tip did not help
            return
        if not (s := self.candidate(request, done, rounds, status, window)) or not self.ask:
            return
        with self.lock:
            self.nr += 1; nr = self.nr; self.pending = (nr, s, [a.args[0] for a in done if a.kind == "type"], window.title if window else "", self.name(window), request)
        t = threading.Timer(WAIT_SECONDS, self._ask, (nr,)); t.daemon = True; t.start()

    def _ask(self, nr):
        with self.lock:
            if not self.pending or self.pending[0] != nr:
                return
            _, s, typed, title, name, request = self.pending
        known = list(self.all(name)) + list(self.all(GENERAL))
        self.ask(f"PROGRAM: {name}\nALREADY IN THE NOTEBOOK: {'; '.join(known) or 'nothing'}\nTASK: {request[:300]}\nCARRIED OUT: {'; '.join(s)}", lambda lines: self._answer(nr, lines))

    def _answer(self, nr, lines):
        with self.lock:
            if not self.pending or self.pending[0] != nr:
                return
            _, carried_out, typed, title, name, _ = self.pending; self.pending = None
            try:
                if w := self.verify(" ".join(lines), carried_out, typed, title):
                    target = GENERAL if w[1][0].startswith(("open", "key win")) else name; ways = self.all(target); ways.pop(w[0], None); ways[w[0]] = w[1]
                    self._save(target, ways); self.latest = (target, w[0], time.monotonic()); usage_log.write("learned", steps=len(w[1]))
            except OSError as x:
                usage_log.write("error", where="Learning", text=repr(x))

    @staticmethod
    def verify(line, carried_out, typed=(), title=""):
        """Believes nothing unchecked: the way must have happened exactly like this up to the last step, and its name must not reveal anything personal."""
        m = REMEMBER.fullmatch(line); w = read_way(f"{m[1]} = {m[2]}") if m else None
        if not w:
            return None
        rest = iter(carried_out)
        if w[1][-1] != carried_out[-1] or not all(s in rest for s in w[1]):  # everything happened, in this order, up to the end
            return None
        i = max(i for i, s in enumerate(carried_out) if s == w[1][0] and len(carried_out) - i >= len(w[1])); way = list(carried_out[i:])  # from here on counts what really happened, even if Claude left out a step
        while "key esc" in way[:-1]:  # something was cancelled before that, so it was a detour
            way = way[way.index("key esc") + 1:]
        if OTHER in way or len(way) > MAX_STEPS or not any(s != TEXT for s in way):
            return None
        document = title.rsplit(" - ", 1)[0] if " - " in title else ""; personal = {x for t in (*typed, document) for x in re.findall(r"\w{4,}", t.lower())}
        return None if personal & set(re.findall(r"\w{4,}", w[0].lower())) else (w[0], way)
