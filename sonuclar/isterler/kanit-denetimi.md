# Mindex isterleri: kanıt denetimi (F1–F9, NF1–NF5)

- Denetlenen kod: `main` dalı, commit `47a9f9b` (2026-11-30). Yalnızca okuma yapıldı; test, sunucu ya da çalışma koşturulmadı.
- Kaynak: `isterler/issue-govdeleri.md` içindeki kabul kriterleri (#7–#20).
- Durumlar:
  - **MET**: kod bulundu ve onu kapsayan bir test bulundu.
  - **PARTIAL**: kod var ama test yok, ya da kriterin yalnızca bir kısmı karşılanıyor.
  - **NOT MET**: kodda karşılığı yok.
- Yollar depo köküne göredir. `be/` = `backend/src/mindex/`, `bt/` = `backend/tests/`, `fe/` = `frontend/src/`, `e2e/` = `frontend/e2e/`.
- Sınırlar: testlerin geçtiği bu denetimde çalıştırılarak doğrulanmadı (testler okundu). `gh` kurulu olmadığı için CI koşularının son durumu ve #72'nin metni görülemedi. Gerçek model isteyen testler (`@pytest.mark.model`) CI'da koşmaz (`backend/pyproject.toml:119`, `-m 'not model'`).

---

## #7 F1 Kimlik doğrulama

| Kriter | Durum | Kanıt (dosya:satır) | Test |
|---|---|---|---|
| `POST /auth/register`, `POST /auth/login` JWT döner | MET | `be/api/routers/auth.py:45-77` (register), `:80-113` (login); JWT HS256 `be/api/security.py:58-68` | `bt/test_auth.py:144` `test_register_creates_a_viewer_and_logs_in`, `:41` `test_token_roundtrip`, `:199` `test_login_failures_look_the_same` |
| Parolalar Argon2id ile özetlenir | MET | `be/api/security.py:19-26` (argon2-cffi `PasswordHasher`) | `bt/test_auth.py:32` `test_passwords_are_hashed_with_argon2id` (`$argon2id$` öneki), `:144` (veritabanı satırı) |
| `viewer` deney oluşturma uçlarında 403 alır | MET | `be/api/deps.py:53-67` (`require_role`, `Researcher`); `be/api/routers/experiments.py:235-239` | `bt/test_experiments.py:621` `test_viewer_reads_but_cannot_write`, `bt/test_auth.py:265`, `bt/test_study.py:149` |
| Prototipte giriş ekranı ve rol yönlendirmesi | MET | `fe/pages/LoginPage.tsx`, `fe/auth/guards.tsx:8-9` | `fe/pages/screens.test.tsx:20-76`, `e2e/auth.spec.ts:5-34`, `e2e/roles.spec.ts:5` |

**Karar: kapatılabilir.**

---

## #8 F2 Deney yönetimi

| Kriter | Durum | Kanıt | Test |
|---|---|---|---|
| Deney CRUD uçları ve form doğrulaması | MET | `be/api/routers/experiments.py:229-332` (list, create, get, patch, delete), `:91-115` (`check_config`); form `fe/pages/NewExperimentPage.tsx`, `fe/lib/schemas.ts:24` | `bt/test_experiments.py:138, 154, 199, 313, 340, 358`; `fe/pages/screens.test.tsx:79`; `fe/lib/schemas.test.ts:17` |
| Yapılandırma YAML olarak indirilebilir ve geri yüklenebilir | PARTIAL | Dışa aktarım `experiments.py:399-433`, içe aktarım `:254-272, 470-503`; arayüzde indirme `fe/pages/ExperimentsPage.tsx:71-72, 235` | API: `bt/test_experiments.py:375` `test_yaml_round_trip`, `:585`; indirme: `e2e/experiments.spec.ts:66`. **Arayüzde YAML yükleme yok**: `postYaml` yalnızca `fe/api/client.test.ts:88` ve mock testlerinde çağrılıyor, hiçbir sayfada dosya girişi yok. |
| Test penceresiyle çakışan dönem için uyarı | MET | Sunucu 422 ile reddeder: `experiments.py:77-79, 109-115`; formda uyarı `fe/lib/schemas.ts:5, 52`, `NewExperimentPage.tsx:140, 238` (pencere 2026-04-01 – 2026-09-30) | `bt/test_experiments.py:279, 290, 302`; `fe/pages/screens.test.tsx:107`; `fe/lib/schemas.test.ts:43` |

**Karar: açık kalmalı: YAML geri yükleme yalnızca API'de var, arayüzde yok.**

---

## #9 F3 Replay simülasyonu

| Kriter | Durum | Kanıt | Test |
|---|---|---|---|
| 1×–50× hız ayarı, duraklatma/devam | PARTIAL | `fe/pages/LivePage.tsx:123` `SPEEDS = [1, 5, 20]` (en çok **20×**, 50× yok); oynat/duraklat `:386-401`. Bu, kaydedilmiş zaman çizelgesinin tarayıcıda oynatılmasıdır; sunucudaki koşu tam hızda gider ve duraklatılamaz: `be/services/runner.py:110` ("nothing pauses a run until a pause endpoint exists") | `fe/pages/screens.test.tsx:142` (20× oynatma); `bt/test_runner.py:999` `test_paused_is_not_startable_until_pause_exists` (duraklatmanın olmadığını belgeler) |
| Aynı seed + aynı LLM önbelleği ile birebir aynı sonuç (regresyon testi) | PARTIAL | **Kodda LLM yanıt önbelleği yok** (`cache` araması: yalnızca `be/services/study.py:278` karşılaştırma önbelleği). Tekrarlanabilirlik `temperature: 0.0` + `seed` ile isteniyor: `be/agents/llm.py:178-179`, `runner.py:416-421` | `bt/test_runner.py:331` `test_resume_after_interruption_is_bit_for_bit`, `:1340`, `bt/test_forum_runner.py:386`, `bt/test_sim.py:177`. Hepsi **sahte modelle** (`FakeChat`, `bt/test_runner.py:94`: yanıt prompt'tan türetilir) ve "kesintisiz koşu = devam ettirilen koşu" eşitliğini sınar. Aynı seed ile iki gerçek-model koşusunu karşılaştıran test yok; #72'nin bildirdiği sapmayı yakalayacak bir şey yok. `fe/mocks/simulation.test.ts:9` yalnızca mock simülasyonu sınar. |
| t kapanışında karar, t+1 açılışında %0,1 komisyon + 5 bp kayma | MET | `be/sim/engine.py:18-19` (`DEFAULT_COMMISSION = 0.001`, `DEFAULT_SLIPPAGE_BPS = 5.0`), `:70-119` | `bt/test_sim.py:52` `test_buy_applies_slippage_and_commission`, `:113` `test_decide_at_close_execute_next_open` |

**Karar: açık kalmalı: hız 20× ile sınırlı ve sunucuda duraklatma yok; LLM yanıt önbelleği yok ve determinizm yalnızca sahte modelle sınanıyor (#72).**

---

## #10 F4 Canlı paper-trading

| Kriter | Durum | Kanıt | Test |
|---|---|---|---|
| Binance WS akışıyla sanal portföy değerlenir; gerçek hesap bağlantısı yok | PARTIAL | Akış `be/data/stream.py:32, 90-92` (yalnızca herkese açık kline akışı, API anahtarı yok); değerleme `be/services/live.py:361-392`; yalnızca kapanmış mum karar görür `:319-331` | `bt/test_live.py:766` `test_ticks_carry_live_prices_and_equity_at_most_four_a_second`, `:275`, `:311`. Hepsi sahte akışla (`Feed`, `FakeSocket`). Gerçek bağlantı (`stream.py:249-264` `websocket_connector`, `live.py:125-139` `binance_streams`) hiçbir testte çalışmıyor; **gerçek Binance akışına karşı uçtan uca koşu yok**. |
| Üstel geri çekilmeyle yeniden bağlanma, REST ile boşluk doldurma | MET | Geri çekilme 1, 2, 4 … 60 sn + jitter `stream.py:33-34, 154-158`; boşluk doldurma `:225-246`; REST uyarlayıcı `live.py:112-122` | `bt/test_stream.py:208, 230, 243, 322, 340, 349, 366`; `bt/test_live.py:468, 523, 539` (sahte ağla) |
| 5 dk bağlantısızlıkta `degraded` durumu ve UI uyarısı | MET | `stream.py:36` `DEGRADED_SECONDS = 300.0`, `:212-218`; durum yayını `live.py:305-317`; arayüz `fe/pages/LivePage.tsx:49, 71` (`role="alert"`) | `bt/test_stream.py:257`, `bt/test_live.py:503`; `fe/pages/live.test.tsx:137`; `e2e/live.spec.ts:7` |

**Karar: açık kalmalı: canlı mod gerçek Binance akışına karşı hiç uçtan uca koşturulmadı; gerçek bağlayıcı testsiz.**

---

## #11 F5 Canlı borsa ekranı

| Kriter | Durum | Kanıt | Test |
|---|---|---|---|
| Lightweight Charts v5 mum grafiği üzerinde ajan al/sat işaretleri | PARTIAL | `frontend/package.json:26` (`lightweight-charts ^5.2.1`); `fe/components/charts/charts.tsx:104-111` (`CandlestickSeries`, `createSeriesMarkers`), `:126-134`; işaretler `fe/pages/LivePage.tsx:194-200` | Grafik kutusunun varlığı: `fe/pages/screens.test.tsx:118`, `e2e/experiments.spec.ts:24`. İşlem verisi: `bt/test_runner.py:714`. **Al/sat işaretlerinin çizildiğini doğrulayan test yok** (testlerde `marker` geçmiyor; canvas içeriği denetlenmiyor). |
| Anlık lider tablosu ve portföy değerleri | MET | `LivePage.tsx:192, 201-205, 525-530`; sunucu `live.py:368-373` | `fe/pages/screens.test.tsx:118`, `fe/pages/live.test.tsx:137`, `e2e/experiments.spec.ts:24`, `bt/test_live.py:766` |
| Prototipte mock veriyle oynatma (P2), P7'de gerçek WS | MET | Mock: `fe/mocks/simulation.ts`, `fe/mocks/handlers.ts`; gerçek WS: `be/api/routers/live.py:62-106`, `fe/lib/live-feed.ts` | `fe/pages/screens.test.tsx:142`; `bt/test_live.py:813, 842, 877`; `fe/pages/live.test.tsx:86-173`. Not: tarayıcı ↔ gerçek backend WS birlikte hiçbir testte koşmuyor (e2e MSW ile), gecikme ölçümü NF1'de. |

**Karar: açık kalmalı: al/sat işaretleri testsiz.**

---

## #12 F6 Ajan detayı

| Kriter | Durum | Kanıt | Test |
|---|---|---|---|
| Portföy değeri grafiği | PARTIAL | `be/api/routers/results.py:290-293` (`equity`); `fe/pages/AgentPage.tsx:133` | Ajan sayfasındaki grafiği ya da `agent_detail` yanıtındaki `equity` alanını doğrulayan test yok (`bt/test_runner.py:743` `equity`'ye bakmıyor; `fe/pages/screens.test.tsx:184` yalnızca başlıkları arıyor). Aynı veri zaman çizelgesinde sınanıyor: `bt/test_runner.py:731`. |
| Her kararın gerekçesi, kullanılan anılar ve forum mesajları | MET | `results.py:234-297`; kayıt `be/services/runner.py:836-861`; arayüz `AgentPage.tsx:143-153, 303, 337-355` | `bt/test_runner.py:743` `test_agent_detail`, `:1340` (hatırlanan dersler), `bt/test_forum_runner.py:420` (`forumMessageIds`); `fe/pages/screens.test.tsx:184`; `e2e/experiments.spec.ts:24` |
| Ajanın diğerlerine verdiği güven skorları | MET | `results.py:295-296, 304-317`; `AgentPage.tsx:190-216` | `bt/test_forum_runner.py:420` `test_forum_endpoint_and_agent_trust` (`trustGiven`); `fe/pages/screens.test.tsx:184` |

**Karar: açık kalmalı: ajan portföy grafiği testsiz (küçük eksik).**

---

## #13 F7 Forum ve hafıza tarayıcı

| Kriter | Durum | Kanıt | Test |
|---|---|---|---|
| Ajan mesaj akışı, gönderen güven ağırlığı | MET | `results.py:434-471`; `fe/pages/ForumPage.tsx:120-124, 192-214` (gönderene duyulan ortalama güven), güven matrisi `:268-271` | `bt/test_forum_runner.py:420`; `fe/pages/real-api.test.tsx:307` (`güven 0,20`); `e2e/forum.spec.ts:10` |
| Dersleri rejime göre filtreleme ve metin arama | MET | `results.py:403-416`; `be/memory/store.py:213-229`; `ForumPage.tsx:344-374` | `bt/test_runner.py:813` `test_memories_and_forum`; `fe/pages/screens.test.tsx:232`; `e2e/forum.spec.ts:42` |
| P5'te hibrit (vektör + tam metin) arama | PARTIAL | Hibrit arama var ama **yalnızca ajanın karar öncesi hatırlamasında**: `store.py:162-211` (pgvector kosinüs + `ts_rank`, RRF `:54-116`). Tarayıcıdaki arama düz alt dizgi eşleşmesi: `store.py:225-227` (`ILIKE`), embedding kullanmıyor (`:220-221`). | Hibrit arama: `bt/test_memory_store.py:96, 158`, `bt/test_memory.py:48-128`. Tarayıcı araması: `bt/test_runner.py:813` (alt dizgi). |

**Karar: açık kalmalı: hafıza tarayıcısındaki arama hibrit değil (ILIKE); hibrit arama yalnızca ajan hatırlamasında.**

---

## #14 F8 Raporlama

| Kriter | Durum | Kanıt | Test |
|---|---|---|---|
| Metrikler `mindex.domain.metrics` ile hesaplanır (birim testli) | MET | `be/domain/metrics.py`; kullanım `results.py:320-387` | `bt/test_metrics.py:8-50`; `bt/test_runner.py:770` |
| Koşul (C0–C3) karşılaştırma grafikleri | MET | `be/services/study.py` (`compare`), `results.py:390-400`; `fe/components/condition-comparison.tsx`, `fe/pages/ReportPage.tsx:161`, `fe/pages/StudyPage.tsx` | `bt/test_study.py:200, 250, 409`; `fe/pages/screens.test.tsx:247`, `fe/pages/studies.test.tsx:74, 131`; `e2e/report.spec.ts:16`, `e2e/studies.spec.ts:9` |
| CSV ve PDF dışa aktarım | PARTIAL | CSV: `fe/lib/report.ts:12-30`, `ReportPage.tsx:58-66`. **PDF üretimi yok**: "PDF" düğmesi `window.print()` çağırır (`ReportPage.tsx:67-69`), yazdırma stilleri `fe/index.css:349`. Sunucuda PDF/CSV ucu yok. | CSV: `e2e/report.spec.ts:47`. PDF/yazdırma için test yok (`screens.test.tsx:252` yalnızca CSV düğmesini arar). CSV yalnızca ajan metriklerini içerir; koşul karşılaştırması ve sürü korelasyonu dosyada yok. |

**Karar: açık kalmalı: PDF yalnızca tarayıcının yazdırma penceresi, testsiz.**

---

## #15 F9 Ajan eklenti arayüzü ve MCP sunucusu

| Kriter | Durum | Kanıt | Test |
|---|---|---|---|
| Yerel ajanlar `BaseAgent` alt sınıfıyla eklenir | MET | `be/agents/base.py:17-35`; alt sınıflar `rule.py:12, 31, 54`, `llm.py:416`, `ppo.py:28`, `mcp/session.py:35` | `bt/test_agents.py:48-82, 139`; `bt/test_rl.py`, `bt/test_ppo_sb3.py` |
| MCP araçları: `get_market_data`, `get_portfolio`, `place_order` | MET | `be/mcp/server.py:68-141` | `bt/test_mcp.py:174` `test_exactly_the_three_tools_are_exposed`, `:242, 262, 279`, `:325` (CLI ile doğrulama dönemi replay'i) |
| Araçlar yalnızca çağıran ajanın portföyüne yetkili | MET | `be/mcp/server.py:43-50` (`caller_of`), `be/mcp/auth.py` | `bt/test_mcp.py:180, 187, 194`, `:85-111` |

**Karar: kapatılabilir** (üç kriter de karşılanıyor). Not: MCP sunucusu kendi bellek içi oturumunda çalışır; MCP konuk ajanları kayıtlı deneylere **katılamaz**: `be/services/runner.py:387-388` ("dış (MCP) ajanlar koşucuda henüz desteklenmiyor"), `fe/mocks/experiments.test.ts:247`. Bu, kabul kriterlerinde yazmıyor; ayrı bir iş olarak izlenmeli ya da issue o iş bitene kadar açık tutulmalı.

---

## #16 NF1 Performans

| Kriter | Durum | Kanıt | Test |
|---|---|---|---|
| Langfuse'ta karar çağrısı p95 < 10 sn | PARTIAL | Eşik kodda: `be/evaluation/budget.py:9` `P95_TARGET_SECONDS = 10.0`, `:37`. Ölçüm Langfuse'ta değil, yerel `mindex bench-llm` ile (`be/cli.py:141-198`): `reports/llm-benchmark.json` p95 = 5,26 sn (n = 30), `reports/llm-benchmark-decision-v2-lessons3.json` p95 = 5,30 sn (n = 30). Karar gecikmesi satır başına da tutuluyor (`runner.py:491, 847` `latency_ms`). | `bt/test_evaluation.py:21, 31, 55` (yüzdelik ve eşik hesabı). **Langfuse üzerinden p95 ölçümü yok**; 30 çağrılık yerel ölçüm forumlu `decision-v4` prompt'unu kapsamıyor. |
| k6 WebSocket testinde 50 eşzamanlı izleyici, tick→ekran p95 < 500 ms, hata < %1 | NOT MET | Depoda k6 betiği ya da başka bir yük testi yok. Yalnızca hız sınırı var: `live.py:62` `TICKS_PER_SECOND = 4`. | Yok. Gecikme hiç ölçülmedi (yük testi ayrıca yazılıyor: beklemede). |

**Karar: açık kalmalı: tick→ekran gecikmesi hiç ölçülmedi; karar p95'i Langfuse'ta değil yerel ölçümde.**

---

## #17 NF2 Güvenilirlik

| Kriter | Durum | Kanıt | Test |
|---|---|---|---|
| Karar JSON sözleşmesi + 2 yeniden deneme + pozisyonu koru | MET | `be/domain/decision.py:32-48, 103-115`; `be/config.py:41` (`llm_max_retries` ≤ 2); `be/agents/llm.py:508` | `bt/test_decision.py:21-102`; `bt/test_agents.py:155, 170`; `bt/test_config.py:18` |
| Simülasyon checkpoint'ten sürdürülebilir | MET | `be/services/runner.py:174-182, 668-690, 716-717, 800-802` | `bt/test_runner.py:331, 600, 888, 1340`; `bt/test_sim.py:177`; `bt/test_live.py:340` |
| Bozuk JSON, veri boşluğu, aşırı volatilite uç durum testleri | PARTIAL | — | Bozuk JSON: `bt/test_decision.py:40, 55, 96`. Veri boşluğu: `bt/test_sim.py:98`, `bt/test_data.py:159`, `bt/test_live.py:425`, `bt/test_stream.py:322-381`. **Aşırı volatilite için test bulunamadı** (testlerde ani çöküş/sıçrama senaryosu yok; `volatil` yalnızca rejim modeli testlerinde geçiyor). |

**Karar: açık kalmalı: aşırı volatilite uç durum testi yok.**

---

## #18 NF3 Güvenlik

| Kriter | Durum | Kanıt | Test |
|---|---|---|---|
| Gizli anahtarlar `.env`'de, `.env.example` repoda | MET | `be/config.py:15-20, 28, 59-69`; `.env.example`; `.gitignore:10-12` | `bt/test_config.py:8` (SecretStr sızmaz), `bt/test_auth.py:88-103` (yer tutucu anahtar geliştirme dışında reddedilir) |
| Argon2id parola özeti, giriş hız sınırlama | MET | `be/api/security.py:19-26`; `be/api/ratelimit.py:16-37`; `be/api/routers/auth.py:60-66, 93-102`; sınırlar `be/config.py:32-35` (hesap başına 5, istemci başına 20 giriş, 300 sn pencere) | `bt/test_auth.py:32`; `bt/test_security.py:46-69, 130, 149, 176, 186, 209` |
| Forum mesajları güvenilmeyen veri olarak işaretlenip filtrelenir | MET | `be/domain/forum.py:41` (`forum-filter-v3`), `:104, 158, 191`; işaretliler okunmaz `be/forum/store.py:78, 152`; prompt'ta "untrusted data" ve sınırlayıcılar `be/agents/llm.py:98, 337` | `bt/test_forum.py:98, 117, 342`; `bt/test_forum_adversarial.py:120, 143`; `bt/test_forum_runner.py:420` (işaretli mesaj hiçbir karara gitmez); `fe/pages/screens.test.tsx:195`. Not: bilinen kaçaklar `xfail` olarak belgeli (`bt/test_forum_adversarial.py:136`). |
| Trivy + gitleaks CI'da geçer | MET (yapılandırma) | `.github/workflows/ci.yml` `security` işi (Trivy `fs`, `CRITICAL,HIGH`, `exit-code: 1`; gitleaks); `.pre-commit-config.yaml` gitleaks | İşin kendisi denetimdir. **Son koşunun yeşil olduğu bu denetimde görülemedi** (`gh` yok); kapatmadan önce GitHub Actions'tan teyit edilmeli. |

**Karar: kapatılabilir** (CI'daki `security` işinin `main` üzerinde yeşil olduğu teyit edilerek).

---

## #19 NF4 Gözlemlenebilirlik

| Kriter | Durum | Kanıt | Test |
|---|---|---|---|
| structlog JSON log yapılandırması | MET | `be/logging_config.py:20-38`; `be/cli.py:645` (üretimde JSON) | `bt/test_config.py:25` `test_configure_logging_runs` (yalnızca hatasız çalıştığını sınar), `bt/test_telemetry.py:237` (`add_trace_ids`) |
| Her LLM çağrısının prompt, yanıt ve süresi Langfuse'ta | PARTIAL | `be/telemetry.py:56-79` (OTLP, `/api/public/otel/v1/traces`), `:123-127`; `be/agents/llm.py:457, 493-499`; embedding ve post-mortem izleri de var | `bt/test_telemetry.py:75, 118, 139, 170, 206` (bellek içi exporter: prompt, yanıt, süre, deneme), `:237` (**sahte** OTLP exporter: uç adresi ve Basic başlığı). **Gerçek bir Langfuse sunucusuna aktarım hiç doğrulanmadı**; `docker-compose.yml` içinde Langfuse servisi yok. |
| Her işlem gerekçesine kadar izlenebilir | MET | `be/services/runner.py:836-849` (karar: gerekçe, `trace_id`), `:866-879` (`TradeRow.decision_id`), `:852-863` (anılar, forum okumaları); `results.py:250` | `bt/test_runner.py:631` `test_trades_are_exactly_each_days_new_fills`, `:1367` `test_traced_run_links_decisions_to_traces_and_changes_nothing_else`, `:743`. Not: zaman çizelgesi API'sindeki işlem kaydında `decisionId` alanı yok (`results.py:201-210`); bağ veritabanında ve ajan + gün üzerinden kuruluyor. |

**Karar: açık kalmalı: Langfuse aktarımı gerçek sunucuya karşı doğrulanmadı.**

---

## #20 NF5 Tekrarlanabilirlik ve bakım

| Kriter | Durum | Kanıt | Test |
|---|---|---|---|
| `uv.lock`, pre-commit, GitHub Actions CI (Ruff, pyright, pytest, Trivy) | MET | `backend/uv.lock`; `.pre-commit-config.yaml`; `.github/workflows/ci.yml` (`uv sync --locked`, ruff, pyright, pytest, Trivy, gitleaks, Playwright) | CI işlerinin kendisi |
| Çekirdek modüllerde ≥ %70 test kapsamı CI'da zorunlu | MET | `backend/pyproject.toml:119` (`--cov=mindex --cov-fail-under=70`, tüm paket), CI `uv run pytest` | CI'daki pytest adımı eşiğin altında başarısız olur. Güncel kapsam yüzdesi bu denetimde ölçülmedi. |
| Docker Compose, model/prompt sürüm sabitleme, LLM yanıt önbelleği | PARTIAL | Compose: `docker-compose.yml` **yalnızca `db`** (pgvector, digest ile sabit); API, arayüz, llama-server, Redis, Langfuse servisi ve Dockerfile yok. Sürüm sabitleme var: `be/api/routers/experiments.py:219-220` (`model_version`, `prompt_version`), `be/services/runner.py:285-300, 394-408, 686-690`. **LLM yanıt önbelleği yok.** | Sürüm sabitleme: `bt/test_experiments.py:138, 400`, `bt/test_runner.py:497, 1490, 1516`. Önbellek: yok. |

**Karar: açık kalmalı: LLM yanıt önbelleği yok; Docker Compose yalnızca veritabanını kaldırıyor.**

---

## Özet

| # | İster | MET | PARTIAL | NOT MET | Karar |
|---|---|---|---|---|---|
| 7 | F1 Kimlik doğrulama | 4 | 0 | 0 | kapatılabilir |
| 8 | F2 Deney yönetimi | 2 | 1 | 0 | açık: arayüzde YAML geri yükleme yok |
| 9 | F3 Replay | 1 | 2 | 0 | açık: 20× ve sunucuda duraklatma yok; LLM önbelleği yok, determinizm sahte modelle |
| 10 | F4 Canlı paper-trading | 2 | 1 | 0 | açık: gerçek Binance ile uçtan uca koşu yok |
| 11 | F5 Canlı borsa ekranı | 2 | 1 | 0 | açık: al/sat işaretleri testsiz |
| 12 | F6 Ajan detayı | 2 | 1 | 0 | açık: ajan portföy grafiği testsiz |
| 13 | F7 Forum ve hafıza | 2 | 1 | 0 | açık: tarayıcı araması hibrit değil |
| 14 | F8 Raporlama | 2 | 1 | 0 | açık: PDF yalnızca `window.print()`, testsiz |
| 15 | F9 BaseAgent ve MCP | 3 | 0 | 0 | kapatılabilir (not: MCP konukları kayıtlı deneye katılamıyor) |
| 16 | NF1 Performans | 0 | 1 | 1 | açık: tick→ekran ölçülmedi; p95 Langfuse'ta değil |
| 17 | NF2 Güvenilirlik | 2 | 1 | 0 | açık: aşırı volatilite testi yok |
| 18 | NF3 Güvenlik | 4 | 0 | 0 | kapatılabilir (CI `security` işi yeşil teyidiyle) |
| 19 | NF4 Gözlemlenebilirlik | 2 | 1 | 0 | açık: gerçek Langfuse doğrulaması yok |
| 20 | NF5 Tekrarlanabilirlik | 2 | 1 | 0 | açık: LLM yanıt önbelleği yok; Compose yalnızca db |

Toplam 43 kriter: 30 MET, 12 PARTIAL, 1 NOT MET. Kapatılabilir: #7, #15, #18. Açık kalmalı: 11 issue.
