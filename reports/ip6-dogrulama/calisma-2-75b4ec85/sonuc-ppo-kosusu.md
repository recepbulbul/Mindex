## İP6: C0–C3 yeniden koşusu — main kodu, PPO dahil, hata nedenleri kayıtlı (2026-11-28)

Çalışma `75b4ec85-f39a-4747-86a0-6ab139e078e5`: main `60990b4` (#62, #63, #64, #65, #66 birleşmiş), doğrulama dönemi 2025-10-01 → 2026-03-31, tek seed, `decision-v4`, `forum-filter-v3`, HMM `trend-30`. Ajanlar: 4 LLM + buy-hold-btc + equal-weight + **ppo** (eğitim: `train-ppo --seed 1`, 61 440 adımdaki model). Test dönemi açılmadı. Önceki çalışma (`031d081b`, düzeltme dalından) silinmedi.

```
koşul          koşu  Sharpe  %95 GA             MDD     getiri  sürü   ders  hata
C0                1   -2.50  [ -4.74,  -0.22]   52.5%  -46.6%  0.17  -     0/0/15
C1                1   -2.40  [ -4.58,  -0.11]   50.3%  -44.6%  0.21  83%   0/0/27
C1_NO_REGIME      1   -2.58  [ -4.69,  -0.41]   53.0%  -47.9%  0.22  78%   0/0/21
C2                1   -2.47  [ -4.62,  -0.30]   49.9%  -44.0%  0.29  76%   0/0/18
C3                1   -2.80  [ -5.00,  -0.56]   56.1%  -50.5%  0.31  81%   0/0/12
hata: başarısız karar denemeleri (geçersiz JSON / şema ihlali / portföy kuralı)
C1 - C0: fark Sharpe +0.10 [-0.55, +0.75]
C1 - C1_NO_REGIME: fark Sharpe +0.18 [-0.31, +0.75]
C2 - C1: fark Sharpe -0.07 [-0.73, +0.60]
C3 - C2: fark Sharpe -0.33 [-0.89, +0.26]
C3 - C0: fark Sharpe -0.29 [-1.01, +0.41]
```
**Sonuç değişmedi: hiçbir koşul farkı gösterilemedi** (bütün GA'lar sıfırı içeriyor). C3 yine en düşük Sharpe ve en yüksek sürü korelasyonu. Doğrulama sonuçlarıdır, nihai değil.

### Dönem sonu özsermaye (başlangıç 10 000); parantez içinde önceki çalışma
| ajan | C0 | C1 | C1′ | C2 | C3 |
|---|---|---|---|---|---|
| buy-hold-btc | 5749 | 5749 | 5749 | 5749 | 5749 |
| equal-weight | 4944 | 4944 | 4944 | 4944 | 4944 |
| **ppo** | 6297 | 6297 | 6297 | 6297 | 6297 |
| llm-mean-reversion | 5840 (5847) | 6434 (5711) | 5100 (5083) | 6407 (5994) | 5204 (5204) |
| llm-momentum | 5604 (6043) | 5181 (5181) | 5486 (5486) | 5034 (4831) | 4522 (4522) |
| llm-risk-averse | 5298 (5298) | 6310 (6310) | 5457 (5457) | 5963 (6396) | 5833 (5833) |
| llm-sentiment | 4628 (4628) | 4247 (4247) | 4791 (4791) | 4982 (5347) | 4234 (4234) |

**PPO:** 6297 ile kural ajanlarını ve LLM ajanlarının çoğunu geçiyor. **Bu sayı iyimser:** model doğrulama dönemindeki skora göre seçildi; adil karşılaştırma ancak test döneminde yapılabilir. Tek seed ile eğitildi.

### Başarısız denemelerin nedeni (#65 ile ilk kez ölçüldü)
| koşul | LLM kararı | held_position | geçersiz JSON | şema ihlali | portföy kuralı |
|---|---|---|---|---|---|
| C0 | 724 | 5 | 0 | 0 | 15 |
| C1 | 724 | 9 | 0 | 0 | 27 |
| C1′ | 724 | 7 | 0 | 0 | 21 |
| C2 | 724 | 6 | 0 | 0 | 18 |
| C3 | 724 | 4 | 0 | 0 | 12 |

**Bütün başarısızlıklar portföy kuralı ihlali** (ağırlık toplamı > 1 ya da aynı varlık iki kez). Geçersiz JSON ve şema ihlali hiç yok: JSON şemasıyla kısıtlı üretim çalışıyor, ama şema "toplam ≤ 1" kuralını ifade edemiyor. Pozisyonu korunan 31 kararın hepsi üç denemede de bu kurala takıldı. Olası iyileştirme: yeniden denemede modele ihlalin ne olduğunu söylemek ya da ağırlıkları normalize etmek (prompt değişikliği, `prompt_version` artışı gerekir).

### Tekrarlanabilirlik bulgusu
Aynı yapılandırmanın iki koşusu **birebir aynı çıkmadı.** Kural ajanları ve C3 bütünüyle aynı; ama bazı LLM ajanlarının kararları bir noktadan sonra ayrışıyor (C2'deki fark `forum-filter-v3` yüzünden bekleniyordu; C0, C1, C1′ için beklenmiyordu):

| koşul | ajan | aynı karar / 181 | ilk fark | önceki çalışmanın durdurulup sürdürüldüğü gün |
|---|---|---|---|---|
| C0 | mean-reversion | 120 | 2026-01-25 | 2026-01-24 |
| C0 | momentum | 173 | 2026-01-24 | 2026-01-24 |
| C1 | mean-reversion | 80 | 2025-12-20 | 2025-12-20 |
| C1′ | mean-reversion | 100 | 2026-01-09 | 2025-12-22 |
| C2 | (dördü de) | 87–147 | 2025-12-27 → 2026-01-31 | 2025-12-24 |
| C3 | (dördü de) | 181 | – | 2025-12-26 |

C0 ve C1'de ilk fark, önceki çalışmanın (`031d081b`) süreçleri zorla durdurulup checkpoint'ten sürdürüldüğü günle örtüşüyor. C1′'de 18 gün sonra başlıyor, C3'te hiç yok. Yani **gerçek koşullarda sürdürme bit bit aynı olmayabilir** (testler bunu sahte modelle doğruluyor) ya da llama-server aynı girdiye her zaman aynı çıktıyı vermiyor (ör. slot önbelleği durumu). Hangisi olduğu doğrulanmadı. Yeni çalışmanın C0–C2 koşuları da 5–7. günde bir bellek çökmesinden sonra sürdürüldü; o noktada fark oluşmadı.

Etkisi: tek bir ajanın dönem sonu özsermayesi iki koşu arasında 723'e kadar oynuyor (C1 mean-reversion 5711 → 6434); bu, koşullar arası farklarla aynı büyüklükte. Koşul düzeyinde Sharpe en çok 0,08 değişti ve hüküm aynı kaldı. **Seed tasarımı için anlamı:** koşudan koşuya değişkenlik sıfır değil ve ölçülmeli. Ayrı issue açıldı.

### Koşu notları
Her koşul ayrı llama-server'da paralel. 18:37'de sistem belleği tükendi (başka bir projenin konteyneri 47 GB kullanıyordu): bir sunucu çöktü, C0/C1/C1′/C2 `failed` oldu ve checkpoint'ten sürdürüldü. Toplam ≈ 4 sa 20 dk.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
