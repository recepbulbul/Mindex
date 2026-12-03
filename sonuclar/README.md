# Mindex — İP6 çalışma sonuçları (Meryem)

Kod: `../Mindex` (GitHub `recepbulbul/Mindex`, `main`). Sonuçların üretildiği kod düzeltme dalındaydı: `fix/kirinti-alim-61` (PR #62, birleşmeyi bekliyor).
Ayrıntılı yorumlar: GitHub issue #54.

## Bu klasörde ne var

| Dosya | İçerik |
|---|---|
| `veri/mindex-veritabani-20261127.dump` | Veritabanının tam yedeği (bütün kararlar, işlemler, dersler, forum). Arayüz bunu gösteriyor. |
| `study-status.txt` | `mindex study status` çıktısı: ana karşılaştırma tablosu |
| `csv/portfoy_degerleri.csv` | Her ajanın her günkü özsermayesi (5 koşul × 6 ajan × 182 gün) |
| `csv/llm_kararlari.csv` | 3.620 LLM kararı: gün, rejim, hedef ağırlıklar, gerekçe metni, gecikme |
| `csv/islemler.csv` | 4.742 alım-satım işlemi |
| `csv/forum_mesajlari.csv` | 108 forum mesajı ve 5 gün sonraki hükmü (doğrulandı / çürüdü) |
| `csv/hafiza_dersleri.csv` | Ajanların yazdığı 526 ders |
| `csv/guven_skorlari.csv` | C2/C3'te ajanların birbirine güveni |
| `karsilastirma-ekrani.jpg` | Arayüzdeki karşılaştırma ekranının görüntüsü |
| `sunum-baslat.ps1` | Sunum için tek komutla Docker + API + arayüzü açar |

## Deney

- **Soru:** Kalıcı hafıza ve güven ağırlıklı forum, LLM ticaret ajanlarının riske göre düzeltilmiş getirisini artırır mı, yoksa sürü davranışına mı yol açar?
- **Dönem:** Doğrulama, 2025-10-01 → 2026-03-31 (181 gün). BTC bu dönemde −%42. Test dönemi (2026-04 → 2026-09) mühürlü, açılmadı.
- **Ajanlar:** 4 LLM ajanı (Qwen3.5-9B Q4_K_M, yerel, **eğitilmedi**): momentum (trend takipçisi), mean-reversion (tersine oynar), sentiment (korku/açgözlülük endeksine bakar), risk-averse (temkinli). Kıyas için 2 kural ajanı: BTC al-tut, eşit ağırlık.
- **Koşullar:** C0 yalın · C1 hafıza (HMM rejimine göre ders seçer) · C1′ hafıza, rejimsiz · C2 hafıza + düz forum · C3 hafıza + güven ağırlıklı forum.
- **Eğitilen tek model:** HMM rejim modeli (boğa/yatay/ayı), yalnızca 2020–2025 eğitim verisiyle. Dört etiketleme yöntemi denendi; hiçbiri seçim kuralını tam sağlamadı, geçici olarak `trend-30` seçildi.
- **Tek seed:** Test edildi: `temperature: 0` ile seed 1 ve seed 2 aynı kararları verdi (C3'te 56/56). Planlanan 5 seed aynı koşunun kopyası olacağı için 1 seed koşuldu.

## Sonuç

| Koşul | Sharpe | %95 GA | Maks. düşüş | Getiri | Sürü kor. | Ders tutarlılığı |
|---|---|---|---|---|---|---|
| C0 yalın | −2,44 | [−4,63, −0,17] | %51,6 | −%45,5 | 0,17 | – |
| C1 hafıza | −2,45 | [−4,69, −0,16] | %52,1 | −%46,4 | 0,17 | %82 |
| C1′ rejimsiz hafıza | −2,58 | [−4,69, −0,42] | %53,0 | −%48,0 | 0,22 | %78 |
| C2 düz forum | −2,39 | [−4,51, −0,24] | %49,8 | −%43,6 | 0,24 | %76 |
| C3 güvenli forum | −2,80 | [−5,00, −0,56] | %56,1 | −%50,5 | 0,31 | %81 |

Farklar (Sharpe): C1−C0 −0,02 [−0,68, +0,66] · C1−C1′ +0,13 [−0,34, +0,67] · C2−C1 +0,06 [−0,68, +0,78] · C3−C2 −0,41 [−1,00, +0,18] · **C3−C0 −0,36 [−1,07, +0,33]**

**Okuma:**
1. Hafıza bu düşen piyasada getiriyi artırmadı (C1 ≈ C0).
2. Forumla sürü korelasyonu 0,17'den 0,31'e çıktı; en kötü koşul C3.
3. **Hiçbir fark istatistiksel olarak gösterilemedi** (bütün GA'lar sıfırı içeriyor). Nicel hedef (C3'te C0'a göre ≥ %15 Sharpe iyileşmesi) karşılanmadı.
4. Bunlar doğrulama sonuçları, nihai değil. GA'lar yalnızca günlerin değişkenliğini yansıtır; tek seed.

**Ajan bazında dönem sonu özsermaye (başlangıç 10.000):**

| Ajan | C0 | C1 | C1′ | C2 | C3 |
|---|---|---|---|---|---|
| BTC al-tut | 5.749 | 5.749 | 5.749 | 5.749 | 5.749 |
| Eşit ağırlık | 4.944 | 4.944 | 4.944 | 4.944 | 4.944 |
| LLM mean-reversion | 5.847 | 5.711 | 5.083 | 5.994 | 5.204 |
| LLM momentum | 6.043 | 5.181 | 5.486 | 4.831 | 4.522 |
| LLM risk-averse | 5.298 | 6.310 | 5.457 | 6.396 | 5.833 |
| LLM sentiment | 4.628 | 4.247 | 4.791 | 5.347 | 4.234 |

**Forum isabeti** (5 gün sonra gerçek fiyatla kontrol; nötr tavsiyeler sayılmaz):

| Ajan | C2 doğru / çürüdü | C3 doğru / çürüdü | Diğerlerinin güveni (C2 / C3) |
|---|---|---|---|
| Mean-reversion | 2 / 0 | 6 / 4 | 0,75 / 0,58 |
| Risk-averse | 8 / 6 | 7 / 6 | 0,56 / 0,53 |
| Sentiment | 1 / 0 | 1 / 3 | 0,67 / 0,33 |
| Momentum | 0 / 2 | 1 / 0 | 0,25 / 0,67 |

## Bu hafta karşılaşılan sorunlar

- İlk tam koşu, C1'de 2025-12-23'te çöktü: simülatör ~1e-13 adetlik "kırıntı" alım üretiyordu (issue #61). Düzeltme ve testler PR #62'de.
- 5 koşul ayrı llama-server'larda paralel koşuldu (çıktılar sıralı koşuyla aynı kaldı); toplam ≈ 3 sa 45 dk.

## Açık işler

- PR #62 birleşmeli (sonuçların `main`'deki kodla üretilmiş sayılması için).
- Seed tasarımı: rastgelelik başka yoldan ölçülmeli (`temperature > 0` ya da farklı dönemler). Recep'le karar verilecek.
- HMM etiketleme seçimi kesinleşmeli.
- Not: Eski proje klasörü (`Desktop\Yunus_Hoca_Proje`) silindiği için HMM model dosyaları ve `data/snapshots` artık yok. Yeni koşu gerekirse `mindex fetch-data` ve `mindex train-hmm --labeling trend-30` ile yeniden üretilmeli. Görüntüleme ve sunum için gerekmez.
