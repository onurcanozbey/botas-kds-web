r"""
Rapor Grafiklerini Üretir
==========================

Grafikleri ÇALIŞAN API'den alınan gerçek analiz sonucuyla çizer; rapordaki
şekiller ile arayüzün gösterdiği sayılar böylece aynı kaynaktan gelir.

Kullanım (backend ayakta olmalı):
    cd botas-kds-web/backend
    .\venv\Scripts\python.exe ..\docs\generate_figures.py

Çıktı: docs/figures/*.png

Not: matplotlib yalnızca RAPOR ÜRETİMİ için gereklidir; çalışma zamanı
uygulamasının bağımlılığı değildir (backend/requirements.txt'te yer almaz),
çünkü web sürümünde grafikler tarayıcıda recharts ile çizilir.
"""

from __future__ import annotations

import json
import os
import urllib.request

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

API = "http://127.0.0.1:8000/api"
OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "figures")

# Arayüzdeki (frontend/src/index.css) seri paletiyle birebir aynı renkler.
SERIES = ["#1f4e9c", "#e0761b", "#178a72", "#b0357a", "#6b4fc4", "#8a7413"]
BRAND = "#1f4e9c"
BRAND_LIGHT = "#b4cded"
CRITICAL = "#ef4444"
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


def post(path: str, payload: dict) -> dict:
    request = urllib.request.Request(
        f"{API}{path}",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request) as response:
        return json.load(response)


def style_axes(ax) -> None:
    ax.grid(alpha=0.5, color=GRID, linewidth=0.7)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)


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
    fig.tight_layout()
    fig.savefig(os.path.join(OUT_DIR, "fig1_risk_egrileri.png"), bbox_inches="tight")
    plt.close(fig)


# ---------------------------------------------------------------------------
# Şekil 2 - EOQ maliyet dengesi (sipariş tetiklenen tür)
# ---------------------------------------------------------------------------

def figure_eoq(analysis: dict, hardware_type: str) -> None:
    curve = next(c for c in analysis["eoq_curves"] if c["hardware_type"] == hardware_type)
    points = curve["points"]

    q = [p["order_quantity"] for p in points]
    ordering = [p["ordering_cost"] for p in points]
    holding = [p["holding_cost"] for p in points]
    total = [p["total_cost"] for p in points]

    fig, ax = plt.subplots(figsize=(7.2, 3.9))
    ax.plot(q, ordering, color=SERIES[1], linewidth=1.5, linestyle="--", label="Sipariş Maliyeti")
    ax.plot(q, holding, color=SERIES[2], linewidth=1.5, linestyle="--", label="Elde Tutma Maliyeti")
    ax.plot(q, total, color=BRAND, linewidth=2.4, label="Toplam Maliyet")

    q_star = curve["economic_order_quantity"]
    ax.axvline(q_star, color=CRITICAL, linestyle=":", linewidth=1.6)
    ax.annotate(
        f"Q* = {q_star:.1f} adet",
        xy=(q_star, max(total) * 0.92),
        xytext=(8, 0),
        textcoords="offset points",
        color=CRITICAL,
        fontsize=8.5,
        fontweight="bold",
    )

    ax.set_xlabel("Sipariş Miktarı  Q  (adet)")
    ax.set_ylabel("Yıllık Maliyet (TL)")
    ax.set_title(curve["display_name"], fontsize=9.5, fontweight="bold", pad=8)
    ax.set_ylim(bottom=0)
    ax.legend(fontsize=8, frameon=False)
    style_axes(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT_DIR, "fig2_eoq_maliyet.png"), bbox_inches="tight")
    plt.close(fig)


# ---------------------------------------------------------------------------
# Şekil 3 - Filo yaş kohortu analizi
# ---------------------------------------------------------------------------

def figure_cohort(analysis: dict, hardware_type: str) -> None:
    rows = [r for r in analysis["cohort_detail"] if r["hardware_type"] == hardware_type]
    display = next(r["display_name"] for r in analysis["results"] if r["hardware_type"] == hardware_type)

    # Arayüzdeki gibi 3 aylık kovalara grupla.
    buckets: dict[int, dict[str, float]] = {}
    for row in rows:
        start = (row["device_age_months"] // 3) * 3
        bucket = buckets.setdefault(start, {"quantity": 0.0, "expected": 0.0})
        bucket["quantity"] += row["quantity"]
        bucket["expected"] += row["expected_failures"]

    starts = sorted(buckets)
    labels = [f"{s}-{s + 2}" for s in starts]
    quantities = [buckets[s]["quantity"] for s in starts]
    expected = [buckets[s]["expected"] for s in starts]

    fig, ax = plt.subplots(figsize=(7.2, 3.6))
    ax.bar(labels, quantities, color=BRAND_LIGHT, label="Cihaz adedi", zorder=2)
    ax.set_xlabel("Cihaz Yaşı Aralığı (ay)")
    ax.set_ylabel("Cihaz adedi")
    ax.tick_params(axis="x", labelrotation=90, labelsize=6.5)
    style_axes(ax)

    ax2 = ax.twinx()
    ax2.plot(labels, expected, color=CRITICAL, linewidth=2.0, label="Beklenen arıza", zorder=3)
    ax2.set_ylabel("Beklenen arıza (adet/yıl)")
    ax2.set_ylim(bottom=0)
    ax2.grid(False)
    for side in ("top", "left"):
        ax2.spines[side].set_visible(False)

    handles = ax.get_legend_handles_labels()[0] + ax2.get_legend_handles_labels()[0]
    labels_all = ax.get_legend_handles_labels()[1] + ax2.get_legend_handles_labels()[1]
    ax.legend(handles, labels_all, fontsize=8, frameon=False, loc="upper right")

    ax.set_title(
        f"{display} — filo yaş dağılımı ve kohort bazlı beklenen arıza",
        fontsize=9.5,
        fontweight="bold",
        pad=8,
    )
    fig.tight_layout()
    fig.savefig(os.path.join(OUT_DIR, "fig3_kohort.png"), bbox_inches="tight")
    plt.close(fig)


# ---------------------------------------------------------------------------
# Şekil 4 - Sistem mimarisi diyagramı
# ---------------------------------------------------------------------------

def figure_architecture() -> None:
    fig, ax = plt.subplots(figsize=(7.4, 3.5))
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 46)
    ax.axis("off")

    def box(x, y, w, h, text, face, edge, textcolor="#1e293b", bold=False, size=7.8):
        ax.add_patch(
            FancyBboxPatch(
                (x, y), w, h,
                boxstyle="round,pad=0.6,rounding_size=1.4",
                facecolor=face, edgecolor=edge, linewidth=1.1,
            )
        )
        ax.text(
            x + w / 2, y + h / 2, text,
            ha="center", va="center", fontsize=size,
            color=textcolor, fontweight="bold" if bold else "normal",
        )

    # --- İstemci sütunu ---
    ax.text(11, 43, "TARAYICI", fontsize=8.5, fontweight="bold", color=BRAND, ha="center")
    ax.text(11, 40.4, "React · TypeScript · Tailwind", fontsize=6.8, color="#64748b", ha="center")
    box(1, 30, 20, 7, "DataUploader\nParameterPanel", "#eef4fb", BRAND_LIGHT)
    box(1, 20.5, 20, 7, "Zustand\nglobal durum", "#eef4fb", BRAND_LIGHT, bold=True)
    box(1, 8, 20, 10.5, "KPI kartları · tablo\nrecharts grafikleri", "#eef4fb", BRAND_LIGHT)

    # --- Sunucu sütunu ---
    ax.text(72, 43, "SUNUCU", fontsize=8.5, fontweight="bold", color=BRAND, ha="center")
    ax.text(72, 40.4, "Python · FastAPI · SciPy", fontsize=6.8, color="#64748b", ha="center")
    box(46, 29.5, 52, 8, "REST API  ·  /api/analyze  ·  Pydantic doğrulama", "#f1f5f9", "#cbd5e1")
    box(46, 18, 25, 9, "Aşama 1\nWeibull MLE +\nkoşullu olasılık", "#ffffff", SERIES[2], bold=True, size=7.4)
    box(73, 18, 25, 9, "Aşama 2\nEOQ + Güvenlik\nStoku + ROP", "#ffffff", SERIES[1], bold=True, size=7.4)
    box(46, 8, 52, 7, "Sayısal seriler (JSON) — hazard, maliyet, kohort", "#f1f5f9", "#cbd5e1")

    def arrow(x1, y1, x2, y2, color=BRAND, style="-|>", dashed=False):
        ax.add_patch(
            FancyArrowPatch(
                (x1, y1), (x2, y2),
                arrowstyle=style, mutation_scale=11,
                color=color, linewidth=1.2,
                linestyle="--" if dashed else "-",
                shrinkA=2, shrinkB=2,
            )
        )

    # İstemci içi akış
    arrow(11, 30, 11, 27.5)
    arrow(11, 20.5, 11, 18.5)

    # İstemci -> sunucu (HTTP POST)
    arrow(21.5, 25, 45.5, 33)
    ax.text(33, 30.6, "POST  JSON", fontsize=6.8, color=BRAND, ha="center", style="italic")

    # Sunucu içi akış
    arrow(58, 29.5, 58, 27.5)
    arrow(71, 22.5, 73, 22.5)
    arrow(85, 18, 85, 15.5)
    arrow(58, 18, 58, 15.5)

    # Sunucu -> istemci (yanıt)
    arrow(45.5, 11, 21.5, 14, color="#94a3b8", dashed=True)
    ax.text(33, 10.6, "yanıt", fontsize=6.8, color="#64748b", ha="center", style="italic")

    # Ayırıcı çizgi
    ax.plot([33.5, 33.5], [4, 38], color="#e2e8f0", linewidth=1, linestyle=":", zorder=0)

    fig.tight_layout()
    fig.savefig(os.path.join(OUT_DIR, "fig4_mimari.png"), bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    os.makedirs(OUT_DIR, exist_ok=True)

    sample = post("/sample-data", {"n_samples_per_type": 250, "seed": 42})
    analysis = post(
        "/analyze",
        {
            "failure_history": sample["failure_history"],
            "fleet_inventory": sample["fleet_inventory"],
            "parameters": {"service_level": 0.95, "annual_horizon_months": 12},
        },
    )

    # Rapordaki örnek olarak en yüksek riskli türü kullan (sipariş tetiklenen).
    focus = analysis["kpi"]["highest_risk_type"]["hardware_type"]

    figure_hazard(analysis)
    figure_eoq(analysis, focus)
    figure_cohort(analysis, focus)
    figure_architecture()

    # Servis seviyesi duyarlılığı bölümü için ikinci bir çalıştırma (%99).
    analysis_high = post(
        "/analyze",
        {
            "failure_history": sample["failure_history"],
            "fleet_inventory": sample["fleet_inventory"],
            "parameters": {"service_level": 0.99, "annual_horizon_months": 12},
        },
    )

    # Rapor metnindeki sayıların grafiklerle aynı çalıştırmadan gelmesi için
    # analiz çıktılarını diske yaz; generate_report.js bunları okur.
    bundle = {
        "focus_hardware_type": focus,
        "base": analysis,
        "high_service_level": analysis_high,
    }
    with open(os.path.join(OUT_DIR, "analysis.json"), "w", encoding="utf-8") as handle:
        json.dump(bundle, handle, ensure_ascii=False)

    print(f"Grafikler üretildi -> {OUT_DIR}")
    print(f"Odak donanım türü: {focus}")
    for row in analysis["results"]:
        print(
            f"  {row['display_name']:<26} k={row['weibull_shape_k']:<6} "
            f"D={row['expected_failures_annual']:<7} Q*={row['economic_order_quantity']:<6} "
            f"SS={row['safety_stock']:<5} ROP={row['reorder_point']:<6} "
            f"stok={row['current_stock']:<5} {row['stock_status']}"
        )


if __name__ == "__main__":
    main()
