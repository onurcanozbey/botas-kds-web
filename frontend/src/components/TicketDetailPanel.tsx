/**
 * Talep Detayı ve Yanıt Paneli
 * ==============================
 *
 * Yöneticinin **iki yanıt yolu** burada somutlaşır:
 *
 *   * **Sipariş oluştur** (`ORDERED`) — talepten bir sipariş kaydı doğar ve
 *     Kanban panosuna düşer. Katalog kalemi bağlı olmayan bir talepte bu yol
 *     kapalıdır (sunucu da reddeder): sipariş, kalem kodu olmadan
 *     yürütülemez.
 *   * **Sipariş gerekmiyor** (`RESOLVED` / `REJECTED`) — açıklama zorunludur.
 *     "Depoda var, X rafından alabilirsiniz" ya da "Bu kalem artık
 *     kullanılmıyor" gibi bir gerekçe olmadan talebi kapatmak, kullanıcıyı
 *     aynı talebi tekrar açmaya iter.
 *
 * Hangi düğmelerin görüneceği `allowed_transitions` alanından üretilir —
 * geçiş kuralları sunucudaki durum makinesinde yaşar, burada kopyalanmaz.
 * Aksi halde kural değiştiğinde arayüz sunucunun reddedeceği bir düğme
 * göstermeye devam ederdi.
 */

import { useEffect, useMemo, useState } from 'react'
import {
  Ban,
  CheckCircle2,
  Lock,
  MessageSquare,
  Package,
  Send,
  ShoppingCart,
  X,
} from 'lucide-react'
import { formatDateTime, formatDuration, TICKET_STATUS_BADGE, URGENCY_BADGE } from '../lib/labels'
import type { TicketDetail, TicketStatus } from '../types'
import { Spinner } from './ui'

interface TicketDetailPanelProps {
  ticket: TicketDetail
  /** Yönetici yanıt yollarını görür; kullanıcı yalnızca mesaj yazabilir. */
  canManage: boolean
  /** Talebi açan kişi mi (kendi talebini kapatabilir). */
  isOwner: boolean
  pending: boolean
  onClose: () => void
  onSendMessage: (body: string, isInternal: boolean) => Promise<void>
  onResolve: (
    toStatus: TicketStatus,
    note: string | null,
    orderQuantity: number | null,
  ) => Promise<boolean>
  onArchive: () => Promise<void>
}

/** Sonuçlandırma yollarının görsel karşılıkları. */
const RESOLVE_ACTIONS: Record<
  string,
  { label: string; icon: typeof CheckCircle2; className: string; needsNote: boolean }
> = {
  IN_REVIEW: {
    label: 'İncelemeye al',
    icon: MessageSquare,
    className: 'btn-secondary',
    needsNote: false,
  },
  ORDERED: {
    label: 'Sipariş oluştur',
    icon: ShoppingCart,
    className: 'btn-primary',
    needsNote: false,
  },
  RESOLVED: {
    label: 'Sipariş gerekmiyor — çözüldü',
    icon: CheckCircle2,
    className: 'btn-secondary',
    needsNote: true,
  },
  REJECTED: {
    label: 'Talebi reddet',
    icon: Ban,
    className: 'btn-secondary',
    needsNote: true,
  },
}

export function TicketDetailPanel({
  ticket,
  canManage,
  isOwner,
  pending,
  onClose,
  onSendMessage,
  onResolve,
  onArchive,
}: TicketDetailPanelProps) {
  const [message, setMessage] = useState('')
  const [internal, setInternal] = useState(false)
  const [activeAction, setActiveAction] = useState<TicketStatus | null>(null)
  const [note, setNote] = useState('')
  const [orderQuantity, setOrderQuantity] = useState('')

  // Başka bir talebe geçildiğinde yarım kalan taslak taşınmamalı.
  useEffect(() => {
    setMessage('')
    setInternal(false)
    setActiveAction(null)
    setNote('')
    setOrderQuantity(ticket.quantity_requested ? String(ticket.quantity_requested) : '')
  }, [ticket.id, ticket.quantity_requested])

  // Düğme sırası sabit tutulur. `allowed_transitions` sunucuda bir kümeden
  // üretildiği için sırası garanti değil; sıralamadan geçirmezsek aynı
  // ekranda düğmeler yer değiştirir ve yönetici yanlış olana basabilir.
  const actions = useMemo(() => {
    const order = Object.keys(RESOLVE_ACTIONS)
    return ticket.allowed_transitions
      .filter((status) => status in RESOLVE_ACTIONS)
      .sort((a, b) => order.indexOf(a) - order.indexOf(b))
      .map((status) => ({ status, ...RESOLVE_ACTIONS[status] }))
  }, [ticket.allowed_transitions])

  const closed = ticket.status === 'CLOSED'
  const canArchive = ticket.allowed_transitions.includes('CLOSED') && (isOwner || canManage)

  /** Sipariş yolu yalnızca katalog kalemi bağlıysa açıktır. */
  const orderBlocked = ticket.catalog_id === null

  const handleSend = async () => {
    const body = message.trim()
    if (!body) return
    await onSendMessage(body, internal)
    setMessage('')
    setInternal(false)
  }

  const handleResolve = async (status: TicketStatus) => {
    const config = RESOLVE_ACTIONS[status]
    const trimmedNote = note.trim()
    if (config.needsNote && !trimmedNote) return

    const quantity = orderQuantity.trim() === '' ? null : Number(orderQuantity)
    const ok = await onResolve(
      status,
      trimmedNote || null,
      status === 'ORDERED' && quantity !== null && Number.isFinite(quantity) ? quantity : null,
    )
    if (ok) {
      setActiveAction(null)
      setNote('')
    }
  }

  return (
    <div className="flex h-full flex-col">
      {/* ---- Başlık ---- */}
      <header className="flex items-start justify-between gap-3 border-b border-slate-200 px-5 py-4">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className="tabular text-xs font-medium text-slate-400">#{ticket.id}</span>
            <span
              className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                URGENCY_BADGE[ticket.urgency] ?? ''
              }`}
            >
              {ticket.urgency_label}
            </span>
            <span
              className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                TICKET_STATUS_BADGE[ticket.status] ?? ''
              }`}
            >
              {ticket.status_label}
            </span>
            <span className="text-[11px] text-slate-400">{ticket.ticket_type_label}</span>
          </div>
          <h3 className="mt-1.5 text-sm font-semibold text-slate-900">{ticket.title}</h3>
        </div>
        <button
          type="button"
          onClick={onClose}
          className="shrink-0 cursor-pointer rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
          aria-label="Detayı kapat"
        >
          <X className="size-4" />
        </button>
      </header>

      <div className="thin-scroll flex-1 overflow-y-auto">
        {/* ---- Künye ---- */}
        <dl className="grid grid-cols-2 gap-x-4 gap-y-2.5 border-b border-slate-100 px-5 py-4 text-xs">
          <div>
            <dt className="text-slate-500">Talep eden</dt>
            <dd className="mt-0.5 font-medium text-slate-900">{ticket.created_by_name}</dd>
          </div>
          <div>
            <dt className="text-slate-500">Yerleşke</dt>
            <dd className="mt-0.5 font-medium text-slate-900">{ticket.site_name}</dd>
          </div>
          <div>
            <dt className="text-slate-500">Malzeme</dt>
            <dd className="mt-0.5 font-medium text-slate-900">
              {ticket.item_name ?? ticket.item_description ?? '—'}
              {/* Kod, addan farklıysa gösterilir; bazı kalemlerde ikisi
                  aynı olduğundan koşulsuz basmak "BaretBaret" üretirdi. */}
              {ticket.item_code && ticket.item_code !== ticket.item_name && (
                <span className="ml-1.5 font-mono text-[11px] text-slate-400">
                  {ticket.item_code}
                </span>
              )}
            </dd>
          </div>
          <div>
            <dt className="text-slate-500">Talep edilen miktar</dt>
            <dd className="tabular mt-0.5 font-medium text-slate-900">
              {ticket.quantity_requested ?? '—'}
            </dd>
          </div>
          <div>
            <dt className="text-slate-500">Açılış</dt>
            <dd className="mt-0.5 font-medium text-slate-900">
              {formatDateTime(ticket.created_at)}
            </dd>
          </div>
          <div>
            <dt className="text-slate-500">İlk yanıt süresi</dt>
            <dd className="mt-0.5 font-medium text-slate-900">
              {formatDuration(ticket.response_hours)}
            </dd>
          </div>
          <div>
            <dt className="text-slate-500">
              {ticket.resolved_at ? 'Sonuçlanma süresi' : 'Bekleme süresi'}
            </dt>
            <dd className="mt-0.5 font-medium text-slate-900">
              {formatDuration(ticket.age_hours)}
            </dd>
          </div>
          {ticket.order_id !== null && (
            <div className="col-span-2">
              <dt className="text-slate-500">Oluşan sipariş</dt>
              <dd className="mt-0.5 inline-flex items-center gap-1.5 font-medium text-healthy-700">
                <ShoppingCart className="size-3.5" aria-hidden="true" />#{ticket.order_id} —
                Sipariş Takip panosunda izlenebilir
              </dd>
            </div>
          )}
        </dl>

        {ticket.description && (
          <div className="border-b border-slate-100 px-5 py-4">
            <p className="text-xs text-slate-500">Açıklama</p>
            <p className="mt-1 text-sm leading-relaxed whitespace-pre-wrap text-slate-700">
              {ticket.description}
            </p>
          </div>
        )}

        {/* ---- Yazışma ---- */}
        <div className="space-y-3 px-5 py-4">
          <p className="text-xs font-medium text-slate-500">
            Yazışma ({ticket.messages.length})
          </p>

          {ticket.messages.length === 0 && (
            <p className="text-xs text-slate-400">Henüz mesaj yok.</p>
          )}

          {ticket.messages.map((entry) => (
            <div
              key={entry.id}
              className={`rounded-lg px-3 py-2 text-sm ${
                entry.is_system
                  ? 'bg-slate-50 text-slate-600'
                  : entry.author_is_admin
                    ? 'bg-brand-50 text-slate-800'
                    : 'bg-white text-slate-800 ring-1 ring-slate-200'
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-[11px] font-medium text-slate-600">
                  {entry.is_system ? 'Sistem' : entry.author_name}
                  {entry.is_internal && (
                    <span className="ml-1.5 inline-flex items-center gap-0.5 text-caution-600">
                      <Lock className="size-2.5" aria-hidden="true" />
                      iç not
                    </span>
                  )}
                </span>
                <span className="text-[11px] text-slate-400">
                  {formatDateTime(entry.created_at)}
                </span>
              </div>
              <p className="mt-1 leading-relaxed whitespace-pre-wrap">{entry.body}</p>
            </div>
          ))}
        </div>
      </div>

      {/* ---- Eylemler ---- */}
      <footer className="border-t border-slate-200 px-5 py-4">
        {closed ? (
          <p className="text-center text-xs text-slate-400">
            Bu talep kapatıldı; yeni mesaj eklenemez.
          </p>
        ) : (
          <div className="space-y-3">
            {/* Mesaj kutusu */}
            <div className="flex items-end gap-2">
              <textarea
                rows={2}
                value={message}
                onChange={(e) => setMessage(e.target.value)}
                placeholder={
                  canManage ? 'Yanıt veya iç not yazın…' : 'Talebinize ek bilgi yazın…'
                }
                className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
              />
              <button
                type="button"
                onClick={handleSend}
                disabled={pending || message.trim().length === 0}
                className="btn-secondary shrink-0"
              >
                {pending ? <Spinner /> : <Send className="size-4" aria-hidden="true" />}
                Gönder
              </button>
            </div>

            {canManage && (
              <label className="flex cursor-pointer items-center gap-2 text-xs text-slate-600">
                <input
                  type="checkbox"
                  checked={internal}
                  onChange={(e) => setInternal(e.target.checked)}
                  className="cursor-pointer rounded border-slate-300"
                />
                İç not (talebi açan kullanıcı göremez)
              </label>
            )}

            {/* Yönetici yanıt yolları */}
            {canManage && actions.length > 0 && (
              <div className="space-y-2 border-t border-slate-100 pt-3">
                <p className="text-xs font-medium text-slate-500">Talebi sonuçlandır</p>
                <div className="flex flex-wrap gap-2">
                  {actions.map((action) => {
                    const Icon = action.icon
                    const disabled = action.status === 'ORDERED' && orderBlocked
                    return (
                      <button
                        key={action.status}
                        type="button"
                        disabled={pending || disabled}
                        title={
                          disabled
                            ? 'Sipariş için talebin bir katalog kalemine bağlı olması gerekir.'
                            : undefined
                        }
                        onClick={() =>
                          setActiveAction((current) =>
                            current === action.status ? null : (action.status as TicketStatus),
                          )
                        }
                        className={`${action.className} py-1.5 text-xs ${
                          activeAction === action.status ? 'ring-2 ring-brand-400' : ''
                        }`}
                      >
                        <Icon className="size-3.5" aria-hidden="true" />
                        {action.label}
                      </button>
                    )
                  })}
                </div>

                {activeAction && (
                  <div className="space-y-2 rounded-lg bg-slate-50 px-3 py-3">
                    {activeAction === 'ORDERED' && (
                      <div>
                        <label className="mb-1 block text-xs font-medium text-slate-700">
                          Sipariş miktarı
                        </label>
                        <input
                          type="number"
                          min={0}
                          step="any"
                          value={orderQuantity}
                          onChange={(e) => setOrderQuantity(e.target.value)}
                          className="tabular w-32 rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
                        />
                        <p className="mt-1 text-xs text-slate-500">
                          Boş bırakılırsa talep edilen miktar kullanılır.
                        </p>
                      </div>
                    )}
                    <div>
                      <label className="mb-1 block text-xs font-medium text-slate-700">
                        Açıklama
                        {RESOLVE_ACTIONS[activeAction]?.needsNote && (
                          <span className="text-critical-500"> *</span>
                        )}
                      </label>
                      <textarea
                        rows={2}
                        value={note}
                        onChange={(e) => setNote(e.target.value)}
                        placeholder={
                          activeAction === 'RESOLVED'
                            ? 'Örn. Depoda 12 adet mevcut, C-3 rafından teslim alabilirsiniz.'
                            : 'Kararınızın gerekçesi'
                        }
                        className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                      />
                      {RESOLVE_ACTIONS[activeAction]?.needsNote && (
                        <p className="mt-1 text-xs text-slate-500">
                          Kullanıcı kararın gerekçesini görmeli — açıklama zorunludur.
                        </p>
                      )}
                    </div>
                    <button
                      type="button"
                      disabled={
                        pending ||
                        (RESOLVE_ACTIONS[activeAction]?.needsNote && note.trim().length === 0)
                      }
                      onClick={() => handleResolve(activeAction)}
                      className="btn-primary py-1.5 text-xs"
                    >
                      {pending ? <Spinner /> : null}
                      Onayla ve uygula
                    </button>
                  </div>
                )}
              </div>
            )}

            {canArchive && (
              <button
                type="button"
                onClick={onArchive}
                disabled={pending}
                className="btn-secondary w-full py-1.5 text-xs"
              >
                <CheckCircle2 className="size-3.5" aria-hidden="true" />
                {isOwner && !canManage
                  ? 'Sorun giderildi — talebi kapat'
                  : 'Talebi kapat'}
              </button>
            )}

            {!canManage && actions.length > 0 && (
              <p className="flex items-start gap-1.5 text-xs text-slate-400">
                <Package className="mt-0.5 size-3 shrink-0" aria-hidden="true" />
                Talebiniz yerleşke yöneticinizin kuyruğunda; sonuçlandığında burada
                görünecek.
              </p>
            )}
          </div>
        )}
      </footer>
    </div>
  )
}
