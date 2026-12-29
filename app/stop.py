"""Ends the agent. Politely first, after 8 seconds firmly. Only affects programs from this folder."""
import ctypes, pathlib, sys, time
import psutil

NAMES = ("clawmotion.exe",)
W = str(pathlib.Path(__file__).resolve().parent / "main.py").lower()


def agents():
    """The agent with its emergency stop and Claude connection."""
    result = []
    for p in psutil.process_iter(["name", "cmdline", "cwd"]):
        z = [x.lower() for x in p.info["cmdline"] or []]
        if (p.info["name"] or "").lower() in NAMES or (p.info["name"] or "").lower().startswith("python") and any(x == W or (x == "main.py" and (p.info["cwd"] or "").lower() + "\\main.py" == W) for x in z[1:3]):
            result.append(p)
    return result


def stop_all(deadline=8):
    everything = agents()
    if not everything:
        return "The agent is not running."
    child_processes = [k for p in everything for k in p.children(recursive=True)]
    k = ctypes.WinDLL("kernel32", use_last_error=True); k.OpenEventW.restype = ctypes.c_void_p; h = k.OpenEventW(2, False, "ClawMotion_end")
    if h:
        k.SetEvent(ctypes.c_void_p(h))
    _, there = psutil.wait_procs({*everything, *child_processes}, timeout=deadline if h else 0)
    for p in there:
        try:
            p.kill()
        except psutil.NoSuchProcess:
            pass
    psutil.wait_procs(there, timeout=3); return "The agent has ended."


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); print(stop_all())
