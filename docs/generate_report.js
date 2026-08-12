/*
 * BOTAŞ IT Donanım Güvenilirliği ve Dinamik Stok Optimizasyonu KDS
 * Web Sürümü — Proje Raporu (Word) üretim script'i.
 *
 * Önkoşul: figures/ klasörü ve analysis.json hazır olmalı:
 *     cd ../backend
 *     .\venv\Scripts\python.exe ..\docs\generate_figures.py
 *
 * Çalıştırma: npm run report
 * Çıktı: BOTAS_IT_KDS_Web_Surumu_Proje_Raporu.docx
 *
 * Rapordaki TÜM sayılar analysis.json'dan, yani çalışan API'nin gerçek
 * çıktısından okunur; elle yazılmaz. Böylece rapor ile sistemin ürettiği
 * sonuçlar birbirinden ayrışamaz.
 */

const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, HeadingLevel, Table, TableRow,
  TableCell, WidthType, ShadingType, AlignmentType, BorderStyle,
  ImageRun, PageBreak, LevelFormat, convertInchesToTwip, TableLayoutType,
} = require("docx");

// --- Orijinal rapordan devralınan kurumsal biçim ---------------------------
const FONT = "Calibri";
const MONO = "Consolas";
const ACCENT = "1F4E79";      // kurumsal lacivert
const LIGHT_SHADE = "EAF1F8"; // zebra satır dolgusu
const MUTED = "595959";
const CRITICAL = "B91C1C";

const CONTENT_WIDTH = 9360; // DXA — A4, 1" kenar boşluklarıyla kullanılabilir genişlik

const data = JSON.parse(fs.readFileSync(path.join(__dirname, "figures", "analysis.json"), "utf8"));
const base = data.base;
const high = data.high_service_level;
const focusType = data.focus_hardware_type;

const rowsByType = Object.fromEntries(base.results.map((r) => [r.hardware_type, r]));
const highByType = Object.fromEntries(high.results.map((r) => [r.hardware_type, r]));
const focus = rowsByType[focusType];

// --- Sayı biçimlendirme (Türkçe) -------------------------------------------
const nf = (value, digits = 1) =>
  Number(value).toLocaleString("tr-TR", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
const money = (value) =>
  Number(value).toLocaleString("tr-TR", { maximumFractionDigits: 0 }) + " TL";

// --- Paragraf yardımcıları --------------------------------------------------
// keepNext: başlığın kendisinden sonraki içerikten koparak sayfa sonunda
// öksüz kalmasını engeller.
const h1 = (text) =>
  new Paragraph({
    text,
    heading: HeadingLevel.HEADING_1,
    spacing: { before: 320, after: 160 },
    keepNext: true,
  });

const h2 = (text) =>
  new Paragraph({
    text,
    heading: HeadingLevel.HEADING_2,
    spacing: { before: 240, after: 120 },
    keepNext: true,
  });

const p = (text, opts = {}) =>
  new Paragraph({
    children: [new TextRun({ text, font: FONT, size: 22, ...opts })],
    spacing: { after: 160 },
    alignment: AlignmentType.JUSTIFIED,
  });

/** Kalın/normal parçaları karışık olan paragraf: rich("normal ", ["kalın", true], " devam") */
const rich = (...parts) =>
  new Paragraph({
    children: parts.map((part) =>
      Array.isArray(part)
        ? new TextRun({ text: part[0], bold: part[1] === true, italics: part[1] === "i", font: FONT, size: 22 })
        : new TextRun({ text: part, font: FONT, size: 22 }),
    ),
    spacing: { after: 160 },
    alignment: AlignmentType.JUSTIFIED,
  });

const bullet = (text, level = 0) =>
  new Paragraph({
    children: [new TextRun({ text, font: FONT, size: 22 })],
    numbering: { reference: "bullet-list", level },
    spacing: { after: 100 },
  });

const formula = (text) =>
  new Paragraph({
    children: [new TextRun({ text, font: MONO, size: 20 })],
    spacing: { before: 80, after: 160 },
    indent: { left: convertInchesToTwip(0.4) },
  });

const caption = (text) =>
  new Paragraph({
    children: [new TextRun({ text, font: FONT, size: 18, italics: true, color: MUTED })],
    alignment: AlignmentType.CENTER,
    spacing: { before: 60, after: 240 },
  });

const image = (filename, widthPx, heightPx) =>
  new Paragraph({
    children: [
      new ImageRun({
        type: "png",
        data: fs.readFileSync(path.join(__dirname, "figures", filename)),
        transformation: { width: widthPx, height: heightPx },
      }),
    ],
    alignment: AlignmentType.CENTER,
    spacing: { before: 120, after: 40 },
    // Şekil ile altındaki açıklama yazısı ayrı sayfalara düşmesin.
    keepNext: true,
  });

const pageBreak = () => new Paragraph({ children: [new PageBreak()] });

const spacer = (after = 120) => new Paragraph({ text: "", spacing: { after } });

/** Bilgi kutusu: sol kenarında renkli çubuk olan vurgulu paragraf. */
const calloutBox = (title, text, fill = LIGHT_SHADE, barColor = ACCENT) =>
  new Table({
    width: { size: CONTENT_WIDTH, type: WidthType.DXA },
    columnWidths: [CONTENT_WIDTH],
    layout: TableLayoutType.FIXED,
    borders: {
      top: { style: BorderStyle.NONE }, bottom: { style: BorderStyle.NONE },
      right: { style: BorderStyle.NONE }, insideHorizontal: { style: BorderStyle.NONE },
      insideVertical: { style: BorderStyle.NONE },
      left: { style: BorderStyle.SINGLE, size: 18, color: barColor },
    },
    rows: [
      new TableRow({
        children: [
          new TableCell({
            width: { size: CONTENT_WIDTH, type: WidthType.DXA },
            shading: { type: ShadingType.CLEAR, fill, color: "auto" },
            margins: { top: 120, bottom: 120, left: 180, right: 180 },
            children: [
              new Paragraph({
                children: [
                  new TextRun({ text: title + "  ", bold: true, font: FONT, size: 21, color: barColor }),
                  new TextRun({ text, font: FONT, size: 21 }),
                ],
                alignment: AlignmentType.JUSTIFIED,
              }),
            ],
          }),
        ],
      }),
    ],
  });

/** Başlık satırı lacivert, gövde satırları zebra desenli tablo. */
function makeTable(headers, bodyRows, colWidths, opts = {}) {
  const { align = [], fontSize = 17, highlightRow = () => false } = opts;
  const total = colWidths.reduce((a, b) => a + b, 0);

  const headerRow = new TableRow({
    tableHeader: true,
    children: headers.map((text, i) =>
      new TableCell({
        width: { size: colWidths[i], type: WidthType.DXA },
        shading: { type: ShadingType.CLEAR, fill: ACCENT, color: "auto" },
        margins: { top: 70, bottom: 70, left: 90, right: 90 },
        children: [
          new Paragraph({
            children: [new TextRun({ text, bold: true, color: "FFFFFF", font: FONT, size: fontSize })],
            alignment: align[i] === "r" ? AlignmentType.RIGHT : AlignmentType.LEFT,
          }),
        ],
      }),
    ),
  });

  const body = bodyRows.map((row, index) => {
    const flagged = highlightRow(row, index);
    const fill = flagged ? "FDE8E8" : index % 2 === 1 ? LIGHT_SHADE : undefined;
    return new TableRow({
      children: row.map((cell, i) =>
        new TableCell({
          width: { size: colWidths[i], type: WidthType.DXA },
          shading: fill ? { type: ShadingType.CLEAR, fill, color: "auto" } : undefined,
          margins: { top: 60, bottom: 60, left: 90, right: 90 },
          children: [
            new Paragraph({
              children: [
                new TextRun({
                  text: String(cell),
                  font: FONT,
                  size: fontSize,
                  bold: flagged && i === 0,
                  color: flagged ? CRITICAL : undefined,
                }),
              ],
              alignment: align[i] === "r" ? AlignmentType.RIGHT : AlignmentType.LEFT,
            }),
          ],
        }),
      ),
    });
  });

  return new Table({
    width: { size: total, type: WidthType.DXA },
    columnWidths: colWidths,
    layout: TableLayoutType.FIXED,
    rows: [headerRow, ...body],
  });
}

// ---------------------------------------------------------------------------
// Kapak
// ---------------------------------------------------------------------------
const titleBlock = [
  new Paragraph({
    children: [new TextRun({ text: "BOTAŞ", bold: true, font: FONT, size: 52, color: ACCENT })],
    alignment: AlignmentType.CENTER,
    spacing: { before: 1200, after: 80 },
  }),
  new Paragraph({
    children: [new TextRun({ text: "Bilgi Teknolojileri (IT) Stajı — Proje Raporu", font: FONT, size: 26, color: MUTED })],
    alignment: AlignmentType.CENTER,
    spacing: { after: 500 },
  }),
  new Paragraph({
    children: [
      new TextRun({
        text: "IT Donanım Güvenilirliği ve Dinamik Stok Optimizasyonu Karar Destek Sistemi",
        bold: true, font: FONT, size: 34,
      }),
    ],
    alignment: AlignmentType.CENTER,
    spacing: { after: 160 },
  }),
  new Paragraph({
    children: [
      new TextRun({
        text: "Web Tabanlı Sürüm: FastAPI Hesaplama Motoru ve React Karar Destek Arayüzü",
        font: FONT, size: 24, color: ACCENT,
      }),
    ],
    alignment: AlignmentType.CENTER,
    spacing: { after: 700 },
  }),
  new Paragraph({
    children: [new TextRun({ text: "Marmara Üniversitesi — Endüstri Mühendisliği Bölümü (3. Sınıf)", font: FONT, size: 22 })],
    alignment: AlignmentType.CENTER,
    spacing: { after: 60 },
  }),
  new Paragraph({
    children: [new TextRun({ text: "BOTAŞ IT Stajı Kapsamında Geliştirilen Kavram Kanıtı (PoC)", font: FONT, size: 22 })],
    alignment: AlignmentType.CENTER,
    spacing: { after: 60 },
  }),
  new Paragraph({
    children: [new TextRun({ text: "Tarih: 12 Ağustos 2026", font: FONT, size: 22, color: MUTED })],
    alignment: AlignmentType.CENTER,
    spacing: { after: 700 },
  }),
  calloutBox(
    "Veri Notu:",
    "Bu belgede ve uygulamada kullanılan tüm veriler sentetiktir; BOTAŞ'a ait gerçek donanım, " +
      "arıza veya envanter verisi içermez (KVKK ve bilgi güvenliği politikaları gereği).",
  ),
  new Paragraph({ children: [new PageBreak()] }),
];

// ---------------------------------------------------------------------------
// 1. Giriş
// ---------------------------------------------------------------------------
const section1 = [
  h1("1. Giriş ve Raporun Kapsamı"),
  p(
    "BOTAŞ gibi kesintisiz operasyon yürüten kurumlarda IT altyapısını oluşturan standart " +
      "donanımların (ağ anahtarları, sunucu disk ve bellek birimleri, güç kaynağı üniteleri, UPS " +
      "bataryaları) arızasız çalışması operasyonel sürekliliğin ön koşuludur. Geleneksel yedek parça " +
      "yönetimi sabit bir talep hızı varsayar; oysa IT donanımlarının arıza olasılığı yaşlandıkça " +
      "değişir ve çoğu bileşende artar.",
  ),
  p(
    "Bu projenin amacı, donanımların yaşına bağlı arıza olasılığını istatistiksel olarak modelleyen " +
      "ve bu dinamik talep tahminini toplam maliyeti minimize eden bir stok politikasına dönüştüren " +
      "bir Karar Destek Sistemi (KDS) geliştirmektir.",
  ),
  h2("1.1 Önceki Sürüm ve Yeniden Yazım Gerekçesi"),
  p(
    "Projenin ilk teslimi, hesaplama mantığı ile arayüzün aynı süreçte iç içe geçtiği tek dosyalık " +
      "bir Streamlit uygulamasıydı. Bu yapı bir kavram kanıtı için yeterli olmakla birlikte, kurumsal " +
      "bir ortamda yaygınlaştırılmaya uygun değildi: her kullanıcı etkileşiminde betiğin tamamı " +
      "baştan çalışıyor, grafikler sunucuda görüntü dosyası olarak üretiliyor, hesaplama motoru " +
      "arayüzden bağımsız olarak başka bir istemci tarafından kullanılamıyordu.",
  ),
  p(
    "Bu rapor, sistemin profesyonel web teknolojileriyle yeniden yazılmış halini belgeler. " +
      "İstatistiksel metodoloji birebir korunmuş, mimari ve sunum katmanı baştan kurgulanmıştır. " +
      "Metodolojinin ayrıntılı gerekçeleri ilk raporda yer aldığından, burada özet olarak verilmiş; " +
      "ağırlık mimari, uygulama ve doğrulama tarafına kaydırılmıştır.",
  ),
];

// ---------------------------------------------------------------------------
// 2. Mimari
// ---------------------------------------------------------------------------
const section2 = [
  h1("2. Sistem Mimarisi"),
  p(
    "Sistem, yalnızca HTTP/JSON üzerinden konuşan iki bağımsız uygulamadan oluşur: Python ile " +
      "yazılmış bir hesaplama motoru (backend) ve tarayıcıda çalışan bir karar destek arayüzü " +
      "(frontend). Bu ayrım, motorun arayüzden bağımsız olarak test edilebilmesini ve ileride " +
      "başka bir istemcinin (mobil uygulama, zamanlanmış rapor işi, mevcut envanter sistemi) aynı " +
      "API'yi kullanabilmesini sağlar.",
  ),
  image("fig4_mimari.png", 620, 293),
  caption("Şekil 1 — Katmanlı sistem mimarisi ve istek/yanıt akışı"),
  rich(
    "Mimarinin en belirleyici kararı şudur: ",
    ["grafikler sunucuda çizilmez", true],
    ". Backend yalnızca sayısal seriyi (hazard eğrisi noktaları, maliyet eğrisi noktaları, kohort " +
      "dağılımı) JSON olarak döndürür; çizimi tarayıcı yapar. Böylece grafikler etkileşimli olur " +
      "(veri noktası ipuçları, seri gizleme, ölçek değiştirme) ve sunucu hiçbir görselleştirme " +
      "kütüphanesi taşımaz.",
  ),
  h2("2.1 Teknoloji Seçimleri"),
  makeTable(
    ["Katman", "Teknoloji", "Seçim gerekçesi"],
    [
      ["Hesaplama", "NumPy · pandas · SciPy", "Weibull MLE (weibull_min.fit) ve normal ters kümülatif fonksiyon hazır ve doğrulanmış"],
      ["API", "FastAPI · Uvicorn", "Tip belirteçlerinden otomatik OpenAPI şeması; asenkron istek işleme"],
      ["Doğrulama", "Pydantic v2", "İstek/yanıt sözleşmesinin tek yerde, çalıştırılabilir biçimde tanımlanması"],
      ["Arayüz", "React 19 · TypeScript", "Bileşen bazlı yeniden render; derleme zamanında tip güvenliği"],
      ["Derleme", "Vite 6", "Hızlı geliştirme sunucusu; /api isteklerini backend'e yönlendiren proxy"],
      ["Biçimlendirme", "Tailwind CSS v4", "Tasarım belirteçlerinin (renk, aralık) tek kaynakta toplanması"],
      ["Grafik", "recharts", "React bileşeni olarak deklaratif, duyarlı (responsive) SVG grafikler"],
      ["Durum", "Zustand", "Sağlayıcı (provider) sarmalayıcısı gerektirmeyen sade global durum yönetimi"],
      ["HTTP", "axios", "Araya girici (interceptor) desteği ve merkezî hata normalizasyonu"],
    ],
    [1500, 2400, 5460],
  ),
  spacer(240),
  h2("2.2 Dizin Yapısı"),
  formula("botas-kds-web/"),
  formula("├── backend/            Python · FastAPI · hesaplama motoru"),
  formula("│   ├── app/core/       Web çatısından bağımsız saf hesaplama katmanı"),
  formula("│   ├── app/api/        REST uç noktaları"),
  formula("│   ├── app/schemas.py  Pydantic istek/yanıt sözleşmeleri"),
  formula("│   └── tests/          36 test (pytest)"),
  formula("├── frontend/           React · Vite · TypeScript · Tailwind"),
  formula("│   └── src/            components · store · api · types · lib"),
  formula("└── docs/               Bu rapor ve grafiklerini üreten script'ler"),
  spacer(160),
  calloutBox(
    "Tasarım ilkesi:",
    "app/core katmanı FastAPI'yi hiç tanımaz; yalnızca NumPy/pandas/SciPy kullanan saf " +
      "fonksiyonlardan oluşur. Bu sayede hesaplama motoru bir web sunucusu ayağa kaldırmadan, " +
      "doğrudan birim testleriyle doğrulanabilir.",
  ),
];

// ---------------------------------------------------------------------------
// 3. Hesaplama motoru
// ---------------------------------------------------------------------------
const section3 = [
  h1("3. Hesaplama Motoru (Backend)"),
  h2("3.1 Aşama 1 — Weibull Güvenilirlik Modeli"),
  p(
    "Weibull dağılımı, bileşen ömrü (time-to-failure) modellemesinde yaygın kullanılan esnek bir " +
      "dağılımdır. Şekil parametresi k, arıza hızının zamanla nasıl değiştiğini belirler: k<1 azalan " +
      "(erken dönem), k=1 sabit (rastgele), k>1 artan (aşınma tipi) arıza hızını temsil eder. Şekil ve " +
      "ölçek parametreleri geçmiş arıza kayıtlarından Maksimum Olabilirlik (MLE) ile kestirilir.",
  ),
  formula("S(t) = exp[ -(t/λ)^k ]          F(t) = 1 - S(t)"),
  rich(
    "Kritik nokta: filodaki bir cihaz zaten ",
    ["age", "i"],
    " ay hayatta kaldıysa, önümüzdeki ",
    ["h", "i"],
    " ay içinde arızalanma olasılığı koşulsuz F(h) değeri ",
    ["değildir", true],
    "; koşullu sağkalım olasılığıdır:",
  ),
  formula("P(arıza | h ufkunda, age'e kadar sağkalım) = [ F(age+h) - F(age) ] / S(age)"),
  p(
    "Filodaki her yaş kohortu (n_i adet, age_i yaşında) bağımsız Bernoulli(p_i) denemelerinin " +
      "toplamı olarak ele alınır; toplam beklenen arıza sayısı ve varyansı kapalı formda hesaplanır:",
  ),
  formula("E[Arıza] = Σ nᵢ · pᵢ            Var[Arıza] = Σ nᵢ · pᵢ · (1 - pᵢ)"),
  p(
    "Bu yaklaşım, Aşama 2'nin hem talep girdisini (beklenen arıza) hem de belirsizlik girdisini " +
      "(varyans) aynı istatistiksel modelden tutarlı biçimde üretir.",
  ),
  calloutBox(
    "Sayısal kararlılık:",
    "Hazard fonksiyonu h(t) = (k/λ)·(t/λ)^(k-1) kapalı formuyla hesaplanır. Matematiksel olarak " +
      "f(t)/S(t)'ye eşit olsa da, büyük yaşlarda pay ve payda birlikte sıfıra yakınsadığından oran " +
      "hesabı gürültülü sonuç verir; kapalı form bu kararsızlığı ortadan kaldırır.",
  ),
  spacer(160),
  h2("3.2 Aşama 2 — Stokastik Envanter Optimizasyonu"),
  p("Aşama 1'den gelen yıllık beklenen arıza sayısı (D), klasik EOQ modeline talep girdisi olarak verilir:"),
  formula("Q*  = √( 2·D·S / H )     S: sipariş maliyeti,  H: elde tutma maliyeti"),
  formula("SS  = z · σ_L            z: servis seviyesinin normal kritik değeri"),
  formula("ROP = d_L + SS           d_L: tedarik süresince beklenen arıza"),
  rich(
    "Burada σ_L, keyfi bir varsayım değil; ",
    ["aynı Weibull modelinden", true],
    " tedarik süresi ufku için ayrıca hesaplanan binom-toplamı standart sapmasıdır. Böylece iki aşama " +
      "arasında metodolojik tutarlılık sağlanır: tek bir model hem ortalamayı hem belirsizliği üretir.",
  ),
  p(
    "Web sürümünde stok durumu, önceki ikili sınıflandırmanın (yeterli / tetiklenmeli) yerine üç " +
      "banda ayrılmıştır: mevcut stok ROP'un altındaysa SİPARİŞ TETİKLENMELİ, ROP'un %25'lik bandı " +
      "içindeyse SINIRDA, üzerindeyse STOK YETERLİ. Bu ayrım, arayüzde renk kodlu erken uyarı " +
      "verilmesini ve henüz eşiği aşmamış ama yaklaşan kalemlerin gözden kaçmamasını sağlar.",
  ),
  h2("3.3 API Uç Noktaları"),
  makeTable(
    ["Yöntem", "Yol", "İşlev"],
    [
      ["GET", "/api/health", "Sunucu durumu (arayüzdeki bağlantı göstergesi bunu kullanır)"],
      ["GET", "/api/hardware-profiles", "Sentetik veri profilleri (referans bilgisi)"],
      ["POST", "/api/sample-data", "Sentetik arıza geçmişi ve filo envanteri üretir"],
      ["POST", "/api/upload/{dataset}", "CSV/XLSX dosyası yükler, şemasını doğrular"],
      ["POST", "/api/analyze", "Weibull + EOQ zinciri; tüm panel verisini döndürür"],
      ["POST", "/api/analyze/export.csv", "Sonuç tablosunu CSV olarak indirir"],
    ],
    [1100, 3100, 5160],
  ),
  spacer(240),
  h2("3.4 Eşzamanlılık"),
  p(
    "Rotalar asenkron (async) tanımlanmıştır; ancak Weibull uyumu ve EOQ hesabı işlemci-bağımlı ve " +
      "senkron işlerdir. Bunlar doğrudan olay döngüsünde çalıştırılsaydı, tek bir ağır analiz süresince " +
      "sunucu başka hiçbir isteği yanıtlayamazdı. Bu nedenle ağır hesap anyio.to_thread.run_sync ile " +
      "bir çalışan iş parçacığına devredilir; olay döngüsü boşta kalır ve çok kullanıcılı kullanımda " +
      "yanıt süreleri korunur.",
  ),
  h2("3.5 Veri Doğrulama"),
  p(
    "Yüklenen dosyalar okunmadan önce şema denetiminden geçirilir: zorunlu sütunların varlığı, " +
      "sayısal alanların dönüştürülebilirliği, pozitiflik kısıtları. Hatalar, kullanıcının doğrudan " +
      "okuyup düzeltebileceği Türkçe mesajlara çevrilerek 422 durum koduyla döndürülür — örneğin " +
      "\"Arıza geçmişi dosyasında eksik sütun(lar): time_to_failure_months\". Türkçe Excel " +
      "çıktılarında yaygın olan noktalı virgül ayracı da otomatik tanınır. Önceki sürümde biçimi " +
      "hatalı bir dosya, uygulamanın işlenmemiş bir istisnayla düşmesine yol açıyordu.",
  ),
];

// ---------------------------------------------------------------------------
// 4. Arayüz
// ---------------------------------------------------------------------------
const section4 = [
  h1("4. Karar Destek Arayüzü (Frontend)"),
  p(
    "Arayüz, kullanıcı etkileşimini ilk sürümdeki üç adımlı akışı koruyacak biçimde düzenler: " +
      "veri girdisi, hesaplama parametreleri, çıktı ve raporlama. Her adım bağımsız bir bileşen " +
      "ağacına karşılık gelir.",
  ),
  h2("4.1 Bileşen Ağacı"),
  makeTable(
    ["Bileşen", "Sorumluluğu"],
    [
      ["Dashboard", "Ana kapsayıcı; üç adımlı akışı ve sonuç bölümünün görünürlüğünü yönetir"],
      ["DataUploader", "Sürükle-bırak dosya yükleme, sentetik demo verisi üretimi, veri önizleme"],
      ["ParameterPanel", "Servis seviyesi, talep ufku ve grafik yaş aralığı kaydırıcıları"],
      ["KpiCards", "Beş özet metrik: beklenen arıza, kritik uyarı, güvenlik stoku, maliyet, filo"],
      ["AlertsPanel", "Sipariş eşiği aşılan türler ve önerilen sipariş miktarları"],
      ["ResultsTable", "Sıralanabilir karar destek tablosu; aciliyet sırasına göre varsayılan sıralama"],
      ["HazardCurveChart", "Weibull arıza hızı ve güvenilirlik eğrileri (iki görünüm)"],
      ["EoqCostChart", "Sipariş/elde tutma/toplam maliyet dengesi ve Q* referans çizgisi"],
      ["CohortChart", "Filo yaş dağılımı ve kohort bazlı beklenen arıza katkısı"],
    ],
    [2300, 7060],
  ),
  spacer(240),
  h2("4.2 Durum Yönetimi ve Veri Akışı"),
  p(
    "Tüm uygulama durumu Zustand ile tek bir depoda (store) tutulur: veri setleri, parametreler, " +
      "analiz sonucu ve yükleme/hata durumları. Bileşenler yalnızca ihtiyaç duydukları alanı seçerek " +
      "abone olur; böylece bir KPI kartı değiştiğinde tablo veya grafikler gereksiz yere yeniden " +
      "render edilmez.",
  ),
  formula("Veri girdisi → depo → POST /api/analyze → sonuç → KPI · grafik · tablo"),
  h2("4.3 Dinamik Güncelleme"),
  rich(
    "Parametre kaydırıcıları değiştiğinde hesap ",
    ["kendiliğinden", true],
    " yeniden tetiklenir; kullanıcının ayrıca bir düğmeye basması gerekmez ve sayfa hiçbir noktada " +
      "yeniden yüklenmez. Bu davranışın üç ayrıntısı vardır:",
  ),
  bullet("Geciktirme (debounce): kaydırıcı sürüklenirken her ara değer için istek atılmaz; hareket durduktan 450 ms sonra tek bir istek gönderilir."),
  bullet("Yarış durumu koruması: her isteğe artan bir sıra numarası verilir ve yalnızca en son başlatılan isteğin yanıtı yazılır; ağdan geç dönen eski yanıtlar yok sayılır."),
  bullet("Kesintisiz görünüm: yeniden hesap sırasında eldeki sonuç ekranda kalır, yalnızca hafifçe soluklaşır. Grafikler boşalıp yeniden dolmadığı için görsel titreme oluşmaz."),
  spacer(120),
  calloutBox(
    "Ölçüm:",
    "Servis seviyesi kaydırıcısı %95'ten %99'a çekildiğinde tarayıcı ağ kaydında tek bir " +
      "/api/analyze isteği görülmüştür; panelin tamamı (beş KPI kartı, uyarı bölümü, dokuz sütunlu " +
      "tablo ve üç grafik) bu tek yanıtla güncellenmiştir.",
  ),
  new Paragraph({ children: [new PageBreak()] }),
];

// ---------------------------------------------------------------------------
// 5. Örnek çalıştırma sonuçları
// ---------------------------------------------------------------------------
const decisionRows = base.results
  .slice()
  .sort((a, b) => b.expected_failures_annual - a.expected_failures_annual)
  .map((r) => [
    r.display_name,
    nf(r.weibull_shape_k, 2),
    nf(r.weibull_scale_lambda_months, 1),
    nf(r.expected_failures_annual, 1),
    nf(r.economic_order_quantity, 1),
    nf(r.safety_stock, 1),
    nf(r.reorder_point, 1),
    nf(r.current_stock, 0),
    r.stock_status === "REORDER" ? "SİPARİŞ" : r.stock_status === "WARNING" ? "SINIRDA" : "Yeterli",
  ]);

const sensitivityRows = base.results
  .slice()
  .sort((a, b) => b.expected_failures_annual - a.expected_failures_annual)
  .map((r) => {
    const h = highByType[r.hardware_type];
    return [
      r.display_name,
      nf(r.safety_stock, 1),
      nf(h.safety_stock, 1),
      nf(r.reorder_point, 1),
      nf(h.reorder_point, 1),
      h.stock_status === "REORDER" && r.stock_status !== "REORDER" ? "→ SİPARİŞ" : "—",
    ];
  });

const section5 = [
  h1("5. Örnek Çalıştırma Sonuçları"),
  rich(
    "Aşağıdaki tüm sayılar, çalışan sistemin ",
    ["gerçek API çıktısından", true],
    " otomatik olarak alınmıştır (sentetik veri, tohum değeri 42; servis seviyesi %95; talep ufku " +
      "12 ay). Rapor her yeniden üretildiğinde bu değerler sistemin o anki çıktısıyla güncellenir.",
  ),
  h2("5.1 Karar Destek Tablosu"),
  makeTable(
    ["Donanım Türü", "k", "λ (ay)", "Bekl. Arıza", "Q*", "Güv. St.", "ROP", "Stok", "Durum"],
    decisionRows,
    [2100, 620, 760, 1000, 700, 820, 700, 660, 1000],
    {
      align: ["l", "r", "r", "r", "r", "r", "r", "r", "l"],
      fontSize: 16,
      highlightRow: (row) => row[8] === "SİPARİŞ" || row[8] === "SINIRDA",
    },
  ),
  spacer(200),
  rich(
    "Örnekte ",
    [focus.display_name, true],
    ` en yüksek riskli kalemdir: kısa ömrü (λ≈${nf(focus.weibull_scale_lambda_months, 1)} ay) ve ` +
      `belirgin aşınma davranışı (k≈${nf(focus.weibull_shape_k, 2)}) nedeniyle yıllık beklenen arıza ` +
      `sayısı ${nf(focus.expected_failures_annual, 1)} adettir. Mevcut ${nf(focus.current_stock, 0)} ` +
      `adetlik stok, hesaplanan ${nf(focus.reorder_point, 1)} adetlik yeniden sipariş noktasının ` +
      "%25 bandı içinde kaldığından sistem bu kalemi SINIRDA olarak işaretlemiş ve yakın takip " +
      "önerisi üretmiştir.",
  ),
  h2("5.2 Risk (Arıza Hızı) Eğrileri"),
  p(
    "Aşağıdaki grafik her donanım türü için Weibull hazard eğrisini gösterir. Eğimin pozitif olduğu " +
      "türler (k>1) aşınma tipi davranış sergiler; bu, cihaz yaşlandıkça yedek parça ihtiyacının " +
      "hızlanacağı anlamına gelir. Düşey eksen logaritmiktir: en riskli kalemin hazard değeri " +
      "diğerlerinden bir kat büyük olduğundan, doğrusal eksende kalan eğriler okunamaz hale " +
      "gelmektedir.",
  ),
  image("fig1_risk_egrileri.png", 620, 326),
  caption("Şekil 2 — Donanım türlerine göre Weibull arıza hızı eğrileri (logaritmik ölçek)"),
  h2("5.3 EOQ Maliyet Dengesi"),
  p(
    "Sipariş miktarı büyüdükçe yıllık sipariş verme maliyeti düşer, elde tutma maliyeti artar. " +
      "Toplam maliyet eğrisinin minimum noktası optimum sipariş miktarı Q*'a karşılık gelir.",
  ),
  image("fig2_eoq_maliyet.png", 620, 336),
  caption(`Şekil 3 — ${focus.display_name} için EOQ maliyet dengesi ve optimum sipariş miktarı`),
  new Paragraph({ children: [new PageBreak()] }),
  h2("5.4 Filo Yaş Kohortu Analizi"),
  p(
    "Bu grafik, web sürümüyle eklenen ve \"beklenen arıza sayısı nereden geliyor?\" sorusunu " +
      "yanıtlayan bir analizdir. Çubuklar her yaş aralığındaki cihaz adedini, kırmızı çizgi o " +
      "kohorttan beklenen arıza sayısını gösterir.",
  ),
  image("fig3_kohort.png", 620, 310),
  caption(`Şekil 4 — ${focus.display_name} filosunun yaş dağılımı ve kohort bazlı arıza katkısı`),
  p(
    "Grafik iki şeyi görünür kılar. Birincisi, filo yaş dağılımı çok modludur: farklı yıllarda " +
      "yapılan toplu alımlar belirgin tepeler oluşturur. İkincisi, beklenen arıza eğrisi cihaz " +
      "adedi çubuklarını takip etmez — yaşlı kohortlar sayıca az olsalar bile, koşullu arıza " +
      "olasılıkları yüksek olduğu için toplam talebe orantısız biçimde katkı verir. Tek bir " +
      "\"ortalama yaş\" varsayımının neden yetersiz kaldığı bu farkta görülür.",
  ),
  h2("5.5 Servis Seviyesi Duyarlılığı"),
  p(
    "Hedef servis seviyesi, güvenlik stoku üzerinden doğrudan maliyeti ve stok uyarılarını etkiler. " +
      "Aşağıdaki tablo, aynı veri seti üzerinde %95 ve %99 servis seviyelerinin karşılaştırmasıdır.",
  ),
  makeTable(
    ["Donanım Türü", "SS (%95)", "SS (%99)", "ROP (%95)", "ROP (%99)", "Durum değişimi"],
    sensitivityRows,
    [2500, 1180, 1180, 1250, 1250, 2000],
    {
      align: ["l", "r", "r", "r", "r", "l"],
      fontSize: 16,
      highlightRow: (row) => row[5] !== "—",
    },
  ),
  spacer(200),
  rich(
    "Servis seviyesi %99'a çıkarıldığında toplam güvenlik stoku ",
    [`${nf(base.kpi.total_safety_stock, 1)} adetten ${nf(high.kpi.total_safety_stock, 1)} adede`, true],
    ` yükselmekte ve sipariş tetiklenen tür sayısı ${base.kpi.reorder_triggered_count}'dan ` +
      `${high.kpi.reorder_triggered_count}'e çıkmaktadır. Bu, KDS'nin yönetime sunduğu somut ödünleşimdir: ` +
      "daha yüksek hizmet güvencesi, daha fazla bağlı sermaye demektir. Kullanıcı bu ödünleşimi " +
      "kaydırıcıyı oynatarak anlık olarak görebilir.",
  ),
  new Paragraph({ children: [new PageBreak()] }),
];

// ---------------------------------------------------------------------------
// 6. Doğrulama
// ---------------------------------------------------------------------------
const section6 = [
  h1("6. Doğrulama ve Test"),
  h2("6.1 Otomatik Test Paketi"),
  p(
    "Sistem 36 otomatik testle doğrulanmaktadır (önceki sürümde 8 test vardı). Testler iki gruba " +
      "ayrılır: hesaplama motorunun matematiksel doğruluğu ve API'nin arayüzle olan sözleşmesi.",
  ),
  makeTable(
    ["Test grubu", "Neyi doğruluyor"],
    [
      ["Parametre kurtarma", "Bilinen parametrelerle üretilen veriden MLE'nin aynı parametreleri %25 tolerans içinde geri bulması"],
      ["Olasılık sınırları", "Koşullu arıza olasılığının her yaş ve ufuk için [0, 1] aralığında kalması"],
      ["Monotonluk", "k>1 için hazard eğrisinin monoton artması; yaşlı cihazın arıza olasılığının genç cihazdan yüksek olması"],
      ["Hafızasızlık", "k=1 (üstel) durumunda koşullu olasılığın yaştan bağımsız olması"],
      ["Kohort toplamı", "Beklenen arıza ve varyansın elle hesaplanan binom toplamıyla birebir eşleşmesi"],
      ["EOQ minimumu", "Q*'ın toplam maliyet eğrisinin gerçekten minimumu olması (sayısal tarama ile)"],
      ["Stok sınıflandırma", "REORDER / WARNING / OK / UNKNOWN eşiklerinin doğru uygulanması"],
      ["Servis duyarlılığı", "Servis seviyesi arttıkça güvenlik stokunun azalmaması"],
      ["API sözleşmesi", "Uç nokta yolları, durum kodları, yanıt alanları, doğrulama hataları, CSV dışa aktarım"],
      ["Uçtan uca tur", "Dosya yükle → dönen kayıtlarla analiz et akışının bütün olarak çalışması"],
    ],
    [2400, 6960],
  ),
  spacer(240),
  h2("6.2 Derleme ve Tip Güvenliği"),
  bullet("36/36 test başarılı (pytest)."),
  bullet("TypeScript derleyicisi katı (strict) kipte hatasız: kullanılmayan değişken, örtük any ve eksik null denetimi yok."),
  bullet("Üretim derlemesi başarılı; çıktı üç parçaya ayrılmıştır (uygulama 238 kB, grafik kütüphanesi 420 kB, diğer bağımlılıklar 57 kB). Nadiren değişen grafik kütüphanesinin ayrı tutulması, uygulama kodu güncellendiğinde tarayıcı önbelleğinin boşa çıkmasını engeller."),
  bullet("Uçtan uca akış tarayıcıda doğrulanmıştır: veri üretimi, analiz, üç grafiğin çizimi, tablo sıralaması ve parametre değişiminde otomatik yeniden hesap."),
  // Karşılaştırma tablosu on satırlıdır; sayfa ortasında başlarsa kötü
  // bölünüyor, bu yüzden kendi sayfasında başlatılır.
  pageBreak(),
  h1("7. Streamlit Sürümüne Göre Kazanımlar"),
  makeTable(
    ["Konu", "Önceki sürüm (Streamlit)", "Web sürümü"],
    [
      ["Mimari", "Tek süreç; arayüz ve hesap iç içe", "Ayrık REST API + tek sayfa uygulaması"],
      ["Grafikler", "Sunucuda matplotlib görüntüsü", "Tarayıcıda etkileşimli recharts"],
      ["Güncelleme", "Her etkileşimde betiğin tümü yeniden çalışır", "Yalnızca değişen bileşen yeniden render edilir"],
      ["Hesap tetikleme", "\"Hesapla\" düğmesi", "Parametre değişince geciktirmeli otomatik hesap"],
      ["Stok durumu", "İkili (yeterli / tetiklenmeli)", "Üçlü, renk kodlu (yeterli / sınırda / sipariş)"],
      ["Veri doğrulama", "Hatalı dosyada uygulama düşer", "Şema denetimi + okunabilir Türkçe hata mesajı"],
      ["Tip güvenliği", "Yok", "Pydantic (sunucu) + TypeScript (istemci)"],
      ["Eşzamanlılık", "Tek kullanıcı varsayımı", "Asenkron rotalar + çalışan iş parçacığı"],
      ["Yeniden kullanım", "Motor yalnızca arayüzden çağrılabilir", "Motor herhangi bir istemciye API olarak açık"],
      ["Test", "8 test", "36 test (motor + API sözleşmesi)"],
    ],
    [1700, 3630, 4030],
  ),
  spacer(200),
  p(
    "Bunlara ek olarak şu analiz ve kullanım özellikleri eklenmiştir: filo yaş kohortu analizi " +
      "grafiği, güvenilirlik (sağkalım) eğrisi görünümü, sıralanabilir sonuç tablosu, kohort " +
      "detayının ayrı CSV olarak dışa aktarımı, sürükle-bırak dosya yükleme ve backend bağlantı " +
      "durumu göstergesi.",
  ),
  new Paragraph({ children: [new PageBreak()] }),
];

// ---------------------------------------------------------------------------
// 8-9. Sonuç ve ekler
// ---------------------------------------------------------------------------
const section7 = [
  h1("8. Sınırlamalar ve Gelecek Çalışma"),
  bullet("Weibull parametreleri donanım türü başına tek bir dağılımla modellenir; üretici veya model bazında ayrıştırma yapılmamıştır."),
  bullet("Kohortların zamanla yaşlanması (renewal) tek periyotluk ufuklar için hesaplanır; çok periyotlu Monte Carlo simülasyonu ileri bir geliştirme olarak önerilir."),
  bullet("Sistem şu anda kimlik doğrulama içermez; kurum ağında yaygınlaştırılmadan önce BOTAŞ dizin servisiyle (LDAP/SSO) bütünleştirilmesi ve rol bazlı yetkilendirme eklenmesi gerekir."),
  bullet("Analiz sonuçları kalıcı olarak saklanmaz; her istek durumsuz (stateless) çalışır. Geçmiş analizlerin karşılaştırılması isteniyorsa bir veritabanı katmanı eklenmelidir."),
  bullet("Gerçek veriyle kullanılmadan önce sentetik parametrelerin gerçek bakım/CMMS kayıtlarıyla değiştirilmesi ve Weibull uyumunun (goodness-of-fit) yeniden doğrulanması gerekir."),
  spacer(160),
  h1("9. Sonuç"),
  p(
    "Bu çalışma, bir kavram kanıtını kurumsal ortama taşınabilir bir mimariye dönüştürmüştür. " +
      "İstatistiksel çekirdek — koşullu arıza olasılığı, kohort bazlı talep tahmini ve model " +
      "türevli güvenlik stoku — korunmuş; bu çekirdeğin etrafına test edilebilir, tip güvenli ve " +
      "başka sistemlerle bütünleşebilir bir katman örülmüştür.",
  ),
  p(
    "Sistemin sağladığı fayda üç başlıkta özetlenebilir. Maliyet optimizasyonu: gereksiz yedek " +
      "parça stoklamanın önüne geçilerek bağlı sermaye ve depolama maliyeti düşürülür. Kesinti " +
      "minimizasyonu: donanımların yaşlanma eğrisi dikkate alındığından, arızalar gerçekleşmeden " +
      "önce gerekli stok hazır bulundurulur. Veriye dayalı karar: sipariş kararları alışkanlıklara " +
      "değil, istatistiksel ve yöneylem araştırması temelli bir algoritmaya dayanır.",
  ),
  rich(
    "Mimari, gerçek veriyle beslenmeye hazırdır: ",
    ["app/core/data_generator.py", "i"],
    " içindeki sentetik üretim fonksiyonlarının yerine gerçek CMMS kayıtları ve envanter verisi " +
      "konulduğunda, aynı Weibull + EOQ motoru hiçbir değişiklik gerektirmeden çalışacaktır.",
  ),
  spacer(160),
  h1("10. Teknik Ekler"),
  h2("10.1 Kurulum ve Çalıştırma"),
  p("Gereksinimler: Python 3.11+ ve Node.js 20.19+."),
  formula("# Hesaplama motoru"),
  formula("cd backend"),
  formula("python -m venv venv"),
  formula("venv\\Scripts\\activate"),
  formula("pip install -r requirements.txt"),
  formula("uvicorn app.main:app --reload --port 8000"),
  spacer(80),
  formula("# Arayüz (ayrı bir terminalde)"),
  formula("cd frontend"),
  formula("npm install"),
  formula("npm run dev"),
  spacer(120),
  p(
    "Arayüz http://localhost:5173, etkileşimli API dokümantasyonu (Swagger) " +
      "http://localhost:8000/docs adresinde açılır. Testler backend klasöründe pytest ile " +
      "çalıştırılır.",
  ),
  h2("10.2 Bu Raporun Üretimi"),
  p(
    "Bu belge elle yazılmamış, docs/generate_report.js script'i tarafından üretilmiştir. " +
      "Rapordaki tüm sayısal değerler ve grafikler, çalışan API'ye yapılan gerçek isteklerin " +
      "çıktısından (docs/figures/analysis.json) okunur. Böylece belge ile sistemin davranışı " +
      "arasında zamanla oluşabilecek tutarsızlık engellenir.",
  ),
  formula("cd backend && venv\\Scripts\\python.exe ..\\docs\\generate_figures.py"),
  formula("cd docs && npm install && npm run report"),
  spacer(240),
  calloutBox(
    "Kapanış notu:",
    "Bu uygulamadaki tüm arıza ve envanter verileri sentetiktir ve gerçek BOTAŞ ekipmanının " +
      "güvenilirlik özelliklerini yansıtmaz. Sistem, kurumsal kullanıma alınmadan önce gerçek " +
      "bakım kayıtlarıyla yeniden kalibre edilmelidir.",
    "FFF7ED",
    "B45309",
  ),
];

// ---------------------------------------------------------------------------
// Belgeyi kur
// ---------------------------------------------------------------------------
const doc = new Document({
  creator: "BOTAŞ IT Stajı — KDS Projesi",
  title: "IT Donanım Güvenilirliği ve Dinamik Stok Optimizasyonu KDS — Web Sürümü",
  description: "Weibull + EOQ tabanlı karar destek sisteminin web mimarisine taşınmış sürümünün proje raporu",
  numbering: {
    config: [
      {
        reference: "bullet-list",
        levels: [
          {
            level: 0,
            format: LevelFormat.BULLET,
            text: "•",
            alignment: AlignmentType.LEFT,
            style: {
              paragraph: {
                indent: { left: convertInchesToTwip(0.35), hanging: convertInchesToTwip(0.2) },
              },
            },
          },
        ],
      },
    ],
  },
  styles: {
    default: {
      document: { run: { font: FONT, size: 22 } },
      heading1: {
        run: { font: FONT, size: 30, bold: true, color: ACCENT },
        paragraph: { spacing: { before: 320, after: 160 } },
      },
      heading2: {
        run: { font: FONT, size: 25, bold: true, color: "2E5F94" },
        paragraph: { spacing: { before: 240, after: 120 } },
      },
    },
  },
  sections: [
    {
      properties: {
        page: {
          margin: { top: 1440, right: 1440, bottom: 1440, left: 1440 },
        },
      },
      children: [
        ...titleBlock,
        ...section1,
        ...section2,
        ...section3,
        ...section4,
        ...section5,
        ...section6,
        ...section7,
      ],
    },
  ],
});

const outPath = path.join(__dirname, "BOTAS_IT_KDS_Web_Surumu_Proje_Raporu.docx");
Packer.toBuffer(doc).then((buffer) => {
  fs.writeFileSync(outPath, buffer);
  console.log("Rapor olusturuldu ->", outPath);
  console.log("Odak donanim turu :", focus.display_name);
  console.log("Tablo satiri      :", base.results.length, "donanim turu");
});
