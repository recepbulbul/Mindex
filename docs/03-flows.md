# 3. Akış Diyagramları (hata dallarıyla)

> **Bu belge ne anlatır?** Sistemin en kritik üç işleminin adım adım nasıl yürüdüğünü ve her adımda bir şey ters giderse sistemin ne yaptığını gösterir.
>
> **Neden önemli?** Mindex uzun süren deneyler yürütür ve dış hizmetlere (Binance, yerel LLM) bağımlıdır; bu hizmetler kesilebilir, LLM bozuk yanıt verebilir. Bu belge, böyle durumlarda deneyin ya güvenli varsayılanla devam ettiğini ya da veri kaybetmeden durup kaldığı günden sürdürüldüğünü gösterir (güvenilirlik isteri NF2).
>
> **İlgili isterler:** [F2 #8](https://github.com/recepbulbul/Mindex/issues/8) · [F3 #9](https://github.com/recepbulbul/Mindex/issues/9) · [F4 #10](https://github.com/recepbulbul/Mindex/issues/10) · [F5 #11](https://github.com/recepbulbul/Mindex/issues/11) · [NF1 #16](https://github.com/recepbulbul/Mindex/issues/16) · [NF2 #17](https://github.com/recepbulbul/Mindex/issues/17) · [NF3 #18](https://github.com/recepbulbul/Mindex/issues/18) · [NF4 #19](https://github.com/recepbulbul/Mindex/issues/19)
>
> **İş paketi:** İP1 · **Önceki belge:** [Sistem mimarisi](02-architecture.md) · **Sonraki belge:** [AI pipeline](04-ai-pipeline.md) · Terimler için: [belge dizini ve sözlük](README.md#terimler-sözlüğü)

Üç kritik akış: (1) deney oluşturma ve yürütme, (2) LLM ajan karar döngüsü, (3) canlı paper-trading (sanal parayla, gerçek fiyatlarla işlem) veri akışı. Kırmızı düğümler hata dallarıdır. Başlıklardaki F/NF kodları akışın hangi isterleri karşıladığını gösterir.

## Akış 1 — Deney oluşturma ve yürütme (F2, F3, NF2)

```mermaid
flowchart TD
    A([Araştırmacı deney formunu doldurur]) --> B{JWT geçerli ve<br/>rol = researcher?}
    B -- Hayır --> E1[401 / 403<br/>giriş sayfasına yönlendir]:::err
    B -- Evet --> C{Pydantic şema<br/>doğrulaması}
    C -- Geçersiz --> E2[422 alan hataları<br/>formda gösterilir]:::err
    C -- Geçerli --> D{Dönem test penceresiyle<br/>çakışıyor mu?}
    D -- Evet, bayrak yok --> E3[Uyarı: test seti yalnızca<br/>nihai değerlendirmede açılır]:::err
    D -- Hayır --> F[(experiments: status=draft)]
    F --> G[Başlat → Redis XADD]
    G --> H[İşçi XREADGROUP ile alır]
    H --> I[Gün t: gözlem → ajan kararları → t+1 yürütme]
    I --> J{İşçi çöktü mü?}
    J -- Evet --> K[XPENDING ile iş yeniden alınır<br/>son checkpoint'ten devam]:::err
    K --> I
    J -- Hayır --> L{Son gün mü?}
    L -- Hayır --> M[Checkpoint yaz, tick yayınla] --> I
    L -- Evet --> N[Metrikleri hesapla<br/>status=completed] --> O([Rapor hazır])

    classDef err fill:#fde2e2,stroke:#c0392b,color:#7b241c
```

**Nasıl okunur:** Yukarıdan aşağı okunur. Yuvarlak kenarlı kutular başlangıç ve bitiştir, dikdörtgenler adımlardır, eşkenar dörtgenler evet/hayır sorularıdır ve oklardaki yazı hangi cevapta hangi yola gidildiğini söyler. Silindir (`experiments: status=draft`) veritabanına kayıt anıdır. **Kırmızı kutular hata dallarıdır:**

- *401 / 403:* kullanıcı giriş yapmamış (401) ya da deney kurma yetkisi yok (403); giriş sayfasına yönlendirilir.
- *422:* formdaki bir alan geçersiz (Pydantic şema doğrulaması); hata ilgili alanın yanında gösterilir.
- *Test penceresi uyarısı:* seçilen dönem, yalnızca en sonda açılacak test dönemiyle çakışıyor; deney kaydedilmez (ayrıntı: [look-ahead protokolü](04-ai-pipeline.md#look-ahead-bias-protokolü)).
- *İşçi çöktü:* iş kaybolmaz; Redis'teki tamamlanmamış işler listesinden (`XPENDING`) yeniden alınır ve son kaydedilen günden (checkpoint) devam edilir. Ok tekrar "Gün t" adımına döner.

Sağdaki "Hayır" döngüsü (checkpoint yaz → sonraki gün) simülasyonun gün gün ilerlemesidir. `XADD` / `XREADGROUP` Redis kuyruğuna iş yazma ve kuyruktan iş alma komutlarıdır; JWT, girişte verilen kimlik anahtarıdır.

**Uygulama durumu:** Diyagramdaki Redis kuyruğu ve ayrı işçi süreci hedef tasarımdır; kodda henüz yoktur. Koşucu [`services/runner.py`](../backend/src/mindex/services/runner.py) içindedir ve kuyruk süreç içidir (`InProcessQueue`): `mindex serve` içindeki tek iş parçacığı ya da `mindex study start` komutunun kendisi deneyi gün gün koşar. Dallar şöyle uygulanır:

- *Süreç kapandı ya da çöktü:* deney `queued` / `running` durumunda kalır. `mindex serve` açılışta bu deneyleri yeniden kuyruğa alır (`resume_interrupted`), koşu son checkpoint'ten sürer.
- *Koşu sırasında hata* (LLM ya da embedding sunucusuna ulaşılamaması, zaman aşımı, veritabanı hatası, anlık görüntünün dönemi kapsamaması…): yarım kalan gün geri alınır, deney `failed` olur ve neden `config.error` alanına yazılır. Deney kendiliğinden yeniden denenmez; araştırmacı yeniden başlatınca (`POST /api/experiments/{id}/start` ya da `mindex study start`) checkpoint'ten sürer ve sonuç kesintisiz koşuyla aynıdır.
- *Duraklatma yok:* `paused` durumu şemada vardır ama hiçbir uç deneyi bu duruma geçirmez; yalnızca `draft` ve `failed` deneyler başlatılabilir.

## Akış 2 — LLM ajan karar döngüsü (NF2, NF3)

```mermaid
flowchart TD
    A([Gün t kapanışı]) --> B[Gözlem: 30 günlük normalize getiriler,<br/>göstergeler, duyarlılık, portföy]
    B --> C[HMM ile güncel rejimi bul]
    C --> D[Hafıza: hibrit arama<br/>benzerlik + güncellik + önem + rejim bonusu]
    D --> DE{Embedding sunucusu ve<br/>pgvector erişilebilir?}
    DE -- Hayır --> X
    DE -- Evet --> F[Forum mesajları<br/>güven w = a+1 / a+b+2 ile ağırlıklı]
    F --> G[Güvenilmeyen içerik filtresi<br/>talimat kalıpları ayıklanır]
    G --> H[Prompt oluştur, sürümü sabit]
    H --> I{Önbellekte var mı?}
    I -- Evet --> K
    I -- Hayır --> J[llama.cpp: düşünme kapalı,<br/>JSON şeması kısıtlı]
    J --> JT{Sunucuya ulaşılamadı ya da<br/>zaman aşımı > 30 sn?}
    JT -- Evet --> X[Koşu durur: gün geri alınır,<br/>deney failed olur;<br/>yeniden başlatınca<br/>checkpoint'ten sürer]:::err
    JT -- Hayır --> K{Pydantic doğrulama<br/>ağırlık ≤ 1, long-only}
    K -- Geçerli --> L[Karar kaydedilir,<br/>Langfuse izine yazılır]
    K -- Geçersiz --> R{Deneme < 3?}
    R -- Evet --> J
    R -- Hayır --> S[Güvenli varsayılan:<br/>mevcut pozisyonu koru]:::err --> L
    L --> T([t+1 açılışında yürüt])

    classDef err fill:#fde2e2,stroke:#c0392b,color:#7b241c
```

**Nasıl okunur:** Bir LLM ajanının tek bir günlük kararı yukarıdan aşağı izlenir. Ajan önce piyasayı gözlemler, piyasanın rejimini (yükseliş/düşüş/yatay) HMM (gizli Markov modeli) ile belirler, hafızasından benzer geçmiş dersleri çağırır ve forumdaki mesajları, gönderenlere duyduğu güvene göre ağırlıklandırarak okur. Güven formülü `w = (a+1)/(a+b+2)`'dir; `a` gönderenin doğrulanan, `b` çürüyen tavsiye sayısıdır. Forum mesajları modele verilmeden önce talimat kalıplarından temizlenir (prompt injection'a karşı, NF3). Ardından LLM'den JSON biçiminde karar istenir ve karar Pydantic ile denetlenir (ağırlıklar toplamı ≤ 1, açığa satış yok). **Kırmızı kutular hata dallarıdır:**

- *Güvenli varsayılan (geçersiz yanıt):* LLM cevap verir ama yanıt geçersizse (JSON değil, şemaya uymuyor ya da ağırlık toplamı 1'i aşıyor) yeniden denenir; toplam 3 denemede (`MINDEX_LLM_MAX_RETRIES` = 2) geçerli karar çıkmazsa ajan hiçbir işlem yapmaz, mevcut pozisyonunu korur. Karar satırı `held_position = true` ile ve her denemenin başarısızlık nedeniyle (`failures`) kaydedilir.
- *Koşu durur (sunucuya ulaşılamadı):* LLM sunucusuna bağlanılamazsa ya da cevap `MINDEX_LLM_TIMEOUT_SECONDS` (varsayılan 30 sn) içinde gelmezse bu bir model yanıtı değildir: deneme sayılmaz, yeniden denenmez ve pozisyon "korundu" diye kaydedilmez. `LlamaCppClient` `LLMUnavailableError` fırlatır, koşucu o günü bütün ajanlarıyla geri alır ve deneyi `failed` yapar (neden `config.error` alanında). Sunucu geri gelince deney yeniden başlatılır ve son checkpoint'ten sürer. Böylece kesinti günleri sahte "pozisyon korundu" günleri olarak sonuca karışmaz ve sürdürülen koşu kesintisiz koşuyla aynı kalır.
- *Hafızaya ulaşılamıyor:* embedding sunucusu (`EmbeddingUnavailableError`) ya da veritabanı hatası da aynı yoldan gider: ajan hafızasız devam etmez, koşu `failed` olur ve yeniden başlatılınca sürer.

Canlı modda LLM kesintisi deneyi durdurmaz, gün dakikada bir yeniden denenir ([Akış 3, uygulama durumu](#uygulama-durumu-ip7)).

Koşu durmadıkça karar kaydedilir ve ertesi günün (`t+1`) açılış fiyatıyla yürütülür; bu, ajanın kararını verdiği günün kapanışından sonraki fiyatları görmemesini sağlar.

Bu akışın doğrulama/yeniden deneme kısmı [`backend/src/mindex/domain/decision.py`](../backend/src/mindex/domain/decision.py) içinde uygulanmış ve test edilmiştir. P3'te gözlem, llama.cpp çağrısı (düşünme kapalı, JSON şeması), zaman aşımı (`LLMUnavailableError`) ve pozisyonu koruma dalları [`backend/src/mindex/agents/llm.py`](../backend/src/mindex/agents/llm.py) içinde eklendi; koşunun durup `failed` olması [`services/runner.py`](../backend/src/mindex/services/runner.py) içindedir; rejim ve hafıza P4–P5'te, forum P6'da geldi (`decision-v4`). Uygulamada içerik filtresi mesaj yazılırken çalışır ve işaretli mesajı okumadan tümüyle çıkarır; ayrıntı ve gerekçe: [Güven ağırlıklı forum](04-ai-pipeline.md#güven-ağırlıklı-forum-c2c3). Önbellek adımı [`services/llm_cache.py`](../backend/src/mindex/services/llm_cache.py) içindedir: aynı istek daha önce yanıtlandıysa yanıt `llm_responses` tablosundan okunur ve sunucuya gidilmez; önbellekten gelen yanıt da aynı Pydantic doğrulamasından geçer ([LLM yanıt önbelleği](04-ai-pipeline.md#llm-yanıt-önbelleği-f3-nf5)).

## Akış 3 — Canlı paper-trading veri akışı (F4, F5, NF1)

```mermaid
sequenceDiagram
    autonumber
    participant BN as Binance WS
    participant W as İşçi
    participant R as Redis
    participant API as FastAPI WS
    participant UI as Tarayıcı

    UI->>API: WSS /ws/experiments/{id} (JWT)
    API-->>UI: anlık durum (snapshot)
    BN->>W: kline / trade olayı
    W->>W: sanal portföyü değerle
    W->>R: XADD ticks (throttle 4/sn)
    R-->>API: yeni tick
    API-->>UI: tick + lider tablosu

    alt Binance bağlantısı koptu
        BN--xW: bağlantı kapandı
        loop Üstel geri çekilme 1, 2, 4 … 60 sn
            W->>BN: yeniden bağlan
        end
        W->>BN: REST ile boşluğu doldur (eksik mumlar)
        W->>R: status=reconnected
    else 5 dk boyunca bağlanamadı
        W->>R: status=degraded
        API-->>UI: "Canlı veri yok - replay moduna geçildi" uyarısı
    end

    alt Tarayıcı bağlantısı koptu
        UI--xAPI: kapandı
        UI->>API: yeniden bağlan (son seq ile)
        API-->>UI: kaçırılan tick'ler (XRANGE)
    end
```

**Nasıl okunur:** Bu bir sıralama (*sequence*) diyagramıdır. Her sütun bir katılımcıdır (Binance canlı akışı, işçi, Redis, API, tarayıcı); zaman yukarıdan aşağı akar ve numaralı oklar mesajların sırasını gösterir. Düz ok istek ya da olay, kesikli ok cevaptır; ucunda `x` olan ok bağlantının koptuğunu gösterir. Ana akış: tarayıcı canlı bağlantıyı açar, Binance'ten gelen her fiyat olayı (*tick*) ile işçi sanal portföyleri yeniden değerler ve sonucu saniyede en fazla 4 kez Redis'e yazar; API bunu tarayıcıya iletir. Gri `alt` kutuları hata senaryolarıdır (bu diyagram türünde renkli kutu yoktur):

- *Binance bağlantısı koptu:* işçi 1, 2, 4 … 60 saniye artan aralıklarla yeniden bağlanmayı dener (üstel geri çekilme), arada kaçan mumları REST API'den tamamlar.
- *5 dakika boyunca bağlanamadı:* deney "bozulmuş" (`degraded`) durumuna geçer, kullanıcıya canlı veri olmadığı ve replay (geçmiş verinin yeniden oynatılması) moduna geçildiği bildirilir.
- *Tarayıcı bağlantısı koptu:* tarayıcı son aldığı sıra numarasıyla yeniden bağlanır, kaçırdığı tick'ler Redis'ten (`XRANGE`) geri gönderilir.

### Uygulama durumu (İP7)

Bu akış [`backend/src/mindex/data/stream.py`](../backend/src/mindex/data/stream.py) (Binance akışı), [`services/live.py`](../backend/src/mindex/services/live.py) (canlı koşucu ve yayın) ve [`api/routers/live.py`](../backend/src/mindex/api/routers/live.py) (tarayıcıya WebSocket) içinde uygulanmış ve Binance'e bağlanmadan test edilmiştir (`tests/test_stream.py`, `tests/test_live.py`). Diyagramdan bilinçli farklar ve diyagramın açık bıraktığı kararlar:

- **Gerçek emir yok.** Yalnızca Binance'in herkese açık piyasa verisi okunur (`wss://stream.binance.com:9443`, API anahtarı yok). İşlemler replay ile aynı simülatörde, aynı komisyon ve kayma modeliyle sanal portföyde gerçekleşir.
- **Mum aralığı günlüktür** (`<sembol>@kline_1d`). Arena günde bir karar verir ([mimari](02-architecture.md#mcp-sunucusu-f9-nf3): "canlı modda günde bir adım"), göstergeler 30 günlük geçmiş ister ve veritabanı kararları güne göre anahtarlar; aralık bu yüzden ayarlanabilir değildir.
- **Look-ahead:** ajan `t` gününün kararını `t` kapandıktan sonra, yalnızca kapanmış mumlarla verir; emir `t+1` açılışında dolar. Karar, dolum ve portföy değeri `t+1` mumu kapanınca **tek işlemde** yazılır (replay'deki `Simulator.step` aynen kullanılır). Yani ekranda bir günün kararı bir mum gecikmeyle görünür; sonuçlar gecikmesiz yazılsaydı çıkacak olanla aynıdır. Açık mumun fiyatı yalnızca ekrandaki anlık değerleme içindir, hiçbir ajana gösterilmez (testli: açık muma uç fiyat verilen koşu, verilmeyenle bit bit aynıdır).
- **Mühürlü test seti:** canlı mod hiçbir Parquet anlık görüntüsünü okumaz. Kapanan mumlar `prices` tablosuna yazılır ve bu tablo anlık görüntülerin kapsadığı günleri (30 Eylül 2026 ve öncesi, yani test penceresi dahil) reddeder; ısınma geçmişi en erken 1 Ekim 2026'dan başlar. Canlı deneyin başlangıcı test penceresine düşerse API 422 verir.
- **Yeniden bağlanma:** 1, 2, 4 … 60 sn üstel geri çekilme, her beklemeye %50–100 rastgele pay (jitter). Abonelik URL'de olduğu için her yeni bağlantı kendiliğinden yeniden abone olur. 30 sn hiç veri gelmezse bağlantı bayat sayılır, kapatılıp yeniden kurulur. Geri çekilme, ilk veri geldiğinde sıfırlanır.
- **Boşluk politikası:** kopukluk (ya da sunucunun kapalı kaldığı süre) içinde kapanan mumlar atlanmaz ve tahmin edilmez; REST'ten (ccxt) alınıp sırayla işlenir. REST başarısızsa ya da boşluk kapanmıyorsa daha yeni hiçbir mum işlenmez, bağlantı yeniden denenir. Zaten kapanmış bir muma ait geç gelen güncelleme yok sayılır.
- **5 dakika bağlanamama:** deneyin durumu `running` kalır; `live.stream` alanı `degraded` olur ve canlı ekranda "Canlı veri yok" uyarısı çıkar. Diyagramdaki "replay moduna geçildi" **uygulanmadı**: canlı deney kendiliğinden replay'e dönmez, bağlantıyı denemeye devam eder ve geri gelince boşluğu doldurur.
- **LLM erişilemiyor:** o gün bütün ajanlarıyla geri alınır (yarım gün yazılmaz), deney `running` kalır, `live.llmDown` işaretlenir ve gün dakikada bir yeniden denenir. Geç verilen karar aynı kapanmış mumları gördüğü için sonuç kesintisiz koşuyla aynıdır. Geçersiz LLM yanıtı [Akış 2](#akış-2--llm-ajan-karar-döngüsü-nf2-nf3)'deki gibi 3 denemeden sonra pozisyonu korur. Başka her hata deneyi `failed` yapar; yeniden başlatılınca checkpoint'ten sürer.
- **Checkpoint:** replay ile aynı: her günün satırları ve `experiments.checkpoint` tek işlemde yazılır. Süreç yeniden başlayınca canlı deney devralınır, kapalıyken kapanan günler REST'ten alınıp sırayla kararlaştırılır.
- **Redis yok (henüz).** İşçi hâlâ API sürecindedir (replay tek iş parçacıklı kuyrukta, her canlı deney kendi iş parçacığında). Yayın süreç içi `LiveHub` ile yapılır: mesajlar deney başına sıra numarası alır, son 1000'i tutulur; `XADD` / `XRANGE` yerine bunlar kullanılır. Sunucu yeniden başlayınca numaralar sıfırlanır; tarayıcı bu durumda güncel durumu baştan alır.
- **Tarayıcı kanalı:** `WSS /api/ws/experiments/{id}`. JWT URL'de değil, tarayıcının gönderdiği ilk mesajdadır (`{"token", "after"}`); geçersiz oturumda 4401, bilinmeyen deneyde 4404 ile kapanır. Mesajlar: `status` (akış durumu), `tick` (açık mumlar ve anlık portföy değerleri, saniyede en çok 4) ve `day` (bir gün yazıldı; ekran zaman çizelgesini yeniden ister). Kanal koparsa ekran 2 saniyelik yoklamayla (polling) çalışmaya devam eder ve kanalı 1, 2, 4, 8, 15 sn aralıklarla yeniden açar.
- **Durdurma:** `POST /api/experiments/{id}/stop` canlı deneyi `completed` yapar (kesindir, yeniden başlatılamaz); koşucu bunu en geç bir saniyede görür ve akışı kapatır.
- **Akışta olmayan veriler:** Fear & Greed ve funding oranı canlı akışta yoktur; canlı modda ajan gözleminde boş (`null`) gelir.
- **Yalnızca yerelde ölçüldü:** NF1'in "tick → ekran p95 < 500 ms, 50 izleyici" hedefi için yük testi [`loadtest/`](../loadtest/README.md) altındadır. Aynı makinede (localhost, ağ gecikmesi yok) 50 izleyiciyle p95 4,2 ms çıktı ([sonuç ve çekinceler](../loadtest/SONUC.md)); k6 senaryosu yazıldı ama henüz çalıştırılmadı, dağıtım ortamında ölçüm yapılmadı.

---

[← Belge dizini](README.md) · [← Önceki: Sistem mimarisi](02-architecture.md) · [Sonraki: AI pipeline →](04-ai-pipeline.md)
