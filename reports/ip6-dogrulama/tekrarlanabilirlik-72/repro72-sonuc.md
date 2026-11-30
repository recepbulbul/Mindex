## #72 tekrarlanabilirlik testi — sonuç (2026-11-30)

**Kurulum.** Aynı C1 deneyi (main `47a9f9b`, doğrulama döneminin ilk 92 günü: 2025-10-01 → 2025-12-31, seed 1, 4 LLM + buy-hold-btc + equal-weight + ppo, `decision-v4`, HMM `trend-30`) dört kopya olarak, her biri ayrı tek slotlu llama-server'da aynı anda koşuldu:

| koşu | fark |
|---|---|
| a | kesintisiz |
| a2 | kesintisiz (a'nın kopyası) |
| b | 2025-11-16 günü işlenirken süreç zorla öldürüldü (`Stop-Process -Force`), 20 sn sonra checkpoint'ten sürdürüldü |
| c | kesintisiz, her istekte `cache_prompt: false` (kod değişmeden, test betiğinde) |

Karşılaştırma: LLM ajanlarının `decisions.target_weights` ve `rationale` alanları, gün gün (91 karar günü).

### Sonuç

| koşu → referans a | mean-reversion | momentum | risk-averse | sentiment | ilk fark |
|---|---|---|---|---|---|
| a2 | 91/91 | 91/91 | 91/91 | 91/91 | – |
| B çalışması (`75b4ec85`, 28 Kasım) | 91/91 | 91/91 | 91/91 | 91/91 | – |
| b (öldür + sürdür) | 46/91 | 46/91 | 91/91 | 91/91 | 2025-11-16 (iki ajanda da) |
| c (`cache_prompt: false`) | 91/91 | 40/91 | 91/91 | 49/91 | 2025-11-05 momentum, 2025-11-06 sentiment |
| A çalışması (`031d081b`, 27 Kasım) | 80/91 | 91/91 | 91/91 | 91/91 | 2025-12-20 |

(sayılar: ağırlıkları birebir aynı olan karar / toplam. a = a2 = B satırlarında gerekçe metinleri de birebir aynı.)

Dönem sonu (2025-12-31) özsermaye: momentum a 6370 / b 6362 / c 6436; sentiment a 5646 / b 5646 / c 5534; mean-reversion ve risk-averse dört koşuda aynı (7125, 7568).

### Ne gösteriyor
1. **Kesintisiz koşular bit bit tekrarlanabilir.** a, a2 ve üç gün önceki B çalışması 91 günde birebir aynı. Eşzamanlı GPU yükü sonucu değiştirmiyor.
2. **Zorla öldürülüp sürdürülen koşu ayrışıyor (b),** öldürülen günden itibaren ve yalnızca o gün LLM çağrısı öldürmeden önce yapılmış/başlamış olan iki ajanda (sıra: momentum, mean-reversion, sentiment, risk-averse; öldürme anında momentum kararını vermiş, mean-reversion çağrısı sürüyordu). A çalışmasındaki ayrışma (2025-12-20) da zorla durdurulduğu güne denk geliyordu.
3. **Sürdürme mantığında hata bulunamadı.** b'nin ayrışan ilk kararında geri çağrılan dersler ve skorları a ile birebir aynı; hafızada yinelenen ders yok. Ayrı bir C0 denemesinde kesilen günün isteği ile sürdürülen koşunun aynı gün isteği **bayt bayt aynı** çıktı (ve o denemede sonuç referansla aynı kaldı).
4. **`cache_prompt: false` bazı yanıtları değiştiriyor (c).** Yani sunucunun aynı isteğe verdiği yanıt, önbelleğin kullanılıp kullanılmamasına göre nadiren farklı.

### Doğrulanamayan
- Sunucunun önbellek durumuna bağımlılığı doğrudan yeniden üretilemedi: yakalanan 101 gerçek C0 karar isteği aynı sunucuya üç farklı sırayla (özgün, ters, art arda iki kez) gönderildi; önbellek açıkken de kapalıyken de 4 yanıtın hepsi aynı çıktı, açık ile kapalı arasında da fark yok. Etki nadir (c'de ilk fark ~140. istekte) ya da iptal edilen bir üretimin ardından ortaya çıkıyor olabilir; b'deki ayrışmanın tam mekanizması **kanıtlanmadı.**
- Öldür + sürdür her seferinde ayrışmıyor: bugüne kadarki 10 kesintinin 4'ünde ayrışma görüldü (A: C0, C1, C1′ evet, C3 hayır, C2 filtre sürümü değiştiği için sayılmadı; B'deki 4 sunucu çökmesi hayır; b evet; C0 denemesi hayır).

### Çıkarım ve öneri
Tekrarlanabilirlik "aynı isteği sunucuya yeniden sormaya" dayanmamalı. F3 (#9) ve NF5 (#20) zaten **LLM yanıt önbelleği** istiyor ve kodda yok. Öneri: isteğin tam gövdesinin özetiyle anahtarlanan, yanıtı sunucu yanıt verir vermez ayrı işlemle kalıcılaştıran önbellek. Böylece kesilen günün yapılmış çağrıları sürdürmede yeniden sorulmaz, aynı yapılandırmanın yeniden koşusu da birebir aynı olur. Ayrı PR'da uygulanıyor; ardından çok kesintili bir öldür/sürdür testiyle doğrulanacak.

`cache_prompt: false`'u kalıcı yapmak ayrı bir karar: mevcut çalışmaların sonuçlarıyla birebir karşılaştırılabilirliği bozar (c'nin a'dan ayrışması gibi) ve yararı kanıtlanmadı; şimdilik önerilmiyor.

**Seed tasarımı için:** kesintisiz koşuda seed'in ve koşu tekrarının etkisi yok (sıfır varyans). Koşudan koşuya değişkenlik ölçmek için başka bir kaynak gerekir (`temperature > 0`, farklı dönemler ya da blok bootstrap); bu hâlâ açık karar.

Ham veriler: `repro72-karsilastirma.txt`, `repro72-replay-on.json`, `repro72-replay-off.json`; test çalışmaları veritabanında `repro72 …` adıyla duruyor.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
