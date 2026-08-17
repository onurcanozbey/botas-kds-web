/**
 * HTTP İstemcisi (axios)
 * ========================
 *
 * Backend ile tüm iletişim buradan geçer. Amaç, bileşenlerin doğrudan axios
 * bilmemesi: her uç nokta için tipli bir fonksiyon açığa çıkarılır ve hatalar
 * kullanıcıya gösterilebilir Türkçe mesajlara normalize edilir.
 *
 * Adres çözümü:
 *   - Geliştirmede VITE_API_BASE_URL boş bırakılır; istekler göreli '/api'
 *     yoluna gider ve Vite proxy'si bunu FastAPI'ye iletir (CORS yok).
 *   - Ayrı bir sunucuya bağlanmak için .env.local içinde VITE_API_BASE_URL
 *     tanımlanır.
 */

import axios, { AxiosError } from 'axios'
import type {
  AnalysisParameters,
  AnalyzeResponse,
  AuditLogEntry,
  CatalogAnalysis,
  CatalogItem,
  CatalogItemCreate,
  CatalogItemUpdate,
  CategoryInfo,
  CategoryParameter,
  CategoryParameterUpdate,
  DatasetKind,
  FailureRecord,
  FleetRecord,
  HardwareProfile,
  InventoryRow,
  NotificationCounts,
  Order,
  OrderBoard,
  OrderGenerateResponse,
  OrderResetResponse,
  OrderStatus,
  OverviewResponse,
  ParetoResponse,
  SampleDataResponse,
  Site,
  StockEntryRequest,
  StockEntryResponse,
  StockoutEvent,
  StockoutEventCreate,
  CategoryCreateRequest,
  ManagedUser,
  SiteCreateRequest,
  SiteUpdateRequest,
  Ticket,
  TicketCreateRequest,
  TicketDetail,
  TicketOptions,
  TicketQueueSummary,
  TicketResolveRequest,
  TicketStatus,
  TokenResponse,
  UploadResponse,
  UserCreateRequest,
  UserProfile,
  UserUpdateRequest,
} from '../types'

const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? ''

export const http = axios.create({
  baseURL: `${BASE_URL}/api`,
  timeout: 60_000,
  // Content-Type BURADA sabitlenmez. Örnek düzeyinde
  // 'application/json' verildiğinde axios bunu FormData gövdelerinde de
  // koruyor; multipart sınır değeri (boundary) hiç yazılmadığı için sunucu
  // gövdeyi çözemiyor ve dosya yükleme 422 "file: Field required" ile
  // düşüyordu. Axios, gövde türüne göre doğru başlığı zaten kendisi
  // seçiyor: düz nesne için JSON, FormData için boundary'li multipart.
})

/**
 * Oturum jetonunu tüm isteklere ekler.
 *
 * Araya girici (interceptor) yerine doğrudan varsayılan başlık kullanılıyor:
 * jeton tek bir yerde tutulduğundan her istekte yeniden okunmasına gerek yok
 * ve `undefined` atandığında başlık tamamen kalkıyor.
 */
export function setAuthToken(token: string | null): void {
  if (token) {
    http.defaults.headers.common.Authorization = `Bearer ${token}`
  } else {
    delete http.defaults.headers.common.Authorization
  }
}

/** FastAPI'nin döndürdüğü hata gövdelerini tek bir okunabilir mesaja indirger. */
export function toErrorMessage(error: unknown): string {
  if (!axios.isAxiosError(error)) {
    return error instanceof Error ? error.message : 'Bilinmeyen bir hata oluştu.'
  }

  const axiosError = error as AxiosError<{ detail?: unknown }>

  if (axiosError.code === 'ECONNABORTED') {
    return 'İstek zaman aşımına uğradı. Veri seti çok büyük olabilir.'
  }
  if (!axiosError.response) {
    return (
      'Backend sunucusuna ulaşılamıyor. ' +
      'backend klasöründe `uvicorn app.main:app --reload` komutunun çalıştığından emin olun.'
    )
  }

  const detail = axiosError.response.data?.detail

  if (typeof detail === 'string') return detail

  // Pydantic doğrulama hataları bir dizi olarak gelir.
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => {
        const entry = item as { loc?: unknown[]; msg?: string }
        const field = Array.isArray(entry.loc) ? entry.loc.slice(1).join('.') : ''
        return field ? `${field}: ${entry.msg ?? ''}` : (entry.msg ?? '')
      })
      .filter(Boolean)
    if (messages.length > 0) return messages.join(' · ')
  }

  return `Sunucu hatası (${axiosError.response.status}).`
}

// ---------------------------------------------------------------------------
// Uç noktalar
// ---------------------------------------------------------------------------

export async function fetchHealth(): Promise<{ status: string; version: string }> {
  const { data } = await http.get('/health')
  return data
}

export async function fetchHardwareProfiles(): Promise<HardwareProfile[]> {
  const { data } = await http.get<HardwareProfile[]>('/hardware-profiles')
  return data
}

/** Demo amaçlı sentetik arıza geçmişi + filo envanteri üretir. */
export async function fetchSampleData(
  nSamplesPerType: number,
  seed: number,
): Promise<SampleDataResponse> {
  const { data } = await http.post<SampleDataResponse>('/sample-data', {
    n_samples_per_type: nSamplesPerType,
    seed,
  })
  return data
}

/** Tek bir CSV/XLSX dosyasını yükler; backend doğrulayıp kayıtları geri verir. */
export async function uploadDataset(
  dataset: DatasetKind,
  file: File,
): Promise<UploadResponse> {
  const form = new FormData()
  form.append('file', file)

  // Başlık BİLEREK verilmiyor: Content-Type'ı elle yazmak, multipart
  // gövdesini ayıran sınır değerini (boundary) düşürür ve sunucu dosyayı
  // hiç göremez. Axios FormData'yı tanıyıp boundary'yi kendisi üretiyor.
  const { data } = await http.post<UploadResponse>(`/upload/${dataset}`, form)
  return data
}

/** Weibull + EOQ zincirini çalıştırır ve tüm dashboard verisini döndürür. */
export async function analyze(payload: {
  failure_history: FailureRecord[]
  fleet_inventory: FleetRecord[]
  parameters: AnalysisParameters
}): Promise<AnalyzeResponse> {
  const { data } = await http.post<AnalyzeResponse>('/analyze', payload)
  return data
}

/**
 * Sonuç tablosunu CSV olarak indirir.
 *
 * Analiz sunucuda yeniden çalıştırılır (aynı girdi -> aynı çıktı, deterministik),
 * böylece indirilen dosya ekrandaki tabloyla birebir aynı olur.
 */
export async function downloadCsv(
  payload: {
    failure_history: FailureRecord[]
    fleet_inventory: FleetRecord[]
    parameters: AnalysisParameters
  },
  dataset: 'results' | 'cohort_detail' = 'results',
): Promise<void> {
  const response = await http.post('/analyze/export.csv', payload, {
    params: { dataset },
    responseType: 'blob',
  })

  const filename =
    dataset === 'results' ? 'kds_sonuclari.csv' : 'kds_kohort_detay.csv'

  const url = URL.createObjectURL(response.data as Blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}

// ===========================================================================
// v2 — Kalıcılık destekli uç noktalar (kimlik doğrulama gerektirir)
// ===========================================================================

// --- Kimlik ----------------------------------------------------------------

export async function login(username: string, password: string): Promise<TokenResponse> {
  // OAuth2 password flow, JSON değil form gövdesi bekler.
  const form = new URLSearchParams()
  form.append('username', username)
  form.append('password', password)

  const { data } = await http.post<TokenResponse>('/auth/token', form, {
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
  })
  return data
}

export async function fetchCurrentUser(): Promise<UserProfile> {
  const { data } = await http.get<UserProfile>('/auth/me')
  return data
}

// --- Referans --------------------------------------------------------------

export async function fetchSites(includeInactive = false): Promise<Site[]> {
  const { data } = await http.get<Site[]>('/sites', {
    params: { include_inactive: includeInactive || undefined },
  })
  return data
}

export async function fetchCategories(includeInactive = false): Promise<CategoryInfo[]> {
  const { data } = await http.get<CategoryInfo[]>('/categories', {
    params: { include_inactive: includeInactive || undefined },
  })
  return data
}

// --- Katalog ---------------------------------------------------------------

export async function fetchCatalog(params?: {
  category?: string
  includeInactive?: boolean
}): Promise<CatalogItem[]> {
  const { data } = await http.get<CatalogItem[]>('/catalog', {
    params: {
      category: params?.category,
      include_inactive: params?.includeInactive,
    },
  })
  return data
}

export async function createCatalogItem(payload: CatalogItemCreate): Promise<CatalogItem> {
  const { data } = await http.post<CatalogItem>('/catalog', payload)
  return data
}

export async function updateCatalogItem(
  id: number,
  payload: CatalogItemUpdate,
): Promise<CatalogItem> {
  const { data } = await http.patch<CatalogItem>(`/catalog/${id}`, payload)
  return data
}

export async function deactivateCatalogItem(id: number): Promise<void> {
  await http.delete(`/catalog/${id}`)
}

// --- Parametreler ----------------------------------------------------------

export async function fetchParameters(): Promise<CategoryParameter[]> {
  const { data } = await http.get<CategoryParameter[]>('/parameters')
  return data
}

export async function updateParameters(
  category: string,
  payload: CategoryParameterUpdate,
): Promise<CategoryParameter> {
  const { data } = await http.put<CategoryParameter>(`/parameters/${category}`, payload)
  return data
}

// --- Stok ve analiz --------------------------------------------------------

export async function fetchInventory(siteId?: number | null): Promise<InventoryRow[]> {
  const { data } = await http.get<InventoryRow[]>('/inventory', {
    params: { site_id: siteId ?? undefined },
  })
  return data
}

export async function fetchCatalogAnalysis(siteId?: number | null): Promise<CatalogAnalysis> {
  const { data } = await http.get<CatalogAnalysis>('/analysis/catalog', {
    params: { site_id: siteId ?? undefined },
  })
  return data
}

export async function fetchOverview(): Promise<OverviewResponse> {
  const { data } = await http.get<OverviewResponse>('/analysis/overview')
  return data
}

export async function createStockEntry(
  payload: StockEntryRequest,
): Promise<StockEntryResponse> {
  const { data } = await http.post<StockEntryResponse>('/stock-entries', payload)
  return data
}

// --- Siparişler ------------------------------------------------------------

export async function fetchOrderBoard(siteId?: number | null): Promise<OrderBoard> {
  const { data } = await http.get<OrderBoard>('/orders/board', {
    params: { site_id: siteId ?? undefined },
  })
  return data
}

export async function fetchOrders(params?: {
  siteId?: number | null
  /** Birden çok durum verilebilir (Sipariş Geçmişi: TESLİM ALINDI + İPTAL EDİLDİ). */
  status?: OrderStatus | OrderStatus[]
}): Promise<Order[]> {
  // `status` bir dizi olduğunda axios'un varsayılan diziyi nasıl
  // serileştireceğine güvenmek yerine sorgu dizesi burada elle kuruluyor:
  // FastAPI tarafı `?status=RECEIVED&status=CANCELLED` (tekrarlanan anahtar)
  // bekliyor, `status[]=...` değil.
  const query = new URLSearchParams()
  if (params?.siteId != null) query.set('site_id', String(params.siteId))
  if (params?.status) {
    for (const s of Array.isArray(params.status) ? params.status : [params.status]) {
      query.append('status', s)
    }
  }
  const { data } = await http.get<Order[]>('/orders', { params: query })
  return data
}

export async function generateOrders(
  siteId?: number | null,
): Promise<OrderGenerateResponse> {
  const { data } = await http.post<OrderGenerateResponse>('/orders/generate', null, {
    params: { site_id: siteId ?? undefined },
  })
  return data
}

export async function resetSuggestions(
  siteId?: number | null,
): Promise<OrderResetResponse> {
  const { data } = await http.post<OrderResetResponse>('/orders/reset-suggestions', null, {
    params: { site_id: siteId ?? undefined },
  })
  return data
}

export async function transitionOrder(
  orderId: number,
  toStatus: OrderStatus,
  note?: string,
): Promise<Order> {
  const { data } = await http.post<Order>(`/orders/${orderId}/transition`, {
    to_status: toStatus,
    note: note ?? null,
  })
  return data
}

// --- Olaylar ---------------------------------------------------------------

export async function fetchEvents(siteId?: number | null): Promise<StockoutEvent[]> {
  const { data } = await http.get<StockoutEvent[]>('/events', {
    params: { site_id: siteId ?? undefined },
  })
  return data
}

export async function createEvent(payload: StockoutEventCreate): Promise<StockoutEvent> {
  const { data } = await http.post<StockoutEvent>('/events', payload)
  return data
}

export async function fetchPareto(siteId?: number | null): Promise<ParetoResponse> {
  const { data } = await http.get<ParetoResponse>('/events/pareto', {
    params: { site_id: siteId ?? undefined },
  })
  return data
}

// --- Denetim izi -----------------------------------------------------------

export async function fetchAuditLog(limit = 100): Promise<AuditLogEntry[]> {
  const { data } = await http.get<AuditLogEntry[]>('/audit', { params: { limit } })
  return data
}


// --- Kullanıcı yönetimi ----------------------------------------------------
//
// Kendi kaydını oluşturma (register) akışı kaldırıldı: hesaplar yalnızca
// yönetici tarafından açılır ve şifre kullanıcıya yönetici tarafından
// verilir.

export async function fetchManagedUsers(status?: string): Promise<ManagedUser[]> {
  const { data } = await http.get<ManagedUser[]>('/auth/users', { params: { status } })
  return data
}

export async function createUser(payload: UserCreateRequest): Promise<ManagedUser> {
  const { data } = await http.post<ManagedUser>('/auth/users', payload)
  return data
}

export async function updateUser(
  userId: number,
  payload: UserUpdateRequest,
): Promise<ManagedUser> {
  const { data } = await http.patch<ManagedUser>(`/auth/users/${userId}`, payload)
  return data
}

export async function suspendUser(userId: number): Promise<ManagedUser> {
  const { data } = await http.delete<ManagedUser>(`/auth/users/${userId}`)
  return data
}

/**
 * Hesabı kalıcı olarak siler. Yalnızca hiç geçmişi olmayan hesaplar için
 * çalışır; talep ya da mesajı olan hesapta sunucu 409 döner ve askıya almaya
 * yönlendirir (silmek o kayıtları da götürürdü).
 */
export async function deleteUser(userId: number): Promise<void> {
  await http.delete(`/auth/users/${userId}/permanent`)
}

// --- Kategori ve bölge yönetimi --------------------------------------------

export async function createCategory(
  payload: CategoryCreateRequest,
): Promise<CategoryInfo> {
  const { data } = await http.post<CategoryInfo>('/categories', payload)
  return data
}

export async function createSite(payload: SiteCreateRequest): Promise<Site> {
  const { data } = await http.post<Site>('/sites', payload)
  return data
}

export async function updateSite(
  siteId: number,
  payload: SiteUpdateRequest,
): Promise<Site> {
  const { data } = await http.patch<Site>(`/sites/${siteId}`, payload)
  return data
}

// --- Talepler (ticket) -----------------------------------------------------

export async function fetchTickets(params?: {
  status?: TicketStatus
  onlyMine?: boolean
  siteId?: number | null
}): Promise<Ticket[]> {
  const { data } = await http.get<Ticket[]>('/tickets', {
    params: {
      status: params?.status,
      only_mine: params?.onlyMine,
      site_id: params?.siteId ?? undefined,
    },
  })
  return data
}

export async function fetchTicket(ticketId: number): Promise<TicketDetail> {
  const { data } = await http.get<TicketDetail>(`/tickets/${ticketId}`)
  return data
}

export async function createTicket(payload: TicketCreateRequest): Promise<TicketDetail> {
  const { data } = await http.post<TicketDetail>('/tickets', payload)
  return data
}

export async function addTicketMessage(
  ticketId: number,
  body: string,
  isInternal = false,
): Promise<TicketDetail> {
  const { data } = await http.post<TicketDetail>(`/tickets/${ticketId}/messages`, {
    body,
    is_internal: isInternal,
  })
  return data
}

export async function resolveTicket(
  ticketId: number,
  payload: TicketResolveRequest,
): Promise<TicketDetail> {
  const { data } = await http.post<TicketDetail>(`/tickets/${ticketId}/resolve`, payload)
  return data
}

export async function closeTicket(ticketId: number): Promise<TicketDetail> {
  const { data } = await http.post<TicketDetail>(`/tickets/${ticketId}/close`)
  return data
}

export async function fetchTicketSummary(
  siteId?: number | null,
): Promise<TicketQueueSummary> {
  const { data } = await http.get<TicketQueueSummary>('/tickets/summary', {
    params: { site_id: siteId ?? undefined },
  })
  return data
}

export async function fetchTicketOptions(): Promise<TicketOptions> {
  const { data } = await http.get<TicketOptions>('/tickets/meta/options')
  return data
}

// --- Bildirim sayaçları ----------------------------------------------------

export async function fetchNotificationCounts(
  siteId?: number | null,
): Promise<NotificationCounts> {
  const { data } = await http.get<NotificationCounts>('/notifications', {
    params: siteId ? { site_id: siteId } : undefined,
  })
  return data
}
