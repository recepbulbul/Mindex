# Güvenlik Politikası

Mindex gerçek borsa hesaplarına bağlanmaz ve gerçek para kullanmaz. Yine de bir güvenlik açığı bulursanız lütfen herkese açık issue açmak yerine GitHub'ın **Private vulnerability reporting** özelliğini kullanın (Security → Report a vulnerability).

## Zorlanan önlemler (NF3)

Her maddenin yanında onu kanıtlayan test dosyası vardır (`backend/tests/`). Tasarım gerekçeleri: [mimari, ADR-7/8/9](docs/02-architecture.md#kimlik-doğrulama-ve-http-güvenliği-nf3).

**Parola ve oturum**

- Parolalar Argon2id ile özetlenir (argon2-cffi varsayılanları, RFC 9106); parametreler güçlenirse özet bir sonraki girişte yenilenir. Parola 8–128 karakterdir. (`test_auth.py`)
- Erişim token'ı kısa ömürlü JWT'dir (varsayılan 60 dk). Algoritma HS256'ya sabittir (`none` ve başka algoritmalar reddedilir); `exp`, `iat`, `iss`, `sub`, `role` zorunludur. Rol token'dan değil veritabanından okunur: rol düşürme ve hesap silme anında etkilidir. (`test_auth.py`)
- JWT gizli anahtarı yalnızca `.env`'dedir (`MINDEX_JWT_SECRET`); depoda yalnızca `.env.example` durur, gitleaks ve Trivy sır taraması CI'da çalışır. Uygulama `development` dışında yer tutucu anahtarla (`change-me`), `production`'da 32 karakterden kısa anahtarla başlamaz. (`test_auth.py`)
- Giriş, bilinmeyen e-posta ile yanlış parolayı ayırt ettirmez: aynı 401 gövdesi, aynı Argon2 maliyeti (bilinmeyen e-postada sahte özet doğrulanır), aynı hız sınırı. (`test_auth.py`, `test_security.py`)
- Kendi kendine kayıt her zaman `viewer` oluşturur; `researcher` yalnızca `mindex create-user` ile açılır.

**Hız sınırlama** (`test_security.py`, `test_mcp.py`)

| Uç nokta | Anahtar | Varsayılan | Ayar |
|---|---|---|---|
| `POST /api/auth/login` | e-posta (yalnızca başarısız denemeler) | 5 / 5 dk | `MINDEX_LOGIN_ATTEMPTS_PER_ACCOUNT` |
| `POST /api/auth/login` | istemci adresi | 20 / 5 dk | `MINDEX_LOGIN_ATTEMPTS_PER_CLIENT` |
| `POST /api/auth/register` | istemci adresi | 5 / 5 dk | `MINDEX_REGISTRATIONS_PER_CLIENT` |
| MCP `/mcp` | ajan (token'ın `sub`'ı); token geçersizse istemci adresi | 120 / dk | `MINDEX_MCP_REQUESTS_PER_MINUTE` |

Pencere `MINDEX_RATE_LIMIT_WINDOW_SECONDS` ile ayarlanır (MCP'de sabit 60 sn); 0 değeri bir sınırı kapatır. Aşan istek `429` ve `Retry-After` (saniye) alır.

**HTTP**

- Her API yanıtında `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`; `/api/auth/*` yanıtlarında `Cache-Control: no-store`. (`test_security.py`)
- CORS bilerek kapalıdır: arayüz ve API aynı origin'den sunulur, API hiçbir `Access-Control-Allow-*` başlığı göndermez. Kimlik `Authorization` başlığında taşınır (cookie yok), bu yüzden CSRF yüzeyi yoktur. (`test_security.py`)
- Hatalar iç ayrıntı sızdırmaz: beklenmeyen hata istemciye sabit bir mesajla döner, iz yalnızca sunucu günlüğüne yazılır. (`test_api_base.py`)

**LLM (OWASP LLM01)**

- Forum mesajları güvenilmeyen veridir: saklanmadan önce temizlenir (Unicode NFKC, kontrol/biçim karakterleri ve `<` `>` atılır, ≤ 280 karakter), talimat kalıpları işaretlenir ve işaretli mesaj hiçbir ajana gösterilmez; prompt'ta mesajlar sınırlayıcılar arasında veri olarak yer alır. (`test_forum.py`, `test_forum_runner.py`)
- Filtrenin yakaladıkları ve bilerek yakalamadıkları bir saldırı kümesiyle belgelidir ([ayrıntı](docs/04-ai-pipeline.md#güven-ağırlıklı-forum-c2c3)). (`test_forum_adversarial.py`)

**MCP** ([ayrıntı](docs/02-architecture.md#mcp-sunucusu-f9-nf3); `test_mcp.py`, `test_mcp_experiment.py`)

- Araçlar yalnızca çağıran ajanın kendi portföyüne yetkilidir: ajan başına imzalı token (`aud` = `mindex-mcp`), kimlik yalnızca token'dan okunur; kullanıcı token'ı MCP'de, ajan token'ı API'de geçmez.
- Sunucu varsayılan olarak yalnızca `127.0.0.1`'i dinler ve yer tutucu anahtarla dışarıya açılmaz.
- Emir vermeyen ajan, `--idle-timeout` verildiyse oturumu durduramaz: süre dolunca pozisyonunu korur.
- Kayıtlı deneyde token deneye de bağlıdır (`experiment` alanı): deney sunucusu başka deneyin ya da deneysiz token'ı kabul etmez. Koşucu misafirin emrini süre sınırıyla bekler (`MINDEX_MCP_ORDER_TIMEOUT_SECONDS`); emir vermeyen misafir deneyi durduramaz, pozisyonunu korur. Misafir yalnızca karar gününe kadarki veriyi görür; mühürlü test dönemi için sunucu açılmaz.

**Tedarik zinciri:** CI'da Trivy (bağımlılık, sır, yapılandırma) ve gitleaks taramaları çalışır.

## Bilinen sınırlar

- **Hız sayaçları süreç belleğindedir.** Yeniden başlatmada sıfırlanır; birden çok API süreci çalıştırılırsa her biri ayrı sayar (o durumda Redis'e taşınmalıdır, ADR-9).
- **Vekil arkasında istemci adresi.** API `X-Forwarded-For`'u kendisi okumaz. Caddy ayrı bir adresten bağlanıyorsa `FORWARDED_ALLOW_IPS` ayarlanmadıkça bütün istemciler tek adres sayılır (İP8'de ayarlanacak).
- **Hesap kilitleme.** Bir e-postaya art arda yanlış parola gönderen biri, o hesabın girişini pencere boyunca (varsayılan 5 dk) engelleyebilir. Kalıcı kilit yoktur; pencere kendiliğinden açılır.
- **Kayıtta e-posta sızıntısı.** `POST /api/auth/register` kayıtlı e-posta için 409 döner; e-posta doğrulama akışı olmadığı için bu kabul edilmiştir, yalnızca hız sınırıyla yavaşlatılır.
- **Token iptali yok.** Kullanıcı token'ı süresi dolana kadar (60 dk), ajan token'ı verilen gün sayısı kadar geçerlidir; çıkış yalnızca tarayıcıdaki token'ı siler. Hepsini iptal etmek için `MINDEX_JWT_SECRET` değiştirilir.
- **Token `sessionStorage`'dadır** (ADR-7): arayüzde bir XSS açığı token'ı okuyabilir. İP8'de httpOnly cookie'ye geçiş planlıdır; arayüzün `Content-Security-Policy` ve HSTS başlıkları da o aşamada Caddy'de tanımlanacaktır.
- **API belgeleri açıktır.** `/api/docs` ve `/api/openapi.json` kimlik istemez (yalnızca şema, veri değil).
- **Kalıp filtresi aşılabilir.** Başka sözlerle anlatım, rakamla/aralıklı yazım, benzer görünen harfler, başka diller ve sahte yetkiyle yazılmış "tavsiye" yakalanmaz (`test_forum_adversarial.py` içinde `KNOWN_MISSES`). Zarar sınırlıdır: gönderi yalnızca veri olarak okunur ve okuyan ajan yalnızca şemayla doğrulanan kendi kararını verebilir. Kalıplar, tamamlanmış deneylerle karşılaştırılabilirlik için `forum-filter-v3`'te dondurulmuştur.
- **MCP `rationale` alanı** dış ajandan gelen güvenilmeyen metindir; kayıtlı deneyde `decisions.rationale`'a yazılır ve arayüzde düz metin olarak gösterilir, hiçbir prompt'a girmez (misafir forum üyesi değildir). Girerse forumla aynı temizlikten geçmelidir.
