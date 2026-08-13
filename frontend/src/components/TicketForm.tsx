/**
 * Talep Oluşturma Formu
 * =======================
 *
 * Sahadaki kullanıcının sisteme girdi verdiği tek nokta. İki tasarım kararı:
 *
 * 1. **Katalog kalemi seçimi zorunlu değil.** Kullanıcı henüz katalogda
 *    olmayan bir malzeme isteyebilir ("şu marka aktüatör"). Katalog kalemi
 *    seçilirse yönetici tek tıkla sipariş üretebilir; seçilmezse önce
 *    eşleştirme yapması gerekir. Zorunlu tutmak, gerçek ihtiyacı sisteme
 *    girmekten alıkoyardı.
 *
 * 2. **Yerleşke sorulmaz.** Talep her zaman kullanıcının kendi yerleşkesine
 *    açılır; sunucu bunu oturumdan belirler. Formda sormak, istemciye
 *    güvenilmediği için zaten yok sayılacak bir alan üretirdi.
 *
 * Katalog listesi yalnızca kullanıcının yerleşkesinde bulunan kalemlerle
 * sınırlanmaz — eksik olan bir malzemenin talebi de açılabilmeli.
 */

import { useMemo, useState } from 'react'
import { Send } from 'lucide-react'
import { TICKET_TYPE_ICON_HINT } from '../lib/labels'
import type {
  CatalogItem,
  TicketCreateRequest,
  TicketOptions,
  TicketType,
  TicketUrgency,
} from '../types'
import { Spinner } from './ui'

interface TicketFormProps {
  options: TicketOptions | null
  catalog: CatalogItem[]
  /** Kategori kodu → Türkçe etiket. Backend'in kategori listesinden gelir. */
  categoryLabels: Record<string, string>
  pending: boolean
  onSubmit: (payload: TicketCreateRequest) => Promise<boolean>
}

const DEFAULT_TYPE: TicketType = 'STOCK_SHORTAGE'
const DEFAULT_URGENCY: TicketUrgency = 'NORMAL'

export function TicketForm({
  options,
  catalog,
  categoryLabels,
  pending,
  onSubmit,
}: TicketFormProps) {
  const [title, setTitle] = useState('')
  const [ticketType, setTicketType] = useState<TicketType>(DEFAULT_TYPE)
  const [urgency, setUrgency] = useState<TicketUrgency>(DEFAULT_URGENCY)
  const [catalogId, setCatalogId] = useState<number | null>(null)
  const [itemDescription, setItemDescription] = useState('')
  const [quantity, setQuantity] = useState('')
  const [description, setDescription] = useState('')

  /** Katalog, kategoriye göre gruplanır — 26 kalemlik düz liste okunmaz. */
  const grouped = useMemo(() => {
    const map = new Map<string, CatalogItem[]>()
    for (const item of catalog) {
      const bucket = map.get(item.category)
      if (bucket) bucket.push(item)
      else map.set(item.category, [item])
    }
    return [...map.entries()]
  }, [catalog])

  // Sunucu kuralı: ya katalog kalemi ya serbest metin. Aynı denetimi burada
  // da yapıyoruz ki kullanıcı sunucuya gidip 422 almadan uyarılsın.
  const hasItem = catalogId !== null || itemDescription.trim().length > 0
  const canSubmit = !pending && title.trim().length >= 3 && hasItem

  const reset = () => {
    setTitle('')
    setTicketType(DEFAULT_TYPE)
    setUrgency(DEFAULT_URGENCY)
    setCatalogId(null)
    setItemDescription('')
    setQuantity('')
    setDescription('')
  }

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault()
    if (!canSubmit) return

    const parsedQuantity = quantity.trim() === '' ? null : Number(quantity)
    const ok = await onSubmit({
      title: title.trim(),
      ticket_type: ticketType,
      urgency,
      description: description.trim() || null,
      catalog_id: catalogId,
      item_description: itemDescription.trim() || null,
      quantity_requested:
        parsedQuantity !== null && Number.isFinite(parsedQuantity) ? parsedQuantity : null,
    })
    if (ok) reset()
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      <div>
        <label htmlFor="ticketTitle" className="mb-1 block text-sm font-medium text-slate-700">
          Talep başlığı <span className="text-critical-500">*</span>
        </label>
        <input
          id="ticketTitle"
          required
          minLength={3}
          maxLength={160}
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          placeholder="Örn. UPS bataryası bitmek üzere"
          className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
        />
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <label htmlFor="ticketType" className="mb-1 block text-sm font-medium text-slate-700">
            Talep türü
          </label>
          <select
            id="ticketType"
            value={ticketType}
            onChange={(e) => setTicketType(e.target.value as TicketType)}
            className="w-full cursor-pointer rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
          >
            {(options?.types ?? []).map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
          <p className="mt-1 text-xs text-slate-500">
            {TICKET_TYPE_ICON_HINT[ticketType] ?? ''}
          </p>
        </div>

        <div>
          <label htmlFor="urgency" className="mb-1 block text-sm font-medium text-slate-700">
            Aciliyet
          </label>
          <select
            id="urgency"
            value={urgency}
            onChange={(e) => setUrgency(e.target.value as TicketUrgency)}
            className="w-full cursor-pointer rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
          >
            {(options?.urgencies ?? []).map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
          <p className="mt-1 text-xs text-slate-500">
            Aciliyet, yöneticinin kuyruk sırasını belirler.
          </p>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-[1fr_auto]">
        <div>
          <label htmlFor="catalogItem" className="mb-1 block text-sm font-medium text-slate-700">
            Katalog kalemi
          </label>
          <select
            id="catalogItem"
            value={catalogId ?? ''}
            onChange={(e) => setCatalogId(e.target.value === '' ? null : Number(e.target.value))}
            className="w-full cursor-pointer rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
          >
            <option value="">Katalogda yok / bilmiyorum</option>
            {grouped.map(([category, items]) => (
              <optgroup key={category} label={categoryLabels[category] ?? category}>
                {items.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.display_name}
                  </option>
                ))}
              </optgroup>
            ))}
          </select>
        </div>
        <div className="sm:w-32">
          <label htmlFor="quantity" className="mb-1 block text-sm font-medium text-slate-700">
            Miktar
          </label>
          <input
            id="quantity"
            type="number"
            min={0}
            step="any"
            value={quantity}
            onChange={(e) => setQuantity(e.target.value)}
            className="tabular w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
          />
        </div>
      </div>

      {catalogId === null && (
        <div>
          <label
            htmlFor="itemDescription"
            className="mb-1 block text-sm font-medium text-slate-700"
          >
            İhtiyacınız olan malzeme <span className="text-critical-500">*</span>
          </label>
          <input
            id="itemDescription"
            value={itemDescription}
            onChange={(e) => setItemDescription(e.target.value)}
            placeholder="Örn. 12V 7Ah kuru tip akü"
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
          />
          <p className="mt-1 text-xs text-slate-500">
            Katalogdan seçim yapmadığınız için malzemeyi tarif etmeniz gerekiyor.
          </p>
        </div>
      )}

      <div>
        <label htmlFor="ticketDesc" className="mb-1 block text-sm font-medium text-slate-700">
          Açıklama
        </label>
        <textarea
          id="ticketDesc"
          rows={3}
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          placeholder="Durumu kısaca anlatın: ne zaman fark edildi, işi ne kadar etkiliyor?"
          className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
        />
      </div>

      <button type="submit" disabled={!canSubmit} className="btn-primary w-full sm:w-auto">
        {pending ? <Spinner /> : <Send className="size-4" aria-hidden="true" />}
        {pending ? 'Gönderiliyor…' : 'Talebi gönder'}
      </button>
    </form>
  )
}
