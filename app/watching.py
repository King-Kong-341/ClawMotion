"""Screen watcher: capture, changes, windows, buttons, text recognition. All local, 0 tokens."""
import ctypes, io, os, queue, sys, threading, time
from collections import deque
from concurrent.futures import Future, TimeoutError as FutureTimeout
from ctypes import wintypes as w
from dataclasses import dataclass, field
import numpy as np
from PIL import Image
import safety, win
from win import u


def _load_comtypes():
    sys.coinit_flags = 0  # MTA mode, must be set before the first import
    import comtypes  # noqa: F401


_t = threading.Thread(target=_load_comtypes)  # do not load it in the main thread, the interface needs that one
_t.start(); _t.join()


# ---------- capture ----------
class Capture:
    """Pictures only in memory. dxcam for the main monitor, otherwise GDI."""

    def __init__(self):
        self.lock = threading.Lock(); self.cam = None; self.whole = None; self.retry_at = 0.0; self.fresh = 0

    def _grab(self):
        if self.cam is None and time.monotonic() > self.retry_at:
            self.retry_at = time.monotonic() + 10
            try:
                import dxcam
                self.cam = dxcam.create(output_color="BGRA", processor_backend="numpy"); self.whole = None
            except Exception:
                self.cam = None
        if self.cam is not None:
            try:
                b = self.cam.grab()
                if b is not None:
                    self.whole = b; self.fresh += 1
                return self.whole
            except Exception:
                self.cam = None; self.whole = None
        return None

    def picture(self, rect):
        """BGRA region in physical pixels (copy)."""
        l, o, r, bottom_ = rect
        with self.lock:
            v = self._grab()
            if v is not None and l >= 0 and o >= 0 and r <= v.shape[1] and bottom_ <= v.shape[0]:
                return v[o:bottom_, l:r].copy()
        from PIL import ImageGrab
        a = np.asarray(ImageGrab.grab(bbox=(l, o, r, bottom_), all_screens=True).convert("RGBA"))
        return a[:, :, [2, 1, 0, 3]].copy()


# ---------- text recognition ----------
@dataclass(frozen=True)
class Word:
    text: str
    x: int
    y: int
    b: int
    h: int


_START_LOCK = threading.Lock()  # never start Windows interfaces at the same time


class _Worker:
    """Runs calls in its own thread. If something does not answer in time, work goes on without it."""

    def __init__(self, name, start):
        self.q = queue.Queue(); self.start = start
        threading.Thread(target=self._loop, daemon=True, name=name).start()

    def _loop(self):
        status_ = None
        while status_ is None:
            try:
                with _START_LOCK:
                    status_ = self.start()
            except Exception:
                time.sleep(0.3)
        while True:
            fn, fu = self.q.get()
            if fu.set_running_or_notify_cancel():
                try:
                    fu.set_result(fn(status_))
                except BaseException as e:
                    fu.set_exception(e)

    def call(self, fn, deadline=0.5):
        fu = Future(); self.q.put((fn, fu))
        try:
            return fu.result(deadline)
        except FutureTimeout:
            fu.cancel(); return None
        except Exception:
            return None


def _ocr_start():
    import winrt.runtime as r
    r.init_apartment(r.MTA)
    from winrt.windows.globalization import Language
    from winrt.windows.media.ocr import OcrEngine
    e = OcrEngine.try_create_from_language(Language("en-US")) or OcrEngine.try_create_from_user_profile_languages()
    return e


class TextRecognition:
    def __init__(self):
        self.f = _Worker("OCR", _ocr_start)

    def parse(self, picture, origin_=(0, 0), big=1, deadline=1.0):
        if picture is None or min(picture.shape[:2]) < 8:
            return []
        if big > 1:
            picture = np.asarray(Image.fromarray(picture).resize((picture.shape[1] * big, picture.shape[0] * big), Image.BICUBIC))

        def perform(e):
            from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
            from winrt.windows.storage.streams import DataWriter
            d = DataWriter(); d.write_bytes(np.ascontiguousarray(picture).tobytes())
            r = e.recognize_async(SoftwareBitmap.create_copy_from_buffer(d.detach_buffer(), BitmapPixelFormat.BGRA8, picture.shape[1], picture.shape[0])).get()
            return [[Word(x.text, int(x.bounding_rect.x / big) + origin_[0], int(x.bounding_rect.y / big) + origin_[1], int(x.bounding_rect.width / big), int(x.bounding_rect.height / big)) for x in z.words] for z in r.lines]
        return self.f.call(perform, deadline) or []


# ---------- buttons through UI Automation ----------
@dataclass(frozen=True)
class Control:
    name: str
    type_: int
    rect: tuple
    password: bool = False
    unknown: bool = False

    @property
    def middle(self):
        return (self.rect[0] + self.rect[2]) // 2, (self.rect[1] + self.rect[3]) // 2

    @property
    def is_control(self):
        return self.type_ in CONTROLS


CONTROLS = {50000, 50002, 50003, 50004, 50005, 50007, 50011, 50013, 50015, 50016, 50019, 50024, 50031}
TEXT_TYPES = {50020, 50017, 50026}


def _uia_start():
    import comtypes, comtypes.client
    comtypes.CoInitializeEx(0)
    comtypes.client.GetModule("UIAutomationCore.dll")
    from comtypes.gen import UIAutomationClient as U
    a = comtypes.CoCreateInstance(U.CUIAutomation8._reg_clsid_, interface=U.IUIAutomation2, clsctx=1)
    a.ConnectionTimeout = 500; a.TransactionTimeout = 500
    c = a.CreateCacheRequest()
    for p in (30005, 30003, 30001, 30019, 30010, 30022):
        c.AddProperty(p)
    return a, c, U


def _control(e):
    r = e.CachedBoundingRectangle
    return Control((e.CachedName or "").strip()[:120], e.CachedControlType, (r.left, r.top, r.right, r.bottom), bool(e.CachedIsPassword))


class Inspector:
    def __init__(self):
        self.big = _Worker("UIA window", _uia_start); self.small = _Worker("UIA point", _uia_start)

    def elements(self, hwnd, deadline=0.5):
        def perform(z):
            a, c, _ = z
            bed = a.CreatePropertyCondition(30022, False)  # only what is not outside the window
            arr = a.ElementFromHandle(hwnd).FindAllBuildCache(4, bed, c); result = []
            for i in range(min(arr.Length, 1500)):
                x = _control(arr.GetElement(i))
                if x.name and x.rect[2] > x.rect[0] and (x.type_ in CONTROLS or x.type_ in TEXT_TYPES):
                    result.append(x)
            return result
        return self.big.call(perform, deadline) or []

    def at(self, x, y, deadline=0.2):
        return self.small.call(lambda z: _control(z[0].ElementFromPointBuildCache(z[2].tagPOINT(x, y), z[1])), deadline)

    def is_menu_entry(self, x, y, deadline=0.2):
        """Modern Windows programs report the entries of their side menu as list items. Their inner name tells them apart from files and chats."""
        def perform(z):
            e = z[0].ElementFromPoint(z[2].tagPOINT(x, y)); walker = z[0].ControlViewWalker
            for _ in range(4):
                if not e or e.CurrentControlType == 50007:
                    break
                e = walker.GetParentElement(e)
            return bool(e) and "NavigationViewItem" in (e.CurrentClassName or "")
        return bool(self.small.call(perform, deadline))

    def focus(self, deadline=0.5):
        k = self.small.call(lambda z: _control(z[0].GetFocusedElementBuildCache(z[1])), deadline)
        return k or Control("", 0, (0, 0, 0, 0), False, True)


# ---------- detecting changes ----------
WIDE, HIGH, FX, FY = 640, 360, 40, 20


def small_gray(bgra):
    """640x360 grayscale."""
    h, b = bgra.shape[:2]
    g = bgra[:, :, 1] if b < 2 * WIDE else bgra[::max(1, h // HIGH // 2), ::max(1, b // WIDE // 2), 1]
    return np.asarray(Image.fromarray(np.ascontiguousarray(g)).resize((WIDE, HIGH), Image.BOX), dtype=np.int16)


class ChangeDetector:
    """Gets pictures with a time stamp and only reports real changes that have settled.

    Events: ("new", cells), ("unrest_on", cells), ("unrest_off", cells). cells is a 20x40 table of booleans."""

    def __init__(self):
        self.ago = None; self.calm = None; self.history = deque(); self.unrest = np.zeros((FY, FX), bool); self.pending = None
        self.since = self.last_change = 0.0; self.reported = deque(); self.moving = False; self.start = None

    @staticmethod
    def cells(a, b):
        d = np.abs(a - b) > 24
        return d.reshape(FY, HIGH // FY, FX, WIDE // FX).sum(axis=(1, 3)) >= 6

    @staticmethod
    def widen(m):
        p = np.pad(m, 1); return np.logical_or.reduce([p[1 + i:FY + 1 + i, 1 + j:FX + 1 + j] for i in (-1, 0, 1) for j in (-1, 0, 1)])

    def picture(self, g, t):
        if self.ago is None:
            self.ago = self.calm = g; self.start = t
            return []
        result = []; now = self.cells(g, self.ago); self.ago = g; self.moving = bool(now.any())
        self.history.append((t, now))
        while self.history and t - self.history[0][0] > 2.0:
            self.history.popleft()
        if t - self.start >= 1.0:
            share = np.mean([f for _, f in self.history], axis=0)
            fresh = self.widen(share > 0.4)
            on, off = fresh & ~self.unrest, self.unrest & ~fresh
            if fresh.any() and not self.unrest.any():
                result.append(("unrest_on", fresh.copy()))
            if self.unrest.any() and not fresh.any():
                result.append(("unrest_off", self.unrest.copy()))
            if off.any():  # what was flickering just now counts as the new calm state from here on
                m = np.kron(off, np.ones((HIGH // FY, WIDE // FX), bool)); self.calm = np.where(m, g, self.calm)
            self.unrest = fresh
        idle = now & ~self.unrest
        if idle.any():
            if self.pending is None:
                self.pending = t
            self.last_change = t
        if self.pending is not None and (t - self.last_change >= 0.3 or t - self.pending >= 2.0):
            d = self.cells(g, self.calm) & ~self.unrest; self.pending = None
            while self.reported and t - self.reported[0][0] > 10:
                self.reported.popleft()
            blinking = d.sum() <= 2 and any((m & d).sum() == d.sum() for _, m in self.reported)
            m = np.kron(self.unrest, np.ones((HIGH // FY, WIDE // FX), bool)); self.calm = np.where(m, self.calm, g)
            if d.any():
                self.reported.append((t, d))
                if not blinking:
                    result.append(("new", d))
        return result


# ---------- current state ----------
@dataclass
class Snapshot:
    window: object = None
    controls: list = field(default_factory=list)
    texts: list = field(default_factory=list)
    time_: float = 0.0


@dataclass
class Context:
    """The picture that all coordinates of one sequence refer to."""
    window: object
    origin: tuple = (0, 0)
    scale: float = 1.0
    size: tuple = (0, 0)
    picture: object = None          # original in full resolution, only local
    controls: list = field(default_factory=list)
    sent: bool = False       # has Claude seen a picture?
    full: bool = False           # whole screen instead of only the active window

    def real(self, x, y):
        return round(self.origin[0] + x / self.scale), round(self.origin[1] + y / self.scale)

    def in_picture(self, px, py):
        return round((px - self.origin[0]) * self.scale), round((py - self.origin[1]) * self.scale)


def _png(img):
    p = io.BytesIO(); img.save(p, "PNG", compress_level=1); return p.getvalue()


def _small_as_png(img):
    """Does the picture fit into a small PNG? Estimated from narrow strips, packing all of it twice takes too long."""
    if img.height < 200:
        return True
    a = np.asarray(img); n = a.shape[0] // 12; return len(_png(Image.fromarray(np.concatenate([a[i * n:i * n + 8] for i in range(12)])))) * a.shape[0] / 96 < 260_000


def pack_picture(bgra, max_b=1280, max_h=720):
    """Shrinks to at most 1280x720. Returns (bytes, type, scale, size)."""
    h, b = bgra.shape[:2]; f = min(1.0, max_b / b, max_h / h)
    img = Image.frombuffer("RGB", (b, h), np.ascontiguousarray(bgra), "raw", "BGRX", 0, 1)
    if f < 1:
        img = img.resize((round(b * f), round(h * f)), Image.LANCZOS)
    p = _png(img) if _small_as_png(img) else None; type_ = "image/png"
    if p is None or len(p) > 200_000:  # uploading takes time. Full color resolution keeps small text sharp
        q = io.BytesIO(); img.save(q, "JPEG", quality=90, subsampling=0); p = q.getvalue(); type_ = "image/jpeg"
    return p, type_, f, img.size


class Eyes:
    """Immediate lookups for the executor and for Claude."""

    def __init__(self, cfg=None):
        self.cfg = cfg or {}; self.grabber = Capture(); self.ocr = TextRecognition(); self.inspector = Inspector(); self.last_window = None; self.element = None

    def active(self):
        """Foremost window of another program (the agent's own bar does not count)."""
        f = win.foreground()
        if f and f.pid != os.getpid() and f.title:
            self.last_window = f; return f
        if f and f.pid == os.getpid() or not f:
            l = win.window_list(False)
            return next((x for x in l if self.last_window and x.hwnd == self.last_window.hwnd), l[0] if l else None)
        return f

    def may_send(self, rect, own_hwnd=None):
        """Is no private app visible in this region?"""
        for f in win.window_list(False):
            if safety.is_private_app(f, self.cfg):
                l, o, r, bottom_ = f.rect
                if l < rect[2] and r > rect[0] and o < rect[3] and bottom_ > rect[1]:
                    return False
            if own_hwnd and f.hwnd == own_hwnd:
                break  # what is behind it is covered
        return True

    def context(self, window=None, region=None, controls=None, full=False):
        f = window or self.active()
        if not f:
            return None
        l, o, r, bottom_ = f.rect; vx, vy, vb, vh = (u.GetSystemMetrics(i) for i in (76, 77, 78, 79))
        l, o, r, bottom_ = (vx, vy, vx + vb, vy + vh) if full else (max(l, vx), max(o, vy), min(r, vx + vb), min(bottom_, vy + vh))
        if region:
            l, o, r, bottom_ = max(l, region[0]), max(o, region[1]), min(r, region[2]), min(bottom_, region[3])
        if r - l < 8 or bottom_ - o < 8:
            return None
        k = Context(f, (l, o), min(1.0, 1280 / (r - l), 720 / (bottom_ - o)), controls=self.inspector.elements(f.hwnd) if controls is None else controls, full=full)
        k.picture = self.grabber.picture((l, o, r, bottom_)); k.size = (round((r - l) * k.scale), round((bottom_ - o) * k.scale))
        return k

    def names_at(self, x, y):
        """Label at a point: UI Automation first, otherwise text recognition around it."""
        e = self.inspector.at(x, y); result = []; self.element = e
        if e and e.name and (e.type_ in CONTROLS or e.type_ in TEXT_TYPES or e.type_ == 50006) and (e.rect[2] - e.rect[0]) * (e.rect[3] - e.rect[1]) < 250_000:
            result.append(e.name)
        if not result:
            r = (x - 130, y - 26, x + 130, y + 26)
            for line in self.ocr.parse(self.grabber.picture(r), (r[0], r[1]), 2, 0.5):
                near = [wd for wd in line if wd.y - 8 <= y <= wd.y + wd.h + 8 and wd.x - 60 <= x <= wd.x + wd.b + 60]
                if near:
                    result.append(" ".join(wd.text for wd in near))
        return result


class Watcher(threading.Thread):
    """Watches all the time and keeps the current state ready."""

    def __init__(self, eyes, notify=lambda kind, data: None):
        super().__init__(daemon=True, name="Watcher"); self.film = None  # film(picture): gets every real change
        self.a, self.notify = eyes, notify; self.state = Snapshot(); self.fast = False; self.end = False; self.pause = False
        self.lock = threading.Lock(); self.det = None; self.known = set(); self.seen = set(); self.calm_since = time.perf_counter()

    def run(self):
        det, form, hwnd = ChangeDetector(), None, None; self.det = det
        while not self.end:
            t = time.perf_counter()
            if not self.pause:
                try:
                    vb, vh = u.GetSystemMetrics(0), u.GetSystemMetrics(1)
                    if (vb, vh) != form:
                        det, form = ChangeDetector(), (vb, vh); self.det = det
                    whole = self.a.grabber.picture((0, 0, vb, vh)); events = det.picture(small_gray(whole), t)
                    if det.moving:
                        self.calm_since = time.perf_counter()
                    h = u.GetForegroundWindow()
                    for kind, cells in events:
                        self.notify(kind, cells)
                        if kind == "new":
                            self.read_state(cells)
                    if self.film and (h != hwnd or any(kind == "new" for kind, _ in events)):
                        self.film(whole)
                    if h != hwnd:
                        hwnd = h; self.read_state(None)
                except Exception as e:
                    self.notify("error", repr(e))
            time.sleep(max(0.005, (0.06 if self.fast else 0.2) - (time.perf_counter() - t)))

    def read_state(self, cells):
        """Stage 2: read window, buttons and texts, without Claude."""
        f = self.a.active()
        if not f or safety.is_private_app(f, self.a.cfg):
            with self.lock:
                self.state = Snapshot(f)
            return
        kn = self.a.inspector.elements(f.hwnd); texts = [x.name for x in kn if x.type_ in TEXT_TYPES]
        if cells is not None:
            ys, xs = np.nonzero(cells); bx, by = u.GetSystemMetrics(0) / FX, u.GetSystemMetrics(1) / FY
            r = (int(xs.min() * bx), int(ys.min() * by), int((xs.max() + 1) * bx), int((ys.max() + 1) * by))
            if (r[2] - r[0]) * (r[3] - r[1]) < 1_500_000 and self.a.may_send(r):
                texts += [" ".join(wd.text for wd in z) for z in self.a.ocr.parse(self.a.grabber.picture(r), r[:2])]
        fresh = [t for t in texts if t not in self.known]
        if len(self.known) > 5000:
            self.known.clear()
        self.known.update(texts)
        with self.lock:
            self.state = Snapshot(f, kn, texts, time.perf_counter())
        first_seen = f.hwnd not in self.seen; self.seen.add(f.hwnd)  # new window or new dialog
        if (cells is not None or first_seen) and fresh:
            self.notify("text", fresh)

    def now(self):
        with self.lock:
            return self.state

    def wait_calm(self, gate, at_most=2.0):
        """Waits until the picture has been still for 0.25 s. Things that always move (video) do not count."""
        end = time.perf_counter() + at_most; gate.sleep(0.12)
        while time.perf_counter() < end:
            d = self.det
            if d and d.history:
                last_change = max((t for t, f in list(d.history) if (f & ~d.unrest).any()), default=0)
                if time.perf_counter() - last_change > 0.25:
                    return True
            gate.sleep(0.03)
        return False
