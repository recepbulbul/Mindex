# NF1 ölçüm sonucu (yerel)

**Tarih:** 30 Kasım 2026, 17:33–17:36 UTC · commit `47a9f9b` (main) + bu klasör

**Sonuç:** yerel ölçümde NF1'in tick→ekran hedefi **karşılandı** (p95 4,2 ms < 500 ms, hata %0,00 < %1). Bu bir **yerel alt sınırdır, dağıtım ölçümü değildir** (aşağıdaki çekinceler).

## Koşullar

| | |
|---|---|
| Araç | `ws_latency.py` (Python 3.12.8, `websockets`). **k6 bu makinede kurulu değildi**; `nf1_viewers.k6.js` yazıldı ama çalıştırılmadı |
| Sunucu | `loadtest/server.py`, tek uvicorn süreci, `127.0.0.1:8765`, veritabanı `mindex_load` |
| Makine | Windows 11, Intel Core i9-14900KF (24 çekirdek / 32 iş parçacığı), istemci ve sunucu aynı makinede |
| Eşzamanlı yük | Ölçüm sırasında aynı makinede 4 LLM sunuculu bir GPU deneyi çalışıyordu (GPU kullanımı %94, CPU yükü ≈ %28) |
| İzleyici | 50 eşzamanlı WebSocket bağlantısı |
| Süre | 120 sn ölçüm + 5 sn ısınma |
| Akış | sahte Binance, saniyede 20 açık mum güncellemesi; yayınlanan tick ≈ 3,9/sn; 3 kural tabanlı ajan |

## Çıktı (aynen)

```text
izleyici: 50 (bağlanan 50, kopan 0)
süre: 120 sn, yayınlanan tick: 463, alınan: 23150
yayın -> izleyici: n=23150 p50=1.5 ms p95=2.6 ms p99=5.7 ms max=11.2 ms
akış  -> izleyici: n=23150 p50=1.5 ms p95=4.2 ms p99=5.7 ms max=11.2 ms
kaçan mesaj: 0, hata oranı: %0.00
NF1 (p95 < 500 ms, hata < %1): GEÇTİ
```

| Ölçü | n | p50 | p95 | p99 | max | Hedef | Durum |
|---|---|---|---|---|---|---|---|
| akış → izleyici | 23 150 | 1,5 ms | 4,2 ms | 5,7 ms | 11,2 ms | p95 < 500 ms | geçti |
| yayın → izleyici | 23 150 | 1,5 ms | 2,6 ms | 5,7 ms | 11,2 ms | p95 < 500 ms | geçti |
| hata oranı | 463 tick × 50 izleyici, eksik 0 | | | | | < %1 | geçti (%0,00) |

## Çekinceler

- **Localhost:** ağ gecikmesi sıfırdır. Gerçek izleyicide buna ağ, TLS ve ters vekil (Caddy / Tailscale) eklenir; bu sayı o yüzden alt sınırdır.
- **Paylaşılan makine:** ölçüm sırasında 4 LLM sunuculu GPU deneyi çalışıyordu. Sonuç boş makinedekinden kötü olabilir, ama tekrarlanabilir bir koşul değildir.
- **Tek koşu.** Koşular arası değişkenlik ölçülmedi.
- **Tarayıcı yok:** "ekran" yerine mesajın istemci sürecine ulaştığı an ölçüldü; React ve grafik çizimi dahil değil.
- **Saat çözünürlüğü:** Windows'ta `time.time()` ölçüm sırasında ≈ 0,5–1 ms adımlıydı; birkaç ms'lik değerler bu hassasiyetle okunmalı.
- **İstemci payı:** 50 bağlantı tek Python sürecinde dinlendi; istemcinin kendi gecikmesi sonuca dahildir (sonucu kötüleştirir, iyileştirmez).
- **Kapsam:** yalnızca `tick` mesajları. `day` mesajları ve Binance → sunucu ağ gecikmesi ölçülmedi. Ajanlar kural tabanlıydı; LLM kararları günde bir kez, tick yolunun dışında verilir, ama aynı süreçte çalışan bir karar adımının tick'leri geciktirip geciktirmediği bu testte görülmez.
- **Sunucu kurulumu:** işçi API sürecinin içindedir ve yayın süreç içi `LiveHub` ile yapılır (Redis yok). Mimari değişirse ölçüm tekrarlanmalıdır.
