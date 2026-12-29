"""Puts the ClawMotion icon on the desktop. With --startmenu also into the start menu."""
import os, pathlib, sys

W = pathlib.Path(__file__).resolve().parent


def make_shortcut(folder, exe=None, name="ClawMotion"):
    import comtypes.client
    target = pathlib.Path(folder) / f"{name}.lnk"; l = comtypes.client.CreateObject("WScript.Shell", dynamic=True).CreateShortcut(str(target))
    l.TargetPath = str(W / ".venv/Scripts/pythonw.exe"); l.Arguments = f'"{W / "main.py"}"'; l.WorkingDirectory = str(W); l.IconLocation = str(W / "app.ico"); l.TargetPath, l.Arguments, l.WorkingDirectory, l.IconLocation = (str(exe), "", str(pathlib.Path(exe).parent), f"{exe},0") if exe else (l.TargetPath, l.Arguments, l.WorkingDirectory, l.IconLocation); l.Description = "ClawMotion"; l.Save(); return target


def merge_profiles(target, src=W / "profiles"):
    """Takes over new hints for programs. What the user asked to remember always stays."""
    import subprocess
    def git(*a):
        try:
            return subprocess.run(["git", "-C", str(W), *a], capture_output=True, encoding="utf-8").stdout or ""
        except OSError:
            return ""  # Git is not installed
    target = pathlib.Path(target); target.mkdir(parents=True, exist_ok=True)
    for p in sorted(pathlib.Path(src).glob("*.txt")):
        z = target / p.name; fresh = p.read_text(encoding="utf-8").rstrip().splitlines()
        if p.name == "wishes.txt":
            continue  # personal wishes only belong to the installed app
        if z.exists():
            shipped = {l.strip() for v in git("log", "--format=%H", "--", f"app/profiles/{p.name}").split() for l in git("show", f"{v}:app/profiles/{p.name}").splitlines()} | {l.strip() for l in fresh}
            fresh += [l for l in z.read_text(encoding="utf-8").splitlines() if l.strip() and l.strip() not in shipped]
        z.write_text("\n".join(fresh) + "\n", encoding="utf-8")


if __name__ == "__main__":
    if "--profiles" in sys.argv:
        merge_profiles(sys.argv[sys.argv.index("--profiles") + 1]); sys.exit()
    sys.stdout.reconfigure(encoding="utf-8"); sys.coinit_flags = 2
    from actions import Starter
    import comtypes.client
    exe = sys.argv[sys.argv.index("--exe") + 1] if "--exe" in sys.argv else None
    print("Created:", make_shortcut(Starter.known_folder("desktop"), exe))
    if "--startmenu" in sys.argv:
        print("Created:", make_shortcut(comtypes.client.CreateObject("WScript.Shell", dynamic=True).SpecialFolders("Programs"), exe))
    bar = pathlib.Path(os.environ["APPDATA"]) / "Microsoft/Internet Explorer/Quick Launch/User Pinned/TaskBar"
    names = ["ClawMotion"]
    for n in names:  # pinned by the user: it should keep opening the app
        if exe and (bar / f"{n}.lnk").exists():
            print("Taskbar:", make_shortcut(bar, exe, n))
    import ctypes
    ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)  # Windows should read the icon again instead of showing the cached one
