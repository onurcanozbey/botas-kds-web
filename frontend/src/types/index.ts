/**
 * Backend Veri Sözleşmesi (TypeScript karşılıkları)
 * ==================================================
 *
 * Bu dosyadaki tipler, backend/app/schemas.py içindeki Pydantic modelleriyle
 * BİREBİR eşleşir. Backend'de bir alan değişirse burası da güncellenmelidir;
 * canlı şema http://localhost:8000/docs adresinden doğrulanabilir.
 */

// ---------------------------------------------------------------------------
// Girdi tarafı
// ---------------------------------------------------------------------------

export interface FailureRecord {
  hardware_type: string
  /** Arızaya kadar geçen süre (ay) */
  time_to_failure_months: number
}

export interface FleetRecord {
  hardware_type: string
  /** Kohortun yaşı (ay) */
  device_age_months: number
  /** Bu yaştaki cihaz adedi */
  quantity: number
  unit_cost_try: number
  /** Yıllık elde tutma maliyeti oranı, örn. 0.20 */
  holding_cost_rate: number
  order_cost_try: number
  lead_time_days: number
  current_spare_stock: number
  /** Tedarik süresi standart sapması (gün). Verilmezse ortalamanın %25'i varsayılır. */
  lead_time_std_days?: number | null
}

export interface AnalysisParameters {
  /** Hedef servis seviyesi (0.5 - 1.0 arası), güvenlik stoku için */
  service_level: number
  /** EOQ talep (D) girdisi için ufuk, ay */
  annual_horizon_months: number
  /** Risk eğrisinin çizileceği maksimum cihaz yaşı, ay */
  hazard_curve_max_age_months: number
}

// ---------------------------------------------------------------------------
// Çıktı tarafı
// ---------------------------------------------------------------------------

export type StockStatus = 'REORDER' | 'WARNING' | 'OK' | 'UNKNOWN'

export interface WeibullParams {
  hardware_type: string
  weibull_shape_k: number
  weibull_scale_lambda: number
  n_observations: number
  mean_time_to_failure_months: number
}

/** Sonuç tablosunun tek satırı: bir donanım türünün tam stok politikası. */
export interface DecisionRow {
  hardware_type: string
  display_name: string
  weibull_shape_k: number
  weibull_scale_lambda_months: number
  n_failure_observations: number
  fleet_size: number
  mean_fleet_age_months: number
  lead_time_days: number
  lead_time_std_days: number
  expected_failures_annual: number
  expected_failures_lead_time: number
  std_failures_lead_time: number
  service_level: number
  z_value: number
  economic_order_quantity: number
  safety_stock: number
  /**
   * Güvenlik stokunun belirsizlik kaynaklarına göre dökümü.
   * Tedarik süresi payı baskınsa çözüm daha fazla stok değil, tedarikçi
   * performansını iyileştirmek olabilir.
   */
  safety_stock_from_demand: number
  safety_stock_from_lead_time: number
  reorder_point: number
  /** Basit görünüm: min = ROP, max = ROP + Q*. */
  min_level: number
  max_level: number
  current_stock: number | null
  /** ROP - mevcut stok; pozitifse stok açığı var demektir. */
  stock_gap: number | null
  stock_status: StockStatus
  orders_per_year: number
  unit_cost_try: number
  order_cost_try: number
  holding_cost_per_unit_try: number
  annual_ordering_cost_try: number
  annual_holding_cost_try: number
  total_annual_cost_try: number
}

export interface HighestRisk {
  hardware_type: string
  display_name: string
  expected_failures_annual: number
}

export interface KpiSummary {
  hardware_type_count: number
  total_fleet_size: number
  total_expected_failures_annual: number
  total_safety_stock: number
  total_annual_cost_try: number
  reorder_triggered_count: number
  warning_count: number
  reorder_triggered_types: string[]
  highest_risk_type: HighestRisk | null
}

export interface HazardPoint {
  age_months: number
  hazard_rate: number
  reliability: number
}

export interface HazardCurve {
  hardware_type: string
  display_name: string
  weibull_shape_k: number
  weibull_scale_lambda_months: number
  points: HazardPoint[]
}

export interface CostPoint {
  order_quantity: number
  ordering_cost: number
  holding_cost: number
  total_cost: number
}

export interface EoqCurve {
  hardware_type: string
  display_name: string
  economic_order_quantity: number
  minimum_total_cost_try: number
  points: CostPoint[]
}

export interface CohortRow {
  hardware_type: string
  display_name: string
  device_age_months: number
  quantity: number
  failure_probability: number
  expected_failures: number
}

export interface AnalysisWarning {
  hardware_type: string | null
  message: string
}

/** POST /api/analyze yanıtı - dashboard'un ihtiyaç duyduğu her şey. */
export interface AnalyzeResponse {
  parameters: AnalysisParameters
  weibull_params: WeibullParams[]
  results: DecisionRow[]
  kpi: KpiSummary
  hazard_curves: HazardCurve[]
  eoq_curves: EoqCurve[]
  cohort_detail: CohortRow[]
  warnings: AnalysisWarning[]
}

// ---------------------------------------------------------------------------
// Veri yükleme / demo veri
// ---------------------------------------------------------------------------

export interface DatasetPreview {
  row_count: number
  columns: string[]
  preview: Record<string, unknown>[]
}

export interface SampleDataResponse {
  failure_history: FailureRecord[]
  fleet_inventory: FleetRecord[]
  failure_history_preview: DatasetPreview
  fleet_inventory_preview: DatasetPreview
}

export type DatasetKind = 'failure_history' | 'fleet_inventory'

export interface UploadResponse {
  dataset: DatasetKind
  filename: string
  row_count: number
  columns: string[]
  preview: Record<string, unknown>[]
  records: Record<string, unknown>[]
  dropped_rows: number
}

export interface HardwareProfile {
  hardware_type: string
  display_name: string
  shape: number
  scale: number
  unit_cost: number
  holding_cost_rate: number
  order_cost: number
  lead_time_days: number
}

/** Arayüzde bir veri setinin kaynağını ve boyutunu göstermek için. */
export interface DatasetMeta {
  source: 'demo' | 'upload'
  filename: string
  rowCount: number
  columns: string[]
  preview: Record<string, unknown>[]
}
