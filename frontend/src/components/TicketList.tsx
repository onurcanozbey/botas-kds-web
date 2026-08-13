/**
 * Talep Listesi
 * ==============
 *
 * Hem kullanıcının "Taleplerim" listesi hem yöneticinin kuyruğu bu bileşeni
 * kullanır; fark yalnızca gösterilen üstverilerde (`showRequester`).
 *
 * Sıralama SUNUCUDAN gelir (yanıtlanmamış → aciliyet → eskilik). İstemcide
 * yeniden sıralamak, iki tarafın kuyruk tanımını ayrıştırırdı: yöneticinin
 * ekranındaki ilk talep ile sistemin "en acil" saydığı talep farklı olurdu.
 */

import { AlertTriangle, Clock, Inbox, MessageSquare, Package } from 'lucide-react'
import { formatDuration, TICKET_STATUS_BADGE, URGENCY_BADGE } from '../lib/labels'
import type { Ticket } from '../types'
import { EmptyState } from './ui'

interface TicketListProps {
  tickets: Ticket[]
  selectedId: number | null
  onSelect: (ticketId: number) => void
  /** Yönetici kuyruğunda talebi açan kişi ve yerleşke de gösterilir. */
  showRequester?: boolean
  emptyTitle?: string
  emptyDescription?: string
}

export function TicketList({
  tickets,
  selectedId,
  onSelect,
  showRequester = false,
  emptyTitle = 'Henüz talep yok',
  emptyDescription,
}: TicketListProps) {
  if (tickets.length === 0) {
    return (
      <EmptyState
        icon={<Inbox className="size-10" />}
        title={emptyTitle}
        description={emptyDescription}
      />
    )
  }

  return (
    <ul className="divide-y divide-slate-100">
      {tickets.map((ticket) => {
        const active = ticket.id === selectedId
        // Yanıtlanmamış açık talepler görsel olarak öne çıkar: yöneticinin
        // kuyruğunda gözden kaçmamaları gerekir.
        const unanswered = ticket.first_response_at === null && ticket.status === 'OPEN'

        return (
          <li key={ticket.id}>
            <button
              type="button"
              onClick={() => onSelect(ticket.id)}
              className={`w-full cursor-pointer px-4 py-3 text-left transition-colors ${
                active ? 'bg-brand-50' : 'hover:bg-slate-50'
              }`}
            >
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span className="tabular text-xs font-medium text-slate-400">
                      #{ticket.id}
                    </span>
                    <span
                      className={`inline-flex rounded-full px-2 py-0.5 text-[11px] font-medium ${
                        URGENCY_BADGE[ticket.urgency] ?? ''
                      }`}
                    >
                      {ticket.urgency_label}
                    </span>
                    {unanswered && (
                      <span
                        title="Henüz yanıtlanmadı"
                        className="inline-flex items-center gap-1 text-[11px] font-medium text-critical-600"
                      >
                        <AlertTriangle className="size-3" aria-hidden="true" />
                        yanıtsız
                      </span>
                    )}
                  </div>

                  {/* Kesmek yerine iki satıra sarmalanır. Talep başlığı
                      kuyruktaki tek ayırt edici bilgidir; "Gaz maskesi
                      filtresi acil ih…" gibi kesilmiş bir başlık, yöneticinin
                      talebi açmadan önce ne olduğunu anlamasını engeller. */}
                  <p className="mt-1 line-clamp-2 text-sm leading-snug font-medium text-slate-900">
                    {ticket.title}
                  </p>

                  <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500">
                    <span className="inline-flex min-w-0 items-center gap-1">
                      <Package className="size-3 shrink-0" aria-hidden="true" />
                      <span className="break-words">
                        {ticket.item_name ?? ticket.item_description ?? 'Katalog dışı'}
                      </span>
                    </span>
                    {/* `age_hours` sonuçlanmış taleplerde ÇÖZÜM SÜRESİNİ,
                        açık taleplerde bekleme süresini ölçer; etiket buna
                        göre değişmeli, aksi halde 8 saatte çözülmüş bir
                        talep "8 saat önce açıldı" gibi okunur. */}
                    <span
                      className="inline-flex items-center gap-1"
                      title={
                        ticket.resolved_at
                          ? 'Açılıştan sonuçlanmaya kadar geçen süre'
                          : 'Talebin açık kalma süresi'
                      }
                    >
                      <Clock className="size-3" aria-hidden="true" />
                      {ticket.resolved_at
                        ? `${formatDuration(ticket.age_hours)} içinde sonuçlandı`
                        : `${formatDuration(ticket.age_hours)} bekliyor`}
                    </span>
                    {ticket.message_count > 0 && (
                      <span className="inline-flex items-center gap-1">
                        <MessageSquare className="size-3" aria-hidden="true" />
                        {ticket.message_count}
                      </span>
                    )}
                  </div>

                  {showRequester && (
                    // Birim adları uzun ("Petrol İşletmeleri Bölge Müdürlüğü");
                    // kesildiğinde yönetici hangi yerleşkeden geldiğini
                    // ayırt edemiyordu.
                    <p className="mt-1 text-xs leading-snug text-slate-400">
                      {ticket.created_by_name} · {ticket.site_name}
                    </p>
                  )}
                </div>

                <span
                  className={`shrink-0 rounded-full px-2 py-0.5 text-[11px] font-medium whitespace-nowrap ${
                    TICKET_STATUS_BADGE[ticket.status] ?? ''
                  }`}
                >
                  {ticket.status_label}
                </span>
              </div>
            </button>
          </li>
        )
      })}
    </ul>
  )
}
