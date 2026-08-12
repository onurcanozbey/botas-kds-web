"""
Pydantic Şemaları (İstek / Yanıt Sözleşmeleri)
================================================

Bu dosya, backend ile frontend arasındaki veri sözleşmesini tanımlar.
FastAPI bu modellerden otomatik olarak OpenAPI şemasını üretir
(/docs), böylece frontend'deki TypeScript tipleri (src/types/index.ts)
buradaki alanlarla birebir eşleştirilebilir.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


# ---------------------------------------------------------------------------
# Girdi (input) modelleri
# ---------------------------------------------------------------------------

class FailureRecord(BaseModel):
    """Tek bir geçmiş arıza kaydı."""

    hardware_type: str = Field(..., min_length=1, description="Donanım türü anahtarı")
    time_to_failure_months: float = Field(
        ..., gt=0, description="Arızaya kadar geçen süre (ay)"
    )


class FleetRecord(BaseModel):
    """Filo envanterindeki tek bir yaş kohortu + maliyet parametreleri."""

    hardware_type: str = Field(..., min_length=1)
    device_age_months: float = Field(..., ge=0, description="Kohortun yaşı (ay)")
    quantity: float = Field(..., gt=0, description="Bu yaştaki cihaz adedi")
    unit_cost_try: float = Field(..., gt=0, description="Birim yedek parça maliyeti (TL)")
    holding_cost_rate: float = Field(
        ..., gt=0, le=5, description="Yıllık elde tutma maliyeti oranı (örn. 0.20)"
    )
    order_cost_try: float = Field(..., ge=0, description="Sipariş başına sabit maliyet (TL)")
    lead_time_days: float = Field(..., ge=0, description="Tedarik süresi (gün)")
    current_spare_stock: float = Field(..., ge=0, description="Mevcut yedek stok adedi")
    lead_time_std_days: float | None = Field(
        None,
        ge=0,
        description=(
            "Tedarik süresi standart sapması (gün). Verilmezse ortalamanın %25'i "
            "varsayılır; sıfır varsaymak tedarikçinin hiç gecikmediği anlamına "
            "gelirdi ve güvenlik stokunu sistematik olarak düşük hesaplardı."
        ),
    )


class AnalysisParameters(BaseModel):
    """Kullanıcının arayüzden ayarladığı hesaplama parametreleri."""

    service_level: float = Field(
        0.95, gt=0.5, lt=1.0, description="Hedef servis seviyesi (güvenlik stoku için)"
    )
    annual_horizon_months: float = Field(
        12.0, gt=0, le=60, description="EOQ talep (D) girdisi için ufuk, ay"
    )
    hazard_curve_max_age_months: float = Field(
        120.0, gt=0, le=360, description="Risk eğrisinin çizileceği maksimum yaş"
    )


class AnalyzeRequest(BaseModel):
    """POST /api/analyze gövdesi."""

    failure_history: list[FailureRecord] = Field(..., min_length=1)
    fleet_inventory: list[FleetRecord] = Field(..., min_length=1)
    parameters: AnalysisParameters = Field(default_factory=AnalysisParameters)


class SampleDataRequest(BaseModel):
    """POST /api/sample-data gövdesi (demo veri üretimi)."""

    n_samples_per_type: int = Field(
        250, ge=30, le=2000, description="Donanım türü başına sentetik arıza kaydı sayısı"
    )
    seed: int = Field(42, ge=0, le=1_000_000, description="Tekrarlanabilirlik tohumu")


# ---------------------------------------------------------------------------
# Çıktı (output) modelleri
# ---------------------------------------------------------------------------

StockStatusLiteral = Literal["REORDER", "WARNING", "OK", "UNKNOWN"]


class WeibullParams(BaseModel):
    hardware_type: str
    weibull_shape_k: float
    weibull_scale_lambda: float
    n_observations: int
    mean_time_to_failure_months: float


class DecisionRow(BaseModel):
    """Sonuç tablosunun tek satırı: bir donanım türünün tam stok politikası."""

    model_config = ConfigDict(extra="forbid")

    hardware_type: str
    display_name: str
    weibull_shape_k: float
    weibull_scale_lambda_months: float
    n_failure_observations: int
    fleet_size: int
    mean_fleet_age_months: float
    lead_time_days: float
    lead_time_std_days: float
    expected_failures_annual: float
    expected_failures_lead_time: float
    std_failures_lead_time: float
    service_level: float
    z_value: float
    economic_order_quantity: float
    safety_stock: float
    #: Güvenlik stokunun belirsizlik kaynaklarına göre dökümü. Tedarik
    #: süresi payı baskınsa çözüm daha fazla stok değil, tedarikçi
    #: performansını iyileştirmek olabilir.
    safety_stock_from_demand: float
    safety_stock_from_lead_time: float
    reorder_point: float
    #: Basit görünüm: min = ROP, max = ROP + Q*.
    min_level: float
    max_level: float
    current_stock: float | None
    stock_gap: float | None
    stock_status: StockStatusLiteral
    orders_per_year: float
    unit_cost_try: float
    order_cost_try: float
    holding_cost_per_unit_try: float
    annual_ordering_cost_try: float
    annual_holding_cost_try: float
    total_annual_cost_try: float


class HighestRisk(BaseModel):
    hardware_type: str
    display_name: str
    expected_failures_annual: float


class KpiSummary(BaseModel):
    """Dashboard üstündeki özet kartların veri kaynağı."""

    hardware_type_count: int
    total_fleet_size: int
    total_expected_failures_annual: float
    total_safety_stock: float
    total_annual_cost_try: float
    reorder_triggered_count: int
    warning_count: int
    reorder_triggered_types: list[str]
    highest_risk_type: HighestRisk | None


class HazardPoint(BaseModel):
    age_months: float
    hazard_rate: float
    reliability: float


class HazardCurve(BaseModel):
    hardware_type: str
    display_name: str
    weibull_shape_k: float
    weibull_scale_lambda_months: float
    points: list[HazardPoint]


class CostPoint(BaseModel):
    order_quantity: float
    ordering_cost: float
    holding_cost: float
    total_cost: float


class EoqCurve(BaseModel):
    hardware_type: str
    display_name: str
    economic_order_quantity: float
    minimum_total_cost_try: float
    points: list[CostPoint]


class CohortRow(BaseModel):
    hardware_type: str
    display_name: str
    device_age_months: int
    quantity: int
    failure_probability: float
    expected_failures: float


class AnalysisWarning(BaseModel):
    hardware_type: str | None
    message: str


class AnalyzeResponse(BaseModel):
    """POST /api/analyze yanıtı - dashboard'un ihtiyaç duyduğu her şey."""

    parameters: AnalysisParameters
    weibull_params: list[WeibullParams]
    results: list[DecisionRow]
    kpi: KpiSummary
    hazard_curves: list[HazardCurve]
    eoq_curves: list[EoqCurve]
    cohort_detail: list[CohortRow]
    warnings: list[AnalysisWarning]


class DatasetPreview(BaseModel):
    """Yüklenen/üretilen bir veri setinin arayüzde gösterilecek özeti."""

    row_count: int
    columns: list[str]
    preview: list[dict]


class SampleDataResponse(BaseModel):
    failure_history: list[FailureRecord]
    fleet_inventory: list[FleetRecord]
    failure_history_preview: DatasetPreview
    fleet_inventory_preview: DatasetPreview


class UploadResponse(BaseModel):
    """Tek bir dosya yüklemesinin sonucu."""

    dataset: Literal["failure_history", "fleet_inventory"]
    filename: str
    row_count: int
    columns: list[str]
    preview: list[dict]
    records: list[dict]
    dropped_rows: int = 0


class HardwareProfile(BaseModel):
    hardware_type: str
    display_name: str
    shape: float
    scale: float
    unit_cost: float
    holding_cost_rate: float
    order_cost: float
    lead_time_days: int


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: str
    version: str


class ErrorResponse(BaseModel):
    detail: str
