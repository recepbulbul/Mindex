## #72 — kök neden bulundu (2026-12-01): hata sürdürmede, sunucuda değil

Önceki yorumumdaki çıkarım (**"sürdürme mantığında hata bulunamadı; sunucu aynı isteğe farklı yanıt veriyor"**) **yanlıştı**; düzeltiyorum.

**Kök neden.** Checkpoint `jsonb` sütununda saklanıyor ve `jsonb` nesne anahtarlarının sırasını korumuyor. `SimState.to_json` portföydeki varlıkları nesne olarak yazdığı için, sürdürülen koşuda varlıklar alım sırasıyla değil `jsonb` sırasıyla (BNB, BTC, ETH, SOL, XRP) geri geliyor. Bu sıra prompt'taki `portfolio.weights` alanına yansıyor: sürdürülen koşu aynı gün için **farklı bir istek** gönderiyor.

**Kanıt** (gerçek sunucu, C1, aynı deneyin kesintisiz ve 8. günde öldürülüp sürdürülen iki koşusunun istek gövdeleri): kesintiden önceki 33 istek bayt bayt aynı; sonraki 17 isteğin 4'ü farklı, tek fark:

```
kesintisiz : "weights":{"ASSET_A":0.3056,"ASSET_B":0.1996,"ASSET_D":0.1945,"ASSET_E":0.0594,"ASSET_C":0.2406}
sürdürülen : "weights":{"ASSET_A":0.3056,"ASSET_B":0.1996,"ASSET_C":0.2406,"ASSET_D":0.1945,"ASSET_E":0.0594}
```

**Sunucu tarafı açıklamaları çürüdü:**
- 101 gerçek istek üç farklı sırayla, `cache_prompt` açık ve kapalı: bütün yanıtlar aynı.
- 66 denemede bir istek yarıda kesildikten sonra gelen üç yanıt: hepsi kesintisiz yanıtlarla aynı.
- Yanıt önbelleği (#80) açık ve kapalı, 4'er kez aynı günlerde öldürülen iki koşu birbiriyle 28/28 gün birebir aynı, ikisi de kesintisiz referanstan aynı yerde ayrışıyor: ayrışma belirlenimci ve önbellekten bağımsız.
- Önceki yorumdaki "C0 denemesinde gövde bayt bayt aynı" gözlemi doğruydu ama yalnızca kesilen günün **ilk** isteğine bakmıştım; o ajanın varlık sırası tesadüfen `jsonb` sırasıyla aynıydı.
- Önceki yorumdaki c koşusunun (`cache_prompt: false`) neden ayrıştığı hâlâ **açıklanmadı**; yeniden oynatma testinde `cache_prompt`'un etkisi görülmedi. O koşu da baştan sona kesintisizdi.

**Düzeltme:** #82 (varlıklar checkpoint'e sıralı çift listesi olarak yazılır; prompt ve kesintisiz koşuların çıktısı değişmez). Gerçek sunucuyla öldür/sürdür doğrulaması GPU boşalınca yapılacak.

**Sonuçlara etkisi:** 27 Kasım çalışmasının (`031d081b`) koşuları kesilip sürdürüldüğü için etkilenmiş; 28 Kasım çalışması (`75b4ec85`) referans alınmalı (C3 hiç kesilmedi; C0–C2 5–7. günde kesildi, kesintisiz kopyalarla karşılaştırılan C1'de 91 günde fark yok). Kesintisiz koşular bit bit tekrarlanabilir: seed'in etkisi sıfır, değişkenlik başka kaynaktan ölçülmeli (ör. farklı dönemler).

**#80 (yanıt önbelleği):** #72'yi çözmüyor; F3/NF5'in istediği özellik olarak ayrıca değerlendirilmeli.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
