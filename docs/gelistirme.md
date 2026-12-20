# Claude Code ile çalışma standardı

> **Durum:** Kabul bekliyor (2026-12-04, Recep; Meryem incelemesi PR'da) · **İlgili:** [CLAUDE.md](../CLAUDE.md), [CONTRIBUTING.md](../CONTRIBUTING.md)

Bu belge Mindex'te Claude Code'un nasıl kullanıldığını tanımlar. AVCI projesinde benimsenen düzenden uyarlandı; resmi Claude Code belgeleriyle çelişen ya da daha iyi bir yol gösterilen yerlerde belgeler esas alındı (§6).

**Temel ilke:** kurallar önce **araçla** zorlanır (izin kuralları, kanca, CI); talimat metinleri (CLAUDE.md, kurallar) bunu tamamlar. Bir kural iki kez çiğnenirse talimata yazılır; yine çiğnenirse kancaya ya da CI'a taşınır.

## 1. Ne nerede?

| Dosya | Paylaşılır | İçerik | Zorlar mı |
|---|:-:|---|:-:|
| `CLAUDE.md` | ✓ | Değişmezler, iş akışı, gerçek komutlar, tuzaklar (<200 satır) | Hayır |
| `.claude/rules/*.md` | ✓ | Alan kuralları; `paths:` ile yalnızca ilgili dosya okunup düzenlenince yüklenir | Hayır |
| `.claude/settings.json` | ✓ | İzinler (allow / ask / deny), kancalar, eklentiler | **Evet** |
| `.claude/hooks/guard_bash.py` | ✓ | Bash koruması (aşağıda) | **Evet**, bilinen biçimler için |
| `.claude/hooks/format_file.py` | ✓ | Düzenlenen dosyayı ruff / prettier ile biçimlendirir | – |
| `.claude/skills/{gorev,pr,hafta-kapanis}` | ✓ | Tekrarlanan iş akışları; Claude yeri gelince kendisi çalıştırır, kullanıcı `/ad` ile de başlatabilir | Hayır |
| `.claude/agents/mindex-guard.md` | ✓ | Salt okunur (`Read, Grep, Glob`) hassas alan incelemesi | Araç kısıtı |
| `CLAUDE.local.md`, `.claude/settings.local.json` | ✗ | Kişisel tercih ve izinler | – |

Paylaşılan bu dosyalara yapılan değişiklik diğer kişinin akışını da değiştirir; normal PR sürecinden geçer. Kanca değişikliği `python .claude/hooks/test_guard_bash.py` testini geçmek zorundadır; CI bunu Backend işinde ayrı adım olarak koşar (pytest `.claude` klasörünü toplamaz).

### 1.1 Zorlanan kurallar

| Kural | Nasıl |
|---|---|
| PowerShell aracı kapalı: Windows'ta kanca yalnızca Bash'i görür, her komut Git Bash üzerinden geçer | `deny: PowerShell` (araç bağlamdan tamamen çıkar) |
| `bypassPermissions` kipi kapalı | `permissions.disableBypassPermissionsMode: "disable"` |
| `main` dalında yazan git komutları (`commit`, `merge`, `cherry-pick`, `revert`, `am`); `main`'e push (refspec hedefi `…:main`, `:main` ya da `main` dalındayken yalın `git push`); zorla push (`-f`, `-uf`, `+dal`); `--no-verify` / `commit -n`; `-c core.hooksPath`; çözülemeyen `git -C` hedefi. Aynı komut zincirindeki `cd <yol>` ve `git switch main` izlenir | `deny` önekleri + `guard_bash.py` |
| `gh pr merge --admin` (dal korumasını atlar) | `guard_bash.py` |
| PR birleştirme insan onayıyla | `ask: gh pr merge` + CLAUDE.md kuralı |
| `.env`, `.env.local`, `*.pem`, `*.key` okunamaz, `.env` commitlenemez (`.env.example` ve commitlenen `frontend/.env.development` serbest) | `deny: Read(...)` + `guard_bash.py` (cat, grep, diff, sort, `rtk read`, cp, `git add -f`…) |
| `gh api`, `git reset --hard`, `git clean`; `settings.json`, kancalar, CI iş akışları, `data/splits.py`, migration'lar, `docker-compose.yml` düzenleme | `ask`: her seferinde onay |
| Push, PR açma, Issue/etiket | Serbest (onay sorulmaz, bildirilir) |

### 1.2 Bu korumaların sınırları (dürüstçe)

- **Sandbox değildir.** İzin kuralları ve kanca, Claude Code'un doğrudan araç çağrılarını bilinen biçimleriyle durdurur. Bir Python tek satırlığı dosya okuyabilir; `sh -c '...'`, alias ya da bir betiğin içinden çağrılan git kancanın göremeyeceği biçimdedir. Native Windows'ta Claude Code'un yerleşik sandbox'ı yoktur (belgeler yalnızca macOS, Linux ve WSL2'yi sayar).
- **Önek eşleşmesi:** `deny` kuralları önek eşleşmesidir ve aynı programın farklı yazımını (`/usr/bin/git`, `git -C . push`) görmez; bu açıkları kanca kapatır ve test vakaları kapsar.
- **Heredoc gövdeleri komut sayılmaz** (commit mesajındaki `- git push --force` gibi bir madde satırı yanlışlıkla engellenmesin); karşılığında heredoc ile beslenen bir kabuğun (`sh <<EOF`) içindeki komutlar da denetlenmez.
- **`GIT_CONFIG_*` ortam değişkenleri** ve `git config --global core.hooksPath` gibi kalıcı ayar değişiklikleri kancada denetlenmez.
- **Fail-open:** kanca girdisi okunamazsa ya da Python 3.10+ bulunamazsa (`run.sh`) uyarı verip geçer. Kesin yasaklar bu yüzden `deny` kurallarında da durur.
- **Asıl güvence** dal korumasıdır: `main`'e doğrudan push ve force-push kapalı (yöneticiler dahil), zorunlu CI işleri geçmeden ve yorumlar çözülmeden birleşme yok.

## 2. Roller

| Katman | Sorumluluk | Önerilen model |
|---|---|---|
| **Yönetici oturumu** | Plan ve brief yazar, iş oturumlarını başlatır, gelen raporu **diff ve kontrol çıktısıyla** doğrular, PR ve kilometre taşı durumunu izler. Kod yazmaz (belge commit'leri hariç). | Opus 5.5 + Opus advisor |
| **İş oturumu** | Tek PR; kendi worktree'si ve dalıyla `/gorev` → plan → test önce → kontroller → `/code-review` → `mindex-guard` (gerekirse) → `/pr`. PR açılınca biter; inceleme düzeltmeleri aynı oturumda. | Sonnet 5.5 + Opus advisor, efor `medium`. Look-ahead, prompt, yetki, MCP işlerinde Opus 5.5, efor `high` |
| **Alt ajan** | Yalnızca geniş arama, gürültülü çıktı ve bağımsız inceleme (Explore, `mindex-guard`, `/code-review`) | Yerleşik varsayılan |

- Aynı anda **en çok iki** iş oturumu; dosya kümeleri çakışmaz. Gerekçe: inceleme kapasitesi ve kota.
- İş oturumu brief'i kendi kendine yeterlidir: Issue no ve dal adı, "bitti" ölçütü ve kontrol komutları, dokunulabilecek ve dokunulamayacak dosyalar, **kota kuralı** (büyük indirme yok, emin değilsen sor), bitişte raporlanacaklar (dal, commit listesi, kontrol çıktısı, açık konular).
- Yönetici, iş oturumunun "bitti" notunu kanıt saymaz; dalın diff'ini ve kontrol çıktısını kendisi okur.
- Model ve advisor ayarları kişiseldir (`~/.claude/settings.json`); bu belge önerir, zorlamaz.

## 3. Beceri haritası

| Adım | Beceri |
|---|---|
| Kapsam belirsiz | `superpowers:brainstorming` (yönetici; çıktı `docs/planlar/`) |
| Plan | `superpowers:writing-plans` (yönetici) |
| Uygulama | `superpowers:test-driven-development` + `superpowers:executing-plans`; bağımsız alt görev çoksa `superpowers:subagent-driven-development` |
| Hata | `superpowers:systematic-debugging` |
| Bitti demeden | `superpowers:verification-before-completion` (komut + çıktı) |
| İnceleme | `/code-review` (`ultra` değil) + `mindex-guard` |
| Kapanış | `/pr`. `superpowers:finishing-a-development-branch` seçeneklerinden yalnızca "push + PR"; yerel merge yok |
| Haftalık | `/hafta-kapanis <P-no>` (yönetici oturumunu yenileme anı) |

`/ship` ve `/steward` kullanılmaz: birleştirmeye kadar giden akışı insan onayı olmadan sürdürürler. Tekrarlanan yeni bir iş akışı çıkarsa **skill** yazılır; yeni özel alt ajan yalnızca araç kısıtının zorlanması gerekiyorsa eklenir.

## 4. Kurallar

1. **Önce keşif ve plan, sonra kod.** Birden fazla dosyaya dokunan iş planla başlar: değişecek dosyalar, testler, doğrulama komutu.
2. **Doğrulama sinyali testtir.** "Testler geçti" cümlesi değil, komut ve çıktısı.
3. **Bağlam hijyeni:** görevler arasında `/clear`; uzun görevde `/compact <odak>`; gürültülü arama alt ajana. Bu komutları yalnızca kullanıcı yazabilir; Claude doğru anda kendisi önerir (CLAUDE.md "Süreci Claude yürütür").
4. **Sözleşme önce:** `types.ts` + MSW, OpenAPI, DB şeması ve prompt sürümleri ayrı ve önce PR'lanır.
5. **Her satır okunur.** Yapay zekânın ürettiği kod okunmadan, çalıştırılmadan ve test edilmeden birleşmez. `/code-review` ve `mindex-guard` yardımcıdır, insan incelemesinin yerini tutmaz.
6. **Durum bilgisi sohbette değil repoda:** plan ve kapanış notları `docs/planlar/`, iş listesi GitHub Issues ve kilometre taşları, kanıt PR açıklamasında. Ekip bilgisi commit edilen `CLAUDE.md`, `.claude/rules/`, `.claude/skills/` içindedir; Claude'un otomatik belleği makineye özeldir ve ekip bilgisi için kullanılmaz.

## 5. Ortam ve kota

- İkimiz de Windows'ta, Claude Code masaüstü uygulaması ve Git Bash ile çalışıyoruz. GPU, model ve uzun deney koşuları Meryem'in makinesinde ya da ücretsiz bulut GPU'sunda: [`notebooks/calisma.ipynb`](../notebooks/calisma.ipynb) (Colab/Kaggle). Bulutta indirmeler bulutun internetinden yapılır; Recep'in kotasından yalnızca sonuçlar gider.
- Recep'in makinesinde indirilmeyenler: model dosyaları, `uv sync --group rl` (torch), Playwright tarayıcıları, Docker imajları, `mindex fetch-data`. `pre-commit install` yapılmaz (gitleaks kancası Go araç zinciri indirir); gitleaks CI'da koşar. Bunlar gerekiyorsa PR açıklamasına "Meryem çalıştıracak" yazılır.
- Masaüstü worktree'leri `.claude/worktrees/` altına açılır (gitignore'da). Worktree'ler uv önbelleğini paylaşır; yeni worktree'de ilk `uv run` paketleri önbellekten kurar.
- Önerilen izin kipi: varsayılan, `acceptEdits` ya da auto. `deny` kuralları ve kanca her kipte geçerlidir; `bypassPermissions` proje ayarıyla kapalıdır.

## 6. AVCI'den farklar ve gerekçeleri

| Konu | AVCI | Mindex | Gerekçe |
|---|---|---|---|
| İzin sözdizimi | `Bash(git status*)` | `Bash(git status *)` | Belgelerin önerdiği biçim: boşluklu `*` yalın komutu da eşler, `git statusx` gibi yanlış eşleşmeyi önler |
| Bypass kipi | Yalnızca belgede yasak | `disableBypassPermissionsMode: "disable"` | Kural araçla zorlanır |
| `.env` deny | `Read(./**/.env)` + `.env.local` | + `.env.*.local`, `.env.production`; `.env.example` ve `.env.development` serbest | `deny` içinde istisna yazılamadığı için hedefli kurallar; commitlenen örnek dosyalar okunabilmeli |
| PR birleştirme | Kanca serbest bırakır | `ask: gh pr merge`, kanca `--admin`'i engeller | "Yalnızca onaydan sonra" kuralını araç da zorlar |
| Skill bağlamı | Komutları skill içinde çalıştırır | `` !`git status` `` ile canlı bağlam | Skill açılırken durum otomatik eklenir, bir tur kazanılır |
| Tarama / Docker kuralları | Var | Yok | Mindex'te anlamsız |
| İş akışı skill'leri | Yalnızca kullanıcı çağırır | `/gorev`, `/pr`, `/hafta-kapanis` Claude tarafından da çağrılır; açıklamalar ne zaman kullanılacağını söyler | Süreç insanın hatırlatmasına bağlı kalmaz. Birleştirme yine `ask` izni ve açık onayla korunur |
| context7 eklentisi | — | Kaldırıldı | Kullanıcı başına OAuth ister, yetkisizken çalışmaz; resmi belgeler WebFetch ile okunur |

Stop kancası eklenmez: her duruşta tam kontrol koşmak uzun oturumları yavaşlatır, kaliteyi CI zorlar. "Bitti" demeden kontrol çıktısını göstermek CLAUDE.md kuralıdır; iki kez "kontrol koşmadan bitti" görülürse kancaya taşınır.

## 7. Bakım

Her kilometre taşı kapanışında CLAUDE.md, kurallar ve skill'ler gözden geçirilir; gereksizleşen satır silinir, CLAUDE.md 200 satırı geçmez. Yeni alan kuralı `.claude/rules/` altına, her oturumda gereken bilgi CLAUDE.md'ye girer.
