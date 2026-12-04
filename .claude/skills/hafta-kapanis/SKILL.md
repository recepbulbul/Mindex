---
name: hafta-kapanis
description: Haftalık iş paketi (P1–P10 kilometre taşı) kapanışı için durum raporu taslağı çıkarır; biten ve kayan Issue'lar, bekleyen PR'lar, CI ve Dependabot durumu, riskler ve sonraki paketin hazırlığı. Kullanıcı haftanın ya da paketin durumunu sorduğunda veya kilometre taşının bitiş tarihi geldiğinde kullan.
argument-hint: "[paket no, ör. 6]"
allowed-tools: Bash(gh issue list *) Bash(gh pr list *) Bash(gh run list *) Bash(git log *)
---

# /hafta-kapanis $ARGUMENTS

Paket: **P$ARGUMENTS**. Bu skill yalnızca taslak üretir; kullanıcı onaylamadan dosya yazmaz, commit atmaz, GitHub'da hiçbir şeyi değiştirmez.

1. Kilometre taşının adını bul: `gh api repos/{owner}/{repo}/milestones --jq '.[] | "\(.title) \(.due_on)"'` çıktısında `P$ARGUMENTS - ...` (`gh api` proje ayarında onay ister; bu tek okuma için onay beklenir).
2. Topla:
   - `gh issue list --milestone "<ad>" --state all` → biten ve açık kalan Issue'lar,
   - `gh pr list --state open` → bekleyen PR'lar (CI durumu, Dependabot dahil),
   - `git log --since="8 days ago" --oneline origin/main` → bu hafta birleşenler,
   - `gh run list --branch main --limit 5` → main'de CI.
3. Çıkar: biten işler, kayan işler (nedeniyle), açık riskler, ADR'ye ya da Issue'ya yazılmamış kararlar, Meryem'in GPU makinesinde çalıştırılması gereken işler (model koşuları, `mindex study`, PPO eğitimi).
4. Sonraki paketin (`P<n+1>`) Issue'larına bak; kabul ölçütü belirsiz olanları listele.
5. Taslağı göster. Kullanıcı onaylarsa `docs/planlar/P$ARGUMENTS-kapanis.md` olarak yaz.
