"""Direct line to Windows: mouse, keyboard, windows. All input goes through the gate."""
import ctypes, os, threading, time
from ctypes import wintypes as w
from dataclasses import dataclass

u = ctypes.WinDLL("user32", use_last_error=True)
k = ctypes.WinDLL("kernel32", use_last_error=True)
dwm = ctypes.WinDLL("dwmapi")
adv = ctypes.WinDLL("advapi32", use_last_error=True)
INPUT_MARK = 0x5AD10B07  # stored in dwExtraInfo: "this input comes from the agent"


def enable_dpi():
    u.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
    u.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # Per-Monitor V2


# ---------- memory shared with the emergency stop process (no locks, cannot hang) ----------
STOP, STOP_TIME, USER_INPUT, WORKING, QUESTION, ANSWER, ACKNOWLEDGED, END, HEARTBEAT, HOTKEY, MOUSE_DOWN, QUESTION_TIME = range(12)


class Stopped(Exception):
    pass


# ---------- input ----------
class _MOUSE(ctypes.Structure):
    _fields_ = [("dx", w.LONG), ("dy", w.LONG), ("data", w.DWORD), ("flags", w.DWORD), ("time", w.DWORD), ("extra", ctypes.c_size_t)]


class _KEY(ctypes.Structure):
    _fields_ = [("vk", w.WORD), ("scan", w.WORD), ("flags", w.DWORD), ("time", w.DWORD), ("extra", ctypes.c_size_t)]


class _U(ctypes.Union):
    _fields_ = [("mi", _MOUSE), ("ki", _KEY)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", w.DWORD), ("u", _U)]


u.SendInput.argtypes = [w.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
u.GetForegroundWindow.restype = w.HWND
u.GetWindow.argtypes = [w.HWND, w.UINT]; u.GetWindow.restype = w.HWND
u.VkKeyScanW.argtypes = [w.WCHAR]; u.VkKeyScanW.restype = ctypes.c_short
u.MapVirtualKeyW.argtypes = [w.UINT, w.UINT]
u.MonitorFromWindow.argtypes = [w.HWND, w.DWORD]; u.MonitorFromWindow.restype = w.HMONITOR
u.GetAsyncKeyState.restype = ctypes.c_short
u.SetWindowPos.argtypes = [w.HWND, w.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.UINT]
u.PostMessageW.argtypes = [w.HWND, w.UINT, ctypes.c_size_t, ctypes.c_ssize_t]
for f in ("SetForegroundWindow", "IsWindow", "IsWindowVisible", "IsIconic", "IsZoomed", "GetWindowTextLengthW"):
    getattr(u, f).argtypes = [w.HWND]
u.ShowWindow.argtypes = [w.HWND, ctypes.c_int]
u.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
u.GetClassNameW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
u.GetWindowRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]
u.GetWindowLongW.argtypes = [w.HWND, ctypes.c_int]
u.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
dwm.DwmGetWindowAttribute.argtypes = [w.HWND, w.DWORD, ctypes.c_void_p, w.DWORD]
k.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]; k.OpenProcess.restype = w.HANDLE
k.CloseHandle.argtypes = [w.HANDLE]
k.TerminateProcess.argtypes = [w.HANDLE, w.UINT]
k.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
k.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)]
adv.OpenProcessToken.argtypes = [w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE)]
adv.GetTokenInformation.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD)]


def _send_raw(items_):
    a = (INPUT * len(items_))(*items_)
    return u.SendInput(len(items_), a, ctypes.sizeof(INPUT))


def _key_input(vk=0, up=False, unicode=0, ext=False):
    i = INPUT(type=1)
    fl = (2 if up else 0) | (4 if unicode else 0) | (1 if ext else 0)
    i.u.ki = _KEY(vk, unicode or u.MapVirtualKeyW(vk, 0), fl, 0, INPUT_MARK)
    return i


u.VkKeyScanExW.argtypes = [w.WCHAR, ctypes.c_void_p]; u.VkKeyScanExW.restype = ctypes.c_short; u.GetKeyboardLayout.restype = ctypes.c_void_p


def real_key(z):
    """The keys that produce this character on this keyboard, or None. Blender and many 3D programs and games only understand real keys."""
    if len(z.encode("utf-16-le")) != 2 or (z.isalpha() and u.GetKeyState(0x14) & 1):
        return None  # with caps lock the wrong case would come out
    thread_id = u.GetWindowThreadProcessId(ctypes.c_void_p(u.GetForegroundWindow()), None); where_ = u.GetKeyboardLayout(thread_id); n = u.VkKeyScanExW(z, where_)
    if z.isupper() and n == u.VkKeyScanExW(z.lower(), where_):
        return None  # on some keyboards Windows names the same key for upper and lower case, the small letter would come out
    vk, status_ = n & 0xFF, (n >> 8) & 0xFF
    if n == -1 or status_ > 1 or u.MapVirtualKeyW(vk, 2) & 0x80000000:
        return None  # does not exist, needs AltGr or is an accent key
    return [0x10, vk] if status_ else [vk]


def _mouse_input(flags, dx=0, dy=0, data=0):
    i = INPUT(type=0)
    i.u.mi = _MOUSE(dx, dy, data & 0xFFFFFFFF, flags, 0, INPUT_MARK)
    return i


KEYS = {"ctrl": 0x11, "control": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B, "enter": 0x0D, "return": 0x0D, "esc": 0x1B, "escape": 0x1B,
        "tab": 9, "space": 0x20, "backspace": 8, "delete": 0x2E, "del": 0x2E, "insert": 0x2D, "printscreen": 0x2C, "home": 0x24, "end": 0x23,
        "pageup": 0x21, "pagedown": 0x22, "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
        "volume_up": 0xAF, "volume_down": 0xAE, "mute": 0xAD, "play_pause": 0xB3, "plus": 0xBB, "minus": 0xBD, "comma": 0xBC, "period": 0xBE, "numplus": 0x6B, "num-": 0x6D,
        **{f"f{i}": 0x6F + i for i in range(1, 13)}, **{f"num{i}": 0x60 + i for i in range(10)}}
EXTENDED = {0x2C, 0x2E, 0x2D, 0x24, 0x23, 0x21, 0x22, 0x26, 0x28, 0x25, 0x27, 0x5B, 0xAF, 0xAE, 0xAD, 0xB3}
KEY_NAMES = {}
for _n, _v in KEYS.items():
    KEY_NAMES.setdefault(_v, _n)


def parse_combo(combo):
    """'ctrl+s' -> list of key codes. ValueError if something is unknown."""
    parts = [t.strip().lower() for t in combo.lower().replace("num+", "numplus").replace("++", "+plus").split("+")]
    codes = []
    for t in parts:
        if t in KEYS:
            codes.append(KEYS[t])
        elif len(t) == 1 and (r := u.VkKeyScanW(t)) != -1:
            codes += [m for bit, m in ((256, 0x10), (512, 0x11), (1024, 0x12)) if r & bit and m not in codes]
            codes.append(r & 0xFF)
        else:
            raise ValueError(f"unknown key: {t!r}")
    if not codes or len(codes) > 5:
        raise ValueError("invalid key combination")
    return codes


class InputGate:
    """The only way for input. Once stop is set, nothing goes out anymore."""

    def __init__(self, flags):
        self.f, self.lock = flags, threading.Lock()

    def send(self, *inputs):
        with self.lock:
            if self.f[STOP]:
                raise Stopped()
            if _send_raw(inputs) != len(inputs):
                raise OSError("Windows refused the input")

    def check(self):
        if self.f[STOP]:
            raise Stopped()

    def sleep(self, s):
        end = time.perf_counter() + s
        while (rest := end - time.perf_counter()) > 0:
            self.check()
            time.sleep(min(rest, 0.005))
        self.check()

    def mouse_to(self, x, y):
        vx, vy, vb, vh = (u.GetSystemMetrics(i) for i in (76, 77, 78, 79))
        self.send(_mouse_input(0x8000 | 0x4000 | 1, int((x - vx + 0.5) * 65536 / vb), int((y - vy + 0.5) * 65536 / vh)))

    def click(self, x, y, right_button=False, double=False):
        press, release = (8, 16) if right_button else (2, 4)
        self.mouse_to(x, y); self.sleep(0.012)
        for round_ in range(2 if double else 1):
            if round_:
                self.sleep(0.05)
            self._hold([_mouse_input(press)], [_mouse_input(release)])

    def _hold(self, press, release, s=0.03):
        """Hold it down briefly: games only look every few hundredths of a second and would miss the click otherwise."""
        self.send(*press)
        try:
            self.sleep(s)
        finally:
            _send_raw(release)  # releasing must always work, even after a stop

    def drag(self, x1, y1, x2, y2):
        self.mouse_to(x1, y1); self.sleep(0.03)
        self.f[MOUSE_DOWN] = 1
        self.send(_mouse_input(2))
        try:
            for i in range(1, 13):
                self.sleep(0.015); self.mouse_to(x1 + (x2 - x1) * i // 12, y1 + (y2 - y1) * i // 12)
            self.sleep(0.04)
        finally:
            _send_raw([_mouse_input(4)]); self.f[MOUSE_DOWN] = 0  # releasing must always work

    def scroll(self, direction, steps):
        horizontal = direction in ("left", "right")
        d = 120 if direction in ("up", "right") else -120
        for _ in range(steps):
            self.send(_mouse_input(0x1000 if horizontal else 0x800, data=d)); self.sleep(0.012)

    def key(self, codes, hold=0):
        press, release = [_key_input(c, ext=c in EXTENDED) for c in codes], [_key_input(c, True, ext=c in EXTENDED) for c in reversed(codes)]
        self._hold(press, release, hold) if hold else self.send(*press, *release)

    def write(self, text):
        """Types short text and pastes longer text: the new Windows Notepad swallows characters when typing fast."""
        core = text.rstrip("\n")
        self.check()
        if len(core) < 20 or not clipboard.put(core.replace("\n", "\r\n")):
            self.type_text(text); return
        self.key([0x11, 0x56]); self.sleep(0.15)
        for _ in text[len(core):]:
            self.key([0x0D])

    def type_text(self, text, pause=0.014):  # below 0.012 the new Windows Notepad swallows characters (measured)
        for z in text:
            if z == "\n":
                self.key([0x0D])
            elif t := real_key(z):
                self.key(t)
            else:
                b = z.encode("utf-16-le")
                e = [int.from_bytes(b[i:i + 2], "little") for i in range(0, len(b), 2)]
                self.send(*[_key_input(unicode=c) for c in e], *[_key_input(unicode=c, up=True) for c in e])
            self.sleep(pause)


# ---------- clipboard: longer texts arrive in one piece, the user's content comes back afterwards ----------
_cb = ctypes.WinDLL("user32", use_last_error=True); _km = ctypes.WinDLL("kernel32", use_last_error=True)
for _n, _r, _a in (("OpenClipboard", ctypes.c_int, [ctypes.c_void_p]), ("GetClipboardData", ctypes.c_void_p, [ctypes.c_uint]), ("SetClipboardData", ctypes.c_void_p, [ctypes.c_uint, ctypes.c_void_p]), ("RegisterClipboardFormatW", ctypes.c_uint, [ctypes.c_wchar_p]), ("IsClipboardFormatAvailable", ctypes.c_int, [ctypes.c_uint])):
    getattr(_cb, _n).restype = _r; getattr(_cb, _n).argtypes = _a
_km.GlobalAlloc.restype = _km.GlobalLock.restype = ctypes.c_void_p; _km.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]; _km.GlobalLock.argtypes = _km.GlobalUnlock.argtypes = _km.GlobalFree.argtypes = [ctypes.c_void_p]


class Clipboard:
    """Puts text on the clipboard for a moment. If something other than text is there (picture, files), it is left alone."""

    def __init__(self):
        self.old = None; self.nr = -1; self.mutex = threading.Lock()

    @staticmethod
    def _open():
        for _ in range(20):
            if _cb.OpenClipboard(None):
                return True
            time.sleep(0.01)
        return False

    def _set(self, text):
        _cb.EmptyClipboard()
        for form, d in ((13, (text or "").encode("utf-16-le") + b"\0\0"), (_cb.RegisterClipboardFormatW("ExcludeClipboardContentFromMonitorProcessing"), b"\0\0\0\0")):  # not into the Windows clipboard history
            if form == 13 and text is None:
                return True
            m = _km.GlobalAlloc(2, len(d)); ctypes.memmove(_km.GlobalLock(m), d, len(d)); _km.GlobalUnlock(m)
            if not _cb.SetClipboardData(form, m):
                _km.GlobalFree(m); return False
        return True

    def put(self, text):
        with self.mutex:
            if not self._open():
                return False
            try:
                if _cb.GetClipboardSequenceNumber() != self.nr:  # new from the user
                    if _cb.IsClipboardFormatAvailable(13):
                        h = _cb.GetClipboardData(13); p = h and _km.GlobalLock(h)
                        if not p:
                            return False
                        self.old = ctypes.wstring_at(p); _km.GlobalUnlock(h)
                    elif _cb.CountClipboardFormats():
                        return False
                    else:
                        self.old = None
                ok = self._set(text)
            finally:
                _cb.CloseClipboard()
            self.nr = _cb.GetClipboardSequenceNumber(); nr = self.nr
        t = threading.Timer(1.5, self.undo, (nr,)); t.daemon = True; t.start(); return ok  # slow programs read it later

    def undo(self, nr):
        with self.mutex:
            if nr != self.nr or _cb.GetClipboardSequenceNumber() != nr or not self._open():
                return  # something new was copied in the meantime, that stays
            try:
                self._set(self.old)
            finally:
                _cb.CloseClipboard()
            self.nr = -1; self.old = None


clipboard = Clipboard()


def mouse_position():
    p = w.POINT(); u.GetCursorPos(ctypes.byref(p)); return p.x, p.y


# ---------- windows ----------
@dataclass(frozen=True)
class Window:
    hwnd: int
    title: str
    pid: int
    process: str
    class_name: str
    rect: tuple  # left, top, right, bottom in physical pixels

    @property
    def dialog(self):
        return self.class_name == "#32770"


_process_names = {}


def process_name(pid):
    if pid in _process_names:
        return _process_names[pid]
    h = k.OpenProcess(0x1000, False, pid); name = ""
    if h:
        b, n = ctypes.create_unicode_buffer(1024), w.DWORD(1024)
        if k.QueryFullProcessImageNameW(h, 0, b, ctypes.byref(n)):
            name = os.path.basename(b.value)
        k.CloseHandle(h)
    if len(_process_names) > 500:
        _process_names.clear()
    _process_names[pid] = name
    return name


def runs_as_admin(pid):
    """True if the window runs with administrator rights (or we may not check)."""
    h = k.OpenProcess(0x1000, False, pid)
    if not h:
        return True
    t = w.HANDLE()
    try:
        if not adv.OpenProcessToken(h, 8, ctypes.byref(t)):
            return True
        value, n = w.DWORD(), w.DWORD()
        adv.GetTokenInformation(t, 20, ctypes.byref(value), 4, ctypes.byref(n))
        k.CloseHandle(t)
        return bool(value.value)
    finally:
        k.CloseHandle(h)


def rect_of(hwnd):
    r = w.RECT()
    if dwm.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(r), 16) != 0:
        u.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def window_from(hwnd):
    if not hwnd or not u.IsWindow(hwnd):
        return None
    b = ctypes.create_unicode_buffer(512); u.GetWindowTextW(hwnd, b, 512)
    c = ctypes.create_unicode_buffer(128); u.GetClassNameW(hwnd, c, 128)
    pid = w.DWORD(); u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return Window(hwnd, b.value, pid.value, process_name(pid.value), c.value, rect_of(hwnd))


u.WindowFromPoint.argtypes = [w.POINT]; u.WindowFromPoint.restype = ctypes.c_void_p; u.GetAncestor.argtypes = [ctypes.c_void_p, w.UINT]; u.GetAncestor.restype = ctypes.c_void_p


def window_at(x, y):
    h = u.WindowFromPoint(w.POINT(x, y)); h = h and u.GetAncestor(h, 2); return window_from(h) if h else None


def foreground():
    return window_from(u.GetForegroundWindow())


_ENUM = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
u.EnumWindows.argtypes = [_ENUM, w.LPARAM]


def window_list(include_minimized=True):
    """Visible program windows, foremost first. Without our own."""
    result, own_pid = [], os.getpid()

    def f(h, _):
        if u.IsWindowVisible(h) and u.GetWindowTextLengthW(h) and (include_minimized or not u.IsIconic(h)):
            cloaked = w.DWORD(); dwm.DwmGetWindowAttribute(h, 14, ctypes.byref(cloaked), 4)
            ex = u.GetWindowLongW(h, -20)
            if not cloaked.value and not (ex & 0x80 and not ex & 0x40000):
                x = window_from(h)
                if x and x.pid != own_pid and x.class_name not in ("Progman", "Shell_TrayWnd"):
                    result.append(x)
        return True
    u.EnumWindows(_ENUM(f), 0)
    return result


class _MI(ctypes.Structure):
    _fields_ = [("cb", w.DWORD), ("mon", w.RECT), ("work", w.RECT), ("fl", w.DWORD)]


u.GetMonitorInfoW.argtypes = [w.HMONITOR, ctypes.POINTER(_MI)]


def work_area(hwnd):
    m = _MI(cb=ctypes.sizeof(_MI)); u.GetMonitorInfoW(u.MonitorFromWindow(hwnd, 2), ctypes.byref(m))
    return m.work.left, m.work.top, m.work.right, m.work.bottom


def pointer():
    """Where is the mouse pointer?"""
    p = w.POINT(); return (p.x, p.y) if u.GetCursorPos(ctypes.byref(p)) else None


def bring_to_front(gate, hwnd):
    if u.IsIconic(hwnd):
        u.ShowWindow(hwnd, 9)
    for _ in range(3):
        gate.check()
        if u.GetForegroundWindow() == hwnd:
            return True
        gate.send(_key_input(0xE8), _key_input(0xE8, True))  # an unused key: only after it does Windows allow the switch
        u.SetForegroundWindow(hwnd)
        for _ in range(20):
            if u.GetForegroundWindow() == hwnd:
                return True
            gate.sleep(0.01)
    return False


def window_action(gate, hwnd, what):
    gate.check()
    if what == "front":
        return bring_to_front(gate, hwnd)
    if what == "close":
        u.PostMessageW(hwnd, 0x10, 0, 0); return True  # ask politely, the program itself asks about saving
    if what in ("maximize", "minimize"):
        u.ShowWindow(hwnd, 3 if what == "maximize" else 6)
        return True if what == "minimize" else bring_to_front(gate, hwnd)
    if what in ("left", "right"):
        if u.IsIconic(hwnd) or u.IsZoomed(hwnd):
            u.ShowWindow(hwnd, 9); gate.sleep(0.05)
        l, o, r, bottom = work_area(hwnd); middle = (l + r) // 2
        x1, x2 = (l, middle) if what == "left" else (middle, r)
        a = w.RECT(); u.GetWindowRect(hwnd, ctypes.byref(a)); s = rect_of(hwnd)  # invisible border
        u.SetWindowPos(hwnd, None, x1 - (s[0] - a.left), o - (s[1] - a.top), x2 - x1 + (s[0] - a.left) + (a.right - s[2]),
                       bottom - o + (s[1] - a.top) + (a.bottom - s[3]), 0x14)
        return bring_to_front(gate, hwnd)
    return False


class _PLACEMENT(ctypes.Structure):
    _fields_ = [("length", w.UINT), ("flags", w.UINT), ("show", w.UINT), ("min_pos", w.POINT), ("max_pos", w.POINT), ("normal", w.RECT)]


def placement_of(hwnd):
    """Where and how big the window is, also when maximized or minimized. List of numbers or None."""
    p = _PLACEMENT(); p.length = ctypes.sizeof(p); r = w.RECT()
    if not u.GetWindowPlacement(hwnd, ctypes.byref(p)) or not u.GetWindowRect(hwnd, ctypes.byref(r)):
        return None
    return [p.show, p.normal.left, p.normal.top, p.normal.right, p.normal.bottom, r.left, r.top, r.right, r.bottom]


def set_placement(hwnd, z):
    p = _PLACEMENT(); p.length = ctypes.sizeof(p); u.GetWindowPlacement(hwnd, ctypes.byref(p)); p.show = z[0]; p.normal = w.RECT(*z[1:5]); u.SetWindowPlacement(hwnd, ctypes.byref(p))
    if z[0] == 1:  # windows snapped to the edge are somewhere else than Windows remembers
        u.SetWindowPos(hwnd, None, z[5], z[6], z[7] - z[5], z[8] - z[6], 0x14)


def hide_from_capture(hwnd):
    """Keeps our own window out of all screen captures."""
    u.SetWindowDisplayAffinity.argtypes = [w.HWND, w.DWORD]
    return bool(u.SetWindowDisplayAffinity(hwnd, 0x11))
