"""Procedural score, ambience and SFX + final mix (numpy only, no samples).

    python tools/audio.py [--project medieval_castle]

Reads build/<project>/edit.json (scene frame ranges) and audio/timings.json
(narration), writes to build/<project>/audio/:
    music_long.wav, amb_long.wav, mix_long.wav     (whole film, 48 kHz stereo)
    music_reels.wav, mix_reels.wav                 (reels cut, see reels_edit.json)
    audio_cues.json                                (what plays when — editors' cue sheet)

Everything is synthesised so it is licence-free: modal (D Dorian) medieval
style score — drone, plucked harp/lute, bowed vielle, frame drum — plus wind,
birds, river, chisel/hammer/pick and timber-creak layers per scene.
"""
import argparse, json, os, wave
import numpy as np

SR = 48000
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RNG = np.random.default_rng(7)

# ------------------------------------------------------------------ io
def read_wav(p):
    with wave.open(p) as w:
        sr, n, ch = w.getframerate(), w.getnframes(), w.getnchannels()
        a = np.frombuffer(w.readframes(n), np.int16).astype(np.float32) / 32768
    if ch == 2:
        a = a.reshape(-1, 2).mean(1)
    if sr != SR:
        t_old = np.arange(len(a)) / sr
        t_new = np.arange(int(len(a) * SR / sr)) / SR
        a = np.interp(t_new, t_old, a).astype(np.float32)
    return a


def write_wav(p, a):
    a = np.asarray(a, np.float32)
    if a.ndim == 1:
        a = np.stack([a, a], 1)
    a = np.clip(a, -1, 1)
    with wave.open(p, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((a * 32767).astype(np.int16).tobytes())


# ------------------------------------------------------------------ dsp
def fft_filter(x, lo=None, hi=None, order=2):
    """Zero-phase band filter in the frequency domain (Butterworth-shaped magnitude)."""
    n = len(x)
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(n, 1 / SR)
    g = np.ones_like(f)
    if hi:
        g /= np.sqrt(1 + (f / hi) ** (2 * order))
    if lo:
        g *= 1 / np.sqrt(1 + (lo / np.maximum(f, 1e-3)) ** (2 * order))
    return np.fft.irfft(X * g, n).astype(np.float32)


def noise(n, color="pink"):
    X = np.fft.rfft(RNG.standard_normal(n))
    f = np.fft.rfftfreq(n, 1 / SR); f[0] = f[1]
    X /= {"white": 1, "pink": np.sqrt(f), "brown": f}[color]
    y = np.fft.irfft(X, n)
    return (y / (np.abs(y).max() + 1e-9)).astype(np.float32)


def smooth_env(n, rate_hz, depth, base=1.0):
    """Slow random modulation (gusts, swells)."""
    k = max(4, int(n / SR * rate_hz) + 4)
    pts = RNG.uniform(-1, 1, k)
    e = np.interp(np.linspace(0, k - 1, n), np.arange(k), pts)
    e = fft_filter(e.astype(np.float32), hi=rate_hz)
    return np.clip(base + depth * e / (np.abs(e).max() + 1e-9), 0, None)


def reverb_ir(seconds=2.4, damp=0.55):
    n = int(seconds * SR)
    t = np.arange(n) / SR
    ir = np.stack([RNG.standard_normal(n), RNG.standard_normal(n)], 1) * np.exp(-6.9 * t / seconds)[:, None]
    # high frequencies die faster: blend with low-passed copy over time
    lp = np.stack([fft_filter(ir[:, i].astype(np.float32), hi=2500) for i in range(2)], 1)
    w = np.clip(t / (seconds * damp), 0, 1)[:, None]
    ir = ir * (1 - w) + lp * w
    ir[: int(0.012 * SR)] *= np.linspace(0, 1, int(0.012 * SR))[:, None]
    return (ir / np.sqrt((ir ** 2).sum(0))).astype(np.float32)


def convolve(x, ir):
    n = len(x) + len(ir) - 1
    N = 1 << int(np.ceil(np.log2(n)))
    X = np.fft.rfft(x, N)
    out = [np.fft.irfft(X * np.fft.rfft(ir[:, c], N), N)[: len(x)] for c in range(ir.shape[1])]
    return np.stack(out, 1).astype(np.float32)


def pan(x, p):
    """p in [-1, 1] -> stereo (constant power)."""
    a = (p + 1) * np.pi / 4
    return np.stack([x * np.cos(a), x * np.sin(a)], 1)


def add(buf, sig, t, gain=1.0):
    i = int(t * SR)
    if i >= len(buf) or i + len(sig) <= 0:
        return
    s = sig[max(0, -i):]
    i = max(0, i)
    m = min(len(s), len(buf) - i)
    buf[i:i + m] += gain * s[:m]


# ------------------------------------------------------------------ instruments
NOTE = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def hz(name):
    """'D3', 'F#4', 'Bb3' -> Hz"""
    n, rest = name[0], name[1:]
    acc = 0
    if rest and rest[0] in "#b":
        acc = 1 if rest[0] == "#" else -1
        rest = rest[1:]
    midi = 12 * (int(rest) + 1) + NOTE[n] + acc
    return 440.0 * 2 ** ((midi - 69) / 12)


def pluck(f, dur=2.6, bright=1.0):
    """Harp / lute: decaying harmonic series, upper partials die faster."""
    n = int(dur * SR); t = np.arange(n) / SR
    y = np.zeros(n, np.float32)
    for k in range(1, 14):
        fk = f * k * (1 + 0.0004 * k * k)
        if fk > 12000:
            break
        amp = (1 / k ** 1.25) * (1 if k < 4 else bright) * (0.6 + 0.4 * np.sin(k * 1.7))
        y += amp * np.exp(-t * (1.6 + 0.9 * k)) * np.sin(2 * np.pi * fk * t + RNG.uniform(0, 6.28))
    a = int(0.004 * SR)
    y[:a] *= np.linspace(0, 1, a)
    return y * 0.32


def bowed(f, dur, vib=5.2, att=0.25, rel=0.5, nh=10, bright=0.8):
    """Vielle / fiddle-like bowed tone with vibrato and bow noise."""
    n = int(dur * SR); t = np.arange(n) / SR
    vibr = 1 + 0.005 * np.sin(2 * np.pi * vib * t) * np.clip(t / 0.6, 0, 1)
    ph = 2 * np.pi * np.cumsum(f * vibr) / SR
    y = np.zeros(n, np.float32)
    for k in range(1, nh + 1):
        form = 1.0 + 1.2 * np.exp(-((f * k - 900) / 500) ** 2) + 0.6 * np.exp(-((f * k - 2600) / 700) ** 2)
        y += (bright ** (k - 1)) / k * form * np.sin(k * ph)
    y += 0.03 * fft_filter(RNG.standard_normal(n).astype(np.float32), lo=f * 2, hi=6000)
    env = np.minimum(np.clip(t / att, 0, 1), np.clip((dur - t) / rel, 0, 1)) ** 1.5
    return (y * env * 0.12).astype(np.float32)


def drone(f, dur, nh=12, swell=0.15):
    n = int(dur * SR); t = np.arange(n) / SR
    y = np.zeros(n, np.float32)
    for det in (-0.12, 0.0, 0.13):
        for k in range(1, nh + 1):
            y += (0.7 ** k) * np.sin(2 * np.pi * (f + det) * k * t + RNG.uniform(0, 6.28))
    env = smooth_env(n, 0.15, swell)
    fade = np.minimum(np.clip(t / 3, 0, 1), np.clip((dur - t) / 3, 0, 1))
    return (y * env * fade * 0.05).astype(np.float32)


def frame_drum(accent=1.0):
    n = int(0.6 * SR); t = np.arange(n) / SR
    f = 62 + 40 * np.exp(-t * 30)
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 7)
    slap = fft_filter(RNG.standard_normal(n).astype(np.float32), lo=300, hi=3000) * np.exp(-t * 45)
    return ((body * 0.8 + slap * 0.25 * accent) * 0.5 * accent).astype(np.float32)


def bell(f, dur=4.0):
    n = int(dur * SR); t = np.arange(n) / SR
    y = np.zeros(n, np.float32)
    for r, a, d in ((0.5, 0.5, 0.8), (1, 1, 1.2), (1.19, 0.5, 1.6), (1.5, 0.35, 2.0), (2.0, 0.3, 2.6), (2.76, 0.2, 3.4)):
        y += a * np.exp(-t * d) * np.sin(2 * np.pi * f * r * t)
    return y * 0.12


def boom(dur=3.5):
    n = int(dur * SR); t = np.arange(n) / SR
    y = np.sin(2 * np.pi * np.cumsum(48 - 14 * t / dur) / SR) * np.exp(-t * 1.4)
    y += 0.4 * fft_filter(noise(n, "brown"), hi=180) * np.exp(-t * 1.8)
    a = int(0.01 * SR); y[:a] *= np.linspace(0, 1, a)
    return (y * 0.6).astype(np.float32)


# ------------------------------------------------------------------ SFX (worksite)
def clink(f0=None):
    """Chisel on stone: short inharmonic metallic tick."""
    f0 = f0 or RNG.uniform(2300, 3600)
    n = int(0.18 * SR); t = np.arange(n) / SR
    y = sum(a * np.sin(2 * np.pi * f0 * r * t) * np.exp(-t * d)
            for r, a, d in ((1, 1, 38), (1.47, 0.6, 50), (2.09, 0.4, 70), (2.81, 0.25, 90)))
    y += 0.5 * fft_filter(RNG.standard_normal(n).astype(np.float32), lo=1500) * np.exp(-t * 300)
    return (y * 0.25).astype(np.float32)


def thud(low=90):
    """Pick / mallet / stone set down."""
    n = int(0.35 * SR); t = np.arange(n) / SR
    y = np.sin(2 * np.pi * np.cumsum(low + 60 * np.exp(-t * 40)) / SR) * np.exp(-t * 18)
    y += 0.6 * fft_filter(RNG.standard_normal(n).astype(np.float32), lo=150, hi=1800) * np.exp(-t * 40)
    return (y * 0.35).astype(np.float32)


def scrape():
    """Shovel into soil."""
    n = int(RNG.uniform(0.35, 0.6) * SR); t = np.arange(n) / SR
    y = fft_filter(RNG.standard_normal(n).astype(np.float32), lo=400, hi=3500)
    env = np.sin(np.pi * t / t[-1]) ** 2
    return (y * env * 0.18).astype(np.float32)


def wood_knock():
    n = int(0.25 * SR); t = np.arange(n) / SR
    f = RNG.uniform(380, 520)
    y = (np.sin(2 * np.pi * f * t) + 0.5 * np.sin(2 * np.pi * f * 2.3 * t)) * np.exp(-t * 35)
    y += 0.4 * fft_filter(RNG.standard_normal(n).astype(np.float32), lo=600, hi=4000) * np.exp(-t * 120)
    return (y * 0.3).astype(np.float32)


def creak(dur=1.4):
    """Treadwheel / timber creak: rough low pulse train with gliding pitch."""
    n = int(dur * SR); t = np.arange(n) / SR
    f = 28 + 18 * np.sin(np.pi * t / dur) + 6 * smooth_env(n, 3, 1, 0)
    ph = np.cumsum(f) / SR
    y = (np.mod(ph, 1) < 0.08).astype(np.float32)
    y = fft_filter(y, lo=250, hi=2200) * np.sin(np.pi * t / dur) ** 0.5
    return (y * 0.6).astype(np.float32)


def bird():
    n = int(RNG.uniform(0.12, 0.3) * SR); t = np.arange(n) / SR
    f = RNG.uniform(2800, 4600) + RNG.uniform(-1500, 1500) * (t / t[-1]) + 300 * np.sin(2 * np.pi * RNG.uniform(15, 35) * t)
    y = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.sin(np.pi * t / t[-1]) ** 2
    return (y * 0.08).astype(np.float32)


def bird_phrase():
    out = []
    for _ in range(RNG.integers(2, 6)):
        out.append(bird()); out.append(np.zeros(int(RNG.uniform(0.04, 0.15) * SR), np.float32))
    return np.concatenate(out)


# ------------------------------------------------------------------ score
# D Dorian. Each scene: chord roots per bar, intensity 0..1, tempo
PROG = {
    "s1": (["D", "D", "C", "D", "F", "C", "D", "D"], 0.25, 72),
    "s2": (["D", "C", "D", "A", "D", "C", "G", "D"], 0.45, 84),
    "s3": (["A", "G", "A", "D", "A", "G", "F", "A"], 0.5, 88),
    "s4": (["D", "F", "C", "D", "D", "F", "G", "A"], 0.65, 92),
    "s5": (["G", "D", "F", "C", "G", "D", "A", "D"], 0.75, 92),
    "s6": (["F", "C", "D", "A", "F", "C", "G", "D"], 0.45, 80),
    "s7": (["D", "F", "C", "G", "D", "F", "A", "D"], 0.95, 76),
}
SCALE = ["D", "E", "F", "G", "A", "B", "C"]
CHORD = {"D": ["D", "F", "A"], "C": ["C", "E", "G"], "F": ["F", "A", "C"], "G": ["G", "B", "D"],
         "A": ["A", "C", "E"]}


def octave_note(n, octv):
    return hz(f"{n}{octv}")


def melody_line(roots, beats_per_bar, rng):
    """Step-wise modal melody, chord tone on each downbeat."""
    notes = []
    cur = SCALE.index(CHORD[roots[0]][0]) + 7
    for r in roots:
        tgt = [SCALE.index(c) + 7 for c in CHORD[r]]
        cur = min(tgt + [t + 7 for t in tgt], key=lambda v: abs(v - cur) + (0 if v != cur else 0.5))
        notes.append((cur, 2))
        for _ in range(beats_per_bar - 2):
            cur = int(np.clip(cur + rng.choice([-2, -1, -1, 1, 1, 2, 0]), 5, 15))
            notes.append((cur, 1))
    return notes


def deg_hz(d, base_oct=4):
    name = SCALE[d % 7]
    octv = base_oct + d // 7 - 1 + (1 if SCALE.index(name) < SCALE.index("D") or name in ("D",) and False else 0)
    # D Dorian degrees counted from D: C and B belong to the octave above D's
    return hz(f"{name}{octv + (1 if name in ('C',) else 0)}")


def score_scene(sid, dur, music, rng, t0, fade_in=1.5, fade_out=1.5):
    roots, inten, bpm = PROG[sid]
    beat = 60 / bpm
    bar = 4 * beat
    nbars = int(np.ceil(dur / bar))
    roots = (roots * 4)[:nbars]
    n = int(dur * SR)
    L = np.zeros((n + SR * 4, 2), np.float32)
    # drone on D (fifth above at higher intensity)
    L += pan(np.pad(drone(hz("D2"), dur + 2), (0, n + SR * 4 - int((dur + 2) * SR))), 0)[: len(L)] * (0.7 + 0.5 * inten)
    if inten > 0.4:
        L += pan(np.pad(drone(hz("A2"), dur + 2, swell=0.25), (0, n + SR * 4 - int((dur + 2) * SR))), 0.1)[: len(L)] * 0.5 * inten
    # harp arpeggios
    for b, r in enumerate(roots):
        tb = b * bar
        ch = CHORD[r]
        pattern = [ch[0] + "3", ch[1] + "3", ch[2] + "3", ch[0] + "4", ch[2] + "3", ch[1] + "4", ch[2] + "3", ch[1] + "3"]
        step = beat / 2 if inten > 0.35 else beat
        for i, nm in enumerate(pattern[: int(bar / step)]):
            if rng.random() < (0.12 if inten > 0.5 else 0.25):
                continue
            add(L, pan(pluck(hz(nm), bright=0.7 + 0.3 * inten), rng.uniform(-0.5, 0.5)), tb + i * step + rng.normal(0, 0.008),
                0.55 + 0.25 * rng.random())
        # bass on downbeat
        add(L, pan(pluck(hz(ch[0] + "2"), dur=3.0, bright=0.5), 0), tb, 0.6)
    # vielle melody for mid/high intensity
    if inten >= 0.45:
        notes = melody_line(roots, 4, rng)
        t = 0.0
        for d, nb in notes:
            if t > dur - 1:
                break
            if rng.random() < 0.15 and nb == 1:
                t += nb * beat; continue
            name = SCALE[d % 7]; octv = 3 + d // 7 + (1 if SCALE.index(name) >= SCALE.index("C") else 0)
            f = hz(f"{name}{octv}")
            add(L, pan(bowed(f, nb * beat * 1.05 + 0.15, bright=0.75 + 0.15 * inten), 0.25), t, 0.55 + 0.4 * inten)
            t += nb * beat
    # frame drum ostinato
    if inten >= 0.45:
        for b in range(nbars):
            tb = b * bar
            hits = [(0, 1.0), (1.5, 0.5), (2, 0.8), (3, 0.45)] if inten < 0.7 else \
                   [(0, 1.0), (0.75, 0.35), (1.5, 0.6), (2, 0.9), (2.75, 0.35), (3, 0.5), (3.5, 0.45)]
            for pos, acc in hits:
                add(L, pan(frame_drum(acc), -0.2), tb + pos * beat + rng.normal(0, 0.006), 0.55 * inten)
    if sid == "s7":
        for i, nm in enumerate(["D4", "A4", "D5"]):
            add(L, pan(bell(hz(nm), 6), (-0.4, 0.4, 0)[i]), 0.2 + i * 0.05, 0.7)
        add(L, pan(bell(hz("D4"), 8), 0), dur - 7.5, 0.6)
    L = L[:n]
    fi, fo = int(fade_in * SR), int(fade_out * SR)
    L[:fi] *= np.linspace(0, 1, fi)[:, None]
    L[-fo:] *= np.linspace(1, 0, fo)[:, None]
    add(music, L, t0)


# ------------------------------------------------------------------ ambience
AMB = {  # wind, birds/min, river, clinks/s, thuds/s, scrapes/s, knocks/s, creaks/min
    "s1": dict(wind=0.9, birds=10, river=0.0, clink=0.0, thud=0.0, scrape=0.0, knock=0.15, creak=0),
    "s2": dict(wind=0.6, birds=4, river=0.0, clink=0.3, thud=1.2, scrape=1.3, knock=0.3, creak=0),
    "s3": dict(wind=0.5, birds=4, river=0.5, clink=3.0, thud=0.8, scrape=0.2, knock=0.2, creak=1),
    "s4": dict(wind=0.6, birds=2, river=0.0, clink=2.2, thud=0.9, scrape=0.4, knock=0.8, creak=6),
    "s5": dict(wind=0.7, birds=2, river=0.0, clink=1.8, thud=0.7, scrape=0.2, knock=1.2, creak=5),
    "s6": dict(wind=0.5, birds=6, river=0.0, clink=0.8, thud=0.4, scrape=0.2, knock=1.6, creak=2),
    "s7": dict(wind=1.0, birds=8, river=0.0, clink=0.0, thud=0.0, scrape=0.0, knock=0.0, creak=0),
}


def ambience_scene(sid, dur, amb, t0, rng):
    p = AMB[sid]
    n = int(dur * SR)
    L = np.zeros((n, 2), np.float32)
    # wind: two decorrelated pink noises, band-limited, gusting
    for c in range(2):
        w = fft_filter(noise(n, "pink"), lo=120, hi=900 + 500 * c)
        L[:, c] += w * smooth_env(n, 0.25, 0.6, 0.7) * 0.09 * p["wind"]
    if p["river"]:
        r = fft_filter(noise(n, "white"), lo=500, hi=5000) * smooth_env(n, 4, 0.3)
        L += pan(r * 0.035 * p["river"], 0.4)
    def scatter(rate, gen, gain, spread=0.8):
        if rate <= 0:
            return
        t = rng.exponential(1 / rate)
        while t < dur:
            add(L, pan(gen(), rng.uniform(-spread, spread)), t, gain * rng.uniform(0.4, 1.0))
            t += rng.exponential(1 / rate)
    scatter(p["birds"] / 60, bird_phrase, 0.6)
    # chisel work comes in little rhythmic bursts
    if p["clink"]:
        t = 0.2
        while t < dur:
            k = rng.integers(3, 8); per = rng.uniform(0.28, 0.45); pp = rng.uniform(-0.8, 0.8); f0 = rng.uniform(2300, 3600)
            g = rng.uniform(0.25, 0.8)
            for i in range(k):
                add(L, pan(clink(f0 * rng.uniform(0.98, 1.02)), pp), t + i * per, g)
            t += k * per + rng.exponential(1 / p["clink"]) * 3
    scatter(p["thud"], thud, 0.7)
    scatter(p["scrape"], scrape, 0.8)
    scatter(p["knock"], wood_knock, 0.6)
    scatter(p["creak"] / 60, creak, 0.5, 0.5)
    fi = int(0.6 * SR)
    L[:fi] *= np.linspace(0, 1, fi)[:, None]
    L[-fi:] *= np.linspace(1, 0, fi)[:, None]
    add(amb, L, t0)


# ------------------------------------------------------------------ mix helpers
def envelope(x, attack=0.05, release=0.4):
    """Smoothed speech envelope 0..1 for ducking (block-based, vectorised)."""
    blk = int(0.02 * SR)
    m = np.abs(x[: len(x) // blk * blk]).reshape(-1, blk).max(1)
    on = (m > 0.02).astype(np.float32)
    # dilate by release, smooth
    k = int(release / 0.02)
    on = np.convolve(on, np.ones(k), "same") > 0
    on = np.convolve(on.astype(np.float32), np.ones(5) / 5, "same")
    e = np.repeat(on, blk)
    return np.pad(e, (0, len(x) - len(e)))


def normalize(x, peak=0.89):
    return x * (peak / (np.abs(x).max() + 1e-9))


def rms_db(x):
    return 20 * np.log10(np.sqrt((x ** 2).mean()) + 1e-9)


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", default="medieval_castle")
    a = ap.parse_args()
    B = os.path.join(ROOT, "build", a.project)
    A = os.path.join(B, "audio")
    edit = json.load(open(os.path.join(B, "edit.json")))
    tim = json.load(open(os.path.join(A, "timings.json")))
    fps = edit["fps"]
    total = edit["frame_end"] / fps
    import importlib.util, sys
    sys.path.insert(0, os.path.join(ROOT, "projects", a.project))
    spec = importlib.util.spec_from_file_location("scn_timing", os.path.join(ROOT, "projects", a.project, "scenes.py"))
    HEAD, TITLE = 0.8, 4.0
    rng = np.random.default_rng(3)
    n = int((total + 1) * SR)
    music = np.zeros((n, 2), np.float32)
    amb = np.zeros((n, 2), np.float32)
    nar = np.zeros(n, np.float32)
    cues = dict(fps=fps, duration=round(total, 3), music=[], ambience=[], narration=[], sfx=[])
    ir = reverb_ir(2.6)
    for i, sc in enumerate(tim["long"]):
        sid = sc["scene"]
        f0, L = edit["scenes"][sid]
        t0 = (f0 - 1) / fps
        dur = L / fps
        tn = t0 + HEAD + (TITLE if i == 0 else 0.0)
        add(nar, read_wav(sc["wav"]), tn)
        for c in sc["cues"]:
            cues["narration"].append(dict(scene=sid, start=round(tn + c["start"], 3), end=round(tn + c["end"], 3), text=c["text"]))
        ov = 0.0 if i == 0 else 1.0       # crossfade overlap between scene cues
        score_scene(sid, dur + ov + 1.0, music, rng, max(0, t0 - ov), fade_in=1.5 if i else 3.0, fade_out=2.0)
        roots, inten, bpm = PROG[sid]
        cues["music"].append(dict(scene=sid, start=round(t0, 3), end=round(t0 + dur, 3), bpm=bpm, intensity=inten,
                                  mode="D Dorian", chords=roots))
        ambience_scene(sid, dur + 0.6, amb, max(0, t0 - 0.3), rng)
        cues["ambience"].append(dict(scene=sid, start=round(t0, 3), end=round(t0 + dur, 3), **AMB[sid]))
    # SFX hits: title boom, finale boom
    s7f0 = edit["scenes"]["s7"][0]
    for t, what in ((0.3, "title_boom"), ((s7f0 - 1) / fps + 0.05, "finale_boom")):
        add(music, pan(boom(), 0), t, 0.8)
        cues["sfx"].append(dict(t=round(t, 3), name=what))
    music = music * 0.7 + convolve(music.mean(1), ir) * 0.35
    amb = amb + convolve(amb.mean(1), ir) * 0.15
    duck = envelope(nar)
    mus_g = (1 - 0.5 * duck)[:, None]
    amb_g = (1 - 0.35 * duck)[:, None]
    narS = np.stack([nar, nar], 1) * 1.0
    mix = narS + normalize(music, 0.5) * mus_g * 0.85 + normalize(amb, 0.5) * amb_g * 0.55
    mix = normalize(mix, 0.9)[: int(total * SR)]     # loudness (-14 LUFS) is set at encode time
    write_wav(os.path.join(A, "music_long.wav"), normalize(music, 0.9)[: int(total * SR)])
    write_wav(os.path.join(A, "amb_long.wav"), normalize(amb, 0.9)[: int(total * SR)])
    write_wav(os.path.join(A, "mix_long.wav"), mix)
    print("long mix", round(total, 2), "s  narration rms", round(rms_db(nar), 1), "mix rms", round(rms_db(mix), 1))

    # ---------------- reels
    re = json.load(open(os.path.join(B, "reels_edit.json")))
    rt = re["duration"]
    n = int((rt + 1) * SR)
    rm = np.zeros((n, 2), np.float32); ra = np.zeros((n, 2), np.float32); rn = np.zeros(n, np.float32)
    add(rn, read_wav(tim["reels"]["wav"]), re["narration_start"])
    # score: s4-like drive under whole reel, s7 bells at the end
    score_scene("s4", rt + 1, rm, rng, 0, fade_in=0.5, fade_out=2.0)
    for i, nm in enumerate(["D4", "A4", "D5"]):
        add(rm, pan(bell(hz(nm), 6), (-0.4, 0.4, 0)[i]), re["finale_t"] + i * 0.05, 0.7)
    add(rm, pan(boom(), 0), 0.05, 0.8)
    for seg in re["segments"]:
        ambience_scene(seg["scene"], seg["dur"] + 0.3, ra, seg["t"], rng)
    rm = rm * 0.7 + convolve(rm.mean(1), ir) * 0.35
    duck = envelope(rn)
    rmix = np.stack([rn, rn], 1) + normalize(rm, 0.5) * (1 - 0.45 * duck)[:, None] * 0.9 + \
        normalize(ra, 0.5) * (1 - 0.35 * duck)[:, None] * 0.45
    rmix = normalize(rmix, 0.9)[: int(rt * SR)]
    write_wav(os.path.join(A, "mix_reels.wav"), rmix)
    cues["reels"] = dict(duration=rt, narration_start=re["narration_start"], score="s4 drive + s7 bells",
                         finale_bells=re["finale_t"])
    json.dump(cues, open(os.path.join(A, "audio_cues.json"), "w"), indent=1, ensure_ascii=False)
    print("reels mix", rt, "s")


if __name__ == "__main__":
    main()
