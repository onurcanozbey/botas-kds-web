/**
 * Sipariş Geçmişi Sayfası
 * =========================
 *
 * Kapanmış siparişler: TESLİM ALINDI ve İPTAL EDİLDİ. Bu ikisi Sipariş
 * Takip panosunda gösterilmiyor — pano yalnızca eylem bekleyen (ÖNERİLDİ,
 * VERİLDİ) siparişleri temsil ediyor; kapananlar orada süresiz birikip
 * panoyu büyütmesin diye buraya, ayrı bir kayıt sayfasına taşındı.
 *
 * Salt okunur: burada değiştirilebilecek bir şey yok, yalnızca "ne zaman,
 * hangi kalemden, ne kadar geldi ya da neden iptal edildi" sorusuna yanıt
 * verir.
 */

import { useEffect, useMemo, useState } from 'react'
import { History, Search } from 'lucide-react'
import { fetchOrders, toErrorMessage } from '../api/client'
import { useCatalogStore } from '../store/useCatalogStore'
import { Card, EmptyState, ErrorBanner, Spinner } from '../components/ui'
import { formatCurrency, formatDecimal } from '../lib/format'
import { formatDateTime, ORDER_STATUS_BADGE } from '../lib/labels'
import type { Order, OrderStatus } from '../types'

type HistoryFilter = 'ALL' | 'RECEIVED' | 'CANCELLED'

const FILTER_TABS: Array<{ value: HistoryFilter; label: string }> = [
  { value: 'ALL', label: 'Tümü' },
  { value: 'RECEIVED', label: 'Teslim Alındı' },
  { value: 'CANCELLED', label: 'İptal Edildi' },
]

/** Sıralama ve gösterim için: kapanışın gerçekleştiği an. */
function closedAt(order: Order): string | null {
  return order.received_at ?? order.cancelled_at
}

export function OrderHistoryPage() {
  const selectedSiteId = useCatalogStore((state) => state.selectedSiteId)
  const sites = useCatalogStore((state) => state.sites)

  const [orders, setOrders] = useState<Order[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [filter, setFilter] = useState<HistoryFilter>('ALL')
  const [query, setQuery] = useState('')

  useEffect(() => {
    let cancelled = false
    setLoading(true)

    const statuses: OrderStatus[] =
      filter === 'ALL' ? ['RECEIVED', 'CANCELLED'] : [filter]

    fetchOrders({ siteId: selectedSiteId, status: statuses })
      .then((data) => {
        if (cancelled) return
        // En son kapanan en üstte: geçmişte "en son ne oldu?" sorusu en sık
        // sorulan sorudur.
        const sorted = [...data].sort((a, b) => {
          const ta = closedAt(a)
          const tb = closedAt(b)
          if (!ta || !tb) return 0
          return tb.localeCompare(ta)
        })
        setOrders(sorted)
        setError(null)
      })
      .catch((caught) => {
        if (!cancelled) setError(toErrorMessage(caught))
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })

    return () => {
      cancelled = true
    }
  }, [selectedSiteId, filter])

  const filtered = useMemo(() => {
    const term = query.trim().toLocaleLowerCase('tr')
    if (!term) return orders
    return orders.filter((order) =>
      `${order.display_name} ${order.code} ${order.site_code}`
        .toLocaleLowerCase('tr')
        .includes(term),
    )
  }, [orders, query])

  const siteName =
    selectedSiteId === null
      ? 'Tüm Yerleşkeler'
      : (sites.find((s) => s.id === selectedSiteId)?.name ?? 'Yerleşke')

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-sm font-semibold tracking-wide text-slate-900 uppercase">
          Sipariş Geçmişi · {siteName}
        </h2>
        <p className="mt-0.5 text-xs text-slate-500">
          Kapanmış siparişler — teslim alınanlar ve iptal edilenler. Bekleyen siparişler
          Sipariş Takip panosundadır.
        </p>
      </div>

      <Card
        title="Kapanmış Siparişler"
        subtitle={`${filtered.length} kayıt`}
        actions={
          <label className="relative">
            <Search
              className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-slate-400"
              aria-hidden="true"
            />
            <input
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Kalem ara…"
              className="w-48 rounded-lg border border-slate-300 py-1.5 pr-3 pl-8 text-xs text-slate-700"
            />
          </label>
        }
        className="overflow-hidden"
      >
        <div className="-mt-1 mb-4 flex flex-wrap gap-1.5">
          {FILTER_TABS.map((tab) => (
            <button
              key={tab.value}
              type="button"
              onClick={() => setFilter(tab.value)}
              className={`cursor-pointer rounded-full px-3 py-1 text-xs font-medium transition-colors ${
                filter === tab.value
                  ? 'bg-brand-600 text-white'
                  : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        {error && <ErrorBanner message={error} />}

        {loading ? (
          <div className="flex items-center justify-center gap-3 py-10 text-slate-500">
            <Spinner className="size-4" />
            <span className="text-sm">Geçmiş yükleniyor…</span>
          </div>
        ) : filtered.length === 0 ? (
          <EmptyState
            icon={<History className="size-7" aria-hidden="true" />}
            title="Kayıt bulunamadı."
            description={
              query.trim()
                ? 'Aramayla eşleşen bir sipariş yok.'
                : 'Henüz teslim alınmış ya da iptal edilmiş bir sipariş yok.'
            }
          />
        ) : (
          <div className="thin-scroll -mx-5 -my-5 max-h-[32rem] overflow-auto">
            <table className="w-full min-w-[720px] text-sm">
              <thead className="sticky top-0 bg-slate-50">
                <tr className="border-b border-slate-200">
                  <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-600">
                    Kalem
                  </th>
                  <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-600">
                    Yerleşke
                  </th>
                  <th className="px-4 py-2.5 text-right text-xs font-medium text-slate-600">
                    Miktar
                  </th>
                  <th className="px-4 py-2.5 text-right text-xs font-medium text-slate-600">
                    Tutar
                  </th>
                  <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-600">
                    Durum
                  </th>
                  <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-600">
                    Kapanış
                  </th>
                  <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-600">
                    Not
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filtered.map((order) => (
                  <tr key={order.id} className="hover:bg-slate-50">
                    <td className="px-4 py-2">
                      <p className="font-medium text-slate-900">{order.display_name}</p>
                      <p className="text-xs text-slate-500">#{order.id}</p>
                    </td>
                    <td className="px-4 py-2 text-xs text-slate-600">{order.site_code}</td>
                    <td className="tabular px-4 py-2 text-right font-medium text-slate-900">
                      {formatDecimal(order.quantity)}
                    </td>
                    <td className="tabular px-4 py-2 text-right text-slate-700">
                      {order.total_value_try !== null
                        ? formatCurrency(order.total_value_try)
                        : '—'}
                    </td>
                    <td className="px-4 py-2">
                      <span
                        className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium whitespace-nowrap ${
                          ORDER_STATUS_BADGE[order.status] ?? ''
                        }`}
                      >
                        {order.status_label}
                      </span>
                    </td>
                    <td className="px-4 py-2 text-xs text-slate-600">
                      {formatDateTime(closedAt(order))}
                    </td>
                    <td className="max-w-[16rem] truncate px-4 py-2 text-xs text-slate-500">
                      {order.note ?? '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  )
}
