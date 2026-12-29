"""Builds dist/ClawMotion-Setup.exe. Needs only Windows: the C# compiler is already part of it.

python installer/build_setup.py          small setup, downloads the components while installing
python installer/build_setup.py --full   Python, packages and speech recognition are included, installing needs no internet
                                         (Claude Code is never included, people install that from Anthropic)"""
import hashlib, os, pathlib, shutil, struct, subprocess, sys, zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
CSC = pathlib.Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
PATTERNS = ("*.py", "app.ico", "config.toml", "safety_words.toml", "pyproject.toml", "uv.lock", ".python-version", "profiles/*.txt")


def build(root=ROOT, dist=ROOT / "dist"):
    root, dist = pathlib.Path(root), pathlib.Path(dist); dist.mkdir(exist_ok=True); app = root / "app"; zip_ = dist / "app.zip"; exe = dist / "ClawMotion-Setup.exe"
    with zipfile.ZipFile(zip_, "w", zipfile.ZIP_DEFLATED) as z:
        for p in [*sorted({p for m in PATTERNS for p in app.glob(m) if p.name != "wishes.txt"}), root / "LICENSE"]:
            name = p.relative_to(app).as_posix() if p.is_relative_to(app) else p.name
            z.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), p.read_bytes(), zipfile.ZIP_DEFLATED)
    try:
        r = subprocess.run([str(CSC), "/nologo", "/target:winexe", "/platform:x64", "/optimize+", "/debug-", "/utf8output", "/codepage:65001", f"/out:{exe}", f"/win32icon:{app / 'app.ico'}", f"/win32manifest:{root / 'installer/setup.manifest'}", f"/resource:{zip_},app.zip", f"/resource:{app / 'app.ico'},app.ico",
                            "/r:System.Windows.Forms.dll", "/r:System.Drawing.dll", "/r:System.IO.Compression.dll", "/r:System.IO.Compression.FileSystem.dll", "/r:Microsoft.CSharp.dll", "/r:System.Core.dll", str(root / "installer/Setup.cs")], capture_output=True, encoding="utf-8")
    finally:
        zip_.unlink()
    if r.returncode:
        raise SystemExit(r.stdout + r.stderr)
    return exe


def fetch_parts(exe, folder):
    """Lets the small setup download everything from the makers (fixed checksums) and returns the folder."""
    r = subprocess.run([str(exe), f"/target={folder}", "/quiet", "/noshortcuts", "/nostart"])
    if r.returncode:
        raise SystemExit("The components could not be downloaded, see setup.log in " + str(folder))
    return pathlib.Path(folder)


def parts(folder):
    """All files for the setup. Left out: whatever contains the folder names of this PC or is created anew (Scripts, pyvenv.cfg, __pycache__)."""
    python = next(p for p in (folder / "tools/python").glob("cpython-3.12.*") if not p.is_junction() and not p.is_symlink())
    for root, name in ((folder / "app/.venv/Lib", ".venv/Lib"), (python, f"python/{python.name}"), (folder / "app/models", "models")):
        for p in sorted(root.rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts and p.name != "claude.exe":
                yield p, f"{name}/{p.relative_to(root).as_posix()}"


def attach(exe, folder):
    """Attaches the parts at the end: zip, checksum, length of the setup, mark (see Parts in Setup.cs)."""
    head = exe.stat().st_size; zip_ = exe.with_suffix(".parts")
    with zipfile.ZipFile(zip_, "w", zipfile.ZIP_DEFLATED, compresslevel=5) as z:
        for p, name in parts(pathlib.Path(folder)):
            i = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)); i.compress_type = zipfile.ZIP_DEFLATED; i.file_size = p.stat().st_size
            with open(p, "rb") as src, z.open(i, "w") as target:
                shutil.copyfileobj(src, target, 1 << 20)
    with open(zip_, "rb") as f:
        h = hashlib.file_digest(f, "sha256").digest(); f.seek(0)
        with open(exe, "ab") as a:
            shutil.copyfileobj(f, a, 1 << 20); a.write(h + struct.pack("<q", head) + b"CLAWPART")
    zip_.unlink(); return exe


if __name__ == "__main__":
    e = build()
    if "--full" in sys.argv:
        attach(e, fetch_parts(e, ROOT / "build/parts"))
    sys.stdout.reconfigure(encoding="utf-8"); print(e, f"{e.stat().st_size / 2**20:.1f} MB")
