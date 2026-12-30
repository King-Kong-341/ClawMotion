"""Microphone, pauses in speech, text and wake word. All local on the processor."""
import pathlib, queue, re, threading, time
from collections import deque
import numpy as np
from rapidfuzz import fuzz
from paths import DATA
from english_words import COMMON, foreign, is_common

M = DATA / "models"
RATE, CHUNK = 16000, 512
STOP = re.compile(r"(?:computer[,.! ]*)?(?:stop(?: it| that| stop)?|halt|cancel|abort)", re.I)
SESSION_END = re.compile(r"(?:thanks?(?: you)?,? (?:that's all|that is all|i'm done|done)|that's all|stop listening)", re.I)

MUSIC_REQUEST = re.compile(r"\b(?:make|create|compose|write|build|produce)\b[^,.!?]*\b(?:song|beat|melody|track|tune|orchestra\w*|piece of music)\b", re.I)
UNFINISHED = re.compile(r"\b(?:and|or|then|but|so|because|that|with|without|for|on|in|at|to|from|of|by|after|the|a|an|my|your|this|like|when|if|as well as|please make|i want|i want to|i would like|i'd like to|um|uh|hmm*)$", re.I)
PHRASAL_VERB = re.compile(r"(?:.*\b)?(?:turn|switch|zoom|log|sign|scroll|bring|pull|shut|go|come|take)\b(?:\s+\S+){0,8}\s*\b(?:on|in|up|down|off|back|to)", re.I)  # "Turn the music down" is complete


def incomplete(text):
    """Does the sentence stop halfway? Then wait a little longer."""
    if PHRASAL_VERB.fullmatch(text.strip().rstrip(".!? ")) and not text.rstrip().endswith("..."):
        return False
    return text.rstrip().endswith(("...", ",")) or bool(UNFINISHED.search(text.strip().rstrip(".,!?… ")))


VERBS = """open close make start stop launch run show hide play pause go search find look click press tap hit scroll drag drop move put set turn switch save copy paste cut delete remove add insert create
write type draw paint read tell explain check minimize minimise maximize maximise resize rename export import send reply mute unmute undo redo select mark zoom rotate scale sort translate summarize summarise
bring take give fill change replace convert record repeat increase decrease raise lower skip rewind load download upload print connect group split merge crop trim duplicate extrude animate render generate build compose calculate
remind watch clear refresh reload enable disable shut quit exit help use pick choose try fix clean organize organise arrange swap""".split()
VERB = "(?:" + "|".join(sorted(VERBS, key=len, reverse=True)) + ")"
_SMALL = r"(?:and|then|after that|now|so|okay|ok|well|alright|please|just|also|hey|uh|um|yeah|yes|first|quickly|actually|maybe)"
FILLERS = rf"(?:{_SMALL}[ ,.]+)*"
WISH = r"(?:can you|could you|would you|will you|i want(?: you)? to|i(?:'d| would) like(?: you)? to|i need(?: you)? to|let's|let us)"
COMMAND = re.compile(rf"\s*{FILLERS}(?:{VERB}|{WISH})\b", re.I)
# Dictation and conditions belong together, never cut them in the middle
WHOLE = re.compile(rf"\s*{FILLERS}(?:write|type|note|dictate|remember|remind|if|when|as soon as|once|watch|wait|compose|tell me when|let me know)\b", re.I)
SEAM = re.compile(rf"[.!?]\s+(?=\w)|,?\s+(?:{_SMALL}\s+)+(?={VERB}\s)", re.I)
WISHING = re.compile(rf"\b{WISH}\b|\b(?:i (?:want|need|would like)|i'd like)\b", re.I)
CHATTER = re.compile(r"\b(?:i|i'm|i've|he|she|we|they|us|him|my|your|our|had|was|were|hello|hi|bye|guys|yesterday|mom|mum|dad|honey|subscribe|video)\b", re.I)
LEADING = re.compile(rf"^{FILLERS}", re.I)


def sounds_like_chat(text):
    """Probably not meant for the PC? Only decides how cheaply Claude is asked."""
    return not COMMAND.match(text) and not WHOLE.match(text) and not WISHING.search(text) and bool(CHATTER.search(text))


def clear_command(text):
    """Starts with a verb and mentions nobody: almost certainly for the PC."""
    return bool(COMMAND.match(text)) and not CHATTER.search(text)


ADDRESSED = re.compile(r"\b(?:you|your|yours|we|us|our|he|she|they|mom|mum|dad|honey|guys)\b", re.I)
ASKING = re.compile(rf"\s*{FILLERS}(?:what|how|where|which|when|who|why|is there|are there)\b", re.I)


def is_question(text):
    """A question that addresses nobody: the PC can answer it or look it up."""
    return (text.rstrip().endswith("?") or bool(ASKING.match(text))) and not ADDRESSED.search(text)


NEEDS = re.compile(r"\b(?:should|must|have to|need\w*|want\w*|would|could|can|may|too \w+|so (?:dark|bright|loud|quiet|small|big|slow|full)|done|finished|please|again|missing|better|rather|instead|looks? good|the (?:first|second|third|fourth|fifth|last|top|bottom|other) one)\b", re.I)
PC_THING = re.compile(r"\b(?:program\w*|windows?|apps?|pc|computer|screen\w*|export\w*|download\w*|tabs?|files?|folders?|browser|music|sound|videos?)\b", re.I)


def for_the_pc(text):
    """Is a second opinion worth it before the sentence counts as chatter? Never if it addresses somebody."""
    return clear_command(text) or is_question(text) or bool((WISHING.search(text) or re.search(r"\byou (?:can|could|may|should)\b", text, re.I)) and PC_THING.search(text)) or bool(NEEDS.search(text)) and not ADDRESSED.search(text)


# Chatter is dropped only if EVERY word comes from these lists and at least one of them is clearly about everyday life. A single unknown word
# ("cart", "layer", a program) is enough to let Claude decide. A list of exceptions could never be complete.
_EVERYDAY = frozenset("""groceries grocery eaten ate cooked dinner lunch breakfast slept asleep woke showered cinema school dentist doctor hospital bakery gym holidays teeth brushed laundry jacket shoes
    headache fever sick ill tired mom mum mommy mummy dad daddy honey guys welcome bye goodbye grandma grandpa church swimming""".split())
_COMMON = frozenset("""i m ve s re d ll t you he she it we they me him her us them my your his our their the a an and or but then because that as if of to in into on at by from with about for up out over home
    have has had haven hasn hadn is are was were am be been isn aren wasn weren did didn do does don not no yes yeah so very really just all today yesterday last night week weekend early late long already yet still
    said told asked went go going gone came come coming called met drove walked sat laughed cried together outside boring nice lovely funny hot cold bad good badly well brother sister mother father friend friends
    hello hi hey oh okay new day got bought downstairs""".split())


def only_chatter(text):
    """So clearly people talking to each other that Claude does not even need to see it? When in doubt: no."""
    w = re.findall(r"[^\W\d_]+", text.lower())
    if len(w) < 4 or re.search(r"\d", text) or not sounds_like_chat(text) or for_the_pc(text) or any(x.lower() in w for x in NAMES):
        return False
    return all(x in _EVERYDAY or x in _COMMON for x in w) and any(x in _EVERYDAY for x in w)


def seam(text, resume=False):
    """Where does the first complete task end while the user is still talking? (end, start of the rest) or None.
    resume: a task already came before in the same flow of speech, then one without a verb in front counts too."""
    if not (COMMAND.match(text) or resume) or WHOLE.match(text) or MUSIC_REQUEST.search(text):
        return None
    offset = LEADING.match(text).end()
    for m in SEAM.finditer(text, offset):
        before = text[offset:m.start()]
        if len(before.split()) >= 2 and len(text[m.end():].split()) >= 2 and not incomplete(text[:m.start()]):
            return m.start(), m.end()
    return None


JOINT = re.compile(r"[.!?,]\s+(?:(?:and|then|or|but)\s+)*(?=\w)|(?<!\band)(?<!\bthen)(?<!\bbut)\s+(?=(?:and|then|or|but)\s)", re.I)


def _core(t):
    return re.sub(r"\W+", " ", t.lower()).strip()


NUMBER = r"(?:\d+\w*|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\w+teen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)"
NUMBER_FIRST = re.compile(rf"(?:(?:and|or|then|also|on)\s+)*{NUMBER}\b", re.I)
NUMBER_LAST = re.compile(rf"\b{NUMBER}$", re.I)
CONJUNCTION = re.compile(r"^(?:(?:and|then|or|but|also|now)\b\s*)+", re.I)


def _same(a, b):
    """Heard the same, even if one word is spelled differently. Numbers must match exactly."""
    return len(a.split()) == len(b.split()) and re.findall(r"\d+", a) == re.findall(r"\d+", b) and fuzz.ratio(a, b) >= 86


def pieces(text):
    """Splits running speech at every possible place: [(start, end)]. Lists like "5 and 13" stay together."""
    result, offset = [], 0
    for m in [*JOINT.finditer(text), None]:
        end = m.start() if m else len(text)
        if end > offset:
            if result and NUMBER_FIRST.match(text[offset:end]) and NUMBER_LAST.search(text[result[-1][0]:result[-1][1]]):
                result[-1] = (result[-1][0], end)
            else:
                result.append((offset, end))
            offset = m.end() if m else end
    return result


CONDITIONAL = re.compile(r"\b(?:if|when|once|until|as soon as|write|type|dictate)\b", re.I)
THEN_NEXT = re.compile(rf"(?:and\s+)?then\s+(?!(?:on|in|at|to|with|after|under|over|again|not|{NUMBER})\b)", re.I)  # "and then the calculator", but not "and then on save"


def _wants_something(piece, front=False):
    """Is there a command or a wish in it? front: it must stand right at the beginning."""
    return bool(COMMAND.match(piece) or (WISHING.match(LEADING.sub("", piece)) if front else WISHING.search(piece)))


def _has_begun(piece):
    """Has the next piece clearly begun? "and" or "and 13" is not enough."""
    return len(CONJUNCTION.sub("", piece).split()) >= 2


def normalized(audio):
    """Raises quiet recordings and removes hum (constant offset). Loud ones stay as they are."""
    if not len(audio):
        return audio
    audio = audio - audio.mean(); s = float(np.percentile(np.abs(audio), 99.5))
    return np.clip(audio * (min(0.5 / s, 12.0) if 1e-4 < s < 0.5 else 1), -1, 1).astype(np.float32)


KNOWN_WORDS = sorted({w for w in COMMON if len(w) > 2} | set(VERBS))


def englishness(text):
    """How sure is it that this is English? Share of frequent words, unknown ones count against it."""
    w = re.findall(r"[\w']+", text)
    if not w:
        return 0.0
    yes = sum(1 for x in w if is_common(x.lower()))
    return max(0.0, (yes - sum(1 for x in w if foreign(x, NAMES))) / len(w))


def is_foreign(text):
    """The app only understands English: sentences in other languages count as not heard."""
    return not STOP.fullmatch(text.strip().rstrip(".!").strip()) and foreign(text, NAMES)


READINGS = {}  # text -> what might have been said instead. Claude sees both


def unsure(text):
    return READINGS.get(text)


NAMES = ()
VOICE, PRIMER = "Language=409", "Hello, I am speaking English with you now."  # Windows voice and the sentence that tunes the recognizer


def set_names(texts):
    """Words that are common on this PC (names of the programs): they are recognized more easily."""
    global NAMES
    known = set(KNOWN_WORDS); NAMES = tuple(sorted({w for t in texts for w in re.findall(r"[^\W\d_]{4,}", t) if w.lower() not in known}))


class PauseDetector:
    """Pure logic: speech probability in, events out (start, short, resume, long)."""

    def __init__(self, short=0.2, long=0.7):
        self.short, self.long = short, long; self.speaking = False; self.quiet = 0.0; self.loud = 0.0; self.reported = False; self.wait = 0.0; self.finished = False; self.computing = False

    def step(self, p, dt=CHUNK / RATE):
        if p >= 0.5:
            self.loud += dt; was_ = self.reported; self.quiet = 0.0; self.reported = False; self.wait = 0.0; self.finished = self.computing = False
            if not self.speaking and self.loud >= 0.09:
                self.speaking = True; self.wait = 0.0; return "start"
            return "resume" if was_ else None
        if not self.speaking:
            self.loud = 0.0; return None
        if p < 0.35:
            self.quiet += dt
        if self.quiet >= (min(self.long, 0.4) if self.finished else max(self.long, self.wait, 0.7 if self.computing else 0)):  # computing: the text is not there yet, the sentence may have stopped halfway
            self.speaking = False; self.loud = self.quiet = 0.0; self.reported = False; return "long"
        if self.quiet >= self.short and not self.reported:
            self.reported = self.computing = True; return "short"
        return None


class VoiceDetector:
    """Silero voice detection, chunk by chunk."""

    def __init__(self):
        import onnxruntime as o
        opts_ = o.SessionOptions(); opts_.intra_op_num_threads = opts_.inter_op_num_threads = 1
        self.s = o.InferenceSession(str(M / "silero/silero_vad.onnx"), opts_, providers=["CPUExecutionProvider"]); self.reset()

    def reset(self):
        self.z = np.zeros((2, 1, 128), np.float32); self.k = np.zeros((1, 64), np.float32)

    def __call__(self, x):
        p, self.z = self.s.run(["output", "stateN"], {"input": np.concatenate((self.k, x[None]), axis=1), "state": self.z, "sr": np.array(RATE, np.int64)})
        self.k = x[None, -64:].copy(); return float(p[0, 0])


class Transcriber:
    def __init__(self, words=None):
        import onnx_asr
        self.m = self.mz = onnx_asr.load_model("nemo-parakeet-tdt-0.6b-v3", str(M / "parakeet"), quantization="int8", providers=["CPUExecutionProvider"])
        self.w = [(re.compile(rf"\b{re.escape(a)}\b", re.I), b) for a, b in (words or {}).items()]; self.m.recognize(np.zeros(RATE, np.float32), sample_rate=RATE); self.mz = self.m.with_timestamps(); self.make_primer(); self._make_search()

    primer = None  # a short English sentence that tunes the recognizer to English

    def make_primer(self):
        """The recognizer guesses the language anew for every sentence and often mistakes short commands for another one.
        If it hears an English sentence first, it stays with English. Windows speaks that sentence, silently and only in memory."""
        try:
            import comtypes, comtypes.client as cc
            try:
                comtypes.CoInitializeEx(0)
            except OSError:
                pass
            v = cc.CreateObject("SAPI.SpVoice", dynamic=True); st = v.GetVoices(VOICE); m = cc.CreateObject("SAPI.SpMemoryStream", dynamic=True)
            if not st.Count:
                return
            v.Voice = st.Item(0); m.Format.Type = 18; v.AudioOutputStream = m; v.Speak(PRIMER)
            self.primer = self._trimmed(np.frombuffer(bytes(m.GetData()), np.int16).astype(np.float32) / 32768)
        except Exception:
            self.primer = None  # without an English Windows voice, the user's first good sentence takes over

    @staticmethod
    def _trimmed(audio):
        loud = np.flatnonzero(np.abs(audio) > 0.02 * max(1e-6, np.abs(audio).max())); return normalized(audio[loud[0]:loud[-1] + 1]) if len(loud) else None

    primer_text = PRIMER; search = search_primed = None; _bonus = (None, None)

    def _make_search(self):
        """The accurate search (search.py). If it does not work, plain recognition is used."""
        try:
            import search
            self.search = search.BeamSearch(self.m.asr); self.search_primed = search.BeamSearch(self.m.asr); self._prime(self.primer_text)
        except Exception as x:
            import usage_log
            self.search = None; usage_log.write("error", where="Accurate search", text=repr(x))

    def _prime(self, text):
        self.search_primed.start, self.search_primed.begin = self.search.after(text)

    def bonus(self):
        if self._bonus[0] is not NAMES:
            import search
            n = NAMES; self._bonus = (n, search.WordBonus(KNOWN_WORDS, n))
        return self._bonus[1]

    def _score(self, y, s, offset=0):
        """Search the audio: (text, points, syllables, times). offset: skip this many positions at the beginning."""
        a = self.m.asr; e, n = a._encode(*a._preprocessor(y[None], np.array([len(y)], np.int64)))
        r = s(e[0][offset:], int(n[0]) - offset, self.bonus()); g = next((x for x in r if len(_core(x[0])) > 1), None)
        return (g[0], g[1], g[2], g[3]) if g else ("", -99.0, [], [])

    def _read(self, audio):
        """(text, points, points per syllable)"""
        silence_pad = np.zeros(RATE // 5, np.float32); t, p, s, _ = self._score(np.concatenate((silence_pad, normalized(audio), silence_pad)), self.search); return self.corrected(t), p, p / max(1, len(s))

    def _read_primed(self, audio):
        """The same, but with the English sentence in front."""
        silence_pad = np.zeros(RATE // 5, np.float32); lead = np.concatenate((silence_pad, self.primer, np.zeros(int(RATE * 0.4), np.float32)))
        t, p, *_ = self._score(np.concatenate((lead, normalized(audio), silence_pad)), self.search_primed, int((len(lead) - 0.15 * RATE) / 1280)); return self.corrected(t.lstrip(" .,!?")), p

    def text(self, audio):
        t = self._best_reading(audio); return "" if is_foreign(t) else t

    def _best_reading(self, audio):
        if self.search is None or len(audio) > 12 * RATE:
            return self._text(audio)
        t, p, per = self._read(audio); d = englishness(t)
        if len(audio) > 6 * RATE:
            return t or self._text(audio)
        if self.primer is None:
            if d >= 0.7 and RATE < len(audio) < 4 * RATE:
                self.primer = self._trimmed(audio); self._prime(t)
            return t or self._text(audio)
        if d >= 0.5 and per > -0.2:
            return t  # clear English, surely heard
        z, q = self._read_primed(audio)
        if q > p:
            t, z = z, t
        if not t:
            return self._text(audio)
        if z and _core(z) != _core(t) and (abs(p - q) < 3 or englishness(t) < 0.5):
            while len(READINGS) > 30:
                READINGS.pop(next(iter(READINGS)))
            READINGS[t] = z
        return t

    def _text(self, audio):
        silence_pad = np.zeros(RATE // 5, np.float32)  # some silence around it, otherwise the first and last syllables are missing
        return self.corrected(self.m.recognize(np.concatenate((silence_pad, normalized(audio), silence_pad)), sample_rate=RATE) or "")

    def with_times(self, audio):
        """The text, and for every character when it starts in the audio (seconds)."""
        silence_pad = np.zeros(RATE // 5, np.float32); y = np.concatenate((silence_pad, normalized(audio), silence_pad)); t, z = "", []; tokens_ = []
        if self.search is not None and len(audio) <= 12 * RATE:
            x, _, tokens_, when = self._score(y, self.search); times = [0.08 * w for w in when]
            if englishness(x) < 0.5:
                tokens_ = []
        if not tokens_:
            e = self.mz.recognize(y, sample_rate=RATE); tokens_, times = e.tokens or [], e.timestamps or []
        for w, s in zip(tokens_, times):
            t += w; z += [max(0.0, s - 0.2)] * len(w)
        lead = len(t) - len(t.lstrip()); return ("", []) if is_foreign(t) else (t.strip(), z[lead:])

    def corrected(self, t):
        for a, b in self.w:
            t = a.sub(b, t)
        return t.strip()


def after_wake_word(text, word="Computer"):
    """Text after the wake word, or None if the sentence does not start with it."""
    m = re.match(r"\s*(?:hey |hello |ok(?:ay)? )?(\w+)[\s,.!?:]*(.*)", text, re.I | re.S)
    return m[2].strip() if m and fuzz.ratio(m[1].lower(), word.lower()) >= 85 else None


class Listener(threading.Thread):
    """Calls: sentence(text, end of speech), rule(text, end) -> True if already done, stop(), status(kind, data)."""

    def __init__(self, cfg, sentence, rule, stop, status_):
        super().__init__(daemon=True, name="Listening"); h = cfg.get("listening", {}); self.cfg = h; self.words = cfg.get("corrections", {})
        self.sentence, self.rule, self.stop, self.status_ = sentence, rule, stop, status_
        self.q = queue.Queue(); self.jobs = queue.Queue(); self.session = False; self.latest = 0.0; self.end = False; self.pause = False; self.nr = 0; self.done_nr = -1; self.busy = lambda: False; self.question_open = lambda: False; self.ready = threading.Event(); self.always_on = bool(h.get("always_on", True)); self.live = bool(h.get("live", True)); self.audio = []; self.mutex = threading.Lock(); self.duration = 0.0; self.in_flow = False; self.speech_nr = 0; self.assist_with = None; self.think_ahead = lambda t, valid=None: None; self.on_pause = lambda: None; self.asked = self.allowed = ""; self.asked_t = 0.0; self.urgent = False

    # ----- session -----
    def toggle_session(self):
        self.finish() if self.session else self.open_session()

    muted = False

    def toggle_mute(self, muted=None):
        """Really muted: the microphone is closed completely, not even "Computer" is heard. Running work goes on."""
        self.muted = not self.muted if muted is None else muted
        if self.muted:
            self.nr += 1; self.speech_nr += 1; self.finish()  # drop started sentences
        self.status_("muted", self.muted)
        if not self.muted:
            self.open_session()

    def open_session(self):
        self.session = True; self.latest = time.perf_counter(); self.status_("session", True)

    def finish(self):
        if self.session:
            self.session = False; self.status_("session", False)

    # ----- audio -----
    def _open_microphone(self):
        import sounddevice as sd
        g = self.cfg.get("microphone") or None
        return sd.InputStream(samplerate=RATE, channels=1, dtype="float32", blocksize=CHUNK, device=g, callback=lambda d, n, t, s: self.q.put(d[:, 0].copy()))

    def run(self):
        try:
            self.vad, self.transcriber = VoiceDetector(), Transcriber(self.words)
        except Exception as x:
            self.status_("error", f"Speech recognition does not start: {x}"); return
        threading.Thread(target=self._write_loop, daemon=True, name="Transcribing").start(); self.ready.set()
        while not self.end:
            if self.muted:
                time.sleep(0.05); continue
            try:
                while not self.q.empty():
                    self.q.get_nowait()  # leftovers from before muting
                self.vad.reset()
                with self._open_microphone():
                    self.status_("microphone", True); self._listen(self._chunks())
            except Exception as x:
                self.status_("error", f"Microphone not available: {x}"); time.sleep(3)

    def _chunks(self):
        while not self.end and not self.muted:
            try:
                yield self.q.get(timeout=2)
            except queue.Empty:
                raise OSError("no sound")

    def _listen(self, pieces):
        p = PauseDetector(self.cfg.get("pause_short", 0.12), self.cfg.get("pause_long", 0.5)); ago = deque(maxlen=12); self.audio = []; end_t = 0.0; upcoming = 0.0
        self.pauses = p
        for x in pieces:
            now = time.perf_counter()
            if self.pause:
                continue
            w = self.vad(x); e = p.step(w)
            if not p.speaking and e is None:
                ago.append(x)
                if self.session and not self.always_on and now - self.latest > self.cfg.get("session_timeout", 60) and not self.busy():
                    self.finish()
                continue
            if e == "start":
                self.nr += 1; self.speech_nr += 1; self.in_flow = False; self.asked = self.allowed = ""; self.audio = list(ago); upcoming = now + 0.6; self.status_("speaking", True)
            with self.mutex:
                self.audio.append(x)
            if w >= 0.5:
                end_t = now
            if len(self.audio) * CHUNK > 30 * RATE:
                e = "long"; p = self.pauses = PauseDetector(p.short, p.long)
            if e == "resume":
                if self.done_nr == self.nr:  # the beginning was already carried out, only the rest counts
                    self.audio = self.audio[-6:]
                self.nr += 1  # drop the transcription from just now, the sentence goes on
            if e == "short" and self.session:
                self.on_pause()
            if e in ("short", "long"):
                with self.mutex:
                    self.jobs.put((self.nr, e, np.concatenate(self.audio) if e == "short" or len(self.audio) * CHUNK > 30 * RATE else None, end_t))
            elif self.live and self.session and w >= 0.5 and p.speaking and (now >= upcoming or self.urgent) and self.jobs.empty():
                self.urgent = False
                upcoming = now + max(0.45, 2 * self.duration)  # never more than about half of the computing time
                self.jobs.put((self.nr, "live", np.concatenate(self.audio), end_t))
            if e == "long":
                self.audio = []; ago.clear(); self.vad.reset()

    # ----- Text -----
    def _write_loop(self):
        nr_text, text, done = -1, "", -1
        while not self.end:
            nr, kind, audio, end_t = self.jobs.get()
            if kind == "live":
                try:
                    self._while_speaking(nr, audio, end_t)
                except Exception as x:
                    self.status_("error", f"Live transcription: {x}"); self.live = False  # after the pause it goes on as before
                continue
            if audio is not None and not (kind == "short" and nr != self.nr):
                text, nr_text = self.transcriber.text(audio), nr
                until = time.perf_counter() + 0.2
                while kind == "short" and nr == self.nr and self.pauses.speaking and self.pauses.quiet < 0.19 and time.perf_counter() < until:
                    time.sleep(0.005)  # transcribing starts early, acting only after 0.2 s of silence
                if kind == "short" and nr == self.nr:
                    if self._right_away(text, end_t):
                        done = self.done_nr = nr
                    elif not incomplete(text) and self.session:
                        n = after_wake_word(text, self.cfg.get("wake_word", "Computer")); self.think_ahead(n if n is not None else text, lambda nr=nr: nr == self.nr)  # 0.2 s pause: maybe finished
                    if nr == done:
                        pass
                    elif incomplete(text) and not self.question_open():  # "Yes, do that" is a complete answer
                        self.pauses.wait = self.cfg.get("pause_thinking", 1.6)
                    elif self.live and (COMMAND.match(text) or is_question(text)) and not WHOLE.match(text) and not MUSIC_REQUEST.search(text):
                        self.pauses.finished = True  # complete task: do not wait any longer
                    self.pauses.computing = False
            if kind == "long" and nr == nr_text and nr != done:
                self._finished(text, end_t)

    called = False  # did the last sentence start with "Computer"?

    def _while_speaking(self, nr, audio, end_t):
        """While the user is talking: cut off finished tasks at the front and send them right away."""
        t0 = time.perf_counter(); text, time_ = self.transcriber.with_times(audio); self.duration = time.perf_counter() - t0
        if nr != self.nr or not text:
            return
        if self.busy() and STOP.fullmatch(text.rstrip(".!").strip()):
            self.stop(); return
        n = after_wake_word(text, self.cfg.get("wake_word", "Computer")); offset = len(text) - len(n) if n else 0
        self.status_("live", self.transcriber.corrected(text[offset:])); s = seam(text[offset:], self.in_flow) or self._assist(text[offset:])
        if not s:
            return
        piece = LEADING.sub("", self._trim_leftover(self.transcriber.corrected(text[offset:offset + s[0]]))).strip(" ,"); gone = int(max(0.0, time_[offset + s[1]] - 0.06) * RATE / CHUNK)
        with self.mutex:
            if nr != self.nr or not self.jobs.empty() or not 0 < gone < len(self.audio):
                return  # the sentence has ended in the meantime, then the normal way applies
            del self.audio[:gone]; self.in_flow = True; self.asked = self.allowed = ""
        self.latest = time.perf_counter(); self.status_("text", piece)
        if not self.rule(piece, end_t):
            self.sentence(piece, end_t)

    def _trim_leftover(self, text):
        """After a cut, a syllable of the last word sometimes remains: "In and the window"."""
        return re.sub(r"^(?!(?:on|off|up|in|go|no|yes)\b)\w{1,3}[.,]?\s+(?=and\b)", "", text, flags=re.I) if self.in_flow else text

    def _assist(self, text):
        """No clear command word: Claude listens along and says how much of it can already be carried out."""
        if not self.assist_with or WHOLE.match(text) or MUSIC_REQUEST.search(text):
            return None
        st = pieces(text)
        n = next((i for i, (a, e) in enumerate(st) if _wants_something(text[a:e])), None)
        if n is None and sounds_like_chat(text):
            return None
        if n:  # first a story, then a command: the story belongs to the first command as an explanation
            st = [(st[0][0], st[n][1]), *st[n + 1:]]
        if len(st) < 2:
            return None
        if self.allowed:
            for (_, end), (begin, _) in zip(st, st[1:]):
                if _same(_core(text[:end]), self.allowed):
                    return end, begin
        if not _has_begun(text[st[-1][0]:]):
            return None
        if n is not None and not CONDITIONAL.search(text):  # the next wish clearly begins: Claude is not needed for that
            for (a, end), (begin, until) in zip(st, st[1:]):
                if (_wants_something(text[begin:until], front=True) or THEN_NEXT.match(text[begin:until]) and _has_begun(text[begin:until])) and len(text[a:end].split()) >= 3 and not incomplete(text[:end]):
                    return end, begin
        core = f"{_core(text[:st[-2][1]])} +{min(len(text[st[-1][0]:].split()), 6) // 2}"; now = time.perf_counter()
        if core != self.asked and len(core.split()) >= 4 and now - self.asked_t > 0.7:
            self.asked = core; self.asked_t = now; speech_nr = self.speech_nr; front = [_core(text[:e]) for _, e in st]

            def answer(n):
                if n and speech_nr == self.speech_nr:  # short pauses do not count as a new sentence. Whether it still fits the text shows when cutting
                    self.allowed = front[n - 1]; self.urgent = True
            if len(text[:st[0][1]].split()) >= 3:
                self.think_ahead(self.transcriber.corrected(text[:st[0][1]]))
            if self.assist_with([text[a:e] for a, e in st], answer) is False:
                self.asked = ""  # busy right now, try again in a moment
        return None

    def _right_away(self, text, end_t):
        """0.2 s pause: carry out stop and clear, harmless rules right away."""
        k = text.strip().rstrip(".!").strip()
        if STOP.fullmatch(k) and (self.session or self.busy()):
            self.stop(); return True
        n = after_wake_word(text, self.cfg.get("wake_word", "Computer"))
        if n is not None and not self.session:
            self.open_session()
        if not self.session:
            return False
        t = n if n is not None else text; self.latest = time.perf_counter(); self.status_("text", t)
        return bool(t) and self.rule(t, end_t)

    def _finished(self, text, end_t):
        text = self._trim_leftover(text)
        n = after_wake_word(text, self.cfg.get("wake_word", "Computer")); t = n if n is not None else text
        if n is not None and not self.session:
            self.open_session()
        if not self.session or len(re.sub(r"\W", "", t)) < 2:
            return
        self.latest = time.perf_counter()
        if SESSION_END.fullmatch(t.strip().rstrip(".!")):
            self.finish(); return
        self.called = n is not None; self.status_("text", t); self.sentence(t, end_t)
