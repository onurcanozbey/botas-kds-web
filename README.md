# BOTAŞ Akıllı Envanter Sistemi

BOTAŞ bünyesindeki envanterlerin stok planlaması ve yönetiminin gerçekleştirildiği,
**Endüstri Mühendisliği yöntemlerinin** kullanıldığı bir karar destek sistemidir.

**Beklenen çıktı:** sistemin kalem başına **optimum stok planını** üretmesi — ekonomik
sipariş miktarı (EOQ), güvenlik stoku, yeniden sipariş noktası ve Min-Max seviyeleri.
Talep tahmini, kategoriye göre Weibull güvenilirlik modelinden ya da geçmiş tüketim
serisinden türetilir.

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
yönetir, BOTAŞ'ın **23 birimini** ayrı ayrı izler ve hesap sonucunu bir sipariş iş
akışına bağlar.

Sisteme iki yönden girdi akar:

* **Yukarıdan aşağı** — hesaplama motoru stok seviyelerini yeniden sipariş
  noktasıyla karşılaştırıp otomatik sipariş önerisi üretir.
* **Aşağıdan yukarı** — sahadaki kullanıcı bir **talep (ticket)** açar; yerleşke
  yöneticisi bunu ya siparişe dönüştürür ya da gerekçesiyle kapatır.

İkisi aynı sipariş kuyruğunda buluşur.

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

**Demo hesapları:** `admin` / `admin123` (sistem yöneticisi) · `ceyhan.admin` /
`admin123` (yerleşke yöneticisi) · `ceyhan.kullanici` / `kullanici123` (saha
kullanıcısı) · `izleyici` / `viewer123` (görüntüleyici).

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

299 test dört katmanı kapsar:

- **Hesaplama motoru** — parametre kurtarma, olasılık sınırları, monotonluk, EOQ
  minimumu, ABC eşikleri, Newsvendor kritik oranı, FEFO, MRP planı.
- **Kalıcılık şeması** — seed bütünlüğü, yabancı anahtar kısıtları, şifre/JWT.
- **API sözleşmesi** — sipariş ve talep durum geçişleri, stok girişi yan etkileri,
  Pareto sıralaması, CSV/XLSX yükleme (multipart gövde dahil).
- **Yetki kapsamı** — bir yerleşke yöneticisi başka bir yerleşkenin envanterini,
  taleplerini, kullanıcı kayıtlarını ya da genel özetini görebiliyor mu? Bu sorular
  doğrudan uç noktalara sorulur, çünkü yetki arayüzde menü gizleyerek değil API'de
  zorlanır.

### 4. Proje raporu (isteğe bağlı)

Word formatındaki proje raporu `docs/` altındaki script'lerle üretilir; rapordaki
tüm sayılar ve grafikler çalışan API'nin gerçek çıktısından okunur. Ayrıntı için
[docs/README.md](docs/README.md).

---

## Organizasyon Yapısı ve Roller

Yerleşkeler gerçek BOTAŞ birim yapısını **üç bölüm** halinde modeller (23 birim):

```
1. Genel Müdürlük ve Merkez Birimler
   BOTAŞ Genel Müdürlüğü (Bilkent / Ankara)
   Doğal Gaz İletim ve Piyasa İşlemleri Daire Başkanlığı (Yapracık / Ankara)

2. Bölge ve İşletme Müdürlükleri
   Petrol İşletmeleri Bölge Müdürlüğü (Ceyhan / Adana)
   Dörtyol Terminali (Dörtyol / Hatay)
   LNG İşletme Müdürlüğü (Marmaraereğlisi / Tekirdağ)
   Doğal Gaz İletim I–IV. Bölge Müdürlükleri
     (Yapracık/Ankara · Pendik/İstanbul · Kocasinan/Kayseri · Erzurum)
   Tuz Gölü · Silivri · Trakya · Ege · Güney Marmara · Akdeniz ·
   Orta Anadolu · Karadeniz · Güneydoğu Anadolu İşletme Müdürlükleri

3. Bağlı Ortaklıklar, İştirakler ve Proje Birimleri
   BOTAŞ International A.Ş. Genel Müdürlüğü (Gölbaşı / Ankara)
   Turkish Petroleum International A.Ş. (Gölbaşı / Ankara)
   TPIC Ankara Merkez Ofisi (Gölbaşı / Ankara)
   TPIC İstanbul Ofisi (Yeşilköy / İstanbul)
   TANAP Kamulaştırma Direktörlüğü (Çankaya / Ankara)
```

Bölüm, birimin **tipinden türetilir** (Genel Müdürlük/Daire Başkanlığı → 1;
Bölge/İşletme Müdürlüğü, Terminal → 2; Bağlı Ortaklık, İştirak, Ofis, Proje
Birimi → 3). Ayrı bir alan olarak saklanmaz — aksi halde bir birim "İşletme
Müdürlüğü" tipinde olup yanlışlıkla üçüncü bölüme yazılabilir ve iki alan
birbiriyle çelişirdi.

**Birim listesi düzdür, ağaç değil.** Bir dönem birimler `parent_id` ile
birbirine bağlanıyordu (Dörtyol Terminali → Petrol İşletmeleri Bölge Md.).
Kaldırıldı: yetki kapsamı zaten tek birimle çalışıyor — "üst birim yöneticisi
alt birimleri de görsün" diye bir kural yok — ve hiyerarşi yalnızca
gösterimde bir girinti üretirken karşılığında döngü denetimi, derinlik
hesabı ve iki geçişli seed yükü getiriyordu. Gruplama için tip yeterli.

Her birim yalnızca kendi tipine uygun kategorileri stoklar; bir daire
başkanlığında koruyucu ekipman, bir ofiste kaynak elektrodu bulunmaz.

**Silme yok, pasifleştirme var.** Kapatılan birim yönetim ekranında "Pasif"
olarak görünmeye devam eder ve tek tıkla geri açılabilir; yerleşke
seçicisinde ise görünmez. Kullanıcısı olan bir birim kapatılamaz — o
kullanıcılar erişemedikleri bir kapsama hapsolurdu.

### Rol matrisi

| | Saha Kullanıcısı | Yerleşke Yöneticisi | Sistem Yöneticisi | Görüntüleyici |
| --- | :-: | :-: | :-: | :-: |
| Talep açma | ✔ (kendi birimi) | ✔ (kendi birimi) | ✔ | — |
| Kendi taleplerini izleme | ✔ | ✔ | ✔ | — |
| Birimin tüm taleplerini karşılama | — | ✔ (kendi birimi) | ✔ (tümü) | — |
| Analitik ekranlar | — | ✔ (kendi birimi) | ✔ (tümü) | ✔ (tümü) |
| Sipariş yürütme, stok girişi | — | ✔ | ✔ | — |
| Hesap açma / şifre sıfırlama | — | ✔ (kendi biriminde, saha kullanıcısı) | ✔ (her birim, her rol) | — |
| Ürün (katalog kalemi) ekleme | — | — | ✔ | — |
| Kategori ve bölge tanımlama | — | — | ✔ | — |

**Kapsam kuralı sunucuda zorlanır.** Yerleşke yöneticisi ve saha kullanıcısı için
`site_id` filtresi oturumdan türetilir; farklı bir yerleşke istendiğinde `403`
döner. Arayüzdeki menü gizleme ve kilitli yerleşke etiketi bir güvenlik önlemi
değil, kullanıcıyı kesin reddedilecek ekranlara götürmeme tercihidir.

### Hesap yönetimi

Sisteme kendi kaydını oluşturarak girmek **mümkün değildir**. Hesaplar yalnızca
yönetici tarafından açılır; rol seçilir ve şifre kullanıcıya yönetici tarafından
iletilir.

```
Yönetici → Kullanıcılar → "Hesap aç"
                 │
                 ├── Sistem yöneticisi   → her birimde, her rolde hesap açar
                 └── Yerleşke yöneticisi → yalnızca KENDİ biriminde,
                                            yalnızca saha kullanıcısı açar
```

İkinci kural olmasaydı bir yerleşke yöneticisi kendine ikinci bir yönetici
hesabı açıp yetki sınırını kendi eliyle genişletebilirdi.

Hesap doğrudan **etkin** açılır — onay bekleme adımı, kaydı zaten yetkili
birinin oluşturduğu bu akışta hiçbir soruyu yanıtlamayan bir ara durum olurdu.
Yönetici sonradan şifre sıfırlayabilir, rol/birim değiştirebilir ve hesabı
askıya alabilir. **Silme yoktur:** kullanıcı talep, sipariş ve denetim
kayıtlarına referans verir; silmek bu geçmişi sahipsiz bırakırdı.

> Önceki sürümde açık bir kayıt formu ve onay kuyruğu vardı. Kaldırıldı:
> "bu kişi gerçekten bu birimde çalışıyor mu?" sorusunun tek güvencesi zaten
> onaylayan yöneticinin bilgisiydi; hesabı doğrudan ona açtırmak aynı güvenceyi
> bir adım eksiltmeden sağlıyor.

### Talep (ticket) iş akışı

```
        ┌──────────────┐
        │    AÇIK      │ ◀── saha kullanıcısı talebi açar
        └──────┬───────┘
               │
        ┌──────▼───────┐
        │  İNCELEMEDE  │
        └──────┬───────┘
               │  Yöneticinin iki yanıt yolu
      ┌────────┴─────────────────────────┐
      │                                  │
┌─────▼────────────┐          ┌──────────▼──────────────────┐
│ SİPARİŞ VERİLDİ  │          │  ÇÖZÜLDÜ  /  REDDEDİLDİ     │
│ sipariş kaydı    │          │  açıklama ZORUNLU           │
│ Kanban'a düşer   │          │  ("depoda var", "kullanım   │
└─────┬────────────┘          │   dışı" gibi gerekçe)       │
      │                       └──────────┬──────────────────┘
      └───────────┬──────────────────────┘
            ┌─────▼──────┐
            │  KAPANDI   │ ◀── talebi açan kişi de kapatabilir
            └────────────┘
```

Açıklamanın zorunlu tutulması bilinçli: gerekçesiz kapatılan bir talep, kullanıcıyı
aynı talebi tekrar açmaya iter.

---

## Kullanım Akışı

Giriş ekranı tek bir formdur; giriş sonrası açılacak sayfa kullanıcının rolünden
türetilir (saha kullanıcısı kendi portalına, diğerleri panoya).

Düzen solda sabit bir **kenar çubuğu**, üstte sayfa başlığı ve **yerleşke
seçicisi** taşıyan ince bir şerittir. Yerleşke seçicisi tüm sayfaları filtreler;
kapsamı sınırlı roller için kilitli bir etiket olarak görünür.

| Sayfa | Kim görür | İşlevi |
| --- | --- | --- |
| **Taleplerim** | herkes | Talep oluşturma, durum takibi, yöneticiyle yazışma ve kendi biriminin salt-okunur stok seviyeleri |
| **Genel Özet** | yönetici, görüntüleyici | Kapsamdaki yerleşkelerin KPI'ları, ABC dağılımı, öncelikli sipariş önerileri |
| **Envanter** | yönetici, görüntüleyici | Karar destek tablosu. *Basit* görünüm Min-Max seviyelerini, *Teknik* görünüm talep tahmini ve güvenlik stokunu gösterir |
| **Talep Kuyruğu** | yönetici | Sahadan gelen talepler; yanıtlanmamış → aciliyet → eskilik sırasıyla |
| **Sipariş Takip** | yönetici, görüntüleyici | Kanban panosu: Önerildi → Verildi → Teslim Alındı |
| **Kök Neden** | yönetici, görüntüleyici | Ishikawa kategorilerine göre olay kaydı ve Pareto analizi |
| **CSV Analizi** | yönetici, görüntüleyici | Sisteme kayıtlı olmayan bir veri seti üzerinde hızlı analiz (sonuç veritabanına yazılmaz) |
| **Kullanıcılar** | yönetici | Hesap açma, rol/birim değiştirme, şifre sıfırlama, askıya alma |
| **Stok Girişi** | yönetici | Depoya giriş kaydı; siparişe bağlanırsa o sipariş kapanır |
| **Ürünler & Parametreler** | sistem yöneticisi | Ürün ekleme/listeleme, kritiklik (VED), maliyetler ve kategori politikaları |
| **Kategori & Bölge** | sistem yöneticisi | Kategori ekleme/listeleme (hesaplama motoru seçimiyle) ve bölge ekleme/listeleme |

Saha kullanıcısı için analitik ve yönetim sayfaları menüde **hiç görünmez**; adres
çubuğundan girilse bile kendi portalına yönlendirilir.

### Bildirim rozetleri

İki menü öğesi, bekleyen iş sayısını kırmızı bir sayaçla gösterir:

| Menü | Sayaç | Ne zaman düşer |
| --- | --- | --- |
| **Talep Kuyruğu** | Hiç yanıt almamış açık talepler | Yöneticinin ilk yanıtıyla |
| **Sipariş Takip** | Karar bekleyen sipariş önerileri | Öneri siparişe çevrildiğinde veya iptal edildiğinde |

> Bir dönem üçüncü bir rozet daha vardı: onay bekleyen kullanıcı kayıtları.
> Kayıt akışı kaldırılınca bekleyen kayıt kuyruğu da kalmadı; her zaman sıfır
> dönecek bir sayaç tutmak yanıltıcı olacağından alan tamamen çıkarıldı.

Rozet, **yalnızca eylem bekleyen** işleri sayar — açık iş sayısını değil. Örneğin
tedarikçide bekleyen bir sipariş (VERİLDİ) sayılmaz: yönetici o an bir şey yapamaz,
rozet sürekli yanar ve kısa sürede görmezden gelinirdi.

Sayılar `GET /api/notifications` ile tek istekte gelir; hepsi COUNT sorgusudur.
Tazeleme iki katmanlı: eylem sonrası anında (kullanıcı az önce bitirdiği işin hâlâ
"bekliyor" göründüğünü görmemeli) ve **60 saniyede bir yoklama** (başka bir
kullanıcının açtığı talep de rozete yansımalı). Gerçek zamanlı taşıma
(WebSocket/SSE) kapsam dışıdır.

Rozetin kapsamı **yetki kapsamıdır, arayüzdeki yerleşke filtresi değil**: sistem
yöneticisi tek bir birime filtre uygulamış olsa bile rozet tümünü sayar — bir
görünüm filtresi yüzünden bekleyen işin gizlenmesi, sistemin sessizce iş
kaybetmesi olurdu.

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

**Örnek dosyalar** (`backend/data/`):

| Dosya | Biçim |
| --- | --- |
| `ornek_ariza_gecmisi.csv` · `ornek_filo_envanteri.csv` | CSV |
| `ornek_ariza_gecmisi.xlsx` · `ornek_filo_envanteri.xlsx` | Excel — 5 donanım türü, 570 arıza kaydı, 252 yaş kohortu |

Excel dosyaları `data/uret_ornek_veri.py` ile üretilir. Veriler bilinen Weibull
parametrelerinden (k, λ) örneklendiği için sistemin MLE kestirimi bu değerlere
yakın çıkmalıdır — yükleme zincirinin doğru çalıştığını doğrulamanın en somut
yolu budur. Her dosyanın ikinci sayfasında sütun sözlüğü vardır; sistem yalnızca
ilk sayfayı okur.

Türkçe Excel çıktılarındaki `;` ayracı da otomatik tanınır.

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

**v2 — kalıcılık destekli** (JWT gerektirir; ✱ yönetici, ✱✱ yalnızca sistem yöneticisi):

| Yöntem | Yol | Açıklama |
| --- | --- | --- |
| `POST` | `/api/auth/token` | Giriş (OAuth2 password flow) |
| `GET` | `/api/auth/me` | Oturumdaki kullanıcının profili ve kapsamı |
| `GET` ✱ | `/api/auth/users` | Yönetilebilir hesaplar (kapsama göre daraltılır) |
| `POST` ✱ | `/api/auth/users` | Hesap aç (rol + şifre yönetici tarafından belirlenir) |
| `PATCH` ✱ | `/api/auth/users/{id}` | Bilgi/rol/birim güncelle, şifre sıfırla |
| `DELETE` ✱ | `/api/auth/users/{id}` | Hesabı askıya al (fiziksel silme yok) |
| `GET` | `/api/sites` · `/api/categories` | Bölgeler ve kategori politikaları |
| `POST` `PATCH` ✱✱ | `/api/sites` | Bölge ekle / güncelle (pasifleştirme dahil) |
| `POST` ✱✱ | `/api/categories` | Kategori ekle (hesaplama motoru seçimiyle) |
| `GET` | `/api/catalog` | Kalem listesi |
| `POST` `PATCH` `DELETE` ✱ | `/api/catalog` | Kalem ekle / güncelle / pasifleştir |
| `GET` | `/api/parameters` | Kategori parametreleri |
| `PUT` ✱ | `/api/parameters/{category}` | Politika güncelle |
| `GET` | `/api/inventory` | Yerleşke bazlı stok seviyeleri |
| `GET` | `/api/analysis/catalog` | Çok kategorili analiz (yerleşke filtreli) |
| `GET` | `/api/analysis/overview` | Yerleşkelerin birleşik özeti (kapsama göre daraltılır) |
| `POST` ✱ | `/api/stock-entries` | Stok girişi (sipariş kapatma dahil) |
| `GET` | `/api/orders` · `/api/orders/board` | Sipariş listesi ve Kanban panosu |
| `POST` ✱ | `/api/orders/generate` | ROP aşan kalemler için öneri üret |
| `POST` ✱ | `/api/orders/{id}/transition` | Durum geçişi |
| `GET` | `/api/events` · `/api/events/pareto` | Olay kayıtları ve Pareto analizi |
| `POST` ✱ | `/api/events` | Kök neden olayı kaydet |
| `GET` ✱ | `/api/audit` | Denetim izi |

**Talepler (ticket)** — sahadan gelen malzeme talepleri:

| Yöntem | Yol | Açıklama |
| --- | --- | --- |
| `GET` | `/api/tickets` | Görülebilir talepler (kullanıcı yalnızca kendisininkini görür) |
| `GET` | `/api/tickets/summary` | Kuyruk sağlığı: açık, yanıtsız, kritik, ortalama ilk yanıt |
| `POST` | `/api/tickets` | Talep aç (yerleşke oturumdan belirlenir, istemciden alınmaz) |
| `GET` | `/api/tickets/{id}` | Detay ve yazışma (iç notlar yalnızca yöneticilere) |
| `POST` | `/api/tickets/{id}/messages` | Mesaj ekle (`is_internal` yalnızca yönetici) |
| `POST` ✱ | `/api/tickets/{id}/resolve` | **İki yanıt yolu:** sipariş üret, ya da gerekçesiyle kapat |
| `POST` | `/api/tickets/{id}/close` | Kapat (talebi açan kişi de kapatabilir) |
| `GET` | `/api/tickets/meta/options` | Form seçenekleri ve Türkçe etiketler |
| `GET` | `/api/notifications` | Navigasyon rozetlerinin sayaçları (iki COUNT, tek istek) |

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
│   ├── deps.py             get_db / get_current_user / rol + yerleşke kapsamı
│   ├── site_view.py        Bölge listesi dönüşümü ve grup sıralaması
│   ├── routes.py           v1 CSV akışı
│   ├── routes_auth.py      Giriş, profil ve kullanıcı yönetimi
│   ├── routes_catalog.py   Ürün/kategori/bölge CRUD ve parametreler
│   ├── routes_inventory.py Stok, analiz, olaylar, denetim izi
│   ├── routes_orders.py    Sipariş iş akışı ve Kanban
│   └── routes_tickets.py   Saha talepleri ve iki yanıt yolu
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
│   ├── ticket_workflow.py  Talep durum makinesi + kuyruk sıralaması
│   ├── timeutil.py         Naive-UTC zaman damgası (SQLite ile tutarlılık)
│   ├── pipeline.py         v1 CSV zinciri
│   ├── data_generator.py   Sentetik veri (7 kategori, 18 birim)
│   └── io_utils.py         CSV/XLSX okuma + şema doğrulama
├── db/                     SQLAlchemy modelleri (13 tablo), oturum, seed
├── repositories/           Veri erişimi (route'lar buradan çağırır)
│                           catalog · inventory · orders · events · audit
│                           tickets · users
└── tests/                  299 test (pytest)

frontend/src/
├── App.tsx                 Router, rol bazlı yönlendirme ve sayfa kabuğu
├── components/AppLayout.tsx  Kenar çubuğu + üst şerit düzeni (AdminLTE deseni)
├── api/client.ts           axios istemcisi + hata normalizasyonu
├── store/
│   ├── useAuthStore.ts     Jeton, rol, oturum doğrulama
│   ├── useCatalogStore.ts  Yerleşke filtresi, analiz, pano, Pareto
│   ├── useTicketStore.ts   Talep listesi, detay, kuyruk özeti
│   └── useKdsStore.ts      v1 CSV akışı
├── types/index.ts          Backend şemasının TypeScript karşılığı
├── lib/                    Türkçe biçimlendirme, rozet eşlemeleri
├── pages/                  11 sayfa (giriş, portal, pano, yönetim)
└── components/             Kanban, talep listesi/detayı, tablolar, grafikler, formlar
```

Katman kuralı: `db → core`, `api → repositories → core`. `core/` hiçbir şey
import etmez — ne FastAPI ne SQLAlchemy. Bu sayede hesaplama motoru web çatısı
veya veritabanı ayağa kaldırılmadan test edilebilir.

---

## Bilinen Sınırlamalar (PoC kapsamı)

- **Kimlik doğrulama PoC düzeyinde.** JWT tabanlı, dört rollü. Kurumsal dizin
  (LDAP/SSO), çok faktörlü doğrulama, jeton iptali ve şifre politikası kapsam dışı.
  Jeton `localStorage`'da tutuluyor; üretimde httpOnly çerez + CSRF koruması önerilir.
- **Hesap açma akışı PoC düzeyinde.** Şifreyi yönetici belirler ve kullanıcıya
  kendisi iletir; ilk girişte şifre değiştirme zorunluluğu, şifre karmaşıklık
  kuralı ve süre aşımı yoktur. Kurumsal dağıtımda hesaplar kurum dizininden
  (LDAP/SSO) gelmeli, panel yalnızca yetki ataması için kullanılmalıdır.
- **Bildirim yalnızca uygulama içi.** Bekleyen iş, navigasyondaki rozetlerle ve
  kuyruk sıralamasıyla gösterilir; e-posta/SMS gönderilmez. Rozetler 60 saniyelik
  yoklamayla tazelenir — gerçek zamanlı taşıma (WebSocket/SSE) kapsam dışıdır, bu
  yüzden bir talep açıldıktan sonra rozette görünmesi en fazla bir dakika sürebilir.
  Kullanıcı uygulamayı hiç açmazsa haberdar olmaz.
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
