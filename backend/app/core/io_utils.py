"""
Dosya Okuma ve Şema Doğrulama
==============================

Frontend'in "Veri Yükleme" bileşeninden gelen CSV/XLSX dosyalarını pandas
DataFrame'e çevirir ve KDS motorunun beklediği sütun şemasına uyup uymadığını
denetler. Hatalar, kullanıcının doğrudan okuyup düzeltebileceği Türkçe
mesajlara dönüştürülür (API bunları 422 olarak döndürür).
"""

from __future__ import annotations

import io

import pandas as pd

FAILURE_HISTORY_COLUMNS: tuple[str, ...] = (
    "hardware_type",
    "time_to_failure_months",
)

FLEET_INVENTORY_COLUMNS: tuple[str, ...] = (
    "hardware_type",
    "device_age_months",
    "quantity",
    "unit_cost_try",
    "holding_cost_rate",
    "order_cost_try",
    "lead_time_days",
    "current_spare_stock",
)

#: Opsiyonel sütunlar. Yoksa hesap yine çalışır; varsa daha iyi bir model
#: kurulur. `lead_time_std_days` verilmezse tedarik süresi SABİT kabul
#: edilir ve güvenlik stoku yalnızca talep belirsizliğinden hesaplanır.
FLEET_OPTIONAL_COLUMNS: tuple[str, ...] = ("lead_time_std_days",)

#: Tedarik süresi std'si verilmemişse varsayılan olarak ortalamanın bu
#: oranı kullanılır. %25, tedarik süresi değişkenliği ölçülmemiş kurumlar
#: için literatürde yaygın bir başlangıç varsayımıdır; sıfır varsaymak
#: (tedarikçi hiç gecikmez) gerçekçi değildir ve güvenlik stokunu
#: sistematik olarak düşük hesaplar.
DEFAULT_LEAD_TIME_CV = 0.25

_FLEET_NUMERIC_COLUMNS = list(FLEET_INVENTORY_COLUMNS[1:])

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB


class DataValidationError(ValueError):
    """Kullanıcıya gösterilebilir veri doğrulama hatası."""


def read_tabular_file(filename: str, content: bytes) -> pd.DataFrame:
    """Yüklenen dosya içeriğini uzantısına göre DataFrame'e çevirir."""
    if len(content) > MAX_UPLOAD_BYTES:
        raise DataValidationError(
            f"Dosya çok büyük ({len(content) / 1_048_576:.1f} MB). "
            f"Üst sınır {MAX_UPLOAD_BYTES // 1_048_576} MB'dır."
        )
    if not content:
        raise DataValidationError("Dosya boş.")

    name = (filename or "").lower()
    try:
        if name.endswith(".csv") or name.endswith(".txt"):
            # Türkçe Excel çıktılarında ayraç ';' olabildiği için sep=None ile
            # python motoru ayracı kendisi tespit eder.
            return pd.read_csv(io.BytesIO(content), sep=None, engine="python")
        if name.endswith(".xlsx") or name.endswith(".xls"):
            return pd.read_excel(io.BytesIO(content))
    except DataValidationError:
        raise
    except Exception as exc:  # pandas çok çeşitli hata tipleri fırlatır
        raise DataValidationError(f"Dosya okunamadı: {exc}") from exc

    raise DataValidationError(
        f"Desteklenmeyen dosya biçimi: '{filename}'. CSV veya XLSX yükleyin."
    )


def _normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Sütun adlarındaki boşluk/büyük harf farklarını tolere eder."""
    df = df.copy()
    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]
    return df


def _require_columns(df: pd.DataFrame, required: tuple[str, ...], label: str) -> None:
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise DataValidationError(
            f"{label} dosyasında eksik sütun(lar): {', '.join(missing)}. "
            f"Beklenen sütunlar: {', '.join(required)}."
        )


def validate_failure_history(df: pd.DataFrame) -> pd.DataFrame:
    """Arıza geçmişi tablosunu doğrular ve temizler."""
    df = _normalize_columns(df)
    _require_columns(df, FAILURE_HISTORY_COLUMNS, "Arıza geçmişi")

    out = df[list(FAILURE_HISTORY_COLUMNS)].copy()
    out["hardware_type"] = out["hardware_type"].astype(str).str.strip()
    out["time_to_failure_months"] = pd.to_numeric(
        out["time_to_failure_months"], errors="coerce"
    )

    before = len(out)
    out = out[out["time_to_failure_months"].notna() & (out["time_to_failure_months"] > 0)]
    if out.empty:
        raise DataValidationError(
            "Arıza geçmişinde geçerli (pozitif sayısal) 'time_to_failure_months' "
            "değeri bulunamadı."
        )
    if len(out) < before:
        # Sessizce atmak yerine kaç satırın elendiğini uyarı olarak taşırız.
        out.attrs["dropped_rows"] = before - len(out)

    return out.reset_index(drop=True)


def validate_fleet_inventory(df: pd.DataFrame) -> pd.DataFrame:
    """Filo envanteri tablosunu doğrular ve temizler."""
    df = _normalize_columns(df)
    _require_columns(df, FLEET_INVENTORY_COLUMNS, "Filo envanteri")

    present_optional = [c for c in FLEET_OPTIONAL_COLUMNS if c in df.columns]
    out = df[list(FLEET_INVENTORY_COLUMNS) + present_optional].copy()
    out["hardware_type"] = out["hardware_type"].astype(str).str.strip()
    for col in _FLEET_NUMERIC_COLUMNS + present_optional:
        out[col] = pd.to_numeric(out[col], errors="coerce")

    invalid = out[_FLEET_NUMERIC_COLUMNS].isna().any(axis=1)
    if invalid.all():
        raise DataValidationError(
            "Filo envanterindeki sayısal sütunlar okunamadı; ondalık ayracının "
            "nokta (.) olduğundan emin olun."
        )
    out = out[~invalid]

    if (out["quantity"] <= 0).all():
        raise DataValidationError("Filo envanterinde pozitif 'quantity' değeri yok.")
    out = out[out["quantity"] > 0]

    negative = out[(out["device_age_months"] < 0) | (out["unit_cost_try"] <= 0)]
    if not negative.empty:
        raise DataValidationError(
            "Filo envanterinde negatif cihaz yaşı veya sıfır/negatif birim maliyet "
            f"içeren {len(negative)} satır var; bunları düzeltip tekrar yükleyin."
        )

    # Tedarik süresi standart sapması: verilmemişse ortalamanın sabit bir
    # oranı varsayılır. Negatif değerler anlamsızdır, sıfıra çekilir.
    if "lead_time_std_days" in out.columns:
        fallback = out["lead_time_days"] * DEFAULT_LEAD_TIME_CV
        out["lead_time_std_days"] = out["lead_time_std_days"].fillna(fallback).clip(lower=0.0)
    else:
        out["lead_time_std_days"] = out["lead_time_days"] * DEFAULT_LEAD_TIME_CV

    return out.reset_index(drop=True)


def dataframe_to_records(df: pd.DataFrame, limit: int | None = None) -> list[dict]:
    """DataFrame'i JSON'a serileştirilebilir kayıt listesine çevirir."""
    subset = df.head(limit) if limit is not None else df
    return subset.to_dict(orient="records")
