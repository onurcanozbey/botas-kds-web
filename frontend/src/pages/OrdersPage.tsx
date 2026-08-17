/**
 * Sipariş Takip Sayfası
 * =======================
 *
 * Kanban panosu + otomatik öneri üretimi. Öneri üretimi ve durum geçişleri
 * yönetici yetkisi gerektirir; görüntüleyici panoyu okuyabilir ama eylem
 * düğmelerini görmez.
 */

import { useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { CheckCircle2, ClipboardList, History, RefreshCw, RotateCcw, Sparkles } from 'lucide-react'
import { useAuthStore } from '../store/useAuthStore'
import { useCatalogStore } from '../store/useCatalogStore'
import { useNotificationStore } from '../store/useNotificationStore'
import { OrderBoard } from '../components/OrderBoard'
import { ErrorBanner, InfoBanner, Spinner } from '../components/ui'
import { formatCompactCurrency, formatInteger } from '../lib/format'
import type { OrderStatus } from '../types'

export function OrdersPage() {
  const board = useCatalogStore((state) => state.board)
  const loading = useCatalogStore((state) => state.loadingBoard)
  const refreshing = useCatalogStore((state) => state.refreshing)
  const pending = useCatalogStore((state) => state.actionPending)
  const error = useCatalogStore((state) => state.error)
  const notice = useCatalogStore((state) => state.notice)
  const selectedSiteId = useCatalogStore((state) => state.selectedSiteId)
  const sites = useCatalogStore((state) => state.sites)

  const loadBoard = useCatalogStore((state) => state.loadBoard)
  const generateSuggestions = useCatalogStore((state) => state.generateSuggestions)
  const resetSuggestions = useCatalogStore((state) => state.resetSuggestions)
  const moveOrder = useCatalogStore((state) => state.moveOrder)
  const clearMessages = useCatalogStore((state) => state.clearMessages)

  const isAdmin = useAuthStore((state) => Boolean(state.user?.is_admin))
  const refreshNotifications = useNotificationStore((state) => state.refresh)
  const navigate = useNavigate()

  useEffect(() => {
    void loadBoard()
  }, [loadBoard, selectedSiteId])

  // Her iki eylem de "karar bekleyen öneri" sayısını değiştirir: öneri
  // üretmek artırır, bir öneriyi siparişe çevirmek azaltır. Rozet anında
  // güncellenmezse bir sonraki yoklamaya (60 sn) kadar yanlış sayı gösterir.
  const handleGenerate = async () => {
    await generateSuggestions()
    void refreshNotifications(selectedSiteId)
  }

  const handleMove = async (orderId: number, toStatus: OrderStatus) => {
    await moveOrder(orderId, toStatus)
    void refreshNotifications(selectedSiteId)
  }

  // Sıfırlama geri alınamaz (ÖNERİLDİ kayıtları İPTAL EDİLDİ'ye geçer, durum
  // makinesi bunu geri döndürmez), o yüzden onay isteniyor.
  const suggestedCount =
    board?.columns.find((c) => c.status === 'SUGGESTED')?.orders.length ?? 0
  const handleReset = async () => {
    const onay = window.confirm(
      `${suggestedCount} öneri sıfırlanacak; hepsi "İptal edildi" olarak işaretlenecek. ` +
        'Zaten sipariş verilmiş kalemler bundan etkilenmez. Devam edilsin mi?',
    )
    if (!onay) return
    await resetSuggestions()
    void refreshNotifications(selectedSiteId)
  }

  // Teslim alım stoğu doğrudan artırmıyor: kullanıcı Stok Girişi sayfasına
  // yönlendirilir, orada sipariş önceden seçili gelir ve tek yapılması
  // gereken miktarı onaylayıp kaydetmektir. Böylece fiziksel giriş her
  // zaman aynı doğrulamadan (aktif kalem kontrolü, denetim kaydı) geçer.
  const handleReceive = (orderId: number) => {
    navigate(`/yonetim/stok-girisi?orderId=${orderId}`)
  }

  const siteName =
    selectedSiteId === null
      ? 'Tüm Yerleşkeler'
      : (sites.find((s) => s.id === selectedSiteId)?.name ?? 'Yerleşke')

  if (loading && !board) {
    return (
      <div className="flex items-center justify-center gap-3 py-24 text-slate-500">
        <Spinner className="size-5" />
        <span className="text-sm">Sipariş panosu yükleniyor…</span>
      </div>
    )
  }

  if (error && !board) {
    return <ErrorBanner message={error} onRetry={() => void loadBoard()} />
  }

  if (!board) return null

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold tracking-wide text-slate-900 uppercase">
            Sipariş Takip · {siteName}
          </h2>
          <p className="mt-0.5 text-xs text-slate-500">
            {formatInteger(board.open_order_count)} açık sipariş ·{' '}
            {formatCompactCurrency(board.total_open_value_try)} bağlı tutar
          </p>
        </div>

        <div className="flex items-center gap-2">
          {(refreshing || pending) && (
            <span className="flex items-center gap-1.5 text-xs text-slate-500">
              <Spinner className="size-3.5" />
              İşleniyor
            </span>
          )}

          <button
            type="button"
            onClick={() => void loadBoard()}
            disabled={refreshing || pending}
            className="btn-secondary py-1.5 text-xs"
          >
            <RefreshCw className="size-3.5" aria-hidden="true" />
            Yenile
          </button>

          <button
            type="button"
            onClick={() => navigate('/siparisler/gecmis')}
            className="btn-secondary py-1.5 text-xs"
            title="Teslim alınan ve iptal edilen siparişler"
          >
            <History className="size-3.5" aria-hidden="true" />
            Geçmiş
          </button>

          {isAdmin && suggestedCount > 0 && (
            <button
              type="button"
              onClick={() => void handleReset()}
              disabled={pending}
              className="btn-secondary py-1.5 text-xs"
              title="Henüz sipariş verilmemiş önerileri toplu iptal eder"
            >
              <RotateCcw className="size-3.5" aria-hidden="true" />
              Önerileri Sıfırla
            </button>
          )}

          {isAdmin && (
            <button
              type="button"
              onClick={() => void handleGenerate()}
              disabled={pending}
              className="btn-primary py-1.5 text-xs"
              title="Stok eşiğini aşan kalemler için sipariş önerisi oluştur"
            >
              {pending ? <Spinner className="size-3.5" /> : <Sparkles className="size-3.5" />}
              Öneri Üret
            </button>
          )}
        </div>
      </div>

      {notice && (
        <div className="flex items-start gap-3 rounded-lg border border-healthy-200 bg-healthy-50 px-4 py-3">
          <CheckCircle2
            className="mt-0.5 size-4 shrink-0 text-healthy-600"
            aria-hidden="true"
          />
          <p className="flex-1 text-sm text-healthy-800">{notice}</p>
          <button
            type="button"
            onClick={clearMessages}
            className="cursor-pointer text-xs text-healthy-700 underline"
          >
            Kapat
          </button>
        </div>
      )}

      {error && <ErrorBanner message={error} />}

      {!isAdmin && (
        <InfoBanner>
          Görüntüleyici rolüyle giriş yaptınız: panoyu okuyabilirsiniz, ancak sipariş
          durumlarını değiştirmek için yönetici yetkisi gerekir.
        </InfoBanner>
      )}

      {board.open_order_count === 0 && board.columns.every((c) => c.orders.length === 0) && (
        <div className="card flex flex-col items-center gap-3 px-6 py-12 text-center">
          <ClipboardList className="size-10 text-slate-300" aria-hidden="true" />
          <p className="text-sm font-medium text-slate-600">Henüz sipariş kaydı yok.</p>
          <p className="max-w-md text-xs text-slate-500">
            {isAdmin
              ? '"Öneri Üret" düğmesiyle, stok seviyesi yeniden sipariş noktasının altına düşmüş kalemler için otomatik sipariş önerisi oluşturabilirsiniz.'
              : 'Bir yönetici öneri ürettiğinde siparişler burada görünecek.'}
          </p>
        </div>
      )}

      <OrderBoard
        columns={board.columns}
        canManage={isAdmin}
        pending={pending}
        onMove={(orderId, toStatus) => void handleMove(orderId, toStatus)}
        onReceive={handleReceive}
      />
    </div>
  )
}
