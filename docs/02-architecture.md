# 2. Sistem Mimarisi

> **Bu belge ne anlatır?** Mindex'in hangi parçalardan oluştuğunu, bu parçaların nerede çalıştığını (sunucu, dizüstü, tarayıcı) ve birbirleriyle nasıl haberleştiğini gösterir. Sonda, önemli tasarım kararları gerekçe ve alternatifleriyle özetlenir.
>
> **Neden önemli?** Kodun hangi klasörde ne iş yaptığını ve bir hatanın hangi bileşenden kaynaklanabileceğini anlamak için bu harita gerekir. Tasarım kararları tablosu, "neden böyle yaptınız?" sorusunun kısa cevabıdır.
>
> **İlgili isterler:** [F1 #7](https://github.com/recepbulbul/Mindex/issues/7) · [F3 #9](https://github.com/recepbulbul/Mindex/issues/9) · [F4 #10](https://github.com/recepbulbul/Mindex/issues/10) · [F5 #11](https://github.com/recepbulbul/Mindex/issues/11) · [F9 #15](https://github.com/recepbulbul/Mindex/issues/15) · [NF1 #16](https://github.com/recepbulbul/Mindex/issues/16) · [NF2 #17](https://github.com/recepbulbul/Mindex/issues/17) · [NF3 #18](https://github.com/recepbulbul/Mindex/issues/18) · [NF4 #19](https://github.com/recepbulbul/Mindex/issues/19) · [NF5 #20](https://github.com/recepbulbul/Mindex/issues/20)
>
> **İş paketi:** İP1 · **Önceki belge:** [Use case modeli](01-use-cases.md) · **Sonraki belge:** [Akış diyagramları](03-flows.md) · Terimler için: [belge dizini ve sözlük](README.md#terimler-sözlüğü)

Mindex dört katmandan oluşur: **Veri**, **Simülatör**, **Ajanlar**, **Sunum/Protokol**. Uzun süren deneyler web API'sinin (FastAPI) sürecinden ayrı bir arka plan sürecinde, yani bir işçide (*worker*) koşar; böylece bir deney saatlerce sürse de web arayüzü yanıt vermeye devam eder. Büyük dil modeli (LLM) sunucuda değil, ekran kartı (GPU) olan bir dizüstünde çalışır; sunucu ona Tailscale adlı şifreli özel ağ tüneliyle bağlanır.

> **Uygulama durumu:** Bu belgedeki ayrı işçi süreci, Redis Streams ve VPS dağıtımı hedef tasarımdır. Bugünkü kodda deney koşucusu ve canlı yayın API süreci içindedir (`mindex serve`; süreç içi kuyruk `InProcessQueue`, yayın `LiveHub`) ve `docker-compose.yml` yalnızca veritabanını (`db`) başlatır. Ayrıntı: [Akış 1](03-flows.md#akış-1--deney-oluşturma-ve-yürütme-f2-f3-nf2) ve [Akış 3, uygulama durumu](03-flows.md#uygulama-durumu-ip7).

Diyagramlar [C4 modeli](https://c4model.com/) adlı yaygın gösterimle çizilmiştir: seviye 1 sistemi dışarıdan tek kutu olarak, seviye 2 ise içindeki çalışan parçaları (konteynerleri) gösterir.

## Bağlam (C4 seviye 1)

```mermaid
flowchart TB
    user([Araştırmacı / İzleyici])
    ext([Dış LLM ajanı])
    subgraph mindex[Mindex]
        sys[Arena]
    end
    binance[(Binance REST + WS)]
    llm[(llama.cpp - laptop GPU)]
    lf[(Langfuse)]

    user -- HTTPS / WSS --> sys
    ext -- MCP --> sys
    sys -- ccxt --> binance
    sys -- OpenAI uyumlu API, Tailscale --> llm
    sys -- OTel izleri --> lf
```

**Nasıl okunur:** Ortadaki "Mindex" çerçevesi sistemin tamamıdır; içi bu seviyede gösterilmez. Yuvarlak kenarlı kutular sistemi kullananlardır, silindirler sistemin dışarıdan kullandığı hizmetlerdir. Okların üzerindeki yazı bağlantının nasıl kurulduğunu söyler: kullanıcılar tarayıcıdan şifreli web bağlantısıyla (HTTPS/WSS), dış ajanlar MCP protokolüyle gelir; Mindex, Binance'e ccxt kütüphanesiyle, yerel LLM'e OpenAI uyumlu API ile bağlanır ve her LLM çağrısının izini (OTel = OpenTelemetry) Langfuse'a gönderir.

## Konteynerler (C4 seviye 2)

```mermaid
flowchart LR
    subgraph client[Tarayıcı]
        web[React 19 SPA<br/>TanStack Query, Lightweight Charts]
    end

    subgraph vps[VPS - Docker Compose]
        caddy[Caddy<br/>otomatik HTTPS]
        api[FastAPI<br/>REST + WebSocket + OpenAPI]
        mcp[MCP sunucusu<br/>resmi Python SDK]
        worker[Deney işçisi<br/>simülatör + ajan döngüsü]
        redis[(Redis Streams<br/>iş kuyruğu + yayın)]
        pg[(PostgreSQL 17<br/>+ pgvector HNSW)]
        lf[Langfuse<br/>self-host]
        parquet[(Parquet anlık<br/>görüntüleri)]
    end

    subgraph laptop[Laptop - 8 GB VRAM]
        llama[llama-server<br/>Qwen3.5-9B Q4_K_M]
        emb[Qwen3-Embedding-0.6B]
    end

    binance[(Binance)]

    web -- HTTPS/WSS --> caddy --> api
    caddy --> mcp
    api -- XADD deney işi --> redis
    redis -- XREADGROUP --> worker
    worker -- tick/işlem yayını --> redis -- pub --> api
    api & worker & mcp --> pg
    worker --> parquet
    worker -- ccxt --> binance
    worker -- Tailscale --> llama
    worker -- Tailscale --> emb
    worker -. OTel .-> lf
```

**Nasıl okunur:** Üç çerçeve üç fiziksel yerdir: kullanıcının tarayıcısı, Docker Compose ile çalışan sunucu (VPS, kiralık sanal sunucu) ve ekran kartlı dizüstü. Kutular çalışan programlar, silindirler veri depolarıdır. Bir deneyin yolu şöyledir: tarayıcı isteği Caddy'ye (HTTPS sağlayan ön kapı) gelir, Caddy onu FastAPI'ye iletir; FastAPI deney işini Redis kuyruğuna yazar (`XADD`), işçi işi kuyruktan alır (`XREADGROUP`), simülasyonu yürütür, her gün için LLM'e karar sorar ve sonuçları PostgreSQL'e yazar. İşçinin ürettiği fiyat ve işlem olayları yine Redis üzerinden API'ye, oradan WebSocket ile tarayıcıya akar. Kesikli ok (OTel → Langfuse) ana akışı etkilemeyen, arka planda izleme kaydıdır. Bu diyagramda hata dalı yoktur; hatalar [akış diyagramlarında](03-flows.md) gösterilir.

## Katmanlar

Aşağıdaki kısaltmalar: OHLCV günlük fiyat özeti (açılış, en yüksek, en düşük, kapanış, hacim); PPO bir pekiştirmeli öğrenme algoritması; HMM piyasa rejimini tahmin eden gizli Markov modeli; 5 bp = %0,05 kayma (1 baz puan = %0,01). Simülatörün ayrıntıları [veri hattı ve simülatör belgesindedir](08-data-pipeline-baseline.md#3-simülatör-çekirdeği).

| Katman | Sorumluluk | Ana bileşenler |
|---|---|---|
| Veri | OHLCV, Fear & Greed, funding rate çekme; Parquet anlık görüntüleri; train/val/test ayrımı | ccxt, Polars, DuckDB |
| Simülatör | `t` kapanışında karar, `t+1` açılışında %0,1 komisyon + 5 bp kayma ile yürütme; long-only, kaldıraçsız; checkpoint | Saf Python, Gymnasium ortamı |
| Ajanlar | `BaseAgent` arayüzü; kural tabanlı (3), PPO (1), LLM (4); hafıza, forum, post-mortem | PydanticAI, Stable-Baselines3, hmmlearn, pgvector |
| Sunum / Protokol | REST, WebSocket, MCP; kimlik doğrulama; rapor | FastAPI, MCP SDK, React |

## MCP sunucusu (F9, NF3)

Dış ajanlar arenaya MCP sunucusu üzerinden bağlanır (`mindex.mcp`, resmî Python SDK, streamable HTTP, uç nokta `/mcp`). Sunucu tam üç araç sunar:

| Araç | Girdi | Çıktı |
|---|---|---|
| `get_market_data` | yok | Gün numarası, Fear & Greed, işlem maliyeti ve varlık başına LLM ajanlarının gördüğü göstergeler (son 30 günün getirileri, oynaklık, MA uzaklıkları, funding) |
| `get_portfolio` | yok | Çağıran ajanın özvarlığı, nakdi ve ağırlıkları (bugünün kapanışıyla) |
| `place_order` | `allocations` (`asset` kodu + `weight`), `confidence`, `rationale` | Emrin kabulü; günün ilerleyip ilerlemediği |

**Bağlanma:**

```bash
cd backend
uv run mindex mcp token --agent mcp-guest          # ajanın token'ı (varsayılan 7 gün)
uv run mindex mcp serve --agents mcp-guest          # http://127.0.0.1:8765/mcp, doğrulama dönemi
```

Dış ajan, MCP istemcisini `http://127.0.0.1:8765/mcp` adresine `Authorization: Bearer <token>` başlığıyla bağlar. Her gün için döngü: `get_market_data` → `get_portfolio` → `place_order`. Emir, yerel ajanların kararıyla aynı `Decision` doğrulamasından geçer (long-only, ağırlık toplamı ≤ 1, her varlık en çok bir kez, `confidence` 0–1, `rationale` 10–2000 karakter) ve simülatörün aynı adımıyla (`Simulator.step`) ertesi günün açılışında komisyon ve kaymayla gerçekleşir. Portföyü değiştirmemek için mevcut ağırlıklar yeniden gönderilir (özvarlığın %0,1'inden küçük farklar işlem yapmaz).

**Oturum (`ArenaSession`):** `mindex mcp serve` seçilen dönemin bellekteki bir tekrarını (replay) açar; her ajanın 10 000 USDT ile başlayan ayrı bir portföyü vardır. Oturum sıra tabanlıdır: gün, oturumdaki **bütün** ajanlar o günün emrini verince ilerler; aynı gün yeniden verilen emir öncekinin yerine geçer. Oturum bir deney değildir: veritabanına yazmaz, sunucu yeniden başlayınca sıfırlanır.

**Emir vermeyen ajan:** Varsayılan olarak herkes beklenir; tek bir sessiz ajan oturumu diğerleri için durdurur. `mindex mcp serve --idle-timeout <saniye>` ile süre sınırı açılır: günün **ilk** emrinden bu kadar saniye sonra emir vermemiş ajanlar o gün pozisyonunu korur (yerel ajanın "hold" kararıyla aynı) ve gün ilerler. Arka planda zamanlayıcı yoktur: süre, bir sonraki araç çağrısında (`get_market_data`, `get_portfolio`, `place_order`) denetlenir, yani bekleyen ajanın yoklaması günü ilerletir. Hiç emir verilmemiş bir gün zaman aşımına uğramaz (kullanılmayan oturum kendi kendine ilerlemez). Geç kalan emir yeni güne yazılır; `place_order` yanıtındaki `day` hangi güne yazıldığını gösterir.

**Look-ahead:** Araçlar piyasayı yalnızca `MarketView` (bugünün kapanışına kadar) üzerinden okur; gelecekteki günleri değiştirmenin bugünkü yanıtı değiştirmediği testle kanıtlıdır. Yanıtlar LLM ajanlarının prompt'undaki biçimdedir: varlıklar `ASSET_A`…, tarih yerine gün numarası, fiyat düzeyi yerine getiriler (portföyde adet verilmez; adet + ağırlık fiyat düzeyini ele verirdi). `--split test` mühür nedeniyle reddedilir.

**Yetkilendirme (NF3):**

- Her ajanın kendi token'ı vardır: `MINDEX_JWT_SECRET` ile imzalı, kısa ömürlü bir JWT (HS256, algoritma sabit); `sub` ajanın kimliği, `aud` = `mindex-mcp`. Kullanıcı token'ı MCP'de, ajan token'ı REST API'de kabul edilmez (ikisi de testli).
- Token'sız, bozuk, süresi dolmuş ya da oturumda olmayan bir ajana ait token'lı istek HTTP 401 alır.
- Araçların hangi portföye dokunacağını yalnızca token belirler. `get_portfolio` ve `place_order`'daki isteğe bağlı `agent_id` başka bir ajanı gösterirse çağrı reddedilir ("Yetkisiz (403)"; MCP'de araç hataları HTTP durum kodu değil `isError` sonucu olarak döner) ve hiçbir portföy değişmez.
- Token iptali yoktur: sızan token süresi dolana kadar geçerlidir; hepsini birden iptal etmek için `MINDEX_JWT_SECRET` değiştirilir. Token'lar veritabanında saklanmaz.
- Sunucu varsayılan olarak yalnızca `127.0.0.1`'i dinler (SDK burada DNS rebinding korumasını açar). Geliştirme anahtarıyla (`change-me`) dışarıya açılmayı reddeder; dışarıya açılacaksa TLS sağlayan Caddy'nin arkasında çalıştırılmalıdır.
- Hız sınırı: ajan başına dakikada `MINDEX_MCP_REQUESTS_PER_MINUTE` (varsayılan 120) HTTP isteği; aşan istek MCP SDK'sına ulaşmadan HTTP 429 ve `Retry-After` alır. Anahtar token'ın adlandırdığı ajandır (aynı ajanın iki token'ı aynı bütçeyi paylaşır); geçerli token'ı olmayan istekler istemci adresine göre sayılır, böylece token denemek de sınırlıdır. Sayaçlar süreç belleğindedir (ADR-9).
- `rationale` dış ajandan gelen güvenilmeyen metindir; şu an hiçbir prompt'a girmez.

**Kayıtlı deneye katılım (`ExperimentSession`).** Ajan listesinde MCP misafir ajanı (`mcp-guest`) olan bir deney diğerleri gibi oluşturulur ve başlatılır; misafirin kararları `decisions`, işlemleri `trades`, portföyü `portfolio_snapshots` tablosuna diğer ajanlarınkiyle aynı yoldan yazılır. Sunucu bu kez bellekteki oturum yerine deneyin kendisine bağlanır:

```bash
uv run mindex mcp token --agent mcp-guest --experiment <deney-id>   # yalnızca bu deneyde geçerli token
uv run mindex mcp serve --experiment <deney-id>                     # deneyin MCP ajanlarına hizmet eder
```

Araçlar ve yanıt biçimleri aynıdır; değişen yalnızca saatin kimde olduğudur:

- **Günü koşucu ilerletir.** "Bugün", deneyin checkpoint günüdür (koşucunun karar vereceği sıradaki gün; deney başlamadan önce ilk karar günü, yani misafir ilk emrini koşucu başlamadan verebilir). `place_order` emri o gün için `guest_orders` tablosuna yazar ve `day_advanced` her zaman `false` döner; misafir `get_market_data`'daki `day` değişince yeni günün emrini verir. Aynı gün yeniden verilen emir öncekinin yerine geçer.
- **Bekleme ve güvenli varsayılan.** Koşucu her karar gününde misafirin emrini en çok `MINDEX_MCP_ORDER_TIMEOUT_SECONDS` (varsayılan 60 sn; 0 = bekleme) bekler, yarım saniyede bir yoklar. Emir geldiyse o günün kararı olur (`Decision` doğrulamasından `place_order`'da geçmiştir); gelmediyse misafir pozisyonunu korur ve karar `held_position = true` olarak kaydedilir (yerel ajanın "hold"u ile aynı; `failures` boş kalır, çünkü bozuk yanıt değil eksik emirdir). Emirler `Simulator.step` ile, yani herkesle aynı kurallarla (long-only, kaldıraçsız, komisyon ve kayma, ertesi günün açılışı) gerçekleşir.
- **Geç kalan emir.** Koşucu günün emrini okurken deney satırını kilitler, `place_order` da aynı kilidi alır: bir emir ya o günün kararına girer ya da sonraki güne yazılır; "kabul edildi ama uygulanmadı" durumu olmaz (iki ayrı bağlantıyla testlidir). Yanıttaki `day` emrin hangi güne yazıldığını gösterir. Koşucu o günün diğer ajanlarını işlerken (LLM kararları saniyeler sürer) `place_order` günün commit'ine kadar bekler.
- **Look-ahead ve mühür.** Oturum piyasayı koşucunun kendi yükleyicisiyle (`experiment_market`) okur ve yalnızca checkpoint gününün `MarketView`'ını verir: karar gününden sonrası farklı olan iki piyasa o gün bayt bayt aynı yanıtı verir (testli). Dönemi mühürlü test setine (2026-04 → 2026-09) değen deney için sunucu açılmaz, koşucu da deneyi `failed` yapar.
- **Sürdürme (NF2).** Bekleme yeni bir deney durumu eklemez: deney beklerken de `running`'dir ve gün yine tek işlemde commit edilir. Commit edilmiş günler yeniden okunmaz; yarıda kalan gün, kayıtlı emirle yeniden işlenir. Aynı emir tablosuyla kesintiye uğrayıp sürdürülen koşu, kesintisiz koşuyla bit bit aynıdır (testli). Dış ajanın kendisi tekrarlanabilir değildir: emirleri gerçek zamana bağlıdır, tekrarlanabilir olan kaydedilen emirlerin işlenmesidir.
- **Token deneye bağlıdır.** `--experiment` ile üretilen token `experiment` alanı taşır; deney sunucusu yalnızca kendi deneyinin token'ını kabul eder (deneysiz ya da başka deneyin token'ı 401). `mcp-guest` kimliği bütün deneylerde aynı olduğundan bu olmadan bir token her deneyi açardı.

Sınırlar: çalışmalar (koşul karşılaştırması) MCP misafirini kabul etmez (422): koşullar tekrarlanabilir biçimde karşılaştırılır, dış ajanın emirleri gerçek zamana bağlıdır. Koşucu tek iş parçacıklıdır, misafiri beklerken kuyruktaki diğer deneyler de bekler (hiç bağlanmayan misafir, gün başına süre sınırı kadar gecikme demektir; sınırı kısaltın ya da 0 yapın). Arayüzde "misafir bekleniyor" göstergesi yoktur. Canlı modda aynı yol kullanılır (emir, bir sonraki mum kapanana kadar verilebilir) ancak misafirli canlı deney ayrıca test edilmemiştir.

## Gözlemlenebilirlik (NF4)

Üç parça vardır: structlog logları, OpenTelemetry izleri (*span*) ve izlerin gönderildiği Langfuse. Kod [`backend/src/mindex/telemetry.py`](../backend/src/mindex/telemetry.py) ve [`logging_config.py`](../backend/src/mindex/logging_config.py) içindedir.

**Ne izlenir.** Her LLM çağrısı bir span'dir; span'in süresi çağrının gecikmesidir.

| Span | Nerede açılır | Altındaki span'ler | Sonuç (`mindex.outcome`) |
|---|---|---|---|
| `llm.decision` (iz kökü) | `LLMAgent.decide` | deneme başına `llm.call`; hafıza çağrısının `embedding`'i | `ok` · `held` (pozisyon korundu) |
| `llm.postmortem` (iz kökü) | `postmortem()` | deneme başına `llm.call`; kabul edilen dersin `embedding`'i | `ok` · `rejected` |
| `llm.call` | karar ve ders denemeleri | — | `ok` · karar için `invalid_json` / `schema_violation` / `portfolio_violation` · ders için `invalid_lesson` / `inconsistent` |
| `embedding` | `LlamaServerEmbedder.embed` | — | `ok` |

Sunucuya ulaşılamazsa sonuç, hatanın sınıf adıdır (`LLMUnavailableError`, `EmbeddingUnavailableError`). Span'ler şu etiketleri taşır: `mindex.experiment` (deney kimliği; Langfuse'ta oturum olarak da gruplanır), `mindex.agent`, `mindex.day` (simülasyonun gün numarası), `mindex.prompt_version`, `mindex.attempt`, `gen_ai.request.model` ve sunucu döndürdüyse `gen_ai.usage.input_tokens` / `output_tokens`. Koşucunun önbellekli istemcisinde `llm.call` span'i `mindex.cache_hit` de taşır: `true` ise yanıt `llm_responses` tablosundan gelmiştir, span süresi model gecikmesi değil arama süresidir ve token sayısı yazılmaz; gecikme istatistiklerinde bu span'ler dışarıda bırakılır ([LLM yanıt önbelleği](04-ai-pipeline.md#llm-yanıt-önbelleği-f3-nf5)). `llm.call` ayrıca modelin gördüğü prompt'u ve ham yanıtını taşır.

**Anonimlik korunur.** Dışarı çıkan içerik, modelin gördüğünün aynısıdır: varlık kodları (`ASSET_A`...) ve gün numaraları. Yanıt, kodlar gerçek sembole çevrilmeden önce kaydedilir; post-mortem'in günü takvim tarihi olarak değil gün numarası olarak etiketlenir; embedding metinleri hiç gönderilmez. Testler dışa aktarılan span'lerde gerçek sembol ve tarih arar.

**Kapalıyken hiçbir şey yapmaz.** `MINDEX_LANGFUSE_HOST`, `MINDEX_LANGFUSE_PUBLIC_KEY` ve `MINDEX_LANGFUSE_SECRET_KEY` üçü birden dolu değilse OpenTelemetry'nin boş (no-op) sağlayıcısı kullanılır: span kaydedilmez, ağ çağrısı yapılmaz, SDK yüklenmez, uyarı basılmaz. Testler ve CI böyle çalışır. Açıkken span'ler arka planda toplu gönderilir; Langfuse'a ulaşılamazsa izler kaybolur, koşu etkilenmez.

**Karardan ize.** Kararın iz kimliği `decisions.trace_id` sütununa yazılır, API'de `traceId` olarak döner ve ajan sayfasındaki karar ayrıntısında görünür; Langfuse'ta bu kimlikle aranır. İzleme kapalıyken ve LLM çağırmayan ajanlarda (kural, PPO) değer boştur. İz kimliği, satır kimliği ve gecikme gibi rastgeledir ve hiçbir karara girdi olmaz; bu yüzden sürdürülen koşunun kesintisiz koşuyla bit bit aynı olması (NF2, NF5) etkilenmez. Yarıda kalıp geri alınan bir günün izi Langfuse'ta kalır, ama o güne ait karar satırı olmadığı için hiçbir karara bağlı değildir; gün yeniden işlenince yeni bir iz oluşur.

**Loglar.** `MINDEX_ENV=production` iken loglar satır başına bir JSON nesnesidir, diğer ortamlarda okunaklı konsol çıktısıdır. Etkin bir span varken her log satırına `trace_id` ve `span_id` eklenir; böylece `llm_decision` satırı izine bağlanır.

### Langfuse'u açmak (isteğe bağlı)

Langfuse kendi sunucunuzda çalışır ve Mindex'in `docker-compose.yml` dosyasına eklenmemiştir: altı konteyner (web, işçi, PostgreSQL, ClickHouse, Redis, MinIO) ister ve varsayılan `docker compose up -d db` komutunu ağırlaştırmamalıdır.

```bash
# 1) Langfuse'u resmî compose dosyasıyla ayrı bir klasörde başlatın
git clone https://github.com/langfuse/langfuse.git
cd langfuse
docker compose up -d          # arayüz: http://localhost:3000

# 2) Arayüzde hesap, organizasyon ve proje oluşturun; proje ayarlarından API anahtarı üretin

# 3) Mindex'in .env dosyasına yazın (.env commitlenmez)
MINDEX_LANGFUSE_HOST=http://localhost:3000
MINDEX_LANGFUSE_PUBLIC_KEY=pk-lf-...
MINDEX_LANGFUSE_SECRET_KEY=sk-lf-...

# 4) Mindex'i yeniden başlatın; açılışta "tracing_enabled" log satırı görünür
cd backend && uv run mindex serve
```

Dikkat edilecekler:

- Langfuse'un compose dosyası kendi PostgreSQL'ini ve Redis'ini de yayımlayabilir. Mindex'in veritabanı `127.0.0.1:5432`'yi kullandığı için çakışma olursa Langfuse tarafındaki port eşlemesini değiştirin ya da kaldırın; Mindex'inkine dokunmayın.
- Başlatmadan önce Langfuse compose dosyasındaki `# CHANGEME` işaretli parolaları değiştirin.
- İzler OTLP/HTTP ile `MINDEX_LANGFUSE_HOST` + `/api/public/otel/v1/traces` adresine, anahtarlar Basic kimlik doğrulamasıyla gönderilir. Bu uç nokta Langfuse 3.22 ve sonrasında vardır.
- Kapatmak için anahtarları boşaltıp Mindex'i yeniden başlatmak yeterlidir.

## Temel tasarım kararları (ADR özeti)

ADR (*Architecture Decision Record*, mimari karar kaydı), her önemli tasarım kararını, gerekçesini ve neden başka bir yolun seçilmediğini kısaca yazan nottur. Tablodaki kısaltmalar: HNSW vektör aramasını hızlandıran indeks türü; MSW (*Mock Service Worker*) prototipin gerçek sunucu yokken sahte API ile çalışmasını sağlayan kütüphane; OWASP LLM01, LLM'lere yönelik en yaygın saldırı olan prompt injection (metne gizlenmiş talimatla modeli kandırma).

| # | Karar | Gerekçe | Alternatif |
|---|---|---|---|
| ADR-1 | Tek PostgreSQL'de ilişkisel + vektör veri (pgvector) | Tek yedek, tek işlem sınırı, JOIN ile hibrit arama | Ayrı vektör DB (Qdrant) — operasyon yükü |
| ADR-2 | Deney işçisi API'den ayrı, Redis Streams ile | Uzun deneyler HTTP isteğini bloklamaz; consumer group ile yeniden deneme | Celery — daha ağır |
| ADR-3 | Yerel LLM (llama.cpp), bulut yok | Maliyet sıfır, veri egemenliği, birebir tekrarlanabilirlik | Bulut API — look-ahead ve maliyet riski |
| ADR-4 | Karar adımında düşünme modu kapalı + JSON şeması ile kısıtlı üretim | p95 < 10 sn hedefi, bozuk JSON riskini azaltır | Serbest metin + regex — kırılgan |
| ADR-5 | Prototip MSW ile sahte API'ye bağlı | Aynı frontend kodu gerçek API'ye geçer; sözleşme önce tanımlanır | Statik HTML mock — atılır |
| ADR-6 | Forum mesajları güvenilmeyen veri | OWASP LLM01 prompt injection | — |
| ADR-7 | Kimlik: Argon2id parola özeti + kısa ömürlü JWT (HS256, algoritma sabit); İP8'e kadar `Authorization: Bearer` başlığı ve `sessionStorage` | Geliştirmede arayüz ile API ayrı origin'de; cookie için CORS + CSRF önlemi gerekirdi. `sessionStorage` sekme kapanınca silinir. İP8'de Caddy ikisini aynı origin'den sunduğunda httpOnly cookie'ye geçilir | Şimdiden httpOnly cookie — CSRF ve CORS yükü; `localStorage` — XSS'te kalıcı token |
| ADR-8 | MCP yetkisi: ajan başına imzalı JWT (`aud` = `mindex-mcp`); kimlik yalnızca token'dan, araç girdisinden değil | Şema değişikliği gerektirmez; kullanıcı token'larıyla karışmaz; başka portföye erişim yapısal olarak kapalı | Veritabanında özetlenmiş API anahtarı — iptal edilebilir ama tablo + migration ister |
| ADR-9 | Hız sınırlama süreç belleğinde, kayan pencereyle (`mindex.api.ratelimit`): giriş hesap ve istemci başına, kayıt istemci başına, MCP ajan başına | Bugün tek API süreci ve tek MCP süreci var; yeni bağımlılık ve Redis gidiş-dönüşü gerektirmez; saat enjekte edildiği için testler beklemeden çalışır | Redis'te sayaç — birden çok API süreci çalıştırıldığında gerekir (sayaçlar süreç başına olur, yeniden başlatmada sıfırlanır); Caddy'de sınırlama — hesap başına sayamaz |

## Kimlik doğrulama ve HTTP güvenliği (NF3)

Neyin zorlandığı ve bilinen sınırlar [SECURITY.md](../SECURITY.md)'de madde madde durur; burada tasarım notları vardır.

- **Kaba kuvvet:** `POST /api/auth/login` iki anahtarla sayılır: e-posta (varsayılan 5 başarısız deneme / 5 dk) ve istemci adresi (20 deneme / 5 dk; tek adresten çok hesaba parola denemeyi keser). `POST /api/auth/register` istemci adresi başına 5 / 5 dk'dır. Aşan istek `429` + `Retry-After` (saniye) alır; gövde diğer hatalarla aynı zarftadır (`{detail}`), arayüz mesajı giriş formunda gösterir. Sayım parolaya bakılmadan önce ve kayıtlı olmayan e-postalar için de yapılır: 429 hesabın var olup olmadığını söylemez. Başarılı giriş hesabın sayacını sıfırlar, adresinkini sıfırlamaz. Reddedilen istek sayılmaz, pencere kayar.
- **İstemci adresi:** API yalnızca bağlantının karşı ucunu (`request.client`) okur, `X-Forwarded-For` başlığını kendisi ayrıştırmaz (istemci bunu uydurabilir). Caddy'nin arkasında uvicorn bu adresi yalnızca güvendiği vekillerden gelen başlıkla değiştirir; İP8'de Caddy ayrı bir konteynerde çalışacağı için `FORWARDED_ALLOW_IPS` Caddy'nin adresine ayarlanmalıdır, yoksa bütün kullanıcılar tek adres (Caddy) sayılır ve istemci sınırı herkesi birlikte keser.
- **Başlıklar:** API her yanıta `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer` ekler; `/api/auth/*` yanıtları (token taşır) `Cache-Control: no-store` alır. HSTS ve arayüzün `Content-Security-Policy` başlığı TLS'i sonlandıran ve statik dosyaları sunan Caddy'nin işidir (İP8).
- **CORS:** Bilerek yoktur. Arayüz ve API aynı origin'den sunulur (geliştirmede Vite vekili, dağıtımda Caddy), kimlik `Authorization` başlığındadır (cookie yok, dolayısıyla CSRF yüzeyi yok); API hiçbir `Access-Control-Allow-*` başlığı göndermediği için tarayıcılar başka sitelerin yanıtı okumasını engeller (testli).

---

[← Belge dizini](README.md) · [← Önceki: Use case modeli](01-use-cases.md) · [Sonraki: Akış diyagramları →](03-flows.md)
