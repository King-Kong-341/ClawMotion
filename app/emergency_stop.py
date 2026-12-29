"""Emergency stop in its own process. Esc twice stops right away, even if the main program has frozen.

It also listens for Ctrl+Enter / Esc when a question is open, for Ctrl+Alt+Space, and for the user's own mouse and keyboard input.
"""
import ctypes, multiprocessing as mp, os, time
from ctypes import wintypes as w
import win
from win import (ANSWER, WORKING, USER_INPUT, END, QUESTION, QUESTION_TIME, HEARTBEAT, HOTKEY, INPUT_MARK, MOUSE_DOWN, ACKNOWLEDGED, STOP, STOP_TIME, k, u)

DOUBLE_ESC = 0.6
GRACE = 0.12  # how long the main program may take to acknowledge


class _KB(ctypes.Structure):
    _fields_ = [("vk", w.DWORD), ("scan", w.DWORD), ("flags", w.DWORD), ("time", w.DWORD), ("extra", ctypes.c_size_t)]


class _MS(ctypes.Structure):
    _fields_ = [("pt", w.POINT), ("data", w.DWORD), ("flags", w.DWORD), ("time", w.DWORD), ("extra", ctypes.c_size_t)]


HOOK = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, w.WPARAM, w.LPARAM)
u.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOK, w.HINSTANCE, w.DWORD]; u.SetWindowsHookExW.restype = w.HHOOK
u.CallNextHookEx.argtypes = [w.HHOOK, ctypes.c_int, w.WPARAM, w.LPARAM]; u.CallNextHookEx.restype = ctypes.c_ssize_t
u.UnhookWindowsHookEx.argtypes = [w.HHOOK]
k.GetModuleHandleW.restype = w.HMODULE; k.GetModuleHandleW.argtypes = [w.LPCWSTR]


def shortcut(text):
    """"ctrl+alt+space" -> ((modifiers), key). Unusable values are never taken: Ctrl+Alt+Space is used instead."""
    try:
        c = win.parse_combo(text); modifiers = tuple(x for x in c if x in (0x10, 0x11, 0x12)); rest = [x for x in c if x not in modifiers]
        if len(rest) == 1 and rest[0] not in (0x1B, 0x0D, 0x5B) and {0x11, 0x12} & set(modifiers):
            return modifiers, rest[0]
    except (ValueError, AttributeError):
        pass
    return (0x11, 0x12), 0x20


def release_all(f):
    """Releases every pressed key and the mouse buttons the agent might be holding."""
    go = [win._key_input(v, True, ext=v in win.EXTENDED) for v in range(8, 255) if v not in (0x1B, 0x10, 0x11, 0x12) and u.GetAsyncKeyState(v) & 0x8000]
    if f[MOUSE_DOWN]:
        go.append(win._mouse_input(4)); f[MOUSE_DOWN] = 0
    if go:
        win._send_raw(go)


def run_loop(f, main_pid, simulated_ok=False, short=((0x11, 0x12), 0x20)):
    """simulated_ok is only for tests: otherwise confirmations may only come from the real keyboard."""
    win.enable_dpi()
    k.SetPriorityClass(w.HANDLE(-1), 0x80)
    main_process = k.OpenProcess(0x100001, False, main_pid)  # end it and wait for it
    last_esc = 0.0; esc_down = False; gone = 0; moving = 0.0; answered_t = -9.0; enter_blocked = False

    def keyboard(n, wp, lp):
        nonlocal last_esc, esc_down, answered_t, enter_blocked
        if n == 0:
            e = ctypes.cast(lp, ctypes.POINTER(_KB))[0]
            down = wp in (0x100, 0x104); now = time.perf_counter()
            if e.extra != INPUT_MARK:
                real = simulated_ok or not e.flags & 0x10
                if e.vk == 0x0D and enter_blocked:  # the Enter of a confirmation must never reach the program, not even when held down
                    enter_blocked = down
                    return 1
                if e.vk == 0x1B:
                    if down and not esc_down:
                        if now - last_esc < DOUBLE_ESC:
                            f[STOP_TIME] = now; f[ACKNOWLEDGED] = 0; f[STOP] = 1; f[ANSWER] = 2 if f[QUESTION] else f[ANSWER]
                            last_esc = 0.0
                        else:
                            last_esc = now
                            if f[QUESTION] and real:
                                f[ANSWER] = 2; esc_down = True; answered_t = now
                                return 1
                    esc_down = down
                elif down and e.vk == short[1] and all(u.GetAsyncKeyState(x) & 0x8000 for x in short[0]):
                    f[HOTKEY] += 1
                    return 1
                elif down and e.vk == 0x0D and f[QUESTION] and u.GetAsyncKeyState(0x11) & 0x8000:
                    if real and now - f[QUESTION_TIME] > 0.3:
                        f[ANSWER] = 1; answered_t = now
                    enter_blocked = True
                    return 1
                elif down and f[WORKING] and not f[QUESTION] and now - answered_t > 0.8 and not e.vk in (0x11, 0xA2, 0xA3):
                    f[USER_INPUT] = 1
        return u.CallNextHookEx(None, n, wp, lp)

    def mouse(n, wp, lp):
        nonlocal gone, moving
        if n == 0:
            e = ctypes.cast(lp, ctypes.POINTER(_MS))[0]
            if e.extra != INPUT_MARK and not f[QUESTION] and time.perf_counter() - answered_t > 0.8:
                if wp == 0x200:
                    p = win.mouse_position(); t = time.perf_counter(); gone = 0 if t - moving > 0.4 else gone; moving = t; gone += abs(e.pt.x - p[0]) + abs(e.pt.y - p[1])
                    if gone > 12:  # a shaking table does not count
                        f[USER_INPUT] = 1
                else:
                    f[USER_INPUT] = 1
        return u.CallNextHookEx(None, n, wp, lp)

    cb_t, cb_m = HOOK(keyboard), HOOK(mouse)
    module = k.GetModuleHandleW(None)
    ht = u.SetWindowsHookExW(13, cb_t, module, 0); hm = None
    msg = w.MSG(); done = 0.0
    while not f[END]:
        u.MsgWaitForMultipleObjects(0, None, False, 10, 0x4FF)
        while u.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
            u.TranslateMessage(ctypes.byref(msg)); u.DispatchMessageW(ctypes.byref(msg))
        f[HEARTBEAT] = time.perf_counter()
        if f[WORKING] and not hm:
            gone = 0; hm = u.SetWindowsHookExW(14, cb_m, module, 0)
        elif not f[WORKING] and hm:
            u.UnhookWindowsHookEx(hm); hm = None
        if f[STOP] and done != f[STOP_TIME]:
            if f[ACKNOWLEDGED]:
                release_all(f); done = f[STOP_TIME]
            elif time.perf_counter() - f[STOP_TIME] > GRACE:
                if f[WORKING] and main_process:
                    k.TerminateProcess(main_process, 99)
                release_all(f); done = f[STOP_TIME]
        if main_process and k.WaitForSingleObject(main_process, 0) == 0:
            release_all(f)
            break
    for h in (ht, hm):
        if h:
            u.UnhookWindowsHookEx(h)


class EmergencyStop:
    """The main program's side: starts the process and acknowledges stops."""

    def __init__(self, simulated_ok=False, short="ctrl+alt+space"):
        self.ctx = mp.get_context("spawn"); self.f = self.ctx.RawArray("d", 16)
        self.gate = win.InputGate(self.f); self.simulated_ok = simulated_ok; self.short = shortcut(short); self.p = None

    def start(self):
        import threading
        self._spawn()
        threading.Thread(target=self._acknowledge, daemon=True, name="Acknowledge").start()
        end = time.perf_counter() + 10
        while not self.alive() and time.perf_counter() < end:
            time.sleep(0.02)
        return self.alive()

    def _spawn(self):
        self.p = self.ctx.Process(target=run_loop, args=(self.f, os.getpid(), self.simulated_ok, self.short), daemon=True); self.p.start()

    def alive(self):
        return bool(self.p and self.p.is_alive() and time.perf_counter() - self.f[HEARTBEAT] < 1.0)

    def _acknowledge(self):
        while not self.f[END]:
            if self.f[STOP] and not self.f[ACKNOWLEDGED]:
                with self.gate.lock:  # from here on, no input can still be on its way
                    self.f[ACKNOWLEDGED] = 1
            if not self.p.is_alive() and not self.f[END]:
                self._spawn(); time.sleep(1)
            time.sleep(0.005)

    def stop(self):
        self.f[STOP_TIME] = time.perf_counter(); self.f[ACKNOWLEDGED] = 0; self.f[STOP] = 1

    def release(self):
        self.f[STOP] = 0; self.f[ACKNOWLEDGED] = 0; self.f[USER_INPUT] = 0

    def confirm(self, deadline=60.0):
        """Waits for Ctrl+Enter, Esc or a spoken yes or no (reply). No answer means no."""
        f = self.f; f[ANSWER] = 0; f[QUESTION_TIME] = time.perf_counter(); f[QUESTION] = 1
        try:
            while time.perf_counter() - f[QUESTION_TIME] < deadline and not f[ANSWER] and not f[STOP] and self.alive():
                time.sleep(0.02)
            return f[ANSWER] == 1 and not f[STOP]
        finally:
            f[QUESTION] = 0; f[USER_INPUT] = 0

    def asked(self):
        """When the open question was asked, or None."""
        return self.f[QUESTION_TIME] if self.f[QUESTION] and not self.f[ANSWER] else None

    def reply(self, yes):
        """The user's answer by voice or from the bar. Never call this from an answer by Claude."""
        if self.asked() is not None:
            self.f[ANSWER] = 1 if yes else 2

    def end(self):
        self.f[END] = 1
        if self.p:
            self.p.join(1)
