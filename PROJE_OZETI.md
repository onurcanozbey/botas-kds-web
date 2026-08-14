# BOTAŞ Akıllı Envanter Sistemi — Proje Bağlam Özeti

> Bu dosya, projeyi bilmeyen birine (veya bir yapay zekâ sohbetine) tek seferde
> bağlam aktarmak için yazılmıştır. Projenin ne olduğunu, nasıl kurgulandığını,
> hangi kararların neden alındığını ve şu anki durumunu içerir.

---

## 1. Proje Nedir?

**BOTAŞ Akıllı Envanter Sistemi.**

BOTAŞ bünyesindeki envanterlerin stok planlaması ve yönetiminin gerçekleştirildiği,
Endüstri Mühendisliği yöntemlerinin kullanıldığı bir karar destek sistemidir (KDS).

**Bizden beklenen çıktı:** sistemin **optimum stok planlama çıktısını** vermesi —
kalem başına EOQ, güvenlik stoku, yeniden sipariş noktası ve Min-Max seviyeleri.

Marmara Üniversitesi Endüstri Mühendisliği 3. sınıf öğrencisinin BOTAŞ Bilgi
Teknolojileri stajı kapsamında geliştirdiği bir Kavram Kanıtı (Proof of Concept).

**Çözdüğü problem:** Kurumlar yedek IT donanımı (sunucu diski, RAM, UPS bataryası,
ağ anahtarı vb.) stoklarken genellikle sabit bir talep hızı varsayar. Oysa donanımlar
yaşlandıkça arıza olasılıkları değişir — çoğunda artar. Sonuç: ya gereksiz stok
tutulur (bağlı sermaye), ya da arıza anında yedek bulunmaz (kesinti, SLA ihlali).

**Yaklaşım:** İki aşamalı bir hesaplama motoru.

1. **Weibull güvenilirlik modeli** filodaki cihazların yaşına bakarak "önümüzdeki
   12 ayda kaç tanesi arızalanır?" sorusunu istatistiksel olarak yanıtlar.
2. Bu **dinamik talep tahmini**, klasik **EOQ** (Ekonomik Sipariş Miktarı) modeline
   girdi olarak verilir ve optimum sipariş miktarı, güvenlik stoku ve yeniden
   sipariş noktası hesaplanır.

Sistem daha sonra **yedi envanter kategorisine** genişletildi. Her kategori kendi
matematiğiyle hesaplanır (bkz. bölüm 5): arızalanan donanım Weibull+EOQ ile,
bozulabilir gıda Newsvendor+FEFO ile, hayati koruyucu ekipman Min-Max ile, proje
bazlı inşaat malzemesi MRP ile. Ayrıca kalıcı bir veri katmanı, BOTAŞ'ın gerçek
**23 biriminden** oluşan yerleşke yapısı, dört rollü yetkilendirme ve
bir sipariş iş akışı eklendi.

Sonraki aşamada sisteme **sahadan girdi** yolu açıldı: kullanıcılar kendi birimleri
için **talep (ticket)** oluşturur, yerleşke yöneticisi bunu ya siparişe dönüştürür
ya da gerekçesiyle kapatır. Böylece hesaplama motorunun ürettiği "yukarıdan aşağı"
sipariş önerileriyle sahanın gözlemi aynı kuyrukta buluşur.

Son aşamada sistem **kendi kendini kurabilir** hale getirildi: ürün, kategori,
bölge ve kullanıcı tanımlarının hepsi arayüzden yönetiliyor. Kategoriler eskiden
kodda bir enum'du; artık veritabanından geliyor ve her kategori eklenirken
hesaplama motoru seçiliyor. Kendi kaydını oluşturma akışı kaldırıldı — hesaplar
yalnızca yönetici tarafından açılıyor.

> **Önemli:** Projedeki tüm veriler **sentetiktir**. BOTAŞ'a ait gerçek donanım,
> arıza veya envanter verisi kullanılmamıştır (KVKK ve bilgi güvenliği gereği).
> Sentetik veri `backend/app/core/data_generator.py` içinde üretilir.

---

## 2. Projenin Geçmişi (önemli bağlam)

Proje **iki kez** teslim edildi:

| | 1. sürüm | 2. sürüm | 3. sürüm | 4. sürüm (güncel) |
|---|---|---|---|---|
| Teknoloji | Tek dosyalık **Streamlit** | **FastAPI + React** | + **SQLAlchemy/SQLite**, JWT | + talep akışı, yönetim panelleri |
| Kapsam | Tek kategori (IT donanımı) | Tek kategori | **7 kategori, 5 motor** | 7 kategori, 5 motor |
| Yerleşke | — | — | 3 (temsilî) | **23** (gerçek BOTAŞ birimleri, üç bölüm) |
| Rol | — | — | 2 (yönetici / görüntüleyici) | **4** (+ yerleşke yöneticisi, saha kullanıcısı) |
| Kalıcılık | Yok | Yok | **Var** (11 tablo) | Var (**13 tablo**) |
| Test | 8 | 36 | 178 | **299** |
| Durum | **Silindi** (`botas_it_kds/`) | — | — | Aktif (`botas-kds-web/`) |

İlk sürümde hesaplama mantığı ile arayüz aynı süreçte iç içeydi. Kavram kanıtı için
yeterliydi ama kurumsal ortama taşınamazdı: her etkileşimde betiğin tamamı baştan
çalışıyor, grafikler sunucuda PNG olarak üretiliyor, hesaplama motoru arayüzden
bağımsız kullanılamıyordu.

Şu anki sürüm bu yapıyı baştan kurguladı. **İstatistiksel metodoloji birebir
korundu**; değişen mimari ve sunum katmanı.

İlk sürümün raporu `staj/BOTAS_IT_KDS_Proje_Raporu.docx` olarak duruyor.
Yeni sürümün raporu: `botas-kds-web/docs/BOTAS_Akilli_Envanter_Sistemi_Proje_Raporu.docx`.

---

## 3. Metodoloji (matematiksel çekirdek)

### Aşama 1 — Weibull güvenilirlik modeli

Geçmiş arıza kayıtlarından (time-to-failure, ay) her donanım türü için Weibull
şekil (k) ve ölçek (λ) parametreleri **MLE** ile kestirilir
(`scipy.stats.weibull_min.fit(..., floc=0)`).

```
S(t) = exp[ -(t/λ)^k ]          F(t) = 1 - S(t)
```

Şekil parametresi k'nın anlamı:
- `k < 1` → azalan arıza hızı (erken dönem / infant mortality)
- `k = 1` → sabit arıza hızı (rastgele, üstel dağılıma eşdeğer)
- `k > 1` → artan arıza hızı (aşınma / wear-out)

**Kritik nokta — koşullu olasılık.** Filodaki bir cihaz zaten `age` ay hayatta
kaldıysa, önümüzdeki `h` ay içinde arızalanma olasılığı koşulsuz `F(h)` **değildir**:

```
P(arıza | h ufkunda, age'e kadar sağkalım) = [ F(age+h) - F(age) ] / S(age)
```

Bu ayrım yapılmazsa artan arıza hızının etkisi sistematik olarak yanlış hesaplanır.

**Kohort toplamı.** Filodaki her yaş kohortu (`n_i` adet, `age_i` yaşında) bağımsız
Bernoulli(`p_i`) denemelerinin toplamı olarak ele alınır:

```
E[Arıza]   = Σ nᵢ · pᵢ
Var[Arıza] = Σ nᵢ · pᵢ · (1 - pᵢ)
```

Tek bir "ortalama yaş" varsayımından kaçınılır; gerçek filolar çok modlu yaş
dağılımına sahiptir (farklı yıllarda yapılan toplu alımlar).

**Sayısal not:** Hazard fonksiyonu `h(t) = (k/λ)·(t/λ)^(k-1)` kapalı formuyla
hesaplanır. Matematiksel olarak `f(t)/S(t)`'ye eşit olsa da, büyük yaşlarda pay ve
payda birlikte sıfıra yakınsadığından oran hesabı gürültülü sonuç verir.

### Aşama 2 — EOQ + güvenlik stoku

```
Q*  = √( 2·D·S / H )     D: yıllık beklenen arıza, S: sipariş maliyeti,
                          H: birim elde tutma maliyeti (= oran × birim maliyet)
SS  = z · σ_L            z: servis seviyesinin normal kritik değeri (%95 → 1,645)
ROP = d_L + SS           d_L: tedarik süresi boyunca beklenen arıza
```

**Metodolojik tutarlılık:** `σ_L` keyfi bir varsayım değil — **aynı Weibull
modelinden**, tedarik süresi ufku için ayrıca hesaplanan binom-toplamı standart
sapmasıdır. Tek bir model hem ortalamayı hem belirsizliği üretir.

**Stok durumu sınıflandırması** (web sürümünde eklendi, önceden ikiliydi):

| Durum | Koşul |
|---|---|
| `REORDER` | mevcut stok ≤ ROP → sipariş tetiklenmeli |
| `WARNING` | ROP < stok ≤ ROP × 1,25 → sınırda |
| `OK` | stok > ROP × 1,25 |
| `UNKNOWN` | mevcut stok bilgisi yok |

---

## 4. Kategori Politika Motoru (en ayırt edici parça)

Envanter kalemlerinin hepsi aynı matematikle yönetilemez. Fark parametre farkı
değil **model** farkıdır: disk *arızalanır*, domates *bozulur*, baret *tükenir ve
yokluğu işi durdurur*, boru segmanı *projeyle gelir*.

`core/policy_router.py` kalemin kategorisine bakarak motoru seçer. Kategori
tanımları artık **veritabanından** geliyor (yönetici arayüzden ekleyebiliyor);
modül yine de saf kalıyor — kaydı okuyan katman politikayı `policy_override`
parametresiyle veri olarak geçiriyor:

| Kategori | Motor | Neden |
|---|---|---|
| IT donanımı · PC parçaları · elektronik | `weibull.py` + `eoq.py` | Talep bir arıza sürecidir; yaşla değişir |
| Gıda | `newsvendor.py` (+ FEFO) | Elde kalan değersizleşir; tek dönemlik karar |
| Mobilya | `periodic_review.py` | Yavaş devir; sürekli izleme idari yük |
| Koruyucu ekipman (PPE) | Min-Max, %99 servis | Ucuz ama yokluğu operasyonu durdurur |
| İnşaat malzemeleri | `mrp_lite.py` | Patlamalı talep; ortalama hiçbir ayda gerçekleşmez |

**Kritiklik yükseltmesi:** Bir kalem VED'de *Hayati* ise ve kategorisi EOQ tabanlıysa,
politikası otomatik Min-Max'a çıkarılır. Bu yükseltme **gıda ve inşaatta yapılmaz** —
orada kısıt maliyet değil, raf ömrü veya proje takvimidir.

Beş motorun çıktısı `catalog_pipeline.py` içinde **tek bir sözleşmeye**
(`ItemDecision`) indirgenir: arayüz ve sipariş akışı kalemin hangi matematikle
hesaplandığını bilmek zorunda değildir. Politikaya özgü alanlar (kritik oran, atık
tahmini, gecikmiş planlı sipariş sayısı) `extras` sözlüğünde taşınır.

### Diğer analiz katmanları

- **Talep tahmini** (`demand_estimators.py`): Weibull sarmalayıcı ile zaman serisi
  (hareketli / ağırlıklı hareketli ortalama) motoru ortak bir `Protocol` altında.
  Weibull tarafı ufku **ölçeklemez, yeniden hesaplar** — k>1 iken 12 aylık talep
  1 aylığın 12 katı değildir.
- **Birleşik güvenlik stoku** (`eoq.py`): `SS = z·sqrt(L·σ_D² + D²·σ_L²)`. İkinci
  terim tedarikçinin kendi değişkenliğini yakalar. Tedarik süresi dağılımı
  verilmezse eski `SS = z·σ_L` davranışı birebir korunur.
- **ABC + VED** (`abc_classification.py`): kümülatif %80/%15/%5. Sınıf, kalem
  *eklenmeden önceki* kümülatif paya göre seçilir; aksi halde tek baskın kalem hiç
  A üretmezdi. ABC×VED matrisi ucuz-ama-hayati kalemleri en yüksek önceliğe çıkarır.
- **Sipariş durum makinesi** (`order_workflow.py`): ÖNERİLDİ → VERİLDİ → TESLİM
  ALINDI. Son iki durum uç durumdur. Geçişin yan etkisi (stok delta) durum
  makinesinde *tarif edilir*, uygulaması repository'dedir.
- **Talep durum makinesi** (`ticket_workflow.py`): AÇIK → İNCELEMEDE →
  {SİPARİŞ VERİLDİ | ÇÖZÜLDÜ | REDDEDİLDİ} → KAPANDI. ÇÖZÜLDÜ ve REDDEDİLDİ
  geçişlerinde açıklama zorunludur. Kuyruk sıralaması da burada tanımlıdır:
  önce yanıtlanmamışlar, sonra aciliyet, sonra eskilik.
- **Kök neden** (`repositories/events.py`): Ishikawa kategorileri + Pareto; "hayati
  azınlık" tespiti kümülatif %80 eşiğine göre.

---

## 5. Mimari ve Katman Kuralı

Yalnızca HTTP/JSON üzerinden konuşan **iki bağımsız uygulama**.

**Katman yönü:** `db → core` ve `api → repositories → core`. `core` hiçbir şey
import etmez (ne veritabanı ne web çatısı). Bu yüzden hesaplama motoru bir sunucu
veya veritabanı olmadan test edilebilir.

### Önemli kararlar ve gerekçeleri

| Karar | Gerekçe |
|---|---|
| **Grafikler sunucuda çizilmez** | Backend yalnızca sayısal seri döndürür; çizimi tarayıcı recharts ile yapar. Grafikler etkileşimli olur, sunucu görselleştirme kütüphanesi taşımaz |
| `app/core` FastAPI'yi ve DB'yi hiç tanımaz | Hesaplama motoru sunucu ayağa kaldırmadan test edilebilir |
| Ağır hesap `anyio.to_thread.run_sync` ile worker thread'e | Weibull/EOQ işlemci-bağımlı ve senkron; olay döngüsünde çalışsa tek analiz tüm sunucuyu bloklardı |
| KPI'lar sunucuda hesaplanır | Kartlardaki sayı ile tablo satırlarının toplamı ayrışamaz (tek doğruluk kaynağı) |
| Yetki, rota gövdesinde `if` ile değil bağımlılık enjeksiyonuyla | Bir uç noktanın yönetici gerektirdiği imzasına bakınca görülür, unutulması zorlaşır |
| Kalem silme = **pasifleştirme** | Geçmiş siparişler ve stok hareketleri kaleme referans verir; fiziksel silme denetim izini kırardı |
| TESLİM ALINDI geri alınamaz | Malzeme fiziksel olarak girdi ve stok güncellendi; düzeltme ters stok hareketiyle yapılır |
| Öneri üretimi **idempotent** | Açık siparişi olan kalem atlanır; yoksa her çalıştırmada yinelenen öneriler birikirdi |
| Vite proxy `/api` → `:8000` | Geliştirmede aynı origin, CORS devreye girmiyor |
| Talebin yerleşkesi **oturumdan** belirlenir, istemciden alınmaz | İstemcinin gönderdiği `site_id`'ye güvenmek, kullanıcının başka bir birime talep açmasına izin verirdi |
| Giriş sekmesi (Yönetici/Kullanıcı) yetkiyi **belirlemez** | Rol sunucudaki hesap kaydından gelir; sekme yalnızca giriş sonrası açılacak sayfayı seçer |
| `RESOLVED`/`REJECTED` geçişlerinde açıklama **zorunlu** | Gerekçesiz kapatılan talep, kullanıcıyı aynı talebi tekrar açmaya iter |
| Yerleşke yöneticisi kaydını yalnızca **sistem yöneticisi** onaylar | Aksi halde kayıt formundan herkes kendini yönetici ilan edip sipariş yürütebilirdi |
| Zaman damgaları **naive UTC** (`core/timeutil.py`) | SQLite saat dilimi bilgisini saklamaz; aware değer yazmak, kayıt yeniden okunduğunda "offset-naive ile offset-aware çıkarılamaz" hatası üretiyordu |
| Bildirim rozeti yalnızca **eylem bekleyen** işi sayar | Tedarikçide bekleyen sipariş sayılsaydı rozet sürekli yanar, kullanıcı da onu görmezden gelmeye başlardı |
| Rozetin kapsamı **yetki** kapsamı, arayüzdeki yerleşke filtresi değil | Görünüm filtresi yüzünden bekleyen işin gizlenmesi, sistemin sessizce iş kaybetmesi olurdu |
| Kullanıcı listesi ile yetki denetimi **aynı sorgudan** (`repositories/users.py`) | Kapsam koşulu iki yere kopyalansaydı yönetici görebildiği ama düzenleyemediği kayıtlarla karşılaşırdı |
| Kategori tanımı DB'ye taşındı ama `policy_router` **saf kaldı** | Motor kararı `policy_override` ile veri olarak geçiriliyor; çekirdek hâlâ veritabanı tanımıyor |
| Kategori eklerken **motor seçimi zorunlu** | Seçilmeyen kategori sessizce Weibull+EOQ'ya düşer ve kullanıcı bunu fark etmezdi |
| Yerleşik kategoriler **pasifleştirilemez** | Sentetik veri üreteci ve yerleşik politika eşlemesi onlara dayanıyor |
| Bağlı kaydı olan kategori/bölge **kapatılamaz** | Kalemler politikasız, kullanıcılar erişemedikleri bir kapsamda kalırdı |
| Hesaplar **yalnızca yönetici** açar; kayıt formu yok | "Bu kişi gerçekten bu birimde mi?" sorusunun tek güvencesi zaten yöneticinin bilgisiydi |
| Yerleşke yöneticisi **yönetici hesabı açamaz** | Aksi halde kendine ikinci bir yönetici hesabı açıp yetki sınırını genişletirdi |

---

## 6. Dizin Yapısı

```
staj/
├── BOTAS_IT_KDS_Proje_Raporu.docx      İlk (Streamlit) sürümün raporu
└── botas-kds-web/                       ← ASIL PROJE (git deposu)
    ├── backend/app/
    │   ├── main.py           FastAPI girişi; açılışta şema + seed
    │   ├── security.py       bcrypt + JWT
    │   ├── schemas.py        Pydantic sözleşmeleri (v1 + v2)
    │   ├── api/              deps · site_view · routes(v1) · auth · catalog
    │   │                     inventory · orders · tickets
    │   ├── core/             ← SAF HESAPLAMA (DB ve web çatısı tanımaz)
    │   │   ├── enums · weibull · eoq · newsvendor · periodic_review · mrp_lite
    │   │   ├── demand_estimators · abc_classification · policy_router
    │   │   ├── catalog_pipeline · order_workflow · ticket_workflow · pipeline(v1)
    │   │   └── data_generator · io_utils · timeutil
    │   ├── db/               models(13 tablo) · base · seed
    │   └── repositories/     catalog · inventory · orders · events · audit · tickets
    ├── backend/tests/        299 test
    ├── frontend/src/
    │   ├── App.tsx           Router + rol bazlı yönlendirme + sayfa kabuğu
    │   ├── store/            useAuthStore · useCatalogStore · useTicketStore · useKdsStore
    │   ├── pages/            11 sayfa
    │   ├── components/       Kanban · talep listesi/detayı · tablolar · grafikler · guard
    │   └── types/index.ts    Backend şemasının TS karşılığı
    └── docs/                 Rapor + üretim script'leri
```

---

## 7. Veri Modeli (13 tablo)

`sites` · `users` · `hardware_catalog` · `category_parameters` · `fleet_cohorts` ·
`inventory_snapshots` · `demand_observations` · `failure_records` · `orders` ·
`stockout_events` · `audit_log` · `tickets` · `ticket_messages`

`sites` düz bir listedir — kayıtlar birbirine bağlanmaz. Kurum şemasındaki üç
bölüm (merkez / saha / ortaklıklar) birimin TÜRÜNDEN türetilir
(`core/enums.py::group_for_site_type`). `users.site_id` kullanıcıyı bir birime
bağlar; kapsam denetimi bu alandan türer.

**Önemli şema kararı:** Sahadaki *kurulu cihazlar* (`fleet_cohorts` — Weibull
talebinin girdisi) ile depodaki *yedek stok* (`inventory_snapshots` — ROP
karşılaştırmasının girdisi) ayrı tablolardır. Eski CSV sözleşmesinde ikisi aynı
satırda karışıktı ve farklı sorulara cevap verdikleri için ayrılmaları gerekiyordu.

SQLite'ta yabancı anahtar kısıtı varsayılan olarak **kapalıdır**; her bağlantıda
`PRAGMA foreign_keys=ON` açılır.

---

## 8. API Uç Noktaları

**v1** (kimlik doğrulama yok, geriye uyumluluk için korunuyor): `/api/health`,
`/api/sample-data`, `/api/upload/{dataset}`, `/api/analyze`, `/api/analyze/export.csv`

**v2** (JWT gerekir, ✱ = yalnızca yönetici):

| Yol | İşlev |
|---|---|
| `POST /api/auth/token` · `GET /api/auth/me` | Giriş ve profil/kapsam |
| `GET /api/sites` · `/api/categories` | Yerleşkeler, kategori politikaları |
| `GET/POST✱/PATCH✱/DELETE✱ /api/catalog` | Kalem CRUD (silme = pasifleştirme) |
| `GET /api/parameters` · `PUT✱ /api/parameters/{category}` | Kategori politikaları |
| `GET /api/inventory` | Yerleşke bazlı stok |
| `GET /api/analysis/catalog` · `/api/analysis/overview` | Çok kategorili analiz |
| `POST✱ /api/stock-entries` | Stok girişi (+ sipariş kapatma) |
| `GET /api/orders` · `/api/orders/board` | Liste ve Kanban |
| `POST✱ /api/orders/generate` · `/api/orders/{id}/transition` | Öneri üret, durum geçir |
| `GET /api/events` · `/api/events/pareto` · `POST✱ /api/events` | Kök neden |
| `GET✱ /api/audit` | Denetim izi |
| `GET/POST /api/tickets` · `/api/tickets/{id}` · `/messages` | Saha talepleri ve yazışma |
| `GET /api/tickets/summary` | Kuyruk sağlığı (açık, yanıtsız, kritik, ort. yanıt) |
| `POST✱ /api/tickets/{id}/resolve` | **İki yanıt yolu:** sipariş üret / gerekçeyle kapat |
| `POST /api/tickets/{id}/close` | Kapat (talebi açan kişi de kapatabilir) |
| `GET /api/notifications` | Navigasyon rozetlerinin sayaçları |
| `GET/POST✱✱/PATCH✱✱ /api/sites` | Bölge ekle/listele/güncelle |
| `POST✱✱ /api/categories` | Kategori ekle (motor seçimiyle) |
| `GET✱/POST✱/PATCH✱/DELETE✱ /api/auth/users` | Hesap yönetimi (✱✱ = sistem yöneticisi) |

**Kapsam çözümü.** `resolve_site_scope()` her istekte kullanıcının rolüne bakar:
kapsamı sınırlıysa `site_id` daima kendi birimidir (istemci farklı bir değer
gönderirse `403`); sistem yöneticisi için istediği birim ya da tümü. Genel Özet
uç noktası yerleşke filtresi almadığından bu daraltmayı kendi içinde yapar —
aksi halde yerleşke yöneticisi tüm kurumun stok değerini görürdü.

---

## 9. Frontend

**11 sayfa:** Giriş · Taleplerim (saha portalı) · Genel Özet · Envanter ·
Talep Kuyruğu✱ · Sipariş Takip (Kanban) · Kök Neden · CSV Analizi ·
Kullanıcılar✱ · Stok Girişi✱ · Ürünler & Parametreler✱✱ · Kategori & Bölge✱✱

**Düzen:** AdminLTE deseninde solda sabit kenar çubuğu (bölümlere ayrılmış menü),
üstte sayfa başlığı + yerleşke seçici taşıyan ince şerit. Palet kırmızı/beyaz
ağırlıklı; marka kırmızısı koyu/bordo, uyarı kırmızısı parlak/turuncumsu — aynı
yüzeyde ayırt edilebilsinler diye.

**Dört store:** `useAuthStore` (jeton, rol), `useCatalogStore` (yerleşke filtresi,
analiz, pano, Pareto), `useTicketStore` (talep listesi/detayı, kuyruk özeti),
`useKdsStore` (v1 CSV akışı). Hepsi aynı korumaları uygular:

1. **Debounce** — kaydırıcı sürüklenirken her ara değer için istek atılmaz (450 ms).
2. **Yarış durumu koruması** — her istek türü için artan sıra numarası; yalnızca en
   son isteğin yanıtı yazılır.
3. **Kesintisiz görünüm** — yenilenirken eldeki veri ekranda kalır, yalnızca soluklaşır.

**Dikkat edilmesi gereken tuzak:** Zustand seçicisi içinde nesne/dizi **üretilmez**.
Anlık görüntüler `Object.is` ile karşılaştırıldığından her çağrıda yeni nesne dönmek
sonsuz render döngüsüne yol açar. Ham değer seçilip eşleme `useMemo`'ya alınmalıdır.
(Bu hata bir kez yapıldı, tip denetiminden geçti ve ancak tarayıcıda yakalandı.)

**Rol koruması:** `RequireAuth` kabuğun *dışında* (giriş ekranına yönlendirir),
`RequireAdmin` / `RequireSuperAdmin` kabuğun *içinde* (mesajı navigasyonla birlikte
gösterir; aksi halde görüntüleyici boş ekranda mahsur kalırdı).

Saha kullanıcısı (USER) farklı ele alınır: yetkisiz bir analitik sayfaya girmeye
çalıştığında mesaj yerine kendi portalına **yönlendirilir**. Bu rol o sayfalara hiç
erişemeyeceği için "yetkiniz yok" demek, olmayan bir yetkiyi ima ederdi.

**Envanter tablosunda iki görünüm:** *Basit* (Min-Max: "şu seviyeye düşünce şu
seviyeye kadar doldur") ve *Teknik* (talep tahmini, güvenlik stoku, politika).
Depo sorumlusuna z = 1,645 göstermek bilgi değil gürültüdür.

---

## 10. Örnek Çıktı (sentetik veri, varsayılan tohum)

- 23 birim × 26 kalem kataloğu → **436 kalem-yerleşke** kombinasyonu, 7 kategori
  (her birim yalnızca kendi tipine uygun kategorileri stoklar; bu yüzden 23×26=598
  değil 436)
- Toplam stok değeri ≈ **31,4 milyon TL**
- Sipariş eşiği aşan: **106 kalem**, bunlardan **62'si hayati**
- ABC dağılımı: A 208 kalem / %80,0 değer · B 115 / %15,0 · C 113 / %5,0
  (ders kitabı Pareto)
- Kök neden: 48 olay; hayati azınlık **Yöntem (%39,6) + İnsan (%37,5) + Makine
  (%14,6)** — kümülatif %80 eşiğini üç kategori açıklıyor
- 5 örnek saha talebi (açık, incelemede, çözülmüş) ile 11 kullanıcı hesabı
  (biri askıya alınmış — durum yönetimi denenebilsin diye)

**Ucuz-ama-hayati örneği:** Baret birim maliyeti 380 TL olduğu için ABC'de **C**
sınıfındadır, ama VED'de **Hayati**'dir → sistem en yüksek eylem önceliğine çıkarır.
Yalnızca ABC'ye bakan bir politika bu kalemi ihmal ederdi.

---

## 11. Teknoloji Yığını (kurulu sürümler)

**Backend** — Python 3.12.10
`fastapi 0.115.6` · `uvicorn 0.34.0` · `pydantic 2.10.4` · `SQLAlchemy 2.0.36` ·
`PyJWT 2.10.1` · `bcrypt 4.2.1` · `numpy 2.2.1` · `pandas 2.2.3` · `scipy 1.15.0` ·
`openpyxl 3.1.5` · `pytest 8.3.4`

**Frontend** — Node 24.19
`react 19.2.8` · `react-router-dom 7.18.2` · `vite 6.4.3` · `typescript 5.9.3` ·
`tailwindcss 4.3.3` · `recharts 2.15.4` · `zustand 5.0.14` · `axios 1.19.0` ·
`lucide-react 0.469.0`

> Tailwind **v4**: yapılandırma `tailwind.config.js` yerine `src/index.css` içindeki
> `@theme` bloğunda. Özel `btn` sınıfı `@utility` ile tanımlı, çünkü v4'te `@apply`
> yalnızca gerçek utility'leri tanır.

---

## 12. Çalıştırma

```bash
# Terminal 1 — backend (açılışta şemayı kurar ve sentetik veriyi yükler)
cd backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

```bash
# Terminal 2 — frontend
cd frontend
npm install
npm run dev
```

- Arayüz → http://localhost:5173
- Swagger → http://localhost:8000/docs
- Testler → `cd backend && venv\Scripts\python -m pytest`
- Veritabanını sıfırla → `python -m app.db.seed --reset`

**Demo hesapları:**

| Kullanıcı | Şifre | Rol |
|---|---|---|
| `admin` | `admin123` | Sistem yöneticisi (tüm birimler) |
| `ceyhan.admin` | `admin123` | Yerleşke yöneticisi (Petrol İşl. Bölge Md.) |
| `ceyhan.kullanici` | `kullanici123` | Saha kullanıcısı |
| `dortyol.kullanici` | `kullanici123` | Saha kullanıcısı (Dörtyol Terminali) |
| `izleyici` | `viewer123` | Görüntüleyici (salt okunur, tüm birimler) |

---

## 13. Doğrulama Durumu

- **299/299 test geçiyor.** Hesaplama motoru (parametre kurtarma, olasılık sınırları,
  monotonluk, hafızasızlık, EOQ minimumu, ABC eşikleri, Newsvendor kritik oranı,
  FEFO, MRP offset), kalıcılık (seed bütünlüğü, yabancı anahtar kısıtları,
  şifre/JWT), API sözleşmesi (durum geçişleri, stok girişi yan etkileri, Pareto
  sıralaması) ve **yetki kapsamı** (bir yerleşke yöneticisi başka bir birimin
  envanterini, taleplerini, kullanıcı kayıtlarını veya genel özetini görebiliyor mu).
- **TypeScript katı kipte hatasız**; üretim derlemesi başarılı (3 chunk).
- **Tarayıcıda uçtan uca doğrulandı:**
  - Saha kullanıcısı girişi → yalnızca "Taleplerim" menüsü → talep oluşturma
    (#8, kritik) → kendi biriminin salt-okunur stok listesi.
  - Yerleşke yöneticisi girişi → talep kuyruğu yalnızca kendi biriminin talepleri →
    **1. yol:** sipariş üretme (#2 sipariş kaydı doğdu, Kanban'a düştü) →
    **2. yol:** "sipariş gerekmiyor" (açıklama girilmeden düğme kapalı, girilince
    çalıştı) → kuyruk göstergeleri tazelendi.
  - Kayıt → onay bekliyor ekranı → onaysız giriş denemesi doğru mesajla reddedildi →
    sistem yöneticisi onayladı → aynı hesapla giriş başarılı.
  - Saha kullanıcısı adres çubuğundan `/genel-ozet`'e gitmeye çalıştı → kendi
    portalına yönlendirildi.
  - Yerleşke yöneticisinin Genel Özet'i 18 birim yerine 1 birim gösteriyor
    (kapsam daraltması). Konsol temiz.

---

## 14. Bilinen Sınırlamalar

- **Kimlik doğrulama PoC düzeyinde.** LDAP/SSO, çok faktörlü doğrulama, jeton iptali
  ve şifre politikası yok. Jeton `localStorage`'da tutuluyor; üretimde httpOnly
  çerez + CSRF koruması önerilir.
- **Hesap açma akışı PoC düzeyinde.** Şifreyi yönetici belirler ve kullanıcıya
  kendisi iletir; ilk girişte şifre değiştirme zorunluluğu, karmaşıklık kuralı ve
  süre aşımı yok. Şifre yönetici ekranında açık metin gösterilir (iletebilmesi
  için). Kurumsal dağıtımda hesaplar kurum dizininden (LDAP/SSO) gelmeli, panel
  yalnızca yetki ataması için kullanılmalıdır.
- **Bildirim yalnızca uygulama içi.** Navigasyon rozetleri ve kuyruk sıralaması var;
  e-posta/SMS yok. Rozetler 60 sn yoklamayla tazelendiği için bir talebin rozette
  görünmesi en fazla bir dakika sürer; uygulamayı hiç açmayan kullanıcı haberdar
  olmaz. Gerçek zamanlı taşıma (WebSocket/SSE) kapsam dışı.
- **Şema göçü aracı yok** (Alembic). Şema değişikliği veritabanının yeniden
  kurulmasını gerektirir. Kurumsal dağıtımda PostgreSQL + Alembic.
- **Geçmiş analiz anlık görüntüsü saklanmıyor**; yalnızca güncel durum ile olay ve
  denetim kayıtları tutuluyor.
- **MRP tek seviyeli**: ürün ağacı (BOM) patlatma ve kapasite planlama yok; proje
  ihtiyaçları dışarıdan verilmeli.
- Weibull parametreleri kalem başına tek dağılımla modelleniyor; üretici/model
  bazında ayrıştırma yok.
- Çok periyotlu (renewal) Monte Carlo simülasyonu ileri geliştirme.
- **Tüm veriler sentetik**; gerçek CMMS/bakım kayıtlarıyla yeniden kalibre edilmeli
  ve Weibull uyumu (goodness-of-fit) yeniden doğrulanmalı.

---

## 15. "Just in Time" Terminolojisi (rapor tutarlılığı için)

Bu sistem **literal bir JIT (tam zamanında) üretim sistemi kurmaz**. Terim yalnızca
iki bağlamda kullanılır:

1. Yeniden sipariş noktasının **sürekli-gözden-geçirme tetikleme mantığı** — stok
   eşiğe indiği anda sipariş açılır, sabit takvim beklenmez.
2. Gıda gibi bozulabilir kategorilerde **sık ve küçük sipariş politikası** — bu bir
   JIT iddiası değil, raf ömrü kısıtının doğal sonucu olarak stok devir hızının
   yüksek tutulmasıdır.

Tedarikçi entegrasyonu, çekme sistemi (kanban kartı) veya sıfır stok hedefi gibi JIT
bileşenleri kapsam dışıdır.

---

## 16. Rapor Üretimi

`docs/` altındaki ~25 sayfalık rapor **elle yazılmaz**; tüm sayılar ve 8 şekil çalışan
API'ye yapılan gerçek isteklerden üretilir:

```bash
cd backend
venv\Scripts\python.exe ..\docs\generate_figures.py
```

```bash
cd docs
npm install
npm run report
```

Kod değişip sonuçlar değiştiğinde rapor yeniden üretilir ve kendiliğinden güncellenir;
belge ile sistemin davranışı arasında sapma oluşamaz. `matplotlib` bilerek
`backend/requirements.txt` dışındadır — uygulamanın çalışma zamanı bağımlılığı değil,
yalnızca rapor aracıdır.

---

## 17. Git Geçmişi

```
Faz 13     Dokümantasyon ve rapor güncellemesi (organizasyon, roller, talep akışı)
Faz 11-12  Frontend: iki sekmeli giriş, kayıt, saha portalı, talep kuyruğu,
           kullanıcı onayları, rol bazlı navigasyon ve kapsam kilidi
Faz 10     Talep (ticket) sistemi — durum makinesi ve iki yanıt yolu
Faz 9      Kayıt, onay ve yerleşke kapsam denetimi
Faz 8      18 birimlik yerleşke hiyerarşisi ve dört rollü yapı
Faz 7      Dokümantasyon ve rapor güncellemesi
Faz 5-6    Çok sayfalı arayüz, kimlik doğrulama ve yeni sayfalar
Faz 3-4    Auth, repository katmanı ve v2 uç noktaları
Faz 2      Kategori politika yönlendiricisi ve katalog zinciri
Faz 0-1    Kalıcılık katmanı ve çok kategorili hesaplama motorları
           Bağlam aktarımı için proje özeti
           Web sürümünün proje raporu ve üretim araçları
           Streamlit PoC'yi FastAPI + React web mimarisine taşı
```

Depo `botas-kds-web/` klasöründe. `node_modules`, `venv` ve `*.db` `.gitignore` ile
dışarıda tutuluyor.
