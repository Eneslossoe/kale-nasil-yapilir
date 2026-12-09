# Varlıklar ve Lisanslar

Videoda kullanılan her şey ya bu projede prosedürel olarak üretildi ya da ticari kullanıma açık
lisanslı kaynaklardan alındı. Atıf zorunluluğu olan bir varlık yoktur (OFL fontlar dosya içinde lisansıyla dağıtılır).

| Varlık | Kaynak | Lisans | Nerede |
|---|---|---|---|
| İnsan taban modeli, iskelet, ağırlıklar, kas hedefi | MakeHuman / MPFB2 (github.com/makehumancommunity/mpfb2, `src/mpfb/data`) | CC0 | `assets/makehuman/` → `hcs/humans.py` |
| Türkçe anlatım sesi `fahrettin` (Piper VITS, medium) | sherpa-onnx tts-models sürümü; veri seti NabuCasa voice-datasets | CC0 (model kartı) | `tools/tts.py` |
| Yedek ses `fettah` | aynı | CC0 | — |
| Cinzel (başlıklar) | Google Fonts | SIL OFL 1.1 | `assets/fonts/` |
| Montserrat (Reels altyazı) | Google Fonts | SIL OFL 1.1 | `assets/fonts/` |
| Kale, arazi, ağaçlar, vinçler, iskeleler, aletler, el arabaları, kıyafetler, malzemeler | Bu proje (Blender Python, prosedürel) | Proje ile aynı | `hcs/`, `projects/` |
| Müzik, ortam sesleri, efektler | Bu proje (`tools/audio.py`, numpy sentezi) | Proje ile aynı | `build/<proje>/audio/` |

## Kullanılmayanlar ve nedeni
- `dfki` Türkçe Piper sesi: veri seti **CC BY-NC-SA** (ticari olmayan) → YouTube geliri olan kanal için uygun değil, kullanılmadı.
- Poly Haven / Sketchfab / Quixel vb. hazır model ve dokular: bu çalışma ortamının ağ politikası bu sitelere erişimi engelledi.
  Sistem dış model kullanımına hazırdır (bkz. README "Hazır model eklemek").
- Meshy (AI 3D model) ve ElevenLabs (AI ses) hesapları bağlıydı ancak kredileri yetersizdi (Meshy 1 kredi, ElevenLabs ~10 karakter);
  bu yüzden kullanılmadı. Kredi yüklendiğinde anlatım ElevenLabs ile, kahraman karakterler Meshy ile yeniden üretilebilir.
