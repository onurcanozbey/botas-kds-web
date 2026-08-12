# Proje Raporu Üretimi

Bu klasör, projenin Word formatındaki proje raporunu ve rapordaki grafikleri
üreten araçları içerir.

**Çıktı:** `BOTAS_IT_KDS_Web_Surumu_Proje_Raporu.docx`

## Neden script ile üretiliyor?

Rapordaki **tüm sayısal değerler ve grafikler, çalışan API'ye yapılan gerçek
isteklerin çıktısından okunur** — elle yazılmaz. Böylece belge ile sistemin
davranışı arasında zamanla tutarsızlık oluşamaz: kod değişip sonuçlar
değiştiğinde rapor yeniden üretilir ve kendiliğinden güncellenir.

## Üretim

Backend'in **ayakta olması gerekir** (`uvicorn app.main:app --port 8000`).

```bash
# 1) Grafikleri ve analiz verisini üret
cd backend
venv\Scripts\python.exe -m pip install -r ..\docs\requirements.txt
venv\Scripts\python.exe ..\docs\generate_figures.py

# 2) Word raporunu üret
cd ../docs
npm install
npm run report
```

## Dosyalar

| Dosya                  | İşlevi                                                          |
| ---------------------- | ---------------------------------------------------------------- |
| `generate_figures.py`  | API'den analiz alır, dört şekli ve `figures/analysis.json` üretir |
| `generate_report.js`   | `docx` kütüphanesiyle Word belgesini kurar                        |
| `requirements.txt`     | Yalnızca rapor için gereken Python bağımlılığı (matplotlib)       |
| `figures/`             | Üretilen PNG şekiller (depoda tutulur)                            |

`figures/analysis.json` her çalıştırmada yeniden üretildiği ve büyük olduğu
için depoya alınmaz.

## Şekiller

1. **Katmanlı sistem mimarisi** — istemci/sunucu ayrımı ve istek akışı
2. **Weibull arıza hızı eğrileri** — logaritmik ölçekte, altı donanım türü
3. **EOQ maliyet dengesi** — sipariş/elde tutma/toplam maliyet ve Q*
4. **Filo yaş kohortu analizi** — yaş dağılımı ve kohort bazlı arıza katkısı

Grafikler, arayüzdeki (`frontend/src/index.css`) seri paletiyle aynı renkleri
kullanır; böylece rapor ile ekran görüntüsü görsel olarak tutarlıdır.
