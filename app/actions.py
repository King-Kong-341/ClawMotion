"""Reads the action language, runs the queue, carries out actions and checks the result locally."""
import shutil
import ctypes, os, pathlib, queue, re, time
from dataclasses import dataclass, field
import numpy as np
from rapidfuzz import fuzz, process as rf
import song, usage_log, safety, win
import history
from win import USER_INPUT, Stopped, u


class LineError(ValueError):
    pass


@dataclass
class Action:
    kind: str
    args: tuple = ()
    what: str = ""
    line: str = ""

    def short(self):
        if self.kind == "type":
            return f"type ({len(self.args[0])} characters)"
        n = {"click": "Click", "click_name": "Click", "double_click": "Double-click", "right_click": "Right-click", "drag": "Drag:", "open": "Open:", "window": "Window", "new_folder": "New folder:", "move": "Move:", "key": "Key", "wait_calm": "wait briefly", "wait": "wait:", "revert": "Undo: task", "timer": "Remind in minutes:", "watch": "Waiting for:", "stop_watching": "stop waiting", "long_task": "longer task", "follow": "Watching", "teach": "Learning",  "style": "Setting:", "wait_window": "Waiting for", "note": "Note:", "frame": "Mark:", "arrow": "Arrow:", "circle": "Circle:", "label": "Text:", "ask": "Question:"}.get(self.kind, self.kind)
        return f"{n} {self.what}" if self.what else " ".join([n, *(str(x) for x in self.args if x is not None)])[:120]


Z, T = r"(-?\d{1,5})", r'"((?:[^"\\]|\\.)*)"'
PATTERNS = {
    "click": rf"{Z} {Z} {T}", "double_click": rf"{Z} {Z} {T}", "right_click": rf"{Z} {Z} {T}", "drag": rf"{Z} {Z} {Z} {Z} {T}",
    "click_name": T, "scroll": r"(up|down|left|right) (\d{1,2})", "key": r"(\S+)", "type": T, "open": T,
    "window": rf"{T} (front|left|right|maximize|minimize|close)", "new_folder": T, "move": rf"{T} {T}", "wait_window": T, "wait_calm": "", "wait": r"(\d{1,2})", "revert": r"(\d{1,6})(?:-(\d{1,6}))?", "history": "", "timer": rf"(\d{{1,4}}(?:[.,]\d+)?|\d{{1,2}}:\d\d) {T}(?: {T})?", "watch": rf"{T}(?: {T})?", "stop_watching": "", "long_task": "", "replay": r"(\d{1,3})?", "teach": rf"(?:{T})?", "follow": rf"(?:{T})?", "heard": rf"{T} {T}", "style": r"(color|text_color|speed) (\w+)",
    "look": rf"(?:{Z} {Z} {Z} {Z}|all)?", "note": T, "frame": rf"{Z} {Z} {Z} {Z} {T}", "arrow": rf"{Z} {Z} {Z} {Z} {T}", "circle": rf"{Z} {Z} {Z} {Z} {T}", "label": rf"{Z} {Z} {T}", "ask": T, "ignore": "", "hard": "", "done": "",
    "song": rf"{T} (\d{{2,3}}) (\d{{1,2}})/(\d{{1,2}})", "edit_song": rf"{T} (\d{{2,3}})", "track": rf"{T} (\w+) (\d{{1,3}})", "section": rf"{T} (\d{{1,2}})", "notes": rf"{T} (\d{{1,3}})(?:-(\d{{1,3}}))? (.+)", "arrangement": r"(\"[^\"]+\"(?:[ ,]+\"[^\"]+\")*)",
}
PATTERNS = {a: re.compile(m) for a, m in PATTERNS.items()}
SONG_LINES = {"song", "edit_song", "track", "section", "notes", "arrangement"}
SECRET_FIELD = safety.PASSWORD_FIELD
WITH_TARGET = {"click", "double_click", "right_click", "drag"}
DRAWINGS = {"frame", "arrow", "circle", "label"}
ONLY_NOTIFY = re.compile(r"(?i)\s*(?:note\b|tell (?:me|the user|them)\b|say\b|let (?:me|them) know\b|notify\b|alert\b|inform\b|remind\b|wake\b|call (?:me|them|the user)\b|give me )")
TURN_END = {"look", "history", "replay", "ask", "ignore", "hard", "done"}
NAMES = {"open", "new_folder", "move", "window", "click_name", "wait_window"}  # here \ is part of the path, not \n or \t


def _unescape(kind, t):
    if kind in NAMES:
        return re.sub(r'\\([\\"])', r"\1", t)
    return re.sub(r"\\(.)", lambda k: {"n": "\n", "t": "\t"}.get(k[1], k[1]), t)


SPELLINGS = {"press": "key", "write": "type", "launch": "open"}  # the same command, only spelled differently. It is checked afterwards like any other


def parse_line(line):
    """One line -> action. Anything unknown is rejected, never guessed."""
    z = line.strip()
    if re.fullmatch(r"(?:(?:ctrl|alt|shift|win)\+\S+|volume_up|volume_down|mute|play_pause)", z):
        z = "key " + z  # only the word "key" is missing, it is clear which key is meant
    if m := re.fullmatch(r'(?i)click on "?([^"]+?)"?', z):
        z = f'click_name "{m[1]}"'  # written out instead of short. It only clicks if there is exactly one such button
    kind, _, rest = z.partition(" "); kind = SPELLINGS.get(kind, kind)
    if kind not in PATTERNS:
        raise LineError(f"unknown command: {z[:80]}")
    m = PATTERNS[kind].fullmatch(rest.strip())
    if not m:
        raise LineError(f"wrong values: {z[:80]}")
    a = [None if g is None else int(g) if re.fullmatch(r"-?\d+", g) and kind not in ("type", "note", "ask", "open", "key", "window", "click_name", "wait_window", "new_folder", "move", "arrangement", "watch", "follow", "teach", "heard") and not (kind == "timer" and i) and not (kind in SONG_LINES and i in ((0, 3) if kind == "notes" else (0,))) else _unescape(kind, g) for i, g in enumerate(m.groups())]
    what = a.pop() if kind in WITH_TARGET else ""
    if kind == "key":
        a[0] = re.sub(r"(?i)\b(?:windows|meta|super|cmd)\b", "win", re.sub(r"(?i)\bcontrol\b", "ctrl", a[0]))  # unify before the safety check
        try:
            win.parse_combo(a[0])
        except ValueError as e:
            raise LineError(str(e))
    if kind in DRAWINGS:
        what = a.pop()
    if kind == "timer":
        if ":" in str(a[0]):  # clock time: the next time it is that late
            h, m = map(int, a[0].split(":")); j = time.localtime()
            if h > 23 or m > 59:
                raise LineError(f"this time does not exist: {a[0]}")
            a[0] = ((h * 60 + m - j.tm_hour * 60 - j.tm_min) * 60 - j.tm_sec) % 86400 / 60 or 1440
        a[0] = float(str(a[0]).replace(",", "."))
        if not 0 < a[0] <= 1440:
            raise LineError("timer goes from 0.1 to 1440 minutes")
    if kind in ("timer", "watch") and a[-1] and ONLY_NOTIFY.match(a[-1]):
        a[-1] = None  # the agent tells the user anyway
    if kind == "look" and a[0] is None:
        a = ["all"] if rest.strip() else []
    if kind in ("open", "click_name", "window", "wait_window", "new_folder", "move") and not (a[0].strip() and a[-1].strip()):
        raise LineError("empty value")
    return Action(kind, tuple(a), what if isinstance(what, str) else str(what), z)


@dataclass
class Outcome:
    status: str = "done"  # done, look, replay, history, ask, ignore, hard, interrupted, bad_line, declined, forbidden, stopped, correction, user_input, no_effect, error
    reason: str = ""
    done: list = field(default_factory=list)
    pending: list = field(default_factory=list)
    region: tuple = ()
    without_effect: list = field(default_factory=list)
    first: float = 0.0
    by_name: int = 0


END = object()


class LineStream:
    """Stream of lines. Claude fills it while the executor is already working."""

    def __init__(self, lines_=()):
        self.q = queue.Queue(); self.error = None; self.closed = False; self.front = True
        for z in lines_:
            self.line(z)
        if lines_:
            self.finish()

    def line(self, z):
        k = z.strip()
        if not k or k.startswith(("```", "<")):
            return
        if self.front and k[0].isupper() and k.split()[0].lower() not in PATTERNS:
            return  # an explaining sentence before the first action: leave it out, never run it
        self.front = False; self.q.put(z)

    def finish(self, error=None):
        self.error = error; self.closed = True; self.q.put(END)

    def rest(self):
        r = []
        while not self.q.empty():
            z = self.q.get_nowait()
            if z is not END:
                r.append(z.strip())
        return r


class Interrupted(Exception):
    def __init__(self, status, reason=""):
        self.status, self.reason = status, reason


class Executor:
    GAP = 0.06
    valid = True  # does the last picture still apply?
    ask_first = True  # ask before deleting, sending, installing. What is forbidden stays forbidden
    MAX_COUNT = 60
    long = False; number_t = 0.0; combo_t = -9.0  # long task; when a number was last typed or a combo box was clicked

    def __init__(self, emergency_stop, eyes, start, notify=lambda kind, data: None, wait_calm=None, gap=None):
        self.n, self.gate, self.a, self.start, self.notify = emergency_stop, emergency_stop.gate, eyes, start, notify
        self.wait_calm = wait_calm or (lambda gate, s=2.0: gate.sleep(0.4)); self.correction = None; self.sentence = self.rest = self.only_in = ""; self.history = None; self.fresh = None; self.fresh_t = 0.0; self.times = []
        if gap:
            self.GAP = gap

    # ----- whole songs for FL Studio -----
    song = None; last_song = (); SONG_FOLDER = pathlib.Path(os.path.expanduser("~/Documents/Image-Line/FL Studio/Projects/ClawMotion"))

    def _song(self, a):
        """Collects the lines and turns them into an FL project at the end. No mouse, no keyboard."""
        g = a.args
        try:
            if a.kind == "song":
                self.song = song.Song(g[0], g[1], (g[2], g[3]))
            elif a.kind == "edit_song":
                self.song = song.resume(self.last_song, *g)
            elif self.song is None:
                raise song.SongError("The song line comes first")
            elif a.kind == "track":
                self.song.track(*g)
            elif a.kind == "section":
                self.song.section(*g)
            elif a.kind == "notes":
                self.song.play(g[0], g[1], g[2] or g[1], g[3])
            else:
                self.song.finish(re.findall(r'"([^"]+)"', g[0]))
        except song.SongError as x:
            if a.kind == "notes" and self.song and self.song.error < 3:
                self.song.error += 1; return  # one unreadable line should not cost the whole song
            raise Interrupted("bad_line", f"{x} (line: {a.line[:80]})")
        if a.kind == "arrangement":
            finished, self.song = self.song, None; self.gate.check(); p = song.save_song(finished, self.SONG_FOLDER); self.last_song = tuple(finished.as_lines()); self._play_song(p)

    def _play_song(self, p):
        """Opens the project in FL Studio and plays it. If FL asks about unsaved work, the user decides."""
        os.startfile(p); end = time.perf_counter() + 120; self.notify("song", p)
        while time.perf_counter() < end:
            self.gate.check(); f = next((x for x in win.window_list() if x.process.lower() in ("fl64.exe", "fl.exe") and p.stem.lower() in x.title.lower()), None)
            if f:
                self.gate.sleep(1.0); win.bring_to_front(self.gate, f.hwnd); self.wait_calm(self.gate, 4.0); v = win.foreground()
                if v and v.hwnd == f.hwnd and not v.dialog:
                    self.expected = f; self.valid = False; self._wait_keys_free(); self.gate.key(win.parse_combo("space")); return
            self.gate.sleep(0.2)
        raise Interrupted("error", f"The song is saved ({p.name}), but FL Studio did not open it. Maybe it is asking you something.")

    # ----- sequence -----
    def sequence(self, stream, ctx):
        """Runs lines as soon as they arrive. Returns what was done and why it ended."""
        e = Outcome(); self.ctx = ctx; self.expected = ctx.window if ctx else self.a.active(); self.valid = ctx is not None
        self.fresh = None; self.clicks = []; self.times = []; self.warning = ""; current = None
        self.n.f[USER_INPUT] = 0; self.mouse = None; self.last_t = 0.0
        try:
            while True:
                z = self._next_line(stream)
                if z is END:
                    if stream.error:
                        raise Interrupted("error", str(stream.error))
                    break
                current = None
                try:
                    current = parse_line(z)
                except LineError as x:
                    raise Interrupted("bad_line", str(x))
                self.notify("action", (current, [q.strip() for q in list(stream.q.queue)[:3] if q is not END]))
                if current.kind in TURN_END:
                    if current.kind == "look":
                        upcoming = self._next_line(stream)
                        if upcoming is not END and upcoming.strip() == "done":
                            break  # "look" right before "done" means: that was everything
                        e.region = current.args; raise Interrupted("look")
                    if current.kind == "replay":
                        e.region = current.args; raise Interrupted("replay")
                    if current.kind != "done":
                        raise Interrupted(current.kind, current.args[0] if current.args else "")
                    break
                if current.kind == "heard":
                    self.notify("heard", current.args); current = None; continue
                if current.kind in SONG_LINES:
                    self._song(current); e.first = e.first or time.perf_counter()
                    if current.kind in ("song", "edit_song", "arrangement"):
                        e.done.append(current)
                    current = None; continue
                if len(e.done) >= self.MAX_COUNT:
                    raise Interrupted("interrupted", f"more than {self.MAX_COUNT} actions in one answer")
                self._do(current)
                e.first = e.first or time.perf_counter()
                e.done.append(current); current = None
                if self.rest:
                    rest, self.rest = self.rest, ""; raise Interrupted("look", rest)
        except Stopped:
            e.status, e.reason = "stopped", "Stop"
        except Interrupted as h:
            e.status, e.reason = h.status, h.reason
        except Exception as x:
            e.status, e.reason = "error", f"{type(x).__name__}: {x}"
        e.pending = ([current.line] if current and current.kind not in TURN_END else []) + stream.rest()
        if e.status == "done" and (d := self._still_open(e.done)):
            e.status, e.reason = "look", f"The window \"{d}\" is still open and wants to know something. Read it in the picture and answer with click_name on the right button, not with enter: No is often preselected there."
        if e.status in ("done", "look") and (self.clicks or self._keys_only(e.done)):
            try:
                e.without_effect = self._effects() if self.clicks else self._key_effect(e.done)
            except Stopped:
                e.status = "stopped"
            if e.without_effect and e.status == "done":
                e.status, e.reason = "no_effect", ", ".join(e.without_effect)
        return e

    def _still_open(self, done):
        """A plan that went through a dialog has ended, but there is still one on the screen ("Replace the file?"): Claude has not seen that one."""
        n = max((i for i, a in enumerate(done) if a.kind == "wait_window"), default=None)
        if n is None or not any(a.kind in ("key", "click_name") for a in done[n + 1:]):
            return None
        for _ in range(12):  # a dialog needs a moment to appear or to go away
            self.gate.sleep(0.03); v = win.foreground()
        return v.title if v and v.dialog and v.pid != os.getpid() and self.expected and v.pid == self.expected.pid else None

    def _next_line(self, stream):
        while True:
            self._check_interrupt()
            try:
                return stream.q.get(timeout=0.01)
            except queue.Empty:
                pass

    def _check_interrupt(self):
        self.gate.check()
        if self.correction:
            raise Interrupted("correction", self.correction)
        if self.n.f[USER_INPUT] and self.times:
            raise Interrupted("user_input", "You used the mouse or keyboard.")

    def _check_window(self, position=True):
        """Is the same window still in front, in the same place and with the same size?"""
        f = win.foreground(); s = self.expected
        if f and f.pid == os.getpid() and s:  # our own bar had the focus
            win.bring_to_front(self.gate, s.hwnd); f = win.foreground()
        if not s or not u.IsWindow(s.hwnd):
            raise Interrupted("interrupted", f"The window \"{s.title if s else '?'}\" is gone.")
        if not f or f.hwnd != s.hwnd:
            raise Interrupted("interrupted", f"Another window came to the front: \"{f.title if f else 'none'}\".")
        if position:
            if not self.valid:
                raise Interrupted("look", "The picture is no longer up to date.")
            if f.rect != self.ctx.window.rect:
                raise Interrupted("interrupted", "The window was moved or resized.")
        return f

    def wait_for_new(self, deadline=4):
        """The last task opened something and the next one follows at once: wait for the window first."""
        if self.fresh and time.perf_counter() - self.fresh_t < 8:
            try:
                self._wait_new_window(deadline)
            except Interrupted:
                pass
        self.fresh = None

    def _wait_new_window(self, deadline=8):
        """After 'open': wait for the matching window, then it is the target."""
        name, previous, is_url = self.fresh; self.fresh = None; end = time.perf_counter() + deadline
        while time.perf_counter() < end:
            self._check_interrupt(); f = win.foreground()
            if f and f.title and f.pid != os.getpid():
                fits = f.process.lower() in safety.BROWSER if is_url else max(fuzz.partial_ratio(name.lower(), f.title.lower()), fuzz.partial_ratio(name.lower(), f.process.lower())) >= 75
                if fits:
                    self.expected = f; self.valid = False; self._ready(f); self.wait_calm(self.gate, 1.5 if not is_url else 3.0)
                    return
            self.gate.sleep(0.03)
        raise Interrupted("look", f"\"{name}\" did not come to the front.")

    def _keep_gap(self):
        rest = self.last_t + self.GAP - time.perf_counter()
        if rest > 0:
            self.gate.sleep(rest)

    def _do(self, a):
        kind = a.kind
        if self.fresh and kind not in ("open", "wait_window", "window", "new_folder", "move", "note", "revert", "timer", "watch", "stop_watching", "long_task", "style", "follow", "teach"):
            self._wait_new_window()
        f = None; names = read_names = (); focus = None; target = None; points = []
        if kind in ("click", "double_click", "right_click", "drag"):
            f = self._check_window(); points = [self._point(*a.args[i:i + 2]) for i in range(0, len(a.args), 2)]
            names = read_names = self._read(points); el = self.a.element
            if a.what and el and el.password and not SECRET_FIELD.search(a.what) and a.what.strip().lower() != el.name.lower():
                raise Interrupted("no_effect", f"There is a password field, not \"{a.what}\". Look for the right field")  # aimed wrong: do not even click into it
        elif kind == "click_name":
            f = self._check_window(False); kn = self._control(a.args[0]); points = [kn.middle]; read_names = self._read(points); names = [kn.name, *read_names]
        elif kind in ("key", "type", "scroll"):
            f = self._check_window(False)
            if kind != "scroll" and not self._media_only(a):
                focus = self.a.inspector.focus()
            if kind == "type" and focus.type_ in NOT_TEXT:
                raise Interrupted("bad_line", f"No text field is active, but \"{focus.name}\". Click into the field first.")
        elif kind == "window":
            target = self._find_window(a.args[0])
        if f and win.runs_as_admin(f.pid) and f.process != "":
            raise Interrupted("forbidden", f"\"{f.title}\" runs with administrator rights. I may not control it.")
        if f and f.dialog and points:
            a.surroundings = [x.name for x in self.a.inspector.elements(f.hwnd)][:20]
        level, reason = safety.check(a, f, names, focus, target)
        if level == safety.FREE and kind in ("click", "double_click", "right_click") and (b := self._corrected_target(a.what, points[0], self.a.element, read_names)):
            points = [b.middle]; names = read_names = self._read(points); level, reason = safety.check(a, f, names, focus, target)  # only away from a harmless spot, and the right button is checked just the same
        if kind == "click_name":
            a.target = (kn.name, kn.type_)
        elif points and kind == "click" and (el := self.a.element):
            a.target = (el.name, el.type_)  # what really was there, not what Claude calls it
        if getattr(a, "target", ("", 0))[1] == 50007 and self.a.inspector.is_menu_entry(*points[0]):
            a.target = (a.target[0], 50011)  # a fixed menu entry, not the content of a list
        if level == safety.CONFIRM and safety.already_said(self.sentence, reason):
            level = safety.FREE
        if level == safety.FORBIDDEN:
            raise Interrupted("forbidden", reason)
        if level == safety.CONFIRM and self.ask_first:
            self.notify("confirm", (a, reason))
            yes = self.n.confirm(); self.notify("confirmed", yes); self.gate.check()
            if not yes:
                raise Interrupted("declined", f"{a.short()}: not confirmed")
            if f:
                self._check_window(bool(points) and kind != "click_name")  # something may have changed while waiting
                if points and self._read(points) != read_names:
                    raise Interrupted("interrupted", "The button changed while waiting for your answer.")
        if not self.times or level == safety.CONFIRM:
            self._wait_keys_free()
        self._keep_gap(); self._check_interrupt()
        getattr(self, "_" + kind)(a, points, target)
        self.last_t = time.perf_counter(); self.times.append(self.last_t)

    def _read(self, points):
        return [n for p in points for n in self.a.names_at(*p)]

    def _wait_keys_free(self):
        """If the user is still holding Ctrl or Alt (shortcut), wait briefly."""
        end = time.perf_counter() + 1
        while time.perf_counter() < end and any(u.GetAsyncKeyState(v) & 0x8000 for v in (0x10, 0x11, 0x12, 0x5B)):
            self.gate.sleep(0.02)

    @staticmethod
    def _media_only(a):
        return a.kind == "key" and a.args[0] in ("volume_up", "volume_down", "mute", "play_pause")

    def _point(self, x, y):
        k = self.ctx
        if not (0 <= x < k.size[0] and 0 <= y < k.size[1]):
            raise Interrupted("bad_line", f"Point {x} {y} is outside the picture")
        p = k.real(x, y); r = k.window.rect
        if k.full and not (r[0] <= p[0] < r[2] and r[1] <= p[1] < r[3]):
            raise Interrupted("look", "This point is in another window. Bring that window to the front first.")
        if not k.sent and not any(b.rect[0] - 3 <= p[0] <= b.rect[2] + 3 and b.rect[1] - 3 <= p[1] <= b.rect[3] + 3 for b in k.controls):
            raise Interrupted("look", "This click needs a picture first.")
        return p

    def _corrected_target(self, what, p, el, read_names):
        """Claude names its target. If something else is there and exactly one button has that name, that one is meant. Otherwise None."""
        n = safety.plain(what).strip(); s = lambda t: safety.plain(t).strip()
        if len(n) < 2 or any(n in s(g) or (len(s(g)) > 2 and s(g) in n) for g in read_names) or (el and (el.type_ == 50004 or el.is_control and not el.name)):
            return None  # the name fits, or it is a text field or nameless icon: there the name is often only next to it
        l = [x for x in self.ctx.controls if x.is_control and s(x.name) == n]
        if len({x.middle for x in l}) != 1 or (l[0].rect[0] <= p[0] < l[0].rect[2] and l[0].rect[1] <= p[1] < l[0].rect[3]):
            return None
        now = self.a.inspector.at(*l[0].middle)  # is it really still there?
        return l[0] if now and s(now.name) == n else None

    # ----- finding -----
    def _control(self, name):
        kn = [x for x in self.a.inspector.elements(self.expected.hwnd) if x.is_control]
        t = find_control(name, kn)
        if t is None:
            raise Interrupted("look", f"Could not clearly find the button \"{name}\".")
        return t

    def _find_window(self, title):
        l = win.window_list()
        if title.lower() in ("", "active", "current"):
            f = self.a.active()
        else:
            f = find_window(title, l)
        if not f:
            raise Interrupted("look", f"Could not clearly find the window \"{title}\".")
        return f

    # ----- acting -----
    def _remember_click(self, a, p):
        e = self.a.element
        if not (e and e.is_control):  # buttons known to Windows do not have to change visibly themselves
            self.clicks.append((a.what, p))

    def _into_submenu(self, p):
        """Move in horizontally first, like a hand would. Office ignores the click in a submenu if the mouse jumps or comes in diagonally."""
        e, v = self.a.element, win.foreground(); x, y = win.mouse_position()
        if e and v and e.type_ in (50007, 50011) and v.rect[1] <= y < v.rect[3] and not v.rect[0] <= x < v.rect[2] and v.rect[0] <= p[0] < v.rect[2]:
            self.gate.mouse_to(p[0], y); self.gate.sleep(0.1)

    def _after_combo_click(self):
        """Fields with a list (font size) only take keys after a moment, otherwise they get lost."""
        if self.a.element and self.a.element.type_ == 50003:
            self.gate.sleep(0.25); self.combo_t = time.perf_counter()

    def _in_combo(self):
        if time.perf_counter() - self.combo_t < 2:
            self.gate.sleep(0.15)

    def _click(self, a, p, _):
        self._into_submenu(p[0]); self.gate.click(*p[0]); self._remember_click(a, p[0]); self._after_combo_click()

    def _click_name(self, a, p, _):
        self._into_submenu(p[0]); self.gate.click(*p[0]); self._after_combo_click()

    def _double_click(self, a, p, _):
        self.gate.click(*p[0], double=True)

    def _right_click(self, a, p, _):
        self.gate.click(*p[0], right_button=True); self._remember_click(a, p[0])

    def _drag(self, a, p, _):
        self.gate.drag(*p[0], *p[1])

    def _scroll(self, a, *_):
        r = self.expected.rect; x, y = win.mouse_position()
        if not (r[0] < x < r[2] and r[1] < y < r[3]):
            self.gate.mouse_to((r[0] + r[2]) // 2, (r[1] + r[3]) // 2)
        self.gate.scroll(a.args[0], a.args[1]); self.valid = False

    def _key(self, a, *_):
        if self.only_in and a.args[0].lower() == "ctrl+z" and self.expected and fuzz.ratio(*(re.sub(r"^[*•\s]+", "", t).lower() for t in (self.only_in, self.expected.title[:60]))) < 60:
            raise Interrupted("look", f'"{self.expected.title[:60]}" is open here, but that was in "{self.only_in}". Bring the right document to the front first and only undo there. If you cannot find it, tell the user with note')
        self._in_combo()
        if a.args[0].lower() == "enter" and self.expected and self.expected.process.lower() != "excel.exe":
            self.gate.sleep(max(0.0, min(0.4, self.number_t + 0.4 - time.perf_counter())))  # number fields would keep the old value otherwise
        self.gate.key(win.parse_combo(a.args[0]), 0.03)
        if a.args[0].lower() in history.OPPOSITE_KEY:
            a.undo = ["key", history.OPPOSITE_KEY[a.args[0].lower()]]
        if not self._media_only(a):
            self.gate.sleep(0.05)

    def _ready(self, f):
        """Store apps first show only a frame with a splash screen. They can be used once their content is inside."""
        end = time.perf_counter() + 4
        while f.class_name == "ApplicationFrameWindow" and not u.FindWindowExW(f.hwnd, None, "Windows.UI.Core.CoreWindow", None) and time.perf_counter() < end:
            self._check_interrupt(); self.gate.sleep(0.05)

    def _type(self, a, *_):
        f = win.foreground() if self.expected and not self.valid and a.args[0].strip() else None  # a window Claude has not seen yet: does the text arrive there?
        before = self.a.grabber.picture(f.rect) if f else None
        self._write(a)
        end = time.perf_counter() + 1.0
        while before is not None:
            v = win.foreground(); after = self.a.grabber.picture(f.rect)
            if not v or (v.hwnd, v.rect) != (f.hwnd, f.rect) or after.shape != before.shape or (np.abs(after[..., :3].astype(np.int16) - before[..., :3]).max(axis=2) > 24).sum() >= 20:
                break
            if time.perf_counter() > end:
                raise Interrupted("look", "The typed text is not visible in the window, maybe it was not ready yet. Look at what is there and type it again if needed.")
            self.gate.sleep(0.05)

    def _write(self, a):
        t = a.args[0]
        if self.expected and self.expected.dialog and re.match(r"(?i)(?:%userprofile%|[a-z]:)/[^\n]*$", t):
            t = t.replace("/", "\\")  # the Windows save dialog does not take forward slashes
        self._in_combo()
        if "\n" in t and self.expected and safety.chat_window(self.expected):
            for i, line in enumerate(t.split("\n")):  # Enter would send every line on its own here
                if i:
                    self.gate.key(win.parse_combo("shift+enter"), 0.03)
                if line:
                    self.gate.write(line)
        else:
            self.gate.write(t)
        self.number_t = time.perf_counter() if re.fullmatch(r"\d{1,4}(?:[.,]\d+)?", t) else 0.0; self.gate.sleep(0.05)  # otherwise a shortcut right after it arrives as a letter

    def _open(self, a, *_):
        previous = win.foreground(); self.gate.check(); name, is_url = self.start.open_target(a.args[0])
        self.fresh = (name, previous, is_url); self.fresh_t = time.perf_counter(); self.valid = False

    def _tab_only(self, target):
        """In programs with tabs, "this can go" only means the one tab. The whole window only if the user says so."""
        return bool(self.sentence) and target.process.lower() in WITH_TABS and not WHOLE_WINDOW.search(self.sentence)

    def _window(self, a, _, target):
        if a.args[1] == "close" and self._tab_only(target):
            if not win.window_action(self.gate, target.hwnd, "front"):
                raise Interrupted("interrupted", f"Windows does not let \"{target.title}\" come to the front.")
            self.gate.sleep(0.1); self.gate.key(win.parse_combo("ctrl+w")); self.gate.sleep(0.3); self.expected = self.a.active(); self.valid = False
            return
        if a.args[1] in ("left", "right", "maximize", "minimize") and (place := win.placement_of(target.hwnd)):
            a.undo = ["window", target.hwnd, target.pid, place]
        ok = win.window_action(self.gate, target.hwnd, a.args[1])
        if not ok:
            raise Interrupted("interrupted", f"Windows does not let \"{target.title}\" come to the front.")
        n = win.window_from(target.hwnd)  # same window, same place: the picture is still valid
        self.valid = bool(self.valid and self.ctx and n and a.args[1] == "front" and n.hwnd == self.ctx.window.hwnd and n.rect == self.ctx.window.rect)
        if a.args[1] in ("front", "left", "right", "maximize"):
            self.expected = win.window_from(target.hwnd); self.fresh = None
        else:
            end = time.perf_counter() + (0.6 if a.args[1] == "close" else 0.3)
            while time.perf_counter() < end and u.IsWindowVisible(target.hwnd) and not u.IsIconic(target.hwnd):
                self.gate.sleep(0.02)
            if a.args[1] == "close" and u.IsWindowVisible(target.hwnd):
                v = win.foreground()
                if v and v.pid == target.pid and re.search(r"\b(?:save|saving|discard|throw away)\b", self.sentence, re.I):  # otherwise the user answers the program's question
                    raise Interrupted("interrupted", f"\"{target.title}\" is asking something before it closes.")
            self.expected = self.a.active()

    def _new_folder(self, a, *_):
        p = self.start.path_of(a.args[0]); fresh = []
        while p and not os.path.exists(p) and os.path.dirname(p) != p:
            fresh.append(p); p = os.path.dirname(p)
        self.start.new_folder(a.args[0]); a.undo = ["several", [["folder", x] for x in reversed(fresh)]] if fresh else None

    def _move(self, a, *_):
        src = self.start.path_of(a.args[0]); after = self.start.move_file(*a.args); a.undo = ["file", after, src]

    def _timer(self, a, *_):
        self.notify("timer", a.args)

    def _watch(self, a, *_):
        self.notify("watch", a.args)

    def _teach(self, a, *_):
        self.notify("teach", a.args[0] or "")

    def _follow(self, a, *_):
        self.notify("follow", a.args[0] or "")

    def _long_task(self, a, *_):
        self.long = True  # the agent may look more often now, see main._claude

    def _style(self, a, *_):
        """Color of the agent's drawings or clicking speed. Only known values."""
        import router
        kind, value = a.args[0], a.args[1].lower(); allowed = router.CLICK_SPEEDS if kind == "speed" else router.COLORS
        if value not in allowed:
            raise Interrupted("bad_line", f"{kind} only knows: {', '.join(allowed)}")
        self.notify("style", (kind, value))

    def _stop_watching(self, a, *_):
        self.notify("stop_watching", None)

    def _revert(self, a, *_):
        """Takes back a task from the history: does the safe part itself, Claude gets the rest as a task."""
        if a.args[1] is not None:  # several: newest first, skip what was already taken back
            first, last = sorted(a.args); rest, reverse = [], []; nr = [x["nr"] for x in self.history.e if first <= x["nr"] <= last and not x["reverted"] and any(s["kind"] not in history.HARMLESS for s in x["steps"])]
            if not nr:
                raise Interrupted("bad_line", f"there is nothing to take back between {first} and {last}, write history for the whole list")
            for n in reversed(nr):
                b = Action("revert", (n, None)); self.rest = ""; self._revert(b); self.rest and rest.append(self.rest); b.undo and reverse.append(b.undo)
            self.rest = "\n".join(rest); a.undo = ["several", reverse] if reverse else None; return
        x = self.history and self.history.entry(a.args[0])
        if not x or x["reverted"]:
            raise Interrupted("bad_line", f"Task {a.args[0]} was already taken back" if x else f"Task {a.args[0]} is not in the history, write history for the whole list")
        rest, failed_, reverse = [], [], []
        for s in reversed(x["steps"]):
            self.gate.check()
            if s["revert"]:
                try:
                    reverse.append(self._do_opposite(s["revert"]))
                except (Interrupted, OSError) as f:
                    failed_.append(f'{s["what"]}: {f.reason if isinstance(f, Interrupted) else "did not work"}')
            elif s["kind"] not in history.HARMLESS and not (s["kind"] == "window" and s["what"].endswith("front")):
                rest.append(s.get("exact") or s["what"])
        a.undo = ["several", reverse] if reverse else None; self.history.mark_reverted(x); self.valid = False
        if rest or failed_:
            self.only_in = x["place"] if rest else ""
            self.rest = (f'Task {x["nr"]} ("{x["text"][:80]}") is only partly taken back. ' + (f'It started in the window "{x["place"]}". Only press ctrl+z if exactly this document is in front, otherwise you hit something else. If another one is in front, bring this one up first (with tabs, click the tab). ' if x["place"] else "") + (f'This is still up to you, newest first: {"; ".join(rest[:30])}. Check what of it still applies and take it back (ctrl+z, set the old value again, close opened windows, bring back closed tabs with ctrl+shift+t). Do nothing else, and do not close messages of other programs unless they block exactly this document. ' if rest else "") + (f'This did not work: {"; ".join(failed_[:10])}. ' if failed_ else "") + "If something cannot be taken back, tell the user briefly at the end with note.")

    def _do_opposite(self, z):
        """Does the opposite and returns how to take that back again."""
        kind = z[0]
        if kind == "several":
            return ["several", [self._do_opposite(y) for y in reversed(z[1])]]
        if kind == "file":
            if not os.path.exists(z[1]):
                raise Interrupted("look", "is no longer there")
            self.start.move_file(z[1], z[2]); return ["file", z[2], z[1]]
        if kind == "folder":
            if os.path.isdir(z[1]) and os.listdir(z[1]):
                raise Interrupted("look", "there is something in the folder, so it stays")
            os.rmdir(z[1]); return ["new_folder", z[1]]  # only works if it is empty
        if kind == "new_folder":
            self.start.new_folder(z[1]); return ["folder", z[1]]
        if kind == "key" and z[1] in history.OPPOSITE_KEY:
            self.gate.key(win.parse_combo(z[1]), 0.03); self.gate.sleep(0.03); return ["key", history.OPPOSITE_KEY[z[1]]]
        if kind == "window":
            now = win.placement_of(z[1]) if u.IsWindow(z[1]) and win.window_from(z[1]) and win.window_from(z[1]).pid == z[2] else None
            if not now:
                raise Interrupted("look", "the window no longer exists")
            win.set_placement(z[1], z[3]); return ["window", z[1], z[2], now]
        raise Interrupted("look", "unknown")

    def _wait_window(self, a, *_):
        limit = 5 if self.fresh else 2.5; end = time.perf_counter() + limit; self.fresh = None  # a program may take long to start, a dialog does not
        while time.perf_counter() < end:
            self._check_interrupt(); f = win.foreground()
            if f and f.title and fuzz.partial_ratio(a.args[0].lower(), f.title.lower()) >= 85:
                self.expected = f; self.valid = False; self._ready(f); self.wait_calm(self.gate, 1.5)  # a fresh window would swallow the first keys
                return
            self.gate.sleep(0.03)
        raise Interrupted("look", f"Window \"{a.args[0]}\" did not appear. Do not try the same way again: look at what is open now and take another one (menu, other shortcut).")

    def _wait(self, a, *_):
        self.gate.sleep(min(a.args[0], 20))

    def _wait_calm(self, a, *_):
        self.wait_calm(self.gate, 2.0)

    def _note(self, a, *_):
        self.notify("note", a.args[0])

    def _frame(self, a, *_):
        """Frame, circle, arrow or text on the screen. Does not click anything."""
        k = self.ctx
        if not k or not k.sent:
            raise Interrupted("look", "Showing something needs a picture first.")
        x, y, *rest = a.args
        if a.kind == "arrow":
            where_ = (*k.real(x, y), *k.real(*rest))
        else:
            where_ = (*k.real(x, y), *(round(n / k.scale) for n in rest or (0, 0)))
        self.notify("frame", (*where_, a.what, a.kind))

    _arrow = _circle = _label = _frame

    # ----- checking locally -----
    @staticmethod
    def _keys_only(done):
        """Only keys that should change something visible. Saving, copying, sound or cancelling often change nothing in the picture."""
        return bool(done) and all(a.kind == "type" or a.kind == "key" and re.fullmatch(r"[a-z0-9]|num\d|ctrl\+(?:plus|minus|num[+-]|n|t|v)|enter|delete|tab|space", a.args[0]) for a in done)

    def _key_effect(self, done):
        """Not a single pixel changed: the keys went to the wrong area."""
        v = win.foreground()
        if not self.ctx or self.ctx.picture is None or not v or v.hwnd != self.expected.hwnd or v.rect != self.ctx.window.rect:
            return []
        self.gate.sleep(0.25); ox, oy = self.ctx.origin; h, b = self.ctx.picture.shape[:2]; fresh = self.a.grabber.picture((ox, oy, ox + b, oy + h))
        return [] if (np.abs(fresh[..., :3].astype(np.int16) - self.ctx.picture[..., :3]).max(axis=2) > 24).sum() >= 6 else ["The keys " + ", ".join(a.line[:30] for a in done[:4]) + " changed nothing, maybe the wrong area is active"]

    def _effects(self):
        """Compares the surroundings of every click with the picture from before."""
        if not self.ctx or self.ctx.picture is None or not self.valid:
            return []
        v = win.foreground()
        if not v or v.hwnd != self.expected.hwnd or v.rect != self.ctx.window.rect:
            return []  # something obviously happened
        self.gate.sleep(0.15); ox, oy = self.ctx.origin; h, b = self.ctx.picture.shape[:2]
        fresh = self.a.grabber.picture((ox, oy, ox + b, oy + h)); unchanged = []
        counter = {}
        for _, p in self.clicks:
            counter[p] = counter.get(p, 0) + 1
        for what, p in self.clicks:
            if counter[p] % 2 == 0:
                continue  # switched on and off again
            x, y = p[0] - ox, p[1] - oy; s = np.s_[max(0, y - 14):y + 15, max(0, x - 14):x + 15, :3]
            if (np.abs(fresh[s].astype(np.int16) - self.ctx.picture[s]).max(axis=2) > 24).sum() < 6:
                unchanged.append(what)
        big = (np.abs(fresh[::4, ::4, :3].astype(np.int16) - self.ctx.picture[::4, ::4, :3]).max(axis=2) > 24).mean()
        return [] if len(self.clicks) == 1 and big > 0.002 else unchanged


def find_control(name, controls):
    """Button by name, only if there is exactly one match."""
    n = safety.plain(name).strip()
    exact = [x for x in controls if safety.plain(x.name).strip() == n]
    if not exact:
        exact = [x for x in controls if fuzz.ratio(n, safety.plain(x.name)) >= 88]
    if not exact and len(n) >= 4:
        exact = [x for x in controls if re.search(rf"\b{re.escape(n)}\b", safety.plain(x.name)) and len(x.name) < 60]
    positions = {x.middle for x in exact}
    return exact[0] if len(positions) == 1 else None


def find_window(title, items_):
    t = title.lower()
    for f in (lambda x: x.title.lower() == t, lambda x: t in x.title.lower(), lambda x: fuzz.partial_ratio(t, x.title.lower()) >= 88 or fuzz.ratio(t, x.process.lower().removesuffix(".exe")) >= 80):
        l = [x for x in items_ if f(x)]
        if len(l) == 1 or (l and len({x.title for x in l}) == 1):
            return l[0]
        if l:
            return None if len({x.process for x in l}) > 1 else l[0]
    return None


# ---------- programs, folders, addresses ----------
FOLDERS = {"desktop": "{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}", "downloads": "{374DE290-123F-4565-9164-39C4925E467B}", "documents": "{FDD39AD0-238F-46AF-ADB4-6C85480369C7}",
          "pictures": "{33E28130-4E1E-4676-835A-98395C3BC3BB}", "music": "{4BD8D571-6D19-48D3-BE97-422220080E43}", "videos": "{18989B1D-99B5-455B-841C-AB7C74E4DDFC}"}
FOLDER_ALIASES = {"photos": "pictures", "images": "pictures", "my documents": "documents", "download": "downloads", "movies": "videos"}
SITES = {"youtube": "https://www.youtube.com", "google": "https://www.google.com", "gmail": "https://mail.google.com", "wikipedia": "https://en.wikipedia.org", "github": "https://github.com", "claude": "https://claude.ai", "netflix": "https://www.netflix.com", "google maps": "https://maps.google.com"}
ALIASES = {"calc": "calculator", "explorer": "file explorer", "files": "file explorer", "chrome": "google chrome", "edge": "microsoft edge", "browser": "google chrome", "internet": "google chrome", "the internet": "google chrome"}
SYSTEM_APPS = {"calculator": "microsoft.windowscalculator", "notepad": "microsoft.windowsnotepad", "settings": "windows.immersivecontrolpanel", "file explorer": "microsoft.windows.explorer", "paint": "microsoft.paint", "photos": "microsoft.windows.photos"}  # their names depend on the language of Windows, these IDs do not
ALLOWED_FILES = {".pdf", ".txt", ".md", ".docx", ".xlsx", ".pptx", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".mp3", ".wav", ".flac", ".mp4", ".mkv", ".flp", ".blend", ".csv"}


WITH_TABS = safety.BROWSER | {"notepad.exe", "explorer.exe"}
WHOLE_WINDOW = re.compile(r"\bwindows?\b|browser|program|\bapp\b|everything|\ball\b|chrome|edge|firefox|brave|opera|vivaldi|notepad|explorer|internet", re.I)
NOT_TEXT = {50000, 50002, 50005, 50011, 50013, 50019, 50031}  # button, check box, link, menu, radio button, tab


class Ambiguous(Interrupted):
    pass


DAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
MONTHS = "January February March April May June July August September October November December".split()


def pc_status():
    """What is often not visible on the screen: time, free space, battery."""
    import psutil, shutil
    t = [time.strftime("%Y-%m-%d %H:%M, ") + DAYS[time.localtime().tm_wday]]
    for p in psutil.disk_partitions():
        if "fixed" in p.opts:
            try:
                d = shutil.disk_usage(p.mountpoint); t.append(f"{p.mountpoint[:2]} {d.free / 1e9:.0f} of {d.total / 1e9:.0f} GB free")
            except OSError:
                pass
    a = psutil.sensors_battery(); return "; ".join([*t, *([f"battery {a.percent:.0f}%"] if a else [])])


def new_downloads(starter, count=8):
    """What arrived in the download folder in the last 24 hours. Unfinished downloads are recognized by their ending."""
    p = starter.known_folder("Downloads"); t = []
    try:
        for d in os.scandir(p):
            s = d.stat()
            if time.time() - s.st_mtime < 86400 and d.name.lower() != "desktop.ini":
                t.append((s.st_mtime, f'{d.name[:60]} ({"STILL LOADING, " if d.name.lower().endswith((".crdownload", ".part", ".partial", ".tmp", ".download")) else ""}{s.st_size / 1e6:.1f} MB, {(time.time() - s.st_mtime) / 60:.0f} min ago)'))
    except (OSError, TypeError):
        pass
    return "; ".join(x for _, x in sorted(t, reverse=True)[:count])


NOT_A_PROGRAM = re.compile(r"(?i)\b(?:help|guide|handbook|documentation|docs|manuals?|faqs?|release notes|license|getting started|what's new|more|info|introduction|website|on the web|support|feedback|sample|prompt|powershell|terminal|run|wsl|kali|git (?:cmd|bash)|verifier|sdk|kit|tools?|odbc|iscsi|services|component services|registry editor|firewall|security|diagnostics?|performance monitor|resource monitor|event viewer|task scheduler|computer management|system configuration|system information|recorder|telemetry\w*|bug report|logs and errors|remove|uninstall|speed test|install\w*|virtual network|gpuview|idle|(?:32|64)[ -]bit|language (?:settings|preferences)|report a problem|recording manager|cert)\b|\(\d\)|\(x86\)|꞉")


def program_list(names):
    """What the user can open, without help pages and system parts. Claude uses it to choose the right program."""
    return ", ".join([n for n in sorted(names, key=str.lower) if not NOT_A_PROGRAM.search(n)][:200])


class Starter:
    """Finds and opens programs, folders and web pages."""

    def __init__(self, cfg=None):
        self.cfg = cfg or {}; self.apps = {}; self.here = ""  # folder in the Explorer window the user is in

    def load(self):
        import comtypes.client
        comtypes.CoInitializeEx(0)
        o = comtypes.client.CreateObject("Shell.Application", dynamic=True).NameSpace("shell:AppsFolder").Items()
        self.apps = {}
        for i in range(o.Count):
            x = o.Item(i)
            if not re.search(r"(?i)uninstall", x.Name):
                self.apps[x.Name] = x.Path
        import brain
        brain.INSTALLED_PROGRAMS = program_list(self.apps)

    @staticmethod
    def known_folder(name):
        name = FOLDER_ALIASES.get(name.lower(), name.lower())
        if name not in FOLDERS:
            return None
        import uuid
        g = (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID(FOLDERS[name]).bytes_le); p = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(p)):
            return None
        try:
            return p.value
        finally:
            ctypes.windll.ole32.CoTaskMemFree(p)

    def path_of(self, text):
        if re.match(r"\s*[\\/]{2}", text):
            return None  # no network paths, those would be other computers
        t = text.strip().strip("/\\").replace("\\", "/"); first_time, _, rest = t.partition("/"); b = self.known_folder(first_time)
        if b:
            return os.path.normpath(os.path.join(b, rest))
        if os.path.isabs(text):
            return os.path.normpath(text)
        p = os.path.normpath(os.path.join(self.here, t)) if self.here and t and ".." not in t else ""
        return p if p and os.path.exists(p) else None

    def short(self, p):
        """C:\\Users\\...\\Documents\\Letters -> Documents/Letters"""
        for n in FOLDERS:
            b = self.known_folder(n)
            if b and os.path.normcase(p + os.sep).startswith(os.path.normcase(b + os.sep)):
                return (n.capitalize() + "/" + os.path.relpath(p, b).replace("\\", "/")).removesuffix("/.")
        return p.replace("\\", "/")

    def open_file(self, window):
        """The file in the window title, found again in Windows' list of recent files. (short path, folder for the dialog) or None."""
        try:
            name = re.split(r"\s[-–—]\s", window.title.lstrip("*● "))[0].strip(); o = pathlib.Path(os.environ["APPDATA"]) / "Microsoft/Windows/Recent"
            if not name or re.search(r'[\\/:*?"<>|]', name):
                return None
            l = [x for x in o.glob("*.lnk") if x.stem.lower() == name.lower() or os.path.splitext(x.stem)[0].lower() == name.lower()]
            if len(l) != 1:
                return None
            import comtypes, comtypes.client
            try:
                comtypes.CoInitializeEx(0)
            except OSError:
                pass  # already set up in this thread
            p = comtypes.client.CreateObject("WScript.Shell", dynamic=True).CreateShortcut(str(l[0])).TargetPath
            if not os.path.isfile(p):
                return None
            folder = os.path.dirname(p); home = os.path.expanduser("~")
            if os.path.normcase(folder + os.sep).startswith(os.path.normcase(home + os.sep)):
                folder = "%USERPROFILE%" + folder[len(home):]
            return self.short(p), folder.replace("\\", "/")
        except Exception as x:
            usage_log.write("error", where="Open file", text=type(x).__name__); return None

    def open_folder(self, window):
        """Which folder does the Explorer window show? Written short, for example Documents/Letters. Otherwise ''."""
        self.here = ""
        if not window or window.process.lower() != "explorer.exe":
            return ""
        try:
            import comtypes, comtypes.client
            try:
                comtypes.CoInitializeEx(0)
            except OSError:
                pass  # already set up in this thread
            result = []
            everything = comtypes.client.CreateObject("Shell.Application", dynamic=True).Windows()
            for i in range(everything.Count):
                x = everything.Item(i)
                if x and x.HWND == window.hwnd:
                    result.append((x.LocationName, x.Document.Folder.Self.Path))  # every tab is its own entry
            result = [p for n, p in result if window.title.startswith(n)] or [p for _, p in result]
            if len(set(result)) != 1 or not os.path.isdir(result[0]):
                return ""
            self.here = result[0]
            return self.short(result[0])
        except Exception as x:
            usage_log.write("error", where="Open folder", text=repr(x)); return ""

    def installed(self, name):
        """Is exactly this program on this PC? Then it goes before the web page with the same name."""
        n = safety.plain(name).strip(); return any(safety.plain(a).strip() == n for a in self.apps)

    def find_app(self, name):
        """Returns (match, suggestions). With two similar matches the user is asked."""
        own = {safety.plain(a): b for a, b in self.cfg.get("programs", {}).items()}
        n = safety.plain(name).strip(); n = safety.plain(own.get(n, ALIASES.get(n, n)))
        s = {safety.plain(a): a for a in self.apps}
        if n in s:
            return s[n], []
        if n in SYSTEM_APPS and (e := next((a for a, b in self.apps.items() if b.lower().startswith(SYSTEM_APPS[n])), None)):
            return e, []  # Windows in another language
        core = re.sub(r"\s*\b(?:desktop|windows)?[\s-]*(?:app|program|application|software)$", "", n).strip()  # "Claude desktop app" means the program Claude
        if core and core in s:
            return s[core], []
        n = core or n
        word = [a for a in s if re.search(rf"\b{re.escape(n)}\b", a)]
        short = [a for a in word if a.startswith(n)] or word
        if len(short) == 1:
            return s[short[0]], []
        if len(short) > 1:
            versions = [a for a in short if re.fullmatch(rf"{re.escape(n)}[\s\d.]*", a)]
            if len(versions) == 1:
                return s[versions[0]], []
            return None, [s[a] for a in (versions or short)[:4]]
        t = rf.extract(n, list(s), scorer=fuzz.WRatio, limit=3, score_cutoff=82) if len(n.split()) <= 4 else []
        t = [x for x in t if len(n) <= 1.5 * len(x[0]) + 2]  # a whole sentence is not a program name
        if t and (len(t) == 1 or t[0][1] - t[1][1] >= 6):
            return s[t[0][0]], []
        return None, [s[x[0]] for x in t]

    def open_target(self, what):
        """Returns (name for finding the window, is it a web page)."""
        t = what.strip()
        if re.match(r"https?://\S+$", t):
            os.startfile(t); return t, True
        if t.lower() in SITES and not self.installed(t):
            os.startfile(SITES[t.lower()]); return t, True
        p = self.path_of(t)
        if p:
            if os.path.isdir(p):
                os.startfile(p); return os.path.basename(p), False
            if os.path.isfile(p) and os.path.splitext(p)[1].lower() in ALLOWED_FILES:
                os.startfile(p); return os.path.splitext(os.path.basename(p))[0], False
            raise Interrupted("look", f"The folder or file \"{t}\" does not exist.")
        app, ago = self.find_app(t)
        if app:
            os.startfile("shell:AppsFolder\\" + self.apps[app]); return app, False
        if ago:
            raise Ambiguous("ask", "Which one do you mean: " + " or ".join(ago) + "?")
        if os.path.splitext(t)[1].lower() in ALLOWED_FILES - {".md"} or os.path.splitext(t)[1].lower() in (".doc", ".xls", ".ppt", ".zip", ".exe", ".html", ".json", ".log"):
            raise Interrupted("look", f"I can't find the file \"{t}\". Open it in the picture with a double-click or give the full path.")
        if re.fullmatch(r"(?:[\w-]+\.)+[a-zA-Z]{2,}(?:/\S*)?", t):
            os.startfile("https://" + t); return t, True
        if re.match(r"\w[\w.-]+:(?![\\/])", t.strip()):
            raise Interrupted("bad_line", f"Addresses like \"{t[:30]}\" do not work. Open the program and use its search field or buttons")
        raise Interrupted("error", f"I can't find a program called \"{t}\".")

    def move_file(self, what, where_to):
        """Moves a file or folder into another folder or gives it a new name. Never overwrites, only inside the user's own folders."""
        src = self.path_of(what)
        if not src or not os.path.exists(src):
            raise Interrupted("look", f"\"{what}\" does not exist. Use the exact name with its folder.")
        after = self.path_of(where_to) or (os.path.join(os.path.dirname(src), where_to) if not re.search(r"[\\/:]|^\.+$", where_to) else None)
        home = [os.path.normcase(os.path.realpath(b)) + os.sep for b in map(self.known_folder, FOLDERS) if b]
        is_own = lambda p: any(os.path.normcase(os.path.realpath(p)).startswith(h) for h in home)
        if not after or not is_own(src) or not (is_own(after) or os.path.normcase(os.path.realpath(after)) + os.sep in home):
            raise Interrupted("forbidden", "I only move files inside your own folders.")
        if os.path.isdir(after) and os.path.normcase(after) != os.path.normcase(src):
            after = os.path.join(after, os.path.basename(src))
        elif os.path.isfile(src) and os.path.splitext(src)[1].lower() != os.path.splitext(after)[1].lower():
            after += os.path.splitext(src)[1]  # the file ending always stays
        if os.path.exists(after) and os.path.normcase(after) != os.path.normcase(src):
            raise Interrupted("look", f"\"{os.path.basename(after)}\" already exists there. I do not overwrite anything.")
        if not os.path.isdir(os.path.dirname(after)):
            raise Interrupted("look", f"The folder \"{os.path.dirname(where_to)}\" does not exist. Create it first with new_folder.")
        try:
            shutil.move(src, after)
        except (OSError, shutil.Error) as f:
            raise Interrupted("look", f"\"{os.path.basename(src)}\" could not be moved, maybe it is still open ({type(f).__name__}).")
        return after

    def new_folder(self, text):
        p = self.path_of(text); home = os.path.normcase(os.path.expanduser("~"))
        if not p or not os.path.normcase(p).startswith((home + os.sep, *[os.path.normcase(b) + os.sep for b in map(self.known_folder, FOLDERS) if b])):
            raise Interrupted("forbidden", f"I only create folders inside your own folders, not in \"{text}\".")
        os.makedirs(p, exist_ok=True)
        return p
