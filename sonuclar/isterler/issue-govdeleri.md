# #7 F1 Kimlik doğrulama: JWT, araştırmacı/izleyici rolleri

Kayıt/giriş JWT ile yapılır. `researcher` deney kurar, `viewer` yalnızca izler.

**Kabul kriterleri**
- [ ] `POST /auth/register`, `POST /auth/login` JWT döner
- [ ] Parolalar Argon2id ile özetlenir
- [ ] `viewer` rolü deney oluşturma uçlarında 403 alır
- [x] Prototipte giriş ekranı ve rol yönlendirmesi (P2)

---

# #8 F2 Deney yönetimi: oluşturma ve YAML dışa aktarımı

Varlık, dönem, ajan seti, koşul (C0–C3), seed ve komisyonla deney oluşturma.

**Kabul kriterleri**
- [ ] Deney CRUD uçları ve form doğrulaması
- [ ] Yapılandırma YAML olarak indirilebilir ve geri yüklenebilir
- [ ] Test penceresiyle çakışan dönem için uyarı

---

# #9 F3 Replay simülasyonu: hız ayarı, duraklat/devam, deterministik seed

**Kabul kriterleri**
- [ ] 1×–50× hız ayarı, duraklatma/devam
- [ ] Aynı seed + aynı LLM önbelleği ile birebir aynı sonuç (regresyon testi)
- [x] t kapanışında karar, t+1 açılışında %0,1 komisyon + 5 bp kayma

---

# #10 F4 Canlı paper-trading: Binance WebSocket, otomatik yeniden bağlanma

**Kabul kriterleri**
- [ ] Binance WS akışıyla sanal portföy değerlenir; gerçek hesap bağlantısı yok
- [ ] Üstel geri çekilmeyle otomatik yeniden bağlanma, REST ile boşluk doldurma
- [ ] 5 dk bağlantısızlıkta `degraded` durumu ve UI uyarısı

---

# #11 F5 Canlı borsa ekranı: mum grafiği, işlem işaretleri, lider tablosu

**Kabul kriterleri**
- [ ] Lightweight Charts v5 mum grafiği üzerinde ajan al/sat işaretleri
- [ ] Anlık lider tablosu ve portföy değerleri
- [ ] Prototipte mock veriyle oynatma (P2), P7'de gerçek WS

---

# #12 F6 Ajan detayı: portföy geçmişi, gerekçe, kullanılan anılar, güven skorları

**Kabul kriterleri**
- [ ] Portföy değeri grafiği
- [ ] Her kararın gerekçesi, kullanılan anılar ve forum mesajları
- [ ] Ajanın diğerlerine verdiği güven skorları

---

# #13 F7 Forum ve hafıza tarayıcı: güven görselleştirme, rejime göre filtre, arama

**Kabul kriterleri**
- [ ] Ajan mesaj akışı, gönderen güven ağırlığı
- [ ] Dersleri rejime (boğa/ayı/yatay) göre filtreleme ve metin arama
- [ ] P5'te hibrit (vektör + tam metin) arama

---

# #14 F8 Raporlama: Sharpe, MDD, getiri, sürü korelasyonu, CSV/PDF

**Kabul kriterleri**
- [x] Metrikler `mindex.domain.metrics` ile hesaplanır (birim testli)
- [ ] Koşul (C0–C3) karşılaştırma grafikleri
- [ ] CSV ve PDF dışa aktarım

---

# #15 F9 Ajan eklenti arayüzü (BaseAgent) ve MCP sunucusu

**Kabul kriterleri**
- [x] Yerel ajanlar `BaseAgent` alt sınıfıyla eklenir
- [ ] MCP araçları: `get_market_data`, `get_portfolio`, `place_order`
- [ ] Araçlar yalnızca çağıran ajanın portföyüne yetkili

---

# #16 NF1 Performans: karar p95 < 10 sn, tick→ekran p95 < 500 ms, 50 izleyici

**Kabul kriterleri**
- [ ] Langfuse'ta karar çağrısı p95 < 10 sn
- [ ] k6 WebSocket testinde 50 eşzamanlı izleyici, tick→ekran p95 < 500 ms, hata < %1

---

# #17 NF2 Güvenilirlik: şema doğrulama, yeniden deneme, güvenli varsayılan, checkpoint

**Kabul kriterleri**
- [x] Karar JSON sözleşmesi + 2 yeniden deneme + pozisyonu koru (`mindex.domain.decision`, P1)
- [x] Simülasyon checkpoint'ten sürdürülebilir
- [ ] Bozuk JSON, veri boşluğu, aşırı volatilite uç durum testleri

---

# #18 NF3 Güvenlik: Argon2id, .env, hız sınırlama, OWASP LLM01, MCP yetkisi

**Kabul kriterleri**
- [x] Gizli anahtarlar `.env`'de, `.env.example` repoda (P1)
- [ ] Argon2id parola özeti, giriş hız sınırlama
- [ ] Forum mesajları güvenilmeyen veri olarak işaretlenip filtrelenir
- [ ] Trivy + gitleaks CI'da geçer

---

# #19 NF4 Gözlemlenebilirlik: OpenTelemetry, structlog JSON, Langfuse

**Kabul kriterleri**
- [x] structlog JSON log yapılandırması (P1)
- [ ] Her LLM çağrısının prompt, yanıt ve süresi Langfuse'ta
- [ ] Her işlem gerekçesine kadar izlenebilir

---

# #20 NF5 Tekrarlanabilirlik ve bakım: uv lock, Docker, seed, CI, ≥%70 kapsam

**Kabul kriterleri**
- [x] `uv.lock`, pre-commit, GitHub Actions CI (Ruff, pyright, pytest, Trivy)
- [x] Çekirdek modüllerde ≥ %70 test kapsamı CI'da zorunlu
- [ ] Docker Compose, model/prompt sürüm sabitleme, LLM yanıt önbelleği

---

