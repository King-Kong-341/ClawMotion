"""Uses the Claude Code the user installed, including its sign-in. If nobody is signed in yet, this app starts Claude Code's own
sign-in, which runs in the browser on Anthropic's page. ClawMotion never sees a password and never reads the credentials."""
import os, pathlib, shutil, subprocess

USE_INSTALLED = True  # the installed Claude Code (command line), nothing bundled
SETUP_PAGE = "https://code.claude.com/docs/en/setup"
MISSING = "Claude Code is not on this PC. Please install it, then open ClawMotion again."
LOGIN_ARGS = []  # which kind of sign-in: the user chooses that at Anthropic
SIGN_IN_HINT = "Please sign in to Claude in your browser, then it starts by itself."


def claude_path():
    """Path to claude.exe or None. The places are fixed, because a fresh installation is not on the search path yet."""
    if not USE_INSTALLED:
        import claude_agent_sdk
        return str(pathlib.Path(claude_agent_sdk.__file__).parent / "_bundled/claude.exe")
    local, appdata = (pathlib.Path(os.environ.get(x) or pathlib.Path.home()) for x in ("LOCALAPPDATA", "APPDATA"))
    positions = [pathlib.Path.home() / ".local/bin/claude.exe", local / "Microsoft/WinGet/Links/claude.exe", *local.glob("Microsoft/WinGet/Packages/Anthropic.ClaudeCode_*/claude.exe"), appdata / "npm/node_modules/@anthropic-ai/claude-code/bin/claude.exe"]
    if (w := shutil.which("claude.exe")) and pathlib.Path(w).is_absolute():
        positions.append(pathlib.Path(w))
    return next((str(p) for p in positions if p.is_file()), None)


def sign_in(deadline=600, command=None):
    """Opens the sign-in page in the browser and waits for it. True if it worked."""
    try:
        p = subprocess.Popen([*(command or [claude_path(), "auth", "login"]), *LOGIN_ARGS], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000000)
    except OSError:
        return False
    try:
        return p.wait(deadline) == 0
    except subprocess.TimeoutExpired:
        p.kill(); return False
