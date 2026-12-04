---
paths:
  - "backend/**/*.py"
  - "backend/pyproject.toml"
  - "scripts/**/*.py"
---

# Backend (Python) kuralları

- Python 3.12, tek uv projesi (`backend/`). Bağımlılık yalnızca `uv add` ile eklenir; `uv.lock` commit edilir. Ağır ML paketleri (torch, stable-baselines3) yalnızca `rl` grubundadır: yerelde `uv sync --group rl` çalıştırılmaz, CI kurar. Yeni bağımlılığın gerekçesi PR açıklamasına yazılır.
- `pyright` strict hem `src` hem `tests` için geçer. `# type: ignore` yerine tipi düzelt; zorunluysa nedenini aynı satıra yaz.
- Kapsam eşiği %70 (`--cov-fail-under=70`). Tek dosya koşarken eşik yanıltıcı biçimde kırmızı olur: `--no-cov` ekle.
- DB testleri `@pytest.mark.db`; veritabanı yoksa atlanır. CI'da `MINDEX_REQUIRE_DB=1` ile her zaman koşar. DB'ye dokunan değişikliği yerelde `docker compose up -d db` olmadan "bitti" sayma; atlandığını açıkça söyle.
- Şema değişikliği yalnızca yeni bir Alembic migration'ıyla yapılır (`backend/alembic/versions/NNNN_*.py`, sıradaki numara). Birleşmiş migration düzenlenmez. Model (`db/models.py`), `docs/db/schema.sql` ve `docs/06-data-dictionary.md` aynı PR'da güncellenir.
- API şeması değişirse `uv run mindex openapi` çalıştırılır ve `frontend/src/api/generated.ts` aynı PR'a girer (CI kaymayı yakalar).
- Log için `structlog`; `print` yok (CLI çıktısı hariç). Ayarlar `config.py` (`pydantic-settings`, `MINDEX_` öneki) üzerinden okunur.
- Testler `backend/tests/test_<modul>.py`; adlar davranışı anlatır (`test_sealed_split_is_refused_on_ci`). Hata düzeltmesinde önce hatayı yakalayan test.
