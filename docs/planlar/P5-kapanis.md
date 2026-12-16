# P5 kapanışı — Hafta 5: API bağlama, hafıza, post-mortem

Tarih: 2026-12-06 (P5 bitiş tarihi). Sonraki paket: P6, bitiş 2026-12-13.

**Özet:** Kod takvimin önünde (P6–P9 işlerinin çoğu ve final raporun ilk taslağı `main`'de), ama GitHub'daki durum bunu göstermiyor: 18 ister/iş paketi Issue'su açık. Asıl darboğaz, İP6 koşularının yapıldığı GPU makinesinin elden çıkmış olması.

## Biten işler

- P5 ve sonraki paketlerin işleri `main`'de: hafıza ve post-mortem (#50), forum ve C0–C3 çalışmaları (#54), MCP (#66, #77), canlı mod (#71), gözlemlenebilirlik (#70), güvenlik (#69), hibrit arama (#78), LLM yanıt önbelleği (#80), #72 düzeltmesi (#82), final raporun ilk tam taslağı (#79).
- Son 8 günde `main`'e 18 PR birleşti: İP6 ham verileri ve #72 kayıtları (#81), checkpoint varlık sırası düzeltmesi (#82), LLM yanıt önbelleği (#80), final rapor taslağı (#79), README'nin İngilizceye çevrilmesi (#84, #85), Claude Code çalışma standardı (#86–#88) ve bağımlılık güncellemeleri (#67, #68, #83).
- `main`'de CI yeşil; GitHub Pages dağıtımı başarılı.

## Kayan işler

- **18 Issue açık**, P1–P5'inkiler dahil (#7–#20, #35, #36, #54, #57). Neden: işler PR'larla yapıldı ama Issue'lar kabul ölçütüne göre gözden geçirilip kapatılmadı.
- Kanıt denetimi ([`reports/ip6-dogrulama/isterler/kanit-denetimi.md`](../../reports/ip6-dogrulama/isterler/kanit-denetimi.md)) #7 (F1), #15 (F9) ve #18 (NF3) için "kapatılabilir" diyor.
- Denetim `47a9f9b` anındaydı; işaret ettiği eksiklerin çoğu sonradan karşılandı:
  - #76: YAML'dan yükleme, 50× hız, PDF düğmesi, grafik testleri (F2, F3, F5, F6, F8)
  - #78: hibrit arama, aşırı oynaklık testi (F7, NF2)
  - #73: 50 izleyicili yük testi (NF1)
  - #80: LLM yanıt önbelleği (F3, NF5)

  Bu yüzden Issue'ların çoğu muhtemelen kapatılabilir; her birinin kabul ölçütü yeniden kontrol edilmeli. Karar Recep'in.

## Açık riskler

1. **GPU makinesi yok.** Arşiv dalı (`arsiv/meryem-yerel-ortam-2026-12`) yedeğin "bilgisayar el değiştirmeden önce" alındığını söylüyor. Bekleyen GPU işleri aşağıda. Meryem'in yeni makinesi Intel Arc 130V (8 GB), NVIDIA değil: Qwen3.5-9B Q4 (5,3 GB) llama.cpp'nin Vulkan ya da SYCL arka ucuyla çalışabilir ama yavaş olur ve 5 sunucu paralel sığmaz.
2. **Sonuçlar araştırma sorusunu henüz yanıtlamıyor.** Doğrulama döneminde koşullar arası fark gösterilemedi (bütün GA'lar sıfırı içeriyor). `temperature: 0` ile kesintisiz koşular bit bit aynı olduğundan seed'in etkisi yok; etkin örneklem 1.
3. **PPO sonucu (6297) muhtemelen seçim şansı.** 20 kontrol noktasının ortalaması 4827, medyanı 4616; eşit ağırlıklı sepetle (4944) aynı düzeyde.
4. **Dependabot'un uv güncellemesi başarısız** (`dependabot-updater-uv` imajı bulunamadı). GitHub tarafında geçici bir sorun gibi görünüyor.

## Issue'ya ya da ADR'ye yazılmamış kararlar

Final raporda "YAZARLARA" notu olarak duruyor, hiçbir Issue'da izlenmiyor. Test dönemi yalnızca bir kez açılabildiği için mühür açılmadan önce verilmeli:

- Seed / tekrar tasarımı: koşudan koşuya değişkenlik nasıl ölçülecek (`temperature > 0` ile birkaç koşu ya da birkaç ayrı dönem).
- HMM etiketleme yönteminin kesinleştirilmesi (`trend-30` etiketleri eğitim döneminde bile ileriye dönük getiriyi sıralamıyor).
- "%15 iyileşme" hedefinin tanımı.
- Portföy kuralı ihlalleri için prompt düzeltmesi (bütün başarısız kararlar bu türden). Yapılırsa `prompt_version` artar ve doğrulama koşuları tekrarlanır.
- `ma-cross` ve PPO'nun ajan setine alınıp alınmayacağı.

## Meryem'in GPU makinesinde çalıştırılacaklar

- #82'nin gerçek sunucuyla öldür/sürdür doğrulaması ("GPU boşalınca yapılacak" notu).
- 3 dönem sağlamlık koşusu: boğa-2024Q1 baştan (yarım kalan sürdürülmemeli), yatay-2024Q3 ve toparlanma-2025Q2.
- Birden fazla seed ile PPO eğitimi; seçim kuralı önceden sabitlenmiş olarak.
- Yukarıdaki kararlar verildikten sonra mührün açılması ve nihai değerlendirme.

Eğitilmiş HMM ve PPO modelleri, veri ve anonimleştirilmiş veritabanı yedeği arşiv dalından Meryem'in yeni makinesine geri yüklendi.

## Bekleyen PR'lar

| PR | Ne | CI |
|---|---|---|
| #89 | npm küçük/yama güncellemeleri (11 paket) | yeşil |
| #90 | `@testing-library/jest-dom` 7 → 8 (ana sürüm) | yeşil |
| #91 | `jsdom` 30 → 31 (ana sürüm) | yeşil |

## Sonraki paket: P6 (bitiş 2026-12-13)

Kabul ölçütü belirsiz ya da güncellenmesi gerekenler:

- **#54 (P6 Ar-Ge):** ilk C0–C3 çalışması yapıldı. Ya kapatılmalı ya da kalan kapsam (dönem koşuları) yazılmalı.
- **#57 (forum takip):** filtre v3 #64 ile geldi; geriye ne kaldığı belli değil.
- **#17 NF2 ve #19 NF4:** büyük ölçüde #78 ve #70 ile karşılanmış görünüyor. #19'da eksik olan, gerçek bir Langfuse sunucusunda doğrulama.

## Önerilen sıra

1. Issue'ları kodla eşitle (Recep kararı).
2. GPU kararını ver: bu dizüstünde Vulkan/SYCL ile llama.cpp mi, başka bir NVIDIA makinesi mi.
3. Mühür öncesi kararları Recep'le verip bir Issue'ya yaz.
4. Koşular: #82 doğrulaması → dönem koşuları → PPO seed'leri → mühür ve nihai değerlendirme.
