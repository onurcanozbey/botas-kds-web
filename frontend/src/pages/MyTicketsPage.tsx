/**
 * Saha Kullanıcısı Portalı — "Taleplerim"
 * =========================================
 *
 * Saha kullanıcısının gördüğü TEK sayfa. Analitik ekranlar (Weibull eğrisi,
 * EOQ maliyet grafiği, ABC/VED sınıflandırması, Pareto) bu role hiç
 * gösterilmez: kullanıcının işi karar modelini incelemek değil, ihtiyacını
 * bildirmek ve takip etmek.
 *
 * Üç bölüm:
 *
 *   1. **Talep oluştur** — sisteme girdi.
 *   2. **Taleplerim** — durum takibi ve yöneticiyle yazışma.
 *   3. **Yerleşkemin stok durumu** — salt okunur. Kullanıcı talep açmadan
 *      önce "zaten var mı?" sorusunu yanıtlayabilsin diye konuldu; gereksiz
 *      talep sayısını düşürür. Yalnızca miktar ve durum gösterilir, maliyet
 *      ve politika parametreleri gösterilmez.
 */

import { useEffect, useMemo, useState } from 'react'
import { Building2, Inbox, PackageSearch, PlusCircle, RefreshCw } from 'lucide-react'
import { fetchCatalog, fetchCatalogAnalysis, toErrorMessage } from '../api/client'
import { TicketDetailPanel } from '../components/TicketDetailPanel'
import { TicketForm } from '../components/TicketForm'
import { TicketList } from '../components/TicketList'
import { Card, EmptyState, ErrorBanner, Spinner, StatusBadge } from '../components/ui'
import { formatDecimal } from '../lib/format'
import { useAuthStore } from '../store/useAuthStore'
import { useCatalogStore } from '../store/useCatalogStore'
import { useTicketStore } from '../store/useTicketStore'
import type { CatalogItem, ItemDecision } from '../types'

type Tab = 'new' | 'mine' | 'stock'

const TABS: Array<{ key: Tab; label: string; icon: typeof PlusCircle }> = [
  { key: 'new', label: 'Yeni Talep', icon: PlusCircle },
  { key: 'mine', label: 'Taleplerim', icon: Inbox },
  { key: 'stock', label: 'Yerleşkemin Stoğu', icon: PackageSearch },
]

export function MyTicketsPage() {
  const user = useAuthStore((state) => state.user)
  const categories = useCatalogStore((state) => state.categories)

  const tickets = useTicketStore((state) => state.tickets)
  const selected = useTicketStore((state) => state.selected)
  const options = useTicketStore((state) => state.options)
  const loading = useTicketStore((state) => state.loading)
  const refreshing = useTicketStore((state) => state.refreshing)
  const actionPending = useTicketStore((state) => state.actionPending)
  const error = useTicketStore((state) => state.error)
  const notice = useTicketStore((state) => state.notice)

  const loadOptions = useTicketStore((state) => state.loadOptions)
  const loadTickets = useTicketStore((state) => state.loadTickets)
  const setOnlyMine = useTicketStore((state) => state.setOnlyMine)
  const openTicket = useTicketStore((state) => state.openTicket)
  const closeDetail = useTicketStore((state) => state.closeDetail)
  const submitTicket = useTicketStore((state) => state.submitTicket)
  const sendMessage = useTicketStore((state) => state.sendMessage)
  const resolve = useTicketStore((state) => state.resolve)
  const archive = useTicketStore((state) => state.archive)
  const clearMessages = useTicketStore((state) => state.clearMessages)

  const [tab, setTab] = useState<Tab>('mine')
  const [catalog, setCatalog] = useState<CatalogItem[]>([])
  const [stockRows, setStockRows] = useState<ItemDecision[]>([])
  const [stockError, setStockError] = useState<string | null>(null)
  const [stockLoading, setStockLoading] = useState(false)

  // Kullanıcı yalnızca KENDİ taleplerini görür; sunucu da bu kapsamı
  // uyguluyor ama bayrağı açıkça kuruyoruz ki liste, rol değişse bile
  // "taleplerim" anlamını korusun.
  useEffect(() => {
    setOnlyMine(true)
    void loadOptions()
    void loadTickets()
  }, [setOnlyMine, loadOptions, loadTickets])

  // Katalog ve stok durumu yalnızca bu sayfada gerekli; kabuk düzeyinde
  // yüklemek her sayfaya gereksiz istek eklerdi.
  //
  // Ham envanter yerine katalog analizi çekiliyor: "azaldı mı?" sorusunun
  // yanıtı yeniden sipariş noktasına göre verilir, bu da yalnızca analizde
  // hesaplanır. Yerleşke sunucuda oturumdan belirlenir, parametre geçmiyoruz.
  useEffect(() => {
    let cancelled = false
    setStockLoading(true)
    Promise.all([fetchCatalog(), fetchCatalogAnalysis()])
      .then(([catalogData, analysis]) => {
        if (cancelled) return
        setCatalog(catalogData)
        setStockRows(analysis.decisions)
      })
      .catch((err) => {
        if (!cancelled) setStockError(toErrorMessage(err))
      })
      .finally(() => {
        if (!cancelled) setStockLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [])

  const categoryLabels = useMemo(() => {
    const map: Record<string, string> = {}
    for (const info of categories) map[info.category] = info.label
    return map
  }, [categories])

  const openCount = tickets.filter(
    (t) => t.status !== 'CLOSED' && t.status !== 'REJECTED',
  ).length

  const handleSubmit = async (payload: Parameters<typeof submitTicket>[0]) => {
    const ok = await submitTicket(payload)
    if (ok) setTab('mine') // gönderilen talebi hemen listede görsün
    return ok
  }

  return (
    <div className="space-y-5">
      {/* ---- Karşılama ---- */}
      <div className="card px-5 py-4">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-base font-semibold text-slate-900">
              Merhaba, {user?.full_name}
            </h1>
            <p className="mt-0.5 flex items-center gap-1.5 text-sm text-slate-500">
              <Building2 className="size-3.5" aria-hidden="true" />
              {user?.site_name ?? 'Yerleşke atanmamış'}
              {user?.title && <span className="text-slate-400">· {user.title}</span>}
            </p>
          </div>
          <div className="flex items-center gap-4 text-sm">
            <div className="text-right">
              <p className="tabular text-lg font-semibold text-brand-700">{openCount}</p>
              <p className="text-xs text-slate-500">açık talebiniz</p>
            </div>
            <button
              type="button"
              onClick={() => void loadTickets()}
              disabled={refreshing}
              className="btn-secondary py-1.5 text-xs"
            >
              {refreshing ? <Spinner /> : <RefreshCw className="size-3.5" aria-hidden="true" />}
              Yenile
            </button>
          </div>
        </div>
      </div>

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

      {/* ---- Sekmeler ---- */}
      <div className="flex gap-1 rounded-lg bg-white p-1 ring-1 ring-slate-200">
        {TABS.map((item) => {
          const Icon = item.icon
          const active = tab === item.key
          return (
            <button
              key={item.key}
              type="button"
              onClick={() => setTab(item.key)}
              className={`flex flex-1 cursor-pointer items-center justify-center gap-2 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                active
                  ? 'bg-brand-600 text-white'
                  : 'text-slate-600 hover:bg-slate-50'
              }`}
            >
              <Icon className="size-4" aria-hidden="true" />
              {item.label}
            </button>
          )
        })}
      </div>

      {/* ---- Yeni talep ---- */}
      {tab === 'new' && (
        <Card
          title="Yeni malzeme talebi"
          subtitle={`Talep, ${user?.site_name ?? 'yerleşkeniz'} için açılır ve yerleşke yöneticinize iletilir.`}
        >
          <TicketForm
            options={options}
            catalog={catalog}
            categoryLabels={categoryLabels}
            pending={actionPending}
            onSubmit={handleSubmit}
          />
        </Card>
      )}

      {/* ---- Taleplerim ---- */}
      {tab === 'mine' && (
        <div className="grid gap-5 lg:grid-cols-[minmax(0,380px)_minmax(0,1fr)]">
          <section className="card overflow-hidden">
            <header className="card-header">
              <h2 className="card-title">Taleplerim</h2>
            </header>
            {loading ? (
              <div className="flex items-center justify-center gap-2 px-6 py-12 text-sm text-slate-500">
                <Spinner /> Talepler yükleniyor…
              </div>
            ) : (
              <TicketList
                tickets={tickets}
                selectedId={selected?.id ?? null}
                onSelect={(id) => void openTicket(id)}
                emptyTitle="Henüz talep açmadınız"
                emptyDescription="Bir malzeme eksikse veya bir cihaz arızalandıysa 'Yeni Talep' sekmesinden bildirin."
              />
            )}
          </section>

          <section className="card min-h-[420px] overflow-hidden">
            {selected ? (
              <TicketDetailPanel
                ticket={selected}
                canManage={false}
                isOwner={selected.created_by_username === user?.username}
                pending={actionPending}
                onClose={closeDetail}
                onSendMessage={(body) => sendMessage(selected.id, body, false)}
                onResolve={(status, note, quantity) =>
                  resolve(selected.id, {
                    to_status: status,
                    note,
                    order_quantity: quantity,
                  })
                }
                onArchive={() => archive(selected.id)}
              />
            ) : (
              <EmptyState
                icon={<Inbox className="size-10" />}
                title="Bir talep seçin"
                description="Soldaki listeden bir talebe tıklayarak durumunu ve yöneticinizin yanıtını görebilirsiniz."
              />
            )}
          </section>
        </div>
      )}

      {/* ---- Yerleşkenin stoğu (salt okunur) ---- */}
      {tab === 'stock' && (
        <Card
          title={`${user?.site_name ?? 'Yerleşkeniz'} — mevcut stok`}
          subtitle="Salt okunur. Talep açmadan önce malzemenin zaten mevcut olup olmadığını kontrol edebilirsiniz."
        >
          {stockError && <ErrorBanner message={stockError} />}
          {stockLoading ? (
            <div className="flex items-center justify-center gap-2 py-10 text-sm text-slate-500">
              <Spinner /> Stok bilgisi yükleniyor…
            </div>
          ) : stockRows.length === 0 ? (
            <EmptyState
              icon={<PackageSearch className="size-10" />}
              title="Bu yerleşke için stok kaydı bulunamadı"
            />
          ) : (
            <div className="thin-scroll max-h-[600px] overflow-auto">
              <table className="w-full text-sm">
                <thead className="sticky top-0 bg-white">
                  <tr className="border-b border-slate-200 text-left text-xs text-slate-500">
                    <th className="px-3 py-2 font-medium">Malzeme</th>
                    <th className="px-3 py-2 font-medium">Kategori</th>
                    <th className="px-3 py-2 text-right font-medium">Mevcut</th>
                    <th className="px-3 py-2 font-medium">Durum</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {stockRows.map((row) => (
                    <tr key={row.code} className="hover:bg-slate-50">
                      <td className="px-3 py-2 text-slate-900">{row.display_name}</td>
                      <td className="px-3 py-2 text-xs text-slate-500">
                        {categoryLabels[row.category] ?? row.category}
                      </td>
                      <td className="tabular px-3 py-2 text-right text-slate-900">
                        {row.current_stock === null ? '—' : formatDecimal(row.current_stock)}
                      </td>
                      <td className="px-3 py-2">
                        <StatusBadge status={row.stock_status} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}
    </div>
  )
}
