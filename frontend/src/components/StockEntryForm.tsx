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
 *
 * **Sipariş bağlantılı giriş (`?orderId=`).** Sipariş Takip panosunda
 * "Teslim al" tıklandığında kullanıcı doğrudan buraya, sipariş önceden
 * seçilmiş olarak düşer: yerleşke, kalem ve miktar kendiliğinden dolar,
 * geriye yalnızca gözden geçirip onaylamak kalır. Bu, "Teslim al" panoda
 * stoğu sessizce artırmasın, artış her zaman aynı doğrulamadan (aktif kalem
 * kontrolü, denetim kaydı) geçsin diye böyle kurgulandı.
 */

import { useEffect, useMemo, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { AlertTriangle, ArrowLeft, CheckCircle2, Link2Off, PackagePlus } from 'lucide-react'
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
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()

  // `?orderId=` deep-link'i: yalnızca sayfa ilk açıldığındaki değeri
  // dikkate alıyoruz. Kayıt başarıyla gönderildiğinde bu değişkeni değil,
  // aşağıdaki `linkedOrderId` state'ini temizliyoruz — URL'de kalması
  // sayfa yenilendiğinde de aynı siparişe dönebilmeyi sağlıyor.
  const [linkedOrderId, setLinkedOrderId] = useState<number | null>(() => {
    const raw = searchParams.get('orderId')
    const parsed = raw ? Number(raw) : NaN
    return Number.isInteger(parsed) ? parsed : null
  })
  const [linkResolved, setLinkResolved] = useState(false)
  const [linkError, setLinkError] = useState<string | null>(null)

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

  // "Verildi" listesi ilk kez dönene kadar deep-link'i çözemeyiz; bu bayrak
  // olmadan boş dizi ile "sipariş bulunamadı" ayrımı yapılamaz.
  const [ordersFetched, setOrdersFetched] = useState(false)

  // Bağlantılı sipariş bu formdan kapatıldıktan sonra da onay ekranını
  // göstermeye devam etmek için: `reset()` orderId'yi boşalttığından
  // kapanma bilgisini ayrı bir bayrakta tutuyoruz.
  const [linkedOrderClosed, setLinkedOrderClosed] = useState(false)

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
      .finally(() => setOrdersFetched(true))
  }, [result])

  useEffect(() => {
    if (selectedSiteId !== null && linkedOrderId === null) setSiteId(selectedSiteId)
  }, [selectedSiteId, linkedOrderId])

  // Deep-link çözümü: siparişi "Verildi" listesinde bulunca alanları
  // doldurup kilitliyoruz. Bulunamazsa (zaten kapanmış, iptal edilmiş ya da
  // geçersiz id) kullanıcıya açık bir gerekçe gösteriyoruz — sessizce boş
  // bir forma düşmek "neden burdayım?" sorusunu yanıtsız bırakırdı.
  useEffect(() => {
    if (linkedOrderId === null || linkResolved || !ordersFetched) return

    const match = openOrders.find((o) => o.id === linkedOrderId)
    if (match) {
      setSiteId(match.site_id)
      setCatalogId(match.catalog_id)
      setOrderId(match.id)
    } else {
      setLinkError(
        `#${linkedOrderId} numaralı sipariş bulunamadı ya da artık "Verildi" ` +
          'durumunda değil. Muhtemelen zaten teslim alınmış ya da iptal edilmiş.',
      )
    }
    setLinkResolved(true)
  }, [linkedOrderId, linkResolved, ordersFetched, openOrders])

  const locked = linkedOrderId !== null && linkResolved && !linkError

  /** Kilitli moddan çıkıp serbest girişe geçer (kullanıcı isterse). */
  const unlink = () => {
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev)
      next.delete('orderId')
      return next
    })
    setLinkedOrderId(null)
    setLinkError(null)
    setOrderId('')
    setSiteId(selectedSiteId ?? '')
    setCatalogId('')
    setQuantity('')
  }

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
      if (locked) setLinkedOrderClosed(true)
      reset()
    } catch (caught) {
      setError(toErrorMessage(caught))
    } finally {
      setSubmitting(false)
    }
  }

  // Deep-link ile gelindi ve sipariş bu formdan başarıyla kapatıldı: normal
  // forma dönmek yerine bir onay kartı gösteriyoruz. `result` her zaman bu
  // siparişe ait olmak zorunda değil (kullanıcı ayrıca elle giriş de
  // yapabilirdi) ama pratikte bu ekran görünür görünmez akış biter.
  if (linkedOrderClosed) {
    return (
      <Card title="Teslim Alım Onaylandı">
        <div className="flex items-start gap-3 rounded-lg border border-healthy-200 bg-healthy-50 px-4 py-3">
          <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-healthy-600" aria-hidden="true" />
          <div className="text-sm text-healthy-800">
            {result && (
              <p className="font-medium">
                {result.display_name} · {result.site_code}
              </p>
            )}
            <p className="mt-0.5 text-xs">{result?.message ?? 'Stok girişi kaydedildi.'}</p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => navigate('/siparisler')}
          className="btn-secondary mt-4"
        >
          <ArrowLeft className="size-4" aria-hidden="true" />
          Sipariş Takibine Dön
        </button>
      </Card>
    )
  }

  // Deep-link çözüldü ama sipariş bulunamadı: forma hiç girmeden gerekçeyi
  // gösteriyoruz. Boş bir form sunmak "neden buradayım?" sorusunu
  // yanıtsız bırakırdı.
  if (linkError) {
    return (
      <Card title="Sipariş Bulunamadı">
        <div className="flex items-start gap-3 rounded-lg border border-caution-200 bg-caution-50 px-4 py-3">
          <AlertTriangle className="mt-0.5 size-4 shrink-0 text-caution-600" aria-hidden="true" />
          <p className="text-sm text-caution-800">{linkError}</p>
        </div>
        <div className="mt-4 flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => navigate('/siparisler')}
            className="btn-secondary"
          >
            <ArrowLeft className="size-4" aria-hidden="true" />
            Sipariş Takibine Dön
          </button>
          <button type="button" onClick={unlink} className="btn-secondary">
            <Link2Off className="size-4" aria-hidden="true" />
            Elle giriş yap
          </button>
        </div>
      </Card>
    )
  }

  // Deep-link çözülene kadar (yerleşke/kalem henüz doldurulmadan) boş bir
  // formun bir an görünüp dolması göz kırpması yaratırdı.
  if (linkedOrderId !== null && !linkResolved) {
    return (
      <Card title="Yeni Stok Girişi">
        <div className="flex items-center justify-center gap-3 py-8 text-slate-500">
          <Spinner className="size-4" />
          <span className="text-sm">Sipariş bilgisi yükleniyor…</span>
        </div>
      </Card>
    )
  }

  return (
    <Card
      title={locked ? `Sipariş #${linkedOrderId} — Teslim Alımı Onayla` : 'Yeni Stok Girişi'}
      subtitle={
        locked
          ? 'Alanlar siparişten dolduruldu. Miktarı fiziksel sayımla karşılaştırıp kaydedin.'
          : 'Depoya fiziksel giriş kaydeder; bir siparişe bağlanırsa o sipariş kapanır.'
      }
      actions={
        locked ? (
          <button
            type="button"
            onClick={unlink}
            className="cursor-pointer text-xs text-slate-500 underline hover:text-slate-700"
          >
            Bağlantıyı kaldır
          </button>
        ) : undefined
      }
    >
      <form onSubmit={handleSubmit} className="grid gap-4 md:grid-cols-2">
        <div>
          <label className="mb-1 block text-xs font-medium text-slate-700">Yerleşke *</label>
          <select
            required
            disabled={locked}
            value={siteId}
            onChange={(event) =>
              setSiteId(event.target.value === '' ? '' : Number(event.target.value))
            }
            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800 disabled:bg-slate-50 disabled:text-slate-500"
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
            disabled={locked}
            value={catalogId}
            onChange={(event) =>
              setCatalogId(event.target.value === '' ? '' : Number(event.target.value))
            }
            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800 disabled:bg-slate-50 disabled:text-slate-500"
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
            disabled={locked || matchingOrders.length === 0}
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
            {submitting ? (
              <Spinner />
            ) : locked ? (
              <CheckCircle2 className="size-4" aria-hidden="true" />
            ) : (
              <PackagePlus className="size-4" aria-hidden="true" />
            )}
            {locked ? 'Onayla ve Stoğa Ekle' : 'Girişi Kaydet'}
          </button>
        </div>
      </form>
    </Card>
  )
}
