"""The user shows a way of operating a program once, and it becomes a note in the notebook (learning.py).
Only recorded while the user explicitly shows something: buttons, menu entries, shortcuts and opened programs.
What is typed is never kept, only that something was typed. Password fields, chats and private programs stay out."""
import os, re, time
import safety, win
from actions import Action
from learning import LOOK_YOURSELF, OTHER, TEXT, fixed_step
from win import u

MAX_SECONDS = 300  # then it stops by itself
FINISHED = re.compile(r"\b(?:done|finished|that's it|that is it|that's how|got (?:it|that)|that's all)\b", re.I)
CANCELLED = re.compile(r"\b(?:cancel|abort|forget it|never ?mind|stop)\b", re.I)
TEACHING = re.compile(r"\b(?:show|teach)(?:ing)? you\b(?:.*?\bhow (?:to |i |you |it )?(?P<what>.+))?|\b(?:learn|remember)\b.*?\bhow (?:to|i|you) (?P<what2>.+)", re.I)
UNCLEAR = re.compile(r"(?:(?:the|a|an|this|that|it|new|something|task|way|remember|learn|show|do|does|works?|now|process|steps?|how|to)\b\s*)+", re.I)  # does not say what it is about
SHELL = {"Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Progman", "WorkerW", "TopLevelWindowForOverflowXamlIsland", "XamlExplorerHostIslandWindow"}
START_MENU = {"searchhost.exe", "searchapp.exe", "startmenuexperiencehost.exe", "shellexperiencehost.exe"}
UNIMPORTANT = {50014, 50027, 50037}  # scroll bar, thumb, title bar
FIELDS = {50004, 50030}  # text field, document
LETTERS = range(65, 91); CHARACTERS = {*LETTERS, *range(48, 58), *range(0x60, 0x6B), 0x6D, 0x6E, 0x6F, 0x20, 0x08, *range(0xBA, 0xC1), *range(0xDB, 0xE0), 0xE2}
COMMANDS = {0x0D, 0x1B, 0x09, 0x2E, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, *range(0x70, 0x7C)}


def place(x, y):
    """(class, process) of the topmost window at this spot."""
    f = win.window_at(x, y); return (f.class_name, f.process) if f else ("", "")


class Lesson:
    def __init__(self, what_for, window, cfg, starter, inspector):
        what_for = (what_for or "").strip(" ."); self.what_for = "" if UNCLEAR.fullmatch(what_for) else what_for
        self.window, self.cfg, self.starter, self.inspector = window, cfg, starter, inspector
        self.steps = []; self.t = time.monotonic(); self.private = False; self.down = None; self.letter_t = -9.0; self.program = self._identity(window)

    @staticmethod
    def _identity(f):
        return (f.process.lower(), f.title.rsplit(" - ", 1)[-1] if f.process.lower() == "applicationframehost.exe" else "") if f else ("", "")

    def _add(self, s):
        if s in (TEXT, OTHER) and self.steps and self.steps[-1] == s:
            return
        self.steps.append(s)

    def _counts(self, f):
        """Only windows of other programs, and nothing from private programs and chats."""
        if not f or f.pid == os.getpid() or f.process.lower() in START_MENU:
            return False
        if safety.is_private_app(f, self.cfg) or safety.chat_window(f):
            self.private = True; return False
        return True

    def click(self, e, menu_entry, f, spot=("", "")):
        if spot[0] in SHELL or spot[1].lower() in START_MENU or not self._counts(f) or not e or e.type_ in UNIMPORTANT:
            return  # start menu and taskbar: only the program that comes afterwards counts
        a = Action("click_name", (e.name,), "", ""); a.target = ("", 0) if e.password else (e.name, 50011 if menu_entry else e.type_); self._add(fixed_step(a, f.process.lower() in safety.BROWSER))

    def in_front(self, f):
        """Another program has come to the front."""
        if not self._counts(f) or self._identity(f) == self.program or f.class_name in SHELL:
            return
        self.program = self._identity(f)
        while self.steps and re.match(r"key (?:win|alt\+tab)", self.steps[-1]):
            self.steps.pop()  # "open" already says how to get there
        name = next((a for t in (f.title.rsplit(" - ", 1)[-1], f.process[:-4]) if t and (a := self.starter.find_app(t)[0])), ""); self._add(fixed_step(Action("open", (name,), "", "")) if name else OTHER)

    def keys(self, f, state=None):
        """Call this every round. Letters without Ctrl, Alt or Win count as text and are not kept, except a single one outside text fields (shortcuts like n in Blender)."""
        z = state or u.GetAsyncKeyState; now = {vk: z(vk) for vk in CHARACTERS | COMMANDS}; old, self.down = self.down, {vk for vk, s in now.items() if s & 0x8000}
        if old is None:
            return
        fresh = [vk for vk, s in now.items() if s & 0x8001 and vk not in old]
        if not fresh or not self._counts(f):
            return
        held = [n for n, vks in (("ctrl", (0x11,)), ("shift", (0x10,)), ("alt", (0x12,)), ("win", (0x5B, 0x5C))) if any(z(v) & 0x8000 for v in vks)]; altgr = bool(z(0xA5) & 0x8000) and "ctrl" in held
        for vk in fresh:
            if vk in CHARACTERS and (altgr or not {"ctrl", "alt", "win"} & set(held)):
                self._character(vk, bool(held)); continue
            n = win.KEY_NAMES.get(vk) or (chr(vk).lower() if vk < 91 else None); k = "+".join([*held, n]) if n else None
            self._add(f"key {k}" if k and not any(b <= safety.key_set(k) for b in safety.BLOCKED_KEYS) else OTHER)

    def _character(self, vk, shifted):
        now = time.monotonic(); before, self.letter_t = self.letter_t, now
        if self.steps and self.steps[-1] == TEXT:
            return
        if vk in LETTERS and not shifted and now - before > 1.5 and self.inspector.focus(0.15).type_ not in (*FIELDS, 0):
            self.steps.append(f"key {chr(vk).lower()}"); return
        if now - before <= 1.5 and self.steps and re.fullmatch(r"key [a-z]", self.steps[-1]):
            self.steps.pop()  # a word after all and not a shortcut: forget the letter again
        self._add(TEXT)

    def result(self):
        """The steps for the notebook. Where the user chose something that is different every time, Claude looks for itself later."""
        s = [LOOK_YOURSELF if x == OTHER else x for x in self.steps]
        while s and s[-1] == LOOK_YOURSELF:
            s.pop()
        return s
