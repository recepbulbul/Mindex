---
name: pr
description: Mevcut daldaki işi PR'a hazırlar ve açar; kontrolleri çalıştırır, gerekirse mindex-guard incelemesi yaptırır, açıklamayı şablona göre yazar, push edip PR açar. Bir dalda iş bitip commit'lendiğinde, kullanıcı ayrıca istemese de kullan. Birleştirme yalnızca Recep'in açık onayından sonra.
allowed-tools: Bash(git status *) Bash(git diff *) Bash(git log *) Bash(git fetch *) Bash(git push -u origin *) Bash(gh pr create *) Bash(uv run pytest *) Bash(uv run ruff *) Bash(uv run pyright *) Bash(uv run mindex openapi *) Bash(npm run lint *) Bash(npm run typecheck *) Bash(npm run build *) Bash(npm test *) Bash(python .claude/hooks/test_guard_bash.py *)
---

# /pr

Dal: !`git branch --show-current`

Değişen dosyalar: !`git diff --name-only origin/main...HEAD`

1. **Durum.** `git status` ve `git log origin/main..HEAD --oneline`. Dal `main` ise ya da commit yoksa dur.
2. **Kontroller** (yalnızca değişen alan için, CLAUDE.md "Komutlar"):
   - `backend/` → `uv run ruff format --check . && uv run ruff check . && uv run pyright && uv run pytest`; API değiştiyse `uv run mindex openapi` ve `git diff --exit-code -- ../frontend/src/api/generated.ts`.
   - `frontend/` → `npm run lint && npm run typecheck && npm test && npm run build`.
   - `.claude/hooks/` → `python .claude/hooks/test_guard_bash.py`.
   Komutu ve çıktının özetini kullanıcıya göster. Kırmızı varsa PR'a geçme. DB testleri atlandıysa bunu açıkça yaz.
3. **İnceleme.** `/code-review` (ultra değil). Değişen dosyalar `data/splits.py`, `agents/llm.py`, `postmortem/`, `domain/forum.py`, `api/`, `mcp/`, `services/live.py`, `alembic/versions/`, `.github/workflows/`, `.claude/` ya da `docker-compose.yml` içeriyorsa `mindex-guard` alt ajanını çalıştır. Bash yetkisi olmadığı için `git diff origin/main...HEAD -- <eşleşen yollar>` çıktısını ve dosya listesini istemine **aynen** ekle. **Engelleyici** bulgu varsa düzelt, sonra devam et.
4. **Açıklama.** `.github/pull_request_template.md` kalıbıyla: ne değişti (3–6 madde), `Closes #N`, ister / iş paketi, test kanıtı (komut + özet çıktı), look-ahead ya da prompt sürümü etkisi, Meryem'in çalıştırması gerekenler (GPU, model, büyük veri). Başlık Conventional Commits: `fix(backend): ... (#N)`. Son satır: `🤖 Generated with [Claude Code](https://claude.com/claude-code)`.
5. **Aç ve bildir.** `git push -u origin <dal>` ve `gh pr create --base main --title ... --body ... --reviewer meryemarpaci` (onay sorma). Bağlantıyı ver.
6. **Birleştirme yalnızca Recep'in açık onayından sonra:** `gh pr merge <no> --squash`. `--admin` ve `--auto` kullanma; `--delete-branch` gereksiz (depo birleşen dalı siler).
