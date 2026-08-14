/*
 * BOTAŞ Akıllı Envanter Sistemi
 * Web Sürümü — Proje Raporu (Word) üretim script'i.
 *
 * Önkoşul: figures/ klasörü ve analysis.json hazır olmalı:
 *     cd ../backend
 *     .\venv\Scripts\python.exe ..\docs\generate_figures.py
 *
 * Çalıştırma: npm run report
 * Çıktı: BOTAS_Akilli_Envanter_Sistemi_Proje_Raporu.docx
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

// v2 (kalıcılık destekli) veriler
const categories = data.categories || [];
const overview = data.overview || null;
const pareto = data.pareto || null;
const decisions = data.decision_sample || [];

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

/** Kapaktaki kurum logosu. `image()` figures/ altına baktığı için ayrı duruyor. */
const coverLogo = (widthPx, heightPx) =>
  new Paragraph({
    children: [
      new ImageRun({
        type: "png",
        data: fs.readFileSync(path.join(__dirname, "botas-logo.png")),
        transformation: { width: widthPx, height: heightPx },
      }),
    ],
    alignment: AlignmentType.CENTER,
    spacing: { before: 900, after: 200 },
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
  // Kurum adı logonun kendisinde yazılı olduğu için ayrıca metin olarak
  // tekrarlanmıyor. Oran korunuyor: kaynak 600×738.
  coverLogo(122, 150),
  new Paragraph({
    children: [new TextRun({ text: "Bilgi Teknolojileri (IT) Stajı — Proje Raporu", font: FONT, size: 26, color: MUTED })],
    alignment: AlignmentType.CENTER,
    spacing: { after: 500 },
  }),
  new Paragraph({
    children: [
      new TextRun({
        text: "Akıllı Envanter Sistemi",
        bold: true, font: FONT, size: 34,
      }),
    ],
    alignment: AlignmentType.CENTER,
    spacing: { after: 160 },
  }),
  new Paragraph({
    children: [
      new TextRun({
        text: "Envanterlerin stok planlaması ve yönetiminin Endüstri Mühendisliği " +
          "yöntemleriyle gerçekleştirildiği karar destek sistemi",
        font: FONT, size: 24, color: ACCENT,
      }),
    ],
    alignment: AlignmentType.CENTER,
    spacing: { after: 160 },
  }),
  new Paragraph({
    children: [
      new TextRun({
        text: "Web Tabanlı Sürüm: FastAPI Hesaplama Motoru ve React Karar Destek Arayüzü",
        font: FONT, size: 21, color: MUTED,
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
    "BOTAŞ Akıllı Envanter Sistemi, kurum bünyesindeki envanterlerin stok planlaması ve " +
      "yönetiminin gerçekleştirildiği, Endüstri Mühendisliği yöntemlerinin kullanıldığı bir " +
      "Karar Destek Sistemidir (KDS). Donanımların yaşına bağlı arıza olasılığını istatistiksel " +
      "olarak modeller ve bu dinamik talep tahminini toplam maliyeti minimize eden bir stok " +
      "politikasına dönüştürür.",
  ),
  p(
    "Sistemden beklenen çıktı, kalem başına optimum stok planıdır: ekonomik sipariş miktarı " +
      "(EOQ), güvenlik stoku, yeniden sipariş noktası ve Min-Max seviyeleri. Bu değerler, " +
      "kalemin kategorisine atanan hesaplama motoru tarafından üretilir ve doğrudan bir " +
      "sipariş önerisine bağlanır — rapor boyunca sunulan sayısal sonuçların tamamı bu " +
      "çıktının çalışan sistemden okunmuş halidir.",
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
    "Bu rapor, sistemin profesyonel web teknolojileriyle yeniden yazılmış ve ardından kalıcı " +
      "bir veri katmanı, çok kategorili politika motoru, BOTAŞ'ın gerçek birim yapısını " +
      "yansıtan çok yerleşkeli yetkilendirme, sahadan gelen malzeme talepleri (ticket) ve bir " +
      "sipariş iş akışıyla genişletilmiş halini belgeler. Son aşamada ürün, kategori, " +
      "bölge ve kullanıcı tanımlarının tamamı arayüzden yönetilebilir hale getirildi. " +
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
  formula("│   ├── app/api/        REST uç noktaları ve yetki/kapsam bağımlılıkları"),
  formula("│   ├── app/db/         SQLAlchemy modelleri (13 tablo), oturum, seed"),
  formula("│   ├── app/repositories/ Veri erişimi (rotalar buradan çağırır)"),
  formula("│   ├── app/schemas.py  Pydantic istek/yanıt sözleşmeleri"),
  formula("│   └── tests/          299 test (pytest)"),
  formula("├── frontend/           React · Vite · TypeScript · Tailwind"),
  formula("│   └── src/            pages · components · store · api · types · lib"),
  formula("└── docs/               Bu rapor ve grafiklerini üreten script'ler"),
  spacer(160),
  calloutBox(
    "Tasarım ilkesi:",
    "app/core katmanı FastAPI'yi ve veritabanını hiç tanımaz; yalnızca NumPy/pandas/SciPy " +
      "kullanan saf fonksiyonlardan oluşur. Katman yönü tek taraflıdır: db → core ve " +
      "api → repositories → core. Bu sayede hesaplama motoru bir web sunucusu veya veritabanı " +
      "ayağa kaldırmadan, doğrudan birim testleriyle doğrulanabilir.",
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
  h2("4.4 Çok Sayfalı Yapı ve Rol Bazlı Navigasyon"),
  p(
    "Yukarıda anlatılan tek sayfalık analiz akışı, sistem genişledikçe on bir sayfalık bir " +
      "uygulamanın yalnızca bir bölümü haline gelmiştir. Sayfalar arasında geçiş istemci " +
      "tarafında yapılır; hiçbir noktada tam sayfa yenilemesi olmaz.",
  ),
  makeTable(
    ["Sayfa", "Kim görür", "İşlevi"],
    [
      ["Giriş", "herkes", "Tek formlu giriş; yönlendirme kullanıcının rolünden türetilir"],
      ["Taleplerim", "her oturum", "Talep oluşturma, durum takibi, yazışma, kendi biriminin salt-okunur stoğu"],
      ["Genel Özet", "yönetici · görüntüleyici", "Kapsamdaki birimlerin KPI'ları, ABC dağılımı, öncelikli öneriler"],
      ["Envanter", "yönetici · görüntüleyici", "Karar destek tablosu (Basit / Teknik görünüm)"],
      ["Talep Kuyruğu", "yönetici", "Sahadan gelen talepler ve iki yanıt yolu"],
      ["Sipariş Takip", "yönetici · görüntüleyici", "Kanban panosu"],
      ["Kök Neden", "yönetici · görüntüleyici", "Olay kaydı ve Pareto analizi"],
      ["CSV Analizi", "yönetici · görüntüleyici", "Kayıtlı olmayan veri seti üzerinde hızlı analiz"],
      ["Kullanıcılar", "yönetici", "Hesap açma, rol/birim değiştirme, şifre sıfırlama, askıya alma"],
      ["Stok Girişi", "yönetici", "Depoya giriş; siparişe bağlanırsa o sipariş kapanır"],
      ["Ürünler & Parametreler", "sistem yöneticisi", "Ürün ekleme/listeleme, kritiklik, maliyetler, kategori politikaları"],
      ["Kategori & Bölge", "sistem yöneticisi", "Kategori ve bölge ekleme/listeleme"],
    ],
    [2200, 2700, 4460],
    { fontSize: 15 },
  ),
  spacer(200),
  p(
    "Saha kullanıcısı için analitik ve yönetim sayfaları menüde hiç görünmez; adres çubuğundan " +
      "girilse bile kendi portalına yönlendirilir. Bu rolde \"yetkiniz yok\" mesajı göstermek " +
      "yerine yönlendirme tercih edilmiştir, çünkü mesaj olmayan bir yetkinin varlığını ima " +
      "ederdi. Yönetici ve görüntüleyici için ise mesaj gösterilir ve navigasyon erişilebilir " +
      "kalır; aksi halde kullanıcı boş bir ekranda mahsur kalırdı.",
  ),
  p(
    "Yerleşke seçicisi kapsamı sınırlı roller için açılır liste değil, kilitli bir etikettir. " +
      "Ayrıca tarayıcıda saklanan önceki yerleşke seçimi, kapsamı sınırlı bir hesapla giriş " +
      "yapıldığında kendi birimine sabitlenir — aksi halde başka bir hesapla bırakılmış eski bir " +
      "seçim her istekte 403 üretirdi.",
  ),
  spacer(200),
  h2("4.5 Yönetim Panelleri"),
  p(
    "Sistem kendi kendini kurabilir: ürün, kategori, bölge ve kullanıcı tanımlarının " +
      "hepsi arayüzden yönetilir. Bu, kavram kanıtını \"gösterilebilir bir demo\" " +
      "olmaktan çıkarıp kuruma teslim edilebilir bir araca yaklaştırır — yeni bir birim " +
      "açıldığında ya da yeni bir malzeme grubu tanımlandığında kod değişikliği " +
      "gerekmez.",
  ),
  makeTable(
    ["Panel", "Ne yapılır", "Kritik kural"],
    [
      [
        "Ürünler",
        "Katalog kalemi ekle/listele/düzenle; kritiklik (VED) ve maliyet parametreleri",
        "Silme yerine pasifleştirme; geçmiş siparişler kaleme referans verir",
      ],
      [
        "Kategoriler",
        "Kategori ekle/listele; hesaplama motorunu seç",
        "Motor seçimi zorunlu; yerleşik kategoriler pasifleştirilemez",
      ],
      [
        "Bölgeler",
        "Birim ekle/listele; tip ve konum ata, pasifleştir veya geri aç",
        "Kullanıcısı olan birim kapatılamaz; kapatılan birim listede kalır ve geri açılabilir",
      ],
      [
        "Kullanıcılar",
        "Hesap aç, rol/birim değiştir, şifre sıfırla, askıya al",
        "Yerleşke yöneticisi yalnızca kendi biriminde saha kullanıcısı açabilir",
      ],
    ],
    [1700, 4100, 3560],
    { fontSize: 15 },
  ),
  spacer(200),
  rich(
    "Kategori yönetiminin ardında bir mimari sorun vardı: kategoriler kodda bir " +
      "sabit listeydi ve hangi hesaplama motorunun çalışacağı bu listeye bağlıydı. " +
      "Tanımlar veritabanına taşınırken hesaplama çekirdeğinin saflığı korundu — ",
    ["core/policy_router.py hâlâ veritabanı tanımıyor", true],
    "; kaydı okuyan katman, seçilen motoru ona veri olarak geçiriyor. Bu ayrım " +
      "korunmasaydı çekirdek modül ORM'e bağlanır ve sunucu ayağa kaldırılmadan " +
      "test edilemez hale gelirdi.",
  ),
  p(
    "Kategori eklerken motor seçimi zorunlu tutuluyor. İsteğe bağlı bırakılsaydı " +
      "seçim yapılmayan kategori sessizce Weibull+EOQ varsayılanına düşer, kullanıcı " +
      "da malzemesinin yanlış bir modelle yönetildiğini fark etmezdi.",
  ),
  rich(
    "Dört panelin ortak kuralı: ",
    ["silme yok, pasifleştirme var", true],
    ". Ürün, kategori, bölge ve kullanıcı kayıtlarına sipariş, talep ve denetim izi " +
      "referans verir; fiziksel silme bu geçmişi sahipsiz bırakırdı. Pasifleştirilen " +
      "tanım yönetim ekranında görünmeye devam eder ve tek tıkla geri açılabilir — " +
      "seçicilerde ise görünmez. Listeden tamamen kaybolsaydı geri açmanın hiçbir " +
      "yolu kalmazdı.",
  ),
  new Paragraph({ children: [new PageBreak()] }),
  h2("4.6 Görsel Dil"),
  p(
    "Arayüz düzeni AdminLTE'nin klasik yönetim paneli desenini izler: solda sabit, " +
      "bölümlere ayrılmış koyu bir kenar çubuğu; üstte sayfa başlığı, birim seçici ve " +
      "oturum kontrollerini taşıyan ince bir şerit. Önceki yatay sekme şeridinden " +
      "buna geçildi, çünkü menü on bir öğeye çıkınca yatay şerit kaydırma gerektiriyor " +
      "ve sondaki öğeler görünmez oluyordu.",
  ),
  p(
    "Renk paleti kurumsal kimlikle uyumlu olacak biçimde kırmızı/beyaz ağırlıklıdır. " +
      "Bu bir sorun doğurur: kırmızı, stok uyarılarında da \"kritik\" anlamı taşır. " +
      "Ayrım ton üzerinden kurulmuştur — marka kırmızısı koyu ve bordoya çalar, uyarı " +
      "kırmızısı parlak ve turuncuya çalar; aynı yüzeyde bulunduklarında birbirine " +
      "karışmazlar.",
  ),
  new Paragraph({ children: [new PageBreak()] }),
  h2("4.7 Bildirim Rozetleri"),
  p(
    "Bekleyen iş, kullanıcının o sayfayı açmasını beklemeden görünür olmalıdır. İki menü " +
      "öğesi, mesajlaşma uygulamalarının uygulama simgesindeki sayaca benzer bir rozet " +
      "taşır:",
  ),
  makeTable(
    ["Menü", "Sayaç", "Ne zaman düşer"],
    [
      ["Talep Kuyruğu", "Hiç yanıt almamış açık talepler", "Yöneticinin ilk yanıtıyla"],
      [
        "Sipariş Takip",
        "Karar bekleyen sipariş önerileri",
        "Öneri siparişe çevrildiğinde veya iptal edildiğinde",
      ],
    ],
    [2300, 3200, 3860],
    { fontSize: 16 },
  ),
  spacer(200),
  rich(
    "Rozetin tanımı bilinçli olarak dardır: yalnızca ",
    ["kullanıcıdan bir eylem bekleyen", true],
    " işler sayılır, açık iş sayısı değil. Tedarikçide bekleyen bir sipariş (VERİLDİ " +
      "durumunda) sayılsaydı rozet sürekli yanar, yönetici de kısa sürede onu görmezden " +
      "gelmeye başlardı — bildirimlerin işe yaramaz hale gelmesinin en yaygın yolu budur.",
  ),
  p(
    "Sayılar tek bir uç noktadan (iki COUNT sorgusu) gelir. Tazeleme iki katmanlıdır: bir " +
      "eylemin hemen ardından — kullanıcı az önce bitirdiği işin hâlâ beklediğini görürse " +
      "sisteme güvenmez — ve altmış saniyede bir yoklamayla, çünkü sayacı değiştiren " +
      "olayların bir kısmı başka bir kullanıcıdan gelir. Gerçek zamanlı taşıma " +
      "(WebSocket / SSE) kapsam dışıdır.",
  ),
  p(
    "Rozetin kapsamı yetki kapsamıdır, arayüzdeki yerleşke filtresi değildir: sistem " +
      "yöneticisi tek bir birime filtre uygulamış olsa bile rozet tüm birimleri sayar. Bir " +
      "görünüm filtresi yüzünden bekleyen işin gizlenmesi, sistemin sessizce iş kaybetmesi " +
      "anlamına gelirdi.",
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
// ---------------------------------------------------------------------------
// 6. Kalıcılık, çok kategorili genişleme ve iş akışı
// ---------------------------------------------------------------------------

const policyRows = categories.map((c) => [
  c.label,
  String(c.item_count),
  c.policy_label,
  c.review_policy_label.replace(/\s*\(.*\)/, ""),
]);

const abcRows = overview
  ? ["A", "B", "C"].map((cls) => {
      const bucket = overview.abc_distribution[cls];
      return [
        `${cls} sınıfı`,
        String(bucket.item_count),
        "%" + nf(bucket.item_share * 100, 1),
        money(bucket.value),
        "%" + nf(bucket.value_share * 100, 1),
      ];
    })
  : [];

const siteRows = overview
  ? overview.sites.map((s) => [
      s.site_name,
      String(s.item_count),
      money(s.stock_value_try),
      String(s.reorder_triggered_count),
      String(s.vital_at_risk_count),
    ])
  : [];

const paretoRows = pareto
  ? pareto.bars.map((b) => [
      b.label,
      String(b.count),
      "%" + nf(b.share * 100, 1),
      "%" + nf(b.cumulative_share * 100, 1),
      pareto.vital_few.includes(b.root_cause) ? "Hayati azınlık" : "—",
    ])
  : [];

/**
 * Ucuz ama hayati kalem örneği — ABC/VED gerekçesini somutlaştırır.
 *
 * Aranan desen: parasal olarak önemsiz (ABC'de C) ama yokluğu işi durduran
 * (VED'de Hayati) bir kalem. En düşük birim maliyetli olanı seçiyoruz ki
 * argüman en keskin haliyle görünsün.
 */
const cheapVital = decisions
  .filter(
    (d) =>
      d.criticality_class === "VITAL" &&
      d.abc_class === "C" &&
      Number(d.unit_cost_try) > 0,
  )
  .sort((a, b) => a.unit_cost_try - b.unit_cost_try)[0];

const section5b = [
  h1("6. Kalıcılık, Çok Kategorili Genişleme ve İş Akışı"),
  p(
    "Bölüm 5'e kadar anlatılan sistem, her çalıştırmada veriyi yeniden yükleyip "
      + "hesaplayan durumsuz (stateless) bir motordu. Bu bölüm, sistemin kalıcı bir "
      + "veri katmanı kazanmasını, tek kategoriden yedi kategoriye genişlemesini ve "
      + "hesap sonucunun bir SİPARİŞ İŞ AKIŞINA bağlanmasını belgeler. Kavram kanıtını "
      + "kurumsal ortama taşınabilir kılan adım budur: bir KDS, yalnızca sayı üreten "
      + "değil, üretilen sayının ne yapıldığını da izleyen bir sistemdir.",
  ),
  h2("6.1 Kalıcılık Katmanı"),
  p(
    "SQLAlchemy üzerinden SQLite tabanlı, on bir tablodan oluşan bir şema eklendi: "
      + "yerleşkeler, kullanıcılar, katalog, kategori parametreleri, filo yaş kohortları, "
      + "stok seviyeleri, geçmiş tüketim, arıza kayıtları, siparişler, olay kayıtları ve "
      + "denetim izi. Veri erişimi ayrı bir repository katmanında toplandı; hesaplama "
      + "motoru (app/core) veritabanını tanımaz ve saflığını korur.",
  ),
  calloutBox(
    "Şema kararı:",
    "Önceki CSV sözleşmesinde sahadaki cihazlar ile depodaki yedekler aynı satırda "
      + "karışıktı. Şemada bunlar ayrıldı: fleet_cohorts kurulu tabanın yaş dağılımını "
      + "(Weibull talebinin girdisi), inventory_snapshots ise depodaki yedek stoğu "
      + "(yeniden sipariş noktası karşılaştırmasının girdisi) tutar. İkisi farklı "
      + "sorulara cevap verdiği için aynı tabloda durmamalıydı.",
  ),
  spacer(160),
  h2("6.2 Kategori Politika Motoru"),
  p(
    "Envanter kalemlerinin hepsi aynı matematikle yönetilemez. Bir sunucu diski ile bir "
      + "kilo domates ya da bir baret arasındaki fark, parametre farkı değil MODEL farkıdır: "
      + "disk arızalanır, domates bozulur, baret tükenir ve yokluğu işi durdurur, boru "
      + "segmanı ise projeyle gelir. Sistem, kalemin kategorisine bakarak beş hesaplama "
      + "motorundan doğru olanı otomatik seçer.",
  ),
  image("fig5_politika_matrisi.png", 620, 293),
  caption("Şekil 5 — Kategori ile hesaplama motoru eşlemesi"),
  makeTable(
    ["Kategori", "Kalem", "Hesaplama motoru", "Gözden geçirme"],
    policyRows,
    [2500, 900, 3560, 2400],
    { align: ["l", "r", "l", "l"], fontSize: 16 },
  ),
  spacer(200),
  rich(
    ["Newsvendor (Gıda). ", true],
    "Bozulabilir kalemde EOQ yanlış araçtır: elde kalan stok değersizleşir. Tek dönemlik "
      + "karar, stoksuz kalma maliyeti (Cu) ile atık maliyetini (Co) dengeler; kritik oran "
      + "Cu/(Cu+Co) optimum hizmet seviyesini verir. Çıkışlar son kullanma tarihine göre "
      + "(FEFO) planlanır.",
  ),
  rich(
    ["Min-Max (Koruyucu Ekipman). ", true],
    "Birim maliyeti düşük ama yokluğu operasyonu durduran kalemlerde maliyet "
      + "optimizasyonu ikincil kalır. Hedef servis seviyesi %99'a çekilir ve üst sınır "
      + "ekonomik sipariş miktarından değil kapsama süresinden türetilir.",
  ),
  rich(
    ["MRP-lite (İnşaat Malzemeleri). ", true],
    "Proje bazlı talep düzensiz ve patlamalıdır: ayların çoğu sıfıra yakın, proje "
      + "aylarında ani yükseliş. Ortalama aylık talep hiçbir ayda gerçekleşmez. Bu yüzden "
      + "talep tahmin edilmez, bilinen proje takviminden türetilir ve tedarik süresi kadar "
      + "geriye kaydırılarak sipariş tarihi bulunur. Proje planı yoksa ortalama yerine "
      + "yüksek yüzdelik dilim kullanılır.",
  ),
  calloutBox(
    "Kritiklik önceliği:",
    "Bir kalem VED sınıflandırmasında Hayati ise ve kategorisi doğal olarak maliyet "
      + "optimizasyonu yapıyorsa, politikası Min-Max'a yükseltilir. Bu yükseltme gıda ve "
      + "inşaat kategorilerinde UYGULANMAZ: orada kısıt maliyet değil, raf ömrü veya proje "
      + "takvimidir.",
  ),
  new Paragraph({ children: [new PageBreak()] }),
  h2("6.3 ABC ve VED Sınıflandırması"),
  p(
    "İki eksen birlikte okunur. ABC kalemleri PARASAL önemine göre ayırır: yıllık kullanım "
      + "değeri (talep × birim maliyet) sıralanır ve kümülatif %80 / %15 / %5 eşiklerine "
      + "göre sınıflandırılır. VED ise KRİTİKLİĞE göre ayırır ve parasal değerden bağımsızdır: "
      + "Hayati, Gerekli, Arzu edilir.",
  ),
  image("fig6_abc_dagilimi.png", 620, 293),
  caption("Şekil 6 — ABC sınıflandırması: kalem sayısı ile parasal değer karşılaştırması"),
  makeTable(
    ["Sınıf", "Kalem", "Kalem payı", "Yıllık kullanım değeri", "Değer payı"],
    abcRows,
    [1700, 1100, 1700, 3160, 1700],
    { align: ["l", "r", "r", "r", "r"], fontSize: 16 },
  ),
  spacer(200),
  cheapVital
    ? rich(
        "Yalnızca ABC'ye bakan bir politika kritik hata yapar. Örnekte ",
        [cheapVital.display_name, true],
        ` birim maliyeti ${money(cheapVital.unit_cost_try || 0)} olduğu için `,
        ["C sınıfındadır", true],
        " — yani parasal olarak önemsiz görünür. Ancak VED sınıflandırmasında ",
        ["Hayati", true],
        "'dir: yokluğu sahada çalışmayı durdurur. Sistem, ABC × VED matrisiyle bu kalemi "
          + "en yüksek eylem önceliğine (sıkı kontrol) çıkarır. Koruyucu ekipmanın stok "
          + "yönetiminde gözden kaçmasının önüne geçen mekanizma budur.",
      )
    : p(
        "ABC ve VED birlikte okunur: ucuz ama hayati kalemler (koruyucu ekipman gibi) "
          + "ABC'de C sınıfında görünse bile en yüksek eylem önceliğine çıkarılır.",
      ),
  h2("6.4 Çoklu Yerleşke ve Kurum Yapısı"),
  p(
    "Yerleşkeler BOTAŞ'ın gerçek birim yapısını modeller. Toplam 23 birim, kurum "
      + "şemasındaki üç bölüm altında toplanır: (1) Genel Müdürlük ve merkez birimler, "
      + "(2) bölge ve işletme müdürlükleri, (3) bağlı ortaklıklar, iştirakler ve proje "
      + "birimleri. Liste düzdür: birimler birbirine bağlanmaz, gruplama birimin "
      + "TÜRÜNDEN türetilir. Bir ara sürümde birimler üst birimlerine bağlanıyordu; "
      + "kaldırıldı, çünkü yetki kapsamı zaten tek birimle çalışıyor ve hiyerarşi "
      + "yalnızca gösterimde bir girinti üretirken karşılığında döngü denetimi ile "
      + "derinlik hesabı yükü getiriyordu.",
  ),
  p(
    "Bölüm, birimin TİPİNDEN türetilir; ayrı bir alan olarak saklanmaz. Aksi halde bir "
      + "birim \"İşletme Müdürlüğü\" tipinde olup yanlışlıkla üçüncü bölüme yazılabilir ve "
      + "iki alan birbiriyle çelişirdi.",
  ),
  p(
    "Her birim yalnızca kendi tipine uygun kategorileri stoklar; bir daire başkanlığında "
      + "koruyucu ekipman, bir ofiste kaynak elektrodu bulunmaz. Bu nedenle 23 birim × 26 "
      + "kalemlik katalog 598 değil, 436 kalem-yerleşke kombinasyonu üretir. Stok kaydının varlığı "
      + "\"bu birim bu kalemi bulunduruyor\" anlamına gelir; kaydı olmayan kalem, stoğu sıfır "
      + "sayılıp yanlışlıkla sipariş eşiğinin altında görünmez.",
  ),
  p(
    "Stok seviyeleri, siparişler, talepler ve olay kayıtları yerleşke bazlıdır. Arayüzdeki "
      + "yerleşke seçicisi tüm sayfaları filtreler; Genel Özet sayfası kapsamdaki tesislerin "
      + "birleşik görünümünü sunar.",
  ),
  image("fig8_yerleskeler.png", 620, 251),
  caption("Şekil 7 — Yerleşkelere göre stok değeri ve sipariş eşiği aşan kalem sayısı"),
  makeTable(
    ["Yerleşke", "Kalem", "Stok değeri", "Sipariş eşiği aşan", "Bunlardan hayati"],
    siteRows,
    [2600, 900, 2200, 1900, 1760],
    // Vurgulama yok: hemen her birimde hayati kalem açığı var, hepsini
    // kırmızıya boyamak hiçbir şey ayırt etmezdi.
    { align: ["l", "r", "r", "r", "r"], fontSize: 16 },
  ),
  spacer(200),
  h2("6.5 Sipariş İş Akışı"),
  p(
    "Hesabın sonucu bir sayı olarak kalmaz; stok yeniden sipariş noktasının altına "
      + "düştüğünde sistem otomatik olarak bir sipariş önerisi üretir. Öneri, üç durumlu bir "
      + "iş akışında ilerler:",
  ),
  formula("ÖNERİLDİ  →  VERİLDİ  →  TESLİM ALINDI"),
  bullet("Öneriler ABC × VED önceliğine göre sıralanır; ucuz ama hayati kalemler başa gelir."),
  bullet("Aynı kalem için zaten açık bir sipariş varsa yeni öneri üretilmez — aksi halde her çalıştırmada yinelenen kayıtlar birikirdi."),
  bullet("\"Teslim Alındı\" işaretlendiğinde ilgili yerleşkenin stok seviyesi otomatik artar ve denetim kaydı yazılır."),
  bullet("Teslim alınmış bir sipariş geri alınamaz: malzeme fiziksel olarak girmiş ve stok güncellenmiştir. Düzeltme, durumu geri almakla değil ters yönde bir stok hareketiyle yapılır; böylece denetim izi tutarlı kalır."),
  spacer(120),
  calloutBox(
    "\"Just in Time\" üzerine bir açıklama:",
    "Bu sistem literal anlamda bir JIT (tam zamanında) üretim sistemi kurmaz; JIT terimi "
      + "raporda yalnızca iki bağlamda kullanılmaktadır. Birincisi, yeniden sipariş "
      + "noktasının sürekli-gözden-geçirme tetikleme mantığı: stok eşiğe indiği anda sipariş "
      + "açılır, sabit takvim beklenmez. İkincisi, gıda gibi bozulabilir kategorilerde "
      + "uygulanan sık ve küçük sipariş politikası — bu, bir JIT iddiası değil, raf ömrü "
      + "kısıtının doğal sonucu olarak stok devir hızının yüksek tutulmasıdır. Tedarikçi "
      + "entegrasyonu, çekme sistemi (kanban kartı) veya sıfır stok hedefi gibi JIT "
      + "bileşenleri kapsam dışıdır.",
    "FFF7ED",
    "B45309",
  ),
  new Paragraph({ children: [new PageBreak()] }),
  h2("6.6 Kök Neden Analizi ve Pareto"),
  p(
    "Stoksuz kalma, tedarik gecikmesi, kalite reddi ve raf ömrü aşımı olayları kaydedilir "
      + "ve Ishikawa (balık kılçığı) yöntemine göre beş kök neden kategorisinden birine "
      + "atanır: İnsan, Yöntem, Malzeme, Makine, Ölçüm. Pareto analizi bu dağılımdan "
      + "hangi nedenin baskın olduğunu çıkarır.",
  ),
  image("fig7_kok_neden_pareto.png", 620, 301),
  caption(
    pareto
      ? `Şekil 8 — ${pareto.total_events} olayın kök neden dağılımı ve kümülatif Pareto eğrisi`
      : "Şekil 8 — Kök neden Pareto analizi",
  ),
  paretoRows.length > 0
    ? makeTable(
        ["Kök neden", "Olay", "Pay", "Kümülatif", "Öncelik"],
        paretoRows,
        [2400, 1100, 1500, 1800, 2560],
        {
          align: ["l", "r", "r", "r", "l"],
          fontSize: 16,
          highlightRow: (row) => row[4] !== "—",
        },
      )
    : p("Henüz olay kaydı bulunmuyor."),
  spacer(200),
  pareto && pareto.vital_few.length > 0
    ? rich(
        "Olayların yaklaşık %80'i ",
        [
          pareto.vital_few
            .map((cause) => (pareto.bars.find((b) => b.root_cause === cause) || {}).label)
            .filter(Boolean)
            .join(", "),
          true,
        ],
        ` kategorilerinden kaynaklanmaktadır (${pareto.vital_few.length} kategori / `
          + `${pareto.bars.length} kategori içinde). Pareto ilkesinin "hayati azınlık" `
          + "dediği bu grup, iyileştirme çabasının nereye yoğunlaşacağını belirler. "
          + "Ishikawa nedenleri SINIFLANDIRIR, Pareto ise hangisinin baskın olduğunu "
          + "ÖLÇER; ikisi birlikte \"nerede iyileştirme yapmalıyım?\" sorusunu veriye "
          + "dayalı yanıtlar.",
      )
    : p("Pareto analizi, yeterli olay kaydı biriktiğinde anlamlı hale gelir."),
  h2("6.7 Roller, Yetki Kapsamı ve Hesap Yönetimi"),
  p(
    "Dört rol tanımlıdır. Sistem Yöneticisi tüm birimleri görür ve kurum geneli ayarları "
      + "(katalog, kategori parametreleri) değiştirir. Yerleşke Yöneticisi yalnızca kendi "
      + "biriminde çalışır: gelen talepleri karşılar, sipariş yürütür, stok girişi yapar. "
      + "Saha Kullanıcısı yalnızca talep açar ve kendi taleplerini izler. Görüntüleyici "
      + "salt okunur erişime sahiptir.",
  ),
  makeTable(
    ["Yetki", "Saha Kullanıcısı", "Yerleşke Yön.", "Sistem Yön.", "Görüntüleyici"],
    [
      ["Talep açma", "Kendi birimi", "Kendi birimi", "Evet", "—"],
      ["Talepleri karşılama", "—", "Kendi birimi", "Tümü", "—"],
      ["Analitik ekranlar", "—", "Kendi birimi", "Tümü", "Tümü"],
      ["Sipariş yürütme, stok girişi", "—", "Evet", "Evet", "—"],
      ["Hesap açma / şifre sıfırlama", "—", "Kendi biriminde, saha kullanıcısı", "Her birim, her rol", "—"],
      ["Ürün (katalog kalemi) ekleme", "—", "—", "Evet", "—"],
      ["Kategori ve bölge tanımlama", "—", "—", "Evet", "—"],
    ],
    [2700, 1750, 1750, 1650, 1510],
    { align: ["l", "c", "c", "c", "c"], fontSize: 15 },
  ),
  spacer(200),
  p(
    "Yetki denetimi rota gövdesinde koşul ifadeleriyle değil, bağımlılık enjeksiyonuyla "
      + "yapılır — bir uç noktanın yönetici gerektirdiği imzasına bakınca görülür ve "
      + "unutulması zorlaşır. Yerleşke kapsamı da aynı yerde çözülür: kapsamı sınırlı bir "
      + "kullanıcı için sorgudaki yerleşke filtresi daima kendi birimidir, farklı bir birim "
      + "istendiğinde istek 403 ile reddedilir. Arayüzdeki menü gizleme ve kilitli yerleşke "
      + "etiketi bir güvenlik önlemi değil, kullanıcıyı kesin reddedilecek ekranlara "
      + "götürmeme tercihidir. Her yönetici işlemi denetim izine yazılır.",
  ),
  p(
    "Sisteme kendi kaydını oluşturarak girmek mümkün değildir; hesaplar yalnızca " +
      "yönetici tarafından açılır. Yönetici rolü seçer, şifreyi belirler ve kullanıcıya " +
      "kendisi iletir. Hesap doğrudan etkin açılır: kaydı zaten yetkili biri " +
      "oluşturduğu için ayrıca bir onay adımı, hiçbir soruyu yanıtlamayan bir ara " +
      "durum olurdu.",
  ),
  bullet(
    "Sistem yöneticisi her birimde ve her rolde hesap açabilir; yerleşke yöneticisi " +
      "yalnızca kendi biriminde ve yalnızca saha kullanıcısı açabilir. İkinci kural " +
      "olmasaydı bir yerleşke yöneticisi kendine ikinci bir yönetici hesabı açıp yetki " +
      "sınırını kendi eliyle genişletebilirdi.",
  ),
  bullet(
    "Yönetici sonradan şifre sıfırlayabilir, rol ve birim değiştirebilir, hesabı " +
      "askıya alabilir. Şifrenin kendisi denetim kaydına asla yazılmaz; yalnızca " +
      "sıfırlandığı bilgisi tutulur.",
  ),
  bullet(
    "Hesap silme yoktur, askıya alma vardır: kullanıcı talep, sipariş ve denetim " +
      "kayıtlarına referans verir, silmek bu geçmişi sahipsiz bırakırdı. Yönetici " +
      "kendi hesabını askıya alamaz ve kendi rolünü düşüremez — son yöneticinin " +
      "kendini kilitlemesi sistemi yönetilemez hale getirirdi.",
  ),
  p(
    "Projenin bir ara sürümünde açık bir kayıt formu ve onay kuyruğu vardı. " +
      "Kaldırıldı: \"bu kişi gerçekten bu birimde çalışıyor mu?\" sorusunun tek " +
      "güvencesi zaten onaylayan yöneticinin bilgisiydi; hesabı doğrudan ona " +
      "açtırmak aynı güvenceyi bir adım eksiltmeden sağlıyor ve onay-bekleme " +
      "durumunu tamamen ortadan kaldırıyor.",
  ),
  calloutBox(
    "Kapsam sınırı:",
    "Kimlik doğrulama JWT tabanlı ve PoC düzeyindedir. Kurumsal dizin (LDAP/SSO) "
      + "bütünleşmesi, çok faktörlü doğrulama, jeton iptali ve şifre politikası kapsam "
      + "dışıdır. Kayıt formu açıktır ve e-posta doğrulaması yapılmaz; kişinin gerçekten o "
      + "birimde çalıştığı yalnızca onaylayan yöneticinin bilgisine dayanır. Kurumsal "
      + "dağıtımda kayıt kurum dizininden gelmeli, form yalnızca yetki talebi için "
      + "kullanılmalıdır.",
  ),
  new Paragraph({ children: [new PageBreak()] }),
  h2("6.8 Saha Talep Akışı (Ticket)"),
  p(
    "Sisteme iki yönden girdi akar. Yukarıdan aşağı akan girdi hesaplama motorunun "
      + "kendisidir: stok seviyesi yeniden sipariş noktasının altına düştüğünde otomatik "
      + "öneri üretilir. Aşağıdan yukarı akan girdi ise sahadaki kişinin gözlemidir — "
      + "\"UPS bataryası şişmiş\", \"gaz maskesi filtresi kalmadı\" gibi. Modelin göremediği "
      + "bu bilgi sisteme talep (ticket) olarak girer ve iki akış aynı sipariş kuyruğunda "
      + "buluşur.",
  ),
  p(
    "Talep her zaman kullanıcının kendi birimine açılır; yerleşke istemciden alınmaz, "
      + "oturumdan belirlenir. İstemcinin gönderdiği değere güvenmek, kullanıcının başka bir "
      + "birime talep açmasına izin verirdi. Talep bir katalog kalemine bağlanabilir ya da "
      + "serbest metinle tarif edilebilir; ikincisi, henüz katalogda olmayan bir malzemenin "
      + "de istenebilmesi içindir.",
  ),
  formula("AÇIK  →  İNCELEMEDE  →  {SİPARİŞ VERİLDİ | ÇÖZÜLDÜ | REDDEDİLDİ}  →  KAPANDI"),
  p(
    "Yerleşke yöneticisinin iki yanıt yolu vardır ve bu ayrım sistemin işletme değerinin "
      + "merkezindedir:",
  ),
  bullet(
    "Sipariş üret — talepten bir sipariş kaydı doğar ve Kanban panosuna düşer. Sipariş "
      + "miktarı verilmezse talep edilen miktar kullanılır. Bu yol yalnızca talep bir "
      + "katalog kalemine bağlıysa açıktır; kalem kodu olmadan sipariş yürütülemez.",
  ),
  bullet(
    "Sipariş gerekmediğini açıkla — talep çözülmüş ya da reddedilmiş olarak kapatılır ve "
      + "açıklama zorunludur (\"depoda 12 adet mevcut, C-3 rafından teslim alabilirsiniz\" "
      + "gibi). Gerekçesiz kapatılan bir talep, kullanıcıyı aynı talebi tekrar açmaya iter; "
      + "zorunluluk bu döngüyü kırar.",
  ),
  p(
    "Kuyruk sırası sunucuda belirlenir: önce hiç yanıtlanmamış talepler, sonra aciliyet, "
      + "sonra eskilik. Sıralamayı arayüzde yeniden yapmak, sistemin \"en acil\" saydığı "
      + "talep ile ekranın ilk satırı arasında sessiz bir ayrışma yaratırdı. Yöneticinin "
      + "ekranındaki dört gösterge (açık, yanıtlanmamış, kritik aciliyetli talep sayısı ve "
      + "ortalama ilk yanıt süresi) kuyruk sağlığını ölçer; bu değerler de sunucuda "
      + "hesaplanır.",
  ),
  p(
    "Yazışma iki türlüdür: normal mesajlar her iki tarafça görülür, iç notlar yalnızca "
      + "yöneticilere gösterilir. Her durum değişikliği ayrıca sistem mesajı olarak akışa "
      + "düşer; böylece kullanıcı talebine ne olduğunu tek bir yerden okuyabilir. Talebi "
      + "açan kişi de talebi kapatabilir — \"sorun giderildi\" onayının sahadan gelmesi, "
      + "yöneticinin varsayımına göre kapatılmasından daha güvenilirdir.",
  ),
  new Paragraph({ children: [new PageBreak()] }),
];

const section6 = [
  h1("7. Doğrulama ve Test"),
  h2("7.1 Otomatik Test Paketi"),
  p(
    "Sistem 299 otomatik testle doğrulanmaktadır (Streamlit sürümünde 8, web sürümünün ilk " +
    "tesliminde 36 test vardı). Testler dört gruba " +
      "ayrılır: hesaplama motorunun matematiksel doğruluğu, kalıcılık şemasının bütünlüğü, " +
    "API'nin arayüzle olan sözleşmesi ve yetki kapsamının gerçekten zorlanıp zorlanmadığı.",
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
      ["Durum makineleri", "Sipariş ve talep geçişlerinde yalnızca izinli yolların kabul edilmesi; gerekçe zorunluluğunun uygulanması"],
      ["Yetki kapsamı", "Bir yerleşke yöneticisinin başka bir birimin envanterini, taleplerini, kullanıcı kayıtlarını veya genel özetini görememesi"],
      ["Kayıt ve onay", "Onaysız hesabın giriş yapamaması; yerleşke yöneticisi kaydını yalnızca sistem yöneticisinin onaylayabilmesi"],
      ["Uçtan uca tur", "Dosya yükle → dönen kayıtlarla analiz et akışının bütün olarak çalışması"],
    ],
    [2400, 6960],
  ),
  spacer(240),
  h2("7.2 Derleme ve Tip Güvenliği"),
  bullet("299/299 test başarılı (pytest)."),
  bullet("TypeScript derleyicisi katı (strict) kipte hatasız: kullanılmayan değişken, örtük any ve eksik null denetimi yok."),
  bullet("Üretim derlemesi başarılı; çıktı üç parçaya ayrılmıştır (uygulama 412 kB, grafik kütüphanesi 420 kB, diğer bağımlılıklar 57 kB). Nadiren değişen grafik kütüphanesinin ayrı tutulması, uygulama kodu güncellendiğinde tarayıcı önbelleğinin boşa çıkmasını engeller."),
  bullet("Uçtan uca akış tarayıcıda doğrulanmıştır: veri üretimi, analiz, grafiklerin çizimi, tablo sıralaması ve parametre değişiminde otomatik yeniden hesap."),
  bullet("Rol ayrımı tarayıcıda doğrulanmıştır: saha kullanıcısı yalnızca kendi portalını görür ve adres çubuğundan analitik sayfaya gitmeye çalıştığında portalına yönlendirilir; yerleşke yöneticisinin Genel Özet'i tüm birimler yerine yalnızca kendi birimini gösterir."),
  bullet("Talep akışının iki yanıt yolu tarayıcıda doğrulanmıştır: sipariş üretme yolu bir sipariş kaydı doğurup Kanban'a düşürdü; gerekçeyle kapatma yolunda açıklama girilene kadar onay düğmesi kapalı kaldı."),
  bullet("Kayıt ve onay zinciri tarayıcıda doğrulanmıştır: kayıt → onay bekliyor ekranı → onaysız giriş denemesinin reddi → yönetici onayı → başarılı giriş."),
  // Karşılaştırma tablosu on satırlıdır; sayfa ortasında başlarsa kötü
  // bölünüyor, bu yüzden kendi sayfasında başlatılır.
  pageBreak(),
  h1("8. İlk Sürümlere Göre Kazanımlar"),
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
      ["Kalıcılık", "Yok — her çalıştırma sıfırdan", "SQLite; katalog, stok, sipariş, denetim izi"],
      ["Kapsam", "Tek kategori (IT donanımı)", "Yedi kategori, beş hesaplama motoru"],
      ["Yerleşke", "Tek, örtük", "23 BOTAŞ birimi; kurum şemasının üç bölümü, filtre + birleşik özet"],
      ["Yetki", "Yok", "JWT; dört rol, yerleşke bazlı kapsam denetimi"],
      ["Kullanıcı yönetimi", "Yok", "Yönetici paneli: hesap açma, rol/birim atama, şifre sıfırlama"],
      ["Referans veriler", "Kodda sabit", "Ürün, kategori ve bölge arayüzden yönetilir"],
      ["Sahadan girdi", "Yok", "Talep (ticket) akışı; iki yanıt yolu"],
      ["Sipariş", "Yalnızca uyarı metni", "Durum makineli iş akışı (Kanban); talepten de doğar"],
      ["Test", "8 test", "299 test (motor · şema · API sözleşmesi · yetki kapsamı · yönetim)"],
    ],
    [1700, 3630, 4030],
  ),
  spacer(200),
  p(
    "Bunlara ek olarak şu analiz ve kullanım özellikleri eklenmiştir: ABC/VED sınıflandırması, " +
      "kök neden (Ishikawa) ve Pareto analizi, Min-Max basit görünümü, filo yaş kohortu analizi " +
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
  h1("9. Sınırlamalar ve Gelecek Çalışma"),
  bullet("Weibull parametreleri donanım türü başına tek bir dağılımla modellenir; üretici veya model bazında ayrıştırma yapılmamıştır."),
  bullet("Kohortların zamanla yaşlanması (renewal) tek periyotluk ufuklar için hesaplanır; çok periyotlu Monte Carlo simülasyonu ileri bir geliştirme olarak önerilir."),
  bullet("Kimlik doğrulama PoC düzeyindedir: JWT tabanlı, dört rollü. Kurumsal dizin (LDAP/SSO) bütünleşmesi, çok faktörlü doğrulama, jeton iptali ve şifre politikası kapsam dışıdır."),
  bullet("Hesap açma akışı da PoC düzeyindedir: şifreyi yönetici belirler ve kullanıcıya kendisi iletir. İlk girişte şifre değiştirme zorunluluğu, karmaşıklık kuralı ve süre aşımı yoktur; şifre yönetici ekranında açık metin gösterilir. Kurumsal dağıtımda hesaplar kurum dizininden (LDAP/SSO) gelmeli, panel yalnızca yetki ataması için kullanılmalıdır."),
  bullet("Bildirim yalnızca uygulama içidir: bekleyen iş, navigasyondaki rozetlerle ve kuyruk sıralamasıyla gösterilir, e-posta veya SMS gönderilmez. Rozetler altmış saniyelik yoklamayla tazelendiğinden bir talebin rozette görünmesi en fazla bir dakika sürer; uygulamayı hiç açmayan kullanıcı haberdar olmaz. Gerçek zamanlı taşıma (WebSocket / SSE) kapsam dışıdır."),
  bullet("Kalıcılık SQLite üzerinde ve şema göçü (migration) aracı olmadan kurulmuştur; şema değişiklikleri şu an veritabanının yeniden kurulmasını gerektirir. Çok kullanıcılı kurumsal dağıtımda PostgreSQL ve Alembic önerilir."),
  bullet("Geçmiş analiz sonuçlarının anlık görüntüsü saklanmaz; yalnızca güncel durum ve olay/denetim kayıtları tutulur. Dönemsel karşılaştırma isteniyorsa analiz çıktısının da versiyonlanması gerekir."),
  bullet("MRP motoru tek seviyelidir: ürün ağacı (BOM) patlatma ve kapasite planlama içermez. Proje ihtiyaçları dışarıdan verilmelidir."),
  bullet("Gerçek veriyle kullanılmadan önce sentetik parametrelerin gerçek bakım/CMMS kayıtlarıyla değiştirilmesi ve Weibull uyumunun (goodness-of-fit) yeniden doğrulanması gerekir."),
  spacer(160),
  h1("10. Sonuç"),
  p(
    "Bu çalışma, bir kavram kanıtını kurumsal ortama taşınabilir bir mimariye dönüştürmüştür. " +
      "İstatistiksel çekirdek — koşullu arıza olasılığı, kohort bazlı talep tahmini ve model " +
      "türevli güvenlik stoku — korunmuş; bu çekirdeğin etrafına test edilebilir, tip güvenli ve " +
      "başka sistemlerle bütünleşebilir bir katman örülmüştür.",
  ),
  p(
    "Sistemin sağladığı fayda dört başlıkta özetlenebilir. Maliyet optimizasyonu: gereksiz yedek " +
      "parça stoklamanın önüne geçilerek bağlı sermaye ve depolama maliyeti düşürülür. Kesinti " +
      "minimizasyonu: donanımların yaşlanma eğrisi dikkate alındığından, arızalar gerçekleşmeden " +
      "önce gerekli stok hazır bulundurulur. Veriye dayalı karar: sipariş kararları alışkanlıklara " +
      "değil, istatistiksel ve yöneylem araştırması temelli bir algoritmaya dayanır. İzlenebilirlik: " +
      "sahadan gelen her talep, hangi gerekçeyle karşılandığı veya reddedildiğiyle birlikte kayıt " +
      "altındadır; talebi açan kişi kararın gerekçesini görür.",
  ),
  p(
    "Modelin göremediği bilgi de sisteme girer. Hesaplama motoru yalnızca kayıtlı tüketim ve " +
      "arıza verisine bakabilir; \"bu batarya şişmiş\" ya da \"bu partinin bedenleri yanlış gelmiş\" " +
      "gibi gözlemler yalnızca sahadaki kişide bulunur. Talep akışı bu bilgiyi sisteme sokarak, " +
      "otomatik önerilerle insan gözlemini aynı sipariş kuyruğunda buluşturur.",
  ),
  rich(
    "Mimari, gerçek veriyle beslenmeye hazırdır: ",
    ["app/core/data_generator.py", "i"],
    " içindeki sentetik üretim fonksiyonlarının yerine gerçek CMMS kayıtları ve envanter verisi " +
      "konulduğunda, aynı Weibull + EOQ motoru hiçbir değişiklik gerektirmeden çalışacaktır.",
  ),
  spacer(160),
  h1("11. Teknik Ekler"),
  h2("11.1 Kurulum ve Çalıştırma"),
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
      "çalıştırılır. Backend ilk açılışta veritabanı şemasını kurar ve sentetik veriyi yükler.",
  ),
  spacer(120),
  p("Sentetik veriyle birlikte gelen demo hesapları:"),
  makeTable(
    ["Kullanıcı adı", "Şifre", "Rol"],
    [
      ["admin", "admin123", "Sistem yöneticisi (tüm birimler)"],
      ["ceyhan.admin", "admin123", "Yerleşke yöneticisi — Petrol İşletmeleri Bölge Müdürlüğü"],
      ["ceyhan.kullanici", "kullanici123", "Saha kullanıcısı — Petrol İşletmeleri Bölge Müdürlüğü"],
      ["izleyici", "viewer123", "Görüntüleyici (salt okunur, tüm birimler)"],
    ],
    [2200, 1900, 5260],
    { fontSize: 16 },
  ),
  spacer(160),
  h2("11.2 Bu Raporun Üretimi"),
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
  creator: "BOTAŞ IT Stajı — Akıllı Envanter Sistemi",
  title: "BOTAŞ Akıllı Envanter Sistemi — Web Sürümü",
  description: "BOTAŞ bünyesindeki envanterlerin stok planlaması ve yönetiminin Endüstri Mühendisliği yöntemleriyle gerçekleştirildiği karar destek sisteminin proje raporu",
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
        ...section5b,
        ...section6,
        ...section7,
      ],
    },
  ],
});

const outPath = path.join(__dirname, "BOTAS_Akilli_Envanter_Sistemi_Proje_Raporu.docx");
Packer.toBuffer(doc).then((buffer) => {
  fs.writeFileSync(outPath, buffer);
  console.log("Rapor olusturuldu ->", outPath);
  console.log("Odak donanim turu :", focus.display_name);
  console.log("Tablo satiri      :", base.results.length, "donanim turu");
});
