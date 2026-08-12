# BOTAŞ IT KDS — Proje Bağlam Özeti

> Bu dosya, projeyi bilmeyen birine (veya bir yapay zekâ sohbetine) tek seferde
> bağlam aktarmak için yazılmıştır. Projenin ne olduğunu, nasıl kurgulandığını,
> hangi kararların neden alındığını ve şu anki durumunu içerir.

---

## 1. Proje Nedir?

**IT Donanım Güvenilirliği ve Dinamik Stok Optimizasyonu Karar Destek Sistemi (KDS).**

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

> **Önemli:** Projedeki tüm veriler **sentetiktir**. BOTAŞ'a ait gerçek donanım,
> arıza veya envanter verisi kullanılmamıştır (KVKK ve bilgi güvenliği gereği).
> Sentetik veri `backend/app/core/data_generator.py` içinde üretilir.

---

## 2. Projenin Geçmişi (önemli bağlam)

Proje **iki kez** teslim edildi:

| | İlk sürüm | Şu anki sürüm |
|---|---|---|
| Teknoloji | Tek dosyalık **Streamlit** uygulaması | **FastAPI + React** web mimarisi |
| Durum | **Silindi** (`botas_it_kds/`) | Aktif (`botas-kds-web/`) |

İlk sürümde hesaplama mantığı ile arayüz aynı süreçte iç içeydi. Kavram kanıtı için
yeterliydi ama kurumsal ortama taşınamazdı: her etkileşimde betiğin tamamı baştan
çalışıyor, grafikler sunucuda PNG olarak üretiliyor, hesaplama motoru arayüzden
bağımsız kullanılamıyordu.

Şu anki sürüm bu yapıyı baştan kurguladı. **İstatistiksel metodoloji birebir
korundu**; değişen mimari ve sunum katmanı.

İlk sürümün raporu `staj/BOTAS_IT_KDS_Proje_Raporu.docx` olarak duruyor.
Yeni sürümün raporu: `botas-kds-web/docs/BOTAS_IT_KDS_Web_Surumu_Proje_Raporu.docx`.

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

## 4. Mimari

Yalnızca HTTP/JSON üzerinden konuşan **iki bağımsız uygulama**:

```
Tarayıcı (React)                       Sunucu (FastAPI)
────────────────                       ─────────────────
DataUploader   ── POST /api/upload ──▶ pandas ile doğrulama
ParameterPanel ── POST /api/analyze ─▶ Aşama 1: Weibull MLE + koşullu olasılık
                                        Aşama 2: EOQ + Güvenlik Stoku + ROP
KPI/grafik/tablo ◀──── JSON ─────────  sayısal seriler (grafik verisi dahil)
```

### En belirleyici tasarım kararı

**Grafikler sunucuda çizilmez.** Backend yalnızca sayısal seriyi döndürür
(hazard eğrisi noktaları, maliyet eğrisi noktaları, kohort dağılımı); çizimi
tarayıcı `recharts` ile yapar.

Sonuç: grafikler etkileşimli (ipucu, seri gizleme, ölçek değiştirme) ve sunucu
hiçbir görselleştirme kütüphanesi taşımıyor. İlk sürümde matplotlib PNG üretiliyordu.

### Diğer önemli kararlar ve gerekçeleri

| Karar | Gerekçe |
|---|---|
| `app/core` katmanı FastAPI'yi hiç tanımaz | Hesaplama motoru web sunucusu ayağa kaldırmadan test edilebilir |
| Rotalar `async`, ağır hesap `anyio.to_thread.run_sync` ile worker thread'e | Weibull/EOQ işlemci-bağımlı ve senkron; olay döngüsünde çalışsa tek analiz tüm sunucuyu bloklardı |
| KPI'lar sunucuda hesaplanır, frontend'de toplanmaz | Kartlardaki sayı ile tablo satırlarının toplamı ayrışamaz (tek doğruluk kaynağı) |
| Dosya doğrulaması backend'de | Tek doğruluk kaynağı; okunabilir Türkçe hata mesajları 422 ile döner |
| Parametre değişince gecikmeli otomatik hesap | Kullanıcı "Hesapla" düğmesine basmak zorunda değil, sayfa yenilenmiyor |
| Vite proxy `/api` → `:8000` | Geliştirmede aynı origin, CORS devreye girmiyor |

---

## 5. Dizin Yapısı

```
staj/
├── BOTAS_IT_KDS_Proje_Raporu.docx        İlk (Streamlit) sürümün raporu
└── botas-kds-web/                         ← ASIL PROJE (git deposu)
    ├── backend/
    │   ├── app/
    │   │   ├── main.py                    FastAPI giriş noktası + CORS
    │   │   ├── config.py                  Ortam değişkeni tabanlı ayarlar
    │   │   ├── schemas.py                 Pydantic istek/yanıt sözleşmeleri
    │   │   ├── api/routes.py              Tüm uç noktalar
    │   │   └── core/                      ← SAF HESAPLAMA (web'den bağımsız)
    │   │       ├── weibull.py             Aşama 1: MLE fit, koşullu olasılık, hazard
    │   │       ├── eoq.py                 Aşama 2: EOQ, güvenlik stoku, ROP, durum
    │   │       ├── pipeline.py            İki aşamayı birleştirir + KPI üretir
    │   │       ├── data_generator.py      Sentetik veri (6 donanım profili)
    │   │       └── io_utils.py            CSV/XLSX okuma + şema doğrulama
    │   ├── tests/                         36 test (test_models.py + test_api.py)
    │   ├── data/                          Örnek CSV dosyaları
    │   └── requirements.txt
    ├── frontend/
    │   └── src/
    │       ├── App.tsx
    │       ├── api/client.ts              axios + hata normalizasyonu
    │       ├── store/useKdsStore.ts       Zustand global durum ← VERİ AKIŞININ KALBİ
    │       ├── types/index.ts             Backend şemasının TypeScript karşılığı
    │       ├── lib/format.ts              Türkçe sayı biçimlendirme + durum eşlemesi
    │       └── components/
    │           ├── Dashboard.tsx          Ana kapsayıcı (3 adımlı akış)
    │           ├── Header.tsx             Başlık + backend bağlantı göstergesi
    │           ├── DataUploader.tsx       Sürükle-bırak yükleme + demo veri
    │           ├── ParameterPanel.tsx     Servis seviyesi / ufuk kaydırıcıları
    │           ├── KpiCards.tsx           5 özet metrik kartı
    │           ├── AlertsPanel.tsx        Sipariş uyarıları
    │           ├── ResultsTable.tsx       Sıralanabilir karar destek tablosu
    │           ├── HazardCurveChart.tsx   Risk / güvenilirlik eğrileri
    │           ├── EoqCostChart.tsx       EOQ maliyet dengesi
    │           ├── CohortChart.tsx        Filo yaş kohortu analizi
    │           └── ui.tsx                 Paylaşılan arayüz parçaları
    └── docs/
        ├── BOTAS_IT_KDS_Web_Surumu_Proje_Raporu.docx   ← 12 sayfalık rapor
        ├── generate_figures.py            API'den veri çekip 4 şekil üretir
        └── generate_report.js             docx kütüphanesiyle raporu kurar
```

---

## 6. Veri Sözleşmesi

### Girdi: Arıza Geçmişi

| sütun | açıklama |
|---|---|
| `hardware_type` | Donanım türü anahtarı |
| `time_to_failure_months` | Arızaya kadar geçen süre (ay, pozitif) |

Donanım türü başına en az **5**, tercihen **30+** gözlem gerekir.

### Girdi: Filo Envanteri

| sütun | açıklama |
|---|---|
| `hardware_type` | Donanım türü anahtarı |
| `device_age_months` | Kohortun yaşı (ay) |
| `quantity` | Bu yaştaki cihaz adedi |
| `unit_cost_try` | Birim yedek parça maliyeti (TL) |
| `holding_cost_rate` | Yıllık elde tutma maliyeti oranı (örn. 0.20) |
| `order_cost_try` | Sipariş başına sabit maliyet (TL) |
| `lead_time_days` | Tedarik süresi (gün) |
| `current_spare_stock` | Mevcut yedek stok adedi |

CSV veya XLSX. Türkçe Excel çıktılarındaki `;` ayracı otomatik tanınır.

### API Uç Noktaları

| Yöntem | Yol | İşlev |
|---|---|---|
| `GET` | `/api/health` | Sunucu durumu |
| `GET` | `/api/hardware-profiles` | Sentetik veri profilleri (referans) |
| `POST` | `/api/sample-data` | Sentetik veri üretir (`n_samples_per_type`, `seed`) |
| `POST` | `/api/upload/{dataset}` | CSV/XLSX yükler, doğrular, kayıtları döndürür |
| `POST` | `/api/analyze` | Weibull + EOQ zinciri; tüm panel verisi |
| `POST` | `/api/analyze/export.csv` | Sonuç tablosunu CSV indirir |

`{dataset}` = `failure_history` veya `fleet_inventory`.

### `/api/analyze` yanıt yapısı

```
{
  parameters      : { service_level, annual_horizon_months, hazard_curve_max_age_months }
  weibull_params  : [ { hardware_type, weibull_shape_k, weibull_scale_lambda, ... } ]
  results         : [ DecisionRow ]      ← tablo satırları (26 alan)
  kpi             : { toplam beklenen arıza, kritik uyarı sayısı, maliyet, ... }
  hazard_curves   : [ { hardware_type, points: [{age_months, hazard_rate, reliability}] } ]
  eoq_curves      : [ { hardware_type, economic_order_quantity, points: [...] } ]
  cohort_detail   : [ { device_age_months, quantity, failure_probability, ... } ]
  warnings        : [ { hardware_type, message } ]
}
```

---

## 7. Frontend Veri Akışı

Tüm durum tek bir **Zustand** deposunda (`src/store/useKdsStore.ts`):

```
Veri girdisi (demo üret / dosya yükle)
   → failureHistory + fleetInventory
   → runAnalysis()  POST /api/analyze
   → analysis (AnalyzeResponse)
   → KPI kartları, grafikler, tablo bu tek kaynaktan beslenir
```

**Dinamik güncelleme** üç ayrıntı içerir:

1. **Debounce (450 ms):** kaydırıcı sürüklenirken her ara değer için istek atılmaz.
2. **Yarış durumu koruması:** her isteğe artan sıra numarası verilir; yalnızca en
   son başlatılan isteğin yanıtı yazılır, geç dönen eski yanıtlar yok sayılır.
3. **Kesintisiz görünüm:** yeniden hesap sırasında eldeki sonuç ekranda kalır,
   yalnızca hafifçe soluklaşır — grafikler boşalıp dolmadığı için titreme olmaz.

Bileşenler yalnızca ihtiyaç duydukları alana abone olur; bir KPI değiştiğinde
tablo/grafikler gereksiz yere yeniden render edilmez.

---

## 8. Örnek Çıktı (sentetik veri, tohum 42, servis seviyesi %95)

| Donanım Türü | k | λ (ay) | Bekl. Arıza | Q* | Güv. St. | ROP | Stok | Durum |
|---|---|---|---|---|---|---|---|---|
| UPS Bataryası | 2,66 | 30,5 | 57,1 | 10,4 | 3,6 | 8,9 | 9 | **SINIRDA** |
| Sunucu HDD | 1,92 | 42,0 | 55,0 | 9,6 | 2,9 | 6,1 | 10 | Yeterli |
| Ofis PC – Güç Kaynağı | 1,62 | 54,1 | 39,2 | 13,2 | 1,7 | 2,7 | 11 | Yeterli |
| Sunucu SSD | 1,71 | 59,8 | 31,0 | 6,3 | 2,1 | 3,8 | 8 | Yeterli |
| RAM Modülü | 1,25 | 73,1 | 14,7 | 7,5 | 1,2 | 1,8 | 6 | Yeterli |
| Ağ Anahtarı (Switch) | 2,50 | 96,7 | 7,1 | 2,5 | 1,1 | 1,6 | 10 | Yeterli |

**Servis seviyesi duyarlılığı:** %95 → %99 çekildiğinde toplam güvenlik stoku
12,6 → 17,8 adede çıkar ve UPS Bataryası `SINIRDA` durumundan `SİPARİŞ
TETİKLENMELİ` durumuna geçer (SS 3,6 → 5,1; ROP 8,9 → 10,4). KDS'nin yönetime
sunduğu ödünleşim budur: daha yüksek hizmet güvencesi = daha fazla bağlı sermaye.

---

## 9. Teknoloji Yığını (kurulu sürümler)

**Backend** — Python 3.12.10
`fastapi 0.115.6` · `uvicorn 0.34.0` · `pydantic 2.10.4` · `numpy 2.2.1` ·
`pandas 2.2.3` · `scipy 1.15.0` · `openpyxl 3.1.5` · `pytest 8.3.4`

**Frontend** — Node 24.19
`react 19.2.8` · `vite 6.4.3` · `typescript 5.9.3` · `tailwindcss 4.3.3` ·
`recharts 2.15.4` · `zustand 5.0.14` · `axios 1.19.0` · `lucide-react 0.469.0`

> Tailwind **v4** kullanılıyor — yapılandırma `tailwind.config.js` yerine
> `src/index.css` içindeki `@theme` bloğunda. Özel `btn` sınıfı `@utility` ile
> tanımlı, çünkü v4'te `@apply` yalnızca gerçek utility'leri tanır.

---

## 10. Çalıştırma

```bash
# Terminal 1 — hesaplama motoru
cd backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# Terminal 2 — arayüz
cd frontend
npm install
npm run dev
```

- Arayüz → http://localhost:5173
- API dokümantasyonu (Swagger) → http://localhost:8000/docs
- Testler → `cd backend && venv\Scripts\python -m pytest`

Kolaylık için `baslat-backend.ps1` ve `baslat-frontend.ps1` betikleri de var.

---

## 11. Doğrulama Durumu

- **36/36 test geçiyor.** Hesaplama motoru (parametre kurtarma, olasılık sınırları,
  monotonluk, hafızasızlık, kohort toplamı, EOQ minimumu, stok sınıflandırma,
  servis duyarlılığı) + API sözleşmesi (uç noktalar, doğrulama hataları, CSV
  dışa aktarım, yükle→analiz turu).
- **TypeScript katı kipte hatasız** (`tsc -b`).
- **Üretim derlemesi başarılı.** Çıktı üç parçaya bölünmüş: uygulama 238 kB,
  grafik kütüphanesi 420 kB, diğer bağımlılıklar 57 kB.
- **Uçtan uca akış tarayıcıda doğrulandı:** veri üretimi → analiz → 3 grafik →
  tablo sıralaması → parametre değişiminde otomatik yeniden hesap. Servis seviyesi
  %95→%99 değişiminde tek bir `/api/analyze` isteği gözlendi (debounce çalışıyor).

---

## 12. Bilinen Sınırlamalar

- Weibull parametreleri donanım türü başına tek dağılımla modellenir;
  üretici/model bazında ayrıştırma yok.
- Kohortların zamanla yaşlanması (renewal) tek periyotluk ufuklar için hesaplanır;
  çok periyotlu Monte Carlo simülasyonu ileri geliştirme olarak öneriliyor.
- **Kimlik doğrulama yok.** Kurum ağında yaygınlaştırılmadan önce LDAP/SSO
  bütünleşmesi ve rol bazlı yetkilendirme gerekir.
- **Kalıcılık yok.** Her istek durumsuz (stateless) çalışır; geçmiş analizler
  saklanmaz. Karşılaştırma isteniyorsa veritabanı katmanı eklenmeli.
- Gerçek veriyle kullanılmadan önce `data_generator.py` içindeki sentetik
  parametreler gerçek CMMS/bakım kayıtlarıyla değiştirilmeli ve Weibull uyumu
  (goodness-of-fit) yeniden doğrulanmalı.
- Rapordaki grafikler matplotlib ile üretildi; **arayüzün ekran görüntüsü
  raporda yok** (eklenebilir).

---

## 13. Rapor Üretimi (dikkat çekici ayrıntı)

`docs/` altındaki rapor **elle yazılmadı**. Rapordaki tüm sayısal değerler ve
grafikler, çalışan API'ye yapılan gerçek isteklerin çıktısından okunur:

```bash
cd backend && venv\Scripts\python.exe ..\docs\generate_figures.py   # 4 şekil + analysis.json
cd docs && npm install && npm run report                            # Word belgesi
```

Kod değişip sonuçlar değiştiğinde rapor yeniden üretilir ve kendiliğinden
güncellenir — belge ile sistemin davranışı arasında sapma oluşamaz.

`matplotlib` bilerek `backend/requirements.txt` **dışında** tutuldu
(`docs/requirements.txt` içinde): uygulamanın çalışma zamanı bağımlılığı değil,
çünkü web sürümünde grafikleri tarayıcı çiziyor.

---

## 14. Git Geçmişi

```
ae91292  Web sürümünün proje raporunu ve üretim araçlarını ekle
0675376  launch.json'daki desteklenmeyen cwd alanını npm --prefix ile değiştir
f44ea42  Streamlit PoC'yi FastAPI + React web mimarisine taşı
```

Depo `botas-kds-web/` klasöründe. `node_modules`, `venv` ve ara dosyalar
`.gitignore` ile dışarıda.
