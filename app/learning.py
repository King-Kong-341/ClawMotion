"""Remembers simple, fixed ways of operating programs that worked: one readable text file per program in the folder learned/. It starts empty.
Claude suggests a way, but only what the app can verify is saved: every step was really carried out, nothing that was typed,
no file names, no content from lists or chats. A way is only a tip for Claude, never a fixed script."""
import os, re, threading, time
from rapidfuzz import fuzz
import usage_log, safety
from actions import LineError, parse_line
from paths import DATA

FOLDER = DATA / "learned"; GENERAL = "general"
PER_FILE, MAX_STEPS, SENT_ALONG, WAIT_SECONDS = 40, 6, 8, 8.0; MAX_TAUGHT = 12; MAX_BYTES = 500_000_000  # ways per program, steps per way, how many go along, seconds to object. Ways the user showed may be longer. The whole folder never gets bigger than 0.5 GB
HEADER = "# Ways ClawMotion learned by itself. Delete a line to make it forget.\n"
TEXT = "(enter text)"; LOOK_YOURSELF = "(look yourself)"; OTHER = "(something else)"  # something happened here that cannot be repeated
ON_THE_SIDE = {"wait", "wait_calm", "scroll", "note", "frame", "arrow", "circle", "label", "style", "timer", "watch", "stop_watching", "follow", "teach"}
NUMBER = re.compile(r"(?<!\w)\d+(?!\w)")  # "Step 5", "12": a choice, not a way of operating
REMEMBER = re.compile(r'\s*remember "([^"]{4,70})" = (.+?)\s*')
FIXED = {50000, 50002, 50003, 50011, 50013, 50019, 50031}  # button, check box, combo box, menu item, radio button, tab, split button. Lists, links and text are content
CREATING = re.compile(r"\b(?:construct\w*|draw\w*|sketch\w*|compos(?:e|es|ing)|writ(?:e|es|ing)|draft\w*|cod(?:e|ing)|calculat(?:e|es|ing)|comput(?:e|es|ing)|build(?:s|ing)?|play(?:s|ing)?|(?:paint|model|design)(?: me)? (?:a|an|the|some)|(?:make|create)(?: me)? (?:a|an) (?!new\b))\b", re.I)  # making something is different every time
WRONG = re.compile(r"^\s*(?:no|nope|nah)\b|\b(?:wrong|undo|revert|not (?:that|this|right|correct)|never ?mind|take (?:it|that) back|didn'?t (?:want|work)|like before|the way it was)\b", re.I)
CLEARLY_WRONG = re.compile(r"^\s*(?:no|nope|nah)\b|\b(?:wrong|not (?:that|right|correct)|didn'?t work)\b", re.I)  # "undo that" does not mean that a proven way is wrong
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
    if line.startswith("#") or not steps or len(steps) > MAX_TAUGHT or not _clean(task, 70):
        return None
    for x in steps:
        if x in (TEXT, LOOK_YOURSELF):
            continue
        try:
            a = parse_line(x)
        except LineError:
            return None
        if a.kind not in ("key", "click_name", "open", "wait_window") or a.kind != "key" and not _clean(a.args[0]):
            return None
        if a.kind == "key" and (keys := safety.key_set(a.args[0])) and any(b <= keys for b in safety.BLOCKED_KEYS):
            return None
    return (task, steps) if any(x not in (TEXT, LOOK_YOURSELF) for x in steps) else None


class Notebook:
    """ask(text, answer): asks Claude a small question in the background, answer(lines) comes later."""

    def __init__(self, ask=None, on=True, folder=None):
        self.ask, self.on, self.folder = ask, on, folder or FOLDER; self.lock = threading.RLock(); self.pending = None; self.latest = None; self.nr = 0; self.broken = []; self.again = False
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
        fresh.write_text(HEADER + "".join(f"{t} = {'; '.join(s)}\n" for t, s in list(ways.items())[-PER_FILE:]), encoding="utf-8"); os.replace(fresh, p); self._limit_size(p)

    def _limit_size(self, just_saved):
        """If the folder gets too big, the files that have not changed for the longest time go first."""
        files = sorted(self.folder.glob("*.txt"), key=lambda p: p.stat().st_mtime); total = sum(p.stat().st_size for p in files)
        for p in files:
            if total <= MAX_BYTES:
                break
            if p != just_saved:
                total -= p.stat().st_size; p.unlink()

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
        found = [(n, t, s) for n in dict.fromkeys((self.name(window), GENERAL)) for t, s in self.all(n).items() if (n, t) not in self.broken]
        if len(found) > SENT_ALONG:
            best = sorted(found, key=lambda x: -fuzz.token_set_ratio(x[1].lower(), request.lower()))[:SENT_ALONG]; found = [x for x in found if x in best]
        return found

    def lines(self, window, request):
        return "\n".join(f"{t}: {'; '.join(s)}" for _, t, s in self.matching(window, request))

    # ----- Learning -----
    def new_request(self, text):
        """If "no, that's wrong" follows, the last way was not good: do not remember it, or forget it again."""
        with self.lock:
            self.broken = []; self.again = False
            if WRONG.search(text):
                self.pending = None
                if self.latest and time.monotonic() - self.latest[2] < 90 and (CLEARLY_WRONG if self.latest[3] else WRONG).search(text):
                    self.forget(*self.latest[:2]); self.again = True  # what works now takes its place
                self.latest = None

    def candidate(self, request, done, rounds, status, window):
        """Only what worked, was simple and needed a detour. What works at once Claude already knows."""
        if not self.on or status != "done" or rounds < 2 or not 1 <= len(done) <= 14 or CREATING.search(request) or safety.SECRET.search(request):
            return None
        if any(a.kind in ("drag", "song", "edit_song", "long_task", "revert") for a in done) or sum(len(a.args[0]) for a in done if a.kind == "type") > 80 or (window and safety.chat_window(window)):
            return None
        browser = bool(window and window.process.lower() in safety.BROWSER); s = [z for a in done if (z := fixed_step(a, browser))]
        return s if s and s[-1] != OTHER and any(z not in (TEXT, OTHER) for z in s) else None

    @staticmethod
    def _as_in_notebook(line):
        try:
            a = parse_line(line)
        except LineError:
            return line
        return TEXT if a.kind == "type" else f"key {a.args[0]}" if a.kind == "key" else f'{a.kind} "{a.args[0]}"' if a.args else a.kind

    def failed_ways(self, window, request, e):
        """Did Claude get stuck in the middle of a remembered way? Then it no longer counts for this task. Returns the names of those that just failed."""
        if not self.on or e.status not in ("look", "no_effect", "bad_line"):
            return []
        done = [z for a in e.done if (z := fixed_step(a))]; spot = self._as_in_notebook(e.pending[0]) if e.pending else None; fresh = []
        for n, t, s in self.matching(window, request):
            i = s.index(spot) if spot in s else None; fixed = {x for x in s if x not in (TEXT, LOOK_YOURSELF)}
            if i is not None and (i == 0 or s[i - 1] in (TEXT, LOOK_YOURSELF) or s[i - 1] in done) or e.status == "no_effect" and spot is None and fixed <= set(done):
                fresh.append((n, t))
        self.broken += fresh; return [t for _, t in fresh]

    def try_again(self, window, request, done, status):
        """Did a task fail although there is a remembered way? Then a completely new attempt without it is worth it."""
        if not self.on or status not in ("limit", "no_effect"):
            return False
        steps = {z for a in done if (z := fixed_step(a))} - {TEXT, OTHER}
        self.broken += [(n, t) for n, t, s in self.matching(window, request) if steps & set(s) and fuzz.token_set_ratio(t.lower(), request.lower()) > 60]; return bool(self.broken)

    def taught(self, task, steps, window):
        """A way the user showed. Returns what to tell the user."""
        t = re.sub(r"^(?:(?:this is(?: how)?|that's(?: how)?|for|how|to|i|you|so)\b[ ,]*)+", "", re.sub(r'["=;.!?]', " ", task).strip(), flags=re.I); t = re.sub(r"\s+", " ", t).strip()
        if CREATING.search(t):
            return "That is work on the content. I only remember fixed ways of operating programs."
        if not any(s not in (TEXT, LOOK_YOURSELF) for s in steps) or steps.count(LOOK_YOURSELF) > 4:
            return "I saw too few fixed steps. Please show me again."
        if len(steps) > MAX_TAUGHT:
            return f"That is more than {MAX_TAUGHT} steps. Please show me in two parts."
        if not (w := read_way(f"{t} = {'; '.join(steps)}")):
            return "I can't remember it like that. Say it in more general terms, without names and numbers."
        with self.lock:
            target = GENERAL if w[1][0].startswith("open") else self.name(window); ways = {a: b for a, b in self.all(target).items() if fuzz.ratio(a.lower(), t.lower()) < 85}; ways[t] = w[1]
            self._save(target, ways); self.latest = (target, t, time.monotonic(), False)
        return f"Remembered: {t} ({len(w[1])} step{'s' * (len(w[1]) > 1)})"

    def note_down(self, request, done, rounds, status, window):
        """After a task. Claude is asked only after a short pause, so nothing gets slower and nothing wrong gets in."""
        if self.try_again(window, request, done, status):
            for x in self.broken:
                self.forget(*x)  # the new attempt failed too: this tip no longer helps
        if status == "done" and self.on:
            steps = [z for a in done if (z := fixed_step(a))]
            for n, t, s in self.matching(window, request):
                rest = iter(steps)
                if all(x in rest for x in s if x != LOOK_YOURSELF):
                    self.latest = (n, t, time.monotonic(), True)
        if not (s := self.candidate(request, done, max(rounds, 2 if self.broken or self.again else 1), status, window)) or not self.ask:
            if status == "done":
                for x in self.broken:
                    self.forget(*x)
            return
        with self.lock:
            self.nr += 1; nr = self.nr; self.pending = (nr, s, [a.args[0] for a in done if a.kind == "type"], window.title if window else "", self.name(window), request, list(self.broken))
        t = threading.Timer(WAIT_SECONDS, self._ask, (nr,)); t.daemon = True; t.start()

    def _ask(self, nr):
        with self.lock:
            if not self.pending or self.pending[0] != nr:
                return
            _, s, typed, title, name, request, broken = self.pending
        old = f"\nALREADY IN THE NOTEBOOK, BUT THE OLD WAY NO LONGER WORKS: {broken[0][1]}. Write remember with this name and the new way." if broken else ""
        known = list(self.all(name)) + list(self.all(GENERAL))
        self.ask(f"PROGRAM: {name}\nALREADY IN THE NOTEBOOK: {'; '.join(known) or 'nothing'}\nTASK: {request[:300]}{old}\nCARRIED OUT: {'; '.join(s)}", lambda lines: self._answer(nr, lines))

    def _answer(self, nr, lines):
        with self.lock:
            if not self.pending or self.pending[0] != nr:
                return
            _, carried_out, typed, title, name, _, broken = self.pending; self.pending = None
            try:
                w = self.verify(" ".join(lines), carried_out, typed, title)
                if not w and len(broken) == 1 and len(carried_out) <= MAX_STEPS:
                    w = self.verify(f'remember "{broken[0][1]}" = {"; ".join(carried_out)}', carried_out)  # the task was good enough for the notebook before: if in doubt, what worked now counts
                for n, t in broken:  # the old way no longer worked: the new one takes its place under the same name
                    self.forget(n, t); w = (t, w[1]) if w and len(broken) == 1 and fuzz.token_set_ratio(t.lower(), w[0].lower()) > 50 else w
                if w:
                    target = GENERAL if w[1][0].startswith(("open", "key win")) else name; ways = self.all(target); ways.pop(w[0], None); ways[w[0]] = w[1]
                    self._save(target, ways); self.latest = (target, w[0], time.monotonic(), False); usage_log.write("learned", steps=len(w[1]), replaced=len(broken))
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
