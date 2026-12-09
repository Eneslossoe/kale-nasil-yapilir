# Ses Cue Listesi (müzik · ortam · efekt)

Tüm müzik ve sesler `tools/audio.py` ile sentezlenir (örnek/kayıt kullanılmaz, lisans gerektirmez).
Anlatım sırasında müzik ~6 dB, ortam ~3.5 dB kısılır (ducking). Son kodlamada -14 LUFS'a normalize edilir.

## Müzik (D Dorian, Orta Çağ modal: drone, arp/lavta, viella, def)

| Sahne | Başlangıç | Bitiş | Tempo | Yoğunluk | Akorlar |
|---|---|---|---|---|---|
| s1 | 00:00.00 | 00:22.08 | 72 | 0.25 | D D C D F C D D |
| s2 | 00:22.08 | 00:42.12 | 84 | 0.45 | D C D A D C G D |
| s3 | 00:42.12 | 01:01.67 | 88 | 0.50 | A G A D A G F A |
| s4 | 01:01.67 | 01:29.29 | 92 | 0.65 | D F C D D F G A |
| s5 | 01:29.29 | 01:53.33 | 92 | 0.75 | G D F C G D A D |
| s6 | 01:53.33 | 02:18.71 | 80 | 0.45 | F C D A F C G D |
| s7 | 02:18.71 | 02:41.29 | 76 | 0.95 | D F C G D F A D |

## Ortam sesi katmanları (olay/saniye, kuş & gıcırtı: /dakika)

| Sahne | Rüzgâr | Kuş | Nehir | Keski | Darbe | Kürek | Tahta | Vinç gıcırtısı |
|---|---|---|---|---|---|---|---|---|
| s1 | 0.9 | 10 | 0.0 | 0.0 | 0.0 | 0.0 | 0.15 | 0 |
| s2 | 0.6 | 4 | 0.0 | 0.3 | 1.2 | 1.3 | 0.3 | 0 |
| s3 | 0.5 | 4 | 0.5 | 3.0 | 0.8 | 0.2 | 0.2 | 1 |
| s4 | 0.6 | 2 | 0.0 | 2.2 | 0.9 | 0.4 | 0.8 | 6 |
| s5 | 0.7 | 2 | 0.0 | 1.8 | 0.7 | 0.2 | 1.2 | 5 |
| s6 | 0.5 | 6 | 0.0 | 0.8 | 0.4 | 0.2 | 1.6 | 2 |
| s7 | 1.0 | 8 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0 |

## Efektler

- `00:00.30` title_boom
- `02:18.76` finale_boom

## Reels

- Süre 00:33.17, anlatım 0.3 sn'de başlar
- Müzik: s4 drive + s7 bells; final çanları `00:27.63`
