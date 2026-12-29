"""More accurate hearing: follows several readings at once instead of always taking the next best syllable.
Known English words and the names of installed programs get a small head start."""
import re
import numpy as np


def _log_softmax(x):
    x = x - x.max(-1, keepdims=True); return x - np.log(np.exp(x).sum(-1, keepdims=True))


class WordBonus:
    """Points for the text so far. A started word already counts; if it does not fit in the end, the points are gone again."""

    def __init__(self, words=(), names=(), foreign=(), d=0.15, n=0.5, f=1.0, partial=0.6, at_most=8):
        self.value = {}; self.prefix = {}; self.cached = {}
        for items_, p in ((words, d), (names, n)):
            for w in items_:
                w = w.lower(); v = p * min(len(w), at_most)
                if v > self.value.get(w, 0):
                    self.value[w] = v
                for i in range(1, len(w) + 1):
                    if partial * p * min(i, at_most) > self.prefix.get(w[:i], 0):
                        self.prefix[w[:i]] = partial * p * min(i, at_most)
        for w in foreign:
            if w not in self.value:
                self.value[w] = -f

    def full(self, word):
        return self.value.get(word.lower().strip(".,!?;:\"'"), 0.0)

    def pending(self, word):
        w = word.lower().strip(".,!?;:\"'"); return max(self.prefix.get(w, 0.0), 0.0)


class BeamSearch:
    def __init__(self, asr, beam=4, branches=4):
        self.a = asr; self.beam, self.branches = beam, branches; self.empty = asr._blank_idx; self.v = asr._vocab_size; self.vocab = [asr._vocab.get(i, "") for i in range(self.v)]
        self.vocab = [x.replace("\u2581", " ") for x in self.vocab]; self.start = asr._create_state(); self.begin = self.empty  # what the search starts with, see Transcriber._prime

    def _step(self, latest, z1, z2, enc):
        n = len(latest)
        o, a, b = self.a._decoder_joint.run(["outputs", "output_states_1", "output_states_2"], {"encoder_outputs": enc, "targets": np.array(latest, np.int32)[:, None], "target_length": np.ones(n, np.int32), "input_states_1": z1, "input_states_2": z2})
        return o.reshape(n, -1), a, b

    def after(self, text):
        """The state as if this sentence had just been said: (state, last token)."""
        nr = {w: i for i, w in self.a._vocab.items()}; w = "\u2581" + text.replace(" ", "\u2581"); z, k, i = self.a._create_state(), self.empty, 0; silence = np.zeros((1, 1024, 1), np.float32)
        while i < len(w):
            j = next((j for j in range(min(len(w), i + 16), i, -1) if w[i:j] in nr), None)
            if j:
                _, *z = self._step([k], *z, silence); k = nr[w[i:j]]
            i = j or i + 1
        return tuple(z), k

    def __call__(self, enc, length, bonus=None):
        """The best readings: [(text, points, tokens, times)]"""
        v = bonus or WordBonus(); T = min(int(length), len(enc))
        # reading: (points without the started word, tokens, last one, state 1, state 2, started word, times, tokens at this position)
        frontier = {0: {(): (0.0, (), self.begin, self.start[0], self.start[1], "", (), 0)}}; finished = {}
        for t in range(T):
            round_nr = 0
            while t in frontier and round_nr < 6:
                round_nr += 1; everything = sorted(frontier.pop(t).values(), key=lambda h: -(h[0] + v.pending(h[5])))[:self.beam]
                if not everything:
                    break
                o, a, b = self._step([h[2] for h in everything], np.concatenate([h[3] for h in everything], 1), np.concatenate([h[4] for h in everything], 1), np.repeat(enc[t][None, :, None], len(everything), 0))
                p = _log_softmax(o[:, :self.v]); d = _log_softmax(o[:, self.v:])
                for i, h in enumerate(everything):
                    duration = int(d[i].argmax()); pd = float(d[i, duration])
                    for k in {self.empty, *np.argpartition(-p[i], self.branches)[:self.branches].tolist()}:
                        pk = float(p[i, k])
                        if pk < -9:
                            continue
                        if k == self.empty:
                            dd = max(1, duration); fresh = (h[0] + pk + pd, h[1], h[2], h[3], h[4], h[5], h[6], 0)
                        else:
                            s = self.vocab[k]; word = h[5]; points = h[0] + pk + pd; dd = duration
                            if s.startswith(" "):
                                points += v.full(word); word = s[1:]
                            else:
                                word += s
                            if dd == 0 and h[7] >= 5:
                                dd = 1
                            fresh = (points, h[1] + (k,), k, a[:, i:i + 1], b[:, i:i + 1], word, h[6] + (t,), h[7] + 1 if dd == 0 else 0)
                        target = finished if t + dd >= T else frontier.setdefault(t + dd, {}); old = target.get(fresh[1])
                        if old is None:
                            target[fresh[1]] = fresh
                        else:  # same text on two paths: add them up
                            high, low = (fresh, old) if fresh[0] > old[0] else (old, fresh); target[fresh[1]] = (high[0] + float(np.log1p(np.exp(low[0] - high[0]))), *high[1:])
            frontier.pop(t, None)
        result = sorted(((h[0] + v.full(h[5]), h) for h in finished.values()), key=lambda x: -x[0])[:self.beam]
        return [("".join(self.vocab[k] for k in h[1]).strip(), p, [self.vocab[k] for k in h[1]], list(h[6])) for p, h in result]
