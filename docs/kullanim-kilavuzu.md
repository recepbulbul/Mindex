# Kullanım Kılavuzu

> **Bu belge ne anlatır?** Depoyu yeni klonlayan birinin Mindex'i kendi makinesinde kurup çalıştırması için gereken adımları sırasıyla verir: kurulum, veri, yerel LLM, model eğitimi, çalışma (study) koşturma, arayüz, MCP misafir ajanı, canlı mod ve sık karşılaşılan sorunlar.
>
> **Kimin için?** Sistemi kullanacak ya da sonuçları yeniden üretecek kişi. Tasarımın gerekçeleri burada yoktur; onlar için [belge dizinine](README.md) bakın.
>
> **İş paketi:** İP10 · Terimler için: [belge dizini ve sözlük](README.md#terimler-sözlüğü)

Buradaki her komut `mindex --help` çıktısıyla karşılaştırılmıştır. Komutlar aksi yazmadıkça `backend/` klasöründen çalıştırılır. `uv` PATH'te değilse her `uv` yerine `python -m uv` yazın (örn. `python -m uv run mindex --help`).

## 1. Gereksinimler

| Gerekli | Ne için |
|---|---|
| Python 3.12 ve [uv](https://docs.astral.sh/uv/) | Backend (`backend/pyproject.toml`: `>=3.12,<3.13`) |
| Node 24 (`frontend/.nvmrc`) | Arayüz |
| Docker | PostgreSQL 17 + pgvector (`docker-compose.yml`, yalnızca `db` servisi) |
| llama.cpp `llama-server` ve iki GGUF dosyası | LLM ajanları: Qwen3.5-9B Q4_K_M (≈ 5,6 GB) ve Qwen3-Embedding-0.6B. 8 GB VRAM'li ekran kartı yeterlidir |
| İnternet | Yalnızca veri çekerken (`fetch-data`) ve canlı modda (Binance'in herkese açık uçları; API anahtarı gerekmez) |

Yalnızca arayüze bakmak istiyorsanız backend, veritabanı ve LLM gerekmez: [bölüm 2.3](#23-arayüz)'teki sahte API modu yeterlidir.

## 2. Kurulum

### 2.1 Backend ve veritabanı

```bash
docker compose up -d db            # kök dizinde: PostgreSQL + pgvector, 127.0.0.1:5432

cd backend
uv sync                            # .venv oluşturur, kilitli bağımlılıkları kurar
uv run alembic upgrade head        # şemayı kurar, hazır ajanları ekler
uv run mindex --help               # komut listesi
```

Migration zinciri `0001 → 0002 → 0003 → 0004 → 0005 → 0007 → 0008` biçimindedir (0006 yoktur); `0002` dokuz hazır ajanı ekler:

| Kimlik | Tür | Not |
|---|---|---|
| `buy-hold-btc`, `equal-weight`, `ma-cross` | kural | Her zaman koşar |
| `llm-momentum`, `llm-mean-reversion`, `llm-sentiment`, `llm-risk-averse` | LLM | `llama-server` ister |
| `ppo` | pekiştirmeli öğrenme | Eğitilmiş model ister ([bölüm 5.2](#52-ppo-ajanı-isteğe-bağlı)); yoksa deney 422 ile reddedilir |
| `mcp-guest` | dış ajan | Tek deneylere katılabilir, çalışmalara (study) eklenemez; ayrı MCP oturumunda da kullanılır ([bölüm 9](#9-mcp-misafir-ajanı)) |

### 2.2 Ayarlar (`.env`)

Ayarlar `MINDEX_` önekli ortam değişkenlerinden ya da komutu çalıştırdığınız klasördeki `.env` dosyasından okunur. Komutlar `backend/` içinden çalıştığı için kökteki `.env.example` dosyasını `backend/.env` olarak kopyalayın. Varsayılanlar yerel kurulum için çalışır; en sık dokunulanlar:

| Değişken | Varsayılan | Anlamı |
|---|---|---|
| `MINDEX_DATABASE_URL` | `postgresql+psycopg://mindex:mindex@127.0.0.1:5432/mindex` | `docker compose` veritabanı |
| `MINDEX_JWT_SECRET` | `change-me` | Yalnızca geliştirmede kabul edilir; `MINDEX_ENV=production` iken 32+ karakterlik rastgele değer zorunludur |
| `MINDEX_LLM_BASE_URL` / `MINDEX_LLM_MODEL` | `http://localhost:8080/v1` / `qwen3.5-9b-q4_k_m` | Karar ve ders çağrıları |
| `MINDEX_LLM_TIMEOUT_SECONDS` / `MINDEX_LLM_MAX_RETRIES` | `30` / `2` | Çağrı zaman aşımı; geçersiz yanıtta yeniden deneme (en çok 2) |
| `MINDEX_LLM_RESPONSE_CACHE` | `true` | LLM yanıt önbelleği: koşucu daha önce yanıtlanmış isteği sunucuya sormaz, `llm_responses` tablosundan okur ([ayrıntı](04-ai-pipeline.md#llm-yanıt-önbelleği-f3-nf5)). `false`: her çağrı sunucuya gider. `bench-llm` ve `baseline --llm` önbelleği hiç kullanmaz |
| `MINDEX_EMBEDDING_BASE_URL` / `MINDEX_EMBEDDING_MODEL` | `http://localhost:8081/v1` / `Qwen/Qwen3-Embedding-0.6B` | Hafıza (C1 ve sonrası) |
| `MINDEX_REGIME_MODEL_PATH` | boş | `train-hmm` çıktısı; boşsa her gün `sideways` yer tutucusuyla etiketlenir |
| `MINDEX_PPO_MODEL_DIR` | boş | `train-ppo` çıktı klasörü; boşsa `ppo` ajanı kullanılamaz |
| `MINDEX_SNAPSHOT_DIR` | `data/snapshots` (depo kökünde) | Parquet anlık görüntüleri |

`.env` commitlenmez. Langfuse izleri isteğe bağlıdır: [Gözlemlenebilirlik](02-architecture.md#gözlemlenebilirlik-nf4).

### 2.3 Arayüz

```bash
cd frontend
npm ci
npm run dev                        # http://localhost:5173
```

Varsayılan mod **sahte API**'dir (MSW): backend olmadan, uydurma verilerle çalışır; giriş ekranındaki "Demo hesapları" düğmeleri formu doldurur. Gerçek backend'e bağlamak için `frontend/.env.example` dosyasını `frontend/.env.development.local` olarak kopyalayın (`VITE_USE_MOCKS=false`); Vite `/api` isteklerini `http://127.0.0.1:8000` adresine yönlendirir. Bu durumda API'yi de başlatın:

```bash
cd backend
uv run mindex serve                # http://127.0.0.1:8000, API belgeleri: /api/docs
```

`mindex serve` deney koşucusunu da içinde çalıştırır. API'yi **tek süreçle** çalıştırın; kuyruk süreç içidir.

## 3. Veri ve mühürlü test dönemi

```bash
uv run mindex fetch-data           # Binance + Fear & Greed → data/snapshots/*.parquet + manifest.json
uv run mindex baseline             # doğrulama döneminde kural ajanları → reports/baseline-validation.{md,json}
```

`fetch-data` beş varlığın (BTC, ETH, SOL, BNB, XRP) günlük verisini çeker ve zamana göre üç dosyaya böler:

| Bölme | Dönem | Kullanım |
|---|---|---|
| `train` | 2020-09-01 → 2025-09-30 | HMM ve PPO eğitimi |
| `validation` | 2025-10-01 → 2026-03-31 | Geliştirme, ayar, baseline, çalışmaların varsayılan dönemi |
| `test` 🔒 | 2026-04-01 → 2026-09-30 | **Mühürlü.** Yalnızca nihai değerlendirmede açılır |

**Test dönemi kuralı.** Test dosyası diske yazılır ama okunmaz: test penceresine değen bir deney ya da çalışma oluşturma anında reddedilir, `mindex mcp serve --split test` reddedilir, `CI` ortam değişkeni tanımlıyken hiçbir biçimde okunmaz. Tek istisna `mindex baseline --split test --unseal` komutudur ve yalnızca nihai değerlendirme içindir. Geliştirirken, ayar yaparken ya da "bir bakmak için" test dönemini açmayın; açılırsa sonuçlar geçersiz sayılır ([look-ahead protokolü](04-ai-pipeline.md#look-ahead-bias-protokolü)).

Her okumada dosyanın SHA-256 özeti `manifest.json` ile karşılaştırılır; uyuşmayan dosya reddedilir. Parquet dosyaları depoya girmez, manifest girer.

## 4. Yerel LLM'i başlatmak

Mindex iki ayrı `llama-server` süreci bekler: biri sohbet modeli (8080), biri embedding modeli (8081). İkisi de OpenAI uyumlu API sunar.

```bash
# Karar ve ders modeli
llama-server -m Qwen3.5-9B-Q4_K_M.gguf --alias qwen3.5-9b-q4_k_m \
  --host 127.0.0.1 --port 8080 -ngl 99 -c 8192 --jinja

# Embedding modeli (C1, C1′, C2, C3 için)
llama-server -m Qwen3-Embedding-0.6B-Q8_0.gguf --alias Qwen/Qwen3-Embedding-0.6B \
  --host 127.0.0.1 --port 8081 -ngl 99 --embedding
```

- Portlar ve `--alias` değerleri `.env` varsayılanlarıyla (`MINDEX_LLM_BASE_URL`, `MINDEX_LLM_MODEL`, `MINDEX_EMBEDDING_*`) eşleşir; değiştirirseniz ikisini birlikte değiştirin.
- `--embedding` ikinci sunucuda zorunludur (Mindex `/v1/embeddings` ucunu çağırır ve 1024 boyutlu vektör bekler).
- Mindex her istekte düşünme modunu kapatır (`chat_template_kwargs: {"enable_thinking": false}`) ve yanıtı JSON şemasıyla sınırlar; `--jinja` sohbet şablonunun bu ayarı uygulaması içindir.
- `-ngl 99` bütün katmanları ekran kartına yükler, `-c` bağlam uzunluğudur. Bu ikisi ve embedding dosyasının nicemleme düzeyi (`Q8_0`) geliştirme makinesinde kullanılan değerlerdir; depo bunları sabitlemez, donanımınıza göre ayarlayın.

Sunucu hazır mı, hızı yeterli mi:

```bash
uv run mindex bench-llm --calls 30       # 30 karar çağrısı → reports/llm-benchmark.json (hedef: p95 < 10 sn)
uv run mindex baseline --llm             # kural ajanları + ilk LLM ajanı, doğrulama döneminde
```

Sunucuya ulaşılamazsa komut "LLM sunucusuna ulaşılamadı (…)" mesajıyla çıkar.

## 5. Modelleri eğitmek

### 5.1 Rejim modeli (HMM)

```bash
uv run mindex train-hmm            # yalnızca eğitim dönemi → models/regime-hmm.json + tanı raporu
uv run mindex regime-report        # tanıyı yeniden üretir → reports/regime-report-<labeling>.{json,md}
```

Etiketleme yöntemi `--labeling {momentum,trend-30,return-60,vol-first}` ile seçilir (varsayılan `momentum`); farklı dosyaya yazmak için `--out`, tanıda başka dosya için `--model` kullanılır. Yöntemlerin farkı: [Rejim modeli](04-ai-pipeline.md#rejim-modeli).

Koşucunun modeli kullanması için `backend/.env` içine yolu yazın:

```bash
MINDEX_REGIME_MODEL_PATH=../models/regime-hmm.json
```

Ayarlanmazsa deneyler yine koşar, ama her gün `sideways` etiketini alır; bu bir ölçüm değil yer tutucudur ve C1 ile C1′ arasındaki fark anlamını yitirir. Hangi kaynağın kullanıldığı deneyin `config` alanına (`regime_source`, `regime_sha256`, `regime_labeling`) yazılır.

### 5.2 PPO ajanı (isteğe bağlı)

```bash
uv sync --group rl                 # stable-baselines3 + CPU torch (ağırdır; varsayılan kurulumda yoktur)
uv run mindex train-ppo --seed 0   # eğitimde eğitir, doğrulamada seçer → models/ppo/seed-0/
```

Diğer seçenekler: `--timesteps`, `--eval-every`, `--turnover-penalty`, `--out`. Çıktı klasöründe `model.zip` ve `manifest.json` bulunur; yüklenirken SHA-256 doğrulanır.

```bash
MINDEX_PPO_MODEL_DIR=../models/ppo/seed-0
```

Bu ayar yokken `ppo` ajanı ajan listesinde görünür ama onu içeren deney oluşturulamaz ya da başlatılamaz. Varsayılan çalışma ajan seti `ppo` içermez.

## 6. Araştırmacı hesabı

```bash
uv run mindex create-user --email siz@ornek.dev --role researcher
```

Parola komut satırı argümanı olarak verilmez; istem ile sorulur (ya da standart girdiden okunur) ve 8–128 karakter olmalıdır. `--role` verilmezse hesap `viewer` olur. Araştırmacı hesabı yalnızca bu komutla açılır: `POST /api/auth/register` ile açılan hesaplar izleyicidir ve arayüzde kayıt formu yoktur.

| Rol | Yapabildikleri |
|---|---|
| `researcher` | Deney ve çalışma oluşturur, başlatır, canlı deneyi durdurur; her şeyi görür |
| `viewer` | Yalnızca izler: deneyler, canlı ekran, ajan detayı, forum, rapor, çalışmalar |

## 7. Çalışma (study) oluşturmak ve koşturmak

Bir **çalışma**, aynı dönem, varlık ve ajanlarla her koşulu (C0, C1, C1′, C2, C3) her seed için koşturan deney grubudur. Araştırma sorusunun cevabı bu karşılaştırmadan çıkar.

Başlamadan önce: veritabanı açık, veri çekilmiş, iki `llama-server` çalışıyor ve (tercihen) `MINDEX_REGIME_MODEL_PATH` ayarlı olmalı.

### 7.1 Önce hızlı deneme (smoke)

```bash
uv run mindex study create --owner siz@ornek.dev --smoke
# Çalışma <id>: 5 deney (...)
# Başlatmak için: mindex study start <id>
uv run mindex study start <id>
```

`--smoke` dönemi başlangıçtan itibaren 14 güne indirir ve yalnızca ilk seed'i tutar: beş koşulun da uçtan uca çalıştığını tam koşudan önce görmek içindir.

### 7.2 Tam çalışma

```bash
uv run mindex study create --owner siz@ornek.dev --name "C0-C3 doğrulama" --seeds 5
uv run mindex study start <id>
uv run mindex study status <id>
```

| `study create` seçeneği | Varsayılan |
|---|---|
| `--owner` (zorunlu) | Araştırmacının e-postası |
| `--name` | `C0-C3 karşılaştırması` |
| `--start` / `--end` | Doğrulama dönemi: `2025-10-01` / `2026-03-31` |
| `--assets` | `BTC ETH SOL BNB XRP` |
| `--agents` | `buy-hold-btc equal-weight llm-momentum llm-mean-reversion llm-sentiment llm-risk-averse` |
| `--seeds N` | `5` (seed 1…N; en çok 10) |
| `--smoke` | kapalı |

Varsayılanlarla 5 koşul × 5 seed = 25 deney oluşur. Çalışma en az bir LLM ajanı ister; test penceresine değen dönem ya da koşturulamayan ajan (modelsiz `ppo`, `mcp-guest`) oluşturma anında reddedilir.

`study start` deneyleri seed seed kuyruğa alır ve **aynı terminalde sırayla koşturur**; her koşu için `[i/n] <koşul> seed <s> koşuyor...` ve bitince süreyi yazar, sonunda `study status` tablosunu basar. `--no-run` verilirse yalnızca kuyruğa alır; koşuları açılışta `mindex serve` devralır.

`study status` her koşunun durumunu ve son işlenen gününü, ardından koşul karşılaştırmasını verir: koşu sayısı, ortalama Sharpe ve %95 güven aralığı, MDD, getiri, sürü korelasyonu, ders tutarlılığı ve başarısız karar denemeleri (geçersiz JSON / şema ihlali / portföy kuralı), en altta koşul farkları (C1−C0, C1−C1′, C2−C1, C3−C2, C3−C0). Yöntem: [Çalışma ve koşul karşılaştırması](04-ai-pipeline.md#çalışma-ve-koşul-karşılaştırması).

### 7.3 Kesintiden sonra sürdürmek

Her günün kararları, işlemleri ve checkpoint'i tek veritabanı işleminde yazılır; yarım gün hiçbir zaman kalmaz. Bu yüzden kesilen koşu, kesintisiz koşuyla aynı sonucu verir. Tek istisna LLM yanıtlarıdır: her yanıt alınır alınmaz ayrı bir işlemle yanıt önbelleğine (`llm_responses`) yazılır ve yarım günle birlikte geri alınmaz; gün yeniden işlenirken sunucuya yeniden sorulmaz, aynı yanıt kullanılır. Sunucu aynı isteğe ikinci kez başka yanıt verebildiği için (#72) bit bit aynılık buna dayanır; `MINDEX_LLM_RESPONSE_CACHE=false` iken gün ortasında kesilen koşu kesintisiz koşudan ayrışabilir.

| Ne oldu | Deneyin durumu | Ne yapılır |
|---|---|---|
| Terminal kapandı, bilgisayar yeniden başladı, Ctrl+C | `queued` / `running` kalır | Aynı komutu yeniden çalıştırın: `mindex study start <id>` |
| LLM ya da embedding sunucusu kapandı / zaman aşımına uğradı | `failed`; komut nedeni yazıp durur | Sunucuyu yeniden başlatın, sonra `mindex study start <id>` |
| Başka bir hata (`failed`) | `failed`; neden `study start` çıktısında ve deneyin `config.error` alanında | Nedeni giderin, aynı komutla sürdürün |

`study start` tamamlanan koşulara dokunmaz, başarısız ve yarım kalanları son checkpoint'lerinden sürdürür. Aynı komutu iki kez çalıştırmak zararsızdır.

Önemli ayrım: LLM **geçersiz yanıt** verirse (3 denemede de) ajan o gün pozisyonunu korur ve koşu sürer; LLM'e **ulaşılamazsa** koşu durur. İkincisi bilerek böyledir: kesinti günleri "pozisyon korundu" diye kaydedilseydi sonuçlar kesintiye bağlı olurdu ([Akış 2](03-flows.md#akış-2--llm-ajan-karar-döngüsü-nf2-nf3)).

Tek bir deney de arayüzden kurulup başlatılabilir ([bölüm 8](#8-arayüz-sayfaları), "Yeni deney"); bunun için `mindex serve` açık olmalıdır.

## 8. Arayüz sayfaları

Giriş yaptıktan sonra sol menüde "Tüm deneyler", "Yeni deney" (yalnızca araştırmacı) ve "Çalışmalar" bulunur; altında taslak olmayan son deneylerin kısayolları, en altta hesap bağlantısı ve "Çıkış yap" vardır. Menünün altındaki etiket hangi modda olduğunuzu söyler: "Sahte API (MSW)" ya da "Kâğıt üzerinde işlem".

| Sayfa | Adres | Ne gösterir |
|---|---|---|
| Tanıtım | `/` | Projenin kısa anlatımı ve koşul tablosu. Buradaki sonuç kartları prototipin sahte verisidir, ölçüm değildir |
| Giriş | `/login` | E-posta ve parola. Kayıt formu yoktur; hesap `create-user` ile açılır. Demo hesap düğmeleri yalnızca sahte API modunda görünür |
| Deneyler | `/experiments` | Öne çıkan tamamlanmış deneyin özeti ve portföy grafiği; duruma göre süzülebilen deney listesi. Satırda: "Başlat" (taslak) ya da "Yeniden başlat" (başarısız) düğmesi (araştırmacı), "Rapor" bağlantısı ve YAML indirme simgesi |
| Yeni deney | `/experiments/new` | Tek deney formu: ad, mod (replay / canlı), koşul, tarihler, varlıklar, ajanlar, seed, komisyon, kayma. Dönem test penceresiyle çakışırsa uyarır; kullanılamayan ajanları (modelsiz PPO) nedeniyle işaretler. Yalnızca araştırmacı |
| Canlı borsa | `/experiments/<id>/live` | Varlık sekmeleri, mum grafiği ve üzerinde işlem işaretleri, rejim etiketi, "Son işlemler", "Lider tablosu" (satırlar ajan sayfasına gider). Oynat / duraklat, başa sar, 1× / 5× / 20× / 50× hız ve gün kaydırıcısı yalnızca **ekrandaki gösterimi** oynatır; koşuyu durdurmaz ya da hızlandırmaz. Canlı deneylerde akış durumu ve "Canlı deneyi durdur" düğmesi de burada |
| Ajan detayı | `/experiments/<id>/agents/<ajan>` | Portföy değeri, toplam getiri, Sharpe, maksimum düşüş ve portföy geçmişi. LLM ajanlarında "Kararlar ve gerekçeleri": her karar açılınca JSON'u, kullanılan anılar ve okunan forum mesajları; "pozisyon korundu" ve "N. deneme" rozetleri. Ayrıca hafıza ve güven skorları |
| Forum ve hafıza | `/experiments/<id>/forum` | "Forum" sekmesi: mesaj akışı (rejime, gönderene, metne göre süzme; filtrenin işaretlediği mesajlar), güven matrisi ve güvenin zamanla değişimi. "Hafıza tarayıcı" sekmesi: derslerde hibrit arama (anlam + tam metin, en ilgili 20 ders; embedding sunucusu kapalıysa yalnızca metin eşleşmesi, ekranda belirtilir) ve her dersin karşı-olgusal tablosu. Forum yalnızca C2 ve C3'te, hafıza C0 dışında doludur |
| Rapor | `/experiments/<id>/report` | En iyi LLM ajanı, al-ve-tut'a göre Sharpe ve MDD azalması, LLM sürü korelasyonu, ajan metrikleri tablosu, portföy grafiği, başarısız karar denemeleri; deney bir çalışmaya aitse koşul karşılaştırması. "CSV" dosya indirir, "Yazdır / PDF kaydet" tarayıcının yazdırma penceresini açar |
| Çalışmalar | `/studies` | Çalışma listesi ve ilerleme ("x/y koşu tamamlandı"). Araştırmacı için "Yeni çalışma" formu: ad, seed sayısı ve varsayılan olarak işaretli smoke seçeneği; dönem ve ajanlar sabittir (doğrulama dönemi, CLI'daki varsayılan set) |
| Çalışma | `/studies/<id>` | Seed × koşul durum ızgarası (hücreler koşunun canlı ekranına gider), "Koşul karşılaştırması" ve "Koşul farkları" tabloları ("anlamlı" / "belirsiz" / "eksik"). Araştırmacı için "Başlat" / "Kalanları başlat" |
| Hesap | `/account` | Rol ve oturum bilgisi. Buradaki "MCP erişim anahtarı" satırı yer tutucudur ("Sahte" rozetli); gerçek token komut satırından üretilir ([bölüm 9](#9-mcp-misafir-ajanı)) |

Notlar:

- Forum, rapor ve ajan sayfaları taslak deneyde "Bu deney henüz başlatılmadı." der.
- Arayüzden başlatılan deneyleri ve çalışmaları `mindex serve` süreci koşar; sunucu kapalıysa hiçbir şey ilerlemez.
- Başarısız bir deneyin nedeni arayüzde gösterilmez; `mindex study status` çıktısına, `study start` çıktısına ya da sunucu günlüğüne bakın.

## 9. MCP misafir ajanı

Dış bir LLM ajanı arenaya MCP sunucusu üzerinden bağlanır. İki kullanım biçimi vardır: bellekte tutulan bağımsız bir replay oturumu (veritabanına yazmaz, sunucu kapanınca sıfırlanır) ve kayıtlı bir deneye katılım (aşağıda).

```bash
uv run mindex mcp token --agent mcp-guest      # token'ı yazdırır (varsayılan 7 gün; --days ile değişir)
uv run mindex mcp serve --agents mcp-guest     # http://127.0.0.1:8765/mcp, doğrulama dönemi
```

MCP istemcinizi `http://127.0.0.1:8765/mcp` adresine (streamable HTTP) `Authorization: Bearer <token>` başlığıyla bağlayın. Üç araç vardır: `get_market_data`, `get_portfolio`, `place_order`. Her gün için sıra: veriyi oku → portföyü oku → emir ver. Oturumdaki bütün ajanlar emrini verince gün ilerler.

- Birden çok ajan: `--agents ajan-a ajan-b`; her ajan için ayrı token üretin. Token yalnızca kendi portföyüne erişir.
- `--idle-timeout <saniye>`: günün ilk emrinden sonra bu süre içinde emir vermeyen ajan o gün pozisyonunu korur ve gün ilerler. Verilmezse herkes beklenir.
- `--split train` başka dönem seçer; `--split test` reddedilir.
- `--host` / `--port` değiştirilebilir, ama `MINDEX_JWT_SECRET` hâlâ `change-me` iken sunucu `127.0.0.1` dışına açılmayı reddeder. Token ve sunucu aynı anahtarı kullanmalıdır.

**Kayıtlı deneye katılım.** Ajan listesinde `mcp-guest` olan tek bir deney oluşturun, sonra:

```bash
uv run mindex mcp token --agent mcp-guest --experiment <deney-id>   # token yalnızca bu deneyde geçerlidir
uv run mindex mcp serve --experiment <deney-id>                     # --split, --agents, --idle-timeout kullanılmaz
```

Deneyi başlatınca koşucu her gün misafirin o güne verdiği emri en çok `MINDEX_MCP_ORDER_TIMEOUT_SECONDS` (varsayılan 60) saniye bekler; emir gelmezse misafir pozisyonunu korur ve karar `held_position` olarak kaydedilir. Emirler diğer ajanlarla aynı portföy kurallarından geçer, kararlar ve işlemler veritabanına yazılır. Koşucu beklerken kuyruktaki diğer deneyler de bekler. Çalışmalara (study) MCP misafiri eklenemez: emirler gerçek zamana bağlı olduğu için koşul karşılaştırması tekrarlanabilir olmaz.

Ayrıntı ve yetkilendirme kuralları: [MCP sunucusu](02-architecture.md#mcp-sunucusu-f9-nf3).

## 10. Canlı mod

Canlı mod, Binance'in herkese açık günlük mum akışıyla **sanal** portföyde işlem yapar; gerçek emir ve API anahtarı yoktur.

1. `uv run mindex serve` çalışıyor, `llama-server` açık olmalı.
2. Arayüzde "Yeni deney" → Mod: "Canlı kâğıt üzerinde işlem". Bitiş tarihi yoktur; başlangıç 1 Ekim 2026 ya da sonrası olmalıdır (daha erken tarih anlık görüntülerin ve test penceresinin kapsamına girer, API 422 verir).
3. Deneyler listesinde "Başlat".
4. Canlı borsa ekranında akış durumu, açık mumlar ve anlık portföy değerleri görünür.

Bilinmesi gerekenler:

- Arena günde bir karar verir. `t` gününün kararı `t` kapandıktan sonra verilir, `t+1` açılışında dolar ve `t+1` kapanınca yazılır; yani ilk sonuç için en az bir günlük mumun kapanması beklenir ("Canlı deney ilk günün kapanmasını bekliyor.").
- Bağlantı koparsa 1–60 sn artan aralıklarla yeniden bağlanılır, kaçan mumlar REST'ten tamamlanır. 5 dakika bağlanılamazsa ekranda "Canlı veri yok" uyarısı çıkar; deney `running` kalır.
- LLM'e ulaşılamazsa canlı deney `failed` **olmaz**: o gün geri alınır ve dakikada bir yeniden denenir (replay'den farkı budur).
- `mindex serve` yeniden başlatılınca canlı deney devralınır, kapalıyken kapanan günler sırayla işlenir.
- Durdurmak: canlı ekranda "Canlı deneyi durdur" (araştırmacı). Durdurma kesindir; deney `completed` olur ve yeniden başlatılamaz.
- Fear & Greed ve funding oranı canlı akışta yoktur.

Ayrıntı: [Akış 3, uygulama durumu](03-flows.md#uygulama-durumu-ip7).

## 11. Sorun giderme

| Belirti | Neden | Çözüm |
|---|---|---|
| `uv: command not found` | `uv` PATH'te değil | `python -m uv ...` kullanın |
| Koşu `failed` oldu; nedeni `LLMUnavailableError` | `llama-server` kapalı, yanlış portta ya da yanıt zaman aşımını geçti | Sunucuyu başlatın, `MINDEX_LLM_BASE_URL`'i denetleyin, sonra `mindex study start <id>` (ya da arayüzde "Yeniden başlat"). Koşu checkpoint'ten sürer. Sunucu yavaşsa `MINDEX_LLM_TIMEOUT_SECONDS`'ı artırın |
| C0 koşuyor, C1 ve sonrası `failed`; nedeni `EmbeddingUnavailableError` | Embedding sunucusu (8081) kapalı ya da `--embedding` olmadan başlatılmış | İkinci `llama-server`'ı [bölüm 4](#4-yerel-llmi-başlatmak)'teki gibi başlatın, koşuyu sürdürün |
| `bench-llm` / `baseline --llm`: "LLM sunucusuna ulaşılamadı" | Aynı | Aynı |
| Kararlarda çok sayıda "pozisyon korundu" | Model geçersiz yanıt veriyor (sunucu ayakta) | `study status`'un `hata` sütunundan türüne bakın; `--jinja` ve doğru model dosyasıyla başlattığınızı denetleyin |
| Model dosyasını değiştirdim ama kararlar aynı; koşu olağandışı hızlı, `latency_ms` birkaç ms | Yanıtlar önbellekten geliyor: önbellek modeli yalnızca adıyla tanır | Model adını değiştirin (`--alias` ve `MINDEX_LLM_MODEL` birlikte) ya da önbelleği boşaltın: `TRUNCATE llm_responses;`. Gecikme ölçümü için `mindex bench-llm` kullanın (önbelleği kullanmaz) |
| `failed`: "run provenance changed since the run started" | Koşu yarıdayken rejim modeli, embedding modeli ya da forum filtresi sürümü değişti | Eski ayara dönüp sürdürün ya da çalışmayı yeniden oluşturun; yarım koşu başka ayarla sürdürülmez |
| Deney başlatılamıyor (422): PPO modeli yok | `MINDEX_PPO_MODEL_DIR` ayarlı değil | [Bölüm 5.2](#52-ppo-ajanı-isteğe-bağlı) ya da `ppo` ajanını çıkarın |
| Çalışma oluşturulamıyor (422): dış (MCP) ajan | `mcp-guest` çalışmalara eklenemez (tek deneylere katılabilir) | Ajanı çalışmadan çıkarın; MCP için [bölüm 9](#9-mcp-misafir-ajanı) |
| "the test split is sealed…" ya da dönem reddediliyor | Dönem 2026-04-01 → 2026-09-30 penceresine değiyor | Doğrulama dönemini kullanın ([bölüm 3](#3-veri-ve-mühürlü-test-dönemi)) |
| "… does not match the manifest checksum" | Parquet dosyası `manifest.json` ile uyuşmuyor | `mindex fetch-data` ile yeniden çekin; depodaki manifest'le karşılaştırın |
| `failed`: "the snapshot has no …" ya da Parquet dosyası bulunamıyor | Veri çekilmemiş ya da dönem / varlık anlık görüntüde yok | `mindex fetch-data`; dönemi denetleyin |
| `study create`: "araştırmacı kullanıcı yok" | `--owner` e-postası kayıtlı değil ya da izleyici | `mindex create-user --email … --role researcher` |
| `create-user`: "zaten kayıtlı" | E-posta kullanılıyor | Başka e-posta kullanın |
| Rejim modeli yüklenmiyor, "yeniden eğitin" | Eski sürüm (v2) artefakt | `mindex train-hmm` ile yeniden eğitin |
| Arayüz uydurma veri gösteriyor | Sahte API modu açık | `frontend/.env.development.local` içinde `VITE_USE_MOCKS=false`, `npm run dev`'i yeniden başlatın |
| Arayüzde "Sunucuya ulaşılamadı." | `mindex serve` kapalı | API'yi başlatın |
| Arayüzden başlatılan deney `queued` kalıyor | Koşucu `mindex serve` içindedir; sunucu kapalı ya da başka bir koşu sırada (kuyruk tek tek işler) | Sunucuyu açık tutun; sıradaki koşunun bitmesini bekleyin |
| `mcp serve`: "MINDEX_JWT_SECRET ayarlanmadan MCP sunucusu dışarıya açılamaz." | Geliştirme anahtarıyla `127.0.0.1` dışı adres | `.env` içinde gerçek bir `MINDEX_JWT_SECRET` belirleyin |
| MCP isteği 401 | Token süresi dolmuş, başka anahtarla imzalanmış ya da ajan oturumda yok | `mcp token` ile yeniden üretin; `--agents` listesini denetleyin |
| `uv run pytest` yerelde kapsam eşiğinin altında | Veritabanı yokken `db` işaretli testler atlanır | `docker compose up -d db` |

Komutların tam listesi: `uv run mindex --help` ve her alt komut için `--help`.

---

[← Belge dizini](README.md)
