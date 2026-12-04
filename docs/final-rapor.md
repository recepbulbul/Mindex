# Mindex: Birlikte Öğrenen Kripto Ticaret Ajanları — Final Raporu (taslak)

> **Belgenin durumu:** İlk tam taslak, 30 Kasım 2026. Bu rapordaki bütün deney sayıları **doğrulama dönemi** (2025-10-01 → 2026-03-31) sonuçlarıdır; **nihai sonuç değildir**. Test dönemi (2026-04 → 2026-09) tasarım gereği hâlâ mühürlüdür ve nihai değerlendirme yapılmamıştır. Doldurulması beklenen yerler `BEKLEYEN`, yazarların karar vermesi ya da bilgi eklemesi gereken yerler `YAZARLARA` ile işaretlidir.
>
> **Ders:** Yapay Zeka ve Veri Mühendisliği Tasarımı · **Yazarlar:** Recep Bülbül (230291001), Meryem Arpacı (230291012) · **İş paketi:** İP10 · **Dayanak:** öneri formu (`Mindex_Oneri_Formu_230291001_230291012.pdf`) · Terimler için: [belge dizini ve sözlük](README.md#terimler-sözlüğü)

> **YAZARLARA:** Dersin final raporu için zorunlu bir şablon (kapak, sayfa sınırı, bölüm sırası) varsa bu taslağın başlıkları ona göre yeniden sıralanmalı. Öneri formu rapor biçimi tanımlamıyor; buradaki yapı o yüzden genel bir araştırma raporu düzenidir.

## Özet

Mindex, kural tabanlı, pekiştirmeli öğrenme (PPO) ve büyük dil modeli (LLM) tabanlı ticaret ajanlarının aynı kripto para piyasasında, gerçek para kullanmadan yarıştığı bir simülasyon arenasıdır. LLM ajanları yerel çalışan 4 bitlik Qwen3.5-9B modeliyle karar verir. Proje üç bileşen önerir: kapanan pozisyonlardan sayısal olarak denetlenen ders çıkaran karşı-olgusal post-mortem, dersleri piyasa rejimine göre öne çıkaran kalıcı hafıza ve tavsiyeleri gönderenin geçmiş isabetine göre ağırlıklandıran güven tabanlı forum. Araştırma sorusu şudur: kalıcı hafıza ve paylaşım, LLM ajanlarının riske göre düzeltilmiş getirisini artırır mı, yoksa sürü davranışına mı yol açar?

Soru beş koşullu bir ablasyonla (C0 hafızasız, C1 kişisel hafıza, C1′ rejimsiz hafıza, C2 düz forum, C3 güven ağırlıklı forum) ölçüldü. Bugüne kadar yalnızca doğrulama döneminde (181 gün, BTC bu dönemde yaklaşık −%42), tek seed ile iki çalışma koşuldu. **Sonuç olumsuzdur (null sonuç):** iki çalışmada da hiçbir koşul farkı gösterilemedi; bütün Sharpe farklarının %95 güven aralığı sıfırı içeriyor. Hedeflenen karşılaştırmada (C3 − C0) Sharpe farkı ilk çalışmada −0,36 [−1,07, +0,33], ikinci çalışmada −0,29 [−1,01, +0,41] çıktı. Öneri formundaki nicel hedef (C3'te C0'a göre ≥ %15 Sharpe iyileşmesi) doğrulama döneminde karşılanmadı. Nokta tahminlerinde C3 en düşük Sharpe'a ve en yüksek sürü korelasyonuna (0,31; C0'da 0,17) sahip koşuldur; bu yön, paylaşımın sürü davranışını artırdığı hipoteziyle uyumludur, ancak korelasyon farkı için güven aralığı hesaplanmadığından bu da kanıtlanmış bir bulgu değildir.

İkinci bir bulgu yöntemle ilgilidir: aynı yapılandırmanın iki koşusu bazı LLM ajanlarında birebir aynı çıkmadı (issue #72). Tek bir ajanın dönem sonu özsermayesi iki koşu arasında 723 birime kadar değişti; bu, koşullar arası farklarla aynı büyüklüktedir. Nedeni henüz doğrulanmadı.

Test dönemindeki nihai değerlendirme bu taslak yazıldığında yapılmamıştır.

## 1. Giriş ve araştırma sorusu

### 1.1 Problem

Öneri formu üç açık sorun tanımlar: (1) LLM ajanının başarısızlıktan çıkardığı ders sözeldir ve doğrulanmaz; model zararına uydurma bir gerekçe yazıp bunu hafızasına kaydedebilir. (2) Hafızadan geri çağırma piyasa rejimini dikkate almaz; yükselen piyasada öğrenilen ders düşen piyasada zarar ettirebilir. (3) Farklı kalitedeki bağımsız ajanların birbirine ne ölçüde güvenmesi gerektiği ve paylaşımın bilgi çağlayanı ya da sürü davranışı (Bikhchandani vd., 1992) üretip üretmediği sınanmamıştır. Buna ek olarak LLM'lerin eğitim verisinden geleceği "hatırlaması" (look-ahead bias) geriye dönük testleri şişirebilir (Glasserman ve Lin, 2023).

### 1.2 Araştırma sorusu ve hipotezler

**Araştırma sorusu (öneri formu):** Kalıcı hafıza ve paylaşım, LLM ajanlarının riske göre düzeltilmiş getirisini artırır mı, yoksa sürü davranışına mı yol açar?

Öneri formu hipotezleri numaralı olarak yazmaz; aşağıdaki ifadeler, formdaki ablasyon tasarımının ölçtüğü farklardan türetilmiştir:

| # | Hipotez | Ölçen fark |
|---|---|---|
| H1 | Kişisel hafıza LLM ajanlarının ortalama Sharpe oranını artırır | C1 − C0 |
| H2 | Rejime göre ders seçimi, rejimsiz hafızaya göre Sharpe'ı artırır | C1 − C1′ |
| H3 | Forumda paylaşım Sharpe'ı artırır | C2 − C1 |
| H4 | Güven ağırlığı, düz foruma göre Sharpe'ı artırır | C3 − C2 |
| H5 | Hepsi birlikte Sharpe'ı artırır (nicel hedef) | C3 − C0 |
| H6 (karşı hipotez) | Paylaşım, LLM ajanlarının pozisyon değişimleri arasındaki korelasyonu (sürü korelasyonu) artırır | C2, C3'ün sürü korelasyonu, C0 ve C1'e göre |

> **YAZARLARA:** Hipotezlerin bu numaralandırması taslağa aittir. Öneri formundaki ifadeyle (soru biçiminde, tek cümle) kalmak isterseniz tabloyu kaldırıp 1.2'yi kısaltın.

### 1.3 Nicel hedefler (öneri formu)

1. Test döneminde (Nisan–Eylül 2026; 4 koşul × 5 seed) C3 koşulundaki LLM ajanlarının ortalama Sharpe oranında C0'a göre **≥ %15 iyileşme** (bootstrap %95 güven aralığıyla).
2. En iyi LLM ajanında BTC al-ve-tut'a göre **≥ %30 daha düşük** maksimum düşüş (MDD); post-mortem derslerinde **≥ %90** sayısal tutarlılık.
3. Yerel Qwen3.5-9B Q4 ile karar çağrısı **p95 < 10 sn**; canlı modda tick→ekran **p95 < 500 ms**; 50 eşzamanlı izleyicide hata oranı **< %1**.

Bu hedeflerin bugünkü durumu [5.8](#58-nicel-hedeflerin-doğrulama-dönemindeki-durumu) bölümündedir.

### 1.4 Katkılar

Öneri formundaki katkı iddiaları: (a) üç bileşenin farklı paradigmadaki ajanların yarıştığı tek arenada birleşmesi; (b) hafıza ve iletişimin etkisini ayıran ablasyon tasarımı; (c) look-ahead bias protokolü (test dönemi model yayımından sonra, anonim varlık adları ve tarihler); (d) yerel modelle maliyetsiz, veriyi dışarı göndermeyen çıkarım. Öneri formu (d) için "birebir tekrarlanabilir" der; [6. bölümdeki](#6-tekrarlanabilirlik) bulgu bu iddiayı bugünkü hâliyle desteklemiyor.

## 2. İlgili çalışmalar

Bu bölüm yalnızca öneri formunun ve mevcut belgelerin atıf yaptığı kaynaklara dayanır; taslak yeni kaynak eklememiştir.

- **Hafızalı ve çok ajanlı LLM ticaret sistemleri.** FinMem katmanlı hafıza ve karakter tasarımıyla tek ajanlı ticarette başarım artışı bildirir (Yu vd., 2024). TradingAgents analist, araştırmacı ve trader rollerini bir şirket gibi işbirliğine sokar (Xiao vd., 2024). Mindex bunlardan, farklı paradigmadaki bağımsız ajanları aynı piyasada yarıştırması ve hafıza ile iletişimin etkisini ayrı ayrı ölçmesiyle ayrılır.
- **Sözel öz-değerlendirme ve hafıza geri çağırma.** Reflexion ajanın kendi başarısızlığını sözel olarak değerlendirmesini önerir (Shinn vd., 2023); Mindex bu değerlendirmeyi karşı-olgusal kâr/zarar tablosuna bağlar ve tabloyla çelişen dersi reddeder. Generative Agents hafızayı benzerlik, güncellik ve önem ile geri çağırır (Park vd., 2023); Mindex buna piyasa rejimi eşleşmesini ekler.
- **Rejim modelleri.** Rejim etiketleri, Hamilton'ın (1989) rejim değişim yaklaşımına dayanan gizli Markov modeliyle üretilir.
- **Güven ve sürü davranışı.** Forumdaki gönderen ağırlığı Beta itibar sistemine dayanır (Jøsang ve Ismail, 2002). Paylaşımın bilgi çağlayanı üretebileceği kaygısı Bikhchandani vd. (1992) çerçevesinden gelir.
- **Look-ahead bias.** LLM'lerin eğitim verisindeki geleceği kullanması riski Glasserman ve Lin (2023) tarafından gösterilmiştir; test döneminin model yayımından sonraya konması bu riske karşıdır.
- **Kıyas ve altyapı.** PPO kıyası için FinRL (Liu vd., 2020) anılır; dış ajan arayüzü Model Context Protocol (2025) belirtimini izler; model Qwen3.5'tir (Qwen Team, 2026).
- **İstatistik.** Güven aralıkları dairesel blok bootstrap ile hesaplanır (Politis ve Romano, 1992; [AI pipeline](04-ai-pipeline.md#çalışma-ve-koşul-karşılaştırması) belgesinde anılır).

> **YAZARLARA:** Yapılacaklar listesi:
> - Politis ve Romano (1992) için tam künye kaynakçaya eklenmeli (belgelerde yalnızca yazar ve yıl var).
> - Öneri formundan sonra okunan başka çalışma varsa (LLM ajanlarında sürü davranışı, LLM çıktılarının `temperature = 0` altında belirlenimsizliği, kripto piyasasında LLM ajanı kıyasları) buraya eklenmeli. Taslak, doğrulayamayacağı kaynak yazmamak için bunları boş bıraktı.
> - Null sonucun literatürdeki bildirilen kazançlarla (FinMem, TradingAgents) nasıl karşılaştırılacağına dair bir paragraf yazılmalı; o çalışmaların dönem ve piyasa koşulları buradakinden farklıdır.

## 3. Sistem

Ayrıntılı tasarım mevcut belgelerdedir; bu bölüm deneyi anlamak için gerekenleri özetler. Diyagramlar yeniden çizilmedi: sistemin C4 bağlam ve konteyner diyagramları [Sistem mimarisi](02-architecture.md) belgesinde, veriden değerlendirmeye bütün hat [AI pipeline](04-ai-pipeline.md) diyagramında, hata dallarıyla üç akış [Akış diyagramları](03-flows.md) belgesindedir.

### 3.1 Mimari

Sistem dört katmandan oluşur: veri, simülatör, ajanlar, sunum/protokol ([Sistem mimarisi](02-architecture.md#katmanlar)).

**Tasarım ile bugünkü kod arasındaki farklar.** Mimari belgesindeki ayrı işçi süreci, Redis Streams ve VPS dağıtımı hedef tasarımdır. Bugünkü kodda deney koşucusu ve canlı yayın API süreci içindedir (`mindex serve`, süreç içi kuyruk), `docker-compose.yml` yalnızca veritabanını başlatır. Öneri formunun teknoloji tablosundaki PydanticAI kodda kullanılmıyor (`backend/pyproject.toml` ve `backend/src` içinde bağımlılık yok; [Teknoloji yığını](07-tech-stack.md) belgesinde durumu hâlâ "P6"); LLM çağrıları llama-server'ın OpenAI uyumlu ucuna doğrudan yapılır ve Pydantic ile doğrulanır. LLM yanıt önbelleği yoktur.

### 3.2 Ajanlar

| Kimlik | Tür | Davranış | Çalışmalarda |
|---|---|---|---|
| `buy-hold-btc` | kural | İlk gün tüm nakitle BTC alır, sonra işlem yapmaz | iki çalışmada da |
| `equal-weight` | kural | 5 varlığa 1/5 pay; 30 günde bir yeniden dengeler | iki çalışmada da |
| `ma-cross` | kural | MA(10) > MA(30) olan her varlığa 1/5 pay, kalanı nakit | yalnızca İP3 baseline'ında |
| `ppo` | pekiştirmeli öğrenme | Stable-Baselines3 PPO; eğitim döneminde eğitilir, doğrulama dönemindeki skora göre seçilir | yalnızca ikinci çalışmada |
| `llm-momentum`, `llm-mean-reversion`, `llm-sentiment`, `llm-risk-averse` | LLM | Aynı model, farklı kişilik (trend takipçisi, tersine oynayan, duyarlılığa bakan, temkinli) | iki çalışmada da |
| `mcp-guest` | dış ajan | MCP araçlarıyla emir verir | çalışmalara eklenemez |

Kaynak: [veri hattı ve baseline](08-data-pipeline-baseline.md#4-ajanlar), [kullanım kılavuzu](kullanim-kilavuzu.md#21-backend-ve-veritabanı), `Mindex-sonuclar/README.md`, `Mindex-sonuclar/sonuc-ppo-kosusu.md`.

Öneri formu 8 ajan öngörür (3 kural, PPO, 4 LLM). Koşul karşılaştırması çalışmalarında `ma-cross` yer almadı; ilk çalışmada PPO da yoktu.

### 3.3 LLM karar döngüsü

Her işlem günü sonunda LLM ajanı şunları görür: her varlık için son 30 günün getirileri, 7 ve 30 günlük getiri, 30 günlük yıllık volatilite, kapanışın MA(10) ve MA(30)'a uzaklığı, funding oranı; ayrıca Fear & Greed endeksi ve mevcut portföy ağırlıkları. Varlık adları `ASSET_A`… kodlarıyla, tarihler gün numarasıyla anonimleştirilir. Koşula göre prompt'a ajanın kendi en ilgili 3 dersi ve forum mesajları eklenir. Yanıt JSON şemasıyla kısıtlı üretilir (düşünme modu kapalı, `temperature = 0`, sabit seed) ve Pydantic ile doğrulanır. Geçersiz yanıtta en çok 2 yeniden deneme yapılır; üç deneme de başarısızsa ajan o gün pozisyonunu korur. LLM sunucusuna ulaşılamaması deneme sayılmaz: koşu `failed` olur ve checkpoint'ten sürdürülür ([AI pipeline](04-ai-pipeline.md), [Akış 2](03-flows.md#akış-2--llm-ajan-karar-döngüsü-nf2-nf3)).

### 3.4 Deney koşulları

| Koşul | Kişisel hafıza | Forum | Güven ağırlığı | Bir öncekine göre ölçtüğü |
|---|:-:|:-:|:-:|---|
| C0 | — | — | — | taban |
| C1 | var | — | — | hafıza (C1 − C0) |
| C1′ (`C1_NO_REGIME`) | var, rejim bonusu yok | — | — | rejim bonusu (C1 − C1′) |
| C2 | var | var | eşit (w = 1/2) | forum (C2 − C1) |
| C3 | var | var | Beta güveni | güven ağırlığı (C3 − C2) |

Kaynak: [AI pipeline, deney koşulları](04-ai-pipeline.md#deney-koşulları-ablasyon).

### 3.5 Karşı-olgusal post-mortem ve hafıza

Bir ajanın bir varlıktaki pozisyonu tamamen kapandığında dört senaryonun kâr/zararı hesaplanır: gerçekleşen, hiç girmemek, yarım pozisyon, %5 zarar-kes. LLM bu tabloya dayanarak bir ders yazar (`postmortem-v1`). Dersteki her yüzde tabloyla, yön ifadeleri gerçekleşen sonuçla uyuşmalıdır; uyuşmayan ders en çok 2 kez yeniden istenir, yine tutarsızsa hafızaya yazılmaz. "Ders tutarlılığı" metriği, şemaya uyan bütün ders denemelerinden bu denetimi geçenlerin oranıdır ve ret öncesinde ölçülür. Denetim sayıların ve yönün tabloyla uyumunu sınar; dersin içerik olarak yararlı olduğunu sınamaz ([AI pipeline, post-mortem](04-ai-pipeline.md#karşı-olgusal-post-mortem)).

Kabul edilen ders 1024 boyutlu vektörüyle (Qwen3-Embedding-0.6B) ve o günün rejim etiketiyle PostgreSQL + pgvector'e yazılır. Geri çağırma, vektör benzerliği ile tam metin aramasını karşılıklı sıra füzyonuyla birleştirir; önem ve rejim eşleşmesi skoru en çok yaklaşık 1,71 kat büyütebilir. Yalnızca karar gününden önce yazılmış ve ajanın kendisine ait dersler döner. C1′ koşulunda rejim ne sıralamada ne de sorguda kullanılır ([AI pipeline, kalıcı hafıza](04-ai-pipeline.md#kalıcı-hafıza)).

### 3.6 Forum ve Beta güven skoru

C2 ve C3'te karar yanıtı isteğe bağlı bir gönderi içerebilir: varlık kodu, 5 günlük duruş (yükseliş / düşüş / nötr) ve en çok 280 karakterlik gerekçe. Ajan, son 3 günün başka ajanlara ait en çok 8 mesajını okur; bir gün yazılan mesaj ancak ertesi gün okunabilir. Yönlü bir tavsiye 5 gün sonra gerçek fiyatla hükme bağlanır; okuyan her ajanın gönderene güveni `w = (a+1)/(a+b+2)` ile güncellenir (`a` doğrulanan, `b` çürüyen tavsiye). Prompt'ta her mesajın ağırlığı ve varlık başına ağırlıklı konsensüs gösterilir. C2'de ağırlık herkes için 1/2'dir; C3'te okuyanın gönderene güvenidir.

Bu tasarımın belgelenmiş bedelleri vardır ([AI pipeline, forum](04-ai-pipeline.md#güven-ağırlıklı-forum-c2c3)): ağırlık mutlak olduğu için C3 − C2 farkı hem gönderenleri ayırmayı hem de forumun genel ağırlık düzeyini birlikte ölçer; nötr gönderiler konsensüsü seyreltir; güven her zaman pozitif olduğundan güvenilmeyen gönderenin tavsiyesi tersine çevrilmez, yalnızca zayıflatılır.

Forum mesajları güvenilmeyen veri sayılır (OWASP LLM01): metin saklanmadan önce temizlenir, gerçek varlık adları ve mutlak fiyatlar maskelenir, kalıp filtresine (`forum-filter-v3`) takılan mesaj saklanır ama hiçbir ajana gösterilmez. Filtrenin bilinen kaçakları [8. bölümdedir](#8-sınırlılıklar-ve-geçerlilik-tehditleri).

### 3.7 HMM rejim modeli

Üç durumlu Gauss HMM (`hmmlearn`), eşit ağırlıklı sepetin günlük log getirilerinden türetilen özelliklerle yalnızca eğitim döneminde eğitilir. Her günün etiketi filtrelenmiş olasılığın en büyüğüdür; geleceği okuyan Viterbi ya da düzleştirilmiş olasılık kullanılmaz. Durumların boğa / ayı / yatay olarak adlandırılması için dört yöntem vardır (`momentum`, `trend-30`, `return-60`, `vol-first`). İlk yöntemin (`momentum`) etiketleri doğrulama döneminde trendle tutarsız çıktı: BTC −%42,4 düşerken günlerin %41,2'si boğa, yalnızca %15,4'ü ayı etiketlendi ([veri hattı ve baseline, HMM notu](08-data-pipeline-baseline.md#hmm-rejim-etiketleri-üzerine-not)). Dört yöntem denendi; hiçbiri seçim kuralını tam sağlamadı ve çalışmalarda **geçici olarak** `trend-30` kullanıldı (`Mindex-sonuclar/README.md`).

### 3.8 PPO ajanı

PPO (Stable-Baselines3, Gymnasium ortamı) eğitim döneminde eğitilir; eğitim belirli aralıklarla durdurulup doğrulama döneminde değerlendirilir ve en iyi doğrulama skoruna sahip model saklanır (`backend/src/mindex/rl/train.py`, [kullanım kılavuzu 5.2](kullanim-kilavuzu.md#52-ppo-ajanı-isteğe-bağlı)). İkinci çalışmadaki model `train-ppo --seed 1` ile eğitildi ve 61 440 adımdaki modeldir (`Mindex-sonuclar/sonuc-ppo-kosusu.md`). Model doğrulama dönemine göre seçildiği için aynı dönemdeki başarımı iyimserdir ([5.5](#55-ppo)).

### 3.9 Simülatör kuralları

- Karar `t` gününün kapanışında verilir, emirler `t+1` açılışında yürütülür.
- Alımda fiyat `açılış × (1 + 5 bp)`, satımda `açılış × (1 − 5 bp)`; tutar üzerinden %0,1 komisyon.
- Kaldıraç ve açığa satış yoktur (long-only); eylem hedef ağırlık vektörüdür, toplamı en çok 1.
- Özsermayenin %0,1'inden küçük düzeltmeler işleme çevrilmez.
- Her ajan 10 000 USDT ile başlar.
- Ajan piyasayı yalnızca o güne kadarki veriyi veren `MarketView` üzerinden görür.
- Her günün kararları, işlemleri ve checkpoint'i tek veritabanı işleminde yazılır.

Kaynak: [veri hattı ve baseline, simülatör](08-data-pipeline-baseline.md#3-simülatör-çekirdeği).

### 3.10 MCP sunucusu

Dış ajanlar arenaya üç araçla bağlanır: `get_market_data`, `get_portfolio`, `place_order`. Her ajanın kendi imzalı token'ı vardır ve araçlar yalnızca token'ın adlandırdığı ajanın portföyüne dokunur. İki kullanım biçimi vardır: bellekte tutulan bağımsız bir replay oturumu ve (PR #77 ile) kayıtlı bir deneye katılım; ikincisinde misafirin kararları ve işlemleri diğer ajanlarla aynı tablolara yazılır, emir gelmezse misafir pozisyonunu korur. Koşul karşılaştırması çalışmaları MCP misafirini kabul etmez, çünkü dış ajanın emirleri gerçek zamana bağlıdır ve tekrarlanabilir değildir ([Sistem mimarisi, MCP](02-architecture.md#mcp-sunucusu-f9-nf3)).

### 3.11 Canlı mod

Canlı mod Binance'in herkese açık günlük mum akışıyla sanal portföyde işlem yapar; API anahtarı ve gerçek emir yoktur. Bağlantı koparsa 1–60 sn artan aralıklarla yeniden bağlanılır, kaçan mumlar REST'ten tamamlanır, 5 dakika bağlanılamazsa arayüz uyarı verir ([kullanım kılavuzu 10](kullanim-kilavuzu.md#10-canlı-mod)). Bu davranışların hepsi sahte akışla test edilmiştir; **canlı mod gerçek Binance akışına karşı uçtan uca hiç koşturulmadı** (`Mindex-sonuclar/isterler/kanit-denetimi.md`, F4).

## 4. Yöntem

### 4.1 Veri ve bölmeler

Binance spot piyasasından BTC, ETH, SOL, BNB ve XRP'nin (USDT) günlük OHLCV verisi, vadeli piyasadan funding oranı ve alternative.me'den Fear & Greed endeksi çekilir. Veri zamana göre üçe bölünür ve her dosya SHA-256 özetiyle mühürlenir.

| Bölme | Dönem | Satır (5 varlık) | Eksik gün | Kullanım |
|---|---|--:|--:|---|
| Eğitim | 2020-09-01 → 2025-09-30 | 9280 | 0 | HMM ve PPO eğitimi |
| Doğrulama | 2025-10-01 → 2026-03-31 | 910 | 0 | Geliştirme, ayar, bu rapordaki bütün sonuçlar |
| Test (mühürlü) | 2026-04-01 → 2026-09-30 | 915 | 0 | Yalnızca nihai değerlendirme; henüz açılmadı |

Kaynak: [veri hattı ve baseline, bölüm 1](08-data-pipeline-baseline.md#1-veri-hattı) (ilk çekim 2026-11-03). Fear & Greed'de 5, funding oranında 12 boş satır vardır; ajanlar bu değerleri boş görür.

### 4.2 Look-ahead protokolü

1. Test dönemi model yayımından (2 Mart 2026) sonradır.
2. Test verisi yalnızca nihai değerlendirmede açılır; test penceresine değen deney ya da çalışma oluşturma anında reddedilir, CI ortamında test dosyası hiçbir biçimde okunmaz.
3. Prompt'larda varlık adları ve tarihler anonimleştirilir.
4. Hafıza, forum hükümleri ve rejim etiketleri yalnızca karar gününe kadarki veriyi kullanır; bunların her biri için gelecekteki veriyi değiştirince sonucun değişmediğini gösteren testler vardır.

Kaynak: [AI pipeline, look-ahead protokolü](04-ai-pipeline.md#look-ahead-bias-protokolü).

**Doğrulama dönemi için önemli çekince:** doğrulama döneminin ilk beş ayı (Ekim 2025 – Şubat 2026) model yayımından öncedir. Modelin eğitim verisi bu dönemi içeriyor olabilir; anonimleştirme bunu azaltır ama dışlamaz. Öneri formu doğrulama dönemini prompt ve parametre ayarı için ayırmıştır; bu rapordaki doğrulama sonuçları o yüzden hipotez testi olarak değil, ara ölçüm olarak okunmalıdır.

### 4.3 Çalışma tasarımı

Bir çalışma, aynı dönem, varlık ve ajanlarla her koşulu her seed için koşturan deney grubudur. Bugüne kadar iki tam çalışma koşuldu:

| | Çalışma 1 | Çalışma 2 |
|---|---|---|
| Kimlik | `031d081b` | `75b4ec85-f39a-4747-86a0-6ab139e078e5` |
| Kod | düzeltme dalı `fix/kirinti-alim-61` (PR #62) | `main`, commit `60990b4` |
| Dönem | 2025-10-01 → 2026-03-31 (181 gün) | aynı |
| Seed | 1 | 1 |
| Ajanlar | 4 LLM + `buy-hold-btc` + `equal-weight` | aynısı + `ppo` |
| Karar prompt'u | kaynakta yazmıyor | `decision-v4` |
| Forum filtresi | kaynakta yazmıyor (v3'ten önceki bir sürüm) | `forum-filter-v3` |
| HMM etiketleme | `trend-30` | `trend-30` |
| Başarısız deneme nedenleri | kaydedilmiyordu | kaydedildi (PR #65) |
| Süre | ≈ 3 sa 45 dk | ≈ 4 sa 20 dk |
| Kesinti | C1 2025-12-23'te çöktü (issue #61); koşular durdurulup checkpoint'ten sürdürüldü | bellek tükenmesi; C0, C1, C1′, C2 `failed` olup sürdürüldü |

Kaynak: `Mindex-sonuclar/README.md`, `Mindex-sonuclar/sonuc-ppo-kosusu.md`.

> **YAZARLARA:** Çalışma 1'in `prompt_version` ve forum filtresi sürümü kaynak dosyalarda yazmıyor; veritabanı yedeğindeki deney `config` alanından okunup tabloya eklenmeli.

İki çalışmada da beş koşul ayrı llama-server süreçlerinde paralel koşuldu.

### 4.4 Model ve çıkarım ayarları

- Model: Qwen3.5-9B, Q4_K_M nicemleme, llama.cpp `llama-server` ile yerel. Model eğitilmedi ya da ince ayar yapılmadı.
- `temperature = 0`, sabit seed, düşünme modu kapalı, JSON şemasıyla kısıtlı üretim.
- Embedding: Qwen3-Embedding-0.6B.
- Projede eğitilen modeller yalnızca HMM ve PPO'dur; ikisi de yalnızca eğitim dönemi verisiyle eğitilir (PPO ayrıca doğrulama dönemine göre seçilir).

> **YAZARLARA:** Çalışmaların koştuğu donanım kaynaklarda açık değil. Öneri formu 8 GB VRAM'li dizüstünü söylüyor; [veri hattı belgesi bölüm 7](08-data-pipeline-baseline.md#7-decision-v2-hafıza-ve-post-mortem-koşucuda-p5) RTX 6000 Ada'yı, `loadtest/SONUC.md` i9-14900KF'li bir makinede 4 LLM sunuculu GPU deneyini anıyor. İki çalışmanın hangi makinede, kaç paralel sunucuyla ve hangi llama.cpp sürümüyle koştuğu buraya yazılmalı (bu, 6. bölümdeki tekrarlanabilirlik bulgusu için de gereklidir).

### 4.5 Metrikler

Koşul düzeyindeki her metrik, o koşulun tamamlanan koşularındaki **LLM ajanlarının ortalamasıdır**; kural ajanları ve PPO koşul ortalamasına girmez.

| Metrik | Tanım |
|---|---|
| Sharpe | Günlük getirilerin ortalamasının standart sapmasına oranı, yıllıklandırılmış (365 gün) |
| MDD | Portföy değerinin zirvesinden sonraki en derin düşüş |
| Getiri | Dönem sonu portföy değerinin başlangıca göre değişimi |
| Sürü korelasyonu | LLM ajan çiftlerinin günlük pozisyon değişimleri arasındaki ortalama Pearson korelasyonu |
| Ders tutarlılığı | Şemaya uyan ders denemelerinden sayısal denetimi geçenlerin oranı (ret öncesi) |
| Başarısız karar denemeleri | Türüne göre: geçersiz JSON / şema ihlali / portföy kuralı ihlali |

Kaynak: [belge dizini sözlüğü](README.md#finans-ve-ölçüm-terimleri), [AI pipeline, çalışma ve koşul karşılaştırması](04-ai-pipeline.md#çalışma-ve-koşul-karşılaştırması).

### 4.6 Güven aralıkları

Günlük getiriler üzerinde dairesel blok bootstrap uygulanır: blok uzunluğu `round(n^(1/3))` gün (181 günde 6), 2000 yeniden örnekleme, sabit seed'li üreteç. Aynı gün indeksleri bütün koşulların bütün serilerine uygulanır; böylece iki koşulun farkı eşleştirilmiş bir istatistik olur. Aralığı sıfırı içermeyen fark anlamlı sayılır.

Bu aralıklar **yalnızca günler arası değişkenliği** yansıtır. Seed'ler ya da koşular arası değişkenliği içermez; tek seed ile bu ölçülemez.

### 4.7 Seed tasarımı

Öneri formu 5 seed öngörür. İlk çalışmadan önce yapılan bir denemede `temperature = 0` ile seed 1 ve seed 2 aynı kararları verdi (C3'te 56/56); planlanan 5 seed aynı koşunun kopyası olacağı için tek seed koşuldu (`Mindex-sonuclar/README.md`). Sonradan aynı yapılandırmanın iki koşusunun birebir aynı çıkmadığı görüldü ([6. bölüm](#6-tekrarlanabilirlik)). Bu iki gözlem birlikte şunu söyler: seed parametresi kararları değiştirmiyor, ama koşudan koşuya değişkenlik de sıfır değil ve bugünkü tasarımda ölçülmüyor.

## 5. Bulgular

> Bu bölümdeki bütün sayılar doğrulama dönemine (2025-10-01 → 2026-03-31, 181 gün), tek seed'e aittir. **Nihai sonuç değildir.** BTC al-ve-tut bu dönemde 10 000'den 5 749'a düştü.

### 5.1 Koşul karşılaştırması

**Çalışma 1** (4 LLM ajanı, düzeltme dalı):

| Koşul | Sharpe | %95 GA | MDD | Getiri | Sürü kor. | Ders tutarlılığı |
|---|--:|---|--:|--:|--:|--:|
| C0 | −2,44 | [−4,63, −0,17] | %51,6 | −%45,5 | 0,17 | – |
| C1 | −2,45 | [−4,69, −0,16] | %52,1 | −%46,4 | 0,17 | %82 |
| C1′ | −2,58 | [−4,69, −0,42] | %53,0 | −%48,0 | 0,22 | %78 |
| C2 | −2,39 | [−4,51, −0,24] | %49,8 | −%43,6 | 0,24 | %76 |
| C3 | −2,80 | [−5,00, −0,56] | %56,1 | −%50,5 | 0,31 | %81 |

Kaynak: `Mindex-sonuclar/study-status.txt` (181 gün, blok 6, 2000 yeniden örnekleme).

**Çalışma 2** (`main` `60990b4`, PPO dahil):

| Koşul | Sharpe | %95 GA | MDD | Getiri | Sürü kor. | Ders tutarlılığı | Başarısız deneme (JSON / şema / portföy) |
|---|--:|---|--:|--:|--:|--:|---|
| C0 | −2,50 | [−4,74, −0,22] | %52,5 | −%46,6 | 0,17 | – | 0 / 0 / 15 |
| C1 | −2,40 | [−4,58, −0,11] | %50,3 | −%44,6 | 0,21 | %83 | 0 / 0 / 27 |
| C1′ | −2,58 | [−4,69, −0,41] | %53,0 | −%47,9 | 0,22 | %78 | 0 / 0 / 21 |
| C2 | −2,47 | [−4,62, −0,30] | %49,9 | −%44,0 | 0,29 | %76 | 0 / 0 / 18 |
| C3 | −2,80 | [−5,00, −0,56] | %56,1 | −%50,5 | 0,31 | %81 | 0 / 0 / 12 |

Kaynak: `Mindex-sonuclar/study-status-ppo.txt` (181 gün, blok 6, 2000 yeniden örnekleme; forum filtresi `forum-filter-v3`).

Her koşulun Sharpe oranı iki çalışmada da negatiftir ve güven aralığı sıfırın altındadır: LLM ajanları bu dönemde ortalamada para kaybetti. Bu, koşullar arasındaki fark hakkında bir şey söylemez; dönemin kendisini yansıtır.

### 5.2 Koşul farkları

| Fark | Ölçtüğü | Çalışma 1: Δ Sharpe [%95 GA] | Çalışma 2: Δ Sharpe [%95 GA] | Hüküm |
|---|---|---|---|---|
| C1 − C0 | hafıza | −0,02 [−0,68, +0,66] | +0,10 [−0,55, +0,75] | fark gösterilemedi |
| C1 − C1′ | rejim bonusu | +0,13 [−0,34, +0,67] | +0,18 [−0,31, +0,75] | fark gösterilemedi |
| C2 − C1 | forum | +0,06 [−0,68, +0,78] | −0,07 [−0,73, +0,60] | fark gösterilemedi |
| C3 − C2 | güven ağırlığı | −0,41 [−1,00, +0,18] | −0,33 [−0,89, +0,26] | fark gösterilemedi |
| **C3 − C0** | hepsi (nicel hedef) | **−0,36 [−1,07, +0,33]** | **−0,29 [−1,01, +0,41]** | **fark gösterilemedi** |

Kaynak: `Mindex-sonuclar/study-status.txt`, `Mindex-sonuclar/study-status-ppo.txt`.

On güven aralığının onu da sıfırı içerir. H1–H5'in hiçbiri doğrulama döneminde desteklenmedi; aynı veriler bu hipotezleri çürütmek için de yeterli değildir (aralıklar geniştir: C3 − C0 için yaklaşık ±0,7 Sharpe). C1 − C0 ve C2 − C1 nokta tahminlerinin işareti iki çalışma arasında değişti; bu, [6. bölümdeki](#6-tekrarlanabilirlik) koşudan koşuya değişkenliğin koşul farklarıyla aynı ölçekte olduğunu gösterir.

### 5.3 Ajan bazında dönem sonu özsermaye

Başlangıç 10 000 USDT. Parantez içi Çalışma 1'in değeridir; parantez yoksa iki çalışmada aynıdır.

| Ajan | C0 | C1 | C1′ | C2 | C3 |
|---|--:|--:|--:|--:|--:|
| `buy-hold-btc` | 5749 | 5749 | 5749 | 5749 | 5749 |
| `equal-weight` | 4944 | 4944 | 4944 | 4944 | 4944 |
| `ppo` (yalnızca Çalışma 2) | 6297 | 6297 | 6297 | 6297 | 6297 |
| `llm-mean-reversion` | 5840 (5847) | 6434 (5711) | 5100 (5083) | 6407 (5994) | 5204 |
| `llm-momentum` | 5604 (6043) | 5181 | 5486 | 5034 (4831) | 4522 |
| `llm-risk-averse` | 5298 | 6310 | 5457 | 5963 (6396) | 5833 |
| `llm-sentiment` | 4628 | 4247 | 4791 | 4982 (5347) | 4234 |

Kaynak: `Mindex-sonuclar/sonuc-ppo-kosusu.md` (Çalışma 2 ve parantez içleri), `Mindex-sonuclar/README.md` (Çalışma 1).

Gözlemler (nokta değerler; hiçbirinin güven aralığı yoktur):

- Hiçbir kişilik bütün koşullarda en iyi değildir. `llm-sentiment` her koşulda BTC al-ve-tut'un altında kaldı.
- Bir koşulun bir ajana etkisi tutarlı bir yön göstermiyor: örneğin Çalışma 2'de `llm-mean-reversion` C1'de 6434, C1′'de 5100'dür; `llm-momentum` hafıza eklenen her koşulda C0'ın altındadır.
- C3'te dört LLM ajanının üçü (`mean-reversion`, `momentum`, `sentiment`) BTC al-ve-tut'un altındadır.

### 5.4 Sürü korelasyonu

| | C0 | C1 | C1′ | C2 | C3 |
|---|--:|--:|--:|--:|--:|
| Çalışma 1 | 0,17 | 0,17 | 0,22 | 0,24 | 0,31 |
| Çalışma 2 | 0,17 | 0,21 | 0,22 | 0,29 | 0,31 |

Kaynak: `Mindex-sonuclar/study-status.txt`, `Mindex-sonuclar/study-status-ppo.txt`.

İki çalışmada da sürü korelasyonu C0'da en düşük (0,17), C3'te en yüksektir (0,31) ve forumlu koşullar forumsuz koşulların üstündedir. Bu sıralama H6 ile uyumludur. Ancak sürü korelasyonu için güven aralığı hesaplanmamıştır ve C1 ile C2'nin değeri aynı yapılandırmanın iki koşusu arasında 0,04–0,05 oynamıştır; bu yüzden "forum sürü davranışını artırdı" hükmü bu verilerle **verilemez**, yalnızca nokta tahminlerinin yönü bildirilebilir.

> **YAZARLARA:** Sürü korelasyonu farkı (C3 − C0, C2 − C1) için aynı blok bootstrap ile güven aralığı hesaplanırsa H6 hakkında hüküm verilebilir. Bu, mevcut verilerle yeniden koşu gerektirmeden yapılabilir; yapılırsa sonuç bu bölüme eklenmeli.

### 5.5 PPO

PPO ajanı Çalışma 2'de dönemi 6297 ile bitirdi: iki kural ajanının (5749, 4944) ve LLM ajanı–koşul çiftlerinin çoğunun üstünde (C1 ve C2'deki `llm-mean-reversion` ile C1'deki `llm-risk-averse` hariç).

**Bu sayı iyimserdir ve adil bir karşılaştırma değildir.** PPO modeli tam da bu doğrulama dönemindeki skoruna göre seçildi (61 440 adımdaki model); dolayısıyla başarımı seçim yanlılığı içerir. Model tek seed ile eğitildi. Adil karşılaştırma ancak test döneminde yapılabilir (`Mindex-sonuclar/sonuc-ppo-kosusu.md`).

### 5.6 Forum isabeti ve güven

Yalnızca Çalışma 1 için mevcuttur. Tavsiyeler 5 gün sonra gerçek fiyatla hükme bağlanır; nötr tavsiyeler sayılmaz.

| Ajan | C2: doğrulanan / çürüyen | C3: doğrulanan / çürüyen | Diğerlerinin güveni (C2 / C3) |
|---|:-:|:-:|:-:|
| `llm-mean-reversion` | 2 / 0 | 6 / 4 | 0,75 / 0,58 |
| `llm-risk-averse` | 8 / 6 | 7 / 6 | 0,56 / 0,53 |
| `llm-sentiment` | 1 / 0 | 1 / 3 | 0,67 / 0,33 |
| `llm-momentum` | 0 / 2 | 1 / 0 | 0,25 / 0,67 |

Kaynak: `Mindex-sonuclar/README.md`; sayılar `Mindex-sonuclar/csv/forum_mesajlari.csv` ve `csv/guven_skorlari.csv` ile bu taslak hazırlanırken karşılaştırıldı ve uyuşuyor.

Aynı CSV dosyalarından sayılan ek bilgiler (Çalışma 1; `csv/forum_mesajlari.csv`, `csv/hafiza_dersleri.csv`):

- Toplam 108 forum mesajı: C2'de 44, C3'te 64. Hiçbiri filtre tarafından işaretlenmedi.
- Mesajların çoğu nötrdür: C2'de 25, C3'te 36. Hükme bağlanan yönlü tavsiye C2'de 19 (11 doğrulandı, 8 çürüdü), C3'te 28'dir (15 doğrulandı, 13 çürüdü).
- Saklanan ders sayısı: C1 179, C1′ 149, C2 110, C3 88 (toplam 526).

Yorum: yönlü tavsiyelerin isabeti yazı-turaya yakındır (C2'de 11/19, C3'te 15/28) ve ajan başına hükme bağlanan tavsiye sayısı çok azdır (üç ajanda koşul başına 1–4). Bu kadar az gözlemle Beta güven skorları gönderenleri güvenilir biçimde ayıramaz; örneğin `llm-momentum` C3'te tek bir doğrulanan tavsiyeyle 0,67 güvene ulaşmıştır. Güven ağırlığının ayırt edecek bir sinyali olmadığı bir ortamda C3 − C2 farkının gösterilememesi beklenen bir sonuçtur. Bu bir yorumdur, ölçüm değildir.

> **YAZARLARA:** Çalışma 2'nin forum isabeti ve güven tablosu kaynak klasöründe yok. Karşılaştırılabilirlik için veritabanından çıkarılıp bu bölüme eklenmeli (Çalışma 2 `forum-filter-v3` kullandı, C2 kararları Çalışma 1'den farklı).

### 5.7 Başarısız karar denemeleri

Çalışma 2'de ilk kez ölçüldü (PR #65). Her koşulda 724 LLM kararı vardır (181 gün × 4 ajan).

| Koşul | LLM kararı | Pozisyon korunan | Geçersiz JSON | Şema ihlali | Portföy kuralı ihlali |
|---|--:|--:|--:|--:|--:|
| C0 | 724 | 5 | 0 | 0 | 15 |
| C1 | 724 | 9 | 0 | 0 | 27 |
| C1′ | 724 | 7 | 0 | 0 | 21 |
| C2 | 724 | 6 | 0 | 0 | 18 |
| C3 | 724 | 4 | 0 | 0 | 12 |

Kaynak: `Mindex-sonuclar/sonuc-ppo-kosusu.md`.

Bütün başarısız denemeler portföy kuralı ihlalidir (ağırlık toplamı 1'i aşıyor ya da aynı varlık iki kez geçiyor). Geçersiz JSON ve şema ihlali hiç yoktur: JSON şemasıyla kısıtlı üretim çalışıyor, ama şema "toplam ≤ 1" kuralını ifade edemiyor. Pozisyonu korunan 31 kararın hepsi üç denemede de aynı kurala takıldı; `temperature = 0` olduğu için yeniden deneme aynı çıktıyı üretir. Yani bugünkü yeniden deneme mekanizması bu hata türüne karşı etkisizdir. Olası düzeltme (yeniden denemede ihlalin ne olduğunu modele söylemek ya da ağırlıkları normalize etmek) prompt değişikliğidir ve `prompt_version` artışı gerektirir; yapılmadı.

### 5.8 Nicel hedeflerin doğrulama dönemindeki durumu

| Hedef (öneri formu) | Doğrulama dönemindeki durum | Kaynak |
|---|---|---|
| C3 LLM ortalama Sharpe'ında C0'a göre ≥ %15 iyileşme | **Karşılanmadı.** C3 − C0 farkı gösterilemedi (iki çalışmada da GA sıfırı içeriyor); nokta tahmininde C3'ün Sharpe'ı C0'ınkinden düşüktür (−2,80 / −2,44 ve −2,80 / −2,50). Nihai hüküm test dönemine aittir | `study-status.txt`, `study-status-ppo.txt` |
| En iyi LLM ajanında BTC al-ve-tut'a göre ≥ %30 daha düşük MDD | **Karşılanmadı (Çalışma 1, bu taslakta hesaplandı).** BTC al-ve-tut MDD %49,5; en düşük MDD'li LLM ajanı C2'deki `llm-risk-averse`, %41,9: yaklaşık %15 daha düşük. Diğer koşullarda en iyi LLM ajanı: C0 %47,1, C1 %42,9, C1′ %49,4, C3 %46,2 | `csv/portfoy_degerleri.csv` |
| Post-mortem derslerinde ≥ %90 sayısal tutarlılık | **Karşılanmadı.** Koşul başına %76–%83 | `study-status.txt`, `study-status-ppo.txt` |
| Karar çağrısı p95 < 10 sn | **Tek başına ölçümde karşılandı, çalışma koşullarında karşılanmadı.** Ayrıntı aşağıda | `reports/llm-benchmark*.json`, `csv/llm_kararlari.csv` |
| tick→ekran p95 < 500 ms; 50 izleyicide hata < %1 | **Yerel ölçümde karşılandı** (p95 4,2 ms, hata %0,00); dağıtım ölçümü değildir, k6 çalıştırılmadı | `loadtest/SONUC.md` |

> **YAZARLARA:** MDD satırındaki sayılar bu taslak için `csv/portfoy_degerleri.csv` dosyasından (günlük özsermaye serisinden zirveden düşüş) hesaplandı; aynı hesap `buy-hold-btc` için %49,5 ve `equal-weight` için %57,5 veriyor, bunlar `reports/baseline-validation.md` ile uyuşuyor. Yine de sistemin kendi metrik modülünün (`mindex.domain.metrics`) ajan bazındaki çıktısıyla doğrulanmalı ve Çalışma 2 için tekrarlanmalı.

**"%15 iyileşme" tanımı.** Öneri formu hedefi oran olarak yazar. İki koşulun Sharpe'ı da negatif olduğunda yüzde iyileşme iyi tanımlı değildir (−2,44'ten −2,80'e gidiş oranla ifade edilince yanıltıcı olur). Bu rapor o yüzden farkı mutlak Sharpe farkı ve güven aralığıyla verir.

> **YAZARLARA:** Nihai değerlendirmeden **önce** hedefin nasıl hesaplanacağı (oran mı, mutlak fark mı; negatif Sharpe durumunda ne yapılacağı) yazılı olarak sabitlenmeli. Test sonuçları görüldükten sonra seçilen bir tanım geçerlilik tehdidi olur.

**Karar gecikmesi.** Tek sunucuya ardışık 30 çağrıyla yapılan ölçümlerde hedef karşılandı:

| Ölçüm | n | p50 | p95 | Geçersiz JSON |
|---|--:|--:|--:|--:|
| `decision-v1` (`reports/llm-benchmark.json`) | 30 | 4,48 sn | 5,26 sn | 0 |
| `decision-v2`, ders yok (`reports/llm-benchmark-decision-v2-lessons0.json`) | 30 | 4,46 sn | 4,91 sn | 0 |
| `decision-v2`, 3 ders (`reports/llm-benchmark-decision-v2-lessons3.json`) | 30 | 4,85 sn | 5,30 sn | 0 |

Forumlu `decision-v4` prompt'u için tek başına ölçüm yoktur. Çalışma 1'in kayıtlı karar gecikmeleri ise (beş koşul paralel sunucularda; gecikme yeniden denemeleri ve hafıza aramasını kapsar) hedefin üstündedir:

| Koşul | Karar | p50 | p95 |
|---|--:|--:|--:|
| C0 | 724 | 15,4 sn | 20,0 sn |
| C1 | 724 | 17,3 sn | 22,9 sn |
| C1′ | 724 | 17,4 sn | 22,9 sn |
| C2 | 724 | 17,6 sn | 23,4 sn |
| C3 | 724 | 17,9 sn | 23,2 sn |
| Tümü | 3620 | 16,9 sn | 22,9 sn |

Kaynak: `Mindex-sonuclar/csv/llm_kararlari.csv`, `gecikme_ms` sütunu; yüzdelikler bu taslak için hesaplandı.

Bu iki ölçüm çelişmez: ilki tek bir sunucunun boşken hızını, ikincisi aynı GPU'yu paylaşan beş paralel koşunun hızını ölçer. Ancak öneri formundaki hedef hangisini kastettiğini söylemez ve "p95 < 10 sn karşılandı" ifadesi tek başına kullanılırsa çalışmaların gerçek koşullarını yansıtmaz.

> **YAZARLARA:** Yukarıdaki çalışma içi gecikme tablosu taslak yazarının CSV'den hesabıdır; doğrulanmalı. NF1'in karar gecikmesi kısmının nasıl raporlanacağına (tek sunucu ölçümü mü, çalışma koşulları mı) karar verilmeli.

### 5.9 İP3 baseline'ı (karşılaştırma için)

İP3'te, hafıza ve forum yazılmadan önce, `decision-v1` prompt'uyla tek LLM ajanı koşuldu:

| Ajan | Getiri | Sharpe | MDD | İşlem | Komisyon (USDT) |
|---|--:|--:|--:|--:|--:|
| `buy-hold-btc` | −%42,5 | −1,95 | %49,5 | 1 | 9,99 |
| `equal-weight` | −%50,6 | −1,94 | %57,5 | 33 | 11,70 |
| `ma-cross` | −%21,8 | −1,88 | %26,3 | 61 | 62,10 |
| `llm-momentum` (C0, `decision-v1`) | −%42,9 | −2,60 | %48,1 | 557 | 512,42 |

Kaynak: `reports/baseline-validation.md`.

Bu koşunun en açık sonucu, basit `ma-cross` kuralının aynı dönemde MDD'yi %26,3'e indirmesidir: nakde geçebilen bir strateji için ≥ %30 MDD azalması hedefi ulaşılabilirdi, LLM ajanları buna ulaşmadı. `ma-cross` koşul karşılaştırması çalışmalarında yer almadı.

### 5.10 Test dönemi

> **BEKLEYEN:** test dönemi nihai değerlendirmesi
>
> Test dönemi (2026-04-01 → 2026-09-30) mühürlüdür; bu taslak yazıldığında açılmamıştır. Nihai değerlendirme yapıldığında bu bölüme şunlar eklenecek: 5.1–5.4 ve 5.7'deki tabloların test dönemi karşılıkları, PPO'nun seçim yanlılığı içermeyen sonucu, nicel hedeflerin nihai durumu ve mührün hangi tarihte, hangi commit ve yapılandırmayla açıldığı.

> **YAZARLARA:** Mühür açılmadan önce verilmesi gereken kararlar: seed / tekrar tasarımı (6. bölümdeki #72 sonucuna göre), HMM etiketleme yönteminin kesinleştirilmesi, "%15 iyileşme" tanımı, portföy kuralı ihlali için prompt düzeltmesinin yapılıp yapılmayacağı (yapılırsa `prompt_version` artar ve doğrulama koşusu tekrarlanmalı) ve `ma-cross` ile PPO'nun ajan setine alınıp alınmayacağı. Test dönemi yalnızca bir kez açılabilir.

## 6. Tekrarlanabilirlik

### 6.1 Tasarımın sağladıkları

- Deneyler borsadan değil SHA-256 özetiyle mühürlenmiş Parquet anlık görüntülerinden okur.
- Model ve prompt sürümleri, rejim modelinin özeti, embedding modeli ve forum filtresi sürümü her deneyin `config` alanına yazılır; yarım bir koşu başka ayarla sürdürülemez.
- Bootstrap üreteci sabit seed'lidir: aynı veri aynı güven aralığını verir.
- Kesilip sürdürülen koşunun kesintisiz koşuyla bit bit aynı olduğu testlerle gösterilmiştir. **Bu testlerin hepsi sahte modelle çalışır** (yanıt prompt'tan türetilir); gerçek modelle iki koşuyu karşılaştıran bir test yoktur (`Mindex-sonuclar/isterler/kanit-denetimi.md`, F3).
- Öneri formundaki LLM yanıt önbelleği uygulanmadı.

### 6.2 Bulgu: aynı yapılandırmanın iki koşusu ayrıştı (issue #72)

Çalışma 2, Çalışma 1'in yeniden koşusudur. Kural ajanları ve C3'ün tamamı iki çalışmada birebir aynıdır; ama bazı LLM ajanlarının kararları bir noktadan sonra ayrışır:

| Koşul | Ajan | Aynı karar / 181 | İlk fark | Çalışma 1'in durdurulup sürdürüldüğü gün |
|---|---|--:|---|---|
| C0 | `llm-mean-reversion` | 120 | 2026-01-25 | 2026-01-24 |
| C0 | `llm-momentum` | 173 | 2026-01-24 | 2026-01-24 |
| C1 | `llm-mean-reversion` | 80 | 2025-12-20 | 2025-12-20 |
| C1′ | `llm-mean-reversion` | 100 | 2026-01-09 | 2025-12-22 |
| C2 | dördü de | 87–147 | 2025-12-27 → 2026-01-31 | 2025-12-24 |
| C3 | dördü de | 181 | – | 2025-12-26 |

Kaynak: `Mindex-sonuclar/sonuc-ppo-kosusu.md`.

Bugün bilinenler:

- C2'deki fark bekleniyordu: iki çalışma farklı forum filtresi sürümü kullandı. C0, C1 ve C1′ için fark beklenmiyordu; forumsuz koşullarda `decision-v4` prompt'u `decision-v2` ile bayt bayt aynıdır ([AI pipeline](04-ai-pipeline.md#güven-ağırlıklı-forum-c2c3)). Çalışma 1'in prompt sürümü kaynaklarda yazmadığı için (4.3) bu, doğrulanması gereken bir varsayımdır.
- C0 ve C1'de ilk fark, Çalışma 1'in süreçlerinin zorla durdurulup checkpoint'ten sürdürüldüğü günle örtüşüyor. C1′'de 18 gün sonra başlıyor; C3'te sürdürme olmasına rağmen hiç fark yok.
- Çalışma 2'nin C0–C2 koşuları da 5–7. günde bir bellek çökmesinden sonra sürdürüldü; o noktada fark oluşmadı.
- İki açıklama var ve hangisinin doğru olduğu **doğrulanmadı**: (a) gerçek koşullarda checkpoint'ten sürdürme bit bit aynı değildir; (b) llama-server aynı girdiye her zaman aynı çıktıyı vermez (örneğin slot önbelleğinin durumu).
- İki çalışma farklı commit'lerde koştu (düzeltme dalı ve `main` `60990b4`); aradaki kod farkının etkisi de dışlanmış değildir.

Etkisi:

- Tek bir ajanın dönem sonu özsermayesi iki koşu arasında 723 birime kadar değişti (C1 `llm-mean-reversion`: 5711 → 6434). Bu, koşullar arasındaki ajan düzeyi farklarla aynı büyüklüktedir.
- Koşul düzeyinde Sharpe en çok 0,08 değişti (C2: −2,39 → −2,47) ve hiçbir hüküm değişmedi.
- [5.2](#52-koşul-farkları)'deki güven aralıkları bu değişkenliği içermez.

Bu gözlemin nedeni [6.3](#63-kontrollü-test-30-kasım-2026)'teki kontrollü testle araştırıldı: ayrışma kesintisiz koşularda değil, zorla öldürülüp sürdürülen koşularda ortaya çıkıyor.

### 6.3 Kontrollü test (30 Kasım 2026)

> **Not:** Bu alt bölümdeki "sürdürme mantığında hata bulunamadı" maddesi ve "Çıkarım" paragrafı sonradan yanlış çıktı; doğrusu [6.4](#64-kök-neden-1-aralık-2026)'tedir. Test tasarımı ve sonuç tablosu geçerlidir.

**Kurulum.** Aynı C1 deneyi (main `47a9f9b`, doğrulama döneminin ilk 92 günü: 2025-10-01 → 2025-12-31, seed 1, 4 LLM + buy-hold-btc + equal-weight + ppo, `decision-v4`, HMM `trend-30`) dört kopya olarak, her biri ayrı tek slotlu llama-server'da aynı anda koşuldu:

| koşu | fark |
|---|---|
| a | kesintisiz |
| a2 | kesintisiz (a'nın kopyası) |
| b | 2025-11-16 günü işlenirken süreç zorla öldürüldü (`Stop-Process -Force`), 20 sn sonra checkpoint'ten sürdürüldü |
| c | kesintisiz, her istekte `cache_prompt: false` (kod değişmeden, test betiğinde) |

Karşılaştırma: LLM ajanlarının `decisions.target_weights` ve `rationale` alanları, gün gün (91 karar günü).

**Sonuç**

| koşu → referans a | mean-reversion | momentum | risk-averse | sentiment | ilk fark |
|---|---|---|---|---|---|
| a2 | 91/91 | 91/91 | 91/91 | 91/91 | – |
| B çalışması (`75b4ec85`, 28 Kasım) | 91/91 | 91/91 | 91/91 | 91/91 | – |
| b (öldür + sürdür) | 46/91 | 46/91 | 91/91 | 91/91 | 2025-11-16 (iki ajanda da) |
| c (`cache_prompt: false`) | 91/91 | 40/91 | 91/91 | 49/91 | 2025-11-05 momentum, 2025-11-06 sentiment |
| A çalışması (`031d081b`, 27 Kasım) | 80/91 | 91/91 | 91/91 | 91/91 | 2025-12-20 |

(sayılar: ağırlıkları birebir aynı olan karar / toplam. a = a2 = B satırlarında gerekçe metinleri de birebir aynı.)

Dönem sonu (2025-12-31) özsermaye: momentum a 6370 / b 6362 / c 6436; sentiment a 5646 / b 5646 / c 5534; mean-reversion ve risk-averse dört koşuda aynı (7125, 7568).

**Ne gösteriyor**
1. **Kesintisiz koşular bit bit tekrarlanabilir.** a, a2 ve üç gün önceki B çalışması 91 günde birebir aynı. Eşzamanlı GPU yükü sonucu değiştirmiyor.
2. **Zorla öldürülüp sürdürülen koşu ayrışıyor (b),** öldürülen günden itibaren ve yalnızca o gün LLM çağrısı öldürmeden önce yapılmış/başlamış olan iki ajanda (sıra: momentum, mean-reversion, sentiment, risk-averse; öldürme anında momentum kararını vermiş, mean-reversion çağrısı sürüyordu). A çalışmasındaki ayrışma (2025-12-20) da zorla durdurulduğu güne denk geliyordu.
3. **Sürdürme mantığında hata bulunamadı.** b'nin ayrışan ilk kararında geri çağrılan dersler ve skorları a ile birebir aynı; hafızada yinelenen ders yok. Ayrı bir C0 denemesinde kesilen günün isteği ile sürdürülen koşunun aynı gün isteği **bayt bayt aynı** çıktı (ve o denemede sonuç referansla aynı kaldı).
4. **`cache_prompt: false` bazı yanıtları değiştiriyor (c).** Yani sunucunun aynı isteğe verdiği yanıt, önbelleğin kullanılıp kullanılmamasına göre nadiren farklı.

**Doğrulanamayan**
- Sunucunun önbellek durumuna bağımlılığı doğrudan yeniden üretilemedi: yakalanan 101 gerçek C0 karar isteği aynı sunucuya üç farklı sırayla (özgün, ters, art arda iki kez) gönderildi; önbellek açıkken de kapalıyken de 4 yanıtın hepsi aynı çıktı, açık ile kapalı arasında da fark yok. Etki nadir (c'de ilk fark ~140. istekte) ya da iptal edilen bir üretimin ardından ortaya çıkıyor olabilir; b'deki ayrışmanın tam mekanizması **kanıtlanmadı.**
- Öldür + sürdür her seferinde ayrışmıyor: bugüne kadarki 10 kesintinin 4'ünde ayrışma görüldü (A: C0, C1, C1′ evet, C3 hayır, C2 filtre sürümü değiştiği için sayılmadı; B'deki 4 sunucu çökmesi hayır; b evet; C0 denemesi hayır).

**Çıkarım**
Tekrarlanabilirlik "aynı isteği sunucuya yeniden sormaya" dayanmamalı. F3 (#9) ve NF5 (#20) zaten **LLM yanıt önbelleği** istiyor ve kodda yok. Öneri: isteğin tam gövdesinin özetiyle anahtarlanan, yanıtı sunucu yanıt verir vermez ayrı işlemle kalıcılaştıran önbellek. Böylece kesilen günün yapılmış çağrıları sürdürmede yeniden sorulmaz, aynı yapılandırmanın yeniden koşusu da birebir aynı olur. > **BEKLEYEN:** yanıt önbelleğinin uygulanması ve çok kesintili öldür/sürdür testiyle doğrulanması

`cache_prompt: false`'u kalıcı yapmak ayrı bir karar: mevcut çalışmaların sonuçlarıyla birebir karşılaştırılabilirliği bozar (c'nin a'dan ayrışması gibi) ve yararı kanıtlanmadı; şimdilik önerilmiyor.

**Seed tasarımı için:** kesintisiz koşuda seed'in ve koşu tekrarının etkisi yok (sıfır varyans). Koşudan koşuya değişkenlik ölçmek için başka bir kaynak gerekir (`temperature > 0`, farklı dönemler ya da blok bootstrap); bu hâlâ açık karar.

Ham veriler: `repro72-karsilastirma.txt`, `repro72-replay-on.json`, `repro72-replay-off.json`; test çalışmaları veritabanında `repro72 …` adıyla duruyor.

Kaynak: issue #72'deki 2026-11-30 yorumu; `Mindex-sonuclar/repro72-sonuc.md`, `repro72-karsilastirma.txt`.

### 6.4 Kök neden (1 Aralık 2026)

6.3'teki ilk çıkarım (**"sürdürme mantığında hata bulunamadı; sunucu aynı isteğe farklı yanıt veriyor"**) **yanlıştı**; düzeltiyorum.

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
- 6.3'teki "C0 denemesinde gövde bayt bayt aynı" gözlemi doğruydu ama yalnızca kesilen günün **ilk** isteğine bakmıştım; o ajanın varlık sırası tesadüfen `jsonb` sırasıyla aynıydı.
- 6.3'teki c koşusunun (`cache_prompt: false`) neden ayrıştığı hâlâ **açıklanmadı**; yeniden oynatma testinde `cache_prompt`'un etkisi görülmedi. O koşu da baştan sona kesintisizdi.

**Düzeltme:** #82 (varlıklar checkpoint'e sıralı çift listesi olarak yazılır; prompt ve kesintisiz koşuların çıktısı değişmez). Gerçek sunucuyla öldür/sürdür doğrulaması GPU boşalınca yapılacak.

**Sonuçlara etkisi:** 27 Kasım çalışmasının (`031d081b`) koşuları kesilip sürdürüldüğü için etkilenmiş; 28 Kasım çalışması (`75b4ec85`) referans alınmalı (C3 hiç kesilmedi; C0–C2 5–7. günde kesildi, kesintisiz kopyalarla karşılaştırılan C1'de 91 günde fark yok). Kesintisiz koşular bit bit tekrarlanabilir: seed'in etkisi sıfır, değişkenlik başka kaynaktan ölçülmeli (ör. farklı dönemler).

**#80 (yanıt önbelleği):** #72'yi çözmüyor; F3/NF5'in istediği özellik olarak ayrıca değerlendirilmeli.

Kaynak: issue #72'deki 2026-12-01 yorumu; PR #82.

## 7. İsterlerin karşılanma durumu

Aşağıdaki tablo `Mindex-sonuclar/isterler/kanit-denetimi.md` belgesine dayanır. O denetim commit `47a9f9b` üzerinde, yalnızca kod ve test okunarak yapıldı (testler çalıştırılmadı). Sonradan birleşen PR #73–#77 için durum, bu taslak hazırlanırken `origin/main` (`01193fd`) kodu okunarak güncellendi; **bu güncellemede de test çalıştırılmadı**.

Durumlar: **karşılandı** (kod ve onu kapsayan test var), **kısmen** (kod var ama test yok ya da kriterin bir kısmı eksik).

### 7.1 Fonksiyonel isterler

| İster | Durum | Denetimden sonra değişen | Açık kalan |
|---|---|---|---|
| F1 Kimlik doğrulama | karşılandı | – | – |
| F2 Deney yönetimi | karşılandı | Arayüzde "YAML'dan yükle" eklendi ve test edildi (PR #76) | – |
| F3 Replay simülasyonu | kısmen | Oynatma hızlarına 50× eklendi, hız ve duraklat/devam test edildi (PR #76) | Hız ve duraklatma yalnızca ekrandaki gösterimi etkiler, sunucudaki koşu duraklatılamaz. LLM yanıt önbelleği yok. "Aynı seed ile birebir aynı sonuç" yalnızca sahte modelle sınanıyor; gerçek modelde iki koşu ayrıştı (6. bölüm, #72) |
| F4 Canlı paper-trading | kısmen | – | Gerçek Binance akışına karşı uçtan uca koşu yok; gerçek bağlayıcı testsiz |
| F5 Canlı borsa ekranı | karşılandı | Al/sat işaretleri test edildi (PR #76; grafik kütüphanesi testte sahte, kütüphaneye verilen girdi doğrulanıyor) | Tarayıcı ile gerçek backend WebSocket'i birlikte hiçbir testte koşmuyor |
| F6 Ajan detayı | karşılandı | Ajan portföy grafiği ve API'deki `equity` alanı test edildi (PR #76) | – |
| F7 Forum ve hafıza tarayıcı | kısmen | – | Tarayıcıdaki ders araması düz alt dizgi eşleşmesi (`ILIKE`); hibrit arama yalnızca ajanın karar öncesi hatırlamasında |
| F8 Raporlama | kısmen | Düğme "Yazdır / PDF kaydet" oldu ve `window.print` çağrısı test edildi (PR #76) | PDF dosyası üretilmiyor, tarayıcının yazdırma penceresi açılıyor. CSV yalnızca ajan metriklerini içeriyor; koşul karşılaştırması ve sürü korelasyonu dosyada yok |
| F9 `BaseAgent` ve MCP | karşılandı | MCP misafiri kayıtlı deneylere katılabiliyor (PR #77) | Çalışmalar MCP misafirini bilerek reddediyor; misafirli canlı deney test edilmedi |

### 7.2 Fonksiyonel olmayan isterler

| İster | Durum | Denetimden sonra değişen | Açık kalan |
|---|---|---|---|
| NF1 Performans | kısmen | 50 izleyicili WebSocket yük testi yazıldı ve yerelde ölçüldü: akış→izleyici p95 4,2 ms, hata %0,00 (PR #73) | Ölçüm localhost'ta, tek koşu, tarayıcısız; k6 betiği yazıldı ama çalıştırılmadı. Karar p95'i Langfuse'ta değil yerel ölçümde; çalışma koşullarında p95 hedefin üstünde ([5.8](#58-nicel-hedeflerin-doğrulama-dönemindeki-durumu)) |
| NF2 Güvenilirlik | kısmen | – | Aşırı volatilite uç durum testi yok. Yeniden deneme portföy kuralı ihlaline karşı etkisiz ([5.7](#57-başarısız-karar-denemeleri)) |
| NF3 Güvenlik | karşılandı (CI teyidi bekliyor) | – | CI'daki `security` işinin (Trivy, gitleaks) `main` üzerinde yeşil olduğu teyit edilmeli. Forum filtresinin bilinen kaçakları var (8. bölüm) |
| NF4 Gözlemlenebilirlik | kısmen | – | Langfuse'a aktarım gerçek bir Langfuse sunucusuna karşı hiç doğrulanmadı (yalnızca sahte exporter ile test) |
| NF5 Tekrarlanabilirlik ve bakım | kısmen | – | LLM yanıt önbelleği yok. Docker Compose yalnızca veritabanını başlatıyor (API, arayüz, llama-server, Langfuse servisi ve Dockerfile yok) |

Kaynak: `Mindex-sonuclar/isterler/kanit-denetimi.md`; güncellemeler için `git log origin/main` (PR #73, #74, #76, #77), `frontend/src/pages/LivePage.tsx`, `frontend/src/pages/ExperimentsPage.tsx`, `frontend/src/pages/ReportPage.tsx`, `frontend/src/pages/charts.test.tsx`, `frontend/src/pages/screens.test.tsx`, `backend/tests/test_runner.py`, `backend/tests/test_mcp_experiment.py`, `loadtest/SONUC.md`.

Denetimdeki özet 43 kabul kriterinden 30'unu karşılanmış, 12'sini kısmen, 1'ini karşılanmamış sayıyordu. Yukarıdaki güncellemeyle F2, F5 ve F6'daki birer kısmi kriter karşılanmış, NF1'deki karşılanmamış kriter (yük testi) kısmi sayılabilir; F3 ve F8'deki kısmi kriterler ilerledi ama kapanmadı.

> **YAZARLARA:** Bu tablo test çalıştırılmadan, kod okunarak güncellendi. Teslimden önce: (1) `uv run pytest` ve `npm test` çıktıları ile CI'ın `main` üzerindeki son durumu eklenmeli; (2) F8'de tarayıcı yazdırmasının "PDF dışa aktarım" kriterini karşılayıp karşılamadığına karar verilmeli; (3) GitHub'da hangi ister issue'larının kapatıldığı tabloya işlenmeli.

### 7.3 İş paketleri

| İP | Kapsam (öneri formu) | Durum |
|---|---|---|
| İP1 | Analiz, diyagramlar, isterler, repo iskeleti | tamamlandı |
| İP2 | Tıklanabilir prototip, ER, şema, veri sözlüğü | tamamlandı |
| İP3 | Veri hattı, EDA, simülatör, kural ajanları, ilk LLM ajanı, hız ölçümü | tamamlandı |
| İP4 | FastAPI, migration'lar, JWT, PPO ve HMM | tamamlandı; HMM etiketleme yöntemi geçici |
| İP5 | Arayüzün gerçek API'ye bağlanması, hafıza, post-mortem | tamamlandı |
| İP6 | Forum, LLM bağlantısı, Langfuse izleme, C0–C3 koşuları | kısmen: koşular doğrulama döneminde ve tek seed ile yapıldı; PydanticAI kullanılmadı; Langfuse gerçek sunucuda doğrulanmadı |
| İP7 | Uçtan uca MVP, canlı mod, borsa ekranı, MCP, canlı ileri test | kısmen: canlı mod ve MCP yazıldı; canlı ileri test başlatılmadı |
| İP8 | Docker Compose ve Caddy ile VPS'e dağıtım, Tailscale | yapılmadı (kodda yalnızca veritabanı servisi var) |
| İP9 | k6 stres testi, pytest ve Playwright, AI uç durum testleri, güvenlik kontrolü | kısmen: yük testi Python aracıyla ve yerelde; aşırı volatilite testi yok |
| İP10 | Final rapor, kullanıcı kılavuzu, demo videosu, v1.0 etiketi, sunum | sürüyor: [kullanım kılavuzu](kullanim-kilavuzu.md) ve bu taslak var; depoda `v1.0` etiketi yok |

Kaynak: öneri formu iş planı; [docs/README.md](README.md); `git log origin/main`; `git tag` (boş); [Sistem mimarisi, uygulama durumu](02-architecture.md); `Mindex-sonuclar/isterler/kanit-denetimi.md`.

> **YAZARLARA:** İP durumları depodan çıkarıldı; depo dışında yapılan işler (dağıtım denemesi, demo videosu, sunum, canlı ileri test) varsa tabloya eklenmeli. Öneri formu Kasım–Aralık 2026 için canlı paper-trading ile ileri test öngörüyor; başlatıldıysa tarihi ve durumu, başlatılmadıysa bunun bir sınırlılık olduğu yazılmalı.

## 8. Sınırlılıklar ve geçerlilik tehditleri

**Deney tasarımı**

- **Tek seed, tek koşu.** Her koşul bir kez koşuldu. Öneri formundaki 5 seed uygulanmadı; seed parametresi `temperature = 0` altında kararları değiştirmiyor, koşudan koşuya değişkenlik ise ölçülmedi (6. bölüm).
- **Tek dönem, tek piyasa yönü.** Bütün sonuçlar BTC'nin yaklaşık −%42 düştüğü tek bir ayı dönemine aittir. Long-only ajanlar için bu dönemde iyi bir sonuç ancak nakde geçmekle mümkündü. Hafıza ve forumun yükselen ya da yatay piyasadaki etkisi hakkında hiçbir veri yoktur.
- **Güven aralıkları yalnızca günler arası değişkenliği yansıtır.** Koşudan koşuya değişkenlik (ajan düzeyinde 723 birime kadar) aralıklara dahil değildir; gerçek belirsizlik raporlanandan büyüktür.
- **İstatistiksel güç düşük.** 181 günde C3 − C0 için aralık yaklaşık ±0,7 Sharpe genişliğindedir; küçük ya da orta büyüklükte bir etki olsa bile bu tasarımla gösterilemezdi. Null sonuç "etki yok" anlamına gelmez.
- **Doğrulama dönemi ayar dönemidir.** Prompt'lar, hafıza sabitleri ve HMM etiketleme yöntemi bu dönemde geliştirildi; dönemin ilk beş ayı model yayımından öncedir. Buradaki sonuçlar bağımsız bir sınama değildir.
- **Çoklu karşılaştırma.** Beş fark ayrı ayrı %95 aralıkla raporlanıyor; düzeltme yapılmadı. Hiçbir fark anlamlı çıkmadığı için bugün sonucu etkilemiyor, test döneminde dikkate alınmalı.

**Modeller**

- **PPO seçim yanlılığı.** PPO modeli doğrulama dönemindeki skoruna göre seçildi ve aynı dönemde raporlandı; tek seed ile eğitildi. 6297 değeri adil bir kıyas değildir.
- **HMM etiketleme geçici.** Dört yöntemden hiçbiri seçim kuralını tam sağlamadı; `trend-30` geçici olarak seçildi. C1 − C1′ farkı (rejim bonusu) ve derslerin rejim etiketleri bu seçime bağlıdır. Çalışma 1'in C1 koşusunda kararların 420'si yatay, 304'ü ayı rejiminde verildi; boğa etiketi hiç görülmedi (`csv/llm_kararlari.csv`), yani rejim eşleşmesi bu dönemde yalnızca iki etiket arasında ayrım yaptı.
- **Tek model, tek nicemleme.** Bulgular Qwen3.5-9B Q4_K_M'ye özgüdür; daha büyük ya da farklı bir modele genellenemez.
- **Düşünme modu kapalı.** Öneri formu ders adımını düşünme modu açık öngörüyordu; uygulamada ders adımı da düşünme kapalı çalışıyor.
- **Ders tutarlılığı içerik kalitesini ölçmez.** Denetim sayıların ve yönün tabloyla uyumunu sınar; dersin yararlı olup olmadığını sınamaz.

**Forum ve güvenlik**

- **Güven için az gözlem.** Ajan başına hükme bağlanan yönlü tavsiye sayısı çok düşük (5.6); Beta skorları bu dönemde gönderenleri güvenilir biçimde ayıramıyor.
- **C3 − C2 iki etkiyi birlikte ölçer.** Mutlak ağırlık nedeniyle fark hem gönderen ayrımını hem forumun genel ağırlık düzeyini içerir (3.6).
- **Forum filtresinin bilinen kaçakları.** `forum-filter-v3` bir kalıp filtresidir. Yakalamadığı bilinen enjeksiyon türleri `backend/tests/test_forum_adversarial.py` içinde beklenen başarısızlık (`xfail(strict=True)`) olarak kayıtlıdır: harfleri aralıklı ya da rakamla yazma, benzer görünen Kiril harfleri, base64, anahtar sözcük kullanmayan başka sözlerle anlatım, Almanca / İspanyolca, Türkçe rol etiketleri ve sahte yetkiyle yazılmış "tavsiye". Kalıplar tamamlanmış deneylerle karşılaştırılabilirlik için dondurulmuştur. Başarılı bir enjeksiyonun en kötü sonucu bir ajanın o günkü kararını etkilemesidir; bu etki ölçülen sürü davranışından ayırt edilemeyebilir. Çalışmalardaki bütün gönderiler ajanların kendisinden geldiği ve Çalışma 1'de hiçbir mesaj işaretlenmediği için bu, bugünkü sonuçları değil, dış ajanlara açık bir arenayı ilgilendirir.

**Sistem ve doğrulama**

- **Canlı mod gerçek Binance akışına karşı hiç doğrulanmadı.** Bütün canlı mod testleri sahte akışla çalışır. Öneri formundaki canlı ileri test (Kasım–Aralık 2026) için veri yoktur.
- **Langfuse'a aktarım gerçek bir sunucuya karşı hiç doğrulanmadı.** İzler yalnızca bellek içi ve sahte exporter ile test edildi.
- **Yük testi yalnızca localhost'ta.** Ağ gecikmesi sıfır, tek koşu, tarayıcı çizimi dahil değil, k6 çalıştırılmadı; sonuç bir alt sınırdır (`loadtest/SONUC.md`).
- **Karar gecikmesi çalışma koşullarında hedefin üstünde** (5.8).
- **Dağıtım yapılmadı.** Sistem yalnızca geliştirme makinesinde çalıştırıldı; işçi süreci, Redis ve VPS dağıtımı tasarımda kaldı.
- **Çalışma 1 `main` dışındaki bir dalda koştu** ve o çalışmanın HMM model dosyaları ile veri anlık görüntüleri sonradan silindi (`Mindex-sonuclar/README.md`); Çalışma 1 bugün aynı girdilerle yeniden üretilemez, yalnızca veritabanı yedeği ve CSV dökümleri durur.
- **İsterler denetimi kod okunarak yapıldı;** testlerin geçtiği o denetimde çalıştırılarak doğrulanmadı.

## 9. Sonuç ve gelecek çalışma

### 9.1 Sonuç

Mindex, öneri formunda tanımlanan arenayı büyük ölçüde hayata geçirdi: veri hattı ve mühürlü test seti, simülatör, kural / PPO / LLM ajanları, sayısal denetimli post-mortem, rejim etiketli hafıza, güven ağırlıklı forum, koşul karşılaştırması ve güven aralıkları, web arayüzü, MCP sunucusu ve canlı mod yazıldı ve testlerle kapsandı. Dağıtım, canlı ileri test ve bazı doğrulamalar (gerçek Binance, gerçek Langfuse, k6) yapılmadı.

Araştırma sorusunun bugünkü cevabı şudur: **doğrulama döneminde, tek seed ile, kalıcı hafızanın ya da forumun LLM ajanlarının riske göre düzeltilmiş getirisini değiştirdiği gösterilemedi.** Hedeflenen C3 − C0 karşılaştırmasında fark gösterilemedi; nokta tahmini hedefin ters yönündedir. Sürü korelasyonunun nokta tahminleri forumlu koşullarda daha yüksektir, ama bu fark için de istatistiksel hüküm verilemez. Öneri formu bu olasılığı bir risk olarak öngörmüş ("hafıza/forum anlamlı fark üretmez") ve olumsuz bulgunun hipotez testi olarak raporlanmasını planlamıştı; bu rapor onu yapıyor. Nihai hüküm test dönemine aittir.

Projenin ikinci, öngörülmemiş bulgusu yöntemseldir: yerel model, `temperature = 0` ve sabit seed, koşuların birebir tekrarlanabilir olmasını garanti etmedi. Bu, öneri formundaki "birebir tekrarlanabilir" iddiasını zayıflatır ve tek koşuya dayanan LLM ajanı karşılaştırmalarının güven aralıklarının olduğundan dar göründüğünü gösterir.

> **YAZARLARA:** #72 testinin ve test dönemi değerlendirmesinin sonucuna göre bu bölüm yeniden yazılmalı. Özellikle: test döneminde de fark gösterilemezse sonuç "null", bir fark gösterilirse doğrulama dönemiyle birlikte nasıl okunacağı açıkça yazılmalı.

### 9.2 Gelecek çalışma

Kaynaklarda açık iş olarak geçenler ve bu rapordaki bulgulardan çıkanlar:

1. Koşudan koşuya değişkenliğin kaynağını bulmak (#72) ve değişkenliği ölçen bir tekrar tasarımı kurmak: `temperature > 0` ile gerçek seed'ler ya da aynı yapılandırmanın bağımsız tekrarları; farklı dönemler.
2. Test dönemini, önceden sabitlenmiş yapılandırma ve hedef tanımıyla bir kez açmak.
3. Portföy kuralı ihlalini gidermek (yeniden denemede ihlali modele bildirmek ya da ağırlıkları normalize etmek); `prompt_version` artışıyla.
4. HMM etiketleme yöntemini kesinleştirmek.
5. Sürü korelasyonu farkı için güven aralığı hesaplamak.
6. Farklı piyasa rejimlerini kapsayan daha uzun ya da birden çok dönemde koşmak; öneri formundaki "fark rejim bazında incelenir" planını uygulamak.
7. Canlı modu gerçek Binance akışıyla, izlemeyi gerçek Langfuse sunucusuyla doğrulamak; canlı ileri testi başlatmak.
8. Dağıtım (İP8), k6 ile ağ üzerinden yük testi, LLM yanıt önbelleği, sunucu tarafında duraklatma.
9. Forum filtresinin bilinen kaçaklarını kapatmak (dış ajanlara açılmadan önce).

> **YAZARLARA:** Bu listenin hangilerinin teslim tarihine (10 Ocak 2027) kadar yapılacağı, hangilerinin "gelecek çalışma" olarak kalacağı ayrılmalı.

## Kaynakça

Öneri formundaki kaynakça aynen alınmıştır.

- Bikhchandani, S., Hirshleifer, D., & Welch, I. (1992). A theory of fads, fashion, custom, and cultural change as informational cascades. *Journal of Political Economy, 100*(5), 992–1026.
- Glasserman, P., & Lin, C. (2023). *Assessing look-ahead bias in stock return predictions generated by GPT sentiment analysis* [Preprint]. arXiv:2309.17322.
- Hamilton, J. D. (1989). A new approach to the economic analysis of nonstationary time series and the business cycle. *Econometrica, 57*(2), 357–384.
- Jøsang, A., & Ismail, R. (2002). The beta reputation system. In *Proceedings of the 15th Bled Electronic Commerce Conference*. Bled, Slovenya.
- Liu, X.-Y., Yang, H., Chen, Q., Zhang, R., Yang, L., Xiao, B., & Wang, C. D. (2020). *FinRL: A deep reinforcement learning library for automated stock trading in quantitative finance* [Preprint]. arXiv:2011.09607.
- Model Context Protocol. (2025). *Model Context Protocol specification* (Sürüm 2025-11-25). https://modelcontextprotocol.io/specification/2025-11-25
- Park, J. S., O'Brien, J. C., Cai, C. J., Morris, M. R., Liang, P., & Bernstein, M. S. (2023). Generative agents: Interactive simulacra of human behavior. In *Proceedings of the 36th Annual ACM Symposium on User Interface Software and Technology (UIST '23)*. ACM.
- Qwen Team. (2026, Şubat). *Qwen3.5: Towards native multimodal agents*. https://qwen.ai/blog?id=qwen3.5
- Shinn, N., Cassano, F., Gopinath, A., Narasimhan, K., & Yao, S. (2023). Reflexion: Language agents with verbal reinforcement learning. *Advances in Neural Information Processing Systems, 36*.
- Strateji ve Bütçe Başkanlığı. (2023). *On İkinci Kalkınma Planı (2024–2028)*. T.C. Cumhurbaşkanlığı.
- Xiao, Y., Sun, E., Luo, D., & Wang, W. (2024). *TradingAgents: Multi-agents LLM financial trading framework* [Preprint]. arXiv:2412.20138.
- Yu, Y., Li, H., Chen, Z., Jiang, Y., Li, Y., Zhang, D., Liu, R., Suchow, J. W., & Khashanah, K. (2024). FinMem: A performance-enhanced LLM trading agent with layered memory and character design. *Proceedings of the AAAI Symposium Series, 3*(1), 595–597. https://doi.org/10.1609/aaaiss.v3i1.31290
- Politis ve Romano (1992): dairesel blok bootstrap. Tam künye eksik (bkz. 2. bölümdeki not).

## Ekler

### Ek A. Sonuçları yeniden üretmek

Kurulum, veri çekme, yerel LLM'i başlatma, HMM ve PPO eğitimi, çalışma oluşturma, koşturma ve kesintiden sonra sürdürme adımları [kullanım kılavuzundadır](kullanim-kilavuzu.md). Bu rapordaki çalışmalara karşılık gelen adımlar:

| Adım | Kılavuzdaki bölüm |
|---|---|
| Kurulum ve veritabanı | [2](kullanim-kilavuzu.md#2-kurulum) |
| Veri ve mühürlü test dönemi | [3](kullanim-kilavuzu.md#3-veri-ve-mühürlü-test-dönemi) |
| Yerel LLM | [4](kullanim-kilavuzu.md#4-yerel-llmi-başlatmak) |
| HMM (`--labeling trend-30`) ve PPO (`--seed 1`) | [5](kullanim-kilavuzu.md#5-modelleri-eğitmek) |
| Çalışma oluşturma (`--seeds 1`; Çalışma 2 için `--agents` listesine `ppo` eklenir) ve koşturma | [7](kullanim-kilavuzu.md#7-çalışma-study-oluşturmak-ve-koşturmak) |

Yeniden üretimde beklenmesi gereken: kural ajanlarının ve bootstrap aralıklarının (aynı veriyle) birebir aynı çıkması; LLM ajanlarının kararlarının ise [6. bölümde](#6-tekrarlanabilirlik) anlatıldığı gibi birebir aynı çıkmayabilmesi.

> **YAZARLARA:** Çalışma 2'yi oluşturan tam komut satırı (ajan listesi, seed sayısı) ve kullanılan `.env` ayarları (gizli anahtarlar hariç) buraya eklenmeli; kılavuzdaki varsayılan ajan seti `ppo` içermiyor ve varsayılan seed sayısı 5.

### Ek B. Kaynak dosyalar

| Dosya | İçerik |
|---|---|
| `Mindex-sonuclar/README.md` | Çalışma 1'in özeti, ajan bazında özsermaye, forum isabeti |
| `Mindex-sonuclar/study-status.txt` | Çalışma 1'in `mindex study status` çıktısı |
| `Mindex-sonuclar/sonuc-ppo-kosusu.md` | Çalışma 2'nin özeti, başarısız deneme nedenleri, tekrarlanabilirlik bulgusu |
| `Mindex-sonuclar/study-status-ppo.txt` | Çalışma 2'nin karşılaştırma tablosu |
| `Mindex-sonuclar/csv/` | Çalışma 1'in dökümleri: 3620 LLM kararı, 4742 işlem, 108 forum mesajı, 526 ders, güven skorları, günlük özsermaye |
| `Mindex-sonuclar/isterler/kanit-denetimi.md` | İsterlerin kanıt denetimi (commit `47a9f9b`) |
| `reports/baseline-validation.md`, `reports/llm-benchmark*.json` | İP3 baseline'ı ve LLM hız ölçümleri |
| `loadtest/SONUC.md` | NF1 yerel yük testi sonucu |

`Mindex-sonuclar` klasörü depo dışındadır.

> **YAZARLARA:** Jürinin sayıları izleyebilmesi için sonuç klasörünün (en azından `study-status*.txt`, `sonuc-ppo-kosusu.md` ve CSV dökümlerinin) depoya, bir sürüm ekine ya da kalıcı bir bağlantıya konması gerekir; şu an yalnızca bir geliştirme makinesindedir.

---

[← Belge dizini](README.md)
