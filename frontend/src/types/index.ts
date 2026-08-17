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

// ===========================================================================
// KALICILIK DESTEKLİ SÜRÜM (v2)
// ===========================================================================
//
// Yukarıdakiler CSV tabanlı tek kategorili akışın tipleridir ve korunur.
// Aşağıdakiler backend/app/schemas.py'deki v2 bölümüyle birebir eşleşir.

// --- Kimlik ----------------------------------------------------------------

export type UserRole = 'SUPER_ADMIN' | 'SITE_ADMIN' | 'USER' | 'VIEWER'
export type UserStatus = 'PENDING' | 'ACTIVE' | 'REJECTED' | 'SUSPENDED'

export interface UserProfile {
  id: number
  username: string
  full_name: string
  email: string | null
  title: string | null
  role: UserRole
  role_label: string
  status: UserStatus
  site_id: number | null
  site_code: string | null
  site_name: string | null
  /** Yönetim işlemi yapabilir mi (talep karşılama, sipariş yürütme). */
  is_admin: boolean
  /** Tüm yerleşkeleri görebilir mi. */
  is_super_admin: boolean
  /** Yalnızca kendi yerleşkesiyle sınırlı mı. */
  is_site_scoped: boolean
}

export type InventoryPolicyCode =
  | 'WEIBULL_EOQ'
  | 'NEWSVENDOR_FEFO'
  | 'EOQ_PERIODIC'
  | 'MINMAX_CRITICAL'
  | 'MRP_LITE'

export type DemandModelCode = 'WEIBULL' | 'MOVING_AVERAGE' | 'WEIGHTED_MOVING_AVERAGE'

/** Yöneticinin bir hesap açması. Kayıt (self-service) akışı kaldırıldı. */
export interface UserCreateRequest {
  username: string
  full_name: string
  password: string
  role: UserRole
  email?: string | null
  /** Saha kullanıcısı ve yerleşke yöneticisi için zorunlu. */
  site_id?: number | null
  title?: string | null
  phone?: string | null
}

/** Mevcut hesabın güncellenmesi; `password` doluysa şifre sıfırlanır. */
export interface UserUpdateRequest {
  full_name?: string
  email?: string | null
  title?: string | null
  phone?: string | null
  role?: UserRole
  site_id?: number
  status?: UserStatus
  password?: string
}

export interface ManagedUser {
  id: number
  username: string
  full_name: string
  email: string | null
  title: string | null
  phone: string | null
  role: UserRole
  role_label: string
  status: UserStatus
  status_label: string
  site_id: number | null
  site_name: string | null
  created_at: string
  last_login_at: string | null
  /** Hesabı açan/güncelleyen yönetici. */
  reviewed_by: string | null
  reviewed_at: string | null
  review_note: string | null
}


export interface TokenResponse {
  access_token: string
  token_type: 'bearer'
  user: UserProfile
}

// --- Referans --------------------------------------------------------------

export type SiteType =
  | 'GENEL_MUDURLUK'
  | 'DAIRE_BASKANLIGI'
  | 'BOLGE_MUDURLUGU'
  | 'ISLETME_MUDURLUGU'
  | 'TERMINAL'
  | 'BAGLI_ORTAKLIK'
  | 'ISTIRAK'
  | 'OFIS'
  | 'PROJE_BIRIMI'

/** Kurum şemasındaki üst düzey grup — birim türünden türetilir. */
export type OrgGroup = 'MERKEZ' | 'SAHA' | 'ORTAKLIK'

export interface Site {
  id: number
  code: string
  name: string
  site_type: SiteType
  site_type_label: string
  city: string | null
  district: string | null
  /** "Ceyhan / Adana" biçiminde konum etiketi. */
  location: string
  description: string | null
  is_active: boolean
  /** Kurum şemasındaki üst düzey grup. Sunucuda türden türetilir. */
  org_group: OrgGroup
  org_group_label: string
}

export interface CategoryInfo {
  category: string
  label: string
  /** Pasifleştirilmiş kategori yeni kalemde seçilemez. */
  is_active: boolean
  /** Kodda tanımlı kategori mi? Yerleşikler pasifleştirilemez. */
  is_builtin: boolean
  policy: string
  policy_label: string
  policy_rationale: string
  review_policy: 'CONTINUOUS' | 'PERIODIC'
  review_policy_label: string
  default_demand_model: string
  item_count: number
}

// --- Katalog ---------------------------------------------------------------

export type CriticalityClass = 'VITAL' | 'ESSENTIAL' | 'DESIRABLE'
export type AbcClass = 'A' | 'B' | 'C'

export interface CatalogItem {
  id: number
  code: string
  display_name: string
  category: string
  subcategory: string | null
  item: string | null
  unit_cost_try: number
  holding_cost_rate: number
  order_cost_try: number
  lead_time_days: number
  lead_time_std_days: number
  demand_model_type: string | null
  shelf_life_days: number | null
  criticality_class: CriticalityClass
  weibull_shape_k: number | null
  weibull_scale_lambda: number | null
  abc_class: AbcClass | null
  is_active: boolean
}

export type CatalogItemCreate = Omit<
  CatalogItem,
  'id' | 'abc_class' | 'is_active' | 'weibull_shape_k' | 'weibull_scale_lambda'
> & {
  weibull_shape_k?: number | null
  weibull_scale_lambda?: number | null
}

export type CatalogItemUpdate = Partial<Omit<CatalogItem, 'id' | 'code'>>

// --- Kategori parametreleri ------------------------------------------------

export interface CategoryParameter {
  category: string
  label: string
  service_level: number
  review_policy: 'CONTINUOUS' | 'PERIODIC'
  review_period_days: number | null
  default_order_cost_try: number | null
  default_holding_cost_rate: number | null
  default_lead_time_days: number | null
  default_lead_time_std_days: number | null
  underage_cost_try: number | null
  overage_cost_try: number | null
  annual_horizon_months: number
}

export type CategoryParameterUpdate = Partial<
  Omit<CategoryParameter, 'category'>
> & {
  /** Kategorinin hesaplama motoru. */
  policy?: InventoryPolicyCode
  default_demand_model?: DemandModelCode
  /** Pasifleştirme; fiziksel silme yok. */
  is_active?: boolean
}

// --- Stok ------------------------------------------------------------------

export interface InventoryRow {
  site_id: number
  site_code: string
  site_name: string
  catalog_id: number
  code: string
  display_name: string
  category: string
  quantity_on_hand: number
  unit_cost_try: number
  stock_value_try: number
}

export interface StockEntryRequest {
  site_id: number
  catalog_id: number
  quantity: number
  unit_cost_try?: number | null
  order_id?: number | null
  note?: string | null
}

export interface StockEntryResponse {
  site_code: string
  code: string
  display_name: string
  previous_quantity: number
  added_quantity: number
  new_quantity: number
  closed_order_id: number | null
  message: string
}

// --- Siparişler ------------------------------------------------------------

export type OrderStatus = 'SUGGESTED' | 'PLACED' | 'RECEIVED' | 'CANCELLED'

export interface Order {
  id: number
  site_id: number
  site_code: string
  catalog_id: number
  code: string
  display_name: string
  category: string
  criticality_class: CriticalityClass
  status: OrderStatus
  status_label: string
  /** Bu durumdan gidilebilecek durumlar — düğmeler bundan üretilir. */
  allowed_transitions: OrderStatus[]
  quantity: number
  unit_cost_try: number | null
  total_value_try: number | null
  reorder_point_at_creation: number | null
  stock_at_creation: number | null
  suggested_at: string
  placed_at: string | null
  received_at: string | null
  cancelled_at: string | null
  note: string | null
  created_by: string | null
}

export interface OrderBoardColumn {
  status: OrderStatus
  label: string
  orders: Order[]
  total_value_try: number
}

export interface OrderBoard {
  columns: OrderBoardColumn[]
  open_order_count: number
  total_open_value_try: number
}

export interface OrderGenerateResponse {
  created: Order[]
  skipped_existing: number
  message: string
}

export interface OrderResetResponse {
  cancelled_count: number
  message: string
}

// --- Olaylar ve kök neden --------------------------------------------------

export type RootCause = 'INSAN' | 'YONTEM' | 'MALZEME' | 'MAKINE' | 'OLCUM'
export type EventType = 'STOCKOUT' | 'DELAY' | 'QUALITY' | 'EXPIRY'

export interface StockoutEvent {
  id: number
  site_id: number
  site_code: string
  catalog_id: number | null
  code: string | null
  display_name: string | null
  category: string
  event_type: EventType
  event_type_label: string
  root_cause: RootCause
  root_cause_label: string
  occurred_at: string
  note: string | null
  reported_by: string | null
}

export interface StockoutEventCreate {
  site_id: number
  catalog_id?: number | null
  category: string
  event_type: EventType
  root_cause: RootCause
  occurred_at?: string | null
  note?: string | null
}

export interface ParetoBar {
  root_cause: string
  label: string
  count: number
  share: number
  cumulative_share: number
}

export interface ParetoResponse {
  bars: ParetoBar[]
  total_events: number
  /** Olayların %80'ini açıklayan kök nedenler (hayati azınlık). */
  vital_few: string[]
  by_event_type: Record<string, number>
}

// --- Katalog analizi -------------------------------------------------------

export interface ItemDecision {
  code: string
  display_name: string
  category: string
  subcategory: string | null
  site_code: string | null
  site_name: string | null

  policy: string
  policy_label: string
  review_policy: string
  demand_model_type: string
  policy_rationale: string
  policy_overridden_by_criticality: boolean

  expected_demand_annual: number
  expected_demand_lead_time: number
  demand_std_lead_time: number

  service_level: number
  z_value: number
  safety_stock: number
  reorder_point: number
  min_level: number
  max_level: number
  suggested_order_quantity: number

  current_stock: number | null
  stock_gap: number | null
  stock_status: StockStatus

  unit_cost_try: number
  annual_usage_value_try: number
  total_annual_cost_try: number

  criticality_class: CriticalityClass
  criticality_label: string
  abc_class: AbcClass | null
  priority: number | null
  priority_label: string | null

  lead_time_days: number
  lead_time_std_days: number
  shelf_life_days: number | null

  /** Politikaya özgü ek alanlar (kritik oran, atık tahmini vb.). */
  extras: Record<string, unknown>
  warnings: string[]
}

export interface CatalogKpi {
  item_count: number
  site_count: number
  category_count: number
  total_stock_value_try: number
  total_annual_cost_try: number
  total_expected_demand_annual: number
  reorder_triggered_count: number
  warning_count: number
  /** Stok açığı olan HAYATİ kalemler — ABC'de C olsalar bile en öncelikli. */
  vital_at_risk_count: number
  reorder_triggered_items: Array<{
    code: string
    display_name: string
    site_code: string | null
    suggested_order_quantity: number
    criticality_class: CriticalityClass
  }>
}

export interface AbcBucket {
  item_count: number
  item_share: number
  value: number
  value_share: number
}

export interface CatalogAnalysis {
  site_code: string | null
  decisions: ItemDecision[]
  kpi: CatalogKpi
  abc_distribution: Record<string, AbcBucket>
  abc_curve: Array<Record<string, unknown>>
  warnings: string[]
}

export interface SiteSummary {
  site_code: string
  site_name: string
  item_count: number
  stock_value_try: number
  reorder_triggered_count: number
  vital_at_risk_count: number
  open_order_count: number
}

export interface OverviewResponse {
  kpi: CatalogKpi
  abc_distribution: Record<string, AbcBucket>
  sites: SiteSummary[]
  open_order_count: number
  total_open_order_value_try: number
}

// --- Denetim izi -----------------------------------------------------------

export interface AuditLogEntry {
  id: number
  at: string
  username: string
  action: string
  entity_type: string
  entity_id: string | null
  detail: string | null
}


// --- Talepler (ticket) -----------------------------------------------------

export type TicketType =
  | 'STOCK_SHORTAGE'
  | 'NEW_REQUEST'
  | 'FAULT_REPORT'
  | 'QUALITY_ISSUE'

export type TicketUrgency = 'LOW' | 'NORMAL' | 'HIGH' | 'CRITICAL'

export type TicketStatus =
  | 'OPEN'
  | 'IN_REVIEW'
  | 'ORDERED'
  | 'RESOLVED'
  | 'REJECTED'
  | 'CLOSED'

export interface TicketMessage {
  id: number
  author_username: string
  author_name: string
  author_is_admin: boolean
  body: string
  is_internal: boolean
  is_system: boolean
  created_at: string
}

export interface Ticket {
  id: number
  site_id: number
  site_code: string
  site_name: string

  catalog_id: number | null
  item_code: string | null
  item_name: string | null
  item_description: string | null
  category: string | null

  created_by_username: string
  created_by_name: string
  assigned_to_name: string | null

  ticket_type: TicketType
  ticket_type_label: string
  urgency: TicketUrgency
  urgency_label: string
  status: TicketStatus
  status_label: string
  /** Bu durumdan gidilebilecek durumlar — düğmeler bundan üretilir. */
  allowed_transitions: TicketStatus[]

  title: string
  description: string | null
  quantity_requested: number | null

  order_id: number | null
  resolution_note: string | null

  created_at: string
  first_response_at: string | null
  resolved_at: string | null
  /** İlk yanıta kadar geçen süre (saat); henüz yanıtlanmadıysa null. */
  response_hours: number | null
  /** Talebin açık kalma süresi (saat). */
  age_hours: number

  message_count: number
}

export interface TicketDetail extends Ticket {
  messages: TicketMessage[]
}

export interface TicketCreateRequest {
  title: string
  ticket_type: TicketType
  urgency: TicketUrgency
  description?: string | null
  catalog_id?: number | null
  item_description?: string | null
  quantity_requested?: number | null
}

export interface TicketResolveRequest {
  to_status: TicketStatus
  note?: string | null
  order_quantity?: number | null
}

export interface TicketQueueSummary {
  open_count: number
  unanswered_count: number
  critical_count: number
  average_response_hours: number | null
  oldest_open_hours: number | null
}

export interface TicketOptions {
  types: Array<{ value: TicketType; label: string }>
  urgencies: Array<{ value: TicketUrgency; label: string }>
  statuses: Array<{ value: TicketStatus; label: string; next: TicketStatus[] }>
}


// --- Bildirim rozetleri ----------------------------------------------------

/**
 * Navigasyondaki rozetlerin kaynağı. Her alan "burada SENDEN bir eylem
 * bekleniyor" anlamına gelir; yalnızca açık iş sayısı değildir.
 */
export interface NotificationCounts {
  /** Hiç yanıt almamış açık talepler (Talep Kuyruğu) — seçili yerleşkede. */
  unanswered_tickets: number
  /** Karar bekleyen sipariş önerileri (Sipariş Takip) — seçili yerleşkede. */
  orders_awaiting_action: number
  /** Sunucuda toplanır; istemcinin ayrı bir toplama kuralı olmaması için. */
  total: number
  /** Yetkide olup seçili yerleşke filtresinin dışında kalan bekleyen iş. */
  outside_scope: number
}

// --- Kategori ve bölge yönetimi --------------------------------------------

export interface CategoryCreateRequest {
  /** Kalem kayıtlarında saklanan değişmez kod. */
  category: string
  /** Arayüzde görünen Türkçe ad. */
  label: string
  /** Bu kategorinin hesaplama motoru — zorunlu bir tercih. */
  policy: InventoryPolicyCode
  default_demand_model?: DemandModelCode
  service_level?: number
  review_policy?: 'CONTINUOUS' | 'PERIODIC' | null
  review_period_days?: number | null
  default_order_cost_try?: number | null
  default_holding_cost_rate?: number | null
  default_lead_time_days?: number | null
  default_lead_time_std_days?: number | null
  annual_horizon_months?: number
}

export interface SiteCreateRequest {
  code: string
  name: string
  site_type: SiteType
  city?: string | null
  district?: string | null
  description?: string | null
}

export interface SiteUpdateRequest {
  name?: string
  site_type?: SiteType
  city?: string | null
  district?: string | null
  description?: string | null
  is_active?: boolean
}
