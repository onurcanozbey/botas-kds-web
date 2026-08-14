# Proje Raporu Üretimi

Bu klasör, projenin Word formatındaki proje raporunu ve rapordaki grafikleri
üreten araçları içerir.

**Çıktı:** `BOTAS_Akilli_Envanter_Sistemi_Proje_Raporu.docx` (~25 sayfa, 8 şekil, 15 tablo)

## Neden script ile üretiliyor?

Rapordaki **tüm sayısal değerler ve grafikler, çalışan API'ye yapılan gerçek
isteklerin çıktısından okunur** — elle yazılmaz. Böylece belge ile sistemin
davranışı arasında zamanla tutarsızlık oluşamaz: kod değişip sonuçlar
değiştiğinde rapor yeniden üretilir ve kendiliğinden güncellenir.

## Üretim

Backend'in **ayakta olması gerekir** (`uvicorn app.main:app --port 8000`).
Grafik script'i yönetici hesabıyla giriş yapar (v2 uç noktaları JWT gerektirir).

```bash
# 1) Grafikleri ve analiz verisini üret
cd backend
venv\Scripts\python.exe -m pip install -r ..\docs\requirements.txt
venv\Scripts\python.exe ..\docs\generate_figures.py
```

```bash
# 2) Word raporunu üret
cd docs
npm install
npm run report
```

## Dosyalar

| Dosya                  | İşlevi                                                            |
| ---------------------- | ------------------------------------------------------------------ |
| `generate_figures.py`  | API'den analiz alır, sekiz şekli ve `figures/analysis.json` üretir  |
| `generate_report.js`   | `docx` kütüphanesiyle Word belgesini kurar                          |
| `requirements.txt`     | Yalnızca rapor için gereken Python bağımlılığı (matplotlib)         |
| `figures/`             | Üretilen PNG şekiller (depoda tutulur)                              |

`figures/analysis.json` her çalıştırmada yeniden üretildiği ve büyük olduğu
için depoya alınmaz.

## Şekiller

| # | Şekil | Kaynak |
| --- | --- | --- |
| 1 | Katmanlı sistem mimarisi | Elle çizim (matplotlib) |
| 2 | Weibull arıza hızı eğrileri (log ölçek) | `/api/analyze` |
| 3 | EOQ maliyet dengesi ve Q* | `/api/analyze` |
| 4 | Filo yaş kohortu analizi | `/api/analyze` |
| 5 | Kategori → hesaplama motoru eşlemesi | `/api/categories` |
| 6 | ABC sınıflandırması (kalem payı vs. değer payı) | `/api/analysis/overview` |
| 7 | Yerleşke karşılaştırması | `/api/analysis/overview` |
| 8 | Kök neden Pareto analizi | `/api/events/pareto` |

Grafikler, arayüzdeki (`frontend/src/index.css`) seri paletiyle aynı renkleri
kullanır; böylece rapor ile ekran görüntüsü görsel olarak tutarlıdır.

## Rapor yapısı

1. Giriş ve raporun kapsamı
2. Sistem mimarisi
3. Hesaplama motoru (Weibull + EOQ, API, eşzamanlılık)
4. Karar destek arayüzü
5. Örnek çalıştırma sonuçları
6. **Kalıcılık, çok kategorili genişleme ve iş akışı** — politika motoru, ABC/VED,
   çoklu yerleşke, sipariş iş akışı, kök neden analizi, yetkilendirme
7. Doğrulama ve test
8. İlk sürümlere göre kazanımlar
9. Sınırlamalar ve gelecek çalışma
10. Sonuç
11. Teknik ekler

## Terminoloji notu

Raporda **"Just in Time"** terimi literal bir JIT üretim sistemi iddiası olarak
kullanılmaz; yalnızca (a) yeniden sipariş noktasının sürekli-gözden-geçirme
tetikleme mantığı ve (b) bozulabilir kategorilerde raf ömrü kısıtından doğan
sık/küçük sipariş politikası bağlamında geçer. Bu ayrım Bölüm 6.5'te açıkça
belirtilmiştir.
