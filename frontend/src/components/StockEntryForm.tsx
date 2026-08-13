/**
 * Yeni Stok Girişi Formu
 * ========================
 *
 * Depoya fiziksel giriş kaydeder. Bir siparişle ilişkilendirilirse o sipariş
 * "Teslim Alındı"ya çekilir ve stok bir kez artar (çift sayım yok — artışı
 * sipariş kapanışı yapar).
 *
 * Doğrulamanın tamamı sunucuda yapılır; buradaki kontroller yalnızca
 * kullanıcıyı gereksiz bir istekten kurtarmak içindir. Sunucu hatası
 * geldiğinde mesaj olduğu gibi gösterilir — arayüz kendi metnini uydurmaz.
 */

import { useEffect, useMemo, useState } from 'react'
import { CheckCircle2, PackagePlus } from 'lucide-react'
import {
  createStockEntry,
  fetchCatalog,
  fetchOrders,
  toErrorMessage,
} from '../api/client'
import { useCatalogStore } from '../store/useCatalogStore'
import { Card, ErrorBanner, Spinner } from './ui'
import { formatDecimal } from '../lib/format'
import type { CatalogItem, Order, StockEntryResponse } from '../types'

export function StockEntryForm() {
  const sites = useCatalogStore((state) => state.sites)
  const selectedSiteId = useCatalogStore((state) => state.selectedSiteId)

  const [catalog, setCatalog] = useState<CatalogItem[]>([])
  const [openOrders, setOpenOrders] = useState<Order[]>([])

  const [siteId, setSiteId] = useState<number | ''>(selectedSiteId ?? '')
  const [catalogId, setCatalogId] = useState<number | ''>('')
  const [quantity, setQuantity] = useState<string>('')
  const [unitCost, setUnitCost] = useState<string>('')
  const [orderId, setOrderId] = useState<number | ''>('')
  const [note, setNote] = useState('')

  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<StockEntryResponse | null>(null)

  useEffect(() => {
    fetchCatalog()
      .then(setCatalog)
      .catch((caught) => setError(toErrorMessage(caught)))
  }, [])

  useEffect(() => {
    // Yalnızca "Verildi" durumundaki siparişler teslim alınabilir.
    fetchOrders({ status: 'PLACED' })
      .then(setOpenOrders)
      .catch(() => setOpenOrders([]))
  }, [result])

  useEffect(() => {
    if (selectedSiteId !== null) setSiteId(selectedSiteId)
  }, [selectedSiteId])

  /** Seçilen kalem ve yerleşkeyle eşleşen açık siparişler. */
  const matchingOrders = useMemo(
    () =>
      openOrders.filter(
        (order) =>
          (siteId === '' || order.site_id === Number(siteId)) &&
          (catalogId === '' || order.catalog_id === Number(catalogId)),
      ),
    [openOrders, siteId, catalogId],
  )

  // Kalem/yerleşke değişince, artık eşleşmeyen sipariş seçimini temizle.
  useEffect(() => {
    if (orderId !== '' && !matchingOrders.some((order) => order.id === orderId)) {
      setOrderId('')
    }
  }, [matchingOrders, orderId])

  const selectedOrder = matchingOrders.find((order) => order.id === orderId)

  // Sipariş seçildiğinde miktar otomatik dolar; kullanıcı yine değiştirebilir.
  useEffect(() => {
    if (selectedOrder) setQuantity(String(selectedOrder.quantity))
  }, [selectedOrder])

  const reset = () => {
    setCatalogId('')
    setQuantity('')
    setUnitCost('')
    setOrderId('')
    setNote('')
  }

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault()
    setError(null)
    setResult(null)

    if (siteId === '' || catalogId === '') {
      setError('Yerleşke ve kalem seçmelisiniz.')
      return
    }
    const parsedQuantity = Number(quantity)
    if (!Number.isFinite(parsedQuantity) || parsedQuantity <= 0) {
      setError('Miktar sıfırdan büyük bir sayı olmalıdır.')
      return
    }

    setSubmitting(true)
    try {
      const response = await createStockEntry({
        site_id: Number(siteId),
        catalog_id: Number(catalogId),
        quantity: parsedQuantity,
        unit_cost_try: unitCost ? Number(unitCost) : null,
        order_id: orderId === '' ? null : Number(orderId),
        note: note.trim() || null,
      })
      setResult(response)
      reset()
    } catch (caught) {
      setError(toErrorMessage(caught))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Card
      title="Yeni Stok Girişi"
      subtitle="Depoya fiziksel giriş kaydeder; bir siparişe bağlanırsa o sipariş kapanır."
    >
      <form onSubmit={handleSubmit} className="grid gap-4 md:grid-cols-2">
        <div>
          <label className="mb-1 block text-xs font-medium text-slate-700">Yerleşke *</label>
          <select
            required
            value={siteId}
            onChange={(event) =>
              setSiteId(event.target.value === '' ? '' : Number(event.target.value))
            }
            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800"
          >
            <option value="">Seçin…</option>
            {sites.map((site) => (
              <option key={site.id} value={site.id}>
                {site.name}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label className="mb-1 block text-xs font-medium text-slate-700">Kalem *</label>
          <select
            required
            value={catalogId}
            onChange={(event) =>
              setCatalogId(event.target.value === '' ? '' : Number(event.target.value))
            }
            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800"
          >
            <option value="">Seçin…</option>
            {catalog.map((item) => (
              <option key={item.id} value={item.id}>
                {item.display_name} ({item.category.replace(/_/g, ' ')})
              </option>
            ))}
          </select>
        </div>

        <div>
          <label className="mb-1 block text-xs font-medium text-slate-700">Miktar *</label>
          <input
            required
            type="number"
            min="0.1"
            step="0.1"
            value={quantity}
            onChange={(event) => setQuantity(event.target.value)}
            className="tabular w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-800"
            placeholder="Örn. 25"
          />
        </div>

        <div>
          <label className="mb-1 block text-xs font-medium text-slate-700">
            Birim maliyet (opsiyonel)
          </label>
          <input
            type="number"
            min="0"
            step="0.01"
            value={unitCost}
            onChange={(event) => setUnitCost(event.target.value)}
            className="tabular w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-800"
            placeholder="Girilirse katalog güncellenir"
          />
        </div>

        <div className="md:col-span-2">
          <label className="mb-1 block text-xs font-medium text-slate-700">
            İlişkili sipariş (opsiyonel)
          </label>
          <select
            value={orderId}
            onChange={(event) =>
              setOrderId(event.target.value === '' ? '' : Number(event.target.value))
            }
            disabled={matchingOrders.length === 0}
            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800 disabled:bg-slate-50 disabled:text-slate-400"
          >
            <option value="">
              {matchingOrders.length === 0
                ? 'Bu kalem/yerleşke için açık sipariş yok'
                : 'Siparişe bağlama'}
            </option>
            {matchingOrders.map((order) => (
              <option key={order.id} value={order.id}>
                #{order.id} · {order.display_name} · {formatDecimal(order.quantity)} adet
              </option>
            ))}
          </select>
          {selectedOrder && (
            <p className="mt-1 text-xs text-brand-700">
              Bu giriş kaydedildiğinde #{selectedOrder.id} numaralı sipariş “Teslim Alındı”
              olarak kapatılacak.
            </p>
          )}
        </div>

        <div className="md:col-span-2">
          <label className="mb-1 block text-xs font-medium text-slate-700">Not</label>
          <input
            type="text"
            maxLength={500}
            value={note}
            onChange={(event) => setNote(event.target.value)}
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-800"
            placeholder="İrsaliye no, teslim eden kişi vb."
          />
        </div>

        {error && (
          <div className="md:col-span-2">
            <ErrorBanner message={error} />
          </div>
        )}

        {result && (
          <div className="md:col-span-2">
            <div className="flex items-start gap-3 rounded-lg border border-healthy-200 bg-healthy-50 px-4 py-3">
              <CheckCircle2
                className="mt-0.5 size-4 shrink-0 text-healthy-600"
                aria-hidden="true"
              />
              <div className="text-sm text-healthy-800">
                <p className="font-medium">
                  {result.display_name} · {result.site_code}
                </p>
                <p className="mt-0.5 text-xs">{result.message}</p>
              </div>
            </div>
          </div>
        )}

        <div className="md:col-span-2">
          <button type="submit" disabled={submitting} className="btn-primary">
            {submitting ? <Spinner /> : <PackagePlus className="size-4" aria-hidden="true" />}
            Girişi Kaydet
          </button>
        </div>
      </form>
    </Card>
  )
}
