# Mindex: Birlikte Öğrenen Kripto Ticaret Ajanları — Final Raporu

> **Belgenin durumu:** 23 Aralık 2026. Bu rapordaki bütün deney sayıları **doğrulama dönemi** (2025-10-01 → 2026-03-31) sonuçlarıdır. Test dönemi (2026-04-01 → 2026-09-30) mühürlü kaldı ve değerlendirilmedi; bunun nedeni ve sonucu [5.10](#510-test-dönemi) ve [8. bölümdedir](#8-sınırlılıklar-ve-geçerlilik-tehditleri).
>
> **Ders:** Yapay Zeka ve Veri Mühendisliği Tasarımı · **Yazarlar:** Recep Bülbül (230291001), Meryem Arpacı (230291012) · **İş paketi:** İP10 · **Dayanak:** öneri formu (`Mindex_Oneri_Formu_230291001_230291012.pdf`) · Terimler için: [belge dizini ve sözlük](README.md#terimler-sözlüğü)

## Özet

Mindex, kural tabanlı, pekiştirmeli öğrenme (PPO) ve büyük dil modeli (LLM) tabanlı ticaret ajanlarının aynı kripto para piyasasında, gerçek para kullanmadan yarıştığı bir simülasyon arenasıdır. LLM ajanları yerel çalışan 4 bitlik Qwen3.5-9B modeliyle karar verir. Proje üç bileşen önerir: kapanan pozisyonlardan sayısal olarak denetlenen ders çıkaran karşı-olgusal post-mortem, dersleri piyasa rejimine göre öne çıkaran kalıcı hafıza ve tavsiyeleri gönderenin geçmiş isabetine göre ağırlıklandıran güven tabanlı forum. Araştırma sorusu şudur: kalıcı hafıza ve paylaşım, LLM ajanlarının riske göre düzeltilmiş getirisini artırır mı, yoksa sürü davranışına mı yol açar?

Soru beş koşullu bir ablasyonla (C0 hafızasız, C1 kişisel hafıza, C1′ rejimsiz hafıza, C2 düz forum, C3 güven ağırlıklı forum) ölçüldü. Koşullar yalnızca doğrulama döneminde (181 gün, BTC bu dönemde yaklaşık −%42), tek seed ile, iki tam çalışmada koşuldu. **Sonuç olumsuzdur (null sonuç):** iki çalışmada da hiçbir koşul farkı gösterilemedi; bütün Sharpe farklarının %95 güven aralığı sıfırı içeriyor. Hedeflenen karşılaştırmada (C3 − C0) Sharpe farkı ilk çalışmada −0,36 [−1,07, +0,33], ikinci çalışmada −0,29 [−1,01, +0,41] çıktı. Öneri formundaki nicel hedef (C3'te C0'a göre ≥ %15 Sharpe iyileşmesi) doğrulama döneminde karşılanmadı. Nokta tahminlerinde C3 en düşük Sharpe'a ve en yüksek sürü korelasyonuna (0,31; C0'da 0,17) sahip koşuldur; bu yön, paylaşımın sürü davranışını artırdığı hipoteziyle uyumludur, ancak korelasyon farkının güven aralığı da sıfırı içerir (C3 − C0: +0,13 [−0,04, +0,23]) ve farkın çoğu ajanların ilk gün birlikte piyasaya girmesinden gelir (o gün çıkarılınca +0,05), yani bu da gösterilmiş bir bulgu değildir.

İkinci bulgu yöntemle ilgilidir: aynı yapılandırmanın iki koşusu bazı LLM ajanlarında birebir aynı çıkmadı ve tek bir ajanın dönem sonu özsermayesi 723 birime kadar değişti; bu, koşullar arası farklarla aynı büyüklüktedir. En olası neden ayrı bir denemede gösterildi: kesilip sürdürülen koşu, portföydeki varlıkları prompt'a farklı sırayla yazıyordu (issue #72). Hata düzeltildi, ancak düzeltme gerçek modelle henüz doğrulanmadı.

Test dönemindeki nihai değerlendirme yapılmadı; dolayısıyla öneri formundaki nicel hedef, tanımlandığı dönemde sınanmış değildir.

## 1. Giriş ve araştırma sorusu

### 1.1 Problem

Öneri formu üç açık sorun tanımlar: (1) LLM ajanının başarısızlıktan çıkardığı ders sözeldir ve doğrulanmaz; model zararına uydurma bir gerekçe yazıp bunu hafızasına kaydedebilir. (2) Hafızadan geri çağırma piyasa rejimini dikkate almaz; yükselen piyasada öğrenilen ders düşen piyasada zarar ettirebilir. (3) Farklı kalitedeki bağımsız ajanların birbirine ne ölçüde güvenmesi gerektiği ve paylaşımın bilgi çağlayanı ya da sürü davranışı (Bikhchandani vd., 1992) üretip üretmediği sınanmamıştır. Buna ek olarak LLM'lerin eğitim verisinden geleceği "hatırlaması" (look-ahead bias) geriye dönük testleri şişirebilir (Glasserman ve Lin, 2023).

### 1.2 Araştırma sorusu ve hipotezler

**Araştırma sorusu (öneri formu):** Kalıcı hafıza ve paylaşım, LLM ajanlarının riske göre düzeltilmiş getirisini artırır mı, yoksa sürü davranışına mı yol açar?

Öneri formu hipotezleri numaralı olarak yazmaz; aşağıdaki numaralı ifadeler bu raporda, formdaki ablasyon tasarımının ölçtüğü farklardan türetilmiştir:

| # | Hipotez | Ölçen fark |
|---|---|---|
| H1 | Kişisel hafıza LLM ajanlarının ortalama Sharpe oranını artırır | C1 − C0 |
| H2 | Rejime göre ders seçimi, rejimsiz hafızaya göre Sharpe'ı artırır | C1 − C1′ |
| H3 | Forumda paylaşım Sharpe'ı artırır | C2 − C1 |
| H4 | Güven ağırlığı, düz foruma göre Sharpe'ı artırır | C3 − C2 |
| H5 | Hepsi birlikte Sharpe'ı artırır (nicel hedef) | C3 − C0 |
| H6 (karşı hipotez) | Paylaşım, LLM ajanlarının pozisyon değişimleri arasındaki korelasyonu (sürü korelasyonu) artırır | C2, C3'ün sürü korelasyonu, C0 ve C1'e göre |

### 1.3 Nicel hedefler (öneri formu)

1. Test döneminde (Nisan–Eylül 2026; 4 koşul × 5 seed) C3 koşulundaki LLM ajanlarının ortalama Sharpe oranında C0'a göre **≥ %15 iyileşme** (bootstrap %95 güven aralığıyla).
2. En iyi LLM ajanında BTC al-ve-tut'a göre **≥ %30 daha düşük** maksimum düşüş (MDD); post-mortem derslerinde **≥ %90** sayısal tutarlılık.
3. Yerel Qwen3.5-9B Q4 ile karar çağrısı **p95 < 10 sn**; canlı modda tick→ekran **p95 < 500 ms**; 50 eşzamanlı izleyicide hata oranı **< %1**.

Bu hedeflerin durumu [5.8](#58-nicel-hedeflerin-doğrulama-dönemindeki-durumu) bölümündedir.

### 1.4 Katkılar

Öneri formundaki katkı iddiaları: (a) üç bileşenin farklı paradigmadaki ajanların yarıştığı tek arenada birleşmesi; (b) hafıza ve iletişimin etkisini ayıran ablasyon tasarımı; (c) look-ahead bias protokolü (test dönemi model yayımından sonra, anonim varlık adları ve tarihler); (d) yerel modelle maliyetsiz, veriyi dışarı göndermeyen çıkarım. Öneri formu (d) için "birebir tekrarlanabilir" der. [6. bölüm](#6-tekrarlanabilirlik) bunu gerçek modelle kesintisiz bir C1 koşusu için (91 gün) doğruladı; kesilip sürdürülen koşularda bir hata bulundu ve düzeltildi.

## 2. İlgili çalışmalar

Bu bölüm öneri formunun ve proje belgelerinin atıf yaptığı kaynaklara dayanır.

- **Hafızalı ve çok ajanlı LLM ticaret sistemleri.** FinMem katmanlı hafıza ve karakter tasarımıyla tek ajanlı ticarette başarım artışı bildirir (Yu vd., 2024). TradingAgents analist, araştırmacı ve trader rollerini bir şirket gibi işbirliğine sokar (Xiao vd., 2024). Mindex bunlardan, farklı paradigmadaki bağımsız ajanları aynı piyasada yarıştırması ve hafıza ile iletişimin etkisini ayrı ayrı ölçmesiyle ayrılır.
- **Sözel öz-değerlendirme ve hafıza geri çağırma.** Reflexion ajanın kendi başarısızlığını sözel olarak değerlendirmesini önerir (Shinn vd., 2023); Mindex bu değerlendirmeyi karşı-olgusal kâr/zarar tablosuna bağlar ve tabloyla çelişen dersi reddeder. Generative Agents hafızayı benzerlik, güncellik ve önem ile geri çağırır (Park vd., 2023); Mindex buna piyasa rejimi eşleşmesini ekler.
- **Rejim modelleri.** Rejim etiketleri, Hamilton'ın (1989) rejim değişim yaklaşımına dayanan gizli Markov modeliyle üretilir.
- **Güven ve sürü davranışı.** Forumdaki gönderen ağırlığı Beta itibar sistemine dayanır (Jøsang ve Ismail, 2002). Paylaşımın bilgi çağlayanı üretebileceği kaygısı Bikhchandani vd. (1992) çerçevesinden gelir.
- **Look-ahead bias.** LLM'lerin eğitim verisindeki geleceği kullanması riski Glasserman ve Lin (2023) tarafından gösterilmiştir; test döneminin model yayımından sonraya konması bu riske karşıdır.
- **Kıyas ve altyapı.** PPO kıyası için FinRL (Liu vd., 2020) anılır; dış ajan arayüzü Model Context Protocol (2025) belirtimini izler; model Qwen3.5'tir (Qwen Team, 2026).
- **İstatistik.** Güven aralıkları dairesel blok bootstrap ile hesaplanır (Politis ve Romano, 1992; [AI pipeline](04-ai-pipeline.md#çalışma-ve-koşul-karşılaştırması) belgesinde anılır).

**Bu raporun null sonucu bu çalışmalarla nasıl okunmalı.** FinMem ve TradingAgents hafızadan ya da ajanlar arası işbirliğinden kazanç bildirir; Mindex'te böyle bir kazanç gösterilemedi. Bu iki sonuç doğrudan çelişmez, çünkü düzenekler farklıdır: burada piyasa kripto, dönem tek bir düşüş dönemi, model 9 milyar parametreli ve 4 bite nicemlenmiş, ajanlar yalnızca alım yönlü (long-only) ve karşılaştırma aynı ajanın hafızalı / hafızasız eşleştirilmiş farkıdır. Mindex'in sonucu "hafıza işe yaramaz" demez; "bu düzenekte ve bu veri miktarıyla bir kazanç gösterilemedi" der.

## 3. Sistem

Ayrıntılı tasarım mevcut belgelerdedir; bu bölüm deneyi anlamak için gerekenleri özetler. Diyagramlar yeniden çizilmedi: sistemin C4 bağlam ve konteyner diyagramları [Sistem mimarisi](02-architecture.md) belgesinde, veriden değerlendirmeye bütün hat [AI pipeline](04-ai-pipeline.md) diyagramında, hata dallarıyla üç akış [Akış diyagramları](03-flows.md) belgesindedir.

### 3.1 Mimari

Sistem dört katmandan oluşur: veri, simülatör, ajanlar, sunum/protokol ([Sistem mimarisi](02-architecture.md#katmanlar)).

**Tasarım ile bugünkü kod arasındaki farklar.** Mimari belgesindeki ayrı işçi süreci, Redis Streams ve VPS dağıtımı hedef tasarımdır. Bugünkü kodda deney koşucusu ve canlı yayın API süreci içindedir (`mindex serve`, süreç içi kuyruk), `docker-compose.yml` yalnızca veritabanını başlatır. Öneri formunun teknoloji tablosundaki PydanticAI kodda kullanılmıyor (`backend/pyproject.toml` ve `backend/src` içinde bağımlılık yok; [Teknoloji yığını](07-tech-stack.md) belgesinde durumu hâlâ "P6"); LLM çağrıları llama-server'ın OpenAI uyumlu ucuna doğrudan yapılır ve Pydantic ile doğrulanır. Kalıcı LLM yanıt önbelleği (PR #80) 4 Aralık 2026'da eklendi; bu rapordaki iki çalışma ondan önce, önbelleksiz koştu.

### 3.2 Ajanlar

| Kimlik | Tür | Davranış | Çalışmalarda |
|---|---|---|---|
| `buy-hold-btc` | kural | İlk gün tüm nakitle BTC alır, sonra işlem yapmaz | iki çalışmada da |
| `equal-weight` | kural | 5 varlığa 1/5 pay; 30 günde bir yeniden dengeler | iki çalışmada da |
| `ma-cross` | kural | MA(10) > MA(30) olan her varlığa 1/5 pay, kalanı nakit | yalnızca İP3 baseline'ında |
| `ppo` | pekiştirmeli öğrenme | Stable-Baselines3 PPO; eğitim döneminde eğitilir, doğrulama dönemindeki skora göre seçilir | yalnızca ikinci çalışmada |
| `llm-momentum`, `llm-mean-reversion`, `llm-sentiment`, `llm-risk-averse` | LLM | Aynı model, farklı kişilik (trend takipçisi, tersine oynayan, duyarlılığa bakan, temkinli) | iki çalışmada da |
| `mcp-guest` | dış ajan | MCP araçlarıyla emir verir | çalışmalara eklenemez |

Kaynak: [veri hattı ve baseline](08-data-pipeline-baseline.md#4-ajanlar), [kullanım kılavuzu](kullanim-kilavuzu.md#21-backend-ve-veritabanı), arşiv özeti, `reports/ip6-dogrulama/calisma-2-75b4ec85/sonuc-ppo-kosusu.md`.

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

Üç durumlu Gauss HMM (`hmmlearn`), eşit ağırlıklı sepetin günlük log getirilerinden türetilen özelliklerle yalnızca eğitim döneminde eğitilir. Her günün etiketi filtrelenmiş olasılığın en büyüğüdür; geleceği okuyan Viterbi ya da düzleştirilmiş olasılık kullanılmaz. Durumların boğa / ayı / yatay olarak adlandırılması için dört yöntem vardır (`momentum`, `trend-30`, `return-60`, `vol-first`). İlk yöntemin (`momentum`) etiketleri doğrulama döneminde trendle tutarsız çıktı: BTC −%42,4 düşerken günlerin %41,2'si boğa, yalnızca %15,4'ü ayı etiketlendi ([veri hattı ve baseline, HMM notu](08-data-pipeline-baseline.md#hmm-rejim-etiketleri-üzerine-not)). Dört yöntem denendi; hiçbiri seçim kuralını tam sağlamadı ve çalışmalarda **geçici olarak** `trend-30` kullanıldı (arşiv özeti).

### 3.8 PPO ajanı

PPO (Stable-Baselines3, Gymnasium ortamı) eğitim döneminde eğitilir; eğitim belirli aralıklarla durdurulup doğrulama döneminde değerlendirilir ve en iyi doğrulama skoruna sahip model saklanır (`backend/src/mindex/rl/train.py`, [kullanım kılavuzu 5.2](kullanim-kilavuzu.md#52-ppo-ajanı-isteğe-bağlı)). İkinci çalışmadaki model `train-ppo --seed 1` ile eğitildi ve 61 440 adımdaki modeldir (`reports/ip6-dogrulama/calisma-2-75b4ec85/sonuc-ppo-kosusu.md`). Model doğrulama dönemine göre seçildiği için aynı dönemdeki başarımı iyimserdir ([5.5](#55-ppo)).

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

Canlı mod Binance'in herkese açık günlük mum akışıyla sanal portföyde işlem yapar; API anahtarı ve gerçek emir yoktur. Bağlantı koparsa 1–60 sn artan aralıklarla yeniden bağlanılır, kaçan mumlar REST'ten tamamlanır, 5 dakika bağlanılamazsa arayüz uyarı verir ([kullanım kılavuzu 10](kullanim-kilavuzu.md#10-canlı-mod)). Bu davranışların hepsi sahte akışla test edilmiştir; gerçek Binance'la yalnızca bir kısa deneme yapıldı: 30 Kasım 2026'da üç kural ajanıyla (`buy-hold-btc`, `equal-weight`, `ma-cross`) açılan canlı deney 20–29 Kasım günlerini işledi. Deney 30 Kasım'da açıldığı için bu günler geçmişten tamamlanmıştır. **Uzun süreli bir canlı ileri test yapılmadı ve canlı modda LLM ajanı denenmedi** (arşivdeki veritabanı, deney `5b5fc916`).

## 4. Yöntem

### 4.1 Veri ve bölmeler

Binance spot piyasasından BTC, ETH, SOL, BNB ve XRP'nin (USDT) günlük OHLCV verisi, vadeli piyasadan funding oranı ve alternative.me'den Fear & Greed endeksi çekilir. Veri zamana göre üçe bölünür ve her dosya SHA-256 özetiyle mühürlenir.

| Bölme | Dönem | Satır (5 varlık) | Eksik gün | Kullanım |
|---|---|--:|--:|---|
| Eğitim | 2020-09-01 → 2025-09-30 | 9280 | 0 | HMM ve PPO eğitimi |
| Doğrulama | 2025-10-01 → 2026-03-31 | 910 | 0 | Geliştirme, ayar, bu rapordaki bütün sonuçlar |
| Test (mühürlü) | 2026-04-01 → 2026-09-30 | 915 | 0 | Yalnızca nihai değerlendirme; bu proje kapsamında açılmadı |

Kaynak: [veri hattı ve baseline, bölüm 1](08-data-pipeline-baseline.md#1-veri-hattı) (ilk çekim 2026-11-03). Fear & Greed'de 5, funding oranında 12 boş satır vardır; ajanlar bu değerleri boş görür.

### 4.2 Look-ahead protokolü

1. Test dönemi model yayımından (2 Mart 2026) sonradır.
2. Test verisi yalnızca nihai değerlendirmede açılır; test penceresine değen deney ya da çalışma oluşturma anında reddedilir, CI ortamında test dosyası hiçbir biçimde okunmaz.
3. Prompt'larda varlık adları ve tarihler anonimleştirilir.
4. Hafıza, forum hükümleri ve rejim etiketleri yalnızca karar gününe kadarki veriyi kullanır; bunların her biri için gelecekteki veriyi değiştirince sonucun değişmediğini gösteren testler vardır.

Kaynak: [AI pipeline, look-ahead protokolü](04-ai-pipeline.md#look-ahead-bias-protokolü).

**Doğrulama dönemi için önemli çekince:** doğrulama döneminin ilk beş ayı (Ekim 2025 – Şubat 2026) model yayımından öncedir. Modelin eğitim verisi bu dönemi içeriyor olabilir; anonimleştirme bunu azaltır ama dışlamaz. Öneri formu doğrulama dönemini prompt ve parametre ayarı için ayırmıştır; bu rapordaki doğrulama sonuçları o yüzden hipotez testi olarak değil, ara ölçüm olarak okunmalıdır.

### 4.3 Çalışma tasarımı

Bir çalışma, aynı dönem, varlık ve ajanlarla her koşulu her seed için koşturan deney grubudur. İki tam çalışma koşuldu. Çalışma 1 kesilip sürdürüldüğü için [6. bölümdeki](#6-tekrarlanabilirlik) hatadan etkilenmiştir; **referans çalışma Çalışma 2'dir**:

| | Çalışma 1 | Çalışma 2 |
|---|---|---|
| Kimlik | `031d081b` | `75b4ec85-f39a-4747-86a0-6ab139e078e5` |
| Kod | düzeltme dalı `fix/kirinti-alim-61` (PR #62) | `main`, commit `60990b4` |
| Dönem | 2025-10-01 → 2026-03-31 (181 gün) | aynı |
| Seed | 1 | 1 |
| Ajanlar | 4 LLM + `buy-hold-btc` + `equal-weight` | aynısı + `ppo` |
| Karar prompt'u | `decision-v4` | `decision-v4` |
| Forum filtresi | `forum-filter-v2` | `forum-filter-v3` |
| HMM etiketleme | `trend-30` | `trend-30` |
| Başarısız deneme nedenleri | kaydedilmiyordu | kaydedildi (PR #65) |
| Süre | ≈ 3 sa 45 dk | ≈ 4 sa 20 dk |
| Kesinti | İlk tam koşu C1'de 2025-12-23'te çöktü (issue #61); koşular ayrıca 6.2'deki günlerde durdurulup checkpoint'ten sürdürüldü | bellek tükenmesi; C0, C1, C1′, C2 `failed` olup sürdürüldü |

Kaynak: arşiv özeti, `reports/ip6-dogrulama/calisma-2-75b4ec85/sonuc-ppo-kosusu.md`.

Prompt ve filtre sürümleri, arşivdeki veritabanında deneylerin `prompt_version` ve `config` alanlarından okundu.

İki çalışmada da beş koşul ayrı llama-server süreçlerinde paralel koşuldu.

### 4.4 Model ve çıkarım ayarları

- Model: Qwen3.5-9B, Q4_K_M nicemleme, llama.cpp `llama-server` ile yerel. Model eğitilmedi ya da ince ayar yapılmadı.
- `temperature = 0`, sabit seed, düşünme modu kapalı, JSON şemasıyla kısıtlı üretim.
- Embedding: Qwen3-Embedding-0.6B.
- Projede eğitilen modeller yalnızca HMM ve PPO'dur; ikisi de yalnızca eğitim dönemi verisiyle eğitilir (PPO ayrıca doğrulama dönemine göre seçilir).
- Donanım: NVIDIA RTX 6000 Ada (48 GB; issue #54), Windows 11 (`loadtest/SONUC.md`). Her koşul ayrı, tek slotlu bir llama-server'a bağlandı (5 karar sunucusu, sunucu başına 8192 bağlam) ve hepsi aynı GPU'yu paylaştı; embedding için ayrı bir sunucu çalıştı. O koşularda kullanılan llama.cpp sürüm numarası kaydedilmedi; bu bir tekrarlanabilirlik eksiğidir.

### 4.5 Metrikler

Koşul düzeyindeki her metrik, o koşulun tamamlanan koşularındaki **LLM ajanlarının ortalamasıdır**; kural ajanları ve PPO koşul ortalamasına girmez.

| Metrik | Tanım |
|---|---|
| Sharpe | Günlük getirilerin ortalamasının standart sapmasına oranı, yıllıklandırılmış (365 gün) |
| MDD | Portföy değerinin zirvesinden sonraki en derin düşüş |
| Getiri | Dönem sonu portföy değerinin başlangıca göre değişimi |
| Sürü korelasyonu | LLM ajan çiftlerinin, portföyün yatırılan (nakit dışı) oranındaki günlük değişimleri arasındaki ortalama Pearson korelasyonu. Hangi varlığın alındığını değil, piyasaya birlikte girip çıkmayı ölçer |
| Ders tutarlılığı | Şemaya uyan ders denemelerinden sayısal denetimi geçenlerin oranı (ret öncesi) |
| Başarısız karar denemeleri | Türüne göre: geçersiz JSON / şema ihlali / portföy kuralı ihlali |

Kaynak: [belge dizini sözlüğü](README.md#finans-ve-ölçüm-terimleri), [AI pipeline, çalışma ve koşul karşılaştırması](04-ai-pipeline.md#çalışma-ve-koşul-karşılaştırması).

### 4.6 Güven aralıkları

Günlük getiriler üzerinde dairesel blok bootstrap uygulanır: blok uzunluğu `round(n^(1/3))` gün (181 günde 6), 2000 yeniden örnekleme, sabit seed'li üreteç. Aynı gün indeksleri bütün koşulların bütün serilerine uygulanır; böylece iki koşulun farkı eşleştirilmiş bir istatistik olur. Aralığı sıfırı içermeyen fark anlamlı sayılır. Sürü korelasyonu farklarına da aynı yeniden örnekleme uygulanır ([`suru_korelasyonu.py`](../reports/ip6-dogrulama/suru_korelasyonu.py)).

Bu aralıklar **yalnızca günler arası değişkenliği** yansıtır. Seed'ler ya da koşular arası değişkenliği içermez; tek seed ile bu ölçülemez.

### 4.7 Seed tasarımı

Öneri formu 5 seed öngörür. İlk çalışmadan önce yapılan bir denemede `temperature = 0` ile seed 1 ve seed 2 aynı kararları verdi (C3'te 56/56); planlanan 5 seed aynı koşunun kopyası olacağı için tek seed koşuldu (arşiv özeti). Sonraki kontrollü test ayrıca aynı seed'le kesintisiz tekrarın birebir aynı olduğunu gösterdi ([6. bölüm](#6-tekrarlanabilirlik)). Bu iki gözleme göre bu tasarımda etkin tekrar sayısı 1'dir. Gerçek bir tekrar için `temperature > 0` ya da farklı dönemler gerekir.

**Tamamlanmayan koşular.** Farklı dönemlerde sınamak için eğitim döneminden üç pencere seçildi (yükselen 2024 Q1, yatay 2024 Q3, toparlanan 2025 Q2). İlki 30 Kasım 2026'da başlatıldı ve koşullar 32–42. günlerdeyken (91 günün) durduruldu; öteki ikisi hiç başlamadı. GPU makinesi kullanılamaz olduğu için sürdürülmediler. Yarım koşulların sonuçlarına dayanan hiçbir sayı bu raporda yer almaz (arşivdeki veritabanı, "Dönem sağlamlığı" çalışmaları).

## 5. Bulgular

> Bu bölümdeki bütün sayılar doğrulama dönemine (2025-10-01 → 2026-03-31, 181 gün), tek seed'e aittir; test dönemi sonucu değildir. BTC al-ve-tut bu dönemde 10 000'den 5 749'a düştü.

### 5.1 Koşul karşılaştırması

**Çalışma 1** (4 LLM ajanı, düzeltme dalı):

| Koşul | Sharpe | %95 GA | MDD | Getiri | Sürü kor. | Ders tutarlılığı |
|---|--:|---|--:|--:|--:|--:|
| C0 | −2,44 | [−4,63, −0,17] | %51,6 | −%45,5 | 0,17 | – |
| C1 | −2,45 | [−4,69, −0,16] | %52,1 | −%46,4 | 0,17 | %82 |
| C1′ | −2,58 | [−4,69, −0,42] | %53,0 | −%48,0 | 0,22 | %78 |
| C2 | −2,39 | [−4,51, −0,24] | %49,8 | −%43,6 | 0,24 | %76 |
| C3 | −2,80 | [−5,00, −0,56] | %56,1 | −%50,5 | 0,31 | %81 |

Kaynak: `reports/ip6-dogrulama/calisma-1-031d081b/study-status.txt` (181 gün, blok 6, 2000 yeniden örnekleme).

**Çalışma 2** (`main` `60990b4`, PPO dahil):

| Koşul | Sharpe | %95 GA | MDD | Getiri | Sürü kor. | Ders tutarlılığı | Başarısız deneme (JSON / şema / portföy) |
|---|--:|---|--:|--:|--:|--:|---|
| C0 | −2,50 | [−4,74, −0,22] | %52,5 | −%46,6 | 0,17 | – | 0 / 0 / 15 |
| C1 | −2,40 | [−4,58, −0,11] | %50,3 | −%44,6 | 0,21 | %83 | 0 / 0 / 27 |
| C1′ | −2,58 | [−4,69, −0,41] | %53,0 | −%47,9 | 0,22 | %78 | 0 / 0 / 21 |
| C2 | −2,47 | [−4,62, −0,30] | %49,9 | −%44,0 | 0,29 | %76 | 0 / 0 / 18 |
| C3 | −2,80 | [−5,00, −0,56] | %56,1 | −%50,5 | 0,31 | %81 | 0 / 0 / 12 |

Kaynak: `reports/ip6-dogrulama/calisma-2-75b4ec85/study-status-ppo.txt` (181 gün, blok 6, 2000 yeniden örnekleme; forum filtresi `forum-filter-v3`).

Her koşulun Sharpe oranı iki çalışmada da negatiftir ve güven aralığı sıfırın altındadır: LLM ajanları bu dönemde ortalamada para kaybetti. Bu, koşullar arasındaki fark hakkında bir şey söylemez; dönemin kendisini yansıtır.

### 5.2 Koşul farkları

| Fark | Ölçtüğü | Çalışma 1: Δ Sharpe [%95 GA] | Çalışma 2: Δ Sharpe [%95 GA] | Hüküm |
|---|---|---|---|---|
| C1 − C0 | hafıza | −0,02 [−0,68, +0,66] | +0,10 [−0,55, +0,75] | fark gösterilemedi |
| C1 − C1′ | rejim bonusu | +0,13 [−0,34, +0,67] | +0,18 [−0,31, +0,75] | fark gösterilemedi |
| C2 − C1 | forum | +0,06 [−0,68, +0,78] | −0,07 [−0,73, +0,60] | fark gösterilemedi |
| C3 − C2 | güven ağırlığı | −0,41 [−1,00, +0,18] | −0,33 [−0,89, +0,26] | fark gösterilemedi |
| **C3 − C0** | hepsi (nicel hedef) | **−0,36 [−1,07, +0,33]** | **−0,29 [−1,01, +0,41]** | **fark gösterilemedi** |

Kaynak: `reports/ip6-dogrulama/calisma-1-031d081b/study-status.txt`, `reports/ip6-dogrulama/calisma-2-75b4ec85/study-status-ppo.txt`.

On güven aralığının onu da sıfırı içerir. H1–H5'in hiçbiri doğrulama döneminde desteklenmedi; aynı veriler bu hipotezleri çürütmek için de yeterli değildir (aralıklar geniştir: C3 − C0 için yaklaşık ±0,7 Sharpe). C1 − C0 ve C2 − C1 nokta tahminlerinin işareti iki çalışma arasında değişti. İki çalışma arasında LLM kararlarını etkilediği bilinen fark sürdürme hatasıdır ([6. bölüm](#6-tekrarlanabilirlik)); kod sürümü ve forum filtresi sürümü de farklıydı. Koşul farkları, böyle küçük değişikliklerin etkisiyle aynı ölçektedir.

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

Kaynak: `reports/ip6-dogrulama/calisma-2-75b4ec85/sonuc-ppo-kosusu.md` (Çalışma 2 ve parantez içleri), arşiv özeti (Çalışma 1).

Gözlemler (nokta değerler; hiçbirinin güven aralığı yoktur):

- Hiçbir kişilik bütün koşullarda en iyi değildir. `llm-sentiment` her koşulda BTC al-ve-tut'un altında kaldı.
- Bir koşulun bir ajana etkisi tutarlı bir yön göstermiyor: örneğin Çalışma 2'de `llm-mean-reversion` C1'de 6434, C1′'de 5100'dür; `llm-momentum` hafıza eklenen her koşulda C0'ın altındadır.
- C3'te dört LLM ajanının üçü (`mean-reversion`, `momentum`, `sentiment`) BTC al-ve-tut'un altındadır.

### 5.4 Sürü korelasyonu

| Koşul | Çalışma 1 [%95 GA] | Çalışma 2 [%95 GA] |
|---|---|---|
| C0 | 0,17 [0,03, 0,30] | 0,17 [0,03, 0,29] |
| C1 | 0,17 [0,01, 0,34] | 0,21 [0,03, 0,36] |
| C1′ | 0,22 [0,03, 0,34] | 0,22 [0,02, 0,34] |
| C2 | 0,24 [0,03, 0,44] | 0,29 [0,06, 0,50] |
| C3 | 0,31 [0,05, 0,49] | 0,31 [0,05, 0,49] |

| Fark | Çalışma 1 [%95 GA] | Çalışma 2 [%95 GA] | Hüküm |
|---|---|---|---|
| **C3 − C0** | **+0,13 [−0,04, +0,23]** | **+0,13 [−0,04, +0,23]** | **fark gösterilemedi** |
| C2 − C1 (forum) | +0,07 [−0,03, +0,16] | +0,09 [−0,06, +0,19] | fark gösterilemedi |
| C3 − C2 (güven ağırlığı) | +0,07 [−0,06, +0,16] | +0,01 [−0,09, +0,12] | fark gösterilemedi |
| C1 − C0 (hafıza) | −0,01 [−0,08, +0,09] | +0,03 [−0,05, +0,12] | fark gösterilemedi |

Kaynak: [`suru_korelasyonu.txt`](../reports/ip6-dogrulama/suru_korelasyonu.txt); aynı klasördeki betik ve `yatirilan_oran.csv` dosyalarıyla yeniden üretilir. Nokta değerleri `study-status` çıktılarıyla aynıdır.

Sürü korelasyonu iki çalışmada da C3'te en yüksektir ve forumlu koşullar forumsuz koşulların üstündedir; Çalışma 1'de C0 ile C1 neredeyse eşittir, Çalışma 2'de en düşük C0'dır. Bu sıralama H6 ile uyumludur, ama farkların güven aralıklarının hepsi sıfırı içerir: **forumun sürü davranışını artırdığı gösterilemedi.** C3'ün kararları iki çalışmada aynı olduğu için C3 − C0 satırlarının benzerliği bağımsız bir doğrulama değildir.

**Duyarlılık: ilk alım günü.** Bütün ajanlar nakitle başlar ve ilk gün piyasaya birlikte girer. Bu tek ortak sıçrama değeri belirgin biçimde yükseltir. O gün çıkarılınca:

| | Çalışma 1 [%95 GA] | Çalışma 2 [%95 GA] |
|---|---|---|
| C0 | 0,08 [0,02, 0,12] | 0,08 [0,02, 0,12] |
| C1 | 0,05 [−0,01, 0,11] | 0,10 [−0,00, 0,17] |
| C1′ | 0,07 [0,01, 0,16] | 0,07 [−0,01, 0,15] |
| C2 | 0,09 [0,02, 0,15] | 0,12 [0,04, 0,18] |
| C3 | 0,13 [0,04, 0,23] | 0,13 [0,04, 0,23] |
| **C3 − C0** | **+0,05 [−0,07, +0,19]** | **+0,05 [−0,06, +0,19]** |

Değerler yarıdan fazla düşer ve C3 − C0 farkı +0,13'ten +0,05'e iner. Yani yukarıdaki tablodaki düzeylerin ve farkın büyük kısmı dönem içindeki davranıştan değil, başlangıç alımından gelir. Hüküm değişmez. Bu duyarlılık çözümlemesi sonuçlar görüldükten sonra eklendi; `study status` çıktısındaki metrik ilk günü içerir.

### 5.5 PPO

PPO ajanı Çalışma 2'de dönemi 6297 ile bitirdi: iki kural ajanının (5749, 4944) ve LLM ajanı–koşul çiftlerinin çoğunun üstünde (C1 ve C2'deki `llm-mean-reversion` ile C1'deki `llm-risk-averse` hariç).

**Bu sayı iyimserdir ve adil bir karşılaştırma değildir.** PPO modeli tam da bu doğrulama dönemindeki skoruna göre seçildi (61 440 adımdaki model); dolayısıyla başarımı seçim yanlılığı içerir. Model tek seed ile eğitildi. Adil karşılaştırma ancak test döneminde yapılabilir (`reports/ip6-dogrulama/calisma-2-75b4ec85/sonuc-ppo-kosusu.md`).

### 5.6 Forum isabeti ve güven

Tavsiyeler 5 gün sonra gerçek fiyatla hükme bağlanır; nötr tavsiyeler sayılmaz.

Doğrulanan / çürüyen yönlü tavsiye ve parantez içinde diğer ajanların gönderene güveni:

| Ajan | C2, Çalışma 1 | C2, Çalışma 2 | C3, iki çalışmada da |
|---|:-:|:-:|:-:|
| `llm-mean-reversion` | 2 / 0 (0,75) | 1 / 3 (0,33) | 6 / 4 (0,58) |
| `llm-risk-averse` | 8 / 6 (0,56) | 7 / 6 (0,53) | 7 / 6 (0,53) |
| `llm-sentiment` | 1 / 0 (0,67) | 2 / 0 (0,75) | 1 / 3 (0,33) |
| `llm-momentum` | 0 / 2 (0,25) | 1 / 0 (0,67) | 1 / 0 (0,67) |

C2'de güven hesaplanır ama kullanılmaz (ağırlık herkes için 1/2). Kaynak: iki çalışmanın `forum_mesajlari.csv` dosyaları ve arşivdeki veritabanının `trust_scores` tablosu.

| | C2, Çalışma 1 | C2, Çalışma 2 | C3, iki çalışmada da |
|---|--:|--:|--:|
| Mesaj | 44 | 58 | 64 |
| Nötr mesaj | 25 | 36 | 36 |
| Hükme bağlanan yönlü tavsiye | 19 | 20 | 28 |
| Doğrulanan / çürüyen | 11 / 8 | 11 / 9 | 15 / 13 |

- Çalışma 2'nin C2 koşusunda 2 yönlü tavsiye, dönem bittiği için hükme bağlanmadı.
- Filtre iki çalışmada da hiçbir mesajı işaretlemedi.
- Saklanan ders sayısı (Çalışma 1 / Çalışma 2): C1 179 / 179, C1′ 149 / 149, C2 110 / 102, C3 88 / 88.

Yorum: yönlü tavsiyelerin isabeti yazı-turaya yakındır (C2'de 11/19 ve 11/20, C3'te 15/28) ve ajan başına hükme bağlanan tavsiye sayısı çok azdır (C2'de üç ajanda en çok 4). Aynı koşulun iki çalışmasında `llm-mean-reversion` 0,75'ten 0,33'e, `llm-momentum` 0,25'ten 0,67'ye geçti: skorlar birkaç gözleme bağlıdır. Bu kadar az gözlemle Beta güven skorları gönderenleri güvenilir biçimde ayıramaz; örneğin `llm-momentum` C3'te tek bir doğrulanan tavsiyeyle 0,67 güvene ulaşmıştır. Güven ağırlığının ayırt edecek bir sinyali olmadığı bir ortamda C3 − C2 farkının gösterilememesi beklenen bir sonuçtur. Bu bir yorumdur, ölçüm değildir.

### 5.7 Başarısız karar denemeleri

Çalışma 2'de ilk kez ölçüldü (PR #65). Her koşulda 724 LLM kararı vardır (181 gün × 4 ajan).

| Koşul | LLM kararı | Pozisyon korunan | Geçersiz JSON | Şema ihlali | Portföy kuralı ihlali |
|---|--:|--:|--:|--:|--:|
| C0 | 724 | 5 | 0 | 0 | 15 |
| C1 | 724 | 9 | 0 | 0 | 27 |
| C1′ | 724 | 7 | 0 | 0 | 21 |
| C2 | 724 | 6 | 0 | 0 | 18 |
| C3 | 724 | 4 | 0 | 0 | 12 |

Kaynak: `reports/ip6-dogrulama/calisma-2-75b4ec85/sonuc-ppo-kosusu.md`.

Bütün başarısız denemeler portföy kuralı ihlalidir (ağırlık toplamı 1'i aşıyor ya da aynı varlık iki kez geçiyor). Geçersiz JSON ve şema ihlali hiç yoktur: JSON şemasıyla kısıtlı üretim çalışıyor, ama şema "toplam ≤ 1" kuralını ifade edemiyor. Pozisyonu korunan 31 kararın hepsi üç denemede de aynı kurala takıldı; `temperature = 0` olduğu için yeniden deneme aynı çıktıyı üretir. Yani bugünkü yeniden deneme mekanizması bu hata türüne karşı etkisizdir. Olası düzeltme (yeniden denemede ihlalin ne olduğunu modele söylemek ya da ağırlıkları normalize etmek) prompt değişikliğidir ve `prompt_version` artışı gerektirir; yapılmadı.

### 5.8 Nicel hedeflerin doğrulama dönemindeki durumu

| Hedef (öneri formu) | Doğrulama dönemindeki durum | Kaynak |
|---|---|---|
| C3 LLM ortalama Sharpe'ında C0'a göre ≥ %15 iyileşme | **Karşılanmadı.** C3 − C0 farkı gösterilemedi (iki çalışmada da GA sıfırı içeriyor); nokta tahmininde C3'ün Sharpe'ı C0'ınkinden düşüktür (−2,80 / −2,44 ve −2,80 / −2,50). Hedef test dönemi için tanımlıydı; o dönemde sınanmadı | iki çalışmanın `study-status` çıktıları |
| En iyi LLM ajanında BTC al-ve-tut'a göre ≥ %30 daha düşük MDD | **Karşılanmadı.** BTC al-ve-tut MDD %49,5. En düşük MDD'li LLM ajanı Çalışma 1'de C2'deki `llm-risk-averse` (%41,9; yaklaşık %15 daha düşük), Çalışma 2'de C2'deki `llm-mean-reversion` (%42,8; yaklaşık %13 daha düşük) | koşuların kayıtlı özsermaye serileri, `mindex.domain.metrics.max_drawdown` |
| Post-mortem derslerinde ≥ %90 sayısal tutarlılık | **Karşılanmadı.** Koşul başına %76–%83 | iki çalışmanın `study-status` çıktıları |
| Karar çağrısı p95 < 10 sn | **Tek sunucuda karşılandı** (`decision-v4`: 5,08 sn; gerçek bağlamlı duman koşusu: 7,81 sn), **paralel koşan ana çalışmalarda karşılanmadı** (≈ 23 sn). Ayrıntı aşağıda | issue #54, `reports/llm-benchmark*.json`, `llm_kararlari.csv` |
| tick→ekran p95 < 500 ms; 50 izleyicide hata < %1 | **Yerel ölçümde karşılandı** (p95 4,2 ms, hata %0,00); dağıtım ölçümü değildir, k6 çalıştırılmadı | `loadtest/SONUC.md` |

**"%15 iyileşme" tanımı.** Öneri formu hedefi oran olarak yazar. İki koşulun Sharpe'ı da negatif olduğunda yüzde iyileşme iyi tanımlı değildir (−2,44'ten −2,80'e gidiş oranla ifade edilince yanıltıcı olur). Bu rapor o yüzden farkı mutlak Sharpe farkı ve güven aralığıyla verir.

**Karar gecikmesi.** Tek sunucuya ardışık 30 çağrıyla yapılan ölçümler:

| Ölçüm | GPU | n | p50 | p95 | Geçersiz JSON |
|---|---|--:|--:|--:|--:|
| `decision-v1` (`reports/llm-benchmark.json`) | RTX 6000 Ada | 30 | 4,48 sn | 5,26 sn | 0 |
| `decision-v2`, ders yok (`reports/llm-benchmark-decision-v2-lessons0.json`) | RTX 6000 Ada | 30 | 4,46 sn | 4,91 sn | 0 |
| `decision-v2`, 3 ders (`reports/llm-benchmark-decision-v2-lessons3.json`) | RTX 6000 Ada | 30 | 4,85 sn | 5,30 sn | 0 |
| `decision-v4`, hafıza ve forum bağlamı yok (issue #54, 24 Kasım 2026) | RTX 6000 Ada | 30 | 4,43 sn | 5,08 sn | 0 |
| `decision-v4` (issue #97, 20 Aralık 2026) | Tesla T4 (ücretsiz Colab) | 30 | 10,4 sn | 15,6 sn | 0 |

RTX 6000 Ada'da bütün ölçümler hedefi karşılar; aynı `decision-v4` prompt'u ücretsiz bulut GPU'sunda (T4) karşılamaz. Gerçek hafıza ve forum bağlamıyla, koşulların sırayla koştuğu 14 günlük duman koşusunda 280 kararın p95'i 7,81 sn'dir (issue #54). Ana çalışmalarda ise beş koşul aynı GPU'da paralel koştu ve kayıtlı gecikme (yeniden denemeler dahil) hedefin üstündedir:

| Koşul | Karar | Çalışma 1: p50 / p95 | Çalışma 2: p50 / p95 |
|---|--:|--:|--:|
| C0 | 724 | 15,4 / 20,0 sn | 15,7 / 20,3 sn |
| C1 | 724 | 17,3 / 22,9 sn | 17,7 / 23,4 sn |
| C1′ | 724 | 17,4 / 22,9 sn | 17,7 / 23,2 sn |
| C2 | 724 | 17,6 / 23,4 sn | 18,1 / 24,6 sn |
| C3 | 724 | 17,9 / 23,2 sn | 17,8 / 23,5 sn |
| Tümü | 3620 | 16,9 / 22,9 sn | 17,1 / 23,2 sn |

Kaynak: iki çalışmanın `llm_kararlari.csv` dosyaları, `gecikme_ms` sütunu.

Bu ölçümler çelişmez: ilki tek bir sunucunun hızını, ikincisi aynı GPU'yu paylaşan beş paralel koşunun hızını ölçer; paralel düzen toplam süreyi kısaltmak için seçildi. Öneri formundaki hedef hangisini kastettiğini söylemediği için iki sonuç birlikte verilir. Günlük mumla karar veren bir ajan için bu gecikme sonuçları etkilemez.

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

Test dönemi (2026-04-01 → 2026-09-30) **değerlendirilmedi**; mühür açılmadı ve veritabanı arşivinde bu döneme ait hiçbir deney yoktur. İki neden var:

1. **Donanım.** Çalışmaların koştuğu GPU makinesi 3 Aralık 2026'dan sonra kullanılamadı. Yerine denenen ücretsiz bulut GPU'sunda (Colab, Tesla T4) boru hattı 14 günlük bir denemede çalıştı, ama uzun koşular oturum ve kullanım sınırları yüzünden tamamlanamadı.
2. **Protokol.** Test dönemi yalnızca bir kez açılabilir ve ondan önce sabitlenmesi gereken kararlar (tekrar tasarımı, HMM etiketleme yöntemi, hedefin negatif Sharpe'taki tanımı, ajan seti) verilmedi (issue #97).

Bunun sonucu açıktır: öneri formundaki nicel hedef, tanımlandığı dönemde ne doğrulandı ne çürütüldü. Mühür korunduğu için bu değerlendirme sonradan, yapılandırma önceden sabitlenerek yapılabilir.

## 6. Tekrarlanabilirlik

### 6.1 Tasarımın sağladıkları

- Deneyler borsadan değil SHA-256 özetiyle mühürlenmiş Parquet anlık görüntülerinden okur.
- Model ve prompt sürümleri, rejim modelinin özeti, embedding modeli ve forum filtresi sürümü her deneyin kaydına yazılır; yarım bir koşu başka rejim modeli, embedding, post-mortem ya da forum ayarıyla sürdürülemez. PPO model dosyasının özeti kaydedilmez.
- Bootstrap üreteci sabit seed'lidir: aynı veri aynı güven aralığını verir.
- Kesilip sürdürülen koşunun kesintisiz koşuyla bit bit aynı olduğu testlerle gösterilmiştir. **Bu testlerin hepsi sahte modelle çalışır** (yanıt prompt'tan türetilir); gerçek modelle karşılaştırma 6.3'teki kontrollü testte elle yapıldı.
- LLM yanıtları istek gövdesinin SHA-256 özetiyle kalıcı olarak önbelleğe alınır (PR #80): aynı istek sunucuya ikinci kez sorulmaz. Önbellek iki çalışmadan sonra eklendi.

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

Kaynak: `reports/ip6-dogrulama/calisma-2-75b4ec85/sonuc-ppo-kosusu.md`.

Forum kullanmayan koşullarda (C0, C1, C1′) iki çalışmanın prompt sürümü aynıydı (`decision-v4`), yani fark beklenmiyordu. C2'de iki çalışma farklı forum filtresi sürümü kullandı, ama veriler farkı buna bağlamayı desteklemiyor: ilk karar farkı 2025-12-27'de, ilk forum gönderisi farkı ise ancak 2026-01-01'dedir ve C3 iki filtre sürümüyle de aynı çıktı.

Etkisi:

- Tek bir ajanın dönem sonu özsermayesi iki koşu arasında 723 birime kadar değişti (C1 `llm-mean-reversion`: 5711 → 6434). Bu, koşullar arasındaki ajan düzeyi farklarla aynı büyüklüktedir.
- Koşul düzeyinde Sharpe en çok 0,08 değişti (C2: −2,39 → −2,47) ve hiçbir hüküm değişmedi.
- [5.2](#52-koşul-farkları)'deki güven aralıkları bu değişkenliği içermez.

### 6.3 Kontrollü test (30 Kasım 2026)

Aynı C1 deneyi (commit `47a9f9b`, 2025-10-01 → 2025-12-31, seed 1, 4 LLM + `buy-hold-btc` + `equal-weight` + `ppo`, `decision-v4`, HMM `trend-30`) dört kopya olarak, her biri ayrı tek slotlu llama-server'da aynı anda koşuldu ve 91 karar gününün hedef ağırlıkları karşılaştırıldı. Tablodaki sayılar, kesintisiz `a` koşusuyla birebir aynı olan kararlardır:

| Koşu | mean-reversion | momentum | risk-averse | sentiment | İlk fark |
|---|---|---|---|---|---|
| `a2`: kesintisiz kopya | 91/91 | 91/91 | 91/91 | 91/91 | – |
| Çalışma 2 (28 Kasım) | 91/91 | 91/91 | 91/91 | 91/91 | – |
| `b`: 2025-11-16'da öldürülüp sürdürüldü | 46/91 | 46/91 | 91/91 | 91/91 | 2025-11-16 |
| `c`: kesintisiz, `cache_prompt: false` | 91/91 | 40/91 | 91/91 | 49/91 | 2025-11-05 |
| Çalışma 1 (27 Kasım, kesilip sürdürüldü) | 80/91 | 91/91 | 91/91 | 91/91 | 2025-12-20 |

- **Sınanan C1 koşusunda kesintisiz tekrar bit bit aynıdır:** `a` ve `a2`, eşzamanlı GPU yükü altında, gerekçe metinleri dahil 91 günde birebir aynı çıktı.
- **Öldürülüp sürdürülen `b` koşusu, kesildiği günden itibaren ayrışıyor.**
- **Her kesinti ayrışma üretmiyor:** Çalışma 2'nin C1 koşusu da 5–7. günde kesilip sürdürülmüştü, ama 91 günde `a` ile aynı kaldı.

### 6.4 Kök neden ve düzeltme (1 Aralık 2026)

Checkpoint PostgreSQL'in `jsonb` türünde saklanıyordu ve `jsonb` nesne anahtarlarının sırasını korumaz. Sürdürülen koşuda portföydeki varlıklar alım sırasıyla değil `jsonb` sırasıyla geri geliyor, bu sıra prompt'taki portföy alanına yansıyordu. Yani sürdürülen koşu aynı gün için **farklı bir istek** gönderiyordu:

```
kesintisiz : "weights":{"ASSET_A":0.3056,"ASSET_B":0.1996,"ASSET_D":0.1945,"ASSET_E":0.0594,"ASSET_C":0.2406}
sürdürülen : "weights":{"ASSET_A":0.3056,"ASSET_B":0.1996,"ASSET_C":0.2406,"ASSET_D":0.1945,"ASSET_E":0.0594}
```

Kesilen ve kesilmeyen iki koşunun istek gövdeleri karşılaştırıldığında kesintiden önceki 33 istek bayt bayt aynıydı; sonraki 17 isteğin 4'ü yalnızca bu sırada farklıydı.

İlk şüphe sunucunun aynı isteğe farklı yanıt vermesiydi; bu açıklama desteklenmedi. 101 gerçek istek üç farklı sırayla, `cache_prompt` açık ve kapalı gönderildi ve bütün yanıtlar aynı çıktı; yarıda kesilen bir isteğin ardından yapılan 66 denemede de fark görülmedi.

**Düzeltme (PR #82):** varlıklar checkpoint'e sıralı çift listesi olarak yazılır; prompt ve kesintisiz koşuların çıktısı değişmez. Düzeltme sahte modelle çalışan testle korunur; gerçek model sunucusuyla öldür/sürdür doğrulaması GPU makinesi olmadığı için **yapılmadı**.

**Açık kalan:** `c` koşusunun (`cache_prompt: false`) neden ayrıştığı açıklanamadı; o koşu kesintisizdi ve yeniden gönderme testinde bu ayarın etkisi görülmedi.

**Sonuçlara etkisi.** Çalışma 1'deki ayrışmanın büyük olasılıkla nedeni bu hatadır: C0 ve C1'de ilk fark sürdürme gününe ya da ertesi güne denk gelir. Kesin değildir, çünkü Çalışma 1'in kendi istek gövdeleri karşılaştırılmadı, iki çalışma farklı kod sürümüyle koştu (kod farkının etkisi dışlanmış değildir) ve C1′'de ilk fark sürdürmeden 18 gün sonra başlar. Bu yüzden Çalışma 2 referans alınır. Çalışma 2'nin C3 koşusu hiç kesilmedi; C0–C2 koşuları 5–7. günde kesildi, kesintisiz kopyayla karşılaştırılan C1'de 91 günde fark bulunmadı. C0, C1′ ve C2 için böyle bir karşılaştırma yapılmadı.

**Yöntem dersi.** Prompt'taki varlık sırası gibi bilgi taşımayan bir değişiklik modelin kararlarını değiştirebildi ve büyük olasılıkla tek bir ajanın altı aylık sonucunu koşul farkları kadar oynattı. `temperature = 0` ile tek koşuya dayanan LLM ajanı karşılaştırmaları bu yüzden ihtiyatla okunmalıdır.

Kaynak: issue #72, [`tekrarlanabilirlik-72/`](../reports/ip6-dogrulama/tekrarlanabilirlik-72/), PR #82.

## 7. İsterlerin karşılanma durumu

Aşağıdaki tablo [kanıt denetimine](../reports/ip6-dogrulama/isterler/kanit-denetimi.md) (commit `47a9f9b`) dayanır ve sonradan birleşen PR'larla (#73–#82) güncellendi. `main` üzerindeki son CI koşusu (commit `7918661`, 20 Aralık 2026) yeşildir: backend 992 test geçti, 31 test beklenen başarısızlık (`xfail`), gerçek model isteyen 4 test seçilmedi, kapsam %97,5; arayüz 124 birim testi ve 21 Playwright testi geçti; Trivy ve gitleaks taraması temiz.

Durumlar: **karşılandı** (kod ve onu kapsayan test var), **kısmen** (kod var ama test yok ya da kriterin bir kısmı eksik).

### 7.1 Fonksiyonel isterler

| İster | Durum | Denetimden sonra değişen | Açık kalan |
|---|---|---|---|
| F1 Kimlik doğrulama | karşılandı | – | – |
| F2 Deney yönetimi | karşılandı | Arayüzde "YAML'dan yükle" eklendi ve test edildi (PR #76) | – |
| F3 Replay simülasyonu | kısmen | Oynatma hızlarına 50× eklendi, hız ve duraklat/devam test edildi (PR #76); LLM yanıt önbelleği eklendi (PR #80), sürdürme hatası düzeltildi (PR #82) | Hız ve duraklatma yalnızca ekrandaki gösterimi etkiler, sunucudaki koşu duraklatılamaz. Sürdürme düzeltmesi gerçek modelle doğrulanmadı (6.4) |
| F4 Canlı paper-trading | kısmen | Gerçek Binance'la kural ajanlarıyla kısa bir elle deneme yapıldı (3.11) | Uzun süreli canlı koşu yok; gerçek bağlayıcının otomatik testi yok |
| F5 Canlı borsa ekranı | karşılandı | Al/sat işaretleri test edildi (PR #76; grafik kütüphanesi testte sahte, kütüphaneye verilen girdi doğrulanıyor) | Tarayıcı ile gerçek backend WebSocket'i birlikte hiçbir testte koşmuyor |
| F6 Ajan detayı | karşılandı | Ajan portföy grafiği ve API'deki `equity` alanı test edildi (PR #76) | – |
| F7 Forum ve hafıza tarayıcı | karşılandı | Tarayıcıdaki ders araması hibrit aramaya geçti (PR #78) | – |
| F8 Raporlama | kısmen | Düğme "Yazdır / PDF kaydet" oldu ve `window.print` çağrısı test edildi (PR #76) | PDF dosyası üretilmiyor, tarayıcının yazdırma penceresi açılıyor. CSV yalnızca ajan metriklerini içeriyor; koşul karşılaştırması ve sürü korelasyonu dosyada yok |
| F9 `BaseAgent` ve MCP | karşılandı | MCP misafiri kayıtlı deneylere katılabiliyor (PR #77) | Çalışmalar MCP misafirini bilerek reddediyor; misafirli canlı deney test edilmedi |

### 7.2 Fonksiyonel olmayan isterler

| İster | Durum | Denetimden sonra değişen | Açık kalan |
|---|---|---|---|
| NF1 Performans | kısmen; karar gecikmesi hedefi yalnızca tek sunucuda karşılandı | 50 izleyicili WebSocket yük testi yazıldı ve yerelde ölçüldü: akış→izleyici p95 4,2 ms, hata %0,00 (PR #73) | Ölçüm localhost'ta, tek koşu, tarayıcısız; k6 betiği yazıldı ama çalıştırılmadı. Karar p95'i Langfuse'ta değil yerel ölçümde; çalışma koşullarında p95 hedefin üstünde ([5.8](#58-nicel-hedeflerin-doğrulama-dönemindeki-durumu)) |
| NF2 Güvenilirlik | karşılandı | Aşırı oynaklık testleri eklendi (PR #78) | Yeniden deneme portföy kuralı ihlaline karşı etkisiz ([5.7](#57-başarısız-karar-denemeleri)) |
| NF3 Güvenlik | karşılandı | CI'daki güvenlik taraması `main` üzerinde yeşil | Forum filtresinin bilinen kaçakları var (8. bölüm) |
| NF4 Gözlemlenebilirlik | kısmen | – | Langfuse'a aktarım gerçek bir Langfuse sunucusuna karşı hiç doğrulanmadı (yalnızca sahte exporter ile test) |
| NF5 Tekrarlanabilirlik ve bakım | kısmen | LLM yanıt önbelleği eklendi (PR #80) | Docker Compose yalnızca veritabanını başlatıyor (API, arayüz, llama-server, Langfuse servisi ve Dockerfile yok) |

### 7.3 İş paketleri

| İP | Kapsam (öneri formu) | Durum |
|---|---|---|
| İP1 | Analiz, diyagramlar, isterler, repo iskeleti | tamamlandı |
| İP2 | Tıklanabilir prototip, ER, şema, veri sözlüğü | tamamlandı |
| İP3 | Veri hattı, EDA, simülatör, kural ajanları, ilk LLM ajanı, hız ölçümü | tamamlandı |
| İP4 | FastAPI, migration'lar, JWT, PPO ve HMM | tamamlandı; HMM etiketleme yöntemi geçici |
| İP5 | Arayüzün gerçek API'ye bağlanması, hafıza, post-mortem | tamamlandı |
| İP6 | Forum, LLM bağlantısı, Langfuse izleme, C0–C3 koşuları | kısmen: koşular doğrulama döneminde ve tek seed ile yapıldı; PydanticAI kullanılmadı; Langfuse gerçek sunucuda doğrulanmadı |
| İP7 | Uçtan uca MVP, canlı mod, borsa ekranı, MCP, canlı ileri test | kısmen: canlı mod ve MCP yazıldı; canlı ileri test yapılmadı |
| İP8 | Docker Compose ve Caddy ile VPS'e dağıtım, Tailscale | yapılmadı (kodda yalnızca veritabanı servisi var) |
| İP9 | k6 stres testi, pytest ve Playwright, AI uç durum testleri, güvenlik kontrolü | kısmen: yük testi Python aracıyla ve yerelde, k6 çalıştırılmadı; diğer testler tamam |
| İP10 | Final rapor, kullanıcı kılavuzu, demo videosu, v1.0 etiketi, sunum | sürüyor: bu rapor ve [kullanım kılavuzu](kullanim-kilavuzu.md) hazır |

Öneri formu Kasım–Aralık 2026 için canlı paper-trading ile bir ileri test öngörüyordu; yapılmadı.

## 8. Sınırlılıklar ve geçerlilik tehditleri

**Deney tasarımı**

- **Test dönemi değerlendirilmedi.** Bütün sonuçlar doğrulama dönemindendir ([5.10](#510-test-dönemi)). Projenin en önemli eksiği budur.
- **Tek seed, tek koşu.** Her koşul bir kez koşuldu. Öneri formundaki 5 seed uygulanmadı; seed parametresi `temperature = 0` altında yapılan denemede (56/56 karar) kararları değiştirmedi, yani etkin tekrar sayısı 1'dir ([4.7](#47-seed-tasarımı)).
- **Tek dönem, tek piyasa yönü.** Bütün sonuçlar BTC'nin yaklaşık −%42 düştüğü tek bir ayı dönemine aittir. Long-only ajanlar için bu dönemde iyi bir sonuç ancak nakde geçmekle mümkündü. Hafıza ve forumun yükselen ya da yatay piyasadaki etkisi hakkında hiçbir veri yoktur.
- **Güven aralıkları yalnızca günler arası değişkenliği yansıtır.** Küçük girdi değişikliklerinin etkisi (ajan düzeyinde 723 birime kadar) aralıklara dahil değildir; gerçek belirsizlik raporlanandan büyüktür.
- **İstatistiksel güç düşük.** 181 günde C3 − C0 için aralık yaklaşık ±0,7 Sharpe genişliğindedir; küçük ya da orta büyüklükte bir etki olsa bile bu tasarımla gösterilemezdi. Null sonuç "etki yok" anlamına gelmez.
- **Doğrulama dönemi ayar dönemidir.** Prompt'lar, hafıza sabitleri ve HMM etiketleme yöntemi bu dönemde geliştirildi; dönemin ilk beş ayı model yayımından öncedir. Buradaki sonuçlar bağımsız bir sınama değildir.
- **Sürü metriği başlangıç alımına duyarlı.** Değerlerin yarıdan fazlası ilk günkü ortak girişten gelir ([5.4](#54-sürü-korelasyonu)); metrik ayrıca hangi varlığın alındığını görmez.
- **Çoklu karşılaştırma.** Sharpe ve sürü korelasyonu farkları ayrı ayrı %95 aralıkla raporlanıyor; düzeltme yapılmadı. Hiçbir fark anlamlı çıkmadığı için sonucu etkilemiyor.

**Modeller**

- **PPO seçim yanlılığı.** PPO modeli doğrulama dönemindeki skoruna göre seçildi ve aynı dönemde raporlandı; tek seed ile eğitildi. 6297 değeri adil bir kıyas değildir.
- **HMM etiketleme geçici.** Dört yöntemden hiçbiri seçim kuralını tam sağlamadı; `trend-30` geçici olarak seçildi. C1 − C1′ farkı (rejim bonusu) ve derslerin rejim etiketleri bu seçime bağlıdır. Çalışma 1'in C1 koşusunda kararların 420'si yatay, 304'ü ayı rejiminde verildi; boğa etiketi hiç görülmedi (`reports/ip6-dogrulama/calisma-1-031d081b/llm_kararlari.csv`), yani rejim eşleşmesi bu dönemde yalnızca iki etiket arasında ayrım yaptı.
- **Tek model, tek nicemleme.** Bulgular Qwen3.5-9B Q4_K_M'ye özgüdür; daha büyük ya da farklı bir modele genellenemez.
- **Düşünme modu kapalı.** Öneri formu ders adımını düşünme modu açık öngörüyordu; uygulamada ders adımı da düşünme kapalı çalışıyor.
- **Ders tutarlılığı içerik kalitesini ölçmez.** Denetim sayıların ve yönün tabloyla uyumunu sınar; dersin yararlı olup olmadığını sınamaz.

**Forum ve güvenlik**

- **Güven için az gözlem.** Ajan başına hükme bağlanan yönlü tavsiye sayısı çok düşük (5.6); Beta skorları gönderenleri güvenilir biçimde ayıramıyor.
- **C3 − C2 iki etkiyi birlikte ölçer.** Mutlak ağırlık nedeniyle fark hem gönderen ayrımını hem forumun genel ağırlık düzeyini içerir (3.6).
- **Forum filtresinin bilinen kaçakları.** `forum-filter-v3` bir kalıp filtresidir. Yakalamadığı bilinen enjeksiyon türleri `backend/tests/test_forum_adversarial.py` içinde beklenen başarısızlık (`xfail(strict=True)`) olarak kayıtlıdır: harfleri aralıklı ya da rakamla yazma, benzer görünen Kiril harfleri, base64, anahtar sözcük kullanmayan başka sözlerle anlatım, Almanca / İspanyolca, Türkçe rol etiketleri ve sahte yetkiyle yazılmış "tavsiye". Kalıplar tamamlanmış deneylerle karşılaştırılabilirlik için dondurulmuştur. Başarılı bir enjeksiyonun en kötü sonucu bir ajanın o günkü kararını etkilemesidir; bu etki ölçülen sürü davranışından ayırt edilemeyebilir. Çalışmalardaki bütün gönderiler ajanların kendisinden geldiği ve iki çalışmada da hiçbir mesaj işaretlenmediği için bu, bugünkü sonuçları değil, dış ajanlara açık bir arenayı ilgilendirir.

**Sistem ve doğrulama**

- **Canlı mod gerçek Binance akışıyla yalnızca kısa süre denendi.** Otomatik canlı mod testlerinin hepsi sahte akışla çalışır; canlı modda LLM ajanı denenmedi. Öneri formundaki canlı ileri test (Kasım–Aralık 2026) için veri yoktur.
- **Langfuse'a aktarım gerçek bir sunucuya karşı hiç doğrulanmadı.** İzler yalnızca bellek içi ve sahte exporter ile test edildi.
- **Yük testi yalnızca localhost'ta.** Ağ gecikmesi sıfır, tek koşu, tarayıcı çizimi dahil değil, k6 çalıştırılmadı; sonuç bir alt sınırdır (`loadtest/SONUC.md`).
- **Karar gecikmesi çalışma koşullarında hedefin üstünde** (5.8).
- **Dağıtım yapılmadı.** Sistem yalnızca geliştirme makinesinde çalıştırıldı; işçi süreci, Redis ve VPS dağıtımı tasarımda kaldı.
- **Çalışma 1 `main` dışındaki bir dalda koştu** ve o çalışmanın HMM model dosyaları ile veri anlık görüntüleri sonradan silindi; Çalışma 1 aynı girdilerle yeniden üretilemez, veritabanı yedeği ve CSV dökümleri durur. Çalışma 2'nin HMM ve PPO modelleri ile eğitim ve doğrulama verisi arşivdedir (Ek B).
- **İsterler denetimi kod okunarak yapıldı;** her kabul kriteri tek tek çalıştırılarak değil, kodu ve kapsayan testi bulunarak değerlendirildi. Testlerin kendisi CI'da yeşildir (7. bölüm).

## 9. Sonuç ve gelecek çalışma

### 9.1 Sonuç

Mindex, öneri formunda tanımlanan arenayı büyük ölçüde hayata geçirdi: veri hattı ve mühürlü test seti, simülatör, kural / PPO / LLM ajanları, sayısal denetimli post-mortem, rejim etiketli hafıza, güven ağırlıklı forum, koşul karşılaştırması ve güven aralıkları, web arayüzü, MCP sunucusu ve canlı mod yazıldı ve testlerle kapsandı. Test dönemi değerlendirmesi, dağıtım, canlı ileri test ve bazı doğrulamalar (gerçek Langfuse, k6) yapılmadı.

Araştırma sorusunun bu projedeki cevabı şudur: **doğrulama döneminde, tek seed ile, kalıcı hafızanın ya da forumun LLM ajanlarının riske göre düzeltilmiş getirisini değiştirdiği gösterilemedi.** Hedeflenen C3 − C0 karşılaştırmasında fark gösterilemedi; nokta tahmini hedefin ters yönündedir. Sürü korelasyonunun nokta tahminleri forumlu koşullarda daha yüksektir (C3 − C0: +0,13), ama bu farkın güven aralığı da sıfırı içerir ve ilk alım günü çıkarılınca fark +0,05'e iner; paylaşımın sürü davranışına yol açtığı da gösterilemedi. Öneri formu bu olasılığı bir risk olarak öngörmüş ("hafıza/forum anlamlı fark üretmez") ve olumsuz bulgunun hipotez testi olarak raporlanmasını planlamıştı; bu rapor onu yapıyor. Tek dönem ve etkin olarak tek koşu nedeniyle istatistiksel güç düşüktür: sonuç "etki yok" değil, "bu verilerle bir etki gösterilemedi" diye okunmalıdır.

Projenin ikinci, öngörülmemiş bulgusu yöntemseldir: sınanan C1 koşusunda kesintisiz tekrar bit bit aynıydı (91 gün), ama prompt'ta yalnızca varlık sırasını değiştiren bir sürdürme hatası kararları değiştirdi ve büyük olasılıkla tek bir ajanın sonucunu koşul farkları kadar oynattı. Tek koşuya dayanan LLM ajanı karşılaştırmalarının güven aralıkları bu duyarlılığı içermez ve olduğundan dar görünür.

### 9.2 Gelecek çalışma

Öncelik sırasıyla:

1. Test döneminden önce sabitlenmesi gerekenler:
   - gerçek bir tekrar tasarımı kurmak: `temperature > 0` ile bağımsız koşular ve farklı piyasa dönemleri (yükselen, yatay, toparlanan); öneri formundaki "fark rejim bazında incelenir" planını uygulamak;
   - portföy kuralı ihlalini gidermek (yeniden denemede ihlali modele bildirmek ya da ağırlıkları normalize etmek), `prompt_version` artışıyla;
   - HMM etiketleme yöntemini kesinleştirmek;
   - sürdürme düzeltmesini gerçek model sunucusuyla doğrulamak;
   - sürü metriğini ilk alım gününü dışarıda bırakacak biçimde tanımlamak.
2. Test dönemini, bu yapılandırma ve hedef tanımı yazılı olarak sabitlendikten sonra, insan kararıyla bir kez açmak.
3. Prompt'un bilgi taşımayan değişikliklere (varlık sırası, biçim) duyarlılığını sistemli olarak ölçmek.
4. Uzun süreli canlı ileri testi başlatmak, izlemeyi gerçek Langfuse sunucusuyla doğrulamak.
5. Dağıtım (İP8), k6 ile ağ üzerinden yük testi, sunucu tarafında duraklatma.
6. Forum filtresinin bilinen kaçaklarını kapatmak (dış ajanlara açılmadan önce).

## Kaynakça

Öneri formundaki kaynakçaya bootstrap yönteminin kaynağı eklenmiştir.

- Bikhchandani, S., Hirshleifer, D., & Welch, I. (1992). A theory of fads, fashion, custom, and cultural change as informational cascades. *Journal of Political Economy, 100*(5), 992–1026.
- Glasserman, P., & Lin, C. (2023). *Assessing look-ahead bias in stock return predictions generated by GPT sentiment analysis* [Preprint]. arXiv:2309.17322.
- Hamilton, J. D. (1989). A new approach to the economic analysis of nonstationary time series and the business cycle. *Econometrica, 57*(2), 357–384.
- Jøsang, A., & Ismail, R. (2002). The beta reputation system. In *Proceedings of the 15th Bled Electronic Commerce Conference*. Bled, Slovenya.
- Liu, X.-Y., Yang, H., Chen, Q., Zhang, R., Yang, L., Xiao, B., & Wang, C. D. (2020). *FinRL: A deep reinforcement learning library for automated stock trading in quantitative finance* [Preprint]. arXiv:2011.09607.
- Model Context Protocol. (2025). *Model Context Protocol specification* (Sürüm 2025-11-25). https://modelcontextprotocol.io/specification/2025-11-25
- Park, J. S., O'Brien, J. C., Cai, C. J., Morris, M. R., Liang, P., & Bernstein, M. S. (2023). Generative agents: Interactive simulacra of human behavior. In *Proceedings of the 36th Annual ACM Symposium on User Interface Software and Technology (UIST '23)*. ACM.
- Politis, D. N., & Romano, J. P. (1992). A circular block-resampling procedure for stationary data. In R. LePage & L. Billard (Eds.), *Exploring the limits of bootstrap* (ss. 263–270). Wiley.
- Qwen Team. (2026, Şubat). *Qwen3.5: Towards native multimodal agents*. https://qwen.ai/blog?id=qwen3.5
- Shinn, N., Cassano, F., Gopinath, A., Narasimhan, K., & Yao, S. (2023). Reflexion: Language agents with verbal reinforcement learning. *Advances in Neural Information Processing Systems, 36*.
- Strateji ve Bütçe Başkanlığı. (2023). *On İkinci Kalkınma Planı (2024–2028)*. T.C. Cumhurbaşkanlığı.
- Xiao, Y., Sun, E., Luo, D., & Wang, W. (2024). *TradingAgents: Multi-agents LLM financial trading framework* [Preprint]. arXiv:2412.20138.
- Yu, Y., Li, H., Chen, Z., Jiang, Y., Li, Y., Zhang, D., Liu, R., Suchow, J. W., & Khashanah, K. (2024). FinMem: A performance-enhanced LLM trading agent with layered memory and character design. *Proceedings of the AAAI Symposium Series, 3*(1), 595–597. https://doi.org/10.1609/aaaiss.v3i1.31290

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

Çalışma 2'nin oluşturulması ve koşturulması (`backend/` içinden; `<e-posta>` kayıtlı bir araştırmacı):

```bash
uv run mindex study create --owner <e-posta> --name "C0-C3 + PPO, 181 gun (main)" --seeds 1 \
  --agents llm-momentum llm-mean-reversion llm-sentiment llm-risk-averse buy-hold-btc equal-weight ppo
uv run mindex study start <id>
```

Komut, deneyin kayıtlı yapılandırmasından geri çıkarıldı (dönem, varlıklar, komisyon ve kayma varsayılan değerlerdedir). Varsayılandan farklı ayarlar: `MINDEX_REGIME_MODEL_PATH` (`trend-30` modeli), `MINDEX_PPO_MODEL_DIR` (seed-1 modeli) ve `MINDEX_LLM_TIMEOUT_SECONDS=180`. Koşullar `study start` yerine [`run_parallel.py`](../reports/ip6-dogrulama/run_parallel.py) ile beş sunucuda paralel koşturuldu.

Yeniden üretimde beklenmesi gereken: aynı veriyle kural ajanlarının ve bootstrap aralıklarının birebir aynı çıkması. LLM kararları aynı model dosyası, llama.cpp sürümü ve GPU ile kesintisiz bir C1 koşusunda 91 gün boyunca aynı çıktı (6.3); başka donanım ya da sürümde aynı çıkacağı sınanmadı.

### Ek B. Kaynak dosyalar

| Dosya | İçerik |
|---|---|
| [`reports/ip6-dogrulama/README.md`](../reports/ip6-dogrulama/README.md) | Ham verilerin dizini ve sütun açıklamaları |
| `reports/ip6-dogrulama/calisma-1-031d081b/` | Çalışma 1: `study-status.txt` ve CSV dökümleri |
| `reports/ip6-dogrulama/calisma-2-75b4ec85/` | Çalışma 2: `study-status-ppo.txt`, `sonuc-ppo-kosusu.md` ve CSV dökümleri |
| `reports/ip6-dogrulama/suru_korelasyonu.py`, `.txt` | Sürü korelasyonu güven aralıkları: betik ve çıktısı |
| `reports/ip6-dogrulama/tekrarlanabilirlik-72/` | Tekrarlanabilirlik testinin kayıtları (issue #72) |
| `reports/ip6-dogrulama/isterler/kanit-denetimi.md` | İsterlerin kanıt denetimi (commit `47a9f9b`) |
| `reports/baseline-validation.md`, `reports/llm-benchmark*.json` | İP3 baseline'ı ve LLM hız ölçümleri |
| `loadtest/SONUC.md` | NF1 yerel yük testi sonucu |
| Depodaki [`arsiv/meryem-yerel-ortam-2026-12`](https://github.com/recepbulbul/Mindex/tree/arsiv/meryem-yerel-ortam-2026-12) dalı | Veritabanı yedeği, HMM ve PPO modelleri, eğitim ve doğrulama verisi, koşu günlükleri; Çalışma 1'in özet yazısı `sonuclar/README.md` (metinde "arşiv özeti") |

---

[← Belge dizini](README.md)
