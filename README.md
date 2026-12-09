# Historical 3D Construction Animation (HCS)

Blender Python API ile tarihsel yapıların **adım adım inşasını** anlatan sinematik 3D belgesel
animasyonları üreten, tekrar kullanılabilir bir üretim sistemi. İlk proje: **Orta Çağ taş kalesinin
sıfırdan inşası** (`projects/medieval_castle`) — 16:9 uzun video + 9:16 Reels.

Her şey koddan üretilir: arazi, gökyüzü, malzemeler, kale, iskeleler, vinçler, işçiler, kamera
hareketleri, ışık, Türkçe anlatım, müzik/ortam sesi ve kurgu. Çıktı `.blend` dosyası tamamen
düzenlenebilir: her sahne kendi kameralarıyla, her yapı tek bir zaman eğrisiyle kontrol edilir.

## Hızlı başlangıç

```bash
# 0) Ortam (bir kez): Blender 5.x Python modülü + Türkçe TTS
python3 -m venv ~/bvenv && ~/bvenv/bin/pip install bpy numpy
python3 -m venv ~/ttsvenv && ~/ttsvenv/bin/pip install piper-tts numpy
#   Piper sesleri: HCS_VOICES klasörüne vits-piper-tr_TR-fahrettin-medium (CC0)

P=medieval_castle
~/ttsvenv/bin/python tools/tts.py --project $P          # 1) anlatım WAV + zamanlamalar (sahne süreleri buradan gelir)
~/bvenv/bin/python projects/$P/build.py                  # 2) sahneyi kur -> build/$P/castle.blend + edit.json
~/bvenv/bin/python tools/assemble.py plan                # 3) Reels kurgusu (hangi kareler gerekli)
~/bvenv/bin/python tools/render.py stills --fmt long --quality preview --at 0.15,0.85   # 4) kontrol kareleri
tools/render_all.sh $P 2 preview                         # 5) tüm kareler (Reels + uzun, devam ettirilebilir)
~/bvenv/bin/python tools/audio.py                        # 6) müzik + ortam + efekt + miks
~/bvenv/bin/python tools/assemble.py reels               # 7) build/$P/out/*_reels_9x16.mp4
~/bvenv/bin/python tools/assemble.py long                #    build/$P/out/*_long_16x9.mp4 (+ .srt)
python3 tools/cuesheet.py                                # 8) docs/$P/ senaryo, ses cue listesi, çekim listesi
```

**Hızlı teslim (aşamalı render):** CPU'da uzun video saatler sürer. Önce her 2. (veya 4.) kare
render edilip aradakiler hareket telafili ara kare kestirimiyle doldurulabilir, kalan kareler
sonra gerçek render ile tamamlanır (var olan kareler hiçbir zaman yeniden render edilmez):

```bash
HCS_RENDER_ARGS="--stride 2 --phase 0" tools/render_all.sh $P 2 preview long   # çift kareler
~/bvenv/bin/python tools/assemble.py long --fill        # -> *_long_16x9_interp.mp4 (eksikler doldurulur)
tools/render_all.sh $P 2 preview long                    # kalan tüm kareler -> assemble.py long
```

Not: 2 işlem önerilir. Ağır sahnelerde her Blender işlemi ~4,2 GB bellek kullanır; 3 işlem
bellek sınırını aşıp yeniden başlatılır ve hız kazandırmaz. `HCS_DEADLINE` (epoch saniye)
verilirse o saatten sonra yeni parça başlatılmaz.

`.blend` dosyasını Blender arayüzünde açıp doğrudan da render alabilirsiniz (zaman çizelgesindeki
`long:<çekim>` işaretçileri kameraları otomatik değiştirir).

## Mimari

```
hcs/                     yeniden kullanılabilir çekirdek (projeden bağımsız)
  render.py              çıktı formatları (long / reels / *_hd) ve kalite ön ayarları (draft/preview/final/gpu)
  world.py               fiziksel gökyüzü + bulutlar + güneş; Controller'dan sürülen saat/ışık
  materials.py           prosedürel PBR malzemeler (taş, moloz, kaya, toprak, ahşap, kumaş, saz, arduvaz…) + atmosfer sisi
  terrain.py vegetation.py   yükseklik fonksiyonundan arazi, maskeli doku, ağaç türleri ve dağıtım
  masonry.py             taş-taş yerleşim üreticileri: duvar (iki yüz + moloz dolgu, mazgal, açıklık), yuvarlak kule,
                         kemer taşları, putlog iskele, hendek, temel, çatı, merdiven
  build.py               Geometry Nodes inşa sistemi: her taş/kalas bir nokta; doğum/ölüm anı, düşme animasyonu,
                         Progress 0..1 -> yapı yükselir, Strike -> iskele sökülür
  timeline.py            HCS_Controller (T = inşaat ayı, ışık parametreleri), çekim kayıtları ve işaretçiler
  humans.py anim.py crowd.py   MakeHuman (CC0) tabanlı riglenmiş işçiler, 7 kıyafet varyantı, iş döngüleri
                         (kazma, kürek, çekiç, taşıma, itme, yürüme…), kalabalık ve alet bağlama
  props.py camera.py     tekerlekli vinç, el arabası, kızak, çadır, loca, kireç ocağı, portcullis, sancak…; sinema kamerası
projects/medieval_castle/
  castle.py              plan, ölçüler, inşaat takvimi (ay cinsinden), iskele sökümü
  env.py                 tepe, taş ocağı, yol, nehir, orman, işçi kampı
  scenes.py              7 sahne: çekimler (uzun + reels kameraları), T anahtarları, ışık, işçi aktiviteleri
  narration.py           Türkçe anlatım metni (uzun + Reels), başlıklar, Reels çekim eşlemesi
  build.py               hepsini birleştirip .blend kaydeder
tools/                   tts, render, audio, assemble, cuesheet, render_all.sh
docs/                    tarihsel notlar, lisanslar, senaryo/ses/çekim listeleri
```

### Zamanlama nasıl kontrol edilir
- **İnşaat zamanı:** `HCS_Controller["T"]` (ay). Her yapının `Progress` girdisi T'den sürücüyle hesaplanır
  (`castle.SCHEDULE`). Bir yapıyı daha erken/geç kurmak için takvimi, tüm filmi hızlandırmak için yalnızca
  T'nin F-curve'ünü (Graph Editor) düzenleyin.
- **Işık/saat:** Controller'daki `sun_el`, `sun_az`, `sun_pow`, `sky_pow`, `cloud` anahtarları; sis ve pozlama sahne bazında anahtarlıdır.
- **Sahne süresi:** anlatım uzunluğundan gelir (`scenes.scene_lengths`); metni değiştirip `tts.py` + `build.py` çalıştırmak yeterli.
- **Kurgu:** `edit.json` (çekim kare aralıkları, kameralar) ve `reels_edit.json` (Reels segmentleri).

### Kalite / donanım
- Bu üretim yalnız CPU (Mesa llvmpipe) üzerinde EEVEE ile yapıldı: 1280×720 / 720×1280, 4 örnek,
  ardından ffmpeg lanczos ile 1080p'ye büyütme. GPU'lu makinede `tools/render.py ... --fmt long_hd --quality gpu`
  (1920×1080, 64 örnek, ışın izleme) ile doğrudan 1080p ve daha yüksek kalite alınır; kod değişmez.

## Yeni proje (Roma şehri, antik tapınak, Osmanlı tersanesi…)
1. `projects/<yeni>/` klasörü açın; `castle.py` yerine yapı planınızı `hcs.masonry` üreticileriyle yazın
   (duvar, kule, kemer, çatı, iskele; yeni bir eleman tipi gerekiyorsa `masonry.INST` + `build.make_instance_parts`'a ekleyin).
2. `env.py`: arazi yükseklik fonksiyonu, maskeler (yol, kıyı, ocak), bitki örtüsü yoğunluğu.
3. `narration.py` + `scenes.py`: sahne metinleri, çekimler, T anahtarları, işçi aktiviteleri.
4. Kıyafetler `hcs/humans.VARIANTS` (renk/aksesuar), malzemeler `hcs/materials.library()` üzerinden çeşitlenir.
5. Aynı `tools/` zinciri (tts → build → render → audio → assemble) çalışır.

### Hazır model eklemek
Lisansı uygun bir `.glb/.fbx/.blend` modeli `bpy.ops.import_scene.gltf(...)` ile alıp `HCS_Inst`
koleksiyonuna bir eleman olarak (taş, kalas, kiremit) ya da sahneye prop olarak eklemek yeterlidir;
Geometry Nodes inşa sistemi örnek tipini `itype` ile seçer. Riglenmiş karakterler (ör. Mixamo/Meshy)
`crowd.Crowd` şablonlarının yerine konabilir; aksiyon kemik adları `anim.py`'deki `game_engine` iskeletiyle eşleşmelidir.

## Bilinen sınırlar (dürüst durum)
- İnsanlar orta/uzak mesafe için yeterli; yüz animasyonu ve parmak hareketi yok, yakın planlarda prosedürel görünür.
- Animasyonlar döngüsel ve procedural'dır (motion-capture değil); el–alet teması yaklaşık.
- Müzik ve sesler sentezlenmiştir; profesyonel bir kütüphane müziğiyle değiştirilmesi önerilir (`build/<proje>/audio/` stemleri ayrı).
- Anlatım çevrimdışı Piper TTS (CC0) ile; ElevenLabs/insan seslendirme ile kalite artar (`tools/tts.py` yalnız WAV üretir, değiştirilebilir).
- Ağ politikası nedeniyle Poly Haven/Sketchfab gibi model kütüphanelerine erişilemedi; tüm varlıklar prosedüreldir (bkz. `docs/LISANSLAR.md`).
