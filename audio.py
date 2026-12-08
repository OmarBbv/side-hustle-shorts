"""Voiceover (Kokoro TTS, free/offline) + generated background beat + mix.

Usage: python audio.py specs/x.json out/x/   -> writes vo.wav, music.wav, mix.wav, timing.json
"""
import json, os, re, sys
import numpy as np
import soundfile as sf

SR = 24000
LEAD_IN = 0.35      # silence before first line
GAP = 0.30          # pause between scenes
TAIL = 1.4          # hold on the last scene


def tts(spec, model_dir):
    engine = os.environ.get("TTS_ENGINE", spec.get("engine", "chatterbox"))
    clips = []
    if engine == "chatterbox":
        import torch
        from chatterbox.tts import ChatterboxTTS
        torch.manual_seed(spec.get("seed", 42))
        m = ChatterboxTTS.from_pretrained(device="cpu")
        rv = spec.get("refVoice")  # None = Chatterbox's built-in voice (the one used in the Gram ad)
        ref = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets/voice", rv) if rv else None
        for sc in spec["scenes"]:
            kw = {"audio_prompt_path": ref} if ref else {}
            w = m.generate(sc["vo"], exaggeration=spec.get("exaggeration", 0.6), cfg_weight=spec.get("cfg", 0.5), **kw)
            s = w.squeeze(0).cpu().numpy()
            if m.sr != SR:
                import scipy.signal as ss
                s = ss.resample_poly(s, SR, m.sr)
            clips.append(s)
    else:
        from kokoro_onnx import Kokoro
        k = Kokoro(os.path.join(model_dir, "kokoro.onnx"), os.path.join(model_dir, "voices.bin"))
        for sc in spec["scenes"]:
            s, sr = k.create(sc["vo"], voice=spec.get("voice", "af_heart"), speed=spec.get("speed", 1.08), lang="en-us")
            clips.append(s)
    out = []
    for s in clips:
        s = np.asarray(s, np.float32)
        idx = np.where(np.abs(s) > 0.01)[0]
        if len(idx):
            s = s[max(0, idx[0] - 600): idx[-1] + 1200]
        out.append(s)
    return out


def chunks(text, max_words=3):
    words = text.split()
    out, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) >= max_words or re.search(r"[.,!?;:]$", w):
            out.append(" ".join(cur)); cur = []
    if cur:
        out.append(" ".join(cur))
    return out


def music(duration, bpm=100, seed=7):
    rng = np.random.default_rng(seed)
    n = int(duration * SR)
    t = np.arange(n) / SR
    beat = 60.0 / bpm
    out = np.zeros(n, np.float32)
    # chord pad (Am - F - C - G), soft saw-ish via few harmonics, low-passed by design
    roots = [220.0, 174.61, 261.63, 196.0]
    thirds = [261.63, 220.0, 329.63, 246.94]
    fifths = [329.63, 261.63, 392.0, 293.66]
    bar = beat * 4
    for i in range(int(duration / bar) + 1):
        a, b = int(i * bar * SR), min(n, int((i + 1) * bar * SR))
        if a >= n:
            break
        tt = t[a:b] - t[a]
        env = np.minimum(1, tt / 0.4) * np.minimum(1, (bar - tt) / 0.3)
        c = i % 4
        sig = np.zeros(b - a)
        for f in (roots[c] / 2, roots[c], thirds[c], fifths[c]):
            for h, amp in ((1, 1.0), (2, 0.25), (3, 0.08)):
                sig += amp * np.sin(2 * np.pi * f * h * tt + rng.uniform(0, 6))
        out[a:b] += 0.035 * env * sig
    # kick on every beat, hat on off-beats, clap on 2 & 4
    for j in range(int(duration / beat) + 1):
        s0 = int(j * beat * SR)
        if s0 >= n:
            break
        L = min(int(0.25 * SR), n - s0)
        tt = np.arange(L) / SR
        f = 50 + 90 * np.exp(-tt * 35)
        out[s0:s0 + L] += 0.55 * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt * 9)
        h0 = int((j + 0.5) * beat * SR)
        if h0 < n:
            Lh = min(int(0.05 * SR), n - h0)
            noise = rng.standard_normal(Lh)
            noise = np.diff(np.concatenate([[0], noise]))  # crude high-pass
            out[h0:h0 + Lh] += 0.06 * noise * np.exp(-np.arange(Lh) / SR * 60)
        if j % 2 == 1:
            Lc = min(int(0.12 * SR), n - s0)
            out[s0:s0 + Lc] += 0.12 * rng.standard_normal(Lc) * np.exp(-np.arange(Lc) / SR * 30)
    out *= np.minimum(1, t / 0.5) * np.minimum(1, (duration - t) / 1.0)
    return out


def whoosh(length=0.45, seed=1):
    rng = np.random.default_rng(seed)
    L = int(length * SR)
    x = rng.standard_normal(L)
    # moving-average lowpass with sweeping window = cheap filter sweep
    env = np.sin(np.linspace(0, np.pi, L)) ** 2
    y = np.convolve(x, np.ones(12) / 12, mode="same")
    return (0.25 * y * env).astype(np.float32)


def main(spec_path, out_dir, model_dir):
    spec = json.load(open(spec_path))
    os.makedirs(out_dir, exist_ok=True)
    clips = tts(spec, model_dir)
    scenes, pos = [], LEAD_IN
    for sc, c in zip(spec["scenes"], clips):
        d = len(c) / SR
        start = pos - (LEAD_IN if not scenes else GAP / 2)
        parts = chunks(sc["vo"])
        weights = np.array([max(3, len(p)) for p in parts], float)
        bounds = np.concatenate([[0], np.cumsum(weights) / weights.sum()]) * d
        caps = [{"text": p, "start": round(pos + bounds[i], 3), "end": round(pos + bounds[i + 1], 3)} for i, p in enumerate(parts)]
        scenes.append({"start": round(max(0, start), 3), "voStart": round(pos, 3), "voEnd": round(pos + d, 3), "captions": caps})
        pos += d + GAP
    total = pos - GAP + TAIL
    for i, s in enumerate(scenes):
        s["end"] = round(scenes[i + 1]["start"] if i + 1 < len(scenes) else total, 3)

    n = int(total * SR)
    vo = np.zeros(n, np.float32)
    for s, c in zip(scenes, clips):
        a = int(s["voStart"] * SR)
        vo[a:a + len(c)] += c[: n - a]
    mus = music(total, bpm=spec.get("bpm", 100))
    # duck music under voice
    voice_env = np.convolve(np.abs(vo), np.ones(2400) / 2400, mode="same")
    duck = 1 - 0.55 * np.clip(voice_env / 0.03, 0, 1)
    fx = np.zeros(n, np.float32)
    w = whoosh()
    for s in scenes[1:]:
        a = max(0, int((s["start"] - 0.2) * SR))
        fx[a:a + len(w)] += w[: n - a]
    if not spec.get("transitionSfx", False):
        fx[:] = 0
    mix = 1.0 * vo + 0.5 * mus * duck + fx
    mix /= max(1.0, np.abs(mix).max() / 0.95)
    sf.write(os.path.join(out_dir, "mix.wav"), mix, SR)
    json.dump({"duration": round(total, 3), "scenes": scenes}, open(os.path.join(out_dir, "timing.json"), "w"), indent=1)
    print(f"audio ok: {total:.1f}s, {len(scenes)} scenes")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], os.environ.get("KOKORO_DIR", "models"))
