"""timing.json -> score.wav. numpy only, no samples. python score.py
One event = {"t": sec, "kind": ..., "pan": -1..1, "gain": 0..1, "note": MIDI number (pad: a list is a chord)}
Optional: "len" seconds, "bend" semitones the pluck slides (+12 = boing up, -12 = fall)."""
import json, pathlib, wave
import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
T = json.loads((HERE / "timing.json").read_text())
SR, FPS, LUFS, CEIL = 48000, T["fps"], -14.0, 10 ** (-1.6 / 20)   # ceiling leaves 0.6 dB for the AAC encoder
N = round(T["duration"] * SR)
rng = np.random.default_rng(7)                                    # seeded: same score every run
hz = lambda n: 440 * 2 ** ((n - 69) / 12)
sec = lambda s: np.arange(int(s * SR)) / SR
osc = lambda f: np.sin(2 * np.pi * np.cumsum(f) / SR)             # f is a frequency per sample
fade = lambda t, s: np.clip((t[-1] - t) / s, 0, 1)                # no click at the end

def band(n, lo, hi):                                              # noise between lo and hi Hz
    F = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR)
    x = np.fft.irfft(F / (1 + (lo / np.maximum(f, 1)) ** 4) / (1 + (f / hi) ** 4), n)
    return x / np.abs(x).max()

# ---- seven instruments: each returns one mono sound ---------------------------------------
def kick(e):                                                      # sine that falls to its note
    t = sec(.35); f = hz(e["note"])
    return osc(f * (1 + 3.5 * np.exp(-t * 38))) * np.exp(-t * 11) * fade(t, .05)
def bass(e):                                                      # four harmonics, high ones die first
    t = sec(e.get("len", .4)); f = hz(e["note"])
    return sum(np.sin(2 * np.pi * f * k * t) / k * np.exp(-t * (2 + 5 * k)) for k in (1, 2, 3, 4)) * fade(t, .05)
def pluck(e):                                                     # string or marimba, can slide
    t = sec(e.get("len", .7)); f = hz(e["note"] + e.get("bend", 0) * (1 - np.exp(-t * 9)))
    return sum(osc(f * k) / k ** 1.6 * np.exp(-t * (4 + 4 * k)) for k in (1, 2, 3, 4)) * (1 - np.exp(-t * 900)) * fade(t, .05)
def impact(e):                                                    # body thump + skin slap
    t = sec(.5); f = hz(e["note"])
    return osc(f * (1 + 2 * np.exp(-t * 45))) * np.exp(-t * 14) * fade(t, .1) + .5 * band(len(t), 200, 2600) * np.exp(-t * 55)
def tick(e):                                                      # tiny wood click
    t = sec(.06); return (np.sin(2 * np.pi * hz(e["note"]) * t) + .3 * band(len(t), 3000, 9000)) * np.exp(-t * 110)
def whoosh(e):                                                    # noise that climbs INTO its event
    L = e.get("len", .5); t = sec(L * 1.4); f = hz(e["note"])
    return sum(band(len(t), f * 2 ** (k - 3), f * 2 ** (k - 2.2)) * np.exp(-((t - L * (.55 + .15 * k)) / (L * .16)) ** 2) * fade(t, .1)
               for k in range(4))
def pad(e):                                                       # soft chord, slow in, slow out
    L = e.get("len", 2); t = sec(L + .6); env = np.minimum(1, t / .25) * np.clip((L + .6 - t) / .6, 0, 1)
    notes = e["note"] if isinstance(e["note"], list) else [e["note"]]
    return sum(np.sin(2 * np.pi * hz(n + d) * k * t + n) / k ** 2.2 for n in notes for d in (-.05, .05) for k in (1, 2, 3)) * env / len(notes) / 2

HITS, SEND = ("kick", "impact"), dict(kick=.03, bass=.03, pad=.25, pluck=.3, whoosh=.2, impact=.12, tick=.2)
hits, soft, wet = np.zeros((3, N, 2))
for e in T["events"]:
    x = globals()[e["kind"]](e)
    p = int(np.argmax(np.abs(x[:int(.03 * SR)]))) if e["kind"] not in ("whoosh", "pad") else 0
    if e["kind"] == "whoosh": p = int(e.get("len", .5) * SR)
    x = x * (np.sign(x[p]) or 1) * e.get("gain", .5)              # all peaks point up, so they add
    at = round((e["t"] + 1 / FPS) * SR) - p                       # THE RULE: peak = event + 1 frame
    a = (e.get("pan", 0) + 1) * np.pi / 4
    st = np.outer(x, [np.cos(a), np.sin(a)])
    np.add.at(hits if e["kind"] in HITS + ("pluck", "tick") else soft, np.arange(at, at + len(x)) % N, st)   # tails wrap: it loops
    np.add.at(wet, np.arange(at, at + len(x)) % N, st * SEND[e["kind"]])
# the room: 0.9 s of decaying noise, a different one per ear
t = sec(.9); ir = np.stack([band(len(t), 250, 5000) * np.exp(-t * 7) * (t > .012) for _ in "LR"], 1) * .12
wet = np.fft.irfft(np.fft.rfft(wet, axis=0) * np.fft.rfft(ir, N, axis=0), N, axis=0)
# ducking: music steps back 8 dB under every kick and impact, returns in about 0.2 s
duck, c = np.ones(N), np.arange(N) / SR
for e in T["events"]:
    if e["kind"] in HITS:
        s = (c - e["t"]) % T["duration"]
        duck = np.minimum(duck, 1 - .6 * np.exp(-s / .1) * np.minimum(1, s / .004))
mix = hits + (soft + wet) * duck[:, None]

# ---- master: loudness first, then a look-ahead limiter on true peaks ------------------------
def lufs(x):                                                      # ITU-R BS.1770, K filter done in the FFT
    z = np.exp(-2j * np.pi * np.fft.rfftfreq(N, 1 / SR) / SR)
    q = lambda b, a: (b[0] + b[1] * z + b[2] * z * z) / (1 + a[0] * z + a[1] * z * z)
    K = q((1.53512486, -2.69169619, 1.19839281), (-1.69065929, .73248077)) * q((1, -2, 1), (-1.99004745, .99007225))
    p = (np.fft.irfft(np.fft.rfft(x, axis=0) * K[:, None], N, axis=0) ** 2).sum(1)
    b = np.array([p[i:i + 19200].mean() for i in range(0, N - 19199, 4800)]); db = lambda v: -.691 + 10 * np.log10(v + 1e-12)
    b = b[db(b) > -70]; return db(b[db(b) > db(b.mean()) - 10].mean())
def true_peak(x):                                                 # 4x oversampled, per sample
    return np.abs(np.fft.irfft(np.fft.rfft(x, axis=0), 4 * N, axis=0) * 4).max(1).reshape(N, 4).max(1)
W, gain = 241, 1.0                                                # 241 samples = 5 ms window
for _ in range(6):
    gain *= 10 ** ((LUFS - lufs(mix * gain if _ == 0 else out)) / 20)
    need = np.minimum(1, CEIL / (true_peak(mix * gain) + 1e-9))
    low = np.lib.stride_tricks.sliding_window_view(np.pad(need, W - 1, mode="wrap"), W).min(1)
    win = np.hanning(W + 2)[1:-1]
    out = mix * gain * np.convolve(low, win / win.sum(), "valid")[:, None]
with wave.open(str(HERE / "score.wav"), "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((np.clip(out, -1, 1) * 32767).round().astype("<i2").tobytes())
print(f"score.wav {N / SR:.2f} s, {lufs(out):.1f} LUFS, true peak {20 * np.log10(true_peak(out).max()):.1f} dB, limiter max {-20 * np.log10(low.min()):.1f} dB")
