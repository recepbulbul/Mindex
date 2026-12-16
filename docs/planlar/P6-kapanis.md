# P6 kapanışı — Hafta 6: Forum, LLM entegrasyonu, C0–C3

Tarih: 2026-12-16 (P6 bitişi 2026-12-13, 3 gün geç). Sonraki paket: P7, bitiş 2026-12-20.

**Özet:** P6'nın kodu tamamlandı ve `main`'de. Açık kalan 4 Issue'nun ikisi (#57, #17) kodda tamamen karşılanıyor ve kapatıldı. Asıl açık iş araştırma tarafında: ilk C0–C3 çalışmasında koşullar arasında fark çıkmadı ve çalışmayı tekrarlayacak GPU makinesi şu an yok. Mühür öncesi kararlar [#97](https://github.com/recepbulbul/Mindex/issues/97)'de toplandı.

## Biten işler

- Bu hafta `main`'e birleşenler: bağımlılık güncellemeleri (#90, #91, #93, #94, #95), types-pyyaml tip düzeltmesi (#96), P5 kapanış raporu (#92), Claude Code çalışma standardı (#86–#88), README'nin İngilizceye çevrilmesi (#84, #85).
- `main`'de CI ve GitHub Pages dağıtımı yeşil; açık PR yok.
- **#57 (forum takip), 8 maddenin hepsi karşılandı; Issue kapatıldı:**
  - filtre sırası (`domain/forum.py:191-199`, `test_forum.py:123`),
  - temizlik sonrası boş kalan gönderinin düşürülmesi,
  - tek gönderide güvene duyarlılık (`decision-v4`, `test_forum.py:272`),
  - aynı gün okuma testi (`test_forum_runner.py:467`),
  - Türkçe enjeksiyon kalıpları,
  - anonimleştirme boşlukları ("Sol", "B T C", "₿", mutlak fiyat),
  - sıfır değişimin nötr sayılması,
  - filtre sürümünün karşılaştırma raporunda görünmesi.

  Ayrıca sürü korelasyonu, LLM ajanı 2'den azken `null` dönüyor (`services/study.py:264`).
- **#17 NF2 (güvenilirlik), 3 ölçütün hepsi karşılandı; Issue kapatıldı:** bozuk JSON (`test_decision.py`), veri boşluğu (`test_data.py`, `test_sim.py`, `test_stream.py`, `test_live.py`) ve aşırı oynaklık testleri (`test_extreme_volatility.py`, #78).

## Kayan işler

- **#54 (P6 Ar-Ge):**
  - Kod tarafı tamam: güven ağırlıklı forum, çalışma başlatıcı, koşul karşılaştırması, HMM etiket tanısı.
  - İlk C0–C3 çalışması 2026-11-28'de yapıldı, ama tasarımdaki 5 seed yerine tek seed'le.
  - Kalan iş tekrar tasarımı ve dönem koşuları. Neden: GPU makinesi yok.
- **#19 NF4 (gözlemlenebilirlik):**
  - Karşılananlar: işlemden karara, gerekçeye ve trace id'ye kadar izlenebilirlik. LLM çağrılarının prompt ve yanıtı OTLP ile gönderiliyor.
  - Kısmen karşılanan: süre ayrı bir alan değil, span süresinden çıkıyor.
  - Eksik olan: gerçek bir Langfuse sunucusunda doğrulama. `docker-compose.yml`'de Langfuse servisi de yok.
- **P1–P5'ten açık kalanlar:** #7–#16, #18, #20, #35, #36. Kanıt denetimi ([`reports/ip6-dogrulama/isterler/kanit-denetimi.md`](../../reports/ip6-dogrulama/isterler/kanit-denetimi.md)) 2026-11-30'da `47a9f9b` için yazılmış. #64, #65, #71, #77 ve #78 ile gelen düzeltmeler ona yansımamış, #54 ve #57 hiç geçmiyor.

## Açık riskler

1. **GPU makinesi yok.** Meryem'in yeni dizüstünde Intel Arc 130V (8 GB) var. llama.cpp Vulkan ya da SYCL ile çalışabilir ama yavaş olur ve 5 sunucu aynı anda belleğe sığmaz. 5 × 5 tasarım (25 koşu) bu makinede pratik değil.
2. **Sonuçlar araştırma sorusunu henüz yanıtlamıyor.**
   - Bütün fark güven aralıkları sıfırı içeriyor.
   - C3 en düşük Sharpe'a ve en yüksek sürü korelasyonuna sahip.
   - `temperature: 0` olduğu için koşular bit bit aynı, yani etkin örneklem 1. Blok bootstrap GA'ları seed'ler arası değişkenliği göstermiyor.
3. **Takvim:** P7 (2026-12-20) ve teslim (2027-01-10) yaklaşıyor. Mühürlü test seti yalnızca bir kez açılabiliyor ve bundan önce verilmesi gereken kararlar 2026-12-16'ya kadar hiçbir Issue'da izlenmiyordu.

## Issue'ya ya da ADR'ye yazılmamış kararlar

Hepsi [#97](https://github.com/recepbulbul/Mindex/issues/97)'ye taşındı. Karar Recep'in:

1. **GPU:** Arc dizüstünde küçültülmüş bir tasarım mı, başka bir NVIDIA makinesi mi, yoksa mevcut doğrulama koşularıyla yetinmek mi? Bu karar diğerlerinin hepsini etkiliyor.
2. **Tekrar tasarımı:** `temperature > 0` ile birkaç koşu mu, birkaç ayrı dönem mi?
3. **HMM etiketleme yöntemi:** `trend-30` eğitim döneminde bile ileriye dönük getiriyi sıralamıyor.
4. **"%15 iyileşme" hedefinin tanımı.**
5. **Portföy kuralı ihlalleri için prompt düzeltmesi:** yapılırsa `decision-v5` gelir ve doğrulama koşuları tekrarlanır.
6. **Ajan seti:** `ma-cross` ve PPO kalacak mı?

## Meryem'in GPU makinesinde çalıştırılacaklar (makine kararına bağlı)

- #82'nin gerçek sunucuyla öldür/sürdür doğrulaması.
- 3 dönemlik sağlamlık koşuları: boğa-2024Q1, yatay-2024Q3, toparlanma-2025Q2.
- Birden fazla seed'le PPO eğitimi; seçim kuralı önceden sabitlenir.
- #97'deki kararlar verildikten sonra mührün açılması ve nihai değerlendirme.
- #19 için yerel bir Langfuse ile kısa bir doğrulama. Bu iş GPU istemez, ama Langfuse imajı büyük olduğu için Recep'in makinesinde yapılmaz.

## Sonraki paket: P7 (bitiş 2026-12-20)

Kabul ölçütü belirsiz ya da yeniden kontrol edilmesi gerekenler:

- **#15 F9 (ajan eklenti arayüzü ve MCP):**
  - Denetim "kapatılabilir" diyor.
  - Not olarak düşülen "MCP konuk ajanı kayıtlı deneye katılamıyor" sorunu #77 ile çözülmüş görünüyor.
  - Issue'daki işaretlenmemiş iki madde (MCP araçları, portföy yetkisi) kodla yeniden kontrol edilmeli.
- **#10 F4 (canlı paper trading):**
  - Kod #71 ile geldi.
  - Denetim, gerçek Binance akışına karşı uçtan uca bir koşu olmadığını söylüyor.
  - Kabul ölçütü belirsiz: "gerçek akışa karşı doğrulama" CI'da mı yapılacak, elle kısa bir koşuyla mı?
- **#97:** mühür öncesi kararlar.

## Önerilen sıra

1. **Recep:** #97'deki kararları vermek, önce GPU kararını.
2. Kanıt denetimini güncel `main`'e göre yenilemek; P1–P5'in çatı Issue'larını tek tek kapatmak ya da kalan kapsamını yazmak.
3. P7: #15'i doğrulayıp kapatmak, #10 için doğrulama ölçütünü netleştirmek.
4. Koşular: makine kararından sonra #82 doğrulaması → dönem koşuları → PPO seed'leri → mühür ve nihai değerlendirme.
