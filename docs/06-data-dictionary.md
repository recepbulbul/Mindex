# 6. Veri Sözlüğü

> **Bu belge ne anlatır?** Veritabanındaki her tablonun her alanını tek tek listeler: tipi, boş bırakılıp bırakılamayacağı, kısıtları ve ne anlama geldiği.
>
> **Neden önemli?** [ER diyagramı](05-er-diagram.md) tabloların nasıl bağlandığını gösterir; bu belge ise her alanın içinde ne olduğunu söyler. Kod yazarken, rapor okurken ya da bir değerin nereden geldiğini merak ederken başvurulacak yer burasıdır.
>
> **İlgili isterler:** [F1 #7](https://github.com/recepbulbul/Mindex/issues/7) · [F2 #8](https://github.com/recepbulbul/Mindex/issues/8) · [F6 #12](https://github.com/recepbulbul/Mindex/issues/12) · [F7 #13](https://github.com/recepbulbul/Mindex/issues/13) · [F8 #14](https://github.com/recepbulbul/Mindex/issues/14) · [NF2 #17](https://github.com/recepbulbul/Mindex/issues/17) · [NF3 #18](https://github.com/recepbulbul/Mindex/issues/18) · [NF4 #19](https://github.com/recepbulbul/Mindex/issues/19) · [NF5 #20](https://github.com/recepbulbul/Mindex/issues/20)
>
> **İş paketi:** İP2 · **Önceki belge:** [ER diyagramı](05-er-diagram.md) · **Sonraki belge:** [Teknoloji yığını](07-tech-stack.md) · Terimler için: [belge dizini ve sözlük](README.md#terimler-sözlüğü)

Tabloları oluşturan SQL komutları (DDL): [`db/schema.sql`](db/schema.sql). Tüm zaman damgaları UTC'dir (`timestamptz`); işlem günleri `date` olarak UTC 00:00 mum kapanışını ifade eder. Parasal değerler USDT (dolara sabitlenmiş kripto para) cinsindendir.

**Tabloları okuma:** "Boş?" sütununda **H** = Hayır (alan her zaman dolu olmalı), **E** = Evet (alan boş, yani `NULL` olabilir). Kısıt sütununda **PK** birincil anahtar, **FK → tablo** başka tabloya bağlantı, **UNIQUE** tekrar edemez anlamına gelir. FK'lerdeki **CASCADE** üst kayıt silinince bu kaydın da silineceğini, **RESTRICT** bağlı kayıt varken üst kaydın silinemeyeceğini, **SET NULL** üst kayıt silinince bu alanın boşaltılacağını söyler. Açıklamalardaki F/NF kodları alanın hangi isteri karşıladığını gösterir ([isterler listesi](README.md#isterler)).

## users
| Alan | Tip | Boş? | Kısıt / varsayılan | Açıklama |
|---|---|:-:|---|---|
| id | uuid | H | PK, `gen_random_uuid()` | Kullanıcı kimliği |
| email | citext | H | UNIQUE | Büyük/küçük harf duyarsız e-posta |
| password_hash | text | H | | Argon2id özeti (NF3); düz parola hiçbir yerde saklanmaz |
| role | user_role | H | `viewer` | `researcher` deney kurar, `viewer` yalnızca izler (F1) |
| created_at | timestamptz | H | `now()` | Kayıt zamanı |

## assets
| Alan | Tip | Boş? | Kısıt | Açıklama |
|---|---|:-:|---|---|
| symbol | text | H | PK, `^[A-Z]{2,10}$` | BTC, ETH, SOL, BNB, XRP |
| quote | text | H | `USDT` | Karşı para birimi |

## prices

> İP7'de migration'a alındı (`0007`). Yalnızca canlı modun Binance akışından gelen **kapanmış** günlük mumlarını tutar; anlık görüntülerin kapsadığı günler (30 Eylül 2026 ve öncesi, mühürlü test penceresi dahil) uygulama tarafından reddedilir. Replay deneyleri Parquet anlık görüntülerinden okumaya devam eder ([08](08-data-pipeline-baseline.md)). `fear_greed` ve `funding_rate` canlı akışta olmadığı için şimdilik boştur.

| Alan | Tip | Boş? | Kısıt | Açıklama |
|---|---|:-:|---|---|
| asset | text | H | PK, FK → assets | Varlık |
| day | date | H | PK | Mum günü (UTC) |
| open / high / low / close | numeric(20,8) | H | > 0, low ≤ open,close ≤ high | Günlük OHLC |
| volume | numeric(28,8) | H | ≥ 0 | Baz varlık cinsinden hacim |
| fear_greed | smallint | E | 0–100 | Crypto Fear & Greed endeksi |
| funding_rate | numeric(12,8) | E | | Perpetual funding oranı (yalnızca gözlem özelliği) |

## studies
| Alan | Tip | Boş? | Kısıt / varsayılan | Açıklama |
|---|---|:-:|---|---|
| id | uuid | H | PK | |
| owner_id | uuid | H | FK → users, RESTRICT | Çalışmayı kuran araştırmacı |
| name | text | H | 3–80 karakter | |
| config | jsonb | H | | `StudyCreate`: dönem, varlıklar, ajanlar, seed'ler, `smoke`, maliyetler |
| created_at | timestamptz | H | now() | |

## experiments
| Alan | Tip | Boş? | Kısıt / varsayılan | Açıklama |
|---|---|:-:|---|---|
| id | uuid | H | PK | |
| owner_id | uuid | H | FK → users, RESTRICT | Deneyi kuran araştırmacı |
| study_id | uuid | E | FK → studies, SET NULL | Deneyin ait olduğu çalışma (koşul × seed grubu) |
| name | text | H | 3–120 karakter | |
| mode | experiment_mode | H | `replay` \| `live` | Geçmiş veri tekrarı veya canlı paper-trading |
| condition | experiment_condition | H | C0, C1, C1_NO_REGIME, C2, C3 | Ablasyon koşulu |
| status | experiment_status | H | `draft` | draft → queued → running → completed / failed; `failed` yeniden başlatılınca yine `queued`. `paused` enum'da vardır ama henüz hiçbir uç deneyi bu duruma geçirmez |
| start_date / end_date | date | H / E | end > start | Canlı modda `end_date` boş olabilir |
| assets | text[] | H | ≥ 1 eleman | Deneydeki varlık evreni |
| seed | integer | H | | Tüm rastgelelik kaynakları bu seed'den türetilir (F3) |
| commission_rate | numeric(6,5) | H | 0.001, 0–0.01 | İşlem başına komisyon oranı |
| slippage_bps | numeric(6,2) | H | 5, 0–100 | Kayma (baz puan) |
| config | jsonb | H | | Tam yapılandırma; YAML dışa aktarımının kaynağı (F2) |
| model_version | text | H | | Örn. `qwen3.5-9b-q4_k_m@sha256:…` (NF5) |
| prompt_version | text | H | | Örn. `decision-v4` (NF5) |
| last_checkpoint_day | date | E | | Kaldığı yerden sürdürme noktası (NF2) |
| checkpoint | jsonb | E | | O günkü simülatör durumu (`SimState`); koşu aynı sonuçla sürer (NF2) |
| created_at | timestamptz | H | `now()` | |

## agents
| Alan | Tip | Boş? | Kısıt | Açıklama |
|---|---|:-:|---|---|
| id | uuid | H | PK | |
| slug | text | H | UNIQUE | API ve ajan kodunun kullandığı sabit kimlik, örn. `buy-hold-btc` |
| name | text | H | UNIQUE | Görünen ad, örn. `BTC al-ve-tut` |
| kind | agent_kind | H | rule \| rl \| llm \| external | `external` = MCP ile katılan dış ajan (F9) |
| persona | text | E | | LLM ajanının kişilik tanımı (momentum, ortalamaya dönüş, duyarlılık, riskten kaçınan) |
| params | jsonb | H | `{}` | Ajan hiperparametreleri (örn. MA pencereleri) |

## experiment_agents
| Alan | Tip | Boş? | Kısıt | Açıklama |
|---|---|:-:|---|---|
| id | uuid | H | PK | Deney içindeki ajan örneği; hafıza, karar ve güven buna bağlanır |
| experiment_id | uuid | H | FK, CASCADE | |
| agent_id | uuid | H | FK, RESTRICT | |
| initial_cash | numeric(20,2) | H | 10000, > 0 | Başlangıç sanal bakiyesi |

## decisions
| Alan | Tip | Boş? | Kısıt | Açıklama |
|---|---|:-:|---|---|
| id | uuid | H | PK | |
| experiment_agent_id | uuid | H | FK; (ajan, gün) UNIQUE | |
| day | date | H | | Kararın verildiği gün `t` (yürütme `t+1` açılışı) |
| target_weights | jsonb | H | Σ ≤ 1, her biri 0–1 | Hedef portföy ağırlıkları; kalan nakit |
| confidence | numeric(4,3) | E | 0–1 | LLM'in beyan ettiği güven |
| rationale | text | E | | Karar gerekçesi (F6, açıklanabilirlik) |
| regime | market_regime | E | bull \| bear \| sideways | HMM'in o günkü rejim etiketi |
| attempts | smallint | H | 1–3 | Kaç denemede geçerli JSON alındı |
| held_position | boolean | H | false | Tüm denemeler başarısız → pozisyon korundu (NF2) |
| failures | jsonb | H | `[]`; dizi | Başarısız her denemenin nedeni, deneme sırasıyla (NF2): `invalid_json` (yanıt JSON değil ya da yarıda kesilmiş), `schema_violation` (JSON karar şemasına uymuyor), `portfolio_violation` (şemaya uyuyor ama ağırlık toplamı > 1 ya da aynı varlık iki kez). İlk denemede geçerli kararda boş; yeniden denemeyle geçerli kararda `attempts − 1`, pozisyon korunduysa `attempts` eleman. LLM sunucusuna erişilememesi ya da zaman aşımı burada yer almaz: deneme sayılmaz, koşu durur ve checkpoint'ten sürer. 0005 göçünden önce yazılan satırlarda boştur |
| latency_ms | integer | E | ≥ 0 | Karar çağrısı süresi (NF1 p95 hedefi). Yanıt [önbellekten](#llm_responses) geldiyse model gecikmesi değil arama süresidir; gecikme istatistikleri bu kararları dışarıda bırakmalıdır |
| trace_id | text | E | | Kararın OpenTelemetry/Langfuse iz kimliği, 32 onaltılık hane (NF4); izleme kapalıyken ve LLM çağırmayan ajanlarda boş |

## trades
| Alan | Tip | Boş? | Kısıt | Açıklama |
|---|---|:-:|---|---|
| id | uuid | H | PK | |
| decision_id | uuid | H | FK | İşlemi doğuran karar (her işlem gerekçesine kadar izlenebilir) |
| asset | text | H | FK → assets | |
| side | trade_side | H | buy \| sell | |
| quantity | numeric(28,10) | H | > 0 | |
| price | numeric(20,8) | H | > 0 | Kayma dahil gerçekleşen fiyat |
| fee | numeric(20,8) | H | ≥ 0 | Ödenen komisyon (USDT) |
| executed_at | timestamptz | H | | `t+1` açılışı |

## portfolio_snapshots
| Alan | Tip | Boş? | Kısıt | Açıklama |
|---|---|:-:|---|---|
| experiment_agent_id, day | uuid, date | H | PK | Günlük checkpoint |
| equity | numeric(20,2) | H | ≥ 0 | Toplam portföy değeri |
| cash | numeric(20,2) | H | ≥ 0 | |
| holdings | jsonb | H | | `{"BTC": 0.12, …}` adet cinsinden |

## guest_orders
MCP misafir ajanının kayıtlı bir deneyde verdiği emirler (F9). `place_order` yazar, koşucu o günün kararını verirken okur ([ayrıntı](02-architecture.md#mcp-sunucusu-f9-nf3)).

| Alan | Tip | Boş? | Kısıt | Açıklama |
|---|---|:-:|---|---|
| experiment_agent_id, day | uuid, date | H | PK; FK, CASCADE | Emrin ajanı ve karar günü; aynı gün yeni emir eskisinin yerine geçer |
| decision | jsonb | H | | Doğrulanmış `Decision`: `allocations`, `confidence`, `rationale` |
| created_at | timestamptz | H | varsayılan `now()` | Emrin (son) verildiği an |

## llm_responses
LLM yanıt önbelleği (F3, NF5). Koşucu, daha önce yanıtlanmış bir isteği sunucuya yeniden sormak yerine buradan okur; satır, yanıt gelir gelmez günün işleminden ayrı commit edilir ([ayrıntı](04-ai-pipeline.md#llm-yanıt-önbelleği-f3-nf5)). Hiçbir tabloya bağlı değildir; `MINDEX_LLM_RESPONSE_CACHE=false` iken okunmaz ve yazılmaz.

| Alan | Tip | Boş? | Kısıt | Açıklama |
|---|---|:-:|---|---|
| key | text | H | PK | İstek gövdesinin (`model`, `messages`, `temperature`, `seed`, şema, `chat_template_kwargs`) kanonik JSON'unun SHA-256 özeti, 64 hex karakter |
| model | text | H | | İstekteki model adı (`experiments.model_version`); anahtarın içindedir, burada yalnızca okunabilirlik ve temizlik için durur |
| content | text | H | | Sunucunun yanıt metni, olduğu gibi (anonim varlık kodlarıyla; geçersiz ama verilmiş yanıt da saklanır) |
| prompt_tokens, completion_tokens | integer | E | | Sunucunun bildirdiği token sayıları; bildirmediyse boş |
| created_at | timestamptz | H | varsayılan `now()` | Yanıtın ilk alındığı an |

## memories
| Alan | Tip | Boş? | Kısıt | Açıklama |
|---|---|:-:|---|---|
| id | uuid | H | PK | |
| experiment_agent_id | uuid | H | FK | Hafıza sahibi (deney kapsamlı) |
| source_trade_id | uuid | E | FK, SET NULL | Post-mortemi tetikleyen kapanış işlemi |
| day | date | H | | Dersin öğrenildiği gün; karar günü geri çağırma yalnızca daha önceki dersleri döner (look-ahead yok) |
| lesson | text | H | 20–2000 karakter | Kabul edilmiş ders metni |
| counterfactual | jsonb | H | | `{"actual": -0.032, "skip": 0, "half": -0.016, "stop_loss": -0.011}`: giriş maliyetine oranla PnL (API: `Counterfactual`, `stopLoss`) |
| regime | market_regime | H | | Dersin öğrenildiği rejim |
| importance | numeric(3,2) | H | 0–1 | Geri çağırma ağırlığı |
| embedding | vector(1024) | H | HNSW cosine | Qwen3-Embedding-0.6B vektörü |
| lesson_tsv | tsvector | H | üretilmiş, GIN | Tam metin arama |
| created_at | timestamptz | H | | Güncellik skoru için |

## decision_memories / decision_forum_reads
| Alan | Tip | Açıklama |
|---|---|---|
| decision_id + memory_id | uuid, PK | Kararda hangi anıların kullanıldığı (F6) |
| score | numeric(6,5) | Hibrit sıralama skoru |
| decision_id + forum_message_id | uuid, PK | Kararda hangi forum mesajlarının okunduğu |
| weight | numeric(5,4) | O anki gönderen ağırlığı `w`: C3'te okuyanın Beta güveni, C2'de herkese 0,5 |

## forum_messages
| Alan | Tip | Boş? | Kısıt | Açıklama |
|---|---|:-:|---|---|
| id | uuid | H | PK | |
| experiment_id | uuid | H | FK | |
| sender_id | uuid | H | FK → experiment_agents | |
| day | date | H | | |
| content | text | H | ≤ 1000 karakter | Güvenilmeyen veri olarak işlenir (LLM01); temizlenmiş, anonim (`ASSET_x`), ≤ 280 karakter saklanır |
| asset | text | E | FK | Tavsiyenin ilgili olduğu varlık |
| stance | forum_stance | H | | Doğrulama için yön |
| flagged | boolean | H | false | Talimat/injection kalıbı tespit edildi |
| verified | boolean | E | | Ufuk (5 gün) sonunda tavsiye tuttu mu; NULL = henüz değil ya da nötr duruş |
| verified_on | date | E | | Hükmün verildiği gün (gönderim günü + 5); güven geçmişi bundan yeniden kurulur |

## trust_scores
| Alan | Tip | Boş? | Kısıt | Açıklama |
|---|---|:-:|---|---|
| truster_id, trustee_id | uuid | H | PK, truster ≠ trustee | Güvenen → güvenilen |
| confirmed | integer | H | ≥ 0 | `a`: doğrulanan tavsiye sayısı |
| refuted | integer | H | ≥ 0 | `b`: çürüyen tavsiye sayısı |
| score | numeric(5,4) | H | üretilmiş | `(a+1)/(a+b+2)`; başlangıç 0,5 |
| updated_at | timestamptz | H | | |

## Enum değerleri

| Enum | Değerler |
|---|---|
| user_role | researcher, viewer |
| experiment_mode | replay, live |
| experiment_condition | C0 (hafızasız), C1 (kişisel hafıza), C1_NO_REGIME, C2 (düz forum), C3 (güven ağırlıklı forum) |
| experiment_status | draft, queued, running, paused, completed, failed |
| agent_kind | rule, rl, llm, external |
| market_regime | bull, bear, sideways |
| trade_side | buy, sell |
| forum_stance | bullish, bearish, neutral |

---

[← Belge dizini](README.md) · [← Önceki: ER diyagramı](05-er-diagram.md) · [Sonraki: Teknoloji yığını →](07-tech-stack.md)
