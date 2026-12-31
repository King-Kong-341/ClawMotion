"""Watches along and briefly remembers what the user does. Only in memory, never on the disk.
Nothing of it goes to Claude until the user asks about it or explicitly wants the agent to watch."""
import io, threading, time
from collections import deque
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import usage_log, safety, win
from win import u

MEMORY_SECONDS = 300       # seconds, how far back the memory reaches
PICTURES = 60       # at most this many small pictures
TILE = (640, 360)


def ago(s):
    return f"{s:.0f} s ago" if s < 90 else f"{s / 60:.0f} min ago"


class Observer:
    def __init__(self, eyes, working=lambda: False, clicked_at=lambda position: None):
        self.clicked_at = clicked_at; self.a = eyes; self.working = working; self.film = deque(maxlen=PICTURES); self.log = deque(maxlen=80); self.mutex = threading.Lock(); self.window = {}; self.front = None; self.counter = 0; self.pause = False; self.end = False; self.lesson = None

    # ----- collecting -----
    def _name(self, f):
        return "(private)" if safety.is_private_app(f, self.a.cfg) else f"{f.title[:70]} ({f.process})"

    def record(self, what):
        with self.mutex:
            if self.log and self.log[-1][1] == what and time.time() - self.log[-1][0] < 3:
                return
            self.log.append((time.time(), what, self.working())); self.counter += 1

    def picture(self, bgra):
        """The watcher reports a real change: keep a small picture of it."""
        now = time.time(); h, b = bgra.shape[:2]
        if self.pause or self.film and now - self.film[-1][0] < 0.7 or not self.a.may_send((0, 0, b, h)):
            return
        img = Image.fromarray(np.ascontiguousarray(bgra[::2 if b > 1900 else 1, ::2 if b > 1900 else 1, 2::-1])); img.thumbnail((960, 540)); p = io.BytesIO(); img.save(p, "JPEG", quality=80)
        with self.mutex:
            self.film.append((now, p.getvalue()))
        self.counter += 1

    def run_loop(self):
        """Own thread: which windows come, go and are in front, and what the user clicks. What is typed is never kept. Shortcuts are only noticed during a lesson (teaching.py)."""
        down = False; upcoming = 0.0
        while not self.end:
            time.sleep(0.02)
            if self.pause:
                continue
            try:
                d = bool(u.GetAsyncKeyState(1) & 0x8000)
                if d and not down and not self.working():
                    self.clicked_at(win.mouse_position()); self._click()
                down = d
                if self.lesson:
                    self.lesson.keys(win.foreground())
                if time.monotonic() >= upcoming:
                    upcoming = time.monotonic() + 0.3; self._window()
            except Exception as x:
                usage_log.write("error", where="Observing", text=type(x).__name__); time.sleep(2)

    def _click(self):
        x, y = win.mouse_position(); e = self.a.inspector.at(x, y); f = win.foreground()
        if self.lesson:
            import teaching
            self.lesson.click(e, bool(e) and e.type_ == 50007 and self.a.inspector.is_menu_entry(x, y), f, teaching.place(x, y))
        if f and not safety.is_private_app(f, self.a.cfg) and e and e.name and not e.password and len(e.name) < 80:
            self.record(f'Click on "{e.name[:60]}" in {f.title[:50]}')

    def _window(self):
        now = {f.hwnd: self._name(f) for f in win.window_list() if f.title}; old, self.window = self.window, now; v = win.foreground()
        if self.lesson and v:
            self.lesson.in_front(v)
        if old:
            for h in now.keys() - old.keys():
                self.record("New window: " + now[h])
            for h in old.keys() - now.keys():
                self.record("Closed: " + old[h])
        if v and v.hwnd in now:
            state = (v.hwnd, now[v.hwnd])
            if self.front and state != self.front:
                self.record(("Same window now: " if state[0] == self.front[0] else "Brought to the front: ") + state[1])
            self.front = state

    def clear_all(self):
        with self.mutex:
            self.film.clear(); self.log.clear()

    # ----- telling -----
    def lines_(self, seconds=MEMORY_SECONDS, count=10):
        """What the user did themselves, newest last. What the agent did is already in the history."""
        now = time.time()
        with self.mutex:
            l = [x for x in self.log if now - x[0] < seconds and not x[2]][-count:]
        return "\n".join(f"{ago(now - t)}: {w}" for t, w, _ in l)

    def replay(self, seconds=90, count=6, since=None):
        """The most important recent pictures on one sheet, in order. (bytes, type) or None."""
        offset = since if since is not None else time.time() - seconds
        with self.mutex:
            f = [x for x in self.film if x[0] >= offset] or list(self.film)[-1:]
        if not f:
            return None
        if len(f) > count:  # evenly spread, first and last always included
            f = [f[round(i * (len(f) - 1) / (count - 1))] for i in range(count)]
        sp = 1 if len(f) <= 2 else 2; b, h = tile = (960, 540) if len(f) <= 2 else TILE; sheet = Image.new("RGB", (sp * b, -(-len(f) // sp) * h)); z = ImageDraw.Draw(sheet); now = time.time()
        try:
            transcriber = ImageFont.truetype("segoeuib.ttf", 20)
        except OSError:
            transcriber = ImageFont.load_default()
        for i, (t, raw) in enumerate(f):
            img = Image.open(io.BytesIO(raw)); img.thumbnail(tile); x, y = i % sp * b, i // sp * h; sheet.paste(img, (x, y)); text = f" {i + 1}: {ago(now - t)} "
            z.rectangle((x, y, x + z.textlength(text, transcriber), y + 28), fill="black"); z.text((x, y), text, fill="yellow", font=transcriber)
        p = io.BytesIO(); sheet.save(p, "JPEG", quality=85); return p.getvalue(), "image/jpeg"
