---
paths:
  - "backend/src/mindex/{data,sim,agents,rl,regime,evaluation,forum,memory,postmortem}/**"
  - "backend/src/mindex/services/{runner,study,live}.py"
  - "backend/src/mindex/domain/**"
  - "data/**"
  - "reports/**"
---

# Deney protokolü (look-ahead ve tekrarlanabilirlik)

- **Mühürlü test seti:** `backend/src/mindex/data/splits.py` → `SPLITS[Split.TEST]` (2026-04-01 → 2026-09-30). `ensure_readable(..., unseal=True)` yalnızca nihai değerlendirmede ve insan kararıyla çağrılır; CI'da her zaman reddedilir. Bir testi geçirmek için koruma gevşetilmez, pencereler kaydırılmaz.
- **Model ayarı ve seçimi** yalnızca eğitim (train) ve doğrulama (validation) dönemini görür. HMM yalnızca train'de eğitilir; PPO model seçimi validation skoruyla yapılır.
- Bir gözlem, karar ya da ders yalnızca **o güne kadar** olan veriyi kullanır. `MarketView` dışında ham fiyat serisine erişen yeni kod, look-ahead riski olarak PR açıklamasında belirtilir ve testle korunur.
- **Prompt sürümü:** `agents/llm.py` içindeki karar prompt'u, `postmortem/lesson.py` içindeki post-mortem prompt'u ya da `domain/forum.py` içindeki forum filtresi değişirse yeni sürüm sabiti eklenir (`decision-vN`, `postmortem-vN`, `forum-filter-vN`). Eski sürümler bayt bayt korunur; saklanan koşular onlarla tekrar üretilebilmeli.
- **Koşul karşılaştırması:** C0→C1 yalnızca hafızada, C1→C2 yalnızca forum bölümünde farklıdır. Bu farkı bozan değişiklik koşul tasarımını bozar; önce Recep'e danış.
- **Seed:** karşılaştırmalar eşleşmiş seed'lerle yapılır; seed eşleşmesini değiştiren kod testle korunur (`tests/test_study.py`).
- **Veri anlık görüntüleri** SHA-256 manifest'iyle sabittir (`data/snapshots/manifest.json`). Veri değişirse manifest aynı PR'da güncellenir. `mindex fetch-data` büyük indirmedir; Recep'in makinesinde çalıştırılmaz.
- **Canlı mod yalnızca paper trading'dir.** Borsaya emir gönderen, API anahtarı isteyen kod eklenmez.
- Gerçek modelle (llama-server, embedding, eğitilmiş PPO) koşan testler `@pytest.mark.model` ile işaretlenir; varsayılan koşuda atlanır. Testlerde sahte model ya da embedder kullanılır.
