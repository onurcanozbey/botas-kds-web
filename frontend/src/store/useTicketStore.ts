/**
 * Talep (Ticket) Durumu — Zustand
 * =================================
 *
 * Hem saha kullanıcısının "Taleplerim" portalını hem yöneticinin talep
 * kuyruğunu besler. Ayrım tek bir bayrakla yapılır (`onlyMine`); sunucu
 * zaten kapsamı role göre daraltır, istemci yalnızca hangi görünümü
 * istediğini söyler.
 *
 * `useCatalogStore` ile aynı iki korumayı uygular:
 *
 *   * **Yarış durumu:** liste ve detay için ayrı sıra numaraları; kullanıcı
 *     hızlıca talepler arasında gezindiğinde yavaş dönen eski bir yanıt
 *     yenisini ezmez.
 *   * **Kesintisiz görünüm:** yenileme sırasında eldeki liste ekranda kalır.
 *
 * Detay yanıtı listeyi de günceller: bir talebin durumu değiştiğinde listeyi
 * yeniden çekmek gereksiz bir gidiş-dönüş olurdu, sunucu zaten güncel
 * kaydın tamamını döndürüyor.
 */

import { create } from 'zustand'
import {
  addTicketMessage,
  closeTicket,
  createTicket,
  fetchTicket,
  fetchTicketOptions,
  fetchTicketSummary,
  fetchTickets,
  resolveTicket,
  toErrorMessage,
} from '../api/client'
import type {
  Ticket,
  TicketCreateRequest,
  TicketDetail,
  TicketOptions,
  TicketQueueSummary,
  TicketResolveRequest,
  TicketStatus,
} from '../types'

interface TicketState {
  tickets: Ticket[]
  selected: TicketDetail | null
  summary: TicketQueueSummary | null
  options: TicketOptions | null

  /** true = yalnızca oturumdaki kullanıcının açtığı talepler. */
  onlyMine: boolean
  statusFilter: TicketStatus | null

  loading: boolean
  refreshing: boolean
  detailLoading: boolean
  actionPending: boolean
  error: string | null
  notice: string | null

  loadOptions: () => Promise<void>
  loadTickets: (siteId?: number | null) => Promise<void>
  loadSummary: (siteId?: number | null) => Promise<void>
  openTicket: (ticketId: number) => Promise<void>
  closeDetail: () => void
  setOnlyMine: (value: boolean) => void
  setStatusFilter: (value: TicketStatus | null) => void

  submitTicket: (payload: TicketCreateRequest) => Promise<boolean>
  sendMessage: (ticketId: number, body: string, isInternal?: boolean) => Promise<void>
  resolve: (ticketId: number, payload: TicketResolveRequest) => Promise<boolean>
  archive: (ticketId: number) => Promise<void>
  clearMessages: () => void
}

let listSequence = 0
let detailSequence = 0

/** Güncellenen kaydı listeye işler; listede yoksa başa ekler. */
function mergeTicket(tickets: Ticket[], updated: Ticket): Ticket[] {
  const index = tickets.findIndex((t) => t.id === updated.id)
  if (index === -1) return [updated, ...tickets]
  const next = [...tickets]
  next[index] = updated
  return next
}

export const useTicketStore = create<TicketState>((set, get) => ({
  tickets: [],
  selected: null,
  summary: null,
  options: null,

  onlyMine: false,
  statusFilter: null,

  loading: false,
  refreshing: false,
  detailLoading: false,
  actionPending: false,
  error: null,
  notice: null,

  async loadOptions() {
    // Seçenekler oturum boyunca sabit; bir kez yeter.
    if (get().options) return
    try {
      set({ options: await fetchTicketOptions() })
    } catch (error) {
      set({ error: toErrorMessage(error) })
    }
  },

  async loadTickets(siteId) {
    const sequence = ++listSequence
    const hasData = get().tickets.length > 0
    set({ loading: !hasData, refreshing: hasData, error: null })

    try {
      const data = await fetchTickets({
        onlyMine: get().onlyMine || undefined,
        status: get().statusFilter ?? undefined,
        siteId,
      })
      if (sequence !== listSequence) return // daha yeni bir istek var
      set({ tickets: data, loading: false, refreshing: false })
    } catch (error) {
      if (sequence !== listSequence) return
      set({ loading: false, refreshing: false, error: toErrorMessage(error) })
    }
  },

  async loadSummary(siteId) {
    try {
      set({ summary: await fetchTicketSummary(siteId) })
    } catch (error) {
      set({ error: toErrorMessage(error) })
    }
  },

  async openTicket(ticketId) {
    const sequence = ++detailSequence
    set({ detailLoading: true, error: null })
    try {
      const detail = await fetchTicket(ticketId)
      if (sequence !== detailSequence) return
      set({ selected: detail, detailLoading: false })
    } catch (error) {
      if (sequence !== detailSequence) return
      set({ detailLoading: false, error: toErrorMessage(error) })
    }
  },

  closeDetail() {
    detailSequence++ // uçuştaki detay isteğinin yanıtını geçersiz kıl
    set({ selected: null })
  },

  setOnlyMine(value) {
    set({ onlyMine: value })
  },

  setStatusFilter(value) {
    set({ statusFilter: value })
  },

  async submitTicket(payload) {
    set({ actionPending: true, error: null, notice: null })
    try {
      const created = await createTicket(payload)
      set((state) => ({
        tickets: mergeTicket(state.tickets, created),
        actionPending: false,
        notice: `Talebiniz #${created.id} numarasıyla oluşturuldu.`,
      }))
      return true
    } catch (error) {
      set({ actionPending: false, error: toErrorMessage(error) })
      return false
    }
  },

  async sendMessage(ticketId, body, isInternal = false) {
    set({ actionPending: true, error: null })
    try {
      const detail = await addTicketMessage(ticketId, body, isInternal)
      set((state) => ({
        selected: detail,
        tickets: mergeTicket(state.tickets, detail),
        actionPending: false,
      }))
    } catch (error) {
      set({ actionPending: false, error: toErrorMessage(error) })
    }
  },

  async resolve(ticketId, payload) {
    set({ actionPending: true, error: null, notice: null })
    try {
      const detail = await resolveTicket(ticketId, payload)
      set((state) => ({
        selected: detail,
        tickets: mergeTicket(state.tickets, detail),
        actionPending: false,
        notice:
          detail.order_id !== null
            ? `Talep sipariş #${detail.order_id} ile karşılandı.`
            : `Talep "${detail.status_label}" durumuna alındı.`,
      }))
      return true
    } catch (error) {
      set({ actionPending: false, error: toErrorMessage(error) })
      return false
    }
  },

  async archive(ticketId) {
    set({ actionPending: true, error: null })
    try {
      const detail = await closeTicket(ticketId)
      set((state) => ({
        selected: detail,
        tickets: mergeTicket(state.tickets, detail),
        actionPending: false,
        notice: 'Talep kapatıldı.',
      }))
    } catch (error) {
      set({ actionPending: false, error: toErrorMessage(error) })
    }
  },

  clearMessages() {
    set({ error: null, notice: null })
  },
}))
