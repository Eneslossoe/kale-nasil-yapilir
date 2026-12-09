"""Synthesize the Turkish narration with Piper (offline, CC0 voice).

Run with the TTS venv:  python tools/tts.py [--voice fahrettin] [--project medieval_castle]
Outputs to build/<project>/audio/: one WAV per scene (long) + reels.wav,
plus timings.json (line start/end) used for subtitles and edit timing.
"""
import argparse, importlib.util, json, os, sys, wave
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VOICES = os.environ.get("HCS_VOICES", "/home/user/assets_dl/tts")


def load_narration(project):
    p = os.path.join(ROOT, "projects", project, "narration.py")
    spec = importlib.util.spec_from_file_location("narration", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def synth(voice, text, length_scale):
    from piper import SynthesisConfig
    cfg = SynthesisConfig(length_scale=length_scale, noise_scale=0.55, noise_w_scale=0.7)
    chunks = list(voice.synthesize(text, syn_config=cfg))
    sr = chunks[0].sample_rate
    a = np.concatenate([c.audio_float_array for c in chunks])
    return a.astype(np.float32), sr


def write_wav(path, a, sr):
    a = np.clip(a, -1, 1)
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((a * 32767).astype(np.int16).tobytes())


def trim(a, sr, thr=0.01):
    idx = np.where(np.abs(a) > thr)[0]
    if not len(idx):
        return a
    s = max(0, idx[0] - int(0.03 * sr)); e = min(len(a), idx[-1] + int(0.08 * sr))
    return a[s:e]


def build(lines, voice, length_scale, lead=0.25):
    out, sr, cues, t = [], None, [], lead
    for text, pause in lines:
        a, sr = synth(voice, text, length_scale)
        a = trim(a, sr)
        if not out:
            out.append(np.zeros(int(lead * sr), np.float32))
        d = len(a) / sr
        cues.append(dict(text=text, start=round(t, 3), end=round(t + d, 3)))
        out.append(a)
        out.append(np.zeros(int(pause * sr), np.float32))
        t += d + pause
    return np.concatenate(out), sr, cues


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", default="medieval_castle")
    ap.add_argument("--voice", default="fahrettin")
    ap.add_argument("--speed", type=float, default=1.0, help=">1 slower")
    a = ap.parse_args()
    from piper import PiperVoice
    vd = os.path.join(VOICES, f"vits-piper-tr_TR-{a.voice}-medium", f"tr_TR-{a.voice}-medium.onnx")
    voice = PiperVoice.load(vd)
    nar = load_narration(a.project)
    od = os.path.join(ROOT, "build", a.project, "audio")
    os.makedirs(od, exist_ok=True)
    timings = {"voice": a.voice, "long": [], "reels": None}
    for sc in nar.LONG:
        audio, sr, cues = build(sc["lines"], voice, 1.06 * a.speed)
        p = os.path.join(od, f"nar_{sc['scene']}.wav")
        write_wav(p, audio, sr)
        timings["long"].append(dict(scene=sc["scene"], title=sc["title"], wav=p, dur=round(len(audio) / sr, 3), cues=cues))
        print(sc["scene"], round(len(audio) / sr, 2), "s")
    audio, sr, cues = build(nar.REELS, voice, 0.98 * a.speed, lead=0.1)
    p = os.path.join(od, "nar_reels.wav")
    write_wav(p, audio, sr)
    timings["reels"] = dict(wav=p, dur=round(len(audio) / sr, 3), cues=cues)
    print("reels", round(len(audio) / sr, 2), "s")
    json.dump(timings, open(os.path.join(od, "timings.json"), "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
