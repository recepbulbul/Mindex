# mindex (backend)

Python 3.12 paketi. Bağımlılıklar [uv](https://docs.astral.sh/uv/) ile kilitlenir (`uv.lock`).

```bash
uv sync                 # .venv oluşturur, kilitli bağımlılıkları kurar
uv run pytest           # testler + kapsam (>= %70)
uv run ruff check .     # lint
uv run ruff format .    # biçimlendirme
uv run pyright          # strict tip kontrolü

uv run mindex fetch-data            # Binance + Fear & Greed → ../data/snapshots
uv run mindex baseline [--llm]      # doğrulama döneminde baseline → ../reports
uv run mindex bench-llm --calls 30  # llama-server karar çağrısı gecikmesi
uv run mindex bench-llm --calls 30 --prompt decision-v2 --lessons 3  # C1 bağlamı: hafıza dersleriyle
uv run mindex train-hmm             # rejim HMM'i, yalnızca eğitim dönemi → ../models/regime-hmm.json (+ tanı raporu)
uv run mindex train-hmm --labeling trend-30 --out ../models/regime-hmm-trend-30.json  # başka etiketleme
uv run mindex regime-report --model ../models/regime-hmm.json  # etiket tanısı → ../reports/regime-report-<labeling>.{json,md}
uv sync --group eda                 # EDA notebook'u için jupyter, matplotlib, duckdb
uv sync --group rl                  # PPO eğitimi: stable-baselines3 + CPU torch (yalnızca eğitim makinesi / CI)
uv run mindex train-ppo --seed 0    # train'de eğit, validation'da seç → ../models/ppo/seed-0/

docker compose up -d db             # (kök dizinde) PostgreSQL 17 + pgvector, 127.0.0.1:5432
uv run alembic upgrade head         # şemayı kur / güncelle
uv run mindex serve --reload        # API + deney koşucusu: http://127.0.0.1:8000/api/docs
```

### Veritabanı ve testler

- Şema Alembic migration'larıyla yönetilir (`alembic/versions/`); referans DDL [`docs/db/schema.sql`](../docs/db/schema.sql). Model değişince: `uv run alembic revision --autogenerate -m "..."`, ardından üretilen dosyayı gözden geçirin.
- `@pytest.mark.db` testleri ayrı bir `mindex_test` veritabanında koşar (otomatik oluşturulur, her test kendi işleminde geri alınır). Veritabanı yoksa bu testler **atlanır**; CI'da `MINDEX_REQUIRE_DB=1` ile atlanmaz, başarısız olur.
- `tests/test_ppo_sb3.py` stable-baselines3 ister; `rl` grubu kurulu değilse (yerelde) **atlanır**, CI `--group rl` ile koşar.
- `@pytest.mark.model` testleri gerçek model ister (llama-server, embedding, eğitilmiş PPO); varsayılan koşuda yoktur, GPU'lu makinede `uv run pytest -m model --no-cov` ile çalıştırılır (kapsam eşiği yalnızca tam koşuda anlamlı).

### Kalıcı hafıza

`MemoryStore.search` ajanın kendi derslerini pgvector kosinüs benzerliği ve `lesson_tsv` tam metin eşleşmesiyle (`websearch_to_tsquery('simple', ...)`, kelimeler `or` ile) puanlar. İki sıralama RRF ile birleşir ve kosinüs benzerliğiyle çarpılır (ilgisiz ders bonuslarla tepeye çıkamasın diye); önem (`importance`) ve rejim eşleşmesi çarpan olarak eklenir. Rejim bonusu C1′ (`C1_NO_REGIME`) koşulunda `use_regime=False` ile kapanır. **Look-ahead:** yalnızca `day < as_of_day` olan dersler döner, yani aynı günün dersi dönmez. Hafıza tarayıcının araması (`/memories?q=`) aynı sıralamayı `MemoryStore.browse_search` ile kullanır (gün kesmesi yok, rejim filtredir); embedding sunucusu yanıt vermezse alt dize eşleşmesine düşer ve `X-Search-Mode: text` başlığıyla bildirir. Ayrıntı ve formül: [docs/04-ai-pipeline.md](../docs/04-ai-pipeline.md#kalıcı-hafıza). Gerçek embedding sunucusu `MINDEX_EMBEDDING_BASE_URL` (llama-server `--embedding`); sözleşme testi `uv run pytest -m model --no-cov`.

## Modüller

| Modül | İçerik |
|---|---|
| `mindex.config` | `.env` / ortam değişkenlerinden tipli ayarlar (`MINDEX_` öneki) |
| `mindex.logging_config` | structlog JSON log yapılandırması (NF4); etkin span'in `trace_id` / `span_id` değerlerini log satırına ekler |
| `mindex.telemetry` | LLM çağrılarının OpenTelemetry izleri ve Langfuse'a aktarımı (NF4); anahtarlar yoksa hiçbir şey yapmaz ([ayrıntı](../docs/02-architecture.md#gözlemlenebilirlik-nf4)) |
| `mindex.domain.decision` | LLM ajan kararı JSON sözleşmesi ve doğrulaması (NF2) |
| `mindex.domain.trust` | Beta itibar skoru `w = (a+1)/(a+b+2)` |
| `mindex.domain.metrics` | Sharpe, maksimum düşüş, sürü korelasyonu |
| `mindex.data` | ccxt + Fear & Greed kaynakları, Parquet anlık görüntüleri, zamansal ayrım ve mühürlü test seti (P3) |
| `mindex.sim` | `t` kapanışında karar, `t+1` açılışında komisyon + kaymayla yürütme; checkpoint (P3) |
| `mindex.agents` | `BaseAgent`, kural tabanlı ajanlar, llama.cpp ile ilk LLM ajanı (P3), eğitilmiş modelden `PPOAgent` (P4) |
| `mindex.rl` | Günlük Gymnasium ortamı (simülatörle aynı yürütme ve maliyet, look-ahead yok), PPO eğitimi, SHA-256 manifest (P4) |
| `mindex.regime` | Gauss HMM rejim modeli (boğa/ayı/yatay); filtrelenmiş olasılık, look-ahead yok (P4); seçilebilir etiketleme ve etiket tanısı (`report.py`) |
| `mindex.evaluation` | Koşu özeti, nicel hedef karşılaştırması, LLM gecikmesi ve hesap bütçesi (P3) |
| `mindex.db` | SQLAlchemy 2 modelleri ve oturum fabrikası (P4) |
| `mindex.memory` | Kalıcı hafıza: `Embedder` (llama-server `/v1/embeddings`, testte `HashEmbedder`), pgvector + tam metin hibrit arama; `recall`: bir ajanın kararı öncesi kendi derslerini getirir, C1/C1′ (P5) |
| `mindex.postmortem` | Kapanan pozisyon için karşı-olgusal PnL tablosu (gerçek / girmemek / yarım / zarar-kes) ve sayısal tutarlılık denetimli ders yazımı (`postmortem-v1`, P5) |
| `mindex.api` | FastAPI uygulaması, `{detail, fields}` hata zarfı, `/api/health` (P4); `/agents`, `/experiments` CRUD + YAML, sonuç uçları (P5) |
| `mindex.services.runner` | Süreç içi deney koşucusu: `JobQueue` + `InProcessQueue`, gün sonu checkpoint, yeniden başlatmada sürdürme (NF2) |
| `mindex.data.stream` | Binance herkese açık kline akışı: üstel geri çekilme + jitter ile yeniden bağlanma, bayat bağlantı tespiti, REST ile boşluk doldurma (F4) |
| `mindex.services.live` | Canlı paper-trading koşucusu: kapanan mumları `prices`'a yazar, koşucuyu ilerletir, anlık durumu `LiveHub` ile `/api/ws/experiments/:id` kanalına yayınlar (F4) |
| `mindex.mcp` | Dış ajanlar için MCP sunucusu (F9): `get_market_data`, `get_portfolio`, `place_order`; ajan başına token; bellekte sıra tabanlı oturum (`ArenaSession`) |
| `mindex.cli` | `mindex fetch-data | baseline | bench-llm | train-hmm | regime-report | train-ppo | create-user | serve | mcp serve | mcp token` |

Ayrıntılar: [docs/08-data-pipeline-baseline.md](../docs/08-data-pipeline-baseline.md). MCP sunucusu: [docs/02-architecture.md](../docs/02-architecture.md#mcp-sunucusu-f9-nf3).

## Deney koşucusu

`POST /api/experiments/:id/start` deneyi `queued` yapar; `mindex serve` içindeki tek iş parçacıklı kuyruk onu `Simulator.step` ile gün gün koşar. Her günün kararları, işlemleri, portföy anlık görüntüsü ve `experiments.checkpoint` tek işlemde yazılır; süreç yeniden başlarsa yarım kalan deneyler checkpoint'ten sürer ve sonuç kesintisiz koşuyla bit bit aynıdır (`tests/test_runner.py`). Hata olursa durum `failed` olur.

- Fiyatlar `MINDEX_SNAPSHOT_DIR` (varsayılan `data/snapshots`) Parquet anlık görüntüsünden okunur; dokunulan her bölme `ensure_readable`'dan geçer, test bölmesi okunmaz.
- LLM ajanları `MINDEX_LLM_BASE_URL` llama-server'ına deneyin `model_version` ve `seed` değeriyle bağlanır; testlerde sahte `ChatClient`.
- Henüz koşturulmayanlar (başlatmada 422): MCP misafir ajanı (MCP sunucusu ayrı bir oturumda çalışır, deneye katılım yok), eğitilmiş model yoksa PPO (`MINDEX_PPO_MODEL_DIR`), C0 dışı koşullarda LLM ajanları.
- Kuyruk süreç içidir: API'yi **tek süreçle** çalıştırın (birden fazla worker aynı deneyi sürdürmeye çalışır; canlı yayın da yalnızca koşucunun bulunduğu süreçteki tarayıcılara ulaşır); çok süreçli kuyruk ve yayın Redis Streams ile gelecek.
- **Canlı mod (F4):** `mode: live`, bitiş tarihi yok, başlangıç 1 Ekim 2026 ya da sonrası. Koşucu Binance'in herkese açık günlük kline akışını (`MINDEX_BINANCE_WS_URL`, API anahtarı yok, gerçek emir yok) izler; kapanan mumlar `prices` tablosuna yazılır, hiçbir anlık görüntü dosyası okunmaz. `t` gününün kararı yalnızca kapanmış mumlarla verilir, `t+1` açılışında dolar ve `t+1` kapanınca yazılır. Bağlantı koparsa 1–60 sn geri çekilmeyle yeniden bağlanır, kaçan mumları REST'ten tamamlar; LLM'e ulaşılamazsa gün geri alınır ve dakikada bir yeniden denenir. `POST /api/experiments/:id/stop` deneyi bitirir. Her canlı deney kendi iş parçacığında koşar; süreç yeniden başlayınca checkpoint'ten sürer. Ayrıntı ve hata dalları: [docs/03-flows.md](../docs/03-flows.md#uygulama-durumu-ip7).
- Rejim: `MINDEX_REGIME_MODEL_PATH` (`mindex train-hmm` çıktısı) yoksa her gün `sideways` yer tutucusudur. Etiketleme yöntemi (`labeling`) yalnızca artefakttan okunur, ayrı bir ayarı yoktur; deneyin `config`'ine `regime_source`, `regime_sha256` ve `regime_labeling` yazılır. Eski (v2) artefakt açık bir hatayla reddedilir: yeniden eğitin. Yöntemler ve tanı: [docs/04-ai-pipeline.md](../docs/04-ai-pipeline.md#rejim-modeli).
