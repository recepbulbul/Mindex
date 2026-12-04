---
name: gorev
description: Bir GitHub Issue'ya (ister F1–F9 / NF1–NF5 ya da iş paketi P1–P10) bağlı göreve başlar; Issue'yu okur, hazır olup olmadığını kontrol eder, güncel main'den dal açar ve uygulama planını çıkarır. Kullanıcı bir Issue numarası verip işe başlamayı istediğinde ya da yeni bir kod görevine dal açılmadan başlanacağı zaman kullan.
argument-hint: "[issue no, ör. 57]"
allowed-tools: Bash(git status *) Bash(git fetch *) Bash(git switch *) Bash(gh issue view *) Bash(gh issue list *)
---

# /gorev $ARGUMENTS

Çalışma ağacı: !`git status --short --branch`

Adımları sırayla uygula; bir adım başarısız olursa dur ve kullanıcıya söyle.

1. **Görevi oku.** `gh issue view $ARGUMENTS --comments`: amaç, kabul ölçütü, kilometre taşı (P1–P10), etiketler, bağlı isterler. Issue yoksa ya da ölçüt belirsizse dur ve sor; Issue'yu kendin uydurma.
2. **Hazır mı?** Bağımlı Issue'lar kapalı mı ya da arayüzleri sabit mi? İki kişiyi bağlayan bir sözleşmeye (`frontend/src/api/types.ts`, OpenAPI, DB şeması, prompt sürümü) dokunuluyor mu? Dokunuluyorsa sözleşme ayrı ve önce PR'lanır; kullanıcıya söyle.
3. **Bağlamı oku.** Yalnızca ilgili belge bölümünü oku (`docs/README.md` okuma sırası). Look-ahead riski varsa `.claude/rules/deney-protokolu.md` zaten yüklenir; ona uy.
4. **Dalı aç.** Çalışma ağacı temiz değilse dur. `git fetch origin` ve `git switch -c <tur>/<kisa-ad> origin/main`. Tür Conventional Commits'ten: `feat/`, `fix/`, `docs/`, `test/`, `chore/`. Örnek: `fix/forum-tek-gonderen`.
5. **Plan.** Değişecek dosyalar, önce yazılacak testler (davranış adıyla), doğrulama komutları (CLAUDE.md "Komutlar"). Plan ürün kararı içermiyorsa (kapsam, mimari, ortak arayüz, güvenlik) göster ve devam et; içeriyorsa kullanıcıya sor.
6. **Test önce uygula:** kırmızı test → en küçük çözüm → yeşil → temizlik. Anlamlı her adımda commit: `feat(backend): ... (#$ARGUMENTS)`.

Bitince: `/pr`.
