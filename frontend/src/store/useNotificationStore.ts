/**
 * Bildirim Rozetleri (Zustand)
 * ==============================
 *
 * Navigasyondaki kırmızı sayaçları besler. Tek bir uç noktadan üç sayaç
 * birden gelir; ayrı ayrı çekmek her yoklamada üç gidiş-dönüş üretirdi.
 *
 * **Tazeleme stratejisi iki katmanlı:**
 *
 * 1. **Eylem sonrası (push)** — kullanıcı bir talebi yanıtladığında ya da
 *    bir kaydı onayladığında `refresh()` çağrılır. Rozetin anında düşmesi
 *    gerekir; kullanıcı az önce bitirdiği işin hâlâ "bekliyor" göründüğünü
 *    görürse sisteme güvenmez.
 * 2. **Yoklama (poll)** — başka bir kullanıcının açtığı talep de rozete
 *    yansımalı. Gerçek zamanlı taşıma (WebSocket/SSE) kapsam dışı olduğu
 *    için 60 saniyede bir yoklanıyor: üç COUNT sorgusu, ihmal edilebilir
 *    maliyet.
 *
 * Sessiz başarısızlık bilinçli: bu uç nokta koptuğunda kullanıcıya hata
 * göstermek yanıltıcı olurdu — rozet yardımcı bir işaret, sayfanın kendisi
 * değil. Hata durumunda eldeki sayılar korunur.
 */

import { create } from 'zustand'
import { fetchNotificationCounts } from '../api/client'
import type { NotificationCounts } from '../types'

/** Yoklama aralığı (ms). Rozet için 1 dakika yeterince taze. */
export const POLL_INTERVAL_MS = 60_000

const EMPTY: NotificationCounts = {
  unanswered_tickets: 0,
  orders_awaiting_action: 0,
  pending_users: 0,
  total: 0,
}

interface NotificationState {
  counts: NotificationCounts
  refresh: () => Promise<void>
  reset: () => void
}

// Yarış durumu koruması: hızlı ardışık `refresh()` çağrılarında (örneğin
// bir talebi yanıtlayıp hemen bir kaydı onaylamak) yavaş dönen eski yanıt
// yenisini ezmemeli — kullanıcı düşmüş olması gereken rozetin geri
// yükseldiğini görürdü.
let sequence = 0

export const useNotificationStore = create<NotificationState>((set) => ({
  counts: EMPTY,

  async refresh() {
    const current = ++sequence
    try {
      const counts = await fetchNotificationCounts()
      if (current !== sequence) return
      set({ counts })
    } catch {
      // Sessizce yut: rozet yardımcı bir işaret, eldeki sayılar korunur.
    }
  },

  reset() {
    sequence++ // uçuştaki isteğin yanıtını geçersiz kıl
    set({ counts: EMPTY })
  },
}))
