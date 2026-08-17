/**
 * Çok Kategorili Envanter Durumu (Zustand)
 * ==========================================
 *
 * Seçili yerleşke, katalog analizi, sipariş panosu ve kök neden verisi.
 * Mevcut `useKdsStore` (CSV akışı) ile aynı korumaları uygular:
 *
 *   * **Yarış durumu koruması:** her istek türü için artan bir sıra numarası
 *     tutulur; yalnızca en son başlatılan isteğin yanıtı yazılır. Kullanıcı
 *     yerleşkeler arasında hızlıca gezindiğinde, yavaş dönen eski bir yanıt
 *     yeni seçimin verisini ezmez.
 *   * **Kesintisiz görünüm:** yeniden yükleme sırasında eldeki veri ekranda
 *     kalır, yalnızca "yenileniyor" göstergesi yanar.
 *
 * Yerleşke seçimi `localStorage`'da saklanır; kullanıcı sayfayı yenilediğinde
 * veya başka bir sekmeye geçip döndüğünde seçimini tekrar yapmak zorunda
 * kalmaz.
 */

import { create } from 'zustand'
import {
  fetchCatalogAnalysis,
  fetchCategories,
  fetchOrderBoard,
  fetchOverview,
  fetchPareto,
  fetchSites,
  generateOrders,
  resetSuggestions as resetOrderSuggestions,
  toErrorMessage,
  transitionOrder,
} from '../api/client'
import type {
  CatalogAnalysis,
  CategoryInfo,
  OrderBoard,
  OrderStatus,
  OverviewResponse,
  ParetoResponse,
  Site,
} from '../types'

const SITE_STORAGE_KEY = 'botas-kds-site'

function readStoredSite(): number | null {
  try {
    const raw = localStorage.getItem(SITE_STORAGE_KEY)
    return raw ? Number(raw) : null
  } catch {
    return null
  }
}

function writeStoredSite(siteId: number | null): void {
  try {
    if (siteId === null) localStorage.removeItem(SITE_STORAGE_KEY)
    else localStorage.setItem(SITE_STORAGE_KEY, String(siteId))
  } catch {
    // Depolama yoksa seçim yalnızca bu oturum boyunca yaşar.
  }
}

interface CatalogState {
  // --- Referans veriler ---
  sites: Site[]
  categories: CategoryInfo[]

  /** null = tüm yerleşkeler (Genel Özet görünümü). */
  selectedSiteId: number | null

  // --- Veriler ---
  analysis: CatalogAnalysis | null
  overview: OverviewResponse | null
  board: OrderBoard | null
  pareto: ParetoResponse | null

  // --- Durum ---
  loadingReference: boolean
  loadingAnalysis: boolean
  loadingBoard: boolean
  refreshing: boolean
  actionPending: boolean
  error: string | null
  notice: string | null

  // --- Eylemler ---
  loadReference: () => Promise<void>
  setSelectedSite: (siteId: number | null) => void
  loadAnalysis: () => Promise<void>
  loadOverview: () => Promise<void>
  loadBoard: () => Promise<void>
  loadPareto: () => Promise<void>
  generateSuggestions: () => Promise<void>
  resetSuggestions: () => Promise<void>
  moveOrder: (orderId: number, toStatus: OrderStatus) => Promise<void>
  clearMessages: () => void
  reset: () => void
}

// Her veri türü için ayrı sıra numarası: analiz isteği ile pano isteği
// birbirini iptal etmemeli.
let analysisSequence = 0
let boardSequence = 0
let paretoSequence = 0

export const useCatalogStore = create<CatalogState>((set, get) => ({
  sites: [],
  categories: [],
  selectedSiteId: readStoredSite(),

  analysis: null,
  overview: null,
  board: null,
  pareto: null,

  loadingReference: false,
  loadingAnalysis: false,
  loadingBoard: false,
  refreshing: false,
  actionPending: false,
  error: null,
  notice: null,

  async loadReference() {
    set({ loadingReference: true, error: null })
    try {
      const [sites, categories] = await Promise.all([fetchSites(), fetchCategories()])

      // Saklanan yerleşke artık yoksa (silinmiş/pasifleşmiş) seçimi temizle.
      const stored = get().selectedSiteId
      const valid = stored !== null && sites.some((site) => site.id === stored)
      if (stored !== null && !valid) writeStoredSite(null)

      set({
        sites,
        categories,
        selectedSiteId: valid ? stored : null,
        loadingReference: false,
      })
    } catch (error) {
      set({ loadingReference: false, error: toErrorMessage(error) })
    }
  },

  setSelectedSite(siteId) {
    writeStoredSite(siteId)
    set({ selectedSiteId: siteId })
  },

  async loadAnalysis() {
    const { selectedSiteId, analysis } = get()
    const sequence = ++analysisSequence

    set({ loadingAnalysis: !analysis, refreshing: Boolean(analysis), error: null })
    try {
      const data = await fetchCatalogAnalysis(selectedSiteId)
      if (sequence !== analysisSequence) return // daha yeni bir istek var
      set({ analysis: data, loadingAnalysis: false, refreshing: false })
    } catch (error) {
      if (sequence !== analysisSequence) return
      set({ loadingAnalysis: false, refreshing: false, error: toErrorMessage(error) })
    }
  },

  async loadOverview() {
    set({ loadingAnalysis: !get().overview, refreshing: Boolean(get().overview), error: null })
    try {
      const data = await fetchOverview()
      set({ overview: data, loadingAnalysis: false, refreshing: false })
    } catch (error) {
      set({ loadingAnalysis: false, refreshing: false, error: toErrorMessage(error) })
    }
  },

  async loadBoard() {
    const { selectedSiteId, board } = get()
    const sequence = ++boardSequence

    set({ loadingBoard: !board, refreshing: Boolean(board), error: null })
    try {
      const data = await fetchOrderBoard(selectedSiteId)
      if (sequence !== boardSequence) return
      set({ board: data, loadingBoard: false, refreshing: false })
    } catch (error) {
      if (sequence !== boardSequence) return
      set({ loadingBoard: false, refreshing: false, error: toErrorMessage(error) })
    }
  },

  async loadPareto() {
    const sequence = ++paretoSequence
    try {
      const data = await fetchPareto(get().selectedSiteId)
      if (sequence !== paretoSequence) return
      set({ pareto: data })
    } catch (error) {
      if (sequence !== paretoSequence) return
      set({ error: toErrorMessage(error) })
    }
  },

  async generateSuggestions() {
    set({ actionPending: true, error: null, notice: null })
    try {
      const response = await generateOrders(get().selectedSiteId)
      set({ actionPending: false, notice: response.message })
      await get().loadBoard()
    } catch (error) {
      set({ actionPending: false, error: toErrorMessage(error) })
    }
  },

  async resetSuggestions() {
    set({ actionPending: true, error: null, notice: null })
    try {
      const response = await resetOrderSuggestions(get().selectedSiteId)
      set({ actionPending: false, notice: response.message })
      await get().loadBoard()
    } catch (error) {
      set({ actionPending: false, error: toErrorMessage(error) })
    }
  },

  async moveOrder(orderId, toStatus) {
    set({ actionPending: true, error: null, notice: null })
    try {
      await transitionOrder(orderId, toStatus)
      set({ actionPending: false })
      // Teslim alım stok seviyesini değiştirdiğinden analiz de tazelenir.
      await Promise.all([get().loadBoard(), get().loadAnalysis()])
    } catch (error) {
      set({ actionPending: false, error: toErrorMessage(error) })
    }
  },

  clearMessages() {
    set({ error: null, notice: null })
  },

  reset() {
    analysisSequence++
    boardSequence++
    paretoSequence++
    set({
      analysis: null,
      overview: null,
      board: null,
      pareto: null,
      error: null,
      notice: null,
      loadingAnalysis: false,
      loadingBoard: false,
      refreshing: false,
      actionPending: false,
    })
  },
}))

/** Seçili yerleşkenin adı (yoksa "Tüm Yerleşkeler"). */
export const selectSiteLabel = (state: CatalogState): string => {
  if (state.selectedSiteId === null) return 'Tüm Yerleşkeler'
  return state.sites.find((s) => s.id === state.selectedSiteId)?.name ?? 'Yerleşke'
}
