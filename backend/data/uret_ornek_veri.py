"""
KDS için örnek Excel veri seti üretir.

Çalıştırma (backend klasöründen):
    venv/Scripts/python.exe data/uret_ornek_veri.py

İki dosya:
  * ornek_ariza_gecmisi.xlsx  -> time-to-failure kayıtları (Weibull MLE girdisi)
  * ornek_filo_envanteri.xlsx -> yaş kohortları + maliyet parametreleri (EOQ girdisi)

Donanım türleri sistemdeki yerleşik profillerden BİLEREK farklı seçildi
(klima kompresörü, jeneratör aküsü, fiber modül...). Böylece analiz sonucunda
görülen değerlerin gerçekten yüklenen dosyadan geldiği belli olur — yerleşik
demo verisiyle karışmaz.

Her tür için bilinen bir (k, λ) çiftinden örneklem çekiliyor; sistemin MLE
kestirimi bu değerlere yakın çıkmalı. Bu, yükleme akışının uçtan uca doğru
çalıştığının en somut kanıtı.
"""

from pathlib import Path

import numpy as np
import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

OUT_DIR = Path(__file__).resolve().parent

FONT = "Arial"

# --- Senaryo: bir doğal gaz işletme müdürlüğünün saha ekipmanları ----------
#
# shape (k) yorumu:
#   k < 1  -> erken dönem arızaları (montaj/üretim hatası)
#   k = 1  -> rastgele arıza (elektronik)
#   k > 1  -> aşınma (mekanik yıpranma)
PROFILES = {
    "Klima_Kompresoru": {
        "aciklama": "İstasyon kliması kompresörü — mekanik aşınma",
        "shape": 2.4, "scale": 66, "n": 110,
        "fleet": 140, "unit_cost": 38_000, "holding": 0.18,
        "order_cost": 4_200, "lead": 35, "lead_std": 9, "stock": 6,
    },
    "Jenerator_Aku": {
        "aciklama": "Acil durum jeneratörü aküsü — hızlı aşınma, kısa ömür",
        "shape": 2.9, "scale": 28, "n": 150,
        "fleet": 90, "unit_cost": 7_400, "holding": 0.24,
        "order_cost": 1_400, "lead": 18, "lead_std": 5, "stock": 4,
    },
    "Fiber_Modul": {
        "aciklama": "SCADA fiber optik modülü — rastgele elektronik arıza",
        "shape": 1.1, "scale": 84, "n": 95,
        "fleet": 210, "unit_cost": 12_500, "holding": 0.16,
        "order_cost": 2_100, "lead": 28, "lead_std": 11, "stock": 9,
    },
    "Yangin_Dedektoru": {
        "aciklama": "Gaz/yangın dedektörü — erken dönem arızası baskın",
        "shape": 0.85, "scale": 108, "n": 130,
        "fleet": 320, "unit_cost": 3_600, "holding": 0.20,
        "order_cost": 900, "lead": 21, "lead_std": 6, "stock": 15,
    },
    "Kamera_PSU": {
        "aciklama": "CCTV kamera güç kaynağı — orta düzey aşınma",
        "shape": 1.7, "scale": 48, "n": 85,
        "fleet": 175, "unit_cost": 2_200, "holding": 0.22,
        "order_cost": 700, "lead": 12, "lead_std": 4, "stock": 11,
    },
}

# Filo yaş dağılımını çok modlu yapan satın alma dalgaları (merkez yaş, pay).
# Gerçek kurumsal envanterler tek bir yaşta toplanmaz; farklı yıllarda
# yapılan toplu alımlar birden çok tepe üretir.
PURCHASE_WAVES = [(8, 0.40), (26, 0.35), (52, 0.25)]


def build_failure_history(rng: np.random.Generator) -> pd.DataFrame:
    rows = []
    for hw, p in PROFILES.items():
        samples = rng.weibull(p["shape"], size=p["n"]) * p["scale"]
        rows.extend(
            {"hardware_type": hw, "time_to_failure_months": round(float(s), 2)}
            for s in samples
        )
    return pd.DataFrame(rows)


def build_fleet_inventory(rng: np.random.Generator) -> pd.DataFrame:
    rows = []
    for hw, p in PROFILES.items():
        ages: list[float] = []
        for center, weight in PURCHASE_WAVES:
            n_wave = max(1, int(round(p["fleet"] * weight)))
            ages.extend(
                np.clip(
                    rng.normal(loc=center, scale=max(2.0, center * 0.18), size=n_wave),
                    0,
                    None,
                ).tolist()
            )

        counts = pd.Series(np.round(ages).astype(int)).value_counts().sort_index()
        for age, qty in counts.items():
            rows.append(
                {
                    "hardware_type": hw,
                    "device_age_months": int(age),
                    "quantity": int(qty),
                    "unit_cost_try": p["unit_cost"],
                    "holding_cost_rate": p["holding"],
                    "order_cost_try": p["order_cost"],
                    "lead_time_days": p["lead"],
                    "current_spare_stock": p["stock"],
                    "lead_time_std_days": p["lead_std"],
                }
            )
    return pd.DataFrame(rows)


# --- Biçimlendirme ---------------------------------------------------------

HEADER_FILL = PatternFill("solid", fgColor="B3151D")  # BOTAŞ kırmızısı
HEADER_FONT = Font(name=FONT, bold=True, color="FFFFFF", size=10)
BODY_FONT = Font(name=FONT, size=10)
TITLE_FONT = Font(name=FONT, bold=True, size=12)


def style_data_sheet(ws, numeric_formats: dict[str, str]) -> None:
    """Başlık şeridi, yazı tipi, sütun genişliği ve sayı biçimleri."""
    for cell in ws[1]:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center")

    headers = [c.value for c in ws[1]]
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.font = BODY_FONT
            column = headers[cell.column - 1]
            if column in numeric_formats:
                cell.number_format = numeric_formats[column]

    for index, header in enumerate(headers, start=1):
        width = max(len(str(header)) + 4, 14)
        ws.column_dimensions[get_column_letter(index)].width = width

    # Başlık satırı sabitlenir: 500+ satırda sütun adları gözden kaybolmasın.
    ws.freeze_panes = "A2"


def write_notes_sheet(
    ws, title: str, rows: list[tuple[str, str]], record_count: int
) -> None:
    """Sütun sözlüğü ve veri kaynağı açıklaması.

    Sistem yüklenen dosyanın YALNIZCA İLK sayfasını okur; bu ikinci sayfa
    yüklemeyi etkilemez, insan okuru içindir.
    """
    ws["A1"] = title
    ws["A1"].font = TITLE_FONT

    ws["A3"] = "Sütun"
    ws["B3"] = "Anlamı"
    for cell in (ws["A3"], ws["B3"]):
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT

    for offset, (name, meaning) in enumerate(rows, start=4):
        ws.cell(row=offset, column=1, value=name).font = Font(
            name=FONT, size=10, bold=True
        )
        ws.cell(row=offset, column=2, value=meaning).font = BODY_FONT

    last = 4 + len(rows) + 1
    ws.cell(row=last, column=1, value="Kayıt sayısı").font = Font(
        name=FONT, size=10, bold=True
    )
    # Sabit değer, formül değil: bu dosya bir hesap modeli değil, üretilip
    # bırakılan durağan bir veri setidir. Satır sayısı üretim anında bellidir
    # ve dosya sonradan düzenlenmez.
    ws.cell(row=last, column=2, value=record_count).font = BODY_FONT

    note = (
        "Bu veri SENTETİKTİR. Bilinen Weibull parametrelerinden (şekil k, ölçek λ) "
        "örneklenmiştir; gerçek BOTAŞ ekipman verisi DEĞİLDİR. Amacı, KDS'nin dosya "
        "yükleme ve analiz zincirini gerçek bir veri setiyle denemektir."
    )
    ws.cell(row=last + 2, column=1, value="Not").font = Font(
        name=FONT, size=10, bold=True
    )
    cell = ws.cell(row=last + 2, column=2, value=note)
    cell.font = BODY_FONT
    cell.alignment = Alignment(wrap_text=True, vertical="top")

    ws.column_dimensions["A"].width = 26
    ws.column_dimensions["B"].width = 82
    ws.row_dimensions[last + 2].height = 48


def main() -> None:
    rng = np.random.default_rng(2026)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    failures = build_failure_history(rng)
    fleet = build_fleet_inventory(rng)

    # --- Arıza geçmişi ---
    path_failures = OUT_DIR / "ornek_ariza_gecmisi.xlsx"
    with pd.ExcelWriter(path_failures, engine="openpyxl") as writer:
        failures.to_excel(writer, sheet_name="Ariza_Gecmisi", index=False)

    wb = load_workbook(path_failures)
    style_data_sheet(wb["Ariza_Gecmisi"], {"time_to_failure_months": "0.00"})
    write_notes_sheet(
        wb.create_sheet("Aciklama"),
        "Arıza Geçmişi — Sütun Sözlüğü",
        [
            ("hardware_type", "Donanım türü anahtarı (zorunlu)"),
            (
                "time_to_failure_months",
                "Cihazın devreye alınmasından arızasına kadar geçen süre, ay (zorunlu, > 0)",
            ),
        ],
        len(failures),
    )
    wb.save(path_failures)

    # --- Filo envanteri ---
    path_fleet = OUT_DIR / "ornek_filo_envanteri.xlsx"
    with pd.ExcelWriter(path_fleet, engine="openpyxl") as writer:
        fleet.to_excel(writer, sheet_name="Filo_Envanteri", index=False)

    wb = load_workbook(path_fleet)
    style_data_sheet(
        wb["Filo_Envanteri"],
        {
            "unit_cost_try": "#,##0",
            "order_cost_try": "#,##0",
            "holding_cost_rate": "0.00",
            "lead_time_days": "0",
            "lead_time_std_days": "0",
        },
    )
    write_notes_sheet(
        wb.create_sheet("Aciklama"),
        "Filo Envanteri — Sütun Sözlüğü",
        [
            ("hardware_type", "Donanım türü anahtarı (zorunlu)"),
            ("device_age_months", "Bu kohorttaki cihazların yaşı, ay (zorunlu)"),
            ("quantity", "Bu yaştaki cihaz adedi (zorunlu)"),
            ("unit_cost_try", "Birim yedek parça maliyeti, TL (zorunlu)"),
            ("holding_cost_rate", "Yıllık elde tutma maliyeti oranı, örn. 0,20 = %20 (zorunlu)"),
            ("order_cost_try", "Sipariş başına sabit maliyet, TL (zorunlu)"),
            ("lead_time_days", "Ortalama tedarik süresi, gün (zorunlu)"),
            ("current_spare_stock", "Depodaki mevcut yedek stok adedi (zorunlu)"),
            (
                "lead_time_std_days",
                "Tedarik süresi standart sapması, gün (OPSİYONEL — "
                "verilmezse ortalamanın %25'i varsayılır)",
            ),
        ],
        len(fleet),
    )
    wb.save(path_fleet)

    print(f"Ariza gecmisi : {path_failures}  ({len(failures)} satir)")
    print(f"Filo envanteri: {path_fleet}  ({len(fleet)} satir)")
    print("\nBeklenen Weibull parametreleri (MLE bunlara yakin cikmali):")
    for hw, p in PROFILES.items():
        print(f"  {hw:20s} k={p['shape']:.2f}  lambda={p['scale']}  n={p['n']}")


if __name__ == "__main__":
    main()
