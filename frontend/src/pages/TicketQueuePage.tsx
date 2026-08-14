/**
 * Yönetici Talep Kuyruğu
 * ========================
 *
 * Sahadan gelen taleplerin karşılandığı ekran. Kuyruk sırası SUNUCUDAN
 * gelir: önce hiç yanıtlanmamışlar, sonra aciliyet, sonra eskilik. İstemcide
 * yeniden sıralamak, "sistemin en acil saydığı talep" ile "ekranın ilk
 * satırı" arasında sessiz bir ayrışma yaratırdı.
 *
 * Üstteki dört gösterge kuyruk sağlığını ölçer. Ortalama yanıt süresi
 * SUNUCUDA hesaplanır (tek doğruluk kaynağı ilkesi); burada yalnızca
 * biçimlendirilir.
 *
 * Kapsam: yerleşke yöneticisi yalnızca kendi yerleşkesinin taleplerini
 * görür — bu sınır sunucuda uygulanır, buradaki yerleşke seçici yalnızca
 * sistem yöneticisi için anlamlıdır.
 */

import { useEffect } from 'react'
import { AlertTriangle, Clock, Inbox, MailQuestion, RefreshCw } from 'lucide-react'
import { TicketDetailPanel } from '../components/TicketDetailPanel'
import { TicketList } from '../components/TicketList'
import { EmptyState, ErrorBanner, Spinner } from '../components/ui'
import { formatDuration } from '../lib/labels'
import { useAuthStore } from '../store/useAuthStore'
import { useCatalogStore } from '../store/useCatalogStore'
import { useNotificationStore } from '../store/useNotificationStore'
import { useTicketStore } from '../store/useTicketStore'
import type { TicketStatus } from '../types'

/** Kuyruk filtreleri. `null` = tüm durumlar. */
const STATUS_FILTERS: Array<{ value: TicketStatus | null; label: string }> = [
  { value: null, label: 'Tümü' },
  { value: 'OPEN', label: 'Açık' },
  { value: 'IN_REVIEW', label: 'İncelemede' },
  { value: 'ORDERED', label: 'Sipariş verildi' },
  { value: 'RESOLVED', label: 'Çözüldü' },
  { value: 'CLOSED', label: 'Kapandı' },
]

export function TicketQueuePage() {
  const user = useAuthStore((state) => state.user)
  const selectedSiteId = useCatalogStore((state) => state.selectedSiteId)

  const tickets = useTicketStore((state) => state.tickets)
  const selected = useTicketStore((state) => state.selected)
  const summary = useTicketStore((state) => state.summary)
  const statusFilter = useTicketStore((state) => state.statusFilter)
  const loading = useTicketStore((state) => state.loading)
  const refreshing = useTicketStore((state) => state.refreshing)
  const actionPending = useTicketStore((state) => state.actionPending)
  const error = useTicketStore((state) => state.error)
  const notice = useTicketStore((state) => state.notice)

  const loadOptions = useTicketStore((state) => state.loadOptions)
  const loadTickets = useTicketStore((state) => state.loadTickets)
  const loadSummary = useTicketStore((state) => state.loadSummary)
  const setOnlyMine = useTicketStore((state) => state.setOnlyMine)
  const setStatusFilter = useTicketStore((state) => state.setStatusFilter)
  const openTicket = useTicketStore((state) => state.openTicket)
  const closeDetail = useTicketStore((state) => state.closeDetail)
  const sendMessage = useTicketStore((state) => state.sendMessage)
  const resolve = useTicketStore((state) => state.resolve)
  const archive = useTicketStore((state) => state.archive)
  const clearMessages = useTicketStore((state) => state.clearMessages)
  const refreshNotifications = useNotificationStore((state) => state.refresh)

  // Yönetici kuyruğu: yerleşkedeki HERKESİN talepleri.
  useEffect(() => {
    setOnlyMine(false)
    void loadOptions()
  }, [setOnlyMine, loadOptions])

  // Yerleşke veya durum filtresi değiştiğinde yeniden çekilir. Depodaki
  // sıra numarası koruması, hızlı geçişlerde eski yanıtın yenisini ezmesini
  // engeller.
  useEffect(() => {
    void loadTickets(selectedSiteId)
    void loadSummary(selectedSiteId)
  }, [selectedSiteId, statusFilter, loadTickets, loadSummary])

  // Bir talep sonuçlandığında kuyruk sağlığı da değişir (açık sayısı düşer,
  // ilk yanıt süresi ortalaması güncellenir). Özeti tazelemezsek üstteki
  // göstergeler listeyle çelişir — kullanıcı hangisine güveneceğini bilemez.
  //
  // Navigasyondaki rozet de aynı sebeple tazelenir: kullanıcı az önce
  // yanıtladığı talebin hâlâ "bekliyor" göründüğünü görürse sisteme güvenmez.
  const refreshSummary = () => {
    void loadSummary(selectedSiteId)
    void refreshNotifications(selectedSiteId)
  }

  const metrics = [
    {
      label: 'Açık talep',
      value: summary ? String(summary.open_count) : '—',
      icon: Inbox,
      tone: 'text-brand-700',
    },
    {
      label: 'Yanıtlanmamış',
      value: summary ? String(summary.unanswered_count) : '—',
      icon: MailQuestion,
      tone: summary && summary.unanswered_count > 0 ? 'text-caution-700' : 'text-slate-700',
    },
    {
      label: 'Kritik aciliyet',
      value: summary ? String(summary.critical_count) : '—',
      icon: AlertTriangle,
      tone: summary && summary.critical_count > 0 ? 'text-critical-700' : 'text-slate-700',
    },
    {
      label: 'Ortalama ilk yanıt',
      value: summary ? formatDuration(summary.average_response_hours) : '—',
      icon: Clock,
      tone: 'text-slate-700',
    },
  ]

  return (
    <div className="space-y-5">
      {/* ---- Kuyruk sağlığı ---- */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {metrics.map((metric) => {
          const Icon = metric.icon
          return (
            <div key={metric.label} className="card px-5 py-4">
              <div className="flex items-center justify-between gap-3">
                <div className="min-w-0">
                  <p className="text-xs text-slate-500">{metric.label}</p>
                  <p className={`tabular mt-1 text-2xl font-semibold ${metric.tone}`}>
                    {metric.value}
                  </p>
                </div>
                <Icon className="size-5 shrink-0 text-slate-300" aria-hidden="true" />
              </div>
            </div>
          )
        })}
      </div>

      {summary?.oldest_open_hours != null && summary.open_count > 0 && (
        <p className="text-xs text-slate-500">
          En eski açık talep {formatDuration(summary.oldest_open_hours)} önce açıldı.
        </p>
      )}

      {notice && (
        <div
          role="status"
          className="flex items-center justify-between gap-3 rounded-lg border border-healthy-200 bg-healthy-50 px-4 py-3 text-sm text-healthy-800"
        >
          {notice}
          <button
            type="button"
            onClick={clearMessages}
            className="cursor-pointer text-xs text-healthy-700 underline"
          >
            kapat
          </button>
        </div>
      )}
      {error && <ErrorBanner message={error} />}

      {/* ---- Kuyruk + detay ---- */}
      <div className="grid gap-5 lg:grid-cols-[minmax(0,420px)_minmax(0,1fr)]">
        <section className="card overflow-hidden">
          <header className="card-header flex-col items-stretch gap-3">
            <div className="flex items-start justify-between gap-3">
              {/* `min-w-0` şart: flex öğesinin varsayılan `min-width: auto`
                  değeri, uzun alt başlığın kutuyu içeriği kadar geniş
                  tutmasına ve "Yenile" düğmesini kartın dışına itmesine yol
                  açıyordu (kartta `overflow-hidden` olduğu için düğme
                  görünmüyordu). */}
              <div className="min-w-0">
                <h2 className="card-title">Talep Kuyruğu</h2>
                <p className="mt-0.5 text-xs text-slate-500">
                  {user?.is_super_admin
                    ? 'Tüm yerleşkeler — üstteki seçiciyle daraltabilirsiniz.'
                    : `${user?.site_name ?? 'Yerleşkeniz'} talepleri`}
                </p>
              </div>
              <button
                type="button"
                onClick={() => {
                  void loadTickets(selectedSiteId)
                  void loadSummary(selectedSiteId)
                }}
                disabled={refreshing}
                className="btn-secondary shrink-0 py-1.5 text-xs"
              >
                {refreshing ? <Spinner /> : <RefreshCw className="size-3.5" aria-hidden="true" />}
                Yenile
              </button>
            </div>

            {/* Yatay kaydırma yerine sarmalama: 420px'lik kolonda altı filtre
                tek satıra sığmıyor ve kaydırılabilir olduğu belli olmadığı
                için "Kapandı" seçeneği kullanıcıya hiç görünmüyordu. */}
            <div className="flex flex-wrap gap-1">
              {STATUS_FILTERS.map((filter) => (
                <button
                  key={filter.label}
                  type="button"
                  onClick={() => setStatusFilter(filter.value)}
                  className={`cursor-pointer rounded-full px-3 py-1 text-xs font-medium whitespace-nowrap transition-colors ${
                    statusFilter === filter.value
                      ? 'bg-brand-600 text-white'
                      : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                  }`}
                >
                  {filter.label}
                </button>
              ))}
            </div>
          </header>

          {loading ? (
            <div className="flex items-center justify-center gap-2 px-6 py-12 text-sm text-slate-500">
              <Spinner /> Kuyruk yükleniyor…
            </div>
          ) : (
            <TicketList
              tickets={tickets}
              selectedId={selected?.id ?? null}
              onSelect={(id) => void openTicket(id)}
              showRequester
              emptyTitle="Kuyrukta talep yok"
              emptyDescription="Bu filtreye uyan bir talep bulunmuyor."
            />
          )}
        </section>

        <section className="card min-h-[520px] overflow-hidden">
          {selected ? (
            <TicketDetailPanel
              ticket={selected}
              canManage
              isOwner={selected.created_by_username === user?.username}
              pending={actionPending}
              onClose={closeDetail}
              onSendMessage={async (body, isInternal) => {
                await sendMessage(selected.id, body, isInternal)
                // İlk yanıt, "yanıtlanmamış" sayısını düşürür.
                refreshSummary()
              }}
              onResolve={async (status, note, quantity) => {
                const ok = await resolve(selected.id, {
                  to_status: status,
                  note,
                  order_quantity: quantity,
                })
                refreshSummary()
                return ok
              }}
              onArchive={async () => {
                await archive(selected.id)
                refreshSummary()
              }}
            />
          ) : (
            <EmptyState
              icon={<Inbox className="size-10" />}
              title="Bir talep seçin"
              description="Talebi açtığınızda iki yanıt yolunu görürsünüz: sipariş oluşturmak ya da sipariş gerekmediğini gerekçesiyle bildirmek."
            />
          )}
        </section>
      </div>
    </div>
  )
}
