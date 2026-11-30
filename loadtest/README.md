# Yük testi: NF1, canlı ekran gecikmesi

[NF1 #16](https://github.com/recepbulbul/Mindex/issues/16) kabul kriteri: "k6 WebSocket testinde 50 eşzamanlı izleyici, tick→ekran p95 < 500 ms, hata < %1". Bu klasör o ölçümü yapar. CI'da çalışmaz; elle koşulur. Son ölçüm: [SONUC.md](SONUC.md).

| Dosya | Ne yapar |
|---|---|
| `server.py` | Gerçek API ve canlı koşucuyu sahte bir Binance akışıyla başlatır (LLM ve ağ gerekmez) |
| `nf1_viewers.k6.js` | k6 senaryosu: 50 izleyici, eşikler `p(95)<500` ve hata `rate<0.01` |
| `ws_latency.py` | Aynı ölçümün k6 gerektirmeyen Python karşılığı (yalnızca backend bağımlılıkları) |

## Ne ölçülür

`server.py` üretim kodunu değiştirmeden kullanır: `KlineStream` → `LiveRunner` → `LiveHub` → `/api/ws/experiments/{id}`. Yalnızca Binance soketi ve REST geçmişi sahtedir (`backend/tests/test_live.py` ile aynı yöntem ve fiyat yolu). Sahte soket saniyede 20 açık mum güncellemesi gönderir; koşucu bunları üretimdeki gibi saniyede en çok 4 tick'e indirir. Deneyde üç kural tabanlı ajan vardır.

Her izleyici WebSocket'i açar, ilk mesajda JWT gönderir ve aldığı her `tick` için iki gecikme kaydeder:

- **yayın → izleyici:** alış anı − tick'in `at` alanı (sunucu, tick'i yayınlarken damgalar).
- **akış → izleyici:** alış anı − sahte borsanın o güncellemeyi gönderdiği an. `server.py` bu anı açık mumun `volume` alanına (epoch ms) yazar; tick onu izleyiciye aynen taşır. Ayrıştırma, portföy değerleme ve yayın süresini de kapsar; NF1'deki "tick→ekran"a en yakın ölçü budur.

Hata: kurulamayan ya da erken kopan bağlantılar ile izleyicinin hiç almadığı mesajlar (`seq` boşlukları; sunucu, 256 mesaj geride kalan izleyicinin mesajlarını atar). İlk 5 saniye (ısınma) ölçülmez.

İki saat de aynı makinenin duvar saatidir; istemci ve sunucu ayrı makinelerdeyse saat farkı sonuca karışır.

## Çalıştırma

Ana veritabanına dokunulmaz: `server.py`, adı `_load` ile bitmeyen veritabanını reddeder. Parola dosyaya yazılmaz, ortam değişkeniyle verilir (en az 8 karakter, istediğiniz bir değer).

```bash
docker compose up -d db
docker exec mindex-db-1 psql -U mindex -c "create database mindex_load"

cd backend
export MINDEX_DATABASE_URL="postgresql+psycopg://mindex:mindex@127.0.0.1:5432/mindex_load"
export LOADTEST_PASSWORD="..."
uv run alembic upgrade head
uv run python ../loadtest/server.py --port 8765      # kullanıcıları ve canlı deneyi kendisi oluşturur
```

Başka bir terminalde (aynı `LOADTEST_PASSWORD` ile):

```bash
# k6 kuruluysa
k6 run -e LOADTEST_PASSWORD="$LOADTEST_PASSWORD" loadtest/nf1_viewers.k6.js

# k6 yoksa
cd backend && uv run python ../loadtest/ws_latency.py --viewers 50 --duration 120
```

k6 seçenekleri ortam değişkenidir: `BASE_URL`, `VIEWERS`, `DURATION_S`, `WARMUP_S`, `EXPERIMENT_ID`. Eşik aşılırsa iki araç da sıfırdan farklı kodla çıkar. Windows'ta Türkçe çıktı için `PYTHONUTF8=1` verin.

Bittiğinde sunucuyu Ctrl+C ile durdurun; veritabanını silmek için: `docker exec mindex-db-1 psql -U mindex -c "drop database mindex_load"`.

## Sınırlar

- Tarayıcının çizim süresi (React, grafik) ölçülmez; ölçüm mesajın istemciye ulaştığı anda biter.
- Ağ gecikmesi yoktur (localhost). Dağıtımdaki Caddy / Tailscale tüneli ve TLS ölçülmez.
- Binance → sunucu arası gerçek ağ gecikmesi kapsam dışıdır; akış sahtedir.
- `day` mesajları (bir gün yazıldı) zaman damgası taşımadığı için ölçülmez; yalnızca `tick` ölçülür.
- 50 izleyici tek bir kullanıcının oturumuyla bağlanır (giriş hız sınırı: adres başına 5 dakikada 20).
