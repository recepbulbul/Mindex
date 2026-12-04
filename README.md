# Mindex — Birlikte Öğrenen Kripto Ticaret Ajanları

[![CI](https://github.com/recepbulbul/Mindex/actions/workflows/ci.yml/badge.svg)](https://github.com/recepbulbul/Mindex/actions/workflows/ci.yml)
[![Prototip](https://img.shields.io/badge/prototip-GitHub%20Pages-2ea44f)](https://recepbulbul.github.io/Mindex/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Kural tabanlı, pekiştirmeli öğrenme (PPO) ve LLM tabanlı ticaret ajanlarının aynı kripto piyasasında yarıştığı, **kalıcı hafızaya** sahip olduğu ve öğrendiklerini **güven ağırlıklı bir forumda** paylaştığı simülasyon arenası. LLM ajanları 8 GB VRAM'li bir dizüstünde yerel çalışan 4-bit Qwen3.5-9B ile karar verir. Gerçek para kullanılmaz.

> Yapay Zeka ve Veri Mühendisliği Tasarımı dersi projesi — Recep Bülbül (230291001), Meryem Arpacı (230291012)

**Araştırma sorusu:** Kalıcı hafıza ve paylaşım, LLM ajanlarının riske göre düzeltilmiş getirisini artırır mı, yoksa sürü davranışına mı yol açar? (C0 hafızasız · C1 kişisel hafıza · C2 düz forum · C3 güven ağırlıklı forum)

<details>
<summary><b>In English</b></summary>

Mindex is an open simulation arena where rule-based, reinforcement-learning (PPO) and LLM trading agents compete in the same crypto market under identical conditions. LLM agents decide with a local 4-bit Qwen model via llama.cpp, so experiments run on an 8 GB VRAM laptop, with no API budget. No real money is involved.

**Research question:** do persistent memory and knowledge sharing improve LLM agents' risk-adjusted returns, or do they cause herding? Four controlled conditions: C0 no memory · C1 personal memory · C2 flat forum · C3 trust-weighted forum (Beta-distributed trust scores).

**Methodology:** the test period (2026-04 → 2026-09) is sealed until final evaluation, to rule out look-ahead bias; every LLM prompt change bumps `prompt_version`; data snapshots are pinned by SHA-256 manifest.

**Stack:** Python 3.12 (uv, strict pyright, pytest), FastAPI, PostgreSQL, React 19 + TypeScript. The API is defined contract-first, and CI checks for drift between them. CI also runs lint, type checks, tests, Trivy and gitleaks.

Documentation is in Turkish (a university AI & Data Engineering course project); issues and PRs in English are welcome. Licensed under [MIT](LICENSE).

</details>

## Canlı prototip

**https://recepbulbul.github.io/Mindex/** — sahte (MSW) API ile çalışan 6 ekran: giriş, deney kurma, canlı borsa, ajan detayı, forum & hafıza, rapor.

Demo hesapları giriş ekranında tek tıkla doldurulur (`arastirmaci@mindex.dev` / `izleyici@mindex.dev`).

## Depo yapısı

```
backend/     Python 3.12 paketi (uv) — veri hattı, simülatör, ajanlar, metrikler; ileride FastAPI + işçi
frontend/    React 19 + TypeScript + Vite prototipi (MSW sahte API)
docs/        Belgeler; başlangıç noktası docs/README.md (okuma sırası + terimler sözlüğü)
data/        Parquet anlık görüntüleri (gitignore'da) ve commitlenen manifest (SHA-256)
reports/     `mindex baseline` / `mindex bench-llm` çıktıları
scripts/     İsterlerin GitHub Issues'a aktarılması
.github/     CI (lint, tip, test, Trivy, gitleaks), Pages dağıtımı, şablonlar
```

## Hızlı başlangıç

Gereksinimler: Python 3.12, [uv](https://docs.astral.sh/uv/), Node 24.

```bash
# Backend
cd backend
uv sync
uv run pytest
uv run mindex fetch-data     # Binance verisi → data/snapshots/
uv run mindex baseline       # doğrulama döneminde baseline → reports/

# Frontend (sahte API ile)
cd frontend
npm ci
npm run dev        # http://localhost:5173

# Frontend gerçek API ile: frontend/.env.development.local içine VITE_USE_MOCKS=false (bkz. .env.example)
docker compose up -d db
cd backend && uv run alembic upgrade head
uv run mindex create-user --email siz@ornek.dev --role researcher
uv run mindex serve                # :8000; Vite /api isteklerini buraya yönlendirir
cd ../frontend && npm run dev

# Sözleşme: backend OpenAPI → frontend/src/api/generated.ts (CI kaymayı yakalar)
cd frontend && npm run gen:api

# Git kancaları
cd backend && uv run pre-commit install
```

### API sözleşmesi denetimi

`uv run mindex openapi`, backend'in OpenAPI şemasından `frontend/src/api/generated.ts` üretir. `frontend/src/api/contract.ts`, elle yazılan `types.ts`'i derleme zamanında bu tiplere bağlar:

- **Şemalar:** yanıtlar UI'ın okuduğu tipe, istekler backend'in kabul ettiği tipe atanabilmeli; enum'lar iki yönde eşit olmalı.
- **Uçlar:** her uç için JSON başarı yanıtı ve JSON istek gövdesi (`ApiResponses`, `ApiRequestBodies`) denetlenir. PATCH gövdesinin şeması `ExperimentUpdate`'tir.
- **Hatalar:** tüm 4xx yanıtlar `{detail, fields?}` zarfıdır (`ApiErrorBody`).
- CI ve `pytest`, `generated.ts` güncel değilse başarısız olur.

Denetim dışında kalanlar:

- YAML gövdeleri (`/experiments/import`, `export.yaml`).
- Gövdesiz `204` (`DELETE`).
- Sorgu parametreleri (`?regime=&agent=&q=`).
- Hata mesajlarının metni.
- PATCH'in birleşik doğrulaması: gövde önce birleştirilir, sonra bütün olarak `ExperimentCreate` kurallarıyla doğrulanır. Bunlar testlerle (`tests/test_experiments.py`, `src/mocks/*.test.ts`) korunur.

## Dokümantasyon

Projeyi ilk kez okuyorsanız **[belge dizininden](docs/README.md)** başlayın: kısa giriş, önerilen okuma sırası, her belgenin kime yönelik olduğu ve terimler sözlüğü (C0–C3, Sharpe, MDD, sürü korelasyonu, İP1–İP10, F/NF isterleri…) oradadır.

| Hafta | Doküman |
|---|---|
| 1 | [Use case modeli](docs/01-use-cases.md) · [Sistem mimarisi](docs/02-architecture.md) · [Akış diyagramları](docs/03-flows.md) · [AI pipeline](docs/04-ai-pipeline.md) |
| 2 | [ER diyagramı](docs/05-er-diagram.md) · [Şema (SQL)](docs/db/schema.sql) · [Veri sözlüğü](docs/06-data-dictionary.md) · [Teknoloji yığını](docs/07-tech-stack.md) |
| 3 | [Veri hattı, simülatör ve baseline](docs/08-data-pipeline-baseline.md) · [EDA notebook'u](backend/notebooks/01-eda.ipynb) · [Baseline sonuçları](reports/baseline-validation.md) · [Arayüz tasarım sistemi](docs/09-design-system.md) |

İsterler (F1–F9, NF1–NF5) GitHub Issues'ta milestone'lara bağlı olarak takip edilir; bkz. [`scripts/github`](scripts/github/README.md).

## İş planı durumu

| Paket | Hafta | Durum |
|---|---|---|
| P1 Analiz, diyagramlar, isterler, repo iskeleti (uv, pre-commit, CI) | 1 | ✅ |
| P2 Tıklanabilir prototip (6 ekran, GitHub Pages), ER, şema, veri sözlüğü, teknoloji yığını | 2 | ✅ |
| P3 ccxt veri hattı, EDA, test setinin ayrılması, simülatör çekirdeği, kural tabanlı ajanlar, ilk LLM ajanı, ilk metrikler | 3 | ✅ |
| P4 FastAPI iskeleti, migration'lar, JWT, PPO ve HMM | 4 | ⏳ |

## Lisans

[MIT](LICENSE)
