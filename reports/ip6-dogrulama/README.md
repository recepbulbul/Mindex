# İP6 doğrulama sonuçları — ham veriler

Bu klasör, C0–C3 koşul karşılaştırmasının **doğrulama dönemi** (2025-10-01 → 2026-03-31, 181 gün) koşularından dışa aktarılan verileri tutar. Test dönemi (2026-04 → 2026-09) mühürlüdür ve açılmamıştır. Yorumlar ve tablolar: [final rapor](../../docs/final-rapor.md), issue #54 ve #72.

Koşuların ortak ayarları: yerel Qwen3.5-9B Q4_K_M (llama.cpp, `temperature: 0`), tek seed, `decision-v4`, HMM rejim modeli `trend-30` (rapor: [`../regime-report-trend-30.md`](../regime-report-trend-30.md)), her koşul ayrı tek slotlu `llama-server`'da paralel ([`run_parallel.py`](run_parallel.py)).

## İçerik

| Klasör | Ne |
|---|---|
| [`calisma-1-031d081b/`](calisma-1-031d081b/) | İlk tam çalışma (27 Kasım 2026, `fix/kirinti-alim-61` dalı). 4 LLM ajanı + BTC al-tut + eşit ağırlık |
| [`calisma-2-75b4ec85/`](calisma-2-75b4ec85/) | `main` (`60990b4`) üzerinde yeniden koşu (28 Kasım 2026): ek olarak `ppo` ajanı, `forum-filter-v3`, başarısız deneme nedenleri. Yorum: [`sonuc-ppo-kosusu.md`](calisma-2-75b4ec85/sonuc-ppo-kosusu.md) |
| [`tekrarlanabilirlik-72/`](tekrarlanabilirlik-72/) | #72 kontrollü testi (30 Kasım 2026): sonuç yazısı, gün gün karşılaştırma tablosu, yeniden oynatma testinin ham yanıtları ve test betikleri |
| [`isterler/`](isterler/) | F1–F9 / NF1–NF5 kabul kriterlerinin kod üzerinden kanıt denetimi (`47a9f9b` anındaki durum; sonrasında #73–#78 birleşti) |
| [`suru_korelasyonu.py`](suru_korelasyonu.py), [`.txt`](suru_korelasyonu.txt) | Sürü korelasyonu ve koşul farkları için %95 güven aralıkları: betik ve çıktısı |

Her çalışma klasöründe:

| Dosya | İçerik |
|---|---|
| `study-status*.txt` | `mindex study status` çıktısı: koşul tablosu ve farkların güven aralıkları |
| `portfoy_degerleri.csv` | Her ajanın her günkü özsermayesi |
| `yatirilan_oran.csv` | LLM ajanlarının her günkü yatırılan (nakit dışı) oranı; deneylerin checkpoint kaydından dışa aktarıldı |
| `llm_kararlari.csv` | Her LLM kararı: gün, rejim, hedef ağırlıklar, güven, deneme sayısı, gecikme, gerekçe metni |
| `islemler.csv` | Alım-satım işlemleri |
| `forum_mesajlari.csv` | Forum mesajları ve 5 gün sonraki hükmü (C2/C3) |
| `hafiza_dersleri.csv` | Ajanların yazdığı dersler (C1, C1′, C2, C3) |
| `guven_skorlari.csv` | Ajanlar arası güven skorları (yalnızca çalışma 1) |

Çalışma 2'nin CSV'leri 30 Kasım 2026'da veritabanından yeniden dışa aktarıldı; sütun adları çalışma 1'dekilerle birebir aynı olmayabilir (`llm_kararlari.csv`'de ek `hatalar` sütunu vardır).

## Burada olmayanlar

- **Veritabanı yedekleri** (kullanıcı kayıtlarını içerdiği için) ve **model dosyaları** (HMM, PPO; `models/` commit'lenmez) `main` dalında yoktur; [`arsiv/meryem-yerel-ortam-2026-12`](https://github.com/recepbulbul/Mindex/tree/arsiv/meryem-yerel-ortam-2026-12) dalındadır (veritabanı yedeği anonimleştirilmiştir). Yeniden üretim: [kullanım kılavuzu](../../docs/kullanim-kilavuzu.md).
- Fiyat verisi `data/` altındadır ve commit'lenmez; `mindex fetch-data` ile indirilir, bütünlüğü manifest'teki SHA-256 ile denetlenir.
