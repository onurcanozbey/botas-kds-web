/**
 * Sipariş Kanban Panosu
 * =======================
 *
 * İki sütun: Önerildi → Verildi. Teslim Alındı ve İptal Edildi panoda
 * gösterilmez — ikisi de uç durumdur ve süresiz birikip panoyu
 * büyütmemeleri için "Sipariş Geçmişi" sayfasına taşındı
 * (`OrderHistoryPage`). Backend zaten yalnızca bu iki sütunun verisini
 * gönderiyor (`ORDER_BOARD_COLUMNS`); burada ayrıca filtrelemeye gerek yok.
 *
 * Kartlardaki eylem düğmeleri, backend'in her sipariş için gönderdiği
 * `allowed_transitions` listesinden üretilir. İzin verilen geçişler
 * arayüzde SABİT KODLANMAZ — durum makinesi sunucuda tanımlıdır ve tek
 * doğruluk kaynağıdır. Kural değişirse arayüz kendiliğinden uyar.
 *
 * Sürükle-bırak yerine açık düğmeler tercih edildi: geçişler geri
 * alınamaz yan etkiler (stok güncellemesi) üretiyor ve yanlışlıkla
 * sürükleme riski taşıyor.
 *
 * "Teslim al" diğer düğmeler gibi doğrudan durumu değiştirmez: stoğu
 * artıran tek yer Stok Girişi sayfasıdır (aktif kalem kontrolü ve denetim
 * kaydı orada tutarlı işler). Bu yüzden `onReceive` panoyu Stok Girişi'ne
 * yönlendirir; sipariş orada önceden seçili gelir, kullanıcı yalnızca
 * miktarı onaylar.
 */

import { ArrowRight, Ban, Clock, PackageCheck, PackagePlus, Truck } from 'lucide-react'
import type { Order, OrderBoardColumn, OrderStatus } from '../types'
import { formatCurrency, formatDecimal } from '../lib/format'
import { formatDateTime } from '../lib/labels'
import { EmptyState, Spinner } from './ui'

const COLUMN_STYLE: Record<string, { header: string; icon: typeof Clock; accent: string }> = {
  SUGGESTED: { header: 'bg-caution-50 text-caution-800', icon: Clock, accent: 'border-caution-200' },
  PLACED: { header: 'bg-brand-50 text-brand-800', icon: Truck, accent: 'border-brand-200' },
}

const TRANSITION_LABEL: Record<OrderStatus, string> = {
  SUGGESTED: 'Öneriye al',
  PLACED: 'Sipariş ver',
  RECEIVED: 'Teslim al',
  CANCELLED: 'İptal et',
}

const TRANSITION_ICON: Record<OrderStatus, typeof ArrowRight> = {
  SUGGESTED: ArrowRight,
  PLACED: Truck,
  RECEIVED: PackageCheck,
  CANCELLED: Ban,
}

interface Props {
  columns: OrderBoardColumn[]
  canManage: boolean
  pending: boolean
  onMove: (orderId: number, toStatus: OrderStatus) => void
  onReceive: (orderId: number) => void
}

function OrderCard({
  order,
  canManage,
  pending,
  onMove,
  onReceive,
}: {
  order: Order
  canManage: boolean
  pending: boolean
  onMove: (orderId: number, toStatus: OrderStatus) => void
  onReceive: (orderId: number) => void
}) {
  const isVital = order.criticality_class === 'VITAL'

  return (
    <article
      className={`rounded-lg border bg-white p-3 shadow-sm ${
        isVital ? 'border-critical-200' : 'border-slate-200'
      }`}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="truncate text-sm font-medium text-slate-900" title={order.display_name}>
            {order.display_name}
          </p>
          <p className="text-xs text-slate-500">
            {order.site_code}
            {isVital && <span className="ml-1.5 font-medium text-critical-600">· Hayati</span>}
          </p>
        </div>
        <span className="tabular shrink-0 rounded-md bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-700">
          {formatDecimal(order.quantity)}
        </span>
      </div>

      <dl className="mt-2 space-y-0.5 text-[11px] text-slate-500">
        {order.total_value_try !== null && (
          <div className="flex justify-between">
            <dt>Tutar</dt>
            <dd className="tabular text-slate-700">{formatCurrency(order.total_value_try)}</dd>
          </div>
        )}
        {order.reorder_point_at_creation !== null && (
          <div className="flex justify-between" title="Öneri anındaki karar bağlamı">
            <dt>Öneri anı</dt>
            <dd className="tabular text-slate-700">
              stok {formatDecimal(order.stock_at_creation ?? 0)} / ROP{' '}
              {formatDecimal(order.reorder_point_at_creation)}
            </dd>
          </div>
        )}
        <div className="flex justify-between">
          <dt>Önerildi</dt>
          <dd className="text-slate-700">{formatDateTime(order.suggested_at)}</dd>
        </div>
        {order.received_at && (
          <div className="flex justify-between">
            <dt>Teslim</dt>
            <dd className="text-slate-700">{formatDateTime(order.received_at)}</dd>
          </div>
        )}
      </dl>

      {canManage && order.allowed_transitions.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-1.5 border-t border-slate-100 pt-2.5">
          {order.allowed_transitions.map((target) => {
            const Icon = TRANSITION_ICON[target]
            const destructive = target === 'CANCELLED'
            return (
              <button
                key={target}
                type="button"
                disabled={pending}
                onClick={() =>
                  target === 'RECEIVED' ? onReceive(order.id) : onMove(order.id, target)
                }
                title={
                  target === 'RECEIVED'
                    ? 'Stok Girişi sayfasına yönlendirir; miktarı orada onaylarsınız'
                    : undefined
                }
                className={`inline-flex cursor-pointer items-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${
                  destructive
                    ? 'text-slate-500 hover:bg-critical-50 hover:text-critical-700'
                    : 'bg-brand-600 text-white hover:bg-brand-700'
                }`}
              >
                <Icon className="size-3" aria-hidden="true" />
                {TRANSITION_LABEL[target]}
              </button>
            )
          })}
        </div>
      )}
    </article>
  )
}

export function OrderBoard({ columns, canManage, pending, onMove, onReceive }: Props) {
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      {columns.map((column) => {
        const style = COLUMN_STYLE[column.status] ?? COLUMN_STYLE.SUGGESTED
        const Icon = style.icon

        return (
          <section
            key={column.status}
            className={`flex flex-col rounded-xl border ${style.accent} bg-slate-50/60`}
          >
            <header
              className={`flex items-center justify-between gap-2 rounded-t-xl px-4 py-2.5 ${style.header}`}
            >
              <div className="flex items-center gap-2">
                <Icon className="size-4" aria-hidden="true" />
                <h3 className="text-sm font-semibold">{column.label}</h3>
                <span className="tabular rounded-full bg-white/60 px-2 py-0.5 text-xs font-medium">
                  {column.orders.length}
                </span>
              </div>
              {column.total_value_try > 0 && (
                <span className="tabular text-xs font-medium">
                  {formatCurrency(column.total_value_try)}
                </span>
              )}
            </header>

            <div className="thin-scroll max-h-[70vh] flex-1 space-y-2 overflow-y-auto p-3">
              {column.orders.length === 0 ? (
                <EmptyState
                  icon={<PackagePlus className="size-7" aria-hidden="true" />}
                  title="Bu sütunda sipariş yok."
                />
              ) : (
                column.orders.map((order) => (
                  <OrderCard
                    key={order.id}
                    order={order}
                    canManage={canManage}
                    pending={pending}
                    onMove={onMove}
                    onReceive={onReceive}
                  />
                ))
              )}
            </div>
          </section>
        )
      })}
    </div>
  )
}

export function BoardPendingOverlay() {
  return (
    <div className="flex items-center gap-2 text-xs text-slate-500">
      <Spinner className="size-3.5" />
      İşleniyor…
    </div>
  )
}
