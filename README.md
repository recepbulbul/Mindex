# Mindex — yerel çalışma ortamının arşivi (Aralık 2026)

Bu dal kod içermez. İP6 koşularının yapıldığı bilgisayarda duran ve `main`'e bilinçli olarak girmeyen dosyaların (`models/`, `data/`, veritabanı) **yedeğidir**; bilgisayar el değiştirmeden önce 3 Aralık 2026'da alındı. `main` ile birleştirilmez.

Kod: `main`. Sonuçların yorumu: `main`'de `reports/ip6-dogrulama/`, `docs/final-rapor.md` (PR #79), issue #54 ve #72.

## İçerik

| Klasör | Ne | Geri yükleme |
|---|---|---|
| `models/regime-hmm-trend-30.json` | Eğitilmiş HMM rejim modeli (`trend-30`, sha256 `51a5c697…`). Bütün C1/C2/C3 koşuları bununla yapıldı | Depoda `models/` altına kopyalayın; `MINDEX_REGIME_MODEL_PATH` ile gösterin |
| `models/ppo/seed-1/` | Eğitilmiş PPO ajanı (`model.zip`, `manifest.json`; 61 440. adımdaki model, doğrulama dönem sonu 6297) | `MINDEX_PPO_MODEL_DIR` ile gösterin; `uv sync --group rl` gerekir |
| `models/*.py`, `*.ps1`, `*.sh`, `*.sql` | Koşu ve test betikleri: `run_parallel.py` (her koşul ayrı llama-server'da), `run-study.ps1`, `run-donemler.ps1`, `repro72*` (#72 testleri), `live_e2e.py`, `ci.py` | Betiklerdeki yollar özgün makineye göredir; kendi yolunuza uyarlayın |
| `models/logs/` | Koşu günlükleri (PPO eğitimi, çalışmalar, #72 testleri, yakalanan istek gövdeleri) | – |
| `data/` | Eğitim ve doğrulama dönemlerinin fiyat verisi (Parquet) ve manifest. **Mühürlü test döneminin dosyası (`test.parquet`) bilinçli olarak eklenmedi.** `mindex fetch-data` ile yeniden indirilebilir; SHA-256'ları manifest'le aynıdır | Depoda `data/` altına kopyalayın |
| `veritabani/mindex-veritabani-20261203-anonim.dump` | PostgreSQL veritabanının tam yedeği (`pg_dump -Fc`): bütün deneyler, kararlar, işlemler, dersler, forum, güven skorları, #72 test çalışmaları. **Kullanıcı e-postası ve parola özeti silinmiştir** | Aşağıda |
| `sonuclar/` | Sonuç özetleri, `study status` çıktıları, CSV dışa aktarımları, #72 raporları, ister kanıt denetimi (çoğu `main`'de `reports/ip6-dogrulama/` altında da var) | – |
| `llm-sunucu/` | `llama-server` başlatma betikleri (5 karar sunucusu + embedding), Docker başlatma betiği | Model dosyaları (GGUF) burada yoktur; aşağıya bakın |

## Veritabanını geri yükleme

```bash
docker compose up -d db
docker exec mindex-db-1 psql -U mindex -d postgres -c "create database mindex_arsiv"
docker exec -i mindex-db-1 pg_restore -U mindex -d mindex_arsiv --no-owner < veritabani/mindex-veritabani-20261203-anonim.dump
```

- Şema sürümü `0009`'dur (`llm_responses` tablosu, PR #80). `main` `0008`'de ise tablo fazladan durur; zararı yoktur.
- Tek kullanıcının e-postası `arastirmaci1@ornek.invalid`, parola özeti geçersizdir: giriş yapmak için `mindex create-user` ile yeni hesap açıp deneylerin `owner_id` alanını ona çevirin ya da veriyi doğrudan SQL ile okuyun.

## Veritabanındaki çalışmalar

| Çalışma | Durum |
|---|---|
| `031d081b…` "Ana sonuç: C0–C3, 181 gün" (27 Kasım) | Tamam. Koşuları kesilip sürdürüldüğü için #72 hatasından etkilenmiştir |
| `75b4ec85…` "C0-C3 + PPO, 181 gun (main)" (28 Kasım) | Tamam. **Referans çalışma** |
| `repro72 …` (a, a2, b, c, d, e, govde-*) | #72 test koşuları; yalnızca C1 (ya da C0) koşuları koşuldu, diğerleri `paused` |
| `Donem saglamligi: boga-2024Q1` | **Yarım** (1 Aralık'ta durduruldu, 91 günün ~üçte biri). Eski kodla başladığı için sürdürülmemeli, baştan koşulmalı. Diğer iki dönem hiç başlamadı |
| Canlı deneme `5b5fc916…` | Gerçek Binance akışıyla 10 gün (20–29 Kasım 2026) |

## Burada olmayanlar

- **LLM model dosyaları** (boyut nedeniyle): `Qwen3.5-9B-Q4_K_M.gguf` (5,3 GB) ve `Qwen3-Embedding-0.6B-Q8_0.gguf` (610 MB), ayrıca `llama.cpp` ikilileri. Yeniden indirilmelidir.
- **Hesap parolası** ve kişisel veri içeren özgün veritabanı yedeği: bilinçli olarak eklenmedi.
- Test dönemi (2026-04 → 2026-09) verisiyle yapılmış hiçbir koşu yoktur; dönem mühürlüdür.
