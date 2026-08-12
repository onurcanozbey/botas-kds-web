"""
Pydantic Şemaları (İstek / Yanıt Sözleşmeleri)
================================================

Bu dosya, backend ile frontend arasındaki veri sözleşmesini tanımlar.
FastAPI bu modellerden otomatik olarak OpenAPI şemasını üretir
(/docs), böylece frontend'deki TypeScript tipleri (src/types/index.ts)
buradaki alanlarla birebir eşleştirilebilir.
"""

from __future__ import annotations

from datetime import datetime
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


# ===========================================================================
# KALICILIK DESTEKLİ SÜRÜM (v2) ŞEMALARI
# ===========================================================================
#
# Yukarıdakiler CSV tabanlı tek kategorili akışın sözleşmesidir ve olduğu
# gibi korunur. Aşağıdakiler veritabanı destekli çok kategorili akışa aittir.


# ---------------------------------------------------------------------------
# Kimlik
# ---------------------------------------------------------------------------

class UserProfile(BaseModel):
    username: str
    full_name: str
    role: Literal["ADMIN", "VIEWER"]
    role_label: str
    is_admin: bool


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"]
    user: UserProfile


# ---------------------------------------------------------------------------
# Referans veriler
# ---------------------------------------------------------------------------

class SiteOut(BaseModel):
    id: int
    code: str
    name: str
    description: str | None
    is_active: bool


class CategoryInfo(BaseModel):
    """Kategori ve ona atanmış politika profili."""

    category: str
    label: str
    policy: str
    policy_label: str
    policy_rationale: str
    review_policy: str
    review_policy_label: str
    default_demand_model: str
    item_count: int


# ---------------------------------------------------------------------------
# Katalog
# ---------------------------------------------------------------------------

class CatalogItemBase(BaseModel):
    code: str = Field(..., min_length=1, max_length=64)
    display_name: str = Field(..., min_length=1, max_length=120)
    category: str = Field(..., min_length=1)
    subcategory: str | None = None
    item: str | None = None
    unit_cost_try: float = Field(..., gt=0)
    holding_cost_rate: float = Field(..., gt=0, le=5)
    order_cost_try: float = Field(..., ge=0)
    lead_time_days: float = Field(..., ge=0)
    lead_time_std_days: float = Field(0.0, ge=0)
    demand_model_type: str | None = None
    shelf_life_days: int | None = Field(None, gt=0)
    criticality_class: Literal["VITAL", "ESSENTIAL", "DESIRABLE"] = "ESSENTIAL"


class CatalogItemCreate(CatalogItemBase):
    weibull_shape_k: float | None = Field(None, gt=0)
    weibull_scale_lambda: float | None = Field(None, gt=0)


class CatalogItemUpdate(BaseModel):
    """Kısmi güncelleme — yalnızca gönderilen alanlar değişir."""

    display_name: str | None = Field(None, min_length=1, max_length=120)
    category: str | None = None
    subcategory: str | None = None
    item: str | None = None
    unit_cost_try: float | None = Field(None, gt=0)
    holding_cost_rate: float | None = Field(None, gt=0, le=5)
    order_cost_try: float | None = Field(None, ge=0)
    lead_time_days: float | None = Field(None, ge=0)
    lead_time_std_days: float | None = Field(None, ge=0)
    demand_model_type: str | None = None
    shelf_life_days: int | None = Field(None, gt=0)
    criticality_class: Literal["VITAL", "ESSENTIAL", "DESIRABLE"] | None = None
    weibull_shape_k: float | None = Field(None, gt=0)
    weibull_scale_lambda: float | None = Field(None, gt=0)
    is_active: bool | None = None


class CatalogItemOut(CatalogItemBase):
    id: int
    weibull_shape_k: float | None
    weibull_scale_lambda: float | None
    abc_class: str | None
    is_active: bool


# ---------------------------------------------------------------------------
# Kategori parametreleri
# ---------------------------------------------------------------------------

class CategoryParameterOut(BaseModel):
    category: str
    label: str
    service_level: float
    review_policy: Literal["CONTINUOUS", "PERIODIC"]
    review_period_days: int | None
    default_order_cost_try: float | None
    default_holding_cost_rate: float | None
    default_lead_time_days: float | None
    default_lead_time_std_days: float | None
    underage_cost_try: float | None
    overage_cost_try: float | None
    annual_horizon_months: float


class CategoryParameterUpdate(BaseModel):
    service_level: float | None = Field(None, gt=0.5, lt=1.0)
    review_policy: Literal["CONTINUOUS", "PERIODIC"] | None = None
    review_period_days: int | None = Field(None, gt=0, le=365)
    default_order_cost_try: float | None = Field(None, ge=0)
    default_holding_cost_rate: float | None = Field(None, gt=0, le=5)
    default_lead_time_days: float | None = Field(None, ge=0)
    default_lead_time_std_days: float | None = Field(None, ge=0)
    underage_cost_try: float | None = Field(None, ge=0)
    overage_cost_try: float | None = Field(None, ge=0)
    annual_horizon_months: float | None = Field(None, gt=0, le=60)


# ---------------------------------------------------------------------------
# Stok
# ---------------------------------------------------------------------------

class InventoryRow(BaseModel):
    site_id: int
    site_code: str
    site_name: str
    catalog_id: int
    code: str
    display_name: str
    category: str
    quantity_on_hand: float
    unit_cost_try: float
    stock_value_try: float


class StockEntryRequest(BaseModel):
    """Yeni stok girişi formu."""

    site_id: int = Field(..., gt=0)
    catalog_id: int = Field(..., gt=0)
    quantity: float = Field(
        ..., gt=0, description="Girilen miktar pozitif olmalıdır."
    )
    unit_cost_try: float | None = Field(
        None, gt=0, description="Verilirse katalogdaki birim maliyet güncellenir."
    )
    order_id: int | None = Field(
        None, gt=0, description="İlişkili sipariş; verilirse Teslim Alındı'ya çekilir."
    )
    note: str | None = Field(None, max_length=500)


class StockEntryResponse(BaseModel):
    site_code: str
    code: str
    display_name: str
    previous_quantity: float
    added_quantity: float
    new_quantity: float
    closed_order_id: int | None
    message: str


# ---------------------------------------------------------------------------
# Siparişler
# ---------------------------------------------------------------------------

OrderStatusLiteral = Literal["SUGGESTED", "PLACED", "RECEIVED", "CANCELLED"]


class OrderOut(BaseModel):
    id: int
    site_id: int
    site_code: str
    catalog_id: int
    code: str
    display_name: str
    category: str
    criticality_class: str
    status: OrderStatusLiteral
    status_label: str
    #: Bu durumdan gidilebilecek durumlar — arayüz düğmelerini bundan üretir.
    allowed_transitions: list[str]
    quantity: float
    unit_cost_try: float | None
    total_value_try: float | None
    reorder_point_at_creation: float | None
    stock_at_creation: float | None
    suggested_at: datetime
    placed_at: datetime | None
    received_at: datetime | None
    cancelled_at: datetime | None
    note: str | None
    created_by: str | None


class OrderCreate(BaseModel):
    site_id: int = Field(..., gt=0)
    catalog_id: int = Field(..., gt=0)
    quantity: float = Field(..., gt=0)
    note: str | None = Field(None, max_length=500)


class OrderTransitionRequest(BaseModel):
    to_status: OrderStatusLiteral
    note: str | None = Field(None, max_length=500)


class OrderGenerateResponse(BaseModel):
    created: list[OrderOut]
    skipped_existing: int
    message: str


class OrderBoardColumn(BaseModel):
    status: OrderStatusLiteral
    label: str
    orders: list[OrderOut]
    total_value_try: float


class OrderBoard(BaseModel):
    """Kanban panosunun tamamı."""

    columns: list[OrderBoardColumn]
    open_order_count: int
    total_open_value_try: float


# ---------------------------------------------------------------------------
# Olaylar ve kök neden
# ---------------------------------------------------------------------------

RootCauseLiteral = Literal["INSAN", "YONTEM", "MALZEME", "MAKINE", "OLCUM"]
EventTypeLiteral = Literal["STOCKOUT", "DELAY", "QUALITY", "EXPIRY"]


class StockoutEventCreate(BaseModel):
    site_id: int = Field(..., gt=0)
    catalog_id: int | None = Field(None, gt=0)
    category: str = Field(..., min_length=1)
    event_type: EventTypeLiteral = "STOCKOUT"
    root_cause: RootCauseLiteral
    occurred_at: datetime | None = None
    note: str | None = Field(None, max_length=1000)


class StockoutEventOut(BaseModel):
    id: int
    site_id: int
    site_code: str
    catalog_id: int | None
    code: str | None
    display_name: str | None
    category: str
    event_type: EventTypeLiteral
    event_type_label: str
    root_cause: RootCauseLiteral
    root_cause_label: str
    occurred_at: datetime
    note: str | None
    reported_by: str | None


class ParetoBar(BaseModel):
    root_cause: str
    label: str
    count: int
    share: float
    cumulative_share: float


class ParetoResponse(BaseModel):
    """Kök neden Pareto analizi — sayısal seri; çizim frontend'de."""

    bars: list[ParetoBar]
    total_events: int
    #: Olayların %80'ini açıklayan kök nedenler (hayati azınlık).
    vital_few: list[str]
    by_event_type: dict[str, int]


# ---------------------------------------------------------------------------
# Katalog analizi (çok kategorili)
# ---------------------------------------------------------------------------

class ItemDecisionOut(BaseModel):
    code: str
    display_name: str
    category: str
    subcategory: str | None
    site_code: str | None
    site_name: str | None

    policy: str
    policy_label: str
    review_policy: str
    demand_model_type: str
    policy_rationale: str
    policy_overridden_by_criticality: bool

    expected_demand_annual: float
    expected_demand_lead_time: float
    demand_std_lead_time: float

    service_level: float
    z_value: float
    safety_stock: float
    reorder_point: float
    min_level: float
    max_level: float
    suggested_order_quantity: float

    current_stock: float | None
    stock_gap: float | None
    stock_status: StockStatusLiteral

    unit_cost_try: float
    annual_usage_value_try: float
    total_annual_cost_try: float

    criticality_class: str
    criticality_label: str
    abc_class: str | None
    priority: int | None
    priority_label: str | None

    lead_time_days: float
    lead_time_std_days: float
    shelf_life_days: int | None

    extras: dict
    warnings: list[str]


class CatalogKpi(BaseModel):
    item_count: int
    site_count: int
    category_count: int
    total_stock_value_try: float
    total_annual_cost_try: float
    total_expected_demand_annual: float
    reorder_triggered_count: int
    warning_count: int
    #: Stok açığı olan HAYATİ kalemler — ABC'de C sınıfı olsalar bile
    #: en yüksek önceliklidir (ör. baret).
    vital_at_risk_count: int
    reorder_triggered_items: list[dict]


class AbcBucket(BaseModel):
    item_count: int
    item_share: float
    value: float
    value_share: float


class CatalogAnalysisResponse(BaseModel):
    site_code: str | None
    decisions: list[ItemDecisionOut]
    kpi: CatalogKpi
    abc_distribution: dict[str, AbcBucket]
    abc_curve: list[dict]
    warnings: list[str]


class SiteSummary(BaseModel):
    site_code: str
    site_name: str
    item_count: int
    stock_value_try: float
    reorder_triggered_count: int
    vital_at_risk_count: int
    open_order_count: int


class OverviewResponse(BaseModel):
    """Genel Özet — tüm yerleşkelerin birleşik görünümü."""

    kpi: CatalogKpi
    abc_distribution: dict[str, AbcBucket]
    sites: list[SiteSummary]
    open_order_count: int
    total_open_order_value_try: float


# ---------------------------------------------------------------------------
# Denetim izi
# ---------------------------------------------------------------------------

class AuditLogOut(BaseModel):
    id: int
    at: datetime
    username: str
    action: str
    entity_type: str
    entity_id: str | None
    detail: str | None
