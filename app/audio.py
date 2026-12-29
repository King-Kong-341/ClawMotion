"""Is the PC playing sound right now? Only the level is read, nothing is recorded."""
import ctypes, time
from ctypes import wintypes as w


def _guid(t):
    g = (ctypes.c_byte * 16)(); ctypes.windll.ole32.CLSIDFromString(ctypes.c_wchar_p(t), g); return g


def _call(z, nr, *a, arg_types=()):
    f = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *arg_types)(ctypes.cast(ctypes.cast(z, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))[nr])
    if (r := f(z, *a)) < 0:
        raise OSError(hex(r & 0xFFFFFFFF))


def peak_level(duration=0.12):
    """Highest level (0 to 1) of the default playback device in this time."""
    ole = ctypes.windll.ole32; own_com = ole.CoInitializeEx(None, 0) >= 0; P = ctypes.c_void_p; pending = []
    try:
        e, g, m = P(), P(), P()
        if ole.CoCreateInstance(_guid("{BCDE0395-E52F-467C-8E3D-C4579291692E}"), None, 23, _guid("{A95664D2-9614-4F35-A746-DE8DB63617E6}"), ctypes.byref(e)) < 0:
            raise OSError("audio device")
        pending.append(e); _call(e, 4, 0, 1, ctypes.byref(g), arg_types=(ctypes.c_int, ctypes.c_int, P)); pending.append(g)
        _call(g, 3, _guid("{C02216F6-8C67-4B5B-9D00-D008E73E0064}"), 23, None, ctypes.byref(m), arg_types=(P, w.DWORD, P, P)); pending.append(m)
        high = 0.0; end = time.perf_counter() + duration
        while True:
            x = ctypes.c_float(); _call(m, 3, ctypes.byref(x), arg_types=(P,)); high = max(high, x.value)
            if time.perf_counter() > end:
                return high
            time.sleep(0.01)
    finally:
        for z in reversed(pending):
            _call(z, 2)
        if own_com:
            ole.CoUninitialize()


def sound_playing():
    try:
        return peak_level() > 0.003
    except OSError:
        return True  # cannot be measured: better ask for the clearer yes
