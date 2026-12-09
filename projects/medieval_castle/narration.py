"""Turkish documentary narration, per scene.

Each scene has a list of lines; every line becomes one TTS clip and one
subtitle cue. `pause` = silence after the line (seconds).

Historical sources behind the claims (summarised in docs/TARIHSEL_NOTLAR.md):
* Edwardian castles of North Wales (Harlech 1283-89, Conwy 1283-87,
  Beaumaris from 1295) — Master James of St George; thousands of workers.
* Curtain walls: ashlar faces + rubble/lime-mortar core, 2.5-4 m thick.
* Putlog scaffolding, treadwheel cranes (attested in 13th-c. building
  accounts and manuscript illustrations).
* Winter: unfinished wall heads covered with straw/dung against frost.
* Round towers & battered plinths resist undermining and missiles.
"""

LONG = [
    dict(scene="s1", title="İnşaat Alanı", lines=[
        ("On üçüncü yüzyılın sonları. Rüzgârlı bir tepenin üzerinde henüz tek bir taş bile yok.", 0.5),
        ("Ama birkaç yıl içinde burada, dev bir taş kale yükselecek.", 0.6),
        ("Usta mimar yeri dikkatle seçti: yüksek ve sağlam bir zemin, yakında bir taş ocağı, kereste için orman ve su.", 0.8),
    ]),
    dict(scene="s2", title="Arazi Hazırlığı ve Temel", lines=[
        ("İşe zemini temizleyerek başlanır. Usta duvarcı, kazıklar ve iplerle surların planını toprağa çizer.", 0.5),
        ("Ardından yüzlerce işçi, kazma ve kürekle temel hendeklerini kazar; sağlam zemine ulaşana kadar.", 0.5),
        ("Hendekler iri taşlar ve kireç harcıyla doldurulur. Bu temel, duvarların bütün yükünü taşıyacak.", 0.8),
    ]),
    dict(scene="s3", title="Taş Ocağı ve Taşıma", lines=[
        ("Taş, birkaç yüz metre ötedeki ocaktan gelir. Taşçılar kayaya demir kamalar çakarak büyük blokları ayırır.", 0.5),
        ("Kabaca biçimlendirilen taşlar, el arabaları ve kızaklarla şantiyeye taşınır.", 0.5),
        ("Şantiyede yontucular her bloğu ölçüsüne göre düzeltir. Tek bir kale için on binlerce taş gerekir.", 0.8),
    ]),
    dict(scene="s4", title="Surların İnşası", lines=[
        ("Surlar iki yüzlü örülür: dışta ve içte kesme taşlar, ortada moloz taş ve kireç harcından bir dolgu.", 0.5),
        ("Böylece duvarlar iki buçuk metreyi aşan bir kalınlığa ulaşır.", 0.4),
        ("Duvar yükseldikçe iskele de yükselir; iskele kirişleri duvardaki deliklere oturtulur.", 0.4),
        ("Ağır taşları, içinde bir işçinin yürüdüğü dev tekerlekli vinçler kaldırır.", 0.4),
        ("İnşaat ilkbahar ve yazın sürer; kışın, harç donmasın diye duvarların üstü samanla örtülür.", 0.8),
    ]),
    dict(scene="s5", title="Kuleler ve Ana Kapı", lines=[
        ("Köşelerde yuvarlak kuleler yükselir. Yuvarlak kuleler, köşeli olanlara göre kuşatmaya karşı daha dayanıklıdır.", 0.4),
        ("Kulelerin dibindeki eğimli kaide, duvarın altını oymaya çalışan düşmanı zorlar.", 0.4),
        ("Kalenin en güçlü noktası ise ana kapıdır: iki kule arasında, ahşap bir kalıp üzerinde örülen kemerli bir geçit.", 0.4),
        ("En üstte, okçuları koruyan mazgallı siperler tamamlanır.", 0.8),
    ]),
    dict(scene="s6", title="İç Avlu ve Yaşam Alanları", lines=[
        ("Surlar tamamlanınca iç avluda hayat başlar.", 0.3),
        ("Kuzey duvarına yaslanan büyük salon, lordun ve misafirlerinin toplandığı yerdir. Hemen yanında, büyük ocağı ve bacasıyla mutfak bulunur.", 0.4),
        ("Batı duvarı boyunca ahşap direkli, saman çatılı ahırlar uzanır. Doğu kanadında ise muhafızlar ve görevliler için yaşam alanları yer alır.", 0.4),
        ("Avlunun ortasındaki kuyu, kuşatma altında kalenin can damarıdır.", 0.8),
    ]),
    dict(scene="s7", title="Kale Tamamlandı", lines=[
        ("Yaklaşık beş yıl, binlerce işçi ve on binlerce taş.", 0.5),
        ("İskeleler sökülür, sancaklar burçlara çekilir.", 0.4),
        ("Bir zamanlar boş olan tepede artık yüzyıllarca ayakta kalacak bir kale yükseliyor.", 0.6),
        ("Peki sen olsaydın, bu inşaatta hangi işi yapardın? Yorumlarda bize yaz.", 1.2),
    ]),
]

REELS = [
    ("Orta Çağ'da bir kale sıfırdan nasıl yapılırdı?", 0.3),
    ("Önce usta mimar, kazık ve iplerle planı toprağa çizer.", 0.2),
    ("İşçiler temel hendeklerini kazar, iri taşlar ve kireç harcıyla doldurur.", 0.2),
    ("Taşlar ocaktan kesilip şantiyeye taşınır.", 0.2),
    ("Surlar iki yüzlü örülür: dışta kesme taş, içte moloz dolgu.", 0.2),
    ("Ağır blokları, içinde insan yürüyen dev tekerlekli vinçler kaldırır.", 0.2),
    ("Köşelerde yuvarlak kuleler, önde iki kuleli ana kapı yükselir.", 0.2),
    ("Son olarak avluya salon, mutfak ve ahırlar kurulur.", 0.3),
    ("Beş yıl, binlerce işçi... Sen olsan hangi işi yapardın?", 1.0),
]

# Reels edit: which shots illustrate each REELS line (one or two shots per line)
REELS_SHOTS = [("s1a",), ("s2a",), ("s2b",), ("s3a", "s3b"), ("s4a",), ("s4b",), ("s5a", "s5b"),
               ("s6a", "s6b"), ("s7b",)]
REELS_HOOK = "ORTA ÇAĞ'DA BİR KALE\nNASIL YAPILIRDI?"
REELS_END = "Sen olsan hangi işi yapardın?\nYorumlara yaz!"
TITLE = ("BİR ORTA ÇAĞ KALESİ", "Sıfırdan Nasıl İnşa Edildi?")
END_CARD = "Sen olsaydın hangi işi yapardın?"
