"""Write the editor's documents for a built project (Turkish):

    python tools/cuesheet.py [--project medieval_castle]

docs/<project>/SENARYO.md   narration script per scene with timecodes (long + reels)
docs/<project>/SES_CUES.md  music / ambience / SFX cue sheet
docs/<project>/CEKIMLER.md  shot list (frames, cameras, construction month T)
"""
import argparse, json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def tc(t):
    m, s = divmod(max(0.0, t), 60)
    return f"{int(m):02d}:{s:05.2f}"


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--project", default="medieval_castle"); a = ap.parse_args()
    B = os.path.join(ROOT, "build", a.project)
    D = os.path.join(ROOT, "docs", a.project); os.makedirs(D, exist_ok=True)
    edit = json.load(open(os.path.join(B, "edit.json")))
    tim = json.load(open(os.path.join(B, "audio", "timings.json")))
    cues = json.load(open(os.path.join(B, "audio", "audio_cues.json")))
    reels = json.load(open(os.path.join(B, "reels_edit.json")))
    fps = edit["fps"]

    L = ["# Senaryo ve Anlatım Metni", "",
         f"Uzun video (16:9) toplam {tc(edit['frame_end'] / fps)} · Reels (9:16) {tc(reels['duration'])} · {fps} fps",
         "", "Zaman kodları videodaki konumdur (dakika:saniye). Ses: Piper TTS, `" + tim.get("voice", "") + "` sesi.", ""]
    by_scene = {}
    for c in cues["narration"]:
        by_scene.setdefault(c["scene"], []).append(c)
    for i, sc in enumerate(tim["long"]):
        f0, n = edit["scenes"][sc["scene"]]
        L.append(f"## {i + 1}. {sc['title']}  ({tc((f0 - 1) / fps)} – {tc((f0 - 1 + n) / fps)})")
        L.append("")
        for c in by_scene.get(sc["scene"], []):
            L.append(f"- `{tc(c['start'])}` {c['text']}")
        L.append("")
    L += ["## Reels", ""]
    for c in reels["captions"]:
        L.append(f"- `{tc(c['start'])}` {c['text']}")
    open(os.path.join(D, "SENARYO.md"), "w").write("\n".join(L) + "\n")

    S = ["# Ses Cue Listesi (müzik · ortam · efekt)", "",
         "Tüm müzik ve sesler `tools/audio.py` ile sentezlenir (örnek/kayıt kullanılmaz, lisans gerektirmez).",
         "Anlatım sırasında müzik ~6 dB, ortam ~3.5 dB kısılır (ducking). Son kodlamada -14 LUFS'a normalize edilir.", "",
         "## Müzik (D Dorian, ortaçağ modal: drone, arp/lavta, viella, def)", "",
         "| Sahne | Başlangıç | Bitiş | Tempo | Yoğunluk | Akorlar |", "|---|---|---|---|---|---|"]
    for m in cues["music"]:
        S.append(f"| {m['scene']} | {tc(m['start'])} | {tc(m['end'])} | {m['bpm']} | {m['intensity']:.2f} | {' '.join(m['chords'])} |")
    S += ["", "## Ortam sesi katmanları (olay/saniye, kuş & gıcırtı: /dakika)", "",
          "| Sahne | Rüzgâr | Kuş | Nehir | Keski | Darbe | Kürek | Tahta | Vinç gıcırtısı |", "|---|---|---|---|---|---|---|---|---|"]
    for m in cues["ambience"]:
        S.append(f"| {m['scene']} | {m['wind']} | {m['birds']} | {m['river']} | {m['clink']} | {m['thud']} | {m['scrape']} | {m['knock']} | {m['creak']} |")
    S += ["", "## Efektler", ""] + [f"- `{tc(x['t'])}` {x['name']}" for x in cues["sfx"]]
    S += ["", "## Reels", "", f"- Süre {tc(reels['duration'])}, anlatım {reels['narration_start']} sn'de başlar",
          f"- Müzik: {cues['reels']['score']}; final çanları `{tc(cues['reels']['finale_bells'])}`"]
    open(os.path.join(D, "SES_CUES.md"), "w").write("\n".join(S) + "\n")

    C = ["# Çekim Listesi", "", "| Çekim | Sahne | Kareler (uzun) | Süre | Kamera (uzun) | Kamera (reels) | Reels kareleri |",
         "|---|---|---|---|---|---|---|"]
    rseg = {s["sid"]: s for s in reels["segments"]}
    for s in edit["shots"]:
        r = rseg.get(s["sid"])
        rr = f"{r['frames'][0]}–{r['frames'][-1]} (adım {r['step']})" if r else "—"
        C.append(f"| {s['sid']} | {s['scene']} | {s['f0']}–{s['f1']} | {(s['f1'] - s['f0'] + 1) / fps:.1f} sn | "
                 f"{s['cams']['long']} | {s['cams'].get('reels') or '—'} | {rr} |")
    open(os.path.join(D, "CEKIMLER.md"), "w").write("\n".join(C) + "\n")
    print("wrote", D)


if __name__ == "__main__":
    main()
