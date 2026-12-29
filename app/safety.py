"""Safety levels. Checks every single action in the code, independent of Claude."""
import pathlib, re, tomllib, unicodedata
from rapidfuzz import fuzz

FREE, CONFIRM, FORBIDDEN = 0, 1, 2

# The same words in other languages. If the file is missing, this raises an error and the app does not start: never run unprotected
with open(pathlib.Path(__file__).resolve().parent / "safety_words.toml", "rb") as _f:
    OTHER = tomllib.load(_f)
_or = lambda name: "|".join(re.escape(x) for x in OTHER[name])

# Beginnings of words; compared without accents and in lower case
ASK_WORDS = """delete remove trash send submit post publish share install setup uninstall replace overwrite discard restart reboot shutdown reset""".split() + OTHER["ask"]
ASK_PHRASES = ["don't save", "dont save", "shut down", "empty trash", "accept all", "i agree"] + OTHER["ask_phrases"]
NEVER_WORDS = "buy pay payment purchase checkout administrator firewall defender".split() + OTHER["never"]
NEVER_PHRASES = ["order now", "place order", "run as admin"] + OTHER["never_phrases"]
WHOLE_WORDS = {"post", "send", "pay", "buy", "reset", "setup", "share", "trash", *OTHER["whole_words"]}  # only as a whole word
EXCEPTIONS = {"resetting", *OTHER["exceptions"]}

OFFICE = {"winword.exe", "excel.exe", "powerpnt.exe"}
OFFICE_FORMATTING = re.compile(rf"(?:{_or('office_formatting')})\w*", re.I)
TERMINALS = {"cmd.exe", "powershell.exe", "pwsh.exe", "windowsterminal.exe", "conhost.exe", "openconsole.exe", "wsl.exe", "bash.exe", "mintty.exe", "powershell_ise.exe", "wt.exe"}
TERMINAL_CLASSES = {"ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS", "mintty", "PseudoConsoleWindow"}
OFF_LIMITS = {"regedit.exe", "sechealthui.exe", "mmc.exe", "useraccountcontrolsettings.exe", "consent.exe", "credentialuibroker.exe", "optionalfeatures.exe"}
CHAT = {"outlook.exe", "olk.exe", "thunderbird.exe", "whatsapp.exe", "whatsapp.root.exe", "discord.exe", "telegram.exe", "slack.exe", "ms-teams.exe", "teams.exe", "signal.exe", "hxoutlook.exe", "messenger.exe", "skype.exe"}
BROWSER = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe"}
CHAT_TITLES = re.compile(r"gmail|whatsapp|messenger|instagram|discord|outlook|proton ?mail|telegram|slack|teams|gmx|bluewin|icloud mail|inbox|facebook|\bx\b|twitter|reddit|tiktok|linkedin|threads|" + _or("inbox"), re.I)
UNSAVED = re.compile(r"^\*|\*$|\*\s*[-–—]|●|unsaved|not saved|modified|" + _or("unsaved"), re.I)
EXECUTABLE = re.compile(r"\.(exe|msi|msix|bat|cmd|ps1|vbs|js|reg|scr|com|jar|lnk|appx|hta)\b", re.I)
BLOCKED_KEYS = [{"alt", "f4"}, {"win", "r"}, {"win", "x"}, {"ctrl", "shift", "enter"}, {"shift", "delete"}, {"win", "l"}, {"ctrl", "alt", "delete"}]
SHELLS = {"explorer.exe", "searchhost.exe", "searchapp.exe", "startmenuexperiencehost.exe", "shellexperiencehost.exe"}
COMMAND = re.compile(r"(?i)\b(cmd|powershell|pwsh|wt|wsl|bash|mshta|rundll32|regsvr32|regedit|reg|wscript|cscript|msiexec|certutil|schtasks|bitsadmin|wmic|diskpart|format|shutdown|control|gpedit|secpol|msconfig)(\.exe|\.msc)?(\s+[/-]\S|\s*$)|\.(exe|bat|ps1|vbs|msi|hta|scr|reg)\b|\b(shell|ms-settings|javascript|file|data):")
SECRET = re.compile(rf"(?i)passw|\bpin\b|log ?in\b|sign ?in\b|{_or('password')}|{_or('sign_in')}")
PASSWORD_FIELD = re.compile(rf"(?i)passw|secret|\bpin\b|{_or('password')}")
YES_BUTTONS = {"yes", "ok", "okay", "next", "continue", "confirm", "allow", *OTHER["yes_buttons"]}


def plain(t):
    t = unicodedata.normalize("NFKD", t.lower().replace("\u00df", "ss").replace("’", "'"))
    return "".join(c for c in t if not unicodedata.combining(c))


def word_level(text):
    """The strictest level triggered by a word in the text, and that word."""
    t = plain(text or "")
    for s in NEVER_PHRASES:
        if s in t:
            return FORBIDDEN, s
    words = re.findall(r"[a-z0-9']+", t)
    for items_, level in ((NEVER_WORDS, FORBIDDEN), (ASK_WORDS, CONFIRM)):
        for wd in words:
            if wd in EXCEPTIONS:
                continue
            for b in items_:
                if wd == b or (b not in WHOLE_WORDS and wd.startswith(b)):
                    return level, wd
                # catch misread letters from text recognition ("De1ete")
                if len(b) >= 6 and abs(len(wd) - len(b)) <= 2 and any(c.isdigit() for c in wd) and fuzz.ratio(wd, b) >= 80:
                    return level, wd
            if any(c.isdigit() for c in wd) and level == CONFIRM and any(fuzz.ratio(wd, x) >= 80 for x in OTHER["misread"]):
                return level, wd
    for s in ASK_PHRASES:
        if s in t:
            return CONFIRM, s
    return FREE, ""


def chat_window(f):
    p = f.process.lower()
    return p in CHAT or (p in BROWSER and bool(CHAT_TITLES.search(f.title)))


def key_set(combo):
    import win
    return {win.KEY_NAMES.get(c, chr(c).lower() if 48 <= c <= 90 else str(c)) for c in win.parse_combo(combo)}


def _norm(m):
    return {{"del": "delete", "return": "enter"}.get(x, x) for x in m}


def _as_written(word, texts):
    return next((o for t in texts for o in re.findall(r"[\w'’]+", t or "") if plain(o) == word), word)


def check(a, window, names=(), focus=None, target=None):
    """a: action, window: active window, names: labels at the target, focus: element with the keyboard focus, target: window for the action 'window'.

    Returns (level, reason)."""
    p = (window.process if window else "").lower()
    mouse = a.kind in ("click", "click_name", "double_click", "right_click", "drag")
    is_input = mouse or a.kind in ("key", "type", "scroll")
    if is_input and p in OFF_LIMITS:
        return FORBIDDEN, "I don't work in security and system settings."
    if mouse:
        texts = [a.what, *names]
        if p in OFFICE:
            texts = [OFFICE_FORMATTING.sub("", t or "") for t in texts]
        worst = max((word_level(t) for t in texts), key=lambda s: s[0], default=(FREE, ""))
        if window and worst[0] == FREE and (window.dialog or a.kind == "click_name") and any(plain(t).strip("& ") in YES_BUTTONS for t in texts):
            s, word = word_level(window.title + " " + " ".join(getattr(a, "surroundings", ()) or ()))
            if s:
                worst = (s, word)
            elif UNSAVED.search(window.title):
                worst = (CONFIRM, "not saved")
        if worst[0] == FREE and window and window.dialog and p == "explorer.exe" and re.match(r"(?i)format\b", window.title):
            return CONFIRM, "This formats a disk."
        if worst[0] == FORBIDDEN:
            return FORBIDDEN, f"Payments and administrator rights are blocked ({worst[1]})."
        if worst[0] == CONFIRM:
            return CONFIRM, f"It says \"{_as_written(worst[1], texts)}\"."
        if a.kind == "double_click" and any(EXECUTABLE.search(t or "") for t in texts):
            return CONFIRM, "This starts a program or an installation."
        return FREE, ""
    if a.kind in ("key", "type"):
        if p in TERMINALS or (window and window.class_name in TERMINAL_CLASSES) or (focus and "terminal" in focus.name.lower()):
            return FORBIDDEN, "I don't type into Command Prompt, PowerShell or Terminal."
        if focus and focus.password:
            return FORBIDDEN, "I never enter passwords."
    if a.kind == "type":
        if (p in SHELLS and COMMAND.search(a.args[0])) or (p in BROWSER and re.match(r"(?i)\s*(javascript|file|data|chrome|edge|about):", a.args[0])):
            return FORBIDDEN, "I don't run commands from the address bar or search."
        if "\n" in a.args[0] and window and chat_window(window):
            return CONFIRM, "A line break may send a message here."
        if focus and focus.unknown and SECRET.search(f"{focus.name} {window.title if window else ''}"):
            return FORBIDDEN, "This may ask for a password. I never enter those."
        if focus and focus.unknown:
            return CONFIRM, "I can't check whether this is a password field."
        return FREE, ""
    if a.kind == "key":
        m = _norm(key_set(a.args[0]))
        for g in BLOCKED_KEYS:
            if g <= m:
                return FORBIDDEN, f"The shortcut {a.args[0]} is blocked."
        if "enter" in m or m == {"space"}:
            if window and "enter" in m and chat_window(window):
                return CONFIRM, "Enter may send a message here."
            s, word = max(word_level(focus.name if focus and focus.is_control else ""), word_level(window.title if window and window.dialog else ""), key=lambda x: x[0])
            if s:
                return s, f"Enter triggers \"{word}\" here."
            if p == "explorer.exe" and "enter" in m and focus and EXECUTABLE.search(focus.name):
                return CONFIRM, "This starts a program or an installation."
        if ("delete" in m or {"ctrl", "d"} <= m) and (p in ("explorer.exe", "") or (window and chat_window(window))):
            return CONFIRM, "This deletes something."
        if {"alt", "s"} <= m and window and chat_window(window):
            return CONFIRM, "This sends a message."
        return FREE, ""
    if a.kind == "open":
        s, word = word_level(a.args[0]) if not re.match(r"https?://", a.args[0]) else (FREE, "")
        if s == FORBIDDEN or re.match(r"(?i)(ms-settings|javascript|file|shell|data|vbscript):", a.args[0]):
            return FORBIDDEN, "I won't open that."
        if re.search(r"(?i)(?:un|de)install", a.args[0]):
            return CONFIRM, "This removes a program."
    return FREE, ""


DISCARD = re.compile(r"\b(?:(?:don'?t|do not|without) sav(?:e|ing)|discard\w*|throw (?:it |them )?away)\b", re.I)
_DISCARD_BUTTON = re.compile(rf'"(?:don.?t save|discard\w*|{_or("discard")}\w*)"', re.I)


def already_said(sentence, reason):
    """If the user just said "don't save", exactly this button is not asked about again."""
    return bool(DISCARD.search(sentence or "") and _DISCARD_BUTTON.search(reason))


def is_private_app(window, cfg):
    if not window:
        return False
    s = cfg.get("private", {}); p, t = window.process.lower(), window.title.lower()
    return p in [x.lower() for x in s.get("processes", [])] or any(bool(re.search(rf"\b{re.escape(x.lower())}\b", t)) if len(x) <= 7 else x.lower() in t for x in [*s.get("titles", []), *OTHER["private_titles"]])  # short names only as a whole word, otherwise "ING" would also block "Settings"
