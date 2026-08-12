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
├── backend/          Python · FastAPI · hesaplama motoru (REST API)
├── frontend/         React · Vite · TypeScript · Tailwind CSS (arayüz)
└── docs/             Proje raporu (Word) ve onu üreten script'ler
```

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

36 test: hesaplama motoru (parametre kurtarma, olasılık sınırları, monotonluk, EOQ
minimumu, servis seviyesi duyarlılığı) ve API sözleşmesi (uç noktalar, doğrulama
hataları, CSV dışa aktarım, yükle→analiz turu).

### 4. Proje raporu (isteğe bağlı)

Word formatındaki proje raporu `docs/` altındaki script'lerle üretilir; rapordaki
tüm sayılar ve grafikler çalışan API'nin gerçek çıktısından okunur. Ayrıntı için
[docs/README.md](docs/README.md).

---

## Kullanım Akışı

1. **Veri Girdisi** — Sentetik demo verisi üretin (tohum değeri sonuçları tekrarlanabilir
   kılar) veya kendi CSV/XLSX dosyalarınızı sürükleyip bırakın.
2. **Parametreler** — Servis seviyesi ve talep ufkunu ayarlayın. Kaydırıcıyı bıraktığınız
   anda tüm panel **sayfa yenilenmeden** kendiliğinden güncellenir.
3. **Çıktı** — KPI kartları, sipariş uyarıları, karar destek tablosu, risk eğrileri, EOQ
   maliyet dengesi ve filo yaş kohortu analizi. Sonuçlar CSV olarak indirilebilir.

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

| Yöntem | Yol                        | Açıklama                                          |
| ------ | -------------------------- | ------------------------------------------------- |
| `GET`  | `/api/health`              | Sunucu ayakta mı                                  |
| `GET`  | `/api/hardware-profiles`   | Sentetik veri profilleri (referans)               |
| `POST` | `/api/sample-data`         | Sentetik arıza geçmişi + filo envanteri üretir    |
| `POST` | `/api/upload/{dataset}`    | CSV/XLSX yükler ve doğrular                       |
| `POST` | `/api/analyze`             | Weibull + EOQ zinciri; tüm dashboard verisi       |
| `POST` | `/api/analyze/export.csv`  | Sonuç tablosunu CSV olarak indirir                |

Hesaplama CPU-bağımlı ve senkron olduğundan, rotalar `async` olsa da ağır iş
`anyio.to_thread.run_sync` ile çalışan iş parçacığına devredilir; tek bir ağır analiz
diğer isteklerin yanıtlanmasını geciktirmez.

---

## Proje Yapısı

```
backend/
├── app/
│   ├── main.py                 FastAPI giriş noktası + CORS
│   ├── config.py               Ortam değişkeni tabanlı ayarlar
│   ├── schemas.py              Pydantic istek/yanıt sözleşmeleri
│   ├── api/routes.py           Uç noktalar
│   └── core/
│       ├── weibull.py          Aşama 1: MLE fit + koşullu arıza olasılığı
│       ├── eoq.py              Aşama 2: EOQ + Güvenlik Stoku + ROP
│       ├── pipeline.py         İki aşamayı birleştiren zincir + KPI
│       ├── data_generator.py   Sentetik veri üretimi
│       └── io_utils.py         CSV/XLSX okuma + şema doğrulama
├── tests/                      36 test (pytest)
└── data/                       Örnek CSV dosyaları

frontend/src/
├── App.tsx
├── api/client.ts               axios istemcisi + hata normalizasyonu
├── store/useKdsStore.ts        Zustand global durum + otomatik yeniden hesap
├── types/index.ts              Backend şemasının TypeScript karşılığı
├── lib/format.ts               Türkçe sayı biçimlendirme + durum eşlemesi
└── components/
    ├── Dashboard.tsx           Ana kapsayıcı (3 adımlı akış)
    ├── Header.tsx              Başlık + bağlantı durumu rozeti
    ├── DataUploader.tsx        Sürükle-bırak dosya yükleme + demo veri
    ├── ParameterPanel.tsx      Servis seviyesi / ufuk kaydırıcıları
    ├── KpiCards.tsx            Özet metrik kartları
    ├── AlertsPanel.tsx         Sipariş uyarıları
    ├── ResultsTable.tsx        Sıralanabilir karar destek tablosu
    ├── HazardCurveChart.tsx    Weibull risk / güvenilirlik eğrileri
    ├── EoqCostChart.tsx        EOQ maliyet dengesi
    ├── CohortChart.tsx         Filo yaş kohortu analizi
    └── ui.tsx                  Paylaşılan arayüz parçaları
```

---

## Streamlit Sürümüne Göre Değişenler

Bu proje, `botas_it_kds/` altındaki tek dosyalık Streamlit uygulamasının profesyonel web
teknolojileriyle yeniden yazılmış halidir. Hesaplama metodolojisi korunmuş, mimari ve
arayüz katmanı değişmiştir:

| Konu             | Streamlit sürümü                        | Bu sürüm                                              |
| ---------------- | --------------------------------------- | ----------------------------------------------------- |
| Mimari           | Tek süreç, arayüz ve hesap iç içe       | Ayrık REST API + SPA istemci                           |
| Grafikler        | Sunucuda matplotlib PNG                 | Tarayıcıda etkileşimli recharts                        |
| Güncelleme       | Her etkileşimde betiğin tümü yeniden çalışır | Yalnızca değişen bileşen yeniden render edilir     |
| Hesap tetikleme  | "Hesapla" düğmesi                       | Parametre değişince gecikmeli otomatik yeniden hesap   |
| Stok durumu      | İkili (yeterli / tetiklenmeli)          | Üçlü (REORDER / WARNING / OK) — renk kodlu             |
| Veri doğrulama   | Dosya okunurken çöker                   | Şema denetimi + okunabilir Türkçe hata mesajları        |
| Tip güvenliği    | Yok                                     | Pydantic (sunucu) + TypeScript (istemci)               |
| Test             | 8 test                                  | 36 test (motor + API sözleşmesi)                       |

Ek olarak: filo yaş kohortu analizi grafiği, güvenilirlik (sağkalım) eğrisi görünümü,
sıralanabilir sonuç tablosu, kohort detayı CSV dışa aktarımı ve backend bağlantı durumu
göstergesi eklenmiştir.

---

## Sınırlamalar (PoC kapsamı)

- Weibull parametreleri donanım türü başına tek bir dağılımla modellenir; üretici/model
  bazında ayrıştırma yapılmamıştır.
- Kohortların zamanla yaşlanması (renewal/aging) tek periyotluk ufuklar için hesaplanır;
  çok periyotlu Monte Carlo simülasyonu ileri bir geliştirme olarak önerilir.
- Gerçek veriyle kullanılmadan önce `data_generator.py` içindeki sentetik parametrelerin
  gerçek bakım/CMMS kayıtlarıyla değiştirilmesi ve Weibull uyumunun (goodness-of-fit)
  yeniden doğrulanması gerekir.
