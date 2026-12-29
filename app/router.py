"""Chooses the way: fixed rule, button by name, or Claude (with the right model)."""
import re
from dataclasses import dataclass, field
from actions import SITES, find_control
from paths import DATA
from safety import BROWSER, plain

PROFILES = DATA / "profiles"
TINY_TARGETS = {"excel.exe"}  # Haiku missed them in tests and overwrote cells
WISHES = PROFILES / "wishes.txt"  # wishes that apply in every program
COLORS = {"yellow": "#ffb020", "red": "#ff4d4d", "green": "#37c871", "blue": "#3d9bff", "purple": "#a970ff", "pink": "#ff5fb0", "white": "#ffffff", "black": "#1d2126"}
CLICK_SPEEDS = {"relaxed": 0.4, "normal": None, "fast": 0.03}  # seconds between two clicks, None = click_gap


@dataclass
class Route:
    kind: str                      # rule, claude, intern
    lines_: list = field(default_factory=list)
    model: str = "haiku"
    picture: bool = False
    immediate: bool = False        # harmless and clear: run it without a long pause
    data: str = ""


def _q(t):
    return '"' + t.replace("\\", "\\\\").replace('"', '\\"') + '"'


POLITE = r"(?:(?:please|now|just|can you|could you|and|okay)\s+)*"
_THE = r"(?:the |this |that |my )?"
RULES = [  # (pattern, lines). The whole sentence must match.
    (r"(?:(?:turn |make )?(?:it |the (?:sound|music|volume) |volume )?(?:up|louder)|turn up the (?:volume|sound|music)|volume up|louder)", ["key volume_up"] * 3),
    (r"(?:(?:turn |make )?(?:it |the (?:sound|music|volume) |volume )?(?:down|quieter)|turn down the (?:volume|sound|music)|volume down|quieter)", ["key volume_down"] * 3),
    (r"(?:mute|unmute|sound (?:off|on)|mute the sound)", ["key mute"]),
    (r"(?:(?:pause|stop|resume) the music|music (?:on|off)|pause music)", ["key play_pause"]),
    (r"save(?: it| this| that)?", ["key ctrl+s"]),
    (r"undo", ["key ctrl+z"]),  # "Undo what you did" is decided by Claude with the history
    (r"(?:open )?(?:a )?new tab", ["key ctrl+t"], "browser"),
    (r"close (?:the|this) tab", ["key ctrl+w"], "browser"),
    (r"(?:take )?(?:a )?screenshot", ["key win+printscreen", 'note "Saved in Pictures/Screenshots."']),
    (r"(?:go )?back(?: one page)?", ["key alt+left"], "browser"),
    (r"scroll down", ["scroll down 5"]),
    (r"scroll up", ["scroll up 5"]),
    (rf"(?:move |put |snap )?{_THE}window (?:to the )?(left|right)", ['window "active" {0}']),
    (rf"maximi[sz]e(?: {_THE}window)?", ['window "active" maximize']),
    (rf"minimi[sz]e(?: {_THE}window)?", ['window "active" minimize']),
    (rf"close {_THE}window", ['window "active" close']),
    (r"(?:switch to|show me|bring up)(?: the| my)? (.+)", ["SWITCH"]),
]
GO_TO = re.compile(r"(?:go|navigate|switch) to(?: the)?(?: page| site| website)? (\S+)", re.I)
ADDRESS = re.compile(r"(?:[\w-]+\.)+(?:com|org|net|io|ai|co|uk|us|ca|au|eu|ch|de|at|fm|tv|app|dev|gov|edu)")
SETTINGS = {"settings", "options", "preferences"}
OPEN = re.compile(r"(?:open|start|launch|run)(?: up)?(?: me)?(?: the| my)?(?: folder| program| website| page| app)? (.+?)(?: folder| app| program| website)?", re.I)
CLICK = re.compile(r"(?:click|press|hit)(?: on)?(?: the)?(?: button)? (.+?)(?: button)?", re.I)
SEVERAL = re.compile(r"\b(?:and|then|after that|also|except|but)\b|[,;]", re.I)
QUESTION = re.compile(r"\b(?:what(?:'s| is| are| does| do)|explain|how (?:do|does|can|to)|i don't (?:know|understand)|not sure|where(?:'s| is| do| can)|show me where|mark|highlight)\b|\?$", re.I)
WH_QUESTION = re.compile(r"(?:what|how|where|which|when|who|why)\b", re.I)
WHOLE = re.compile(r"\b(?:(?:whole|entire|full) screen|on my screen|(?:all|both|other) windows?)\b", re.I)
CREATIVE = re.compile(r"\b(?:beat|melody|chords?|bassline|song|track|compose|trap|house|techno|drill|hip ?hop|poem|story|logo|design|creative|idea)\b", re.I)
MAKE = re.compile(r"\b(?:make|create|compose|write|build|produce|generate)\b", re.I)
PIECE = re.compile(r"\b(?:songs?|beats?|music|melod\w*|orchest\w*|symphony|soundtrack|waltz|anthem|ballad|instrumental|remix|bassline|tracks?|chords?)\b", re.I)
NEW = re.compile(r"\b(?:a|an|some|something|new|me)\b", re.I)
DIFFERENT = re.compile(r"\b(?:sad\w*|happ\w*|fast\w*|slow\w*|longer|shorter|epic|calm\w*|dramatic|dark\w*|different|again|more|less|without)\b", re.I)
PC_QUESTION = re.compile(r"\b(?:disk|storage|free space|drive|battery|time|date|day is it)\b", re.I)
CODING = re.compile(r"\b(?:program(?:ming)?|cod(?:e|ing)|source code|script)\b(?! files?)|\b(?:html|css|python|javascript|java|c\+\+)(?!\w)|\b(?:make|create|build|write) (?:\w+ ){0,3}(?:website|program|plugin|app|macro|formula)\b", re.I)
LOOKS = re.compile(r"\b(?:colou?r\w*|red|blue|green|yellow|picture|photo|image|steps?|kick|clap|hat|hi-?hat|snare|knob|sample|sound|there|here|this|that)\b", re.I)


def tidy(t):
    t = re.sub(r"\s+", " ", t).strip().rstrip(".!").strip()
    return re.sub(rf"^{POLITE}", "", re.sub(r",?\s+please$", "", t, flags=re.I), flags=re.I).strip()


def profile(window):
    """(text, file) of the matching app profile, or ("", None)."""
    if not window:
        return "", None
    for p in sorted(PROFILES.glob("*.txt")):
        t = p.read_text(encoding="utf-8"); m = re.match(r"process:\s*(.+)", t)
        if m and window.process.lower() in [x.strip().lower() for x in m[1].split(",")]:
            return "\n".join(t.splitlines()[1:]).strip(), p
    return "", None


def remember(path, sentence):
    """Adds a sentence to a profile (at most 40 lines)."""
    t = path.read_text(encoding="utf-8").rstrip()
    if len(t.splitlines()) >= 40:
        raise ValueError("This profile is full (40 lines).")
    path.write_text(t + "\n" + re.sub(r"\s+", " ", sentence).strip()[:300] + "\n", encoding="utf-8")


def wishes():
    """What the user wants in every program, one line per wish."""
    if not WISHES.exists():
        return ""
    return "\n".join(z.strip() for z in WISHES.read_text(encoding="utf-8-sig").splitlines() if z.strip() and not z.startswith("#"))


def wishes_file():
    if not WISHES.exists():
        WISHES.write_text("# My wishes, one per line. They always apply, in every program. Example: Always use Outlook for email\n", encoding="utf-8")
    return WISHES


def _own_command(t):
    """Commands to ClawMotion itself: clearing drawings, remembering, colors, speed, time."""
    k = t.lower()
    if re.fullmatch(r"(?:clear (?:all|everything|the (?:markings?|drawings?))|remove the (?:markings?|drawings?))", k):
        return Route("intern", data="clear_all", immediate=True)
    m = re.match(r"remember(?: this| that)?( for this (?:program|app))?\s*[:,]?\s+(.{5,})", t, re.I)
    if m and (m[1] or re.search(r"\b(?:always|never)\b", m[2], re.I)):  # "Remember this page" is not a lasting wish
        return Route("intern", data=("remember:" if m[1] else "always:") + m[2])
    if m := re.match(r"(?:from now on|in future|in the future),? ((?:always|never) .{5,})", t, re.I):
        return Route("intern", data="always:" + m[1])
    if re.fullmatch(r"(?:show (?:me )?my wishes|what did you remember)\??", k):
        return Route("intern", data="wishes", immediate=True)
    if m := re.fullmatch(rf"(?:make |colou?r )?(?:the )?(text (?:of|in) the )?(?:markings?|drawings?) ({'|'.join(COLORS)}|violet)", k):
        return Route("intern", data=("text_color:" if m[1] else "color:") + m[2].replace("violet", "purple"), immediate=True)
    if m := re.fullmatch(r"(?:work|click) (?:more )?(slow|relaxed|normal|fast)(?:er|ly)?", k):
        return Route("intern", data="speed:" + {"slow": "relaxed"}.get(m[1], m[1]), immediate=True)
    if re.fullmatch(r"(?:what time is it|what(?:'s| is) the (?:time|date)|what day is (?:it|today))(?: now| today)?\s*\??", k):
        return Route("intern", data="clock", immediate=True)
    return None


def rule(text, window, controls, starter):
    """Fixed rule or button by name. None if it is not completely clear."""
    t = tidy(text); k = t.lower()
    if own := _own_command(t):
        return own
    for pattern, lines_, *only in RULES:
        m = re.fullmatch(pattern, k)
        if m:
            if only and not (window and window.process.lower() in BROWSER):
                continue
            if lines_ == ["SWITCH"]:
                import win
                from actions import find_window
                f = None if SEVERAL.search(m[1]) else find_window(m[1], win.window_list())
                return Route("rule", [f"window {_q(f.title)} front"], immediate=True) if f else None
            harmless = not any(x in z for z in lines_ for x in ("close", "ctrl+w", "ctrl+s", "ctrl+z"))
            return Route("rule", [z.format(*m.groups()) for z in lines_], immediate=harmless)
    if SEVERAL.search(t):
        return None
    m = CLICK.fullmatch(t)
    if m:
        b = find_control(m[1].strip("\"'“”"), [x for x in controls if x.is_control])
        return Route("rule", [f"click_name {_q(b.name)}"]) if b else None
    m = OPEN.fullmatch(t); s = GO_TO.fullmatch(t)
    if s and (s[1].lower() in SITES and not starter.installed(s[1]) or ADDRESS.fullmatch(s[1].lower())):
        return Route("rule", [f"open {_q(s[1])}"], immediate=True)
    if m:
        z = m[1].strip("\"'“”"); zk = z.lower()
        if zk in SETTINGS and window and window.process.lower() not in ("explorer.exe", ""):  # those of the open program if it has its own, otherwise the ones of Windows
            b = [x for x in controls if x.is_control]; own = [x for x in b if x.name.strip().rstrip("….").strip().lower() in SETTINGS]
            if len(own) == 1:
                return Route("rule", [f"click_name {_q(own[0].name)}"])
            if own or len(b) < 5:
                return None
        if zk in SITES and not starter.installed(zk) or ADDRESS.fullmatch(zk) or starter.known_folder(z):
            return Route("rule", [f"open {_q(z)}"], immediate=True)
        app, similar = starter.find_app(z)
        if app or (similar and len(similar) > 1 and all(plain(v).startswith(plain(z)) for v in similar)):
            return Route("rule", [f"open {_q(z)}"], immediate=bool(app))
    return None


def music(text, window, has_song=False):
    """Should Claude write a whole piece? Only with FL Studio involved, or if something is clearly to be composed."""
    if QUESTION.search(text):
        return False
    fl = bool(window and window.process.lower() in ("fl64.exe", "fl.exe")) or bool(re.search(r"\bf\.?\s?l\.? ?stud\w*", text, re.I))
    if re.search(r"\bcompose\b", text, re.I) and not re.search(r"\b(?:e-?mail|mail|message|letter|text)\b", text, re.I) or (fl and MAKE.search(text) and PIECE.search(text) and NEW.search(text)):
        return True
    return bool(fl and has_song and PIECE.search(text) and (MAKE.search(text) or DIFFERENT.search(text)))


TEMPO = re.compile(r"(?:make |play )?(?:the |this )?(?:song|beat|track|tempo|piece) (?:(a bit|a little|slightly|much|a lot) )?(faster|slower)", re.I)


def tempo(text, bpm):
    """'Make the song faster' works without Claude. New tempo or None."""
    k = tidy(text); m = TEMPO.fullmatch(k); z = re.fullmatch(r"(?:set |put |make )?(?:the |this )?(?:song|beat|track|tempo|piece) (?:to|at) (\d{2,3})(?: bpm)?", k, re.I)
    if z:
        fresh = int(z[1])
    elif m:
        f = {"much": 0.3, "a lot": 0.3, None: 0.12}.get(m[1] and m[1].lower(), 0.06); fresh = round(bpm * (1 + f if m[2].lower() == "faster" else 1 - f))
    else:
        return None
    return fresh if 40 <= fresh <= 220 else None


UNHAPPY = re.compile(r"\b(?:(?:that|this|it)(?:'s| is| was) (?:\w+ )?(?:wrong|not right|incorrect)|(?:didn't|did not|doesn't) work|still (?:wrong|not)|try (?:it |that )?again)\b", re.I)
THOROUGH = re.compile(r"\b(?:think (?:\w+ ){0,3}(?:hard|harder|carefully|properly)|(?:better|stronger|smarter) model)\b", re.I)


def creative(text):
    """Should something creative be made? "Make me a beat" yes, "Play the song" or "Turn a song on" no."""
    if re.search(r"\b(?:compose|creative|ideas?)\b", text, re.I):
        return True
    return bool(CREATIVE.search(text) and MAKE.search(text) and NEW.search(text)) and not re.search(r"\b(?:on|off|louder|quieter)\W*$", text, re.I)


def _named(text, controls):
    """Is the target in the button list by name exactly once? Then the fast model hits it for sure too, otherwise it has to aim by eye."""
    words = set(re.findall(r"\w{3,}", text.lower())); names = [x.name.lower() for x in controls if x.is_control and words & set(re.findall(r"\w{3,}", x.name.lower()))]
    return any(names.count(n) == 1 for n in names)


def model(text, window, controls, apps=(), after_error=False):
    """Always the fast, cheap model first. The middle one only where the task needs it: programming, creative work, tiny targets.
    If the fast one gets stuck, the middle one takes over by itself (main._stronger)."""
    usable = 0 if controls is None else sum(1 for x in controls if x.is_control); blind = controls is not None and not _named(text, controls)  # None: buttons unknown, not "none"
    picture = usable < 5 or bool(QUESTION.search(text) or LOOKS.search(text))
    if re.match(r"(?:open|start|launch|create|window|all windows)\b", text, re.I) and not LOOKS.search(text):
        picture = False
    if after_error or creative(text) or CODING.search(text):
        return "sonnet", picture
    if QUESTION.search(text):
        return "sonnet" if controls is not None and usable < 15 and re.search(r"\b(?:where|mark|highlight|show)\b", text, re.I) else "haiku", True  # without a button list the spot in the picture has to be exact
    if picture and blind:
        return "sonnet", True  # aiming by eye at 40 small targets: Haiku hit 34, Sonnet all of them, almost equally fast
    if picture and window and window.process.lower() in TINY_TARGETS:
        return "sonnet", True
    return "haiku", picture
