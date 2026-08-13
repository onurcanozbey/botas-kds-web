/**
 * Kök Neden Analizi Sayfası
 * ===========================
 *
 * Pareto grafiği + olay kayıt formu + son olaylar listesi.
 *
 * Olay kaydı yönetici yetkisi gerektirir; görüntüleyici analizi okuyabilir.
 */

import { useEffect, useMemo, useState } from 'react'
import { AlertTriangle, Plus } from 'lucide-react'
import { createEvent, fetchCatalog, fetchEvents, toErrorMessage } from '../api/client'
import { useAuthStore } from '../store/useAuthStore'
import { useCatalogStore } from '../store/useCatalogStore'
import { RootCauseBreakdown, RootCauseChart } from '../components/RootCauseChart'
import { Card, ErrorBanner, InfoBanner, Spinner } from '../components/ui'
import { formatDateTime } from '../lib/labels'
import type { CatalogItem, EventType, RootCause, StockoutEvent } from '../types'

const ROOT_CAUSES: Array<{ value: RootCause; label: string; hint: string }> = [
  { value: 'INSAN', label: 'İnsan', hint: 'Eğitim eksikliği, dikkatsizlik, personel devri' },
  { value: 'YONTEM', label: 'Yöntem', hint: 'Hatalı süreç, eksik prosedür, yanlış parametre' },
  { value: 'MALZEME', label: 'Malzeme', hint: 'Tedarikçi kalitesi, hatalı parti, ikame ürün' },
  { value: 'MAKINE', label: 'Makine', hint: 'Ekipman arızası, depo/soğutma sorunu' },
  { value: 'OLCUM', label: 'Ölçüm', hint: 'Yanlış stok sayımı, kayıt hatası, veri gecikmesi' },
]

const EVENT_TYPES: Array<{ value: EventType; label: string }> = [
  { value: 'STOCKOUT', label: 'Stoksuz kalma' },
  { value: 'DELAY', label: 'Tedarik gecikmesi' },
  { value: 'QUALITY', label: 'Kalite reddi' },
  { value: 'EXPIRY', label: 'Raf ömrü aşımı' },
]

export function RootCausePage() {
  const pareto = useCatalogStore((state) => state.pareto)
  const selectedSiteId = useCatalogStore((state) => state.selectedSiteId)
  const sites = useCatalogStore((state) => state.sites)
  const loadPareto = useCatalogStore((state) => state.loadPareto)

  const isAdmin = useAuthStore((state) => Boolean(state.user?.is_admin))

  const [events, setEvents] = useState<StockoutEvent[]>([])
  const [catalog, setCatalog] = useState<CatalogItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  // --- Form durumu ---
  const [formSiteId, setFormSiteId] = useState<number | ''>('')
  const [formCatalogId, setFormCatalogId] = useState<number | ''>('')
  const [formRootCause, setFormRootCause] = useState<RootCause>('YONTEM')
  const [formEventType, setFormEventType] = useState<EventType>('STOCKOUT')
  const [formNote, setFormNote] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)

  const reload = useMemo(
    () => async () => {
      setLoading(true)
      setError(null)
      try {
        const [eventList] = await Promise.all([fetchEvents(selectedSiteId), loadPareto()])
        setEvents(eventList)
      } catch (caught) {
        setError(toErrorMessage(caught))
      } finally {
        setLoading(false)
      }
    },
    [selectedSiteId, loadPareto],
  )

  useEffect(() => {
    void reload()
  }, [reload])

  useEffect(() => {
    if (!isAdmin) return
    fetchCatalog()
      .then(setCatalog)
      .catch(() => setCatalog([]))
  }, [isAdmin])

  // Yerleşke seçiliyse formu ona sabitle.
  useEffect(() => {
    if (selectedSiteId !== null) setFormSiteId(selectedSiteId)
  }, [selectedSiteId])

  const selectedItem = catalog.find((item) => item.id === formCatalogId)

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault()
    if (formSiteId === '') {
      setFormError('Yerleşke seçmelisiniz.')
      return
    }

    setSubmitting(true)
    setFormError(null)
    try {
      await createEvent({
        site_id: Number(formSiteId),
        catalog_id: formCatalogId === '' ? null : Number(formCatalogId),
        // Kalem seçilmişse kategori sunucuda ondan alınır; yine de zorunlu alan.
        category: selectedItem?.category ?? 'IT_Donanim',
        root_cause: formRootCause,
        event_type: formEventType,
        note: formNote.trim() || null,
      })
      setFormNote('')
      setFormCatalogId('')
      await reload()
    } catch (caught) {
      setFormError(toErrorMessage(caught))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-sm font-semibold tracking-wide text-slate-900 uppercase">
          Kök Neden Analizi
        </h2>
        <p className="mt-0.5 text-xs text-slate-500">
          Stoksuz kalma ve gecikme olayları, Ishikawa kategorilerine atanır; Pareto
          dağılımı iyileştirme önceliğini gösterir.
        </p>
      </div>

      {error && <ErrorBanner message={error} onRetry={() => void reload()} />}

      {loading && !pareto ? (
        <div className="flex items-center justify-center gap-3 py-16 text-slate-500">
          <Spinner className="size-5" />
          <span className="text-sm">Olay kayıtları yükleniyor…</span>
        </div>
      ) : (
        <div className="grid gap-6 xl:grid-cols-[2fr_1fr]">
          <div className="space-y-6">
            {pareto && <RootCauseChart pareto={pareto} />}

            {/* ---- Son olaylar ---- */}
            <Card title="Son Olaylar" subtitle={`${events.length} kayıt gösteriliyor.`}>
              {events.length === 0 ? (
                <p className="py-6 text-center text-sm text-slate-500">
                  Kayıtlı olay yok.
                </p>
              ) : (
                <div className="thin-scroll -mx-5 -my-5 max-h-96 overflow-y-auto">
                  <table className="w-full text-sm">
                    <thead className="sticky top-0 bg-slate-50">
                      <tr className="border-b border-slate-200">
                        <th className="px-4 py-2 text-left text-xs font-medium text-slate-600">
                          Tarih
                        </th>
                        <th className="px-4 py-2 text-left text-xs font-medium text-slate-600">
                          Kalem / Yerleşke
                        </th>
                        <th className="px-4 py-2 text-left text-xs font-medium text-slate-600">
                          Tip
                        </th>
                        <th className="px-4 py-2 text-left text-xs font-medium text-slate-600">
                          Kök Neden
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {events.map((event) => (
                        <tr key={event.id} className="hover:bg-slate-50">
                          <td className="px-4 py-2 text-xs whitespace-nowrap text-slate-600">
                            {formatDateTime(event.occurred_at)}
                          </td>
                          <td className="px-4 py-2">
                            <p className="text-xs font-medium text-slate-800">
                              {event.display_name ?? event.category.replace(/_/g, ' ')}
                            </p>
                            <p className="text-[11px] text-slate-500">{event.site_code}</p>
                          </td>
                          <td className="px-4 py-2 text-xs whitespace-nowrap text-slate-600">
                            {event.event_type_label}
                          </td>
                          <td className="px-4 py-2">
                            <span className="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700">
                              {event.root_cause_label}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>
          </div>

          <div className="space-y-6">
            {pareto && <RootCauseBreakdown pareto={pareto} />}

            {/* ---- Olay kayıt formu ---- */}
            {isAdmin ? (
              <Card
                title="Yeni Olay Kaydı"
                subtitle="Yaşanan bir stoksuzluk veya gecikmeyi kök nedeniyle birlikte kaydedin."
              >
                <form onSubmit={handleSubmit} className="space-y-3">
                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-700">
                      Yerleşke *
                    </label>
                    <select
                      required
                      value={formSiteId}
                      onChange={(event) =>
                        setFormSiteId(event.target.value === '' ? '' : Number(event.target.value))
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
                    <label className="mb-1 block text-xs font-medium text-slate-700">
                      Kalem (opsiyonel)
                    </label>
                    <select
                      value={formCatalogId}
                      onChange={(event) =>
                        setFormCatalogId(
                          event.target.value === '' ? '' : Number(event.target.value),
                        )
                      }
                      className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800"
                    >
                      <option value="">Kalem belirtilmedi</option>
                      {catalog.map((item) => (
                        <option key={item.id} value={item.id}>
                          {item.display_name}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-700">
                      Olay tipi
                    </label>
                    <select
                      value={formEventType}
                      onChange={(event) => setFormEventType(event.target.value as EventType)}
                      className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800"
                    >
                      {EVENT_TYPES.map((type) => (
                        <option key={type.value} value={type.value}>
                          {type.label}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-700">
                      Kök neden (Ishikawa)
                    </label>
                    <div className="space-y-1.5">
                      {ROOT_CAUSES.map((cause) => (
                        <label
                          key={cause.value}
                          className="flex cursor-pointer items-start gap-2 rounded-lg border border-slate-200 px-2.5 py-1.5 hover:bg-slate-50 has-checked:border-brand-400 has-checked:bg-brand-50"
                        >
                          <input
                            type="radio"
                            name="root-cause"
                            value={cause.value}
                            checked={formRootCause === cause.value}
                            onChange={() => setFormRootCause(cause.value)}
                            className="mt-0.5 accent-brand-600"
                          />
                          <span className="min-w-0">
                            <span className="block text-xs font-medium text-slate-800">
                              {cause.label}
                            </span>
                            <span className="block text-[11px] text-slate-500">
                              {cause.hint}
                            </span>
                          </span>
                        </label>
                      ))}
                    </div>
                  </div>

                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-700">
                      Not
                    </label>
                    <textarea
                      rows={2}
                      value={formNote}
                      onChange={(event) => setFormNote(event.target.value)}
                      maxLength={1000}
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-800"
                      placeholder="Kısa açıklama…"
                    />
                  </div>

                  {formError && <ErrorBanner message={formError} />}

                  <button type="submit" disabled={submitting} className="btn-primary w-full">
                    {submitting ? <Spinner /> : <Plus className="size-4" aria-hidden="true" />}
                    Olayı Kaydet
                  </button>
                </form>
              </Card>
            ) : (
              <InfoBanner>
                Olay kaydı eklemek için yönetici yetkisi gerekir. Mevcut analizleri
                görüntüleyebilirsiniz.
              </InfoBanner>
            )}

            <div className="flex items-start gap-3 rounded-xl border border-slate-200 bg-slate-50 p-4">
              <AlertTriangle
                className="mt-0.5 size-4 shrink-0 text-slate-400"
                aria-hidden="true"
              />
              <p className="text-xs leading-relaxed text-slate-600">
                <span className="font-medium text-slate-700">Yöntem notu:</span> Ishikawa
                (balık kılçığı) diyagramı nedenleri beş başlıkta toplar. Pareto ise bu
                başlıkların hangisinin baskın olduğunu gösterir. İkisi birlikte,
                “nerede iyileştirme yapmalıyım?” sorusunu veriye dayalı yanıtlar.
              </p>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
