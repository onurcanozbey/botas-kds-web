r"""
Rapor Grafiklerini Üretir
==========================

Grafikleri ÇALIŞAN API'den alınan gerçek analiz sonucuyla çizer; rapordaki
şekiller ile arayüzün gösterdiği sayılar böylece aynı kaynaktan gelir.

Kullanım (backend ayakta olmalı):
    cd botas-kds-web/backend
    .\venv\Scripts\python.exe ..\docs\generate_figures.py

Çıktı: docs/figures/*.png ve analysis.json

Not: matplotlib yalnızca RAPOR ÜRETİMİ için gereklidir; çalışma zamanı
uygulamasının bağımlılığı değildir (backend/requirements.txt'te yer almaz),
çünkü web sürümünde grafikler tarayıcıda recharts ile çizilir.
"""

from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

API = "http://127.0.0.1:8000/api"
OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "figures")

ADMIN_USER = "admin"
ADMIN_PASSWORD = "admin123"

# Arayüzdeki (frontend/src/index.css) seri paletiyle birebir aynı renkler.
SERIES = ["#b3151d", "#1f4e9c", "#178a72", "#e0761b", "#6b4fc4", "#8a7413"]
BRAND = "#b3151d"
BRAND_LIGHT = "#f6c2c6"
CRITICAL = "#ef4444"
CAUTION = "#f59e0b"
HEALTHY = "#22c55e"
INK = "#334155"
GRID = "#e2e8f0"

plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "font.size": 9,
        "axes.edgecolor": "#cbd5e1",
        "axes.labelcolor": INK,
        "text.color": INK,
        "xtick.color": INK,
        "ytick.color": INK,
        "figure.dpi": 160,
    }
)

_token: str | None = None


def _request(path: str, payload: dict | None = None, form: bool = False) -> dict:
    headers: dict[str, str] = {}
    body = None
    if form and payload is not None:
        body = urllib.parse.urlencode(payload).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    elif payload is not None:
        body = json.dumps(payload).encode()
        headers["Content-Type"] = "application/json"
    if _token:
        headers["Authorization"] = f"Bearer {_token}"

    request = urllib.request.Request(f"{API}{path}", data=body, headers=headers)
    with urllib.request.urlopen(request) as response:
        return json.load(response)


def login() -> None:
    """v2 uç noktaları kimlik doğrulama gerektirir."""
    global _token
    result = _request(
        "/auth/token", {"username": ADMIN_USER, "password": ADMIN_PASSWORD}, form=True
    )
    _token = result["access_token"]


def post(path: str, payload: dict) -> dict:
    return _request(path, payload)


def get(path: str) -> dict:
    return _request(path)


def style_axes(ax) -> None:
    ax.grid(alpha=0.5, color=GRID, linewidth=0.7)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)


def save(fig, name: str) -> None:
    fig.tight_layout()
    fig.savefig(os.path.join(OUT_DIR, name), bbox_inches="tight")
    plt.close(fig)


# ---------------------------------------------------------------------------
# Şekil 1 - Weibull risk (arıza hızı) eğrileri
# ---------------------------------------------------------------------------

def figure_hazard(analysis: dict) -> None:
    fig, ax = plt.subplots(figsize=(7.2, 3.9))

    for index, curve in enumerate(analysis["hazard_curves"]):
        ages = [p["age_months"] for p in curve["points"]]
        hazards = [p["hazard_rate"] for p in curve["points"]]
        ax.plot(
            ages,
            hazards,
            color=SERIES[index % len(SERIES)],
            linewidth=1.9,
            label=f"{curve['display_name']}  (k={curve['weibull_shape_k']:.2f})",
        )

    ax.set_xlabel("Cihaz Yaşı (ay)")
    ax.set_ylabel("Anlık Arıza Hızı  h(t)   [log ölçek]")
    ax.set_xlim(0, 120)
    # UPS bataryasının hazard'ı diğerlerinden bir kat büyük olduğundan, doğrusal
    # eksende kalan beş eğri okunamaz hale geliyor. Logaritmik eksen hepsinin
    # eğimini (yani k'nın etkisini) aynı grafikte karşılaştırılabilir kılar.
    ax.set_yscale("log")
    ax.legend(fontsize=7.5, frameon=False, loc="lower right", ncol=2)
    style_axes(ax)
    save(fig, "fig1_risk_egrileri.png")


# ---------------------------------------------------------------------------
# Şekil 2 - EOQ maliyet dengesi
# ---------------------------------------------------------------------------

def figure_eoq(analysis: dict, hardware_type: str) -> None:
    curve = next(c for c in analysis["eoq_curves"] if c["hardware_type"] == hardware_type)
    points = curve["points"]

    q = [p["order_quantity"] for p in points]
    total = [p["total_cost"] for p in points]

    fig, ax = plt.subplots(figsize=(7.2, 3.9))
    ax.plot(q, [p["ordering_cost"] for p in points], color=SERIES[1], linewidth=1.5,
            linestyle="--", label="Sipariş Maliyeti")
    ax.plot(q, [p["holding_cost"] for p in points], color=SERIES[2], linewidth=1.5,
            linestyle="--", label="Elde Tutma Maliyeti")
    ax.plot(q, total, color=BRAND, linewidth=2.4, label="Toplam Maliyet")

    q_star = curve["economic_order_quantity"]
    ax.axvline(q_star, color=CRITICAL, linestyle=":", linewidth=1.6)
    ax.annotate(
        f"Q* = {q_star:.1f} adet",
        xy=(q_star, max(total) * 0.92),
        xytext=(8, 0), textcoords="offset points",
        color=CRITICAL, fontsize=8.5, fontweight="bold",
    )

    ax.set_xlabel("Sipariş Miktarı  Q  (adet)")
    ax.set_ylabel("Yıllık Maliyet (TL)")
    ax.set_title(curve["display_name"], fontsize=9.5, fontweight="bold", pad=8)
    ax.set_ylim(bottom=0)
    ax.legend(fontsize=8, frameon=False)
    style_axes(ax)
    save(fig, "fig2_eoq_maliyet.png")


# ---------------------------------------------------------------------------
# Şekil 3 - Filo yaş kohortu analizi
# ---------------------------------------------------------------------------

def figure_cohort(analysis: dict, hardware_type: str) -> None:
    rows = [r for r in analysis["cohort_detail"] if r["hardware_type"] == hardware_type]
    display = next(
        r["display_name"] for r in analysis["results"] if r["hardware_type"] == hardware_type
    )

    buckets: dict[int, dict[str, float]] = {}
    for row in rows:
        start = (row["device_age_months"] // 3) * 3
        bucket = buckets.setdefault(start, {"quantity": 0.0, "expected": 0.0})
        bucket["quantity"] += row["quantity"]
        bucket["expected"] += row["expected_failures"]

    starts = sorted(buckets)
    labels = [f"{s}-{s + 2}" for s in starts]

    fig, ax = plt.subplots(figsize=(7.2, 3.6))
    ax.bar(labels, [buckets[s]["quantity"] for s in starts],
           color=BRAND_LIGHT, label="Cihaz adedi", zorder=2)
    ax.set_xlabel("Cihaz Yaşı Aralığı (ay)")
    ax.set_ylabel("Cihaz adedi")
    ax.tick_params(axis="x", labelrotation=90, labelsize=6.5)
    style_axes(ax)

    ax2 = ax.twinx()
    ax2.plot(labels, [buckets[s]["expected"] for s in starts],
             color=CRITICAL, linewidth=2.0, label="Beklenen arıza", zorder=3)
    ax2.set_ylabel("Beklenen arıza (adet/yıl)")
    ax2.set_ylim(bottom=0)
    ax2.grid(False)
    for side in ("top", "left"):
        ax2.spines[side].set_visible(False)

    handles = ax.get_legend_handles_labels()[0] + ax2.get_legend_handles_labels()[0]
    names = ax.get_legend_handles_labels()[1] + ax2.get_legend_handles_labels()[1]
    ax.legend(handles, names, fontsize=8, frameon=False, loc="upper right")
    ax.set_title(f"{display} — filo yaş dağılımı ve kohort bazlı beklenen arıza",
                 fontsize=9.5, fontweight="bold", pad=8)
    save(fig, "fig3_kohort.png")


# ---------------------------------------------------------------------------
# Şekil 4 - Sistem mimarisi (kalıcılık ve yetki katmanlarıyla)
# ---------------------------------------------------------------------------

def figure_architecture() -> None:
    fig, ax = plt.subplots(figsize=(7.4, 3.9))
    ax.set_xlim(0, 100)
    # İçerik y=9 ile y=56 arasında; eksen sınırını buna oturtmazsak altta
    # geniş bir boşluk kalıyor (axis kapalı olduğu için tight_layout kırpmıyor).
    ax.set_ylim(8, 57)
    ax.axis("off")

    def box(x, y, w, h, text, face, edge, bold=False, size=7.6, color="#1e293b"):
        ax.add_patch(
            FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.55,rounding_size=1.3",
                           facecolor=face, edgecolor=edge, linewidth=1.1)
        )
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center",
                fontsize=size, color=color, fontweight="bold" if bold else "normal")

    def arrow(x1, y1, x2, y2, color=BRAND, dashed=False):
        ax.add_patch(
            FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=10,
                            color=color, linewidth=1.1,
                            linestyle="--" if dashed else "-", shrinkA=2, shrinkB=2)
        )

    # --- İstemci ---
    ax.text(15, 55, "TARAYICI", fontsize=8.5, fontweight="bold", color=BRAND, ha="center")
    ax.text(15, 52.4, "React · TypeScript · Zustand", fontsize=6.6, color="#64748b", ha="center")
    box(2, 43, 26, 6.5, "Giriş  ·  Rol korumalı rotalar", "#fdf2f3", BRAND_LIGHT)
    box(2, 33.5, 26, 7.5, "7 sayfa: Genel Özet · Envanter\nSipariş Kanban · Kök Neden · Yönetim",
        "#fdf2f3", BRAND_LIGHT)
    box(2, 24, 26, 6.5, "Zustand global durum\n(yerleşke filtresi)", "#fdf2f3", BRAND_LIGHT, bold=True)
    box(2, 14.5, 26, 6.5, "recharts grafikleri", "#fdf2f3", BRAND_LIGHT)

    # --- Sunucu ---
    ax.text(68, 55, "SUNUCU", fontsize=8.5, fontweight="bold", color=BRAND, ha="center")
    ax.text(68, 52.4, "Python · FastAPI · SciPy · SQLAlchemy", fontsize=6.6,
            color="#64748b", ha="center")
    box(38, 43, 60, 6.5, "REST API  ·  JWT kimlik  ·  Pydantic doğrulama", "#f1f5f9", "#cbd5e1")
    box(38, 33.5, 60, 7.5, "app/repositories — veri erişimi\n(katalog · stok · sipariş · olay · denetim)",
        "#f1f5f9", "#cbd5e1")

    # Politika motorları
    ax.text(68, 30.5, "app/core — saf hesaplama (FastAPI'yi tanımaz)",
            fontsize=6.8, color="#64748b", ha="center", style="italic")
    engines = [
        ("Weibull\n+ EOQ", SERIES[0]),
        ("Newsvendor\n+ FEFO", SERIES[2]),
        ("EOQ\nperiyodik", SERIES[4]),
        ("Min-Max\nkritik", CRITICAL),
        ("MRP\nlite", SERIES[1]),
    ]
    for index, (label, color) in enumerate(engines):
        box(38 + index * 12.2, 20, 11.2, 8, label, "#ffffff", color, bold=True, size=6.6)

    box(38, 10, 60, 6.5, "SQLite — 11 tablo (katalog · stok · sipariş · olay · denetim izi)",
        "#f8fafc", "#94a3b8")

    # Oklar
    arrow(15, 43, 15, 41)
    arrow(15, 33.5, 15, 30.5)
    arrow(15, 24, 15, 21)
    arrow(28.5, 37, 37.5, 45)
    ax.text(33, 42.5, "POST\nJSON", fontsize=6.2, color=BRAND, ha="center", style="italic")
    arrow(68, 43, 68, 41)
    arrow(68, 33.5, 68, 28.5)
    for index in range(5):
        arrow(43.6 + index * 12.2, 20, 43.6 + index * 12.2, 16.5, color="#94a3b8")
    arrow(37.5, 13, 28.5, 18, color="#94a3b8", dashed=True)
    ax.text(33, 14.5, "yanıt", fontsize=6.2, color="#64748b", ha="center", style="italic")

    ax.plot([33, 33], [6, 50], color="#e2e8f0", linewidth=1, linestyle=":", zorder=0)
    save(fig, "fig4_mimari.png")


# ---------------------------------------------------------------------------
# Şekil 5 - Kategori politika matrisi
# ---------------------------------------------------------------------------

POLICY_COLOR = {
    "WEIBULL_EOQ": SERIES[0],
    "NEWSVENDOR_FEFO": SERIES[2],
    "EOQ_PERIODIC": SERIES[4],
    "MINMAX_CRITICAL": CRITICAL,
    "MRP_LITE": SERIES[1],
}


def figure_policy_matrix(categories: list[dict]) -> None:
    """Hangi kategorinin hangi motorla hesaplandığını tek bakışta gösterir."""
    ordered = sorted(categories, key=lambda c: c["policy"])
    labels = [c["label"] for c in ordered]
    counts = [c["item_count"] for c in ordered]
    colors = [POLICY_COLOR.get(c["policy"], "#94a3b8") for c in ordered]

    fig, ax = plt.subplots(figsize=(7.2, 3.4))
    bars = ax.barh(labels, counts, color=colors, zorder=2, height=0.62)

    for bar, category in zip(bars, ordered):
        ax.text(
            bar.get_width() + 0.12, bar.get_y() + bar.get_height() / 2,
            f"  {category['policy_label']}  ·  {category['review_policy_label'].split(' ')[0]}",
            va="center", fontsize=7.2, color=INK,
        )

    ax.set_xlabel("Katalogdaki kalem sayısı")
    ax.set_xlim(0, max(counts) + 4.5)
    ax.invert_yaxis()
    ax.tick_params(axis="y", labelsize=8)
    style_axes(ax)
    ax.grid(axis="y", visible=False)
    ax.set_title("Kategori → hesaplama motoru eşlemesi", fontsize=9.5,
                 fontweight="bold", pad=8)
    save(fig, "fig5_politika_matrisi.png")


# ---------------------------------------------------------------------------
# Şekil 6 - ABC Pareto eğrisi
# ---------------------------------------------------------------------------

def figure_abc(overview: dict) -> None:
    distribution = overview["abc_distribution"]
    classes = ["A", "B", "C"]

    item_shares = [distribution[c]["item_share"] * 100 for c in classes]
    value_shares = [distribution[c]["value_share"] * 100 for c in classes]

    fig, ax = plt.subplots(figsize=(7.2, 3.4))
    x = range(len(classes))
    width = 0.36

    ax.bar([i - width / 2 for i in x], item_shares, width, label="Kalem payı (%)",
           color=BRAND_LIGHT, zorder=2)
    ax.bar([i + width / 2 for i in x], value_shares, width, label="Değer payı (%)",
           color=BRAND, zorder=2)

    for i, (item_share, value_share) in enumerate(zip(item_shares, value_shares)):
        ax.text(i - width / 2, item_share + 1.5, f"%{item_share:.0f}",
                ha="center", fontsize=7.5, color=INK)
        ax.text(i + width / 2, value_share + 1.5, f"%{value_share:.0f}",
                ha="center", fontsize=7.5, color=BRAND, fontweight="bold")

    ax.set_xticks(list(x))
    ax.set_xticklabels(
        [f"{c} sınıfı\n({distribution[c]['item_count']} kalem)" for c in classes],
        fontsize=8,
    )
    ax.set_ylabel("Toplam içindeki pay (%)")
    ax.set_ylim(0, max(value_shares) + 12)
    ax.legend(fontsize=8, frameon=False, loc="upper right")
    style_axes(ax)
    ax.grid(axis="x", visible=False)
    ax.set_title("ABC sınıflandırması — kalem sayısı ile parasal değer karşılaştırması",
                 fontsize=9.5, fontweight="bold", pad=8)
    save(fig, "fig6_abc_dagilimi.png")


# ---------------------------------------------------------------------------
# Şekil 7 - Kök neden Pareto
# ---------------------------------------------------------------------------

def figure_pareto(pareto: dict) -> None:
    bars = pareto["bars"]
    if not bars:
        return

    labels = [b["label"] for b in bars]
    counts = [b["count"] for b in bars]
    cumulative = [b["cumulative_share"] * 100 for b in bars]

    fig, ax = plt.subplots(figsize=(7.2, 3.5))
    ax.bar(labels, counts, color=BRAND, zorder=2, width=0.6)
    ax.set_ylabel("Olay sayısı")
    ax.set_xlabel("Kök Neden Kategorisi (Ishikawa)")
    style_axes(ax)
    ax.grid(axis="x", visible=False)

    ax2 = ax.twinx()
    ax2.plot(labels, cumulative, color=SERIES[1], linewidth=2.2, marker="o",
             markersize=4, zorder=3)
    ax2.axhline(80, color=CRITICAL, linestyle="--", linewidth=1.3)
    ax2.text(len(labels) - 0.4, 82, "%80", color=CRITICAL, fontsize=8, fontweight="bold")
    ax2.set_ylim(0, 105)
    ax2.set_ylabel("Kümülatif pay (%)")
    ax2.grid(False)
    for side in ("top", "left"):
        ax2.spines[side].set_visible(False)

    ax.set_title(
        f"Kök neden Pareto analizi ({pareto['total_events']} olay)",
        fontsize=9.5, fontweight="bold", pad=8,
    )
    save(fig, "fig7_kok_neden_pareto.png")


# ---------------------------------------------------------------------------
# Şekil 8 - Yerleşke karşılaştırması
# ---------------------------------------------------------------------------

def figure_sites(overview: dict) -> None:
    sites = overview["sites"]
    names = [s["site_name"] for s in sites]
    values = [s["stock_value_try"] / 1_000_000 for s in sites]
    triggered = [s["reorder_triggered_count"] for s in sites]
    vital = [s["vital_at_risk_count"] for s in sites]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.4, 3.0))

    ax1.barh(names, values, color=BRAND, height=0.55, zorder=2)
    for index, value in enumerate(values):
        ax1.text(value + 0.05, index, f"{value:.2f} Mn ₺", va="center", fontsize=7.5, color=INK)
    ax1.set_xlabel("Stok değeri (milyon TL)")
    ax1.set_xlim(0, max(values) * 1.35)
    ax1.invert_yaxis()
    ax1.tick_params(labelsize=7.5)
    style_axes(ax1)
    ax1.grid(axis="y", visible=False)

    y = range(len(names))
    height = 0.36
    ax2.barh([i - height / 2 for i in y], triggered, height, color=CAUTION,
             label="Sipariş eşiği aşan", zorder=2)
    ax2.barh([i + height / 2 for i in y], vital, height, color=CRITICAL,
             label="Bunlardan hayati", zorder=2)
    ax2.set_yticks(list(y))
    ax2.set_yticklabels([])
    ax2.set_xlabel("Kalem sayısı")
    ax2.invert_yaxis()
    ax2.legend(fontsize=7, frameon=False, loc="lower right")
    style_axes(ax2)
    ax2.grid(axis="y", visible=False)

    fig.suptitle("Yerleşke karşılaştırması", fontsize=9.5, fontweight="bold", y=1.0)
    save(fig, "fig8_yerleskeler.png")


# ---------------------------------------------------------------------------

def main() -> None:
    os.makedirs(OUT_DIR, exist_ok=True)
    login()

    # --- v1 (CSV) akışı: Weibull ve EOQ şekilleri -------------------------
    sample = post("/sample-data", {"n_samples_per_type": 250, "seed": 42})
    analysis = post(
        "/analyze",
        {
            "failure_history": sample["failure_history"],
            "fleet_inventory": sample["fleet_inventory"],
            "parameters": {"service_level": 0.95, "annual_horizon_months": 12},
        },
    )
    analysis_high = post(
        "/analyze",
        {
            "failure_history": sample["failure_history"],
            "fleet_inventory": sample["fleet_inventory"],
            "parameters": {"service_level": 0.99, "annual_horizon_months": 12},
        },
    )
    focus = analysis["kpi"]["highest_risk_type"]["hardware_type"]

    figure_hazard(analysis)
    figure_eoq(analysis, focus)
    figure_cohort(analysis, focus)

    # --- v2 (kalıcılık) akışı: politika, ABC, Pareto, yerleşke ------------
    categories = get("/categories")
    overview = get("/analysis/overview")
    catalog_analysis = get("/analysis/catalog")
    pareto = get("/events/pareto")

    figure_architecture()
    figure_policy_matrix(categories)
    figure_abc(overview)
    figure_pareto(pareto)
    figure_sites(overview)

    bundle = {
        "focus_hardware_type": focus,
        "base": analysis,
        "high_service_level": analysis_high,
        "categories": categories,
        "overview": overview,
        "pareto": pareto,
        # Karar satırları büyük; rapora yalnızca özet alanlar gerekiyor.
        "decision_sample": [
            {
                key: decision[key]
                for key in (
                    "display_name", "category", "site_code", "policy", "policy_label",
                    "abc_class", "criticality_class", "criticality_label",
                    "expected_demand_annual", "min_level", "max_level",
                    "current_stock", "suggested_order_quantity", "stock_status",
                    # Rapordaki "ucuz ama hayati" örneği bu iki alana dayanıyor;
                    # eksik bırakılınca birim maliyet 0 TL olarak yazılıyordu.
                    "unit_cost_try", "annual_usage_value_try",
                )
            }
            for decision in catalog_analysis["decisions"]
        ],
    }
    with open(os.path.join(OUT_DIR, "analysis.json"), "w", encoding="utf-8") as handle:
        json.dump(bundle, handle, ensure_ascii=False)

    print(f"Grafikler uretildi -> {OUT_DIR}")
    print(f"  odak donanim turu : {focus}")
    print(f"  kategori          : {len(categories)}")
    print(f"  kalem-yerleske    : {overview['kpi']['item_count']}")
    print(f"  kok neden olayi   : {pareto['total_events']}")


if __name__ == "__main__":
    main()
