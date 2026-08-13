# BOTAŞ IT — Donanım Güvenilirliği ve Dinamik Stok Optimizasyonu KDS

Weibull güvenilirlik modeli ile dinamik talep tahmini yapan ve bu tahmini EOQ /
Güvenlik Stoku / Yeniden Sipariş Noktası hesabına besleyen **Karar Destek Sistemi**.

Marmara Üniversitesi Endüstri Mühendisliği — BOTAŞ IT stajı kapsamında hazırlanmış
Kavram Kanıtı (Proof of Concept).

> **Önemli:** Projedeki **tüm veriler sentetiktir**. BOTAŞ'a ait gerçek donanım, arıza
> veya envanter verisi kullanılmamıştır (KVKK ve bilgi güvenliği politikalarına uyum
> amacıyla).

---

## Mimari

Sistem, hesaplama motoru ile kullanıcı arayüzünün tamamen ayrıştırıldığı iki bağımsız
uygulamadan oluşur. İkisi yalnızca HTTP/JSON üzerinden konuşur.

```
botas-kds-web/
├── backend/          Python · FastAPI · SQLAlchemy · hesaplama motoru (REST API)
├── frontend/         React · Vite · TypeScript · Tailwind CSS (çok sayfalı arayüz)
└── docs/             Proje raporu (Word) ve onu üreten script'ler
```

Sistem yedi envanter kategorisini (IT donanımı, PC parçaları, elektronik, gıda,
mobilya, koruyucu ekipman, inşaat malzemeleri) **beş farklı hesaplama motoruyla**
yönetir, üç yerleşkeyi ayrı ayrı izler ve hesap sonucunu bir sipariş iş akışına
bağlar.

Bu ayrım, motorun arayüzden bağımsız olarak test edilebilmesini ve ileride başka bir
istemcinin (mobil uygulama, Excel eklentisi, zamanlanmış rapor işi) aynı API'yi
kullanabilmesini sağlar.

```
 Tarayıcı (React)                          Sunucu (FastAPI)
 ─────────────────                         ──────────────────
 DataUploader  ──── POST /api/upload ────▶  doğrulama (pandas)
 ParameterPanel ─── POST /api/analyze ───▶  Aşama 1: Weibull MLE + koşullu olasılık
                                            Aşama 2: EOQ + Güvenlik Stoku + ROP
 KPI / grafik / tablo ◀───── JSON ────────  sayısal seriler (grafik verisi dahil)
```

Grafikler **sunucuda çizilmez**; backend yalnızca sayısal seriyi döndürür, çizimi
tarayıcıda `recharts` yapar. Böylece grafikler etkileşimlidir (yakınlaştırma, ipucu,
seri gizleme) ve sunucu görselleştirme kütüphanesi taşımaz.

---

## Metodoloji

### Aşama 1 — Weibull Güvenilirlik Modeli (`backend/app/core/weibull.py`)

Geçmiş arıza verisinden (time-to-failure, ay) her donanım türü için Weibull şekil (k) ve
ölçek (λ) parametreleri **MLE** ile kestirilir.

Kritik nokta: filodaki bir cihaz zaten `age` ay hayatta kaldıysa, önümüzdeki `h` ay
içinde arızalanma olasılığı **koşulsuz** `F(h)` değeri değildir:

```
P(T ≤ age + h | T > age) = [ F(age+h) − F(age) ] / S(age)
```

Filodaki her yaş kohortu (n_i adet, age_i yaşında) bağımsız Bernoulli(p_i) denemelerinin
toplamı olarak ele alınır; toplam beklenen arıza sayısı **ve varyansı** kapalı formda
hesaplanır:

```
E[Arıza]   = Σ nᵢ · pᵢ
Var[Arıza] = Σ nᵢ · pᵢ · (1 − pᵢ)
```

### Aşama 2 — EOQ + Güvenlik Stoku (`backend/app/core/eoq.py`)

```
Q*  = √( 2·D·S / H )          D: yıllık beklenen arıza, S: sipariş maliyeti, H: elde tutma
SS  = z · σ_L                 z: servis seviyesine karşılık gelen normal kritik değer
ROP = d_L + SS                d_L: tedarik süresi boyunca beklenen arıza
```

`σ_L`, keyfi bir varsayım değil; **aynı Weibull modelinden** tedarik süresi ufku için
türetilen binom-toplamı standart sapmasıdır. Böylece Aşama 1 ile Aşama 2 arasında
istatistiksel tutarlılık sağlanır: tek bir model hem ortalamayı hem belirsizliği üretir.

---

## Kurulum ve Çalıştırma

Gereksinimler: **Python 3.11+** ve **Node.js 20.19+ / 22.12+**.

### 1. Backend (hesaplama motoru)

```bash
cd backend
python -m venv venv
venv\Scripts\activate          # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Sunucu ilk açılışta SQLite şemasını kurar ve sentetik veriyi yükler; ayrı bir adım
gerekmez. Veritabanını sıfırlamak için: `python -m app.db.seed --reset`.

**Demo hesapları:** `admin` / `admin123` (yönetici) · `izleyici` / `viewer123` (görüntüleyici).

Çalıştığında:

- API kökü → <http://localhost:8000>
- Etkileşimli dokümantasyon (Swagger) → <http://localhost:8000/docs>

### 2. Frontend (arayüz)

**Ayrı bir terminalde:**

```bash
cd frontend
npm install
npm run dev
```

Arayüz → <http://localhost:5173>

Vite, `/api` isteklerini `http://127.0.0.1:8000` adresine yönlendirir (proxy), bu yüzden
geliştirmede CORS ayarı gerekmez. Backend başka bir makinede çalışıyorsa `.env.example`
dosyasını `.env.local` olarak kopyalayıp `VITE_API_BASE_URL` değerini girin.

### 3. Testler

```bash
cd backend
venv\Scripts\python -m pytest
```

178 test: hesaplama motoru (parametre kurtarma, olasılık sınırları, monotonluk, EOQ
minimumu, ABC eşikleri, Newsvendor kritik oranı, FEFO, MRP planı), kalıcılık şeması
(seed bütünlüğü, yabancı anahtar kısıtları, şifre/JWT) ve API sözleşmesi (rol ayrımı,
sipariş durum geçişleri, stok girişi yan etkileri, Pareto sıralaması).

### 4. Proje raporu (isteğe bağlı)

Word formatındaki proje raporu `docs/` altındaki script'lerle üretilir; rapordaki
tüm sayılar ve grafikler çalışan API'nin gerçek çıktısından okunur. Ayrıntı için
[docs/README.md](docs/README.md).

---

## Kullanım Akışı

Giriş yaptıktan sonra üst şeritteki **yerleşke seçicisi** tüm sayfaları filtreler.

| Sayfa | İşlevi |
| --- | --- |
| **Genel Özet** | Tüm yerleşkelerin birleşik KPI'ları, ABC dağılımı, öncelikli sipariş önerileri |
| **Envanter** | Karar destek tablosu. *Basit* görünüm Min-Max seviyelerini, *Teknik* görünüm talep tahmini ve güvenlik stokunu gösterir |
| **Sipariş Takip** | Kanban panosu: Önerildi → Verildi → Teslim Alındı |
| **Kök Neden** | Ishikawa kategorilerine göre olay kaydı ve Pareto analizi |
| **CSV Analizi** | Sisteme kayıtlı olmayan bir veri seti üzerinde hızlı analiz (sonuç veritabanına yazılmaz) |
| **Stok Girişi** *(yönetici)* | Depoya giriş kaydı; siparişe bağlanırsa o sipariş kapanır |
| **Katalog & Parametre** *(yönetici)* | Kalem kritikliği (VED), maliyetler ve kategori politikaları |

### Kategori politika motoru

Her kategori kendi matematiğiyle hesaplanır; sistem kalemin kategorisine bakarak
doğru motoru otomatik seçer:

| Kategori | Motor | Gerekçe |
| --- | --- | --- |
| IT donanımı · PC parçaları · elektronik | Weibull + EOQ | Talep bir arıza sürecidir; cihaz yaşlandıkça değişir |
| Gıda | Newsvendor + FEFO | Elde kalan stok değersizleşir; raf ömrü kısıtı sık ve küçük sipariş gerektirir |
| Mobilya | EOQ + periyodik gözden geçirme | Yavaş devir; sürekli izlemenin idari maliyeti faydasından yüksek |
| Koruyucu ekipman (PPE) | Min-Max, %99 servis seviyesi | Ucuz ama yokluğu operasyonu durdurur; bulunabilirlik maliyetin önünde |
| İnşaat malzemeleri | Proje bazlı MRP | Düzensiz (patlamalı) talep; ortalama hiçbir ayda gerçekleşmez |

Bir kalem **VED sınıflandırmasında Hayati** ise ve kategorisi EOQ tabanlıysa,
politikası otomatik olarak Min-Max'a yükseltilir.

### Veri formatı

**Arıza Geçmişi** — her satır bir geçmiş arıza kaydıdır:

| sütun                    | açıklama                                          |
| ------------------------ | ------------------------------------------------- |
| `hardware_type`          | Donanım türü anahtarı                             |
| `time_to_failure_months` | Arızaya kadar geçen süre (ay, pozitif)            |

Donanım türü başına en az **5**, güvenilir kestirim için tercihen **30+** gözlem gerekir.

**Filo Envanteri** — her satır belirli bir yaştaki cihaz grubudur (kohort):

| sütun                 | açıklama                                     |
| --------------------- | -------------------------------------------- |
| `hardware_type`       | Donanım türü anahtarı                        |
| `device_age_months`   | Kohortun yaşı (ay)                           |
| `quantity`            | Bu yaştaki cihaz adedi                       |
| `unit_cost_try`       | Birim yedek parça maliyeti (TL)              |
| `holding_cost_rate`   | Yıllık elde tutma maliyeti oranı (örn. 0.20) |
| `order_cost_try`      | Sipariş başına sabit maliyet (TL)            |
| `lead_time_days`      | Tedarik süresi (gün)                         |
| `current_spare_stock` | Mevcut yedek stok adedi                      |

Örnek dosyalar: `backend/data/ornek_ariza_gecmisi.csv`,
`backend/data/ornek_filo_envanteri.csv`. Türkçe Excel çıktılarındaki `;` ayracı da
otomatik tanınır.

---

## API Uç Noktaları

**v1 — CSV tabanlı analiz** (kimlik doğrulama gerektirmez, geriye uyumluluk için korunuyor):

| Yöntem | Yol | Açıklama |
| --- | --- | --- |
| `GET` | `/api/health` | Sunucu ayakta mı |
| `POST` | `/api/sample-data` | Sentetik arıza geçmişi + filo envanteri üretir |
| `POST` | `/api/upload/{dataset}` | CSV/XLSX yükler ve doğrular |
| `POST` | `/api/analyze` | Weibull + EOQ zinciri |
| `POST` | `/api/analyze/export.csv` | Sonuç tablosunu CSV olarak indirir |

**v2 — kalıcılık destekli** (JWT gerektirir; ✱ yalnızca yönetici):

| Yöntem | Yol | Açıklama |
| --- | --- | --- |
| `POST` | `/api/auth/token` | Giriş (OAuth2 password flow) |
| `GET` | `/api/auth/me` | Oturumdaki kullanıcının profili |
| `GET` | `/api/sites` · `/api/categories` | Yerleşkeler ve kategori politikaları |
| `GET` | `/api/catalog` | Kalem listesi |
| `POST` `PATCH` `DELETE` ✱ | `/api/catalog` | Kalem ekle / güncelle / pasifleştir |
| `GET` | `/api/parameters` | Kategori parametreleri |
| `PUT` ✱ | `/api/parameters/{category}` | Politika güncelle |
| `GET` | `/api/inventory` | Yerleşke bazlı stok seviyeleri |
| `GET` | `/api/analysis/catalog` | Çok kategorili analiz (yerleşke filtreli) |
| `GET` | `/api/analysis/overview` | Tüm yerleşkelerin birleşik özeti |
| `POST` ✱ | `/api/stock-entries` | Stok girişi (sipariş kapatma dahil) |
| `GET` | `/api/orders` · `/api/orders/board` | Sipariş listesi ve Kanban panosu |
| `POST` ✱ | `/api/orders/generate` | ROP aşan kalemler için öneri üret |
| `POST` ✱ | `/api/orders/{id}/transition` | Durum geçişi |
| `GET` | `/api/events` · `/api/events/pareto` | Olay kayıtları ve Pareto analizi |
| `POST` ✱ | `/api/events` | Kök neden olayı kaydet |
| `GET` ✱ | `/api/audit` | Denetim izi |

Hesaplama CPU-bağımlı ve senkron olduğundan, rotalar `async` olsa da ağır iş
`anyio.to_thread.run_sync` ile çalışan iş parçacığına devredilir.

---

## Proje Yapısı

```
backend/app/
├── main.py                 FastAPI giriş noktası; açılışta şema + seed
├── config.py               Ortam değişkeni tabanlı ayarlar (DB, JWT)
├── schemas.py              Pydantic istek/yanıt sözleşmeleri
├── security.py             bcrypt şifre hash'leme + JWT
├── api/
│   ├── deps.py             get_db / get_current_user / require_admin
│   ├── routes.py           v1 CSV akışı
│   ├── routes_auth.py      Giriş ve profil
│   ├── routes_catalog.py   Katalog CRUD, kategori parametreleri
│   ├── routes_inventory.py Stok, analiz, olaylar, denetim izi
│   └── routes_orders.py    Sipariş iş akışı ve Kanban
├── core/                   ← SAF HESAPLAMA (DB ve web çatısı tanımaz)
│   ├── enums.py            Paylaşılan alan enumları
│   ├── weibull.py          MLE fit + koşullu arıza olasılığı
│   ├── eoq.py              EOQ + birleşik güvenlik stoku + Min/Max
│   ├── newsvendor.py       Kritik oran + FEFO çıkış planı
│   ├── periodic_review.py  P-sistemi ve Min-Max
│   ├── mrp_lite.py         Proje bazlı planlı sipariş
│   ├── demand_estimators.py Weibull ⟷ zaman serisi ortak arayüz
│   ├── abc_classification.py ABC + VED öncelik matrisi
│   ├── policy_router.py    Kategori → motor karar tablosu
│   ├── catalog_pipeline.py Beş motoru tek çıktı sözleşmesine indirger
│   ├── order_workflow.py   Sipariş durum makinesi
│   ├── pipeline.py         v1 CSV zinciri
│   ├── data_generator.py   Sentetik veri (7 kategori, 3 yerleşke)
│   └── io_utils.py         CSV/XLSX okuma + şema doğrulama
├── db/                     SQLAlchemy modelleri, oturum, seed
├── repositories/           Veri erişimi (route'lar buradan çağırır)
└── tests/                  178 test (pytest)

frontend/src/
├── App.tsx                 Router ve sayfa kabuğu
├── api/client.ts           axios istemcisi + hata normalizasyonu
├── store/
│   ├── useAuthStore.ts     Jeton, rol, oturum doğrulama
│   ├── useCatalogStore.ts  Yerleşke filtresi, analiz, pano, Pareto
│   └── useKdsStore.ts      v1 CSV akışı
├── types/index.ts          Backend şemasının TypeScript karşılığı
├── lib/                    Türkçe biçimlendirme, rozet eşlemeleri
├── pages/                  8 sayfa
└── components/             Kanban, tablolar, grafikler, formlar
```

---

## Bilinen Sınırlamalar (PoC kapsamı)

- **Kimlik doğrulama PoC düzeyinde.** JWT tabanlı, iki rollü. Kurumsal dizin
  (LDAP/SSO), çok faktörlü doğrulama, jeton iptali ve şifre politikası kapsam dışı.
  Jeton `localStorage`'da tutuluyor; üretimde httpOnly çerez + CSRF koruması önerilir.
- **Şema göçü aracı yok.** SQLite üzerinde `create_all` + seed kullanılıyor; şema
  değişikliği veritabanının yeniden kurulmasını gerektiriyor. Kurumsal dağıtımda
  PostgreSQL + Alembic gerekir.
- **Geçmiş analiz anlık görüntüsü saklanmıyor**; yalnızca güncel durum ile olay ve
  denetim kayıtları tutuluyor. Dönemsel karşılaştırma için analiz çıktısının da
  versiyonlanması gerekir.
- **MRP tek seviyeli**: ürün ağacı (BOM) patlatma ve kapasite planlama yok; proje
  ihtiyaçları dışarıdan verilmeli.
- Weibull parametreleri kalem başına tek dağılımla modelleniyor; üretici/model
  bazında ayrıştırma yapılmadı.
- Kohortların zamanla yaşlanması tek periyotluk ufuklar için hesaplanıyor; çok
  periyotlu Monte Carlo simülasyonu ileri geliştirme.
- **Tüm veriler sentetik.** Gerçek veriyle kullanılmadan önce `data_generator.py`
  içindeki parametreler gerçek CMMS/bakım kayıtlarıyla değiştirilmeli ve Weibull
  uyumu (goodness-of-fit) yeniden doğrulanmalı.

---

## "Just in Time" Üzerine Bir Not

Bu sistem literal anlamda bir JIT (tam zamanında) üretim sistemi kurmaz. Terim
yalnızca iki bağlamda kullanılıyor:

1. **Yeniden sipariş noktasının sürekli-gözden-geçirme tetikleme mantığı** — stok
   eşiğe indiği anda sipariş açılır, sabit takvim beklenmez.
2. **Gıda gibi bozulabilir kategorilerde sık ve küçük sipariş politikası** — bu bir
   JIT iddiası değil, raf ömrü kısıtının doğal sonucu olarak stok devir hızının
   yüksek tutulmasıdır.

Tedarikçi entegrasyonu, çekme sistemi (kanban kartı) veya sıfır stok hedefi gibi
JIT bileşenleri kapsam dışıdır.
