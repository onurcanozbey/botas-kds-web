/**
 * Global Durum Yönetimi (Zustand)
 * =================================
 *
 * Tüm veri akışı bu store üzerinden yürür:
 *
 *   Veri girdisi (demo üret / dosya yükle)
 *        -> failureHistory + fleetInventory
 *        -> runAnalysis() POST /api/analyze
 *        -> analysis (AnalyzeResponse)
 *        -> KPI kartları, grafikler ve tablo bu tek kaynaktan beslenir.
 *
 * "Dinamik render": parametreler (servis seviyesi, ufuk) değiştiğinde, elde
 * zaten bir analiz varsa hesap otomatik olarak yeniden tetiklenir. Kaydırıcı
 * sürüklenirken her piksel için istek atılmaması adına tetikleme geciktirilir
 * (debounce). Sayfa hiçbir noktada yeniden yüklenmez.
 */

import { create } from 'zustand'
import {
  analyze as analyzeRequest,
  downloadCsv,
  fetchSampleData,
  toErrorMessage,
  uploadDataset,
} from '../api/client'
import type {
  AnalysisParameters,
  AnalyzeResponse,
  DatasetKind,
  DatasetMeta,
  FailureRecord,
  FleetRecord,
} from '../types'

/** Parametre değişikliğinden sonra otomatik yeniden hesap için bekleme (ms). */
const AUTO_RECALC_DELAY_MS = 450

export const DEFAULT_PARAMETERS: AnalysisParameters = {
  service_level: 0.95,
  annual_horizon_months: 12,
  hazard_curve_max_age_months: 120,
}

export type AnalysisStatus = 'idle' | 'loading' | 'ready' | 'error'

interface KdsState {
  // --- Veri girdisi ---
  failureHistory: FailureRecord[] | null
  fleetInventory: FleetRecord[] | null
  failureMeta: DatasetMeta | null
  fleetMeta: DatasetMeta | null

  // --- Parametreler ---
  parameters: AnalysisParameters

  // --- Sonuç ---
  analysis: AnalyzeResponse | null
  status: AnalysisStatus
  error: string | null

  /** Otomatik yeniden hesaplama sürüyor mu (ilk yüklemeden ayırt etmek için). */
  isRecalculating: boolean

  // --- Yardımcı durum ---
  loadingSample: boolean
  uploading: Record<DatasetKind, boolean>
  uploadErrors: Record<DatasetKind, string | null>
  exporting: boolean

  // --- Eylemler ---
  loadSampleData: (nSamplesPerType: number, seed: number) => Promise<void>
  uploadFile: (dataset: DatasetKind, file: File) => Promise<void>
  clearDataset: (dataset: DatasetKind) => void
  setParameters: (patch: Partial<AnalysisParameters>) => void
  runAnalysis: () => Promise<void>
  exportCsv: (dataset?: 'results' | 'cohort_detail') => Promise<void>
  resetAll: () => void
}

/** Her iki veri seti de hazır mı? */
const canAnalyze = (state: KdsState): boolean =>
  Boolean(state.failureHistory?.length && state.fleetInventory?.length)

let recalcTimer: ReturnType<typeof setTimeout> | undefined

/**
 * Yarış durumu (race condition) koruması: kullanıcı kaydırıcıyı hızlıca
 * oynattığında birden çok istek uçuşta olabilir. Her isteğe artan bir sıra
 * numarası verilir ve yalnızca EN SON başlatılan isteğin yanıtı store'a
 * yazılır; geç dönen eski yanıtlar yok sayılır.
 */
let requestSequence = 0

export const useKdsStore = create<KdsState>((set, get) => ({
  failureHistory: null,
  fleetInventory: null,
  failureMeta: null,
  fleetMeta: null,

  parameters: { ...DEFAULT_PARAMETERS },

  analysis: null,
  status: 'idle',
  error: null,
  isRecalculating: false,

  loadingSample: false,
  uploading: { failure_history: false, fleet_inventory: false },
  uploadErrors: { failure_history: null, fleet_inventory: null },
  exporting: false,

  // -------------------------------------------------------------------------
  // Veri girdisi
  // -------------------------------------------------------------------------

  async loadSampleData(nSamplesPerType, seed) {
    set({ loadingSample: true, error: null })
    try {
      const data = await fetchSampleData(nSamplesPerType, seed)
      set({
        failureHistory: data.failure_history,
        fleetInventory: data.fleet_inventory,
        failureMeta: {
          source: 'demo',
          filename: `sentetik_ariza_gecmisi (tohum ${seed})`,
          rowCount: data.failure_history_preview.row_count,
          columns: data.failure_history_preview.columns,
          preview: data.failure_history_preview.preview,
        },
        fleetMeta: {
          source: 'demo',
          filename: `sentetik_filo_envanteri (tohum ${seed})`,
          rowCount: data.fleet_inventory_preview.row_count,
          columns: data.fleet_inventory_preview.columns,
          preview: data.fleet_inventory_preview.preview,
        },
        uploadErrors: { failure_history: null, fleet_inventory: null },
        loadingSample: false,
      })
      // Demo veri hazır olur olmaz sonucu göster; kullanıcı ayrıca
      // "Hesapla" demek zorunda kalmasın.
      await get().runAnalysis()
    } catch (error) {
      set({ loadingSample: false, error: toErrorMessage(error) })
    }
  },

  async uploadFile(dataset, file) {
    set((state) => ({
      uploading: { ...state.uploading, [dataset]: true },
      uploadErrors: { ...state.uploadErrors, [dataset]: null },
    }))

    try {
      const response = await uploadDataset(dataset, file)
      const meta: DatasetMeta = {
        source: 'upload',
        filename: response.filename,
        rowCount: response.row_count,
        columns: response.columns,
        preview: response.preview,
      }

      set((state) => ({
        uploading: { ...state.uploading, [dataset]: false },
        ...(dataset === 'failure_history'
          ? {
              failureHistory: response.records as unknown as FailureRecord[],
              failureMeta: meta,
            }
          : {
              fleetInventory: response.records as unknown as FleetRecord[],
              fleetMeta: meta,
            }),
      }))

      // İki veri setinden ikincisi de yüklendiyse analizi kendiliğinden başlat.
      if (canAnalyze(get())) {
        await get().runAnalysis()
      }
    } catch (error) {
      set((state) => ({
        uploading: { ...state.uploading, [dataset]: false },
        uploadErrors: { ...state.uploadErrors, [dataset]: toErrorMessage(error) },
      }))
    }
  },

  clearDataset(dataset) {
    set((state) => ({
      ...(dataset === 'failure_history'
        ? { failureHistory: null, failureMeta: null }
        : { fleetInventory: null, fleetMeta: null }),
      uploadErrors: { ...state.uploadErrors, [dataset]: null },
      // Girdi eksildiğine göre eldeki sonuç artık geçerli değil.
      analysis: null,
      status: 'idle' as AnalysisStatus,
    }))
  },

  // -------------------------------------------------------------------------
  // Parametreler + otomatik yeniden hesaplama
  // -------------------------------------------------------------------------

  setParameters(patch) {
    set((state) => ({ parameters: { ...state.parameters, ...patch } }))

    // Henüz bir sonuç yoksa kullanıcı hâlâ veri hazırlıyor demektir;
    // kendiliğinden hesap başlatmayız.
    if (!get().analysis) return

    if (recalcTimer) clearTimeout(recalcTimer)
    recalcTimer = setTimeout(() => {
      // runAnalysis, eldeki sonucu koruyup yalnızca "yenileniyor" göstergesini
      // yakacak şekilde davranır; ekran boşalmaz.
      void get().runAnalysis()
    }, AUTO_RECALC_DELAY_MS)
  },

  // -------------------------------------------------------------------------
  // Hesaplama
  // -------------------------------------------------------------------------

  async runAnalysis() {
    const { failureHistory, fleetInventory, parameters, analysis } = get()

    if (!failureHistory?.length || !fleetInventory?.length) {
      set({
        error: 'Analiz için hem arıza geçmişi hem de filo envanteri gereklidir.',
        status: 'error',
      })
      return
    }

    const sequence = ++requestSequence
    // Ekranda zaten bir sonuç varsa onu silmeyiz; sadece "yenileniyor"
    // göstergesi yakılır, böylece grafikler titremeden yerinde güncellenir.
    set({
      status: analysis ? 'ready' : 'loading',
      isRecalculating: Boolean(analysis),
      error: null,
    })

    try {
      const data = await analyzeRequest({
        failure_history: failureHistory,
        fleet_inventory: fleetInventory,
        parameters,
      })

      if (sequence !== requestSequence) return // daha yeni bir istek var, bunu yok say

      set({ analysis: data, status: 'ready', isRecalculating: false, error: null })
    } catch (error) {
      if (sequence !== requestSequence) return

      set({
        status: 'error',
        isRecalculating: false,
        error: toErrorMessage(error),
      })
    }
  },

  async exportCsv(dataset = 'results') {
    const { failureHistory, fleetInventory, parameters } = get()
    if (!failureHistory?.length || !fleetInventory?.length) return

    set({ exporting: true })
    try {
      await downloadCsv(
        {
          failure_history: failureHistory,
          fleet_inventory: fleetInventory,
          parameters,
        },
        dataset,
      )
    } catch (error) {
      set({ error: toErrorMessage(error) })
    } finally {
      set({ exporting: false })
    }
  },

  resetAll() {
    if (recalcTimer) clearTimeout(recalcTimer)
    requestSequence++
    set({
      failureHistory: null,
      fleetInventory: null,
      failureMeta: null,
      fleetMeta: null,
      parameters: { ...DEFAULT_PARAMETERS },
      analysis: null,
      status: 'idle',
      error: null,
      isRecalculating: false,
      loadingSample: false,
      uploading: { failure_history: false, fleet_inventory: false },
      uploadErrors: { failure_history: null, fleet_inventory: null },
      exporting: false,
    })
  },
}))

/** Bileşenlerin "analiz çalıştırılabilir mi?" sorusunu sorması için seçici. */
export const selectCanAnalyze = (state: KdsState): boolean => canAnalyze(state)
