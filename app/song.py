"""Writes a whole song as a real FL Studio project. Claude supplies the notes, this file only calculates and saves."""
import os, pathlib, re, struct
from dataclasses import dataclass, field
from rapidfuzz import process as rf

FL = pathlib.Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Image-Line"
QUARTER = 96; SIXTEENTH = QUARTER // 4

# name -> (number in the General MIDI orchestra, position left/right -100..100)
INSTRUMENTS = {
    "piano": (1, 0), "electric_piano": (5, 0), "harpsichord": (7, 0), "celesta": (9, 20), "glockenspiel": (10, 25), "music_box": (11, 0), "vibraphone": (12, 15), "marimba": (13, 15), "xylophone": (14, 25), "tubular_bells": (15, 25), "organ": (17, 0), "church_organ": (20, 0), "accordion": (22, 0),
    "guitar": (25, 0), "steel_guitar": (26, 0), "jazz_guitar": (27, 0), "electric_guitar": (28, 0), "distorted_guitar": (31, 0), "plucked_bass": (33, 0), "bass_guitar": (34, 0), "synth_bass": (39, 0), "synth_bass2": (40, 0),
    "violin": (41, -35), "viola": (42, 15), "cello": (43, 30), "double_bass": (44, 40), "tremolo": (45, 0), "pizzicato": (46, -10), "harp": (47, -40), "timpani": (48, 15), "strings": (49, -15), "slow_strings": (50, 15), "synth_strings": (51, 0), "choir": (53, 0), "voices": (54, 0), "orchestra_hit": (56, 0),
    "trumpet": (57, 30), "trombone": (58, 35), "tuba": (59, 40), "horn": (61, -30), "brass": (62, 20), "soprano_sax": (65, 0), "alto_sax": (66, 0), "tenor_sax": (67, 0), "oboe": (69, 8), "english_horn": (70, 10), "bassoon": (71, 15), "clarinet": (72, -12), "piccolo": (73, -10), "flute": (74, -10), "pan_flute": (76, 0),
    "square_lead": (81, 0), "saw_lead": (82, 0), "warm_pad": (90, 0), "poly_synth": (91, 0), "choir_pad": (92, 0), "sitar": (105, 0), "bagpipe": (110, 0), "taiko": (117, 0), "reverse_cymbal": (120, 0),
}
KITS = {"orchestra_drums": "Drum 049 Orchestra Kit", "drums": "Drum 001 Standard Kit", "jazz_drums": "Drum 033 Jazz Kit", "power_drums": "Drum 017 Power Kit"}
D = r"%FLStudioFactoryData%\Data\Patches\Packs\Drums"
SAMPLES = {"kick": r"Kicks\909 Kick.wav", "kick808": r"Kicks\808 Kick.wav", "acoustic_kick": r"Kicks\22in Kick.wav", "snare": r"Snares\909 Snare.wav", "snare808": r"Snares\808 Snare.wav", "clap": r"Percussion\909 Clap.wav", "hat": r"Hats\909 CH 1.wav", "hat808": r"Hats\808 CH.wav", "open_hat": r"Hats\909 OH.wav", "crash": r"Cymbals\909 Crash.wav", "ride": r"Cymbals\909 Ride.wav", "tom": r"Toms\909 Tom.wav", "cowbell": r"Percussion\808 Cowbell.wav", "conga": r"Percussion\808 Conga.wav"}
ALL = [*INSTRUMENTS, *KITS, *SAMPLES]
DRUM_NOTES = {"bass_drum": 35, "kick": 36, "rim": 37, "snare": 38, "clap": 39, "hat": 42, "open_hat": 46, "cymbal": 49, "crash": 49, "ride": 51, "tambourine": 54, "low_tom": 45, "mid_tom": 47, "high_tom": 50, "triangle": 81}
SCALE_STEPS = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
MAX_TRACKS, MAX_NOTES = 16, 12000


class SongError(ValueError):
    pass


def pitch(t, instrument=""):
    k = t.lower()
    if instrument in KITS and k in DRUM_NOTES:
        return DRUM_NOTES[k]
    if instrument in SAMPLES and k in ("x", "o"):
        return 60
    m = re.fullmatch(r"([A-Ga-g])(#|b)?(-?\d)", t)
    if not m:
        raise SongError(f"unknown note {t}")
    n = SCALE_STEPS[m[1].upper()] + {"#": 1, "b": -1, None: 0}[m[2]] + 12 * (int(m[3]) + 1)
    if not 0 <= n <= 127:
        raise SongError(f"Note {t} is out of range")
    return n


def _unroll(text):
    """[A4:2 B4:2]x3 -> three times. Can be nested."""
    for _ in range(6):
        fresh = re.sub(r"\[([^\[\]]*)\]\s*[x*](\d{1,2})", lambda m: (" " + m[1] + " ") * int(m[2]), text)
        if len(fresh) > 60000:
            raise SongError("too many repetitions")
        if fresh == text:
            break
        text = fresh
    return text.replace("[", " ").replace("]", " ").replace("|", " ").replace(",", " ")


def parse_notes(text, instrument=""):
    """'D4+F4:4 -:2 A4:2' -> [(start, length, note)] in sixteenths and the total length."""
    pos = 0.0; long = 4.0; result = []; bad = []; pieces = _unroll(text).split()
    for s in pieces:
        tones, _, l = s.partition(":")
        try:
            if l:
                long = float(l)
                if not 0 < long <= 256:
                    raise SongError("length")
            if tones not in ("-", "r", "R", "."):
                result += [(pos, long, pitch(x, instrument)) for x in tones.split("+")]
        except ValueError:
            bad.append(s)
        pos += long
    if len(bad) == len(pieces) or len(bad) > max(1, len(pieces) // 10):
        raise SongError("unreadable notes: " + " ".join(bad[:4] or ["empty"]))
    return result, pos


@dataclass
class Song:
    title: str
    bpm: int
    meter: tuple = (4, 4)
    tracks: dict = field(default_factory=dict)   # name -> (instrument, volume)
    parts: dict = field(default_factory=dict)    # name -> bars
    notes: dict = field(default_factory=dict)    # (section, track) -> [(start, length, note, velocity)]
    arrangement: list = field(default_factory=list)
    texts: dict = field(default_factory=dict)    # (section, track) -> note lines, for changing the song later
    old: set = field(default_factory=set)        # these notes are replaced when the song is changed
    current_section: str = ""
    error: int = 0

    def __post_init__(self):
        if not 30 <= self.bpm <= 260 or not 1 <= self.meter[0] <= 16 or self.meter[1] not in (2, 4, 8, 16):
            raise SongError("This tempo or time signature does not work")

    @property
    def bar_length(self):
        return self.meter[0] * 16 / self.meter[1]

    def track(self, name, instrument, loud):
        i = instrument.lower()
        if i not in ALL:
            t = rf.extractOne(i, ALL, score_cutoff=80); i = t[0] if t else i
        if i not in ALL:
            raise SongError(f"There is no instrument \"{instrument}\"")
        if name not in self.tracks and len(self.tracks) >= MAX_TRACKS:
            raise SongError(f"More than {MAX_TRACKS} tracks are not possible")
        if not loud and name in self.tracks:  # volume 0 means: remove the track
            del self.tracks[name]
            for k in [k for k in self.notes if k[1] == name]:
                del self.notes[k]; self.texts.pop(k, None)
            return
        self.tracks[name] = (i, max(0, min(100, loud)))

    def section(self, name, bars):
        if not 1 <= bars <= 64:
            raise SongError("A section has 1 to 64 bars")
        self.parts[name] = bars; self.current_section = name

    def play(self, track, first, last, text):
        if track not in self.tracks or not self.current_section:
            raise SongError(f"First create the track \"{track}\" and a section")
        raw, _ = parse_notes(text, self.tracks[track][0]); end = self.parts[self.current_section] * self.bar_length; n = []
        for s, l, t in raw:
            if s < end:
                st = first + (last - first) * s / end + (4 if s % self.bar_length == 0 else 0) - (3 if s % 4 else 0)
                n.append((s, min(l, end - s), t, int(max(1, min(127, st)))))
        k = (self.current_section, track)
        if k in self.old:
            self.old.discard(k); self.notes[k] = []; self.texts[k] = []
        self.notes.setdefault(k, []).extend(n); self.texts.setdefault(k, []).append(f'notes "{track}" {first}{f"-{last}" if last != first else ""} {text}')
        if sum(map(len, self.notes.values())) > MAX_NOTES:
            raise SongError("too many notes")

    def finish(self, names):
        missing = [n for n in names if n not in self.parts]
        if missing or not names:
            raise SongError(f"These sections do not exist: {', '.join(missing) or 'none given'}")
        if sum(self.parts[n] for n in names) > 400:
            raise SongError("The song is too long")
        if not any(self.notes.get((t, s)) for t in names for s in self.tracks):
            raise SongError("There are no notes")
        self.arrangement = list(names)

    def as_lines(self):
        z = [f'song "{self.title}" {self.bpm} {self.meter[0]}/{self.meter[1]}', *(f'track "{n}" {i} {l}' for n, (i, l) in self.tracks.items())]
        for t, bars in self.parts.items():
            z += [f'section "{t}" {bars}', *(x for (a, s), xs in self.texts.items() if a == t for x in xs)]
        return z + ["arrangement " + " ".join(f'"{t}"' for t in self.arrangement)]

    @property
    def seconds(self):
        return sum(self.parts[n] for n in self.arrangement) * self.bar_length / 4 * 60 / self.bpm


def resume(lines_, title, bpm):
    """Builds the last song again. After that, new note lines only replace the same track in the same section."""
    if not lines_:
        raise SongError("There is no song to change yet. Write a completely new one with song")
    m = re.search(r'" \d+ (\d+)/(\d+)$', lines_[0]); l = Song(title, bpm, (int(m[1]), int(m[2])))
    for z in lines_[1:]:
        kind, name, rest = re.fullmatch(r'(\w+) "([^"]*)" ?(.*)', z).groups()
        if kind == "track":
            i, loud = rest.split(); l.track(name, i, int(loud))
        elif kind == "section":
            l.section(name, int(rest))
        elif kind == "notes":
            st, text = rest.split(" ", 1); src, _, to = st.partition("-"); l.play(name, int(src), int(to or src), text)
        else:
            l.finish(re.findall(r'"([^"]+)"', z))
    l.old = set(l.notes); return l


# ----- FL Studio file format: header, then events (number, data) -----
def parse(path):
    b = pathlib.Path(path).read_bytes()
    if b[:4] != b"FLhd":
        raise SongError("not an FL file")
    n = struct.unpack("<I", b[4:8])[0]; header = b[8:8 + n]; i = 16 + n; e = []
    while i < len(b):
        k = b[i]; i += 1
        if k < 192:
            g = 1 << (k >> 6)
        else:
            g = s = 0
            while True:
                c = b[i]; i += 1; g |= (c & 127) << s; s += 7
                if c < 128:
                    break
        e.append((k, b[i:i + g])); i += g
    return header, e


def write_file(path, header, e):
    d = bytearray()
    for k, x in e:
        d.append(k)
        if k >= 192:
            g = len(x)
            while g > 127:
                d.append(g & 127 | 128); g >>= 7
            d.append(g)
        d += x
    with open(path, "xb") as f:  # never overwrite anything
        f.write(b"FLhd" + struct.pack("<I", len(header)) + header + b"FLdt" + struct.pack("<I", len(d)) + d)


def _t(s):
    return (s + "\0").encode("utf-16-le")


def _w(x):
    return struct.pack("<H", x)


def fl_folder():
    everything = sorted((p for p in FL.glob("FL Studio 20*") if (p / "FL64.exe").exists()), key=lambda p: p.name)
    if not everything:
        raise SongError("I can't find FL Studio")
    return everything[-1] / "Data"


def _preset(data, number):
    if isinstance(number, int):
        p = next(iter((data / "System/MIDI import").glob(f"{number:03d} *.fst")), None)
    else:
        p = data / f"System/MIDI import/{number}.fst"
    if not p or not p.exists():
        raise SongError("Your FL Studio does not have this instrument")
    d = dict(parse(p)[1]); return d


def _channel(pattern, nr, name, instrument, loud, data):
    fresh = []; audio = SAMPLES.get(instrument); place = 0
    if not audio:
        gm, place = INSTRUMENTS.get(instrument, (KITS.get(instrument), 0)); v = _preset(data, gm)
    for k, d in pattern:
        if k == 64: d = _w(nr)
        elif k == 104: d = _w(nr + 1)
        elif k == 203: d = _t(name)
        elif k == 219: d = struct.pack("<II", 6400 + place * 64, loud * 128) + d[8:]
        elif not audio and k == 21: d = b"\x02"
        elif not audio and k == 201: d = v[k]
        elif not audio and k == 212: d = v[k][:16] + bytes([v[k][16] & 0xFE]) + v[k][17:]  # leave the instrument window closed
        fresh.append((k, d))
        if k == 41 and not audio: fresh.append((213, v[213]))
        if k == 20 and audio: fresh.append((196, _t(D + "\\" + audio)))
    return fresh


def _effect(file, name):
    """Takes an effect with its settings from a template that comes with FL Studio."""
    e = parse(file)[1]; i = next((j for j, (k, d) in enumerate(e) if k == 201 and d.decode("utf-16-le").startswith(name)), None)
    if i is None:
        return []
    block = []
    for k, d in e[i:]:
        if k == 98:
            break
        if name == "Fruity Reeverb 2" and k == 213 and len(d) >= 56:
            w = bytearray(d); struct.pack_into("<iii", w, 44, *REVERB); d = bytes(w)
        block.append((k, d))
    return block


REVERB = (128, 20, 30)  # dry, early reflections, reverb (128 = 100 %)


def project(song, path, data=None):
    """Builds a song with tracks, patterns and playlist from the empty FL project."""
    data = data or fl_folder(); header, e = parse(data / "Templates/Empty/Empty.flp"); tracks = list(song.tracks)
    nr = {}; items = []; notes = []; names = []; pos = 0; tick = lambda x: round(x * SIXTEENTH)
    for t in song.parts:
        for i, s in enumerate(tracks):
            n = song.notes.get((t, s))
            if n and t in song.arrangement:
                p = nr[t, s] = len(nr) + 1; raw = b"".join(struct.pack("<IHHIHHBBBBBBBB", tick(a), 0x4000, i, max(1, tick(a + l) - tick(a) - (1 if l > 1 else 0)), h, 0, 0x78, 0, 0x40, 0, 0x40, v, 0x80, 0x80) for a, l, h, v in sorted(n))
                notes += [(65, _w(p)), (224, raw)]; names += [(65, _w(p)), (193, _t(f"{t} - {s}"))]
    for t in song.arrangement:
        long = tick(song.parts[t] * song.bar_length)
        for i, s in enumerate(tracks):
            if (t, s) in nr:
                items.append(struct.pack("<IHHIHH", pos, 0x5000, 0x5000 + nr[t, s], long, 499 - i, 0) + bytes.fromhex("7800400040648080") + struct.pack("<ffI", -1, -1, len(items) + 1) + bytes(16) + struct.pack("<f", 1) + bytes(8) + struct.pack("<d", 1) + bytes(8))
        pos += long
    a = next(i for i, x in enumerate(e) if x[0] == 64); b = next(i for i in range(a, len(e)) if e[i][0] == 99); ago = next(i for i, x in enumerate(e) if x[0] == 226)
    executor = []; insert = 0; m = data / "Templates/Minimal"; total = [_effect(m / "Delay and reverb/Delay and reverb.flp", "Fruity Reeverb 2"), _effect(m / "Basic with limiter/Basic with limiter.flp", "Fruity Limiter")]
    for i, (k, d) in enumerate(e):
        if i == ago: executor += notes
        if i == a:
            for j, s in enumerate(tracks): executor += _channel(e[a:b], j, s, *song.tracks[s], data) + (names if not j else [])
        if a <= i < b: continue
        if k == 156: d = struct.pack("<I", song.bpm * 1000)
        elif k == 9: d = b"\x01"          # play the song, not just one pattern
        elif k == 17: d = bytes([song.meter[0]])
        elif k == 18: d = bytes([song.meter[1]])
        elif k == 194: d = _t(song.title)
        elif k == 233: d = b"".join(items)
        elif k == 236:
            if 1 <= insert <= len(tracks): executor.append((204, _t(tracks[insert - 1])))
            insert += 1
        if k == 98 and insert == 1 and total: executor += total.pop(0)  # hall sound and limiter on the master
        executor.append((k, d))
    header = header[:2] + _w(len(tracks)) + header[4:]
    path = pathlib.Path(path); path.parent.mkdir(parents=True, exist_ok=True); write_file(path, header, executor); return path


def save_song(song, folder):
    """New file in its own subfolder, never replaces an existing one."""
    name = re.sub(r"[^\w \-]", "", song.title).strip()[:60] or "Lied"; folder = pathlib.Path(folder)
    for i in range(1, 1000):
        p = folder / (f"{name}.flp" if i == 1 else f"{name} {i}.flp")
        if p.exists():
            continue
        song.title = p.stem  # FL shows the title in the window bar, this is how the agent recognizes the right song
        try:
            return project(song, p)
        except FileExistsError:
            continue
    raise SongError("Too many songs with this name")
